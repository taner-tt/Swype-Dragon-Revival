#!/usr/bin/env python3
"""Inject register-free Perfetto calls into existing Swype touch bytecode.

NO modifications to locals/registers/arguments/returns. Names and strings live
in a new helper smali class. Exit before publishing if any assumption fails.
"""
from pathlib import Path
import re
import sys

MARKER = "# RDR_TRACE_TOUCH_2026"
HELPER = "Lcom/swyperevival/trace/RdrPerfetto;"
TRACE = "Landroid/os/Trace;"
SPECS = {
    "AlphaInputView$3.smali": {
        "touchEnded(IILcom/nuance/input/swypecorelib/KeyType;ZZFFI)V": {
            "Lcom/nuance/input/swypecorelib/XT9CoreAlphaInput;->processStoredTouch(": ("xt9", "RDR.XT9.processStoredTouch"),
            "Lcom/nuance/swype/input/AlphaInputView;->onTouchEnded(": ("touchEnd", "RDR.input.onTouchEnded"),
            "Lcom/nuance/swype/input/AlphaInputView;->handleTrace(": ("trace", "RDR.input.handleTrace"),
            "Lcom/nuance/swype/input/AlphaInputView;->onText(": ("text", "RDR.input.onText"),
        },
    },
    "AlphaInputView.smali": {
        "updateSuggestions(Lcom/nuance/input/swypecorelib/Candidates$Source;Z)I": {
            "Lcom/nuance/swype/input/AlphaInputView;->setSuggestions(": ("suggest", "RDR.suggest.setSuggestions"),
        },
    },
}
METHOD = re.compile(r"(?m)^[ \t]*\.method\b([^\n]*)\n")
END_METHOD = re.compile(r"(?m)^[ \t]*\.end method\s*$")
INVOKE = re.compile(r"^[ \t]*invoke-[a-z/-]+\s+")
MOVE_RESULT = re.compile(r"^[ \t]*move-result(?:-object|-wide)?\s+")
BEGIN_END = "    invoke-static {{}}, " + HELPER + "->{}()V\n"


def helper_source():
    names = {name: label for methods in SPECS.values() for match in methods.values()
             for name, label in match.values()}
    output = [".class public final Lcom/swyperevival/trace/RdrPerfetto;\n",
              ".super Ljava/lang/Object;\n\n"]
    for name, label in names.items():
        output += [f".method public static {name}()V\n", "    .locals 1\n",
                   f'    const-string v0, "{label}"\n',
                   f"    invoke-static {{v0}}, {TRACE}->beginSection(Ljava/lang/String;)V\n",
                   "    return-void\n", ".end method\n\n"]
    output += [".method public static end()V\n", "    .locals 0\n",
               f"    invoke-static {{}}, {TRACE}->endSection()V\n",
               "    return-void\n", ".end method\n"]
    return "".join(output)


def instrument_method(body, calls):
    lines = body.splitlines(keepends=True)
    found = {name: 0 for name in calls}
    output = []
    i = 0
    while i < len(lines):
        line = lines[i]
        target = next((name for name in calls if name in line), None)
        if target and INVOKE.match(line) and not line.lstrip().startswith("#"):
            method, label = calls[target]
            output.append(f"    {MARKER} START {label}\n")
            output.append(BEGIN_END.format(method))
            output.append(line)
            i += 1
            if i < len(lines) and MOVE_RESULT.match(lines[i]):
                output.append(lines[i])
                i += 1
            output.append(BEGIN_END.format("end"))
            output.append(f"    {MARKER} END {label}\n")
            found[target] += 1
        else:
            output.append(line)
            i += 1
    if not any(found.values()):
        raise ValueError("No matching original call sites")
    return "".join(output), found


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
        if matched is None:
            continue
        end = END_METHOD.search(updated, m.end())
        if end is None:
            raise ValueError("Unterminated method")
        replacement, found = instrument_method(updated[m.end():end.start()], targets[matched])
        updated = updated[:m.end()] + replacement + updated[end.start():]
        report.append({"method": sig.strip(), "sites": found})
    if len(report) != len(targets):
        raise ValueError(f"{name}: expected {len(targets)} methods, got {len(report)}")
    return updated, report


def main(decoded):
    changes = []
    for filename in SPECS:
        paths = list(decoded.glob(f"smali*/com/nuance/swype/input/{filename}"))
        if len(paths) != 1:
            raise SystemExit(f"Expected one {filename}, found {len(paths)}")
        p = paths[0]
        updated, report = patch_source(filename, p.read_text(encoding="utf-8"))
        changes.append((p, updated, report))
    helper_file = decoded / "smali/com/swyperevival/trace/RdrPerfetto.smali"
    if helper_file.exists():
        raise SystemExit("Perfetto helper already exists")
    # Write only after ALL source files have passed the guards.
    for p, updated, report in changes:
        p.write_text(updated, encoding="utf-8")
        for entry in report:
            print("PASS", p.name, entry)
    helper_file.parent.mkdir(parents=True, exist_ok=True)
    helper_file.write_text(helper_source(), encoding="utf-8")
    print("DIAGNOSTIC ONLY: No existing register counts or input flow modified.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: instrument_alpha_touch.py <apktool-decoded-dir>")
    main(Path(sys.argv[1]))
