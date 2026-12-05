package com.tw1gss.mobile;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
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
import android.text.InputType;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

public final class MainActivity extends Activity {
    // Violet palette shared with the desktop app:
    // #10002b #240046 #3c096c #5a189a #7b2cbf #9d4edd #c77dff #e0aaff
    private static final int BACKGROUND = Color.rgb(16, 0, 43);
    private static final int CARD = Color.rgb(36, 0, 70);
    private static final int WHITE = Color.rgb(245, 237, 255);
    private static final int MUTED = Color.rgb(185, 163, 214);
    private static final int GREEN = Color.rgb(199, 125, 255);
    private final Handler handler = new Handler(Looper.getMainLooper());
    private TextView status;
    private EditText port;
    private CheckBox split;
    private Button toggle, copy;
    private ImageView petImage;
    private TextView petReaction;
    private boolean active;
    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            if (!active) return;
            boolean running = NativeProxy.isRunning();
            int currentPort = ProxyService.activePort;
            if (running && currentPort > 0) status.setText(getString(R.string.status_on, currentPort));
            else if (ProxyService.lastError != 0) status.setText(getString(R.string.status_error, ProxyService.lastError));
            else status.setText(R.string.status_off);
            toggle.setText(running ? R.string.stop : R.string.start);
            port.setEnabled(!running);
            split.setEnabled(!running);
            boolean canCopy = running && currentPort > 0;
            copy.setEnabled(canCopy);
            copy.setAlpha(canCopy ? 1f : .55f);
            handler.postDelayed(this, 400);
        }
    };

    private int dp(int value) { return (int)(value * getResources().getDisplayMetrics().density + .5f); }

    private GradientDrawable shape(int color, int radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(dp(radius));
        return drawable;
    }

    private TextView text(int id, int sp, int color) {
        TextView view = new TextView(this);
        view.setText(id); view.setTextColor(color); view.setTextSize(sp);
        view.setPadding(0, dp(4), 0, dp(4));
        return view;
    }

    private LinearLayout card(LinearLayout parent) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(18), dp(16), dp(18), dp(16));
        box.setBackground(shape(CARD, 18));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.setMargins(0, dp(12), 0, 0);
        parent.addView(box, params);
        return box;
    }

    private Button button(int id, int label, boolean primary) {
        Button view = new Button(this);
        view.setId(id); view.setText(label); view.setAllCaps(false); view.setTextSize(15);
        view.setTypeface(null, Typeface.BOLD);
        view.setTextColor(primary ? BACKGROUND : WHITE);
        view.setMinHeight(dp(48));
        view.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.rgb(123, 44, 191)),
                shape(primary ? GREEN : Color.rgb(45, 10, 82), 12), null));
        return view;
    }

    private void addButton(LinearLayout parent, Button view) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.setMargins(0, dp(8), 0, 0);
        parent.addView(view, params);
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(BACKGROUND);
        getWindow().setNavigationBarColor(BACKGROUND);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BACKGROUND);
        scroll.setFillViewport(true);
        scroll.setFitsSystemWindows(true);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(20), dp(24), dp(20), dp(32));
        scroll.addView(column);

        TextView title = text(R.string.app_name, 26, WHITE);
        title.setTypeface(null, Typeface.BOLD);
        column.addView(title);
        TextView subtitle = text(R.string.subtitle, 12, GREEN);
        subtitle.setTypeface(null, Typeface.BOLD);
        column.addView(subtitle);
        column.addView(text(R.string.notice, 15, MUTED));

        LinearLayout connection = card(column);
        status = text(R.string.status_off, 18, GREEN);
        status.setTypeface(null, Typeface.BOLD);
        status.setId(R.id.proxy_status);
        connection.addView(status);
        connection.addView(text(R.string.port, 14, MUTED));
        port = new EditText(this);
        port.setId(R.id.port_entry);
        port.setSingleLine(true); port.setInputType(InputType.TYPE_CLASS_NUMBER);
        port.setTextColor(WHITE); port.setHintTextColor(MUTED);
        port.setText(getPreferences(MODE_PRIVATE).getString("port", "1080"));
        port.setContentDescription(getString(R.string.port));
        connection.addView(port, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        split = new CheckBox(this); split.setText(R.string.split); split.setTextColor(WHITE);
        split.setButtonTintList(ColorStateList.valueOf(GREEN));
        split.setChecked(getPreferences(MODE_PRIVATE).getBoolean("split", true));
        connection.addView(split);
        toggle = button(R.id.proxy_toggle, R.string.start, true);
        toggle.setOnClickListener(v -> toggleProxy());
        addButton(connection, toggle);
        copy = button(R.id.proxy_copy, R.string.copy_address, false);
        copy.setEnabled(false); copy.setAlpha(.55f);
        copy.setOnClickListener(v -> {
            int currentPort = ProxyService.activePort;
            if (!NativeProxy.isRunning() || currentPort <= 0) return;
            ClipboardManager clipboard = (ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("SOCKS5", "127.0.0.1:" + currentPort));
            if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, R.string.copied, Toast.LENGTH_SHORT).show();
        });
        addButton(connection, copy);
        column.addView(text(R.string.limits, 13, MUTED));

        LinearLayout pet = card(column);
        TextView petTitle = text(R.string.pet_title, 20, WHITE);
        petTitle.setTypeface(null, Typeface.BOLD);
        pet.addView(petTitle);
        petImage = new ImageView(this);
        petImage.setImageResource(R.drawable.twigs);
        petImage.setContentDescription(getString(R.string.pet_image));
        petImage.setAdjustViewBounds(true);
        pet.addView(petImage, new LinearLayout.LayoutParams(dp(110), dp(110)));
        pet.addView(text(R.string.pet_description, 13, MUTED));
        petReaction = text(R.string.pet_hello, 15, GREEN);
        petReaction.setId(R.id.pet_reaction);
        pet.addView(petReaction);
        addPetButton(pet, R.id.pet_feed, R.string.pet_feed, R.drawable.twigs_happy, R.string.pet_fed);
        addPetButton(pet, R.id.pet_pet, R.string.pet_pet, R.drawable.twigs_shy, R.string.pet_petted);
        addPetButton(pet, R.id.pet_play, R.string.pet_play, R.drawable.twigs_excited, R.string.pet_played);
        setContentView(scroll);
    }

    private void addPetButton(LinearLayout column, int id, int label, int image, int reaction) {
        Button view = button(id, label, false);
        view.setOnClickListener(v -> { petImage.setImageResource(image); petReaction.setText(reaction); });
        addButton(column, view);
    }

    private void toggleProxy() {
        if (NativeProxy.isRunning()) {
            startService(new Intent(this, ProxyService.class).setAction(ProxyService.ACTION_STOP));
            return;
        }
        int value;
        try { value = Integer.parseInt(port.getText().toString().trim()); }
        catch (NumberFormatException e) { value = 0; }
        if (value < 1 || value > 65535) {
            Toast.makeText(this, R.string.invalid_port, Toast.LENGTH_LONG).show();
            return;
        }
        getPreferences(MODE_PRIVATE).edit().putString("port", String.valueOf(value)).putBoolean("split", split.isChecked()).apply();
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        }
        ProxyService.lastError = 0;
        Intent intent = new Intent(this, ProxyService.class).setAction(ProxyService.ACTION_START)
                .putExtra("port", value).putExtra("split", split.isChecked());
        startForegroundService(intent);
    }

    @Override protected void onResume() { super.onResume(); active = true; handler.post(refresh); }
    @Override protected void onPause() { active = false; handler.removeCallbacks(refresh); super.onPause(); }
}
