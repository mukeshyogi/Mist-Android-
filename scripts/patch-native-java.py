#!/usr/bin/env python3
"""Upgrade existing MistMediaPlugin/Helper in the checked-out Android source.
Keep the custom scanner and media session from the user's working build intact.
Fail on unexpected source rather than silently ship a nonworking APK.
"""
from pathlib import Path
base=Path('android/app/src/main/java/com/mist/player')
plugin=base/'MistMediaPlugin.java'
helper=base/'MistMediaHelper.java'
assert plugin.is_file() and helper.is_file(), 'Existing Mist media plugin missing'
p=plugin.read_text()
h=helper.read_text()

def once(s, old, new, label):
    if new in s: return s
    if s.count(old)!=1: raise RuntimeError('Patch failed: '+label+' (count='+str(s.count(old))+')')
    return s.replace(old,new,1)

p=once(p,'private MistMediaHelper helper;', 'private MistMediaHelper helper;', 'no-op')
p=once(p,'helper.updateNotification(title, artist, playing, position, duration);',
       'helper.updateNotification(title, artist, playing, position, duration, call.getString("mediaId", ""));','pass artwork ID')
if 'requestNotifications(PluginCall call)' not in p:
    anchor='    @PluginMethod\n    public void stop(PluginCall call) {'
    new='''    @PluginMethod
    public void requestNotifications(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33 || getPermissionState("notify13") == PermissionState.GRANTED) {
            call.resolve(); return;
        }
        requestPermissionForAlias("notify13", call, "onNotificationPermission");
    }

    @PermissionCallback
    private void onNotificationPermission(PluginCall call) {
        JSObject reply = new JSObject();
        reply.put("granted", getPermissionState("notify13") == PermissionState.GRANTED);
        call.resolve(reply);
    }

'''+anchor
    p=once(p,anchor,new,'request notifications method')
    old='@Permission(strings = { Manifest.permission.READ_EXTERNAL_STORAGE }, alias = "audioLegacy")'
    new='@Permission(strings = { Manifest.permission.READ_EXTERNAL_STORAGE }, alias = "audioLegacy"),\n    @Permission(strings = { Manifest.permission.POST_NOTIFICATIONS }, alias = "notify13")'
    p=once(p,old,new,'notification permission declaration')

imports='''import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.media.MediaMetadataRetriever;
import android.content.ContentUris;
import android.net.Uri;
import android.provider.MediaStore;
'''
if 'import android.graphics.Bitmap;' not in h:
    h=once(h,'import android.app.Notification;', 'import android.app.Notification;\n'+imports.rstrip(), 'artwork imports')

h=once(h,'public void updateNotification(String title, String artist, boolean playing, int position, int duration) {',
 '''public void updateNotification(String title, String artist, boolean playing, int position, int duration, String mediaId) {
        Bitmap artwork = artworkFor(mediaId);''', 'artwork signature')

h=once(h, '''session.setMetadata(new MediaMetadataCompat.Builder()
            .putString(MediaMetadataCompat.METADATA_KEY_TITLE, title)
            .putString(MediaMetadataCompat.METADATA_KEY_ARTIST, artist)
            .putLong(MediaMetadataCompat.METADATA_KEY_DURATION, duration)
            .build());''',
 '''MediaMetadataCompat.Builder metadata = new MediaMetadataCompat.Builder()
            .putString(MediaMetadataCompat.METADATA_KEY_TITLE, title)
            .putString(MediaMetadataCompat.METADATA_KEY_ARTIST, artist)
            .putLong(MediaMetadataCompat.METADATA_KEY_DURATION, duration);
        if (artwork != null) metadata.putBitmap(MediaMetadataCompat.METADATA_KEY_ART, artwork);
        session.setMetadata(metadata.build());''','media session artwork')

