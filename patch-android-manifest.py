#!/usr/bin/env python3
"""Idempotent injection of the Mist playback foreground service into AndroidManifest."""
from pathlib import Path
import re
p=Path('android/app/src/main/AndroidManifest.xml')
s=p.read_text(encoding='utf-8')
assert '<manifest' in s and '<application' in s, 'Unexpected Android manifest format'
permissions=['android.permission.FOREGROUND_SERVICE', 'android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK', 'android.permission.WAKE_LOCK', 'android.permission.POST_NOTIFICATIONS']
for permission in permissions:
    if 'android:name="'+permission+'"' not in s:
        s=s.replace('<application', '<uses-permission android:name="'+permission+'"/>\n    <application', 1)
if 'android:name=".MistPlaybackService"' not in s and 'android:name="com.mist.player.MistPlaybackService"' not in s:
    service='''\n        <service android:name="com.mist.player.MistPlaybackService"
                 android:enabled="true"
                 android:exported="false"
                 android:foregroundServiceType="mediaPlayback" />\n'''
    s=s.replace('</application>',service+'    </application>',1)
p.write_text(s,encoding='utf-8')
assert 'MistPlaybackService' in p.read_text()
print('AndroidManifest updated: background playback service and permissions')
