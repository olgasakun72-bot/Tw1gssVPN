package com.tw1gss.mobile;

import static org.junit.Assert.*;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;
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

    @After public void stop() { NativeProxy.stop(); }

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
