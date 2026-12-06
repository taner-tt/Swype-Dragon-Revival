#!/usr/bin/env python3
"""Read-only static review: synchronous calls reachable from Swype tap callbacks.

Scans only decoded smali. Produces a report; never edits APK or modifies bytecode.
A callsite is not proof of a stall; waiting requires runtime thread-state evidence.
"""
from pathlib import Path
import collections, json, re, sys

root=Path(sys.argv[1])
out=Path(sys.argv[2])
method_rx=re.compile(r"(?ms)^\.method\s+([^\n]+)\n(.*?)^\.end method\s*$")
invoke_rx=re.compile(r"(?m)^\s*invoke-\S+\s+\{[^\n]*?\},\s*(L[^;]+;)->([^(]+)(\([^)]*\)\S*)")
hot = [
 "Lcom/nuance/swype/input/AlphaInputView$3;->touchStarted",
 "Lcom/nuance/swype/input/AlphaInputView$3;->touchEnded",
 "Lcom/nuance/swype/input/AlphaInputView;->handleKey",
 "Lcom/nuance/swype/input/AlphaInputView;->sendKeyChar",
 "Lcom/nuance/swype/input/AlphaInputView;->updateSuggestions",
]
# Include only Nuance code in traverse; Java/Android APIs still appear as call edges.
classes = {}
for path in root.glob("smali*/com/nuance/**/*.smali"):
 s=path.read_text("utf-8",errors="replace")
 head=re.search(r"(?m)^\.class[^\n]*\s+(L[^;]+;)",s)
 if not head: continue
 cls=head.group(1)
 for m in method_rx.finditer(s):
  signature=m.group(1)
  mm=re.search(r"([^\s(]+)(\([^)]*\)\S*)\s*$",signature)
  if not mm: continue
  method=cls+"->"+mm.group(1)+mm.group(2)
  body=m.group(2)
  calls=[(a,b+c) for a,b,c in invoke_rx.findall(body)]
  hints=[x.strip() for x in body.splitlines() if
    any(q in x for q in ["monitor-enter","monitor-exit","->wait(","->sleep(","->join(",
     "->getTextBeforeCursor(","->getTextAfterCursor(","->getSelectedText(",
     "->getComposingRangeInEditor(","->getSelectedTextInEditor(","->commitText(",
     "->sendKeyEvent(","->setSelection(","->getCurrentInputConnection(",
     "->finishComposingText(","->beginBatchEdit(","->endBatchEdit(",
     "->getExtractedText(","->getSurroundingText("])]
  classes[method]={"signature":signature,"path":str(path.relative_to(root)),"calls":calls,"hints":hints,
                  "native":bool(re.search(r"\bnative\b",signature)),"lines":len(body.splitlines())}
def match_method(prefix):
 return sorted(k for k in classes if k.startswith(prefix+"("))
seen=set()
layers=[]
for depth, needles in enumerate([hot]):
 pass
frontier=[k for k in classes if any(k.startswith(x+"(") for x in hot)]
for depth in range(3):
 current=[]
 nextset=set()
 for method in sorted(frontier):
  if method in seen: continue
  seen.add(method)
  info=classes[method]
  current.append({
   "method":method,"file":info["path"],"lines":info["lines"],
   "native":info["native"],"synchronous_wait_candidates":info["hints"],
   "calls_to_android_input_connection":[owner+"->"+m for owner,m in info["calls"]
     if "InputConnection" in owner or owner.startswith("Landroid/os/Binder;")],
   "forward_calls":[owner+"->"+m for owner,m in info["calls"]
     if any(t in owner for t in ("XT9CoreAlphaInput","InputContextRequestHandler",
       "WordRecaptureWrapper","RecaptureHandler","AlphaInputView","InputView",
       "AppSpecificInputConnection","KeyboardViewEx","AutospaceHandler"))][:130],
  })
  for owner,name in info["calls"]:
   call=owner+"->"+name
   if call in classes and call not in seen: nextset.add(call)
 layers.append({"depth":depth,"methods":current})
 frontier=nextset
# Report transparent limitations: unresolved virtual dispatch, JNI and precise touch path branch.
report={
 "safety":"READ-ONLY static audit: no APK changes and no performance claims",
 "limits":["Smali callgraph overapproximates branches, virtual dispatch not resolved",
           "Android InputConnection remote Binder calls may block but are not individually timed",
           "Perfetto 51ms Sleeping does not reveal what object or syscall was awaited",
           "Java native XT9 internals not reachable by this smali review"],
 "totals":{"indexed_methods":len(classes),"reachable_methods":len(seen)},
 "layers":layers
}
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
for layer in layers:
 print("DEPTH",layer["depth"],"methods",len(layer["methods"]))
 for m in layer["methods"]:
  if m["synchronous_wait_candidates"] or m["calls_to_android_input_connection"]:
   print("  SYNC-CANDIDATE",m["method"],"hints",len(m["synchronous_wait_candidates"]),
         "inputConnectionCalls",len(m["calls_to_android_input_connection"]))
print("PASS read-only audit",len(seen),"reachable methods; no app patch")
