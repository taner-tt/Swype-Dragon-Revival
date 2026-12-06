#!/usr/bin/env python3
"""Read-only XT9 shared-instance / Java concurrency evidence report."""
from pathlib import Path
import json,re,sys
root=Path(sys.argv[1]);out=Path(sys.argv[2])
mr=re.compile(r"(?ms)^\.method[^\n]*\n.*?^\.end method\s*$")
info={"scope":"Static Java/Smali only; cannot establish thread safety of libSwypeCoreDTC.so",
      "constructions":[],"native_methods":[],"java_sync_methods":[],"fields":[],"calls_to_native_common":[]}
for p in root.glob("smali*/com/nuance/**/*.smali"):
 s=p.read_text("utf-8",errors="replace")
 cls=re.search(r"(?m)^\.class[^\n]*\s+(L[^;]+;)",s)
 if not cls:continue
 owner=cls.group(1)
 if any(n in owner for n in ("AlphaInputView;","CandidatesBuilderHandler;","XT9CoreInput;","XT9CoreAlphaInput;")):
  info["fields"].extend([{"owner":owner,"field":x} for x in re.findall(r"(?m)^\.field[^\n]+",s) if any(n in x for n in ("XT9Core", "CandidatesBuilderHandler","inputContext"))])
 for m in mr.finditer(s):
  lines=m.group(0).splitlines()
  head=lines[0]
  sites=[i for i,line in enumerate(lines) if any(term in line for term in
          ("CandidatesBuilderHandler;-><init>","CandidatesBuilderHandler;->build(",
           "XT9CoreInput;->common_getSuggestions(",
           "XT9CoreAlphaInput;->processStoredTouch("))]
  for i in sites:
   item={"owner":owner,"method":head,"site":lines[i].strip(),"context":"\n".join(lines[max(0,i-9):min(len(lines),i+5)])}
   if "-><init>" in lines[i]:info["constructions"].append(item)
   elif "common_getSuggestions(" in lines[i]:info["calls_to_native_common"].append(item)
   else:info.setdefault("related_invocations",[]).append(item)
  if "native " in head and ("XT9CoreInput;" in owner or "XT9CoreAlphaInput;" in owner):
   info["native_methods"].append({"owner":owner,"method":head})
  if " synchronized " in head and ("XT9CoreInput;" in owner or "XT9CoreAlphaInput;" in owner):
   info["java_sync_methods"].append({"owner":owner,"method":head})
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding="utf-8")
print("XT9 engine ownership/static concurrency: constructions",len(info["constructions"]),
      "native",len(info["native_methods"]),"Java synchronized",len(info["java_sync_methods"]))
print("PASS read-only, no app code edits")
