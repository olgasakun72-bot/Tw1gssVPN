package com.tw1gss.mobile;

import android.Manifest;
import android.animation.ValueAnimator;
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
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.OvershootInterpolator;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Phone layout of Tw1gss: a Dynamic-Island capsule (Region | Time | Speed), one
 * round connect button and four short screens drawn in liquid-glass style with
 * spring animations. Everything is plain views, so the APK stays small and
 * works on Android 8+.
 */
public final class MainActivity extends Activity {
    // Violet palette shared with the desktop app.
    private static final int BACKGROUND = Color.rgb(16, 0, 43);
    private static final int CARD = Color.argb(168, 36, 0, 70);
    private static final int CARD_TOP = Color.argb(120, 88, 30, 150);
    private static final int LIFT = Color.rgb(45, 10, 82);
    private static final int BORDER = Color.argb(70, 224, 170, 255);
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

    private TextView dockRegion, dockTime, dockSpeed, checkResult;
    private View dockDot;
    private LinearLayout screenHost, dock, serverList, pingStatus, capsule;
    private Button power;
    private TextView powerLabel, powerSub, statusLine, aboutVersion;
    private EditText portEntry, search;
    private String page = "home";
    private long connectedAt = 0L;
    private long lastBytes = 0L;
    private long lastSample = 0L;
    private long lastWarm = 0L;
    private double speed = 0;
    private boolean active;
    private boolean lastRunning = false;
    private ValueAnimator dotAnimator, glowAnimator;

    private static final String[] PAGES = {"home", "servers", "settings", "help"};
    private static final int[] TAB_LABELS = {R.string.tab_home, R.string.tab_servers,
            R.string.tab_settings, R.string.tab_help};

    private int dp(int value) { return (int) (value * getResources().getDisplayMetrics().density + .5f); }

