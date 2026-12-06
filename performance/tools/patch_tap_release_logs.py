#!/usr/bin/env python3
"""Disable debug-only logging calls in AlphaInputView$3.touchEnded.

A one-for-one, register-neutral Smali substitution: replace each void
LogManager$Log.d(Object[]) invocation with 'nop'. No other instructions,
register counts, input flow or timing constants are touched.

Does not remove array construction; any speedup is hypothetical and must be
validated on device. Fails closed if baseline bytecode doesn't match.
"""
from pathlib import Path
import re
import sys

MARKER = "# RDR_TAP_RELEASE_LOG_NOP_2026"
METHOD = re.compile(
    r"(?m)^[ \t]*\.method public touchEnded"
    r"\(IILcom/nuance/input/swypecorelib/KeyType;ZZFFI\)V[ \t]*$")
LOG = re.compile(
    r"(?m)^([ \t]*)invoke-(?:virtual|interface)(?:/range)? "
    r"(\{[^\n]*\}), "
    r"Lcom/nuance/swype/util/LogManager\$Log;->d"
    r"\(\[Ljava/lang/Object;\)V[ \t]*$"
)

def patch_text(text):
    if MARKER in text:
        raise ValueError("Already patched")
    matches = list(METHOD.finditer(text))
    if len(matches) != 1:
        raise ValueError("Expected exactly one touchEnded method")
    start = matches[0].end()
    end = text.find(".end method", start)
    if end == -1:
        raise ValueError("touchEnded missing end")
    body = text[start:end]
    out, n = LOG.subn(lambda m: m.group(1)+"nop  "+MARKER, body)
    # Exact baseline audit found 7 debug log invocations in touchEnded.
    if n != 7:
        raise ValueError(f"Expected 7 debug calls in real baseline, got {n}")
    # Rewriting invokes only. There are no move-result instructions because
    # Log.d returns void.
    return text[:start] + out + text[end:]

def main(decoded):
    matches = list(decoded.glob(
        "smali*/com/nuance/swype/input/AlphaInputView$3.smali"))
    if len(matches) != 1:
        raise SystemExit(f"Expected one AlphaInputView$3 class, got {len(matches)}")
    p = matches[0]
    source = p.read_text(encoding="utf-8")
    updated = patch_text(source)
    p.write_text(updated, encoding="utf-8")
    print("PASS: disabled only 7 debug Log.d invokes within tap release; registers and input flow unchanged")

if __name__ == "__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Usage: patch_tap_release_logs.py <decoded-apk-dir>")
    main(Path(sys.argv[1]))
