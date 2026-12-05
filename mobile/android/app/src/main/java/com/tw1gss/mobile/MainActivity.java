package com.tw1gss.mobile;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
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
    private final Handler handler = new Handler(Looper.getMainLooper());
    private TextView status;
    private EditText port;
    private CheckBox split;
    private Button toggle;
    private ImageView petImage;
    private TextView petReaction;
    private boolean active;
    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            if (!active) return;
            boolean running = NativeProxy.isRunning();
            if (running) status.setText(getString(R.string.status_on, ProxyService.activePort));
            else if (ProxyService.lastError != 0) status.setText(getString(R.string.status_error, ProxyService.lastError));
            else status.setText(R.string.status_off);
            toggle.setText(running ? R.string.stop : R.string.start);
            port.setEnabled(!running);
            split.setEnabled(!running);
            handler.postDelayed(this, 400);
        }
    };

    private TextView text(int id, int sp, int color) {
        TextView view = new TextView(this);
        view.setText(id); view.setTextColor(color); view.setTextSize(sp);
        view.setPadding(0, 8, 0, 8);
        return view;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        int white = Color.rgb(234, 240, 235), muted = Color.rgb(169, 188, 177), green = Color.rgb(182, 214, 144);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.rgb(17, 24, 26));
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        int pad = (int)(24 * getResources().getDisplayMetrics().density);
        column.setPadding(pad, pad, pad, pad);
        scroll.addView(column);
        petImage = new ImageView(this);
        petImage.setImageResource(R.drawable.twigs);
        petImage.setContentDescription(getString(R.string.pet_image));
        petImage.setAdjustViewBounds(true);
        int size = (int)(110 * getResources().getDisplayMetrics().density);
        TextView title = text(R.string.app_name, 24, white);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        column.addView(title);
        column.addView(text(R.string.subtitle, 12, green));
        column.addView(text(R.string.notice, 15, white));
        status = text(R.string.status_off, 18, green);
        status.setId(R.id.proxy_status);
        column.addView(status);
        column.addView(text(R.string.port, 14, muted));
        port = new EditText(this);
        port.setId(R.id.port_entry);
        port.setSingleLine(true); port.setInputType(InputType.TYPE_CLASS_NUMBER);
        port.setTextColor(white); port.setHintTextColor(muted);
        port.setText(getPreferences(MODE_PRIVATE).getString("port", "1080"));
        column.addView(port, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        split = new CheckBox(this); split.setText(R.string.split); split.setTextColor(white);
        split.setChecked(getPreferences(MODE_PRIVATE).getBoolean("split", true));
        column.addView(split);
        toggle = new Button(this);
        toggle.setId(R.id.proxy_toggle);
        toggle.setText(R.string.start);
        toggle.setOnClickListener(v -> toggleProxy());
        column.addView(toggle);
        column.addView(text(R.string.limits, 13, muted));
        column.addView(text(R.string.pet_title, 20, white));
        column.addView(petImage, new LinearLayout.LayoutParams(size, size));
        column.addView(text(R.string.pet_description, 13, muted));
        petReaction = text(R.string.pet_hello, 15, green);
        petReaction.setId(R.id.pet_reaction);
        column.addView(petReaction);
        addPetButton(column, R.id.pet_feed, R.string.pet_feed, R.drawable.twigs_happy, R.string.pet_fed);
        addPetButton(column, R.id.pet_pet, R.string.pet_pet, R.drawable.twigs_shy, R.string.pet_petted);
        addPetButton(column, R.id.pet_play, R.string.pet_play, R.drawable.twigs_excited, R.string.pet_played);
        setContentView(scroll);
    }

    private void addPetButton(LinearLayout column, int id, int label, int image, int reaction) {
        Button button = new Button(this);
        button.setId(id);
        button.setText(label);
        button.setOnClickListener(v -> {
            petImage.setImageResource(image);
            petReaction.setText(reaction);
        });
        column.addView(button);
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