    /** Flat rounded shape (buttons, chips). */
    private GradientDrawable shape(int color, int radius, int strokeColor) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radius));
        if (strokeColor != 0) drawable.setStroke(dp(1), strokeColor);
        return drawable;
    }

    /** Liquid-glass panel: translucent gradient, light edge, soft top glow. */
    private GradientDrawable glass(int radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setOrientation(GradientDrawable.Orientation.TL_BR);
        drawable.setColors(new int[]{CARD_TOP, CARD, Color.argb(190, 22, 1, 46)});
        drawable.setCornerRadius(dp(radius));
        drawable.setStroke(dp(1), BORDER);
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
        box.setBackground(glass(20));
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

    /** A settings row: title, hint and a switch, in one glass card slot. */
    private void switchRow(LinearLayout parent, int titleId, int hintId, String prefKey,
                           boolean defaultValue) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout text = new LinearLayout(this);
        text.setOrientation(LinearLayout.VERTICAL);
        text.addView(label(titleId, 14, WHITE, true));
        text.addView(label(hintId, 11, DIM, false));
        row.addView(text, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        final Switch toggle = new Switch(this);
        toggle.setChecked(prefs.getBoolean(prefKey, defaultValue));
        toggle.setOnCheckedChangeListener((button, checked) ->
                prefs.edit().putBoolean(prefKey, checked).apply());
        row.addView(toggle);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(10);
        parent.addView(row, params);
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

        capsule = capsule();
        root.addView(capsule, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        screenHost = new LinearLayout(this);
        screenHost.setOrientation(LinearLayout.VERTICAL);
        root.addView(screenHost, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        dock = bottomDock();
        root.addView(dock, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(root);
        showPage("home");
    }

    /* ------------------------------------------- Dynamic Island capsule */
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

    private View statusDot() {
        View dot = new View(this);
        GradientDrawable halo = new GradientDrawable();
        halo.setShape(GradientDrawable.OVAL);
        halo.setColor(DIM);
        dot.setBackground(halo);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(dp(9), dp(9));
        dot.setLayoutParams(params);
        return dot;
    }

    private LinearLayout capsule() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(6), dp(4), dp(6), dp(4));
        bar.setBackground(glass(999));

        LinearLayout region = new LinearLayout(this);
        region.setOrientation(LinearLayout.HORIZONTAL);
        region.setGravity(Gravity.CENTER);
        region.setPadding(dp(10), dp(6), dp(10), dp(6));
        dockDot = statusDot();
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
        bar.addView(region, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 5));

        dockTime = new TextView(this);
        dockTime.setText("00:00:00");
        dockTime.setTextColor(ACCENT_SOFT);
        dockTime.setTextSize(13);
        dockTime.setTypeface(null, Typeface.BOLD);
        dockTime.setId(R.id.capsule_time);
        bar.addView(capsuleCell(R.string.cell_time, dockTime, 4));

        dockSpeed = new TextView(this);
        dockSpeed.setText(sR(R.string.speed_off));
        dockSpeed.setTextColor(ACCENT_SOFT);
        dockSpeed.setTextSize(13);
        dockSpeed.setTypeface(null, Typeface.BOLD);
        dockSpeed.setId(R.id.capsule_speed);
        bar.addView(capsuleCell(R.string.cell_speed, dockSpeed, 4));
        return bar;
    }

    private String sR(int id) { return getString(id); }

    /* ---------------------------------------------------------------- dock */
    private LinearLayout bottomDock() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setPadding(dp(6), dp(6), dp(6), dp(6));
        bar.setBackground(glass(22));
        for (int i = 0; i < PAGES.length; i++) {
            Button item = pillButton(TAB_LABELS[i], false);
            item.setBackground(new RippleDrawable(ColorStateList.valueOf(ACCENT), shape(0, 14, 0), null));
            item.setTextColor(MUTED);
            item.setTextSize(11);
            item.setMinHeight(dp(44));
            final String target = PAGES[i];
            item.setOnClickListener(v -> showPage(target));
            item.setTag(target);
            bar.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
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
        // liquid page transition: rise and fade in
        scroll.setAlpha(0f);
        scroll.setTranslationY(dp(14));
        scroll.animate().alpha(1f).translationY(0f).setDuration(260)
                .setInterpolator(new DecelerateInterpolator()).start();
        if ("home".equals(target)) homePage(column);
        else if ("servers".equals(target)) serversPage(column);
        else if ("settings".equals(target)) settingsPage(column);
        else helpPage(column);
        refresh();
    }

    /* ---------------------------------------------------------------- home */
    private void homePage(LinearLayout column) {
        LinearLayout brand = new LinearLayout(this);
        brand.setOrientation(LinearLayout.HORIZONTAL);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        ImageView mark = new ImageView(this);
        mark.setImageResource(R.mipmap.ic_launcher);
        LinearLayout.LayoutParams markParams = new LinearLayout.LayoutParams(dp(30), dp(30));
        markParams.rightMargin = dp(10);
        brand.addView(mark, markParams);
        brand.addView(label(R.string.app_name, 22, WHITE, true));
        addFullWidth(column, brand, 4);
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
        // breathing glow while the screen is open
        glowAnimator = ValueAnimator.ofFloat(0.55f, 1f);
        glowAnimator.setDuration(1600);
        glowAnimator.setRepeatMode(ValueAnimator.REVERSE);
        glowAnimator.setRepeatCount(ValueAnimator.INFINITE);
        glowAnimator.addUpdateListener(animation ->
                glow.setAlpha((float) animation.getAnimatedValue()));
        glowAnimator.start();

        FrameLayout.LayoutParams buttonParams = new FrameLayout.LayoutParams(dp(168), dp(168));
        buttonParams.gravity = Gravity.CENTER;
        power = pillButton(R.string.power_connect, true);
        power.setId(R.id.proxy_toggle);
        power.setTextSize(17);
        power.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.rgb(123, 44, 191)),
                shape(ACCENT, 100, ACCENT_SOFT), null));
        power.setOnClickListener(v -> toggleProxy());
        pressAnimation(power);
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
        Button copy = pillButton(R.string.copy_address, false);
        copy.setId(R.id.proxy_copy);
        copy.setText(R.string.copy_address);
        copy.setOnClickListener(v -> copyAddress());
        pressAnimation(copy);
        actions.addView(copy, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button choose = pillButton(R.string.servers_own, false);
        choose.setId(R.id.proxy_choose);
        LinearLayout.LayoutParams chooseParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        chooseParams.leftMargin = dp(8);
        choose.setOnClickListener(v -> showPage("servers"));
        pressAnimation(choose);
        actions.addView(choose, chooseParams);
        addFullWidth(column, actions, 14);

        LinearLayout notice = card(column, 14);
        notice.addView(label(R.string.notice_short, 12, MUTED, false));
        notice.addView(label(R.string.help_limits, 11, DIM, false));
    }

    /** Spring press: the button dips and bounces back like the desktop one. */
    private void pressAnimation(final View view) {
        view.setOnTouchListener((v, event) -> {
            if (event.getAction() == MotionEvent.ACTION_DOWN) {
                v.animate().scaleX(0.94f).scaleY(0.94f).setDuration(90).start();
            } else if (event.getAction() == MotionEvent.ACTION_UP
                    || event.getAction() == MotionEvent.ACTION_CANCEL) {
                v.animate().scaleX(1f).scaleY(1f).setDuration(280)
                        .setInterpolator(new OvershootInterpolator()).start();
            }
            return false;
        });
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
        pressAnimation(ping);
        pingStatus.addView(ping, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        TextView note = label(R.string.servers_status, 11, DIM, false);
        LinearLayout.LayoutParams noteParams = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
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
        if (prefs.getBoolean("auto_ping", false)) measureAll();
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
        row.setBackground(chosen ? shape(Color.rgb(90, 24, 154), 14, ACCENT) : glass(14));
        row.setAlpha(0f);
        row.setTranslationY(dp(8));
        row.animate().alpha(1f).translationY(0f).setDuration(220)
                .setInterpolator(new DecelerateInterpolator()).start();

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
        row.addView(body, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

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
        switchRow(connection, R.string.settings_split, R.string.settings_split_hint, "split", true);
        switchRow(connection, R.string.settings_keepalive, R.string.settings_keepalive_hint,
                "keepalive", true);
        switchRow(connection, R.string.settings_auto_ping, R.string.settings_auto_ping_hint,
                "auto_ping", false);

        LinearLayout check = card(column, 12);
        check.addView(label(R.string.settings_check, 15, WHITE, true));
        check.addView(label(R.string.settings_check_hint, 12, MUTED, false));
        Button checkButton = pillButton(R.string.settings_check, true);
        pressAnimation(checkButton);
        checkButton.setOnClickListener(v -> checkNetwork());
        addFullWidth(check, checkButton, 8);
        checkResult = new TextView(this);
        checkResult.setTextSize(12);
        checkResult.setTextColor(MUTED);
        addFullWidth(check, checkResult, 8);

        LinearLayout language = card(column, 12);
        language.addView(label(R.string.settings_language, 15, WHITE, true));
        language.addView(label(R.string.settings_language_hint, 11, DIM, false));

        LinearLayout about = card(column, 12);
        about.addView(label(R.string.settings_about, 15, WHITE, true));
        aboutVersion = new TextView(this);
        aboutVersion.setTextSize(12);
        aboutVersion.setTextColor(MUTED);
        aboutVersion.setText(getString(R.string.about_version) + " " + versionName());
        about.addView(aboutVersion);
        about.addView(label(R.string.settings_speed, 14, WHITE, true));
        about.addView(label(R.string.settings_speed_hint, 11, DIM, false));
    }

    private String versionName() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException error) {
            return "—";
        }
    }

    /** One probe to the selected server: «Проверить сеть» button. */
    private void checkNetwork() {
        Catalogue.Server target = chosen();
        if (target == null && !servers.isEmpty()) target = servers.get(0);
        if (target == null) {
            if (checkResult != null) checkResult.setText(R.string.check_fail);
            return;
        }
        if (checkResult != null) {
            checkResult.setText(R.string.state_connecting);
            checkResult.setTextColor(DIM);
        }
        Catalogue.measure(target, (measured, ping) -> {
            if (checkResult == null) return;
            if (ping >= 0) {
                checkResult.setTextColor(GREEN);
                checkResult.setText(getString(R.string.check_ok) + " · " + ping + " ms");
            } else {
                checkResult.setTextColor(PINK);
                checkResult.setText(R.string.check_fail);
            }
        });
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
                .putExtra("split", prefs.getBoolean("split", true))
                .putExtra("relay_host", prefs.getString("relay_host", ""))
                .putExtra("relay_port", prefs.getInt("relay_port", 0));
        startForegroundService(intent);
        connectedAt = System.currentTimeMillis();
        lastSample = 0;
        lastBytes = 0;
        lastWarm = 0;
        refresh();
    }

    /* --------------------------------------------------------------- state */
    private final Runnable ticker = new Runnable() {
        @Override public void run() {
            if (!active) return;
            refresh();
            warmRoute();
            handler.postDelayed(this, 1000);
        }
    };

    /** Background keep-alive: one probe keeps NAT mappings and the route warm. */
    private void warmRoute() {
        if (!prefs.getBoolean("keepalive", true) || !NativeProxy.isRunning()) return;
        long now = System.currentTimeMillis();
        if (now - lastWarm < 25000) return;
        lastWarm = now;
        Catalogue.Server target = chosen();
        if (target != null) Catalogue.measure(target, null);
    }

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
        updateIsland(running);
        if (dockTime != null) dockTime.setText(running && connectedAt > 0 ? elapsed() : "00:00:00");
        if (dockSpeed != null) dockSpeed.setText(running ? speedText() : getString(R.string.speed_off));
    }

    /** Dynamic-Island behaviour: pulsing dot and a small morph on state change. */
    private void updateIsland(boolean running) {
        if (dockDot != null) {
            GradientDrawable dot = (GradientDrawable) dockDot.getBackground();
            dot.setColor(running ? GREEN : DIM);
            if (running != lastRunning) {
                dockDot.animate().scaleX(1.6f).scaleY(1.6f).setDuration(180).withEndAction(() ->
                        dockDot.animate().scaleX(1f).scaleY(1f).setDuration(220).start()).start();
                if (capsule != null) {
                    capsule.animate().scaleX(0.97f).scaleY(0.97f).setDuration(140).withEndAction(() ->
                            capsule.animate().scaleX(1f).scaleY(1f).setDuration(240)
                                    .setInterpolator(new OvershootInterpolator()).start()).start();
                }
            }
            if (running && dotAnimator == null) {
                dotAnimator = ValueAnimator.ofFloat(1f, 1.45f);
                dotAnimator.setDuration(1100);
                dotAnimator.setRepeatMode(ValueAnimator.REVERSE);
                dotAnimator.setRepeatCount(ValueAnimator.INFINITE);
                dotAnimator.addUpdateListener(animation -> {
                    float scale = (float) animation.getAnimatedValue();
                    dockDot.setScaleX(scale);
                    dockDot.setScaleY(scale);
                    dockDot.setAlpha(1.25f - scale * 0.35f);
                });
                dotAnimator.start();
            } else if (!running && dotAnimator != null) {
                dotAnimator.cancel();
                dotAnimator = null;
                dockDot.setScaleX(1f);
                dockDot.setScaleY(1f);
                dockDot.setAlpha(1f);
            }
        }
        if (dockRegion != null) {
            Catalogue.Server chosen = chosen();
            String text = chosen == null ? getString(R.string.region_none) : chosen.glyph();
            if (!text.equals(dockRegion.getText().toString())) {
                dockRegion.setAlpha(0f);
                dockRegion.setText(text);
                dockRegion.animate().alpha(1f).setDuration(220).start();
            }
        }
        lastRunning = running;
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
        if (glowAnimator != null) glowAnimator.cancel();
        if (dotAnimator != null) { dotAnimator.cancel(); dotAnimator = null; }
        super.onPause();
    }
}
