#!/usr/bin/env python3
"""Add Android's supported profileableByShell manifest child (no app bytecode edits).

For diagnostic builds only. Does not grant debuggability or export components.
Fails closed on malformed/duplicate/unexpected manifest content.
"""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ANDROID = "http://schemas.android.com/apk/res/android"
A = "{" + ANDROID + "}"
ET.register_namespace("android",ANDROID)
MARKER = "profileable"

def patch_text(text: str) -> str:
    baseline_root = ET.fromstring(text)
    root = ET.fromstring(text)
    if root.tag != "manifest":
        raise ValueError("Not an Android manifest")
    app = root.find("application")
    if app is None:
        raise ValueError("Missing application")
    if app.get(A+"debuggable") == "true":
        raise ValueError("Unexpected debuggable app; only profileableByShell authorized")
    if app.find(MARKER) is not None:
        raise ValueError("Already profileable: duplicate guard")
    p = ET.SubElement(app,MARKER)
    p.set(A+"shell","true")
    output=ET.tostring(root, encoding="unicode")
    # Verify exact mutation: after deleting profileable, original XML is structurally identical.
    check=ET.fromstring(output)
    cap=check.find("application")
    profile=cap.find(MARKER)
    if profile is None or profile.attrib != {A+"shell":"true"}:
        raise ValueError("Profileable flag not applied")
    cap.remove(profile)
    def semantic_tree(node):
        return (node.tag, tuple(sorted(node.attrib.items())),
                (node.text or "").strip(),
                tuple(semantic_tree(child) for child in node))
    if semantic_tree(check) != semantic_tree(baseline_root):
        raise ValueError("Unexpected manifest change")
    return output

def main(path: Path):
    original=path.read_text(encoding="utf-8")
    updated=patch_text(original)
    path.write_text(updated,encoding="utf-8")
    print("PASS: <profileable android:shell=\"true\"/> inside <application>; no debug, code or data changes")

if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Usage: enable_profileable_shell.py decoded/AndroidManifest.xml")
    main(Path(sys.argv[1]))
