#!/usr/bin/env python3
"""Regression test: tracing injects balanced scopes and preserves return values."""
import re
from instrument_alpha_touch import patch_source, MARKER

BEGIN = """
.class public Lcom/nuance/swype/input/AlphaInputView$3;
.super Ljava/lang/Object;
.method public touchEnded(IILcom/nuance/input/swypecorelib/KeyType;ZZFFI)V
    .locals 3
    invoke-virtual {v0, v1, v2}, Lcom/nuance/input/swypecorelib/XT9CoreAlphaInput;->processStoredTouch(I[C)Z
    move-result v0
    invoke-virtual {v0, v1, v2, v3, v4, v5, v6}, Lcom/nuance/swype/input/AlphaInputView;->onTouchEnded(IIFFI)V
    invoke-virtual {v0, v1}, Lcom/nuance/swype/input/AlphaInputView;->handleTrace(Lcom/nuance/swype/input/KeyboardViewEx$TracePoints;)V
    invoke-virtual {v0, v1, v2}, Lcom/nuance/swype/input/AlphaInputView;->onText(Ljava/lang/CharSequence;J)V
    return-void
.end method
.method public untouched()V
    .locals 0
    return-void
.end method
"""
SUGGEST = """
.class public Lcom/nuance/swype/input/AlphaInputView;
.super Ljava/lang/Object;
.method public updateSuggestions(Lcom/nuance/input/swypecorelib/Candidates$Source;Z)I
    .locals 1
    invoke-virtual {p0, p1, p2, p3, p4}, Lcom/nuance/swype/input/AlphaInputView;->setSuggestions(Lcom/nuance/swype/input/CandidatesListView$CandidateListener;Ljava/util/List;ILcom/nuance/input/swypecorelib/Candidates$Source;)V
    const/4 v0, 0x0
    return v0
.end method
"""

def assert_roundtrip(source, file, expected):
    new, report = patch_source(file, source)
    assert len(report) == 1
    assert new.count("->beginSection") == expected
    assert new.count("->endSection") == expected
    assert new.count(MARKER) == expected * 2
    # Strip markers and new trace instructions to prove no original ops changed.
    stripped = "\n".join(
        line for line in new.splitlines()
        if MARKER not in line and "->beginSection(" not in line
        and "->endSection()" not in line and not "const-string v3, \"RDR." in line
        and not "const-string v1, \"RDR." in line
    ).replace(".locals 4", ".locals 3").replace(".locals 2", ".locals 1")
    assert stripped.strip() == source.strip()
    if file == "AlphaInputView$3.smali":
        assert re.search(r"->processStoredTouch\(I\[C\)Z\n\s*move-result v0\n\s*invoke-static \{\}, Landroid/os/Trace;->endSection", new)
    try:
        patch_source(file, new)
        raise AssertionError("Double patch accepted")
    except ValueError:
        pass

assert_roundtrip(BEGIN, "AlphaInputView$3.smali", 4)
assert_roundtrip(SUGGEST, "AlphaInputView.smali", 1)
for bad in [
    BEGIN.replace(".locals 3", ".registers 10"),
    BEGIN.replace("->processStoredTouch", "->processSomethingElse")
         .replace("->onTouchEnded", "->onTouchGone")
         .replace("->handleTrace", "->ignoreTrace")
         .replace("->onText", "->nothing"),
]:
    try:
        patch_source("AlphaInputView$3.smali", bad)
        raise AssertionError("Unexpected bytecode accepted")
    except ValueError:
        pass
print("PASS: balanced Perfetto sections, original instructions unchanged, move-result intact, fails closed")
