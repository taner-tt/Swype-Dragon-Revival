#!/usr/bin/env python3
"""Conservatively shorten only key PREVIEW post-release hold (max 80ms).

This does not modify core key dispatch, swipe traces, candidate update timing,
key-repeat, or the long-press gesture timeout. Safe when OEM duration is already
shorter. Exact smali assertions cause build failure rather than a blind patch.
"""
from pathlib import Path
import re
import sys

TARGET = ("Lcom/nuance/swype/view/KeyPreviewManager$StyleParams;"
          "->postReleaseHideDelay:I")
MARKER = "# RDR preview-only release hide clamp, 80ms"

def patch_text(source):
    if MARKER in source:
        raise ValueError("Already patched")
    pattern = re.compile(
        r"(?m)^[ \t]*\.method[^\n]*<init>\(Landroid/content/Context;"
        r"Landroid/content/res/TypedArray;\)V[ \t]*$")
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise ValueError("Expected one KeyPreviewManager.StyleParams constructor")
    start = matches[0].end()
    end = source.find(".end method", start)
    if end < 0:
        raise ValueError("Constructor has no ending")
    body = source[start:end]
    regs = re.search(r"(?m)^[ \t]*\.(locals|registers)[ \t]+(\d+)[ \t]*$", body)
    if not regs:
        raise ValueError("Cannot verify scratch registers")
    if regs.group(1) == "locals" and int(regs.group(2)) < 2:
        raise ValueError("Not enough local registers")
    if regs.group(1) == "registers" and int(regs.group(2)) < 5:
        raise ValueError("Unexpected register count")
    assignment = re.compile(
        r"(?m)^[ \t]*iput v0, p0, " + re.escape(TARGET) + r"[ \t]*$")
    hit = list(assignment.finditer(body))
    if len(hit) != 1:
        raise ValueError("Expected exactly one preview delay assignment")
    prefix = body[:hit[0].start()]
    if "Landroid/content/res/Resources;->getInteger(I)I" not in prefix:
        raise ValueError("Preview delay does not come from resource integer")
    if not re.search(r"move-result v0\s*$", prefix):
        raise ValueError("Preview delay register layout changed")
    clamp = (
        "    " + MARKER + "\n"
        "    const/16 v1, 0x50\n"
        "    invoke-static {v0, v1}, Ljava/lang/Math;->min(II)I\n"
        "    move-result v0\n"
    )
    out = source[:start] + prefix + clamp + body[hit[0].start():] + source[end:]
    if out.count(MARKER) != 1:
        raise ValueError("Patch duplicate")
    return out

def main(decoded):
    matches = list(decoded.glob(
        "smali*/com/nuance/swype/view/KeyPreviewManager$StyleParams.smali"))
    if len(matches) != 1:
        raise SystemExit("Expected one preview StyleParams class, found %d" % len(matches))
    path = matches[0]
    source = path.read_text(encoding="utf-8")
    new = patch_text(source)
    path.write_text(new, encoding="utf-8")
    print("PASS: clamp preview release visibility to <=80ms; key and long-press untouched")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: patch_preview_duration.py <decoded-apk-dir>")
    main(Path(sys.argv[1]))
