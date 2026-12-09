package com.tw1gss.mobile;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The bundled region list. It ships inside the APK, so "our servers" are on
 * screen at the first launch and without internet. Latency is measured with one
 * TCP handshake to the relay port and cached for the session.
 */
final class Catalogue {
    static final class Server {
        final String name;
        final String country;
        final String city;
        final String host;
        final int port;
        volatile int ping = -1;          // milliseconds, -1 = not measured

        Server(String name, String country, String city, String host, int port) {
            this.name = name;
            this.country = country;
            this.city = city;
            this.host = host;
            this.port = port;
        }

        String key() { return host + ":" + port; }
        String title() { return name.isEmpty() ? host : name; }
        String subtitle() { return host + ":" + port; }
        String glyph() {
            String code = country == null ? "" : country.trim();
            return code.length() >= 2 ? code.substring(0, 2).toUpperCase() : "?";
        }
    }

    private Catalogue() { }

    /** Reads {@code assets/servers.json}; a broken file simply yields an empty list. */
    static List<Server> load(Context context) {
        List<Server> servers = new ArrayList<>();
        StringBuilder text = new StringBuilder();
        try (InputStream stream = context.getAssets().open("servers.json");
             BufferedReader reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) text.append(line).append('\n');
        } catch (IOException error) {
            return servers;
        }
        try {
            JSONArray rows = new JSONArray(text.toString());
            for (int i = 0; i < rows.length(); i++) {
                JSONObject row = rows.optJSONObject(i);
                if (row == null) continue;
                String host = row.optString("host", "").trim();
                int port = row.optInt("port", 0);
                if (host.isEmpty() || port < 1 || port > 65535) continue;
                servers.add(new Server(row.optString("name", host),
                        row.optString("country", ""), row.optString("city", ""), host, port));
            }
        } catch (Exception error) {
            return new ArrayList<>();
        }
        return Collections.unmodifiableList(servers);
    }

    /** Measures one server in the background and reports back on the UI thread.

     Delivering the result on the main looper is what keeps the app alive:
     touching views from the pool threads is a crash, not a slow refresh. */
    static void measure(final Server server, final Callback callback) {
        POOL.submit(new Runnable() {
            @Override public void run() {
                final int ping = probe(server.host, server.port);
                server.ping = ping;
                if (callback != null) MAIN.post(new Runnable() {
                    @Override public void run() { callback.onMeasured(server, ping); }
                });
            }
        });
    }

    private static final ExecutorService POOL = Executors.newFixedThreadPool(6);
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    static int probe(String host, int port) {
        long started = System.nanoTime();
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(host, port), 1800);
            return (int) ((System.nanoTime() - started) / 1_000_000L);
        } catch (IOException error) {
            return -1;
        }
    }

    interface Callback {
        void onMeasured(Server server, int ping);
    }

    static String latencyText(int ping) {
        return ping < 0 ? "—" : ping + " ms";
    }

    /** Same thresholds as the desktop app: green, amber, pink. */
    static int latencyTone(int ping) {
        if (ping < 0) return 0;
        return ping < 90 ? 1 : (ping < 200 ? 2 : 3);
    }
}
