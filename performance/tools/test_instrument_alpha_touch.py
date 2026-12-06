#!/usr/bin/env python3
"""Verify trace wrappers never change original Swype registers or instructions."""
from instrument_alpha_touch import patch_source, helper_source, MARKER

TOUCH = """
.class public Lcom/nuance/swype/input/AlphaInputView$3;
.super Ljava/lang/Object;
.method public touchEnded(IILcom/nuance/input/swypecorelib/KeyType;ZZFFI)V
    .locals 16
    invoke-virtual {v0, v1, v2}, Lcom/nuance/input/swypecorelib/XT9CoreAlphaInput;->processStoredTouch(I[C)Z
    move-result v0
    invoke-virtual/range {v0 .. v6}, Lcom/nuance/swype/input/AlphaInputView;->onTouchEnded(IIFFI)V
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

def verify(source, name, count):
    patched, methods = patch_source(name, source)
    assert len(methods) == 1
    assert patched.count("RdrPerfetto;->") == count * 2
    assert patched.count(MARKER) == count * 2
    # Strip exactly inserted diagnostic instructions.
    clean = "\n".join(
        line for line in patched.splitlines()
        if MARKER not in line and "invoke-static {}, Lcom/swyperevival/trace/RdrPerfetto;->" not in line
    )
    assert clean.strip() == source.strip(), "Original code was changed"
    assert ".locals 16" in patched if name.endswith("$3.smali") else ".locals 1" in patched
    assert "processStoredTouch(I[C)Z\n    move-result v0\n    invoke-static {}, Lcom/swyperevival/trace/RdrPerfetto;->end()V" in patched if name.endswith("$3.smali") else True
    try:
        patch_source(name, patched)
        raise AssertionError("Double patch permitted")
    except ValueError:
        pass

verify(TOUCH, "AlphaInputView$3.smali", 4)
verify(SUGGEST, "AlphaInputView.smali", 1)
helper = helper_source()
for entry in ("xt9", "touchEnd", "trace", "text", "suggest", "end"):
    assert f".method public static {entry}()V" in helper
assert "Landroid/os/Trace;->beginSection" in helper
assert "Landroid/os/Trace;->endSection" in helper
print("PASS: original register counts unchanged, move-result adjacency and trace scopes preserved")