h=once(h,'.setContentText(artist)\n', '.setContentText(artist)\n            .setLargeIcon(artwork)\n', 'notification cover')
h=once(h, '''try { nm.notify(NOTIF_ID, n); } catch (SecurityException ignored) {}''',
'''try { nm.notify(NOTIF_ID, n); } catch (SecurityException ignored) {}
        if (playing) MistPlaybackService.start(ctx, n);
        else MistPlaybackService.stop(ctx);''','foreground service lifecycle')
h=once(h, 'session.setPlaybackState(new PlaybackStateCompat.Builder().setState(PlaybackStateCompat.STATE_STOPPED, 0, 1.0f).build());',
 '''MistPlaybackService.stop(ctx);
        session.setPlaybackState(new PlaybackStateCompat.Builder().setState(PlaybackStateCompat.STATE_STOPPED, 0, 1.0f).build());''','service stop')

if 'private Bitmap artworkFor(String mediaId)' not in h:
    marker='    public void updateNotification(String title, String artist, boolean playing, int position, int duration, String mediaId) {'
    block='''    private String lastArtId = null;
    private Bitmap lastArtwork = null;

    private Bitmap artworkFor(String mediaId) {
        if (mediaId == null || !mediaId.matches("ms:[0-9]+")) return null;
        if (mediaId.equals(lastArtId)) return lastArtwork;
        lastArtId = mediaId; lastArtwork = null;
        MediaMetadataRetriever retriever = new MediaMetadataRetriever();
        try {
            long id = Long.parseLong(mediaId.substring(3));
            Uri uri = ContentUris.withAppendedId(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, id);
            retriever.setDataSource(ctx, uri);
            byte[] bytes = retriever.getEmbeddedPicture();
            if (bytes == null || bytes.length == 0 || bytes.length > 8*1024*1024) return null;
            BitmapFactory.Options options = new BitmapFactory.Options();
            options.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(bytes, 0, bytes.length, options);
            int sample = 1;
            while (options.outWidth/sample > 512 || options.outHeight/sample > 512) sample *= 2;
            options.inJustDecodeBounds = false;
            options.inSampleSize = sample;
            lastArtwork = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, options);
            return lastArtwork;
        } catch (Exception ignored) { return null; }
        finally { try { retriever.release(); } catch (Exception ignored) {} }
    }

'''+marker
    h=once(h,marker,block,'artwork function')

plugin.write_text(p)
helper.write_text(h)
print('Native plugin updated: notification permission, embedded artwork and foreground service')

# Cover-art fallback: the phone's MediaMetadataRetriever understands M4A/FLAC
# artwork and MP3 picture formats that the web-only ID3 reader cannot.
if 'import android.util.Base64;' not in h:
    h=h.replace('import android.graphics.Bitmap;', 'import android.graphics.Bitmap;\nimport android.util.Base64;', 1)
if 'public String artworkDataUri(String mediaId)' not in h:
    anchor='    private Bitmap artworkFor(String mediaId) {'
    assert h.count(anchor)==1, 'Cannot locate artworkFor() helper'
    h=h.replace(anchor, '''    public String artworkDataUri(String mediaId) {
        Bitmap art = artworkFor(mediaId);
        if (art == null) return "";
        try {
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            if (!art.compress(Bitmap.CompressFormat.JPEG, 78, out)) return "";
            byte[] image = out.toByteArray();
            if (image.length > 1200000) return "";
            return "data:image/jpeg;base64," + Base64.encodeToString(image, Base64.NO_WRAP);
        } catch (Exception ignored) { return ""; }
    }

'''+anchor,1)
if 'public void artwork(PluginCall call)' not in p:
    anchor='    @PluginMethod\n    public void stop(PluginCall call) {'
    assert p.count(anchor)==1, 'Cannot locate native plugin stop() method'
    p=p.replace(anchor, '''    @PluginMethod
    public void artwork(PluginCall call) {
        JSObject result = new JSObject();
        String id = call.getString("mediaId", "");
        result.put("data", helper == null ? "" : helper.artworkDataUri(id));
        call.resolve(result);
    }

'''+anchor,1)
plugin.write_text(p)
helper.write_text(h)
print('Native cover art retrieval enabled')
