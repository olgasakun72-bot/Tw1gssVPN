package com.tw1gss.mobile;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Phone layout of Tw1gss: the capsule (Region | Time | Speed), one round
 * connect button, and four short screens. Everything is drawn with plain views so
 * the APK stays small and works on Android 8+.
 */
public final class MainActivity extends Activity {
    // Violet palette shared with the desktop app.
    private static final int BACKGROUND = Color.rgb(16, 0, 43);
    private static final int CARD = Color.rgb(36, 0, 70);
    private static final int LIFT = Color.rgb(45, 10, 82);
    private static final int BORDER = Color.rgb(60, 9, 108);
    private static final int WHITE = Color.rgb(245, 237, 255);
    private static final int MUTED = Color.rgb(185, 163, 214);
    private static final int DIM = Color.rgb(141, 118, 173);
    private static final int ACCENT = Color.rgb(199, 125, 255);
    private static final int ACCENT_SOFT = Color.rgb(224, 170, 255);
    private static final int GREEN = Color.rgb(94, 242, 176);
    private static final int AMBER = Color.rgb(255, 199, 102);
    private static final int PINK = Color.rgb(255, 107, 157);

    private final Handler handler = new Handler(Looper.getMainLooper());
    private SharedPreferences prefs;
    private List<Catalogue.Server> servers = new ArrayList<>();
    private String selectedKey = "";

    private TextView dockRegion, dockTime, dockSpeed, dockDot;
    private LinearLayout screenHost, dock, serverList, pingStatus;
    private Button power;
    private TextView powerLabel, powerSub, statusLine;
    private EditText portEntry, search;
    private String page = "home";
    private long connectedAt = 0L;
    private long lastBytes = 0L;
    private long lastSample = 0L;
    private double speed = 0;
    private boolean active;

    private static final String[] PAGES = {"home", "servers", "settings", "help"};
    private static final int[] TAB_LABELS = {R.string.tab_home, R.string.tab_servers,
            R.string.tab_settings, R.string.tab_help};

    private int dp(int value) { return (int) (value * getResources().getDisplayMetrics().density + .5f); }

