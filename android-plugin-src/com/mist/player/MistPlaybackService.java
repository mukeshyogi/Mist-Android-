package com.mist.player;

import android.app.Notification;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/** Keeps Mist's WebView audio process running while a song is playing.
 * A foreground service is not a replacement for native audio decoding, and
 * manufacturer battery restrictions can still interrupt playback.
 */
public final class MistPlaybackService extends Service {
    public static final String ACTION_START = "com.mist.player.PLAYBACK_START";
    public static final String ACTION_STOP = "com.mist.player.PLAYBACK_STOP";
    public static final int NOTIFICATION_ID = 1001;
    private static volatile Notification currentNotification;
    private PowerManager.WakeLock wakeLock;

    static void start(Context context, Notification notification) {
        currentNotification = notification;
        Intent intent = new Intent(context, MistPlaybackService.class);
        intent.setAction(ACTION_START);
        try {
            if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(intent);
            else context.startService(intent);
        } catch (Exception ignored) { /* e.g. restricted background launch */ }
    }

    static void stop(Context context) {
        Intent intent = new Intent(context, MistPlaybackService.class);
        intent.setAction(ACTION_STOP);
        try { context.startService(intent); } catch (Exception ignored) {
            try { context.stopService(intent); } catch (Exception ignored2) {}
        }
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? ACTION_START : intent.getAction();
        if (ACTION_STOP.equals(action)) {
            releaseWakeLock();
            try { stopForeground(false); } catch (Exception ignored) {}
            stopSelf();
            return START_NOT_STICKY;
        }
        Notification n = currentNotification;
        if (n == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        try {
            startForeground(NOTIFICATION_ID, n);
            if (wakeLock == null) {
                PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
                wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "Mist::AudioPlayback");
                wakeLock.setReferenceCounted(false);
            }
            if (!wakeLock.isHeld()) wakeLock.acquire();
        } catch (Exception e) {
            releaseWakeLock();
            stopSelf();
        }
        return START_NOT_STICKY;
    }
    private void releaseWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) {
            try { wakeLock.release(); } catch (Exception ignored) {}
        }
    }
    @Override public void onDestroy() { releaseWakeLock(); super.onDestroy(); }
    @Override public IBinder onBind(Intent intent) { return null; }
}
