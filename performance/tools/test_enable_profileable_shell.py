#!/usr/bin/env python3
"""Profileable manifest patch only; asserts original tree unchanged otherwise."""
import xml.etree.ElementTree as ET
from enable_profileable_shell import patch_text
A="{http://schemas.android.com/apk/res/android}"
raw="""<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.nuance.swype.dtc">
    <uses-permission android:name="android.permission.INTERNET"/>
    <application android:label="Swype" android:allowBackup="true">
        <service android:name=".SwypeInputMethod" android:exported="true"/>
        <provider android:name=".KlipyGifStreamProvider" android:exported="false"/>
    </application>
</manifest>"""
modified=patch_text(raw)
after=ET.fromstring(modified)
before=ET.fromstring(raw)
assert after.find("application/profileable").attrib=={A+"shell":"true"}
app=after.find("application")
app.remove(app.find("profileable"))
def normalized(node):
    return (node.tag, tuple(sorted(node.attrib.items())), (node.text or "").strip(),
            tuple(normalized(child) for child in node))
assert normalized(after)==normalized(before)
assert before.find("application/profileable") is None
for bad in [
   raw.replace("<application",'<application android:debuggable="true"'),
   raw.replace("</application>",'<profileable android:shell="true"/></application>'),
   raw.replace("<application", "<components"),
]:
    try:
        patch_text(bad)
        raise AssertionError("Unexpected manifest accepted")
    except (ValueError, ET.ParseError):
        pass
print("PASS: profileable only, no debugging, unchanged existing provider/service and package")
