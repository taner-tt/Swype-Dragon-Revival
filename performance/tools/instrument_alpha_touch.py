#!/usr/bin/env python3
"""Add opt-in Perfetto markers around select *existing* Swype calls.

Diagnostic only: no changed arguments, return values, timers, keyboard layout,
GIF bridge or candidate behavior. Fails closed if original smali differs.
Trace sections need "Trace debuggable applications" / atrace_apps configured
for com.nuance.swype.dtc in the system trace capture.
"""
from pathlib import Path
import re
import sys

MARKER = "# RDR_TRACE_TOUCH_2026"
CLASS = "Landroid/os/Trace;"
BEGIN = CLASS + "->beginSection(Ljava/lang/String;)V"
END = CLASS + "->endSection()V"
SPECS = {
    "AlphaInputView$3.smali": {
        "touchEnded(IILcom/nuance/input/swypecorelib/KeyType;ZZFFI)V": {
            "Lcom/nuance/input/swypecorelib/XT9CoreAlphaInput;->processStoredTouch(": "RDR.XT9.processStoredTouch",
            "Lcom/nuance/swype/input/AlphaInputView;->onTouchEnded(": "RDR.input.onTouchEnded",
            "Lcom/nuance/swype/input/AlphaInputView;->handleTrace(": "RDR.input.handleTrace",
            "Lcom/nuance/swype/input/AlphaInputView;->onText(": "RDR.input.onText",
        },
    },
    "AlphaInputView.smali": {
        "updateSuggestions(Lcom/nuance/input/swypecorelib/Candidates$Source;Z)I": {
            "Lcom/nuance/swype/input/AlphaInputView;->setSuggestions(": "RDR.suggest.setSuggestions",
            "Lcom/nuance/swype/input/CandidatesListView;->setSuggestions(": "RDR.suggest.candidatesList",
        },
    },
}
METHOD = re.compile(r"(?m)^[ \t]*\.method\b([^\n]*)\n")
END_METHOD = re.compile(r"(?m)^[ \t]*\.end method\s*$")
LOCAL = re.compile(r"(?m)^([ \t]*)\.locals ([0-9]+)([ \t]*)$")
INVOKE = re.compile(r"^[ \t]*invoke-[a-z/-]+\s+")
MOVE_RESULT = re.compile(r"^[ \t]*move-result(?:-object|-wide)?\s+")
BLANK_OR_DIRECTIVE = re.compile(r"^\s*(?:$|#)")


def instrument_method(body, calls):
    locals_match = LOCAL.search(body)
    if not locals_match or len(list(LOCAL.finditer(body))) != 1:
        raise ValueError("Method needs one .locals directive")
    old_locals = int(locals_match.group(2))
    if not 0 <= old_locals < 240:
        raise ValueError("Unexpected locals count")
    scratch = f"v{old_locals}"
    lines = body.splitlines(keepends=True)
    found = {key: 0 for key in calls}
    output = []
    i = 0
    while i < len(lines):
        line = lines[i]
        target = next((name for name in calls if name in line), None)
        if target and INVOKE.match(line) and not line.lstrip().startswith("#"):
            label = calls[target]
            output.append(f"    {MARKER} START {label}\n")
            output.append(f'    const-string {scratch}, "{label}"\n')
            output.append(f"    invoke-static/range {{{scratch} .. {scratch}}}, {BEGIN}\n")
            output.append(line)
            i += 1
            # A move-result MUST immediately follow invoke-*; preserve it.
            if i < len(lines) and MOVE_RESULT.match(lines[i]):
                output.append(lines[i])
                i += 1
            elif i < len(lines) and lines[i].lstrip().startswith("move-result"):
                raise ValueError("Unknown move-result shape")
            output.append(f"    invoke-static {{}}, {END}\n")
            output.append(f"    {MARKER} END {label}\n")
            found[target] += 1
        else:
            output.append(line)
            i += 1
    if not any(found.values()):
        raise ValueError("None of expected instrumentable calls found")
    updated = "".join(output)
    updated = LOCAL.sub(lambda m: f"{m.group(1)}.locals {old_locals + 1}{m.group(3)}", updated, count=1)
    return updated, found


def patch_source(name, original):
    if MARKER in original:
        raise ValueError("Already instrumented")
    targets = SPECS[name]
    matches = list(METHOD.finditer(original))
    updated = original
    report = []
    for m in reversed(matches):
        sig = m.group(1)
        matched = next((key for key in targets if key in sig), None)
        if not matched:
            continue
        tail = END_METHOD.search(updated, m.end())
        if tail is None:
            raise ValueError("Method end missing")
        old = updated[m.end():tail.start()]
        new, found = instrument_method(old, targets[matched])
        updated = updated[:m.end()] + new + updated[tail.start():]
        report.append({"method": sig.strip(), "sites": found})
    if len(report) != len(targets):
        raise ValueError(f"{name}: expected {len(targets)} methods, got {len(report)}")
    return updated, report


def main(decoded):
    overall = []
    for file, target in SPECS.items():
        paths = list(decoded.glob(f"smali*/com/nuance/swype/input/{file}"))
        if len(paths) != 1:
            raise SystemExit(f"Expected single {file}; found {len(paths)}")
        p = paths[0]
        original = p.read_text(encoding="utf-8")
        updated, report = patch_source(file, original)
        p.write_text(updated, encoding="utf-8")
        overall += [{"file": str(p.relative_to(decoded)), **r} for r in report]
    for item in overall:
        print("PASS:", item)
    print("DIAGNOSTIC ONLY: Tracing adds overhead; do not use as a performance benchmark.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: instrument_alpha_touch.py <apktool-decoded-dir>")
    main(Path(sys.argv[1]))
