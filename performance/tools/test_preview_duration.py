#!/usr/bin/env python3
"""Offline regression: patch only preview hide duration, never press/long-press."""
from pathlib import Path
import tempfile
from patch_preview_duration import patch_text, main

SOURCE = """.class public Lcom/nuance/swype/view/KeyPreviewManager$StyleParams;
.super Ljava/lang/Object;
.method public constructor <init>(Landroid/content/Context;Landroid/content/res/TypedArray;)V
    .locals 2
    .param p1, "context"
    .param p2, "attrs"
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    const/4 v1, 0x0
    invoke-virtual {p1}, Landroid/content/Context;->getResources()Landroid/content/res/Resources;
    move-result-object v0
    const v1, 0x7f0a0001
    invoke-virtual {v0, v1}, Landroid/content/res/Resources;->getInteger(I)I
    move-result v0
    iput v0, p0, Lcom/nuance/swype/view/KeyPreviewManager$StyleParams;->postReleaseHideDelay:I
    return-void
.end method
.method public untouched()V
    .locals 0
    return-void
.end method
"""

def test():
    out = patch_text(SOURCE)
    marker = "# RDR preview-only release hide clamp, 80ms"
    assert out.count(marker) == 1
    assert out.index(marker) < out.index("->postReleaseHideDelay:I")
    assert out.index(marker) > out.index("move-result v0")
    assert "const/16 v1, 0x50" in out
    assert "Ljava/lang/Math;->min(II)I" in out
    assert out.split(".method public untouched()V")[1] == SOURCE.split(".method public untouched()V")[1]
    assert out.count("->getInteger(I)I") == 1
    for invalid in (
        out, SOURCE.replace("postReleaseHideDelay", "longPressDuration"),
        SOURCE.replace(".locals 2", ".locals 1"),
        SOURCE.replace("->getInteger(I)I", "->getBoolean(I)Z"),
    ):
        try:
            patch_text(invalid)
            raise AssertionError("Unsafe source accepted")
        except ValueError:
            pass
    with tempfile.TemporaryDirectory() as td:
        target = Path(td)/"smali/com/nuance/swype/view"
        target.mkdir(parents=True)
        p = target/"KeyPreviewManager$StyleParams.smali"
        p.write_text(SOURCE, encoding="utf-8")
        main(Path(td))
        assert p.read_text(encoding="utf-8") == out
    print("PASS: preview-only timing clamp, changed-layout guards, original methods preserved")

if __name__ == "__main__":
    test()
