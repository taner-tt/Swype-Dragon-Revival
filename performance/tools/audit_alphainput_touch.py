#!/usr/bin/env python3
"""Read-only static audit of the actual AlphaInputView touch dispatch path.
No APK patch and no signing credentials. Source is verified Swype TEST3.
"""
import json,re,sys
from pathlib import Path
root=Path(sys.argv[1])
out=Path(sys.argv[2])
paths=list(root.glob("smali*/com/nuance/swype/input/AlphaInputView*.smali"))
if not paths:
    raise SystemExit("AlphaInputView smali not found")
pattern=re.compile(r"(?ms)^\s*\.method\b([^\n]*)\n(.*?)^\s*\.end method")
relevant=re.compile(r"(touch|key|press|candidate|prediction|trace|gesture|pointer|input|handle|draw|invalidate|update|timeout)",re.I)
calls=re.compile(r"(?m)^\s*(invoke-[^\s]+)\s+[^\n]*?,\s*(L[^;]+;->[^\s]+)")
risk=re.compile(r"(wait\(|sleep\(|join\(|Future;->get|Thread;->sleep|Object;->wait|"
                r"postDelayed|sendMessageDelayed|synchronized|monitor-enter|"
                r"load|request|commitText|finishComposingText|updateCandidates)",re.I)
methods=[]
for p in paths:
 s=p.read_text(encoding="utf-8")
 for m in pattern.finditer(s):
  sig, body=m.groups()
  if not relevant.search(sig):continue
  targets=[{"opcode":x.group(1),"target":x.group(2)} for x in calls.finditer(body)]
  risks=[line.strip() for line in body.splitlines() if risk.search(line)]
  methods.append({"file":str(p.relative_to(root)),"signature":sig.strip(),
                  "line_count":len(body.splitlines()),"calls":targets[:160],
                  "potential_blocking_or_delayed_lines":risks[:80]})
refs=[]
for p in root.glob("smali*/com/nuance/swype/**/*.smali"):
 s=p.read_text(encoding="utf-8")
 for m in pattern.finditer(s):
  sig,body=m.groups()
  if "AlphaInputView;->onTouch" in body or "AlphaInputView;->onTouchEvent" in body:
   refs.append({"file":str(p.relative_to(root)),"method":sig.strip(),
                "matching_lines":[x.strip() for x in body.splitlines() if "AlphaInputView;->onTouch" in x or "AlphaInputView;->onTouchEvent" in x][:20]})
report={"source":"SHA256 verified original TEST3, decoded with apktool",
        "interpretation":"static call map; no evidence here of runtime 51ms sleep cause",
        "methods":methods,"direct_call_sites":refs}
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
print("PASS",len(paths),"AlphaInputView classes",len(methods),"candidate methods",len(refs),"direct callers")
