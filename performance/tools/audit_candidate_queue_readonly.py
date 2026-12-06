#!/usr/bin/env python3
"""Read-only method/queue audit against APKTool decoded trusted TEST3.

Produces *only* diagnostic JSON; does not modify APK or smali.
"""
from pathlib import Path
import collections,json,re,sys

root=Path(sys.argv[1]); dest=Path(sys.argv[2])
mrx=re.compile(r"(?ms)^\.method[^\n]*\n.*?^\.end method\s*$")
invoke=re.compile(r"(?m)^\s*invoke-\S+\s+\{[^\n]*?\},\s*(L[^;]+;)->([^(]+)(\([^)]*\)\S*)")
target_terms=["CandidatesBuilderHandler","AlphaInputView$1","AlphaInputView$3","XT9CoreInput","AlphaInputView"]
focus_words=["getCandidates","updateSuggestions","hasPendingBuild","removePendingBuild","requestBuild","buildCandidates",
             "sendEmptyMessage","sendMessage","sendMessageDelayed","removeMessages","removeCallbacks",
             "postDelayed","handleMessage","obtainMessage","processStoredTouch","common_getSuggestions",
             "sendKeyChar","touchEnded"]
result={"purpose":"Read-only candidate queue callsite and exact method body audit","matched_classes":[],
        "exact_methods":[], "referencing_callsites":[],"counts":{}}
class_count=0;method_count=0
for path in root.glob("smali*/com/nuance/**/*.smali"):
 s=path.read_text("utf-8",errors="replace")
 cls=re.search(r"(?m)^\.class[^\n]*\s+(L[^;]+;)",s)
 if not cls:continue
 owner=cls.group(1)
 is_target=any(t in owner for t in target_terms)
 if is_target:result["matched_classes"].append({"class":owner,"path":str(path.relative_to(root))})
 class_count+=1
 for m in mrx.finditer(s):
  block=m.group(0)
  sig=block.splitlines()[0]
  method_count+=1
  calls=[a+"->"+b+c for a,b,c in invoke.findall(block)]
  focused_calls=[x for x in calls if any(t in x for t in focus_words)]
  # Capture direct queue and candidate-related callsites in all 23K methods
  if focused_calls and (is_target or any("CandidatesBuilderHandler;" in x or "getCandidates(" in x or "updateSuggestions(" in x for x in focused_calls)):
   result["referencing_callsites"].append({"owner":owner,"method":sig,
                   "path":str(path.relative_to(root)), "focus_calls":focused_calls[:35]})
  if is_target and (("CandidatesBuilderHandler" in owner) or
                    any(t in sig for t in ("handleMessage(", "updateSuggestions(","handleFunctionKey(","touchEnded(",
                            "getCandidates(","hasPendingBuild(","removePendingBuild(",
                            "displaySuggestions(", "processDeferredSuggestionUpdates(",
                            "promotingTermPunctOrSingleLetter(", "updateSelection(",
                            "displayCandidates(", "onBuildResult("))):
   lines=block.splitlines()
   result["exact_methods"].append({"owner":owner,"method":sig,"path":str(path.relative_to(root)),
          "line_count":len(lines), "body":"\n".join(lines[:950]) if len(lines)<951 else
            "\n".join(lines[:480]+["[...body shortened for report...]"]+lines[-300:])})
result["counts"]={"classes_examined":class_count,"methods_examined":method_count,"target_classes":len(result["matched_classes"]),"selected_methods":len(result["exact_methods"]),"callsite_methods":len(result["referencing_callsites"])}
dest.parent.mkdir(parents=True,exist_ok=True)
dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
print("Read-only candidate audit",result["counts"])
for x in result["matched_classes"]:
 if "CandidatesBuilderHandler" in x["class"] or "AlphaInputView$1;" in x["class"]:
  print("TARGET",x["class"],x["path"])
print("PASS: no modifications to decoded APK")
