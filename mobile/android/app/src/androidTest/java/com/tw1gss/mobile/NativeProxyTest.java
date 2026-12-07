package com.tw1gss.mobile;

import static org.junit.Assert.*;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.core.app.ActivityScenario;
import androidx.test.platform.app.InstrumentationRegistry;
import android.content.Context;
import android.content.ClipboardManager;
import android.content.Intent;
import android.os.Build;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;
import java.util.concurrent.atomic.AtomicBoolean;
import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public final class NativeProxyTest {
    private byte[] read(InputStream in, int n) throws Exception {
        byte[] data = new byte[n]; int offset = 0;
        while (offset < n) {
            int count = in.read(data, offset, n - offset);
            if (count < 0) throw new IllegalStateException("Unexpected EOF");
            offset += count;
        }
        return data;
    }

    @After public void stop() {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        context.stopService(new Intent(context, ProxyService.class));
        NativeProxy.stop();
    }

    @Test public void foregroundServiceStartsAndStopsFromActivity() throws Exception {
        if (Build.VERSION.SDK_INT >= 33) {
            InstrumentationRegistry.getInstrumentation().getUiAutomation()
                .executeShellCommand("pm grant com.tw1gss.mobile android.permission.POST_NOTIFICATIONS").close();
        }
        int proxyPort;
        try (ServerSocket reservation = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            proxyPort = reservation.getLocalPort();
        }
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                assertFalse(activity.findViewById(R.id.proxy_copy).isEnabled());
                ((EditText)activity.findViewById(R.id.port_entry)).setText(String.valueOf(proxyPort));
                ((Button)activity.findViewById(R.id.proxy_toggle)).performClick();
            });
            long deadline = System.currentTimeMillis() + 10000;
            while (!NativeProxy.isRunning() && System.currentTimeMillis() < deadline) Thread.sleep(50);
            assertTrue("Foreground service did not start", NativeProxy.isRunning());
            AtomicBoolean copyEnabled = new AtomicBoolean();
            deadline = System.currentTimeMillis() + 10000;
            while (!copyEnabled.get() && System.currentTimeMillis() < deadline) {
                scenario.onActivity(activity -> copyEnabled.set(activity.findViewById(R.id.proxy_copy).isEnabled()));
                if (!copyEnabled.get()) Thread.sleep(50);
            }
            assertTrue("Copy button did not become enabled", copyEnabled.get());
            scenario.onActivity(activity -> {
                ((Button) activity.findViewById(R.id.proxy_copy)).performClick();
                ClipboardManager clipboard = (ClipboardManager) activity.getSystemService(Context.CLIPBOARD_SERVICE);
                assertNotNull(clipboard.getPrimaryClip());
                assertEquals("127.0.0.1:" + proxyPort, clipboard.getPrimaryClip().getItemAt(0).getText().toString());
            });
            try (Socket socket = new Socket("127.0.0.1", proxyPort)) {
                socket.setSoTimeout(5000);
                socket.getOutputStream().write(new byte[]{5, 1, 0});
                assertArrayEquals(new byte[]{5, 0}, read(socket.getInputStream(), 2));
            }
            scenario.onActivity(activity -> ((Button)activity.findViewById(R.id.proxy_toggle)).performClick());
            deadline = System.currentTimeMillis() + 10000;
            while (NativeProxy.isRunning() && System.currentTimeMillis() < deadline) Thread.sleep(50);
            assertFalse("Foreground service did not stop", NativeProxy.isRunning());
            deadline = System.currentTimeMillis() + 10000;
            while (copyEnabled.get() && System.currentTimeMillis() < deadline) {
                scenario.onActivity(activity -> copyEnabled.set(activity.findViewById(R.id.proxy_copy).isEnabled()));
                if (copyEnabled.get()) Thread.sleep(50);
            }
            assertFalse("Copy button remained enabled", copyEnabled.get());
        }
    }

    @Test public void capsuleShowsRegionTimeAndSpeed() {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                TextView region = activity.findViewById(R.id.capsule_region);
                TextView time = activity.findViewById(R.id.capsule_time);
                TextView speed = activity.findViewById(R.id.capsule_speed);
                assertNotNull("capsule must show the region", region);
                assertNotNull("capsule must show the time", time);
                assertNotNull("capsule must show the speed", speed);
                assertTrue(time.getText().toString().matches("\\d{2}:\\d{2}:\\d{2}"));
                assertTrue(speed.getText().toString().length() > 0);
            });
        }
    }

    @Test public void bundledCatalogueIsNeverEmpty() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        java.lang.reflect.Method load = Class.forName("com.tw1gss.mobile.Catalogue")
                .getDeclaredMethod("load", Context.class);
        load.setAccessible(true);
        java.util.List<?> servers = (java.util.List<?>) load.invoke(null, context);
        assertTrue("our servers must ship inside the APK", servers.size() >= 50);
    }

    @Test public void forwardsLocalSocksTcp() throws Exception {
        try (ServerSocket target = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
             ServerSocket reservation = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            int proxyPort = reservation.getLocalPort();
            reservation.close();
            target.setSoTimeout(5000);
            AtomicReference<Throwable> failure = new AtomicReference<>();
            Thread echo = new Thread(() -> {
                try (Socket socket = target.accept()) {
                    socket.setSoTimeout(5000);
                    byte[] message = read(socket.getInputStream(), 5);
                    assertArrayEquals("hello".getBytes(StandardCharsets.US_ASCII), message);
                    socket.getOutputStream().write("world".getBytes(StandardCharsets.US_ASCII));
                } catch (Throwable error) { failure.set(error); }
            });
            echo.start();
            assertEquals(0, NativeProxy.start(proxyPort, true));
            assertTrue(NativeProxy.isRunning());
            try (Socket client = new Socket("127.0.0.1", proxyPort)) {
                client.setSoTimeout(5000);
                OutputStream out = client.getOutputStream(); InputStream in = client.getInputStream();
                out.write(new byte[]{5, 1, 0});
                assertArrayEquals(new byte[]{5, 0}, read(in, 2));
                int port = target.getLocalPort();
                out.write(new byte[]{5, 1, 0, 1, 127, 0, 0, 1, (byte)(port >> 8), (byte)port});
                assertEquals(0, read(in, 10)[1]);
                out.write("hello".getBytes(StandardCharsets.US_ASCII));
                assertEquals("world", new String(read(in, 5), StandardCharsets.US_ASCII));
            }
            echo.join(6000);
            assertFalse(echo.isAlive());
            if (failure.get() != null) throw new AssertionError(failure.get());
        }
    }
}
