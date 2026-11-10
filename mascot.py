"""Animated expressions shared by the pet panel and desktop companion."""
import math
import time
import tkinter as tk


class MascotView(tk.Canvas):
    def __init__(self, parent, app, background='#11181a', **kwargs):
        super().__init__(parent, width=168, height=164, bg=background, highlightthickness=0, **kwargs)
        self.app = app
        self.images = {}
        for mood in ('neutral', 'happy', 'sleep', 'surprise'):
            try:
                self.images[mood] = tk.PhotoImage(file=str(app.asset_base / 'assets' / 'twigs_frames' / (mood + '.png'))).subsample(2, 2)
            except tk.TclError:
                self.images[mood] = app.pet_image
        self.sprite = self.create_image(84, 83, image=self.images['neutral'])
        self.particle = self.create_text(145, 35, text='', fill='#eda8ba', font=('Segoe UI', 18, 'bold'))
        self.current_action = ''
        self.until = 0.0
        self.elapsed = 0
        self.timer = None
        self.bind('<Destroy>', self.on_destroy, add='+')
        self.update_frame()

    def on_destroy(self, event):
        if event.widget is self and self.timer:
            try:
                self.after_cancel(self.timer)
            except tk.TclError:
                pass
            self.timer = None

    def react(self, action):
        self.current_action = action
        self.until = time.monotonic() + 2.2
        self.draw()

    def draw(self):
        pet = self.app.twigs['pet']
        now = time.monotonic()
        active = self.current_action if now < self.until else ''
        motion = self.app.twigs['motion']
        if pet.get('sleeping'):
            mood = 'sleep'
        elif active in ('feed', 'pet', 'play', 'treat', 'dance', 'proxy_on', 'reply'):
            mood = 'happy'
        elif active in ('wake', 'proxy_error') or pet['hunger'] <= 20:
            mood = 'surprise'
        elif pet['energy'] <= 15 or (motion and self.elapsed % 65 in (60, 61)):
            mood = 'sleep'
        else:
            mood = 'neutral'
        self.itemconfigure(self.sprite, image=self.images[mood])
        x, y = 84, 83
        if motion:
            y += math.sin(self.elapsed / 5) * (3 if active in ('play', 'dance') else 1.4)
            if active == 'dance':
                x += math.sin(self.elapsed / 2) * 7
            if active == 'play':
                y -= abs(math.sin(self.elapsed / 3)) * 9
        self.coords(self.sprite, x, y)
        mark = {'pet': '♥', 'feed': '♥', 'treat': '♥', 'play': '✦', 'dance': '♪',
                'sleep': 'z', 'wake': '✦', 'proxy_on': '✦', 'reply': '♥'}.get(active, '')
        self.itemconfigure(self.particle, text=mark)
        if mark:
            self.coords(self.particle, 145, 35 - (self.elapsed % 14 if motion else 0))

    def update_frame(self):
        self.elapsed += 1
        if (self.app.twigs['motion'] and not self.app.twigs['pet'].get('sleeping')
                and self.elapsed % 180 == 0 and time.monotonic() >= self.until):
            # A purely visual idle reaction; it never changes the pet's stats.
            self.react('dance' if self.elapsed % 360 == 0 else 'wake')
        self.draw()
        self.timer = self.after(100 if self.app.twigs['motion'] else 350, self.update_frame)
