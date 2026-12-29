#!/usr/bin/env python3
# Deliver Android system Back to the Mist UI without finishing BridgeActivity.
from pathlib import Path
path=Path('android/app/src/main/java/com/mist/player/MainActivity.java')
assert path.is_file(), 'MainActivity.java missing'
s=path.read_text()
if 'mist-android-back' in s:
    print('Mist Android Back already installed')
else:
    anchor='super.onCreate(savedInstanceState);'
    assert s.count(anchor)==1, 'Cannot safely locate MainActivity onCreate()'
    if 'import androidx.activity.OnBackPressedCallback;' not in s:
        s=s.replace('import android.os.Bundle;', 'import android.os.Bundle;\nimport androidx.activity.OnBackPressedCallback;', 1)
    addition='''
        // Always return to the in-app screen history before Android can finish the Activity.
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override public void handleOnBackPressed() {
                if (getBridge() != null && getBridge().getWebView() != null) {
                    getBridge().getWebView().evaluateJavascript(
                        "window.dispatchEvent(new Event('mist-android-back'))", null);
                } else {
                    // Only fall back to Android Back if the WebView is not available.
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                    setEnabled(true);
                }
            }
        });
'''
    s=s.replace(anchor,anchor+addition,1)
    path.write_text(s)
    print('Installed Android Back dispatcher')
