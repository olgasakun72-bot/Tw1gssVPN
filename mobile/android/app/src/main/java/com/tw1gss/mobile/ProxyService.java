package com.tw1gss.mobile;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;

public final class ProxyService extends Service {
    public static final String ACTION_START = "com.tw1gss.mobile.START";
    public static final String ACTION_STOP = "com.tw1gss.mobile.STOP";
    private static final String CHANNEL = "proxy";
    static volatile int lastError = 0;
    static volatile int activePort = 0;

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, getString(R.string.channel), NotificationManager.IMPORTANCE_LOW));
    }

    private Notification notification() {
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Intent stop = new Intent(this, ProxyService.class).setAction(ACTION_STOP);
        PendingIntent stopIntent = PendingIntent.getService(this, 1, stop, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle(getString(R.string.app_name))
                .setContentText(getString(R.string.notification))
                .setStyle(new Notification.BigTextStyle().bigText(getString(R.string.notification)))
                .setContentIntent(open).setOngoing(true)
                .addAction(new Notification.Action.Builder(null, getString(R.string.stop), stopIntent).build())
                .build();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || ACTION_STOP.equals(intent.getAction())) {
            NativeProxy.stop();
            activePort = 0;
            lastError = 0;
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!ACTION_START.equals(intent.getAction())) { stopSelf(); return START_NOT_STICKY; }
        startForeground(1, notification());
        if (!NativeProxy.isRunning()) {
            int port = intent.getIntExtra("port", 0);
            String relayHost = intent.getStringExtra("relay_host");
            int relayPort = intent.getIntExtra("relay_port", 0);
            int result = NativeProxy.startWithRelay(port, intent.getBooleanExtra("split", false),
                    relayHost == null ? "" : relayHost, relayPort);
            lastError = result;
            activePort = result == 0 ? port : 0;
            if (result != 0) {
                stopForeground(STOP_FOREGROUND_REMOVE);
                stopSelf();
            }
        }
        return START_NOT_STICKY;
    }

    @Override public void onDestroy() {
        NativeProxy.stop();
        activePort = 0;
        super.onDestroy();
    }
    @Override public IBinder onBind(Intent intent) { return null; }
}
