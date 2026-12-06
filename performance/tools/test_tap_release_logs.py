#!/usr/bin/env python3
"""Prove only expected debug invocation instructions get replaced with nop."""
from patch_tap_release_logs import MARKER, patch_text
TOUCH = ".method public touchEnded(IILcom/nuance/input/swypecorelib/KeyType;ZZFFI)V\n" \
        "    .locals 10\n" + \
        "".join("    invoke-virtual {v0, v1}, Lcom/nuance/swype/util/LogManager$Log;->d([Ljava/lang/Object;)V\n"
                for _ in range(9)) + \
        "    invoke-virtual {v0, v1}, Lcom/nuance/swype/input/AlphaInputView;->onTouchEnded(IIFFI)V\n" + \
        "    return-void\n.end method\n"
SOURCE = ".class public Lcom/nuance/swype/input/AlphaInputView$3;\n.super Ljava/lang/Object;\n" + \
         TOUCH + \
         ".method public untouched()V\n    .locals 1\n    return-void\n.end method\n"
updated = patch_text(SOURCE)
assert updated.count(MARKER) == 9
assert updated.count("    nop  "+MARKER) == 9
assert ".locals 10" in updated
assert "invoke-virtual {v0, v1}, Lcom/nuance/swype/input/AlphaInputView;->onTouchEnded(IIFFI)V" in updated
assert ".method public untouched()V\n    .locals 1\n    return-void\n.end method" in updated
# Exact reverse replacement proves byte-identical source for all other instructions.
reconstructed=updated.replace("nop  "+MARKER,
   "invoke-virtual {v0, v1}, Lcom/nuance/swype/util/LogManager$Log;->d([Ljava/lang/Object;)V")
assert reconstructed == SOURCE
for bad in [
    SOURCE.replace("LogManager$Log;->d","LogManager$Log;->i",1),
    SOURCE.replace(".method public touchEnded", ".method private touchEnded",1),
    updated,
]:
    try:
        patch_text(bad)
        raise AssertionError("Unexpected baseline accepted")
    except ValueError:
        pass
print("PASS: exact debug-only nop replacement, 9 sites, zero altered registers/control flow")
