#!/usr/bin/env python3
"""Read-only timing analysis of the verified TEST3 Swype APK.

No APK modifications. Finds relevant delayed UI callbacks and timing constants,
then groups them by actual classes/methods for targeted review before any patch.
"""
from pathlib import Path
import re
import sys
import json

root = Path(sys.argv[1])
output = Path(sys.argv[2])
if not root.is_dir():
    raise SystemExit("Expected decoded apktool directory")

target_names = {
    "KeyboardViewEx", "InputView", "IME", "SwypeInputView",
    "CandidatesListView", "CandidateView", "FunctionBar",
}
pattern = re.compile(
    r"(?i)(postDelayed|sendMessageDelayed|sendEmptyMessageDelayed|"
    r"longPress|long_press|keyPreview|key_preview|popupPreview|"
    r"previewPopup|dismissPopup|hidePreview|"
    r"tapTimeout|multiTap|debounce|"
    r"delayMillis|repeatInterval|refreshCandidates)"
)
methods = re.compile(r"(?ms)^\\s*\\.method\\b([^\\n]*)\\n(.*?)^\\s*\\.end method")
results = []
candidates = 0
for path in sorted(root.glob("smali*/com/nuance/swype/**/*.smali")):
    if path.stem not in target_names and not re.search(
            r"(?i)(keyboard|candidate|preview|popup|touch|tap)", path.stem):
        continue
    candidates += 1
    data = path.read_text(encoding="utf-8")
    for match in methods.finditer(data):
        sig, body = match.groups()
        lines = body.splitlines()
        hits = [i for i, line in enumerate(lines) if pattern.search(line)]
        if not hits and not pattern.search(sig):
            continue
        windows = []
        for i in hits[:12]:
            begin = max(0, i - 5)
            finish = min(len(lines), i + 6)
            windows.append({"line": i + 1, "context": "\\n".join(lines[begin:finish])[:1800]})
        results.append({"class": str(path.relative_to(root)),
                        "signature": sig.strip(), "matches": windows})
resources = []
for path in sorted(root.glob("res/values*/**/*.xml")):
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeError:
        continue
    for m in re.finditer(r"(?im)^.{0,180}(?:long_press|longpress|preview|popup|debounce|delay|timeout|multitap).{0,180}$", text):
        resources.append({"file": str(path.relative_to(root)), "line": m.group(0)[:360]})
report = {
    "purpose": "Read-only performance investigation, not a latency measurement",
    "classes_scanned": candidates,
    "method_matches": len(results),
    "methods": results[:250],
    "resource_matches": resources[:200],
}
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("PASS: analyzed", candidates, "classes and", len(results), "methods;", len(resources), "resource matches")
print("Saved", output, "bytes", output.stat().st_size)