    private GradientDrawable shape(int color, int radius, int strokeColor) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radius));
        if (strokeColor != 0) drawable.setStroke(dp(1), strokeColor);
        return drawable;
    }

    private TextView label(int textId, float size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(textId);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        return view;
    }

    private LinearLayout card(LinearLayout parent, int topMargin) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(18), dp(16), dp(18), dp(16));
        box.setBackground(shape(CARD, 20, BORDER));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(topMargin);
        parent.addView(box, params);
        return box;
    }

    private Button pillButton(int label, boolean primary) {
        Button view = new Button(this);
        view.setText(label);
        view.setAllCaps(false);
        view.setTextSize(15);
        view.setTypeface(null, Typeface.BOLD);
        view.setTextColor(primary ? BACKGROUND : WHITE);
        view.setMinHeight(dp(48));
        view.setBackground(new RippleDrawable(ColorStateList.valueOf(ACCENT),
                shape(primary ? ACCENT : LIFT, 14, primary ? 0 : BORDER), null));
        return view;
    }

    private void addFullWidth(LinearLayout parent, View view, int topMargin) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(topMargin);
        parent.addView(view, params);
    }

    private EditText field(String value, int inputType) {
        EditText view = new EditText(this);
        view.setText(value);
        view.setTextColor(WHITE);
        view.setHintTextColor(DIM);
        view.setTextSize(15);
        view.setInputType(inputType);
        view.setSingleLine(true);
        view.setPadding(dp(12), dp(10), dp(12), dp(10));
        view.setBackground(shape(BACKGROUND, 12, BORDER));
        return view;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getPreferences(MODE_PRIVATE);
        getWindow().setStatusBarColor(BACKGROUND);
        getWindow().setNavigationBarColor(BACKGROUND);
        servers = Catalogue.load(this);
        selectedKey = prefs.getString("server", "");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BACKGROUND);
        root.setFitsSystemWindows(true);

        root.addView(capsule(), new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        screenHost = new LinearLayout(this);
        screenHost.setOrientation(LinearLayout.VERTICAL);
        root.addView(screenHost, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        dock = bottomDock();
        root.addView(dock, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(root);
        showPage("home");
    }

    /* ------------------------------------------------------------- capsule */
    private LinearLayout capsuleCell(int labelId, TextView value, int weight) {
        LinearLayout cell = new LinearLayout(this);
        cell.setOrientation(LinearLayout.VERTICAL);
        cell.setGravity(Gravity.CENTER);
        cell.setPadding(dp(8), dp(6), dp(8), dp(6));
        cell.addView(label(labelId, 9.5f, DIM, true));
        cell.addView(value, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        cell.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, weight));
        return cell;
    }

    private LinearLayout capsule() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(6), dp(4), dp(6), dp(4));
        bar.setBackground(shape(LIFT, 26, BORDER));

        LinearLayout region = new LinearLayout(this);
        region.setOrientation(LinearLayout.HORIZONTAL);
        region.setGravity(Gravity.CENTER);
        region.setPadding(dp(10), dp(6), dp(10), dp(6));
        dockDot = new TextView(this);
        dockDot.setText("●");
        dockDot.setTextSize(10);
        dockDot.setTextColor(DIM);
        region.addView(dockDot);
        LinearLayout regionText = new LinearLayout(this);
        regionText.setOrientation(LinearLayout.VERTICAL);
        regionText.setPadding(dp(6), 0, 0, 0);
        regionText.addView(label(R.string.cell_region, 9.5f, DIM, true));
        dockRegion = new TextView(this);
        dockRegion.setText(sR(R.string.region_none));
        dockRegion.setTextColor(WHITE);
        dockRegion.setTextSize(13);
        dockRegion.setTypeface(null, Typeface.BOLD);
        dockRegion.setSingleLine(true);
        dockRegion.setMaxWidth(dp(120));
        dockRegion.setId(R.id.capsule_region);
        regionText.addView(dockRegion);
        region.addView(regionText);
        region.setOnClickListener(v -> showPage("servers"));
        bar.addView(region, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1.25f));

        dockTime = new TextView(this);
        dockTime.setText("00:00:00");
        dockTime.setTextColor(ACCENT_SOFT);
        dockTime.setTextSize(13);
        dockTime.setTypeface(null, Typeface.BOLD);
        dockTime.setId(R.id.capsule_time);
        bar.addView(capsuleCell(R.string.cell_time, dockTime, 1f));

        dockSpeed = new TextView(this);
        dockSpeed.setText(sR(R.string.speed_off));
        dockSpeed.setTextColor(ACCENT_SOFT);
        dockSpeed.setTextSize(13);
        dockSpeed.setTypeface(null, Typeface.BOLD);
        dockSpeed.setId(R.id.capsule_speed);
        bar.addView(capsuleCell(R.string.cell_speed, dockSpeed, 1f));
        return bar;
    }

    private String sR(int id) { return getString(id); }

    /* ---------------------------------------------------------------- dock */
    private LinearLayout bottomDock() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setPadding(dp(6), dp(6), dp(6), dp(6));
        bar.setBackground(shape(LIFT, 22, BORDER));
        for (int i = 0; i < PAGES.length; i++) {
            Button item = pillButton(TAB_LABELS[i], false);
            item.setBackground(new RippleDrawable(ColorStateList.valueOf(ACCENT), shape(0, 14, 0), null));
            item.setTextColor(MUTED);
            item.setTextSize(11);
            item.setMinHeight(dp(44));
            final String target = PAGES[i];
            item.setOnClickListener(v -> showPage(target));
            item.setTag(target);
            bar.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
        return bar;
    }

    private void showPage(String target) {
        page = target;
        for (int i = 0; i < dock.getChildCount(); i++) {
            View item = dock.getChildAt(i);
            boolean current = target.equals(item.getTag());
            ((Button) item).setTextColor(current ? ACCENT_SOFT : MUTED);
        }
        screenHost.removeAllViews();
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(false);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(18), dp(14), dp(18), dp(18));
        scroll.addView(column);
        screenHost.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        if ("home".equals(target)) homePage(column);
        else if ("servers".equals(target)) serversPage(column);
        else if ("settings".equals(target)) settingsPage(column);
        else helpPage(column);
        refresh();
    }

    /* ---------------------------------------------------------------- home */
    private void homePage(LinearLayout column) {
        TextView title = label(R.string.app_name, 22, WHITE, true);
        column.addView(title);
        column.addView(label(R.string.mobile_subtitle, 10, ACCENT, true));

        FrameLayout wrap = new FrameLayout(this);
        LinearLayout.LayoutParams wrapParams = new LinearLayout.LayoutParams(dp(210), dp(210));
        wrapParams.gravity = Gravity.CENTER_HORIZONTAL;
        wrapParams.topMargin = dp(14);
        column.addView(wrap, wrapParams);

        View glow = new View(this);
        GradientDrawable halo = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.argb(90, 157, 78, 221), Color.argb(0, 157, 78, 221)});
        halo.setShape(GradientDrawable.OVAL);
        glow.setBackground(halo);
        wrap.addView(glow, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        FrameLayout.LayoutParams buttonParams = new FrameLayout.LayoutParams(dp(168), dp(168));
        buttonParams.gravity = Gravity.CENTER;
        power = pillButton(R.string.power_connect, true);
        power.setId(R.id.proxy_toggle);
        power.setTextSize(17);
        power.setCompoundDrawablesWithIntrinsicBounds(0, android.R.drawable.presence_offline, 0, 0);
        power.setCompoundDrawablePadding(dp(6));
        power.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.rgb(123, 44, 191)),
                shape(ACCENT, 100, ACCENT_SOFT), null));
        power.setOnClickListener(v -> toggleProxy());
        wrap.addView(power, buttonParams);

        powerLabel = new TextView(this);
        powerLabel.setText(R.string.power_connect);
        powerLabel.setTextColor(WHITE);
        powerLabel.setTextSize(16);
        powerLabel.setTypeface(null, Typeface.BOLD);
        powerLabel.setGravity(Gravity.CENTER);
        FrameLayout.LayoutParams labelParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        labelParams.gravity = Gravity.CENTER;
        labelParams.topMargin = dp(20);
        wrap.addView(powerLabel, labelParams);

        powerSub = new TextView(this);
        powerSub.setText("SOCKS5 · " + prefs.getString("port", "1080"));
        powerSub.setTextColor(Color.argb(200, 16, 0, 43));
        powerSub.setTextSize(11);
        powerSub.setGravity(Gravity.CENTER);
        FrameLayout.LayoutParams subParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        subParams.gravity = Gravity.CENTER;
        subParams.topMargin = dp(44);
        wrap.addView(powerSub, subParams);

        statusLine = new TextView(this);
        statusLine.setText(R.string.state_off);
        statusLine.setTextSize(13);
        statusLine.setGravity(Gravity.CENTER);
        statusLine.setTextColor(MUTED);
        statusLine.setId(R.id.proxy_status);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        statusParams.topMargin = dp(12);
        column.addView(statusLine, statusParams);

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        Button copy = pillButton(R.string.servers_own, false);
        copy.setId(R.id.proxy_copy);
        copy.setText(R.string.copy_address);
        copy.setOnClickListener(v -> copyAddress());
        actions.addView(copy, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button choose = pillButton(R.string.servers_own, false);
        choose.setId(R.id.proxy_choose);
        LinearLayout.LayoutParams chooseParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        chooseParams.leftMargin = dp(8);
        choose.setOnClickListener(v -> showPage("servers"));
        actions.addView(choose, chooseParams);
        addFullWidth(column, actions, 14);

        LinearLayout notice = card(column, 14);
        notice.addView(label(R.string.notice_short, 12, MUTED, false));
        notice.addView(label(R.string.help_limits, 11, DIM, false));
    }

    private void copyAddress() {
        int currentPort = ProxyService.activePort;
        if (!NativeProxy.isRunning() || currentPort <= 0) {
            toast(R.string.flash_not_running);
            return;
        }
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        clipboard.setPrimaryClip(ClipData.newPlainText("SOCKS5", "127.0.0.1:" + currentPort));
        toast(R.string.flash_copied);
    }

    private void toast(int id) { Toast.makeText(this, id, Toast.LENGTH_SHORT).show(); }

    /* ------------------------------------------------------------- servers */
    private void serversPage(LinearLayout column) {
        column.addView(label(R.string.servers_title, 22, WHITE, true));
        column.addView(label(R.string.servers_hint, 12, MUTED, false));

        search = field("", InputType.TYPE_CLASS_TEXT);
        search.setHint(R.string.servers_title);
        search.setId(R.id.servers_search);
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) { renderServers(); }
            @Override public void afterTextChanged(Editable s) { }
        });
        addFullWidth(column, search, 12);

        pingStatus = new LinearLayout(this);
        pingStatus.setOrientation(LinearLayout.HORIZONTAL);
        Button ping = pillButton(R.string.servers_ping, false);
        ping.setId(R.id.servers_ping);
        ping.setOnClickListener(v -> measureAll());
        pingStatus.addView(ping, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        TextView note = label(R.string.servers_status, 11, DIM, false);
        LinearLayout.LayoutParams noteParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        noteParams.leftMargin = dp(10);
        pingStatus.addView(note, noteParams);
        addFullWidth(column, pingStatus, 10);

        serverList = new LinearLayout(this);
        serverList.setOrientation(LinearLayout.VERTICAL);
        addFullWidth(column, serverList, 8);

        LinearLayout own = card(column, 14);
        own.addView(label(R.string.servers_own, 15, WHITE, true));
        own.addView(label(R.string.servers_own_hint, 12, MUTED, false));
        renderServers();
    }

    private void renderServers() {
        if (serverList == null) return;
        serverList.removeAllViews();
        String term = search == null ? "" : search.getText().toString().trim().toLowerCase(Locale.ROOT);
        List<Catalogue.Server> shown = new ArrayList<>();
        for (Catalogue.Server server : servers) {
            if (term.isEmpty() || (server.title() + " " + server.country + " " + server.city + " "
                    + server.host).toLowerCase(Locale.ROOT).contains(term)) {
                shown.add(server);
            }
        }
        if (shown.isEmpty()) {
            serverList.addView(label(R.string.servers_empty, 12, MUTED, false));
            return;
        }
        for (Catalogue.Server server : shown) serverList.addView(serverRow(server));
    }

    private View serverRow(final Catalogue.Server server) {
        boolean chosen = server.key().equals(selectedKey);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(12), dp(10), dp(12), dp(10));
        row.setBackground(shape(chosen ? Color.rgb(90, 24, 154) : CARD, 14, chosen ? ACCENT : BORDER));

        TextView flag = new TextView(this);
        flag.setText(server.glyph());
        flag.setTextSize(11);
        flag.setTypeface(null, Typeface.BOLD);
        flag.setTextColor(ACCENT_SOFT);
        flag.setGravity(Gravity.CENTER);
        flag.setBackground(shape(LIFT, 8, BORDER));
        LinearLayout.LayoutParams flagParams = new LinearLayout.LayoutParams(dp(34), dp(24));
        row.addView(flag, flagParams);

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(10), 0, dp(8), 0);
        TextView title = new TextView(this);
        title.setText(server.title());
        title.setTextColor(WHITE);
        title.setTextSize(14);
        title.setSingleLine(true);
        body.addView(title);
        TextView host = new TextView(this);
        host.setText(server.subtitle());
        host.setTextColor(DIM);
        host.setTextSize(11);
        body.addView(host);
        row.addView(body, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView ping = new TextView(this);
        ping.setText(Catalogue.latencyText(server.ping));
        ping.setTextSize(11);
        ping.setTypeface(null, Typeface.BOLD);
        int tone = Catalogue.latencyTone(server.ping);
        ping.setTextColor(tone == 1 ? GREEN : tone == 2 ? AMBER : tone == 3 ? PINK : DIM);
        row.addView(ping);

        row.setOnClickListener(v -> {
            selectedKey = server.key();
            prefs.edit().putString("server", selectedKey).putInt("relay_port", server.port)
                    .putString("relay_host", server.host).apply();
            toast(R.string.flash_selected);
            showPage("home");
        });
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.bottomMargin = dp(6);
        row.setLayoutParams(params);
        return row;
    }

    private void measureAll() {
        for (Catalogue.Server server : servers) {
            Catalogue.measure(server, (measured, ping) -> {
                if (page.equals("servers") && serverList != null) renderServers();
            });
        }
        toast(R.string.servers_ping);
    }

    /* ------------------------------------------------------------ settings */
    private void settingsPage(LinearLayout column) {
        column.addView(label(R.string.settings_title, 22, WHITE, true));
        LinearLayout connection = card(column, 12);
        connection.addView(label(R.string.settings_connection, 15, WHITE, true));
        connection.addView(label(R.string.port, 12, MUTED, false));
        portEntry = field(prefs.getString("port", "1080"), InputType.TYPE_CLASS_NUMBER);
        portEntry.setId(R.id.port_entry);
        addFullWidth(connection, portEntry, 6);
        connection.addView(label(R.string.settings_speed, 14, WHITE, true));
        connection.addView(label(R.string.settings_speed_hint, 11, DIM, false));

        LinearLayout language = card(column, 12);
        language.addView(label(R.string.settings_language, 15, WHITE, true));
        language.addView(label(R.string.settings_language_hint, 11, DIM, false));
    }

    /* ---------------------------------------------------------------- help */
    private void helpPage(LinearLayout column) {
        column.addView(label(R.string.help_title, 22, WHITE, true));
        int[] titles = {R.string.help_step1_title, R.string.help_step2_title,
                R.string.help_step3_title, R.string.help_step4_title, R.string.help_limits_title};
        int[] bodies = {R.string.help_step1, R.string.help_step2, R.string.help_step3,
                R.string.help_step4, R.string.help_limits};
        for (int i = 0; i < titles.length; i++) {
            LinearLayout box = card(column, 10);
            box.addView(label(titles[i], 14, ACCENT_SOFT, true));
            box.addView(label(bodies[i], 12, MUTED, false));
        }
    }

    /* -------------------------------------------------------------- actions */
    private void toggleProxy() {
        if (NativeProxy.isRunning()) {
            startService(new Intent(this, ProxyService.class).setAction(ProxyService.ACTION_STOP));
            connectedAt = 0;
            refresh();
            return;
        }
        int value;
        try {
            String text = portEntry == null ? prefs.getString("port", "1080") : portEntry.getText().toString();
            value = Integer.parseInt(text.trim());
        } catch (NumberFormatException error) {
            value = 0;
        }
        if (value < 1 || value > 65535) {
            toast(R.string.flash_invalid_port);
            showPage("settings");
            return;
        }
        prefs.edit().putString("port", String.valueOf(value)).apply();
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        ProxyService.lastError = 0;
        Intent intent = new Intent(this, ProxyService.class).setAction(ProxyService.ACTION_START)
                .putExtra("port", value)
                .putExtra("relay_host", prefs.getString("relay_host", ""))
                .putExtra("relay_port", prefs.getInt("relay_port", 0));
        startForegroundService(intent);
        connectedAt = System.currentTimeMillis();
        lastSample = 0;
        lastBytes = 0;
        refresh();
    }

    /* --------------------------------------------------------------- state */
    private final Runnable ticker = new Runnable() {
        @Override public void run() {
            if (!active) return;
            refresh();
            handler.postDelayed(this, 1000);
        }
    };

    private void refresh() {
        boolean running = NativeProxy.isRunning();
        int currentPort = ProxyService.activePort;
        if (running && currentPort > 0 && connectedAt == 0) connectedAt = System.currentTimeMillis();
        if (!running) {
            connectedAt = 0;
            speed = 0;
        }

        if (power != null) {
            power.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.rgb(123, 44, 191)),
                    shape(running ? GREEN : ACCENT, 100, running ? GREEN : ACCENT_SOFT), null));
            power.setTextColor(running ? BACKGROUND : BACKGROUND);
        }
        if (powerLabel != null) powerLabel.setText(running ? R.string.state_on : R.string.state_off);
        if (powerSub != null) {
            powerSub.setText(running && currentPort > 0 ? "127.0.0.1:" + currentPort
                    : "SOCKS5 · " + prefs.getString("port", "1080"));
            powerSub.setTextColor(running ? Color.rgb(6, 58, 43) : Color.argb(200, 16, 0, 43));
        }
        if (statusLine != null) {
            if (running && currentPort > 0) {
                statusLine.setText(getString(R.string.state_on) + " · 127.0.0.1:" + currentPort);
                statusLine.setTextColor(GREEN);
            } else if (ProxyService.lastError != 0) {
                statusLine.setText(R.string.state_error);
                statusLine.setTextColor(PINK);
            } else {
                statusLine.setText(R.string.state_off);
                statusLine.setTextColor(MUTED);
            }
        }
        if (dockDot != null) dockDot.setTextColor(running ? GREEN : DIM);
        if (dockRegion != null) {
            Catalogue.Server chosen = chosen();
            dockRegion.setText(chosen == null ? getString(R.string.region_none) : chosen.glyph());
        }
        if (dockTime != null) dockTime.setText(running && connectedAt > 0 ? elapsed() : "00:00:00");
        if (dockSpeed != null) dockSpeed.setText(running ? speedText() : getString(R.string.speed_off));
    }

    private Catalogue.Server chosen() {
        for (Catalogue.Server server : servers) {
            if (server.key().equals(selectedKey)) return server;
        }
        return null;
    }

    private String elapsed() {
        long seconds = Math.max(0, (System.currentTimeMillis() - connectedAt) / 1000L);
        return String.format(Locale.ROOT, "%02d:%02d:%02d", seconds / 3600, (seconds % 3600) / 60, seconds % 60);
    }

    private String speedText() {
        long now = System.currentTimeMillis();
        long bytes = NativeProxy.bytesSent() + NativeProxy.bytesReceived();
        if (lastSample > 0 && now > lastSample) {
            long delta = Math.max(0, bytes - lastBytes);
            speed = delta * 1000.0 / (now - lastSample);
        }
        lastSample = now;
        lastBytes = bytes;
        if (speed >= 1048576) return String.format(Locale.ROOT, "%.1f МБ/с", speed / 1048576);
        return String.format(Locale.ROOT, "%.0f КБ/с", speed / 1024);
    }

    @Override protected void onResume() {
        super.onResume();
        active = true;
        handler.post(ticker);
    }

    @Override protected void onPause() {
        active = false;
        handler.removeCallbacks(ticker);
        super.onPause();
    }
}
