"""Animated expressions shared by the pet panel and desktop companion."""
import math
import time
import tkinter as tk

from pet_personality import Personality


class MascotView(tk.Canvas):
    def __init__(self, parent, app, background='#11181a', **kwargs):
        super().__init__(parent, width=168, height=164, bg=background, highlightthickness=0, **kwargs)
        self.app = app
        self.personality = Personality()
        self.images = {}
        for mood in ('neutral', 'happy', 'sleep', 'surprise', 'curious', 'shy', 'thoughtful', 'excited', 'sad'):
            try:
                self.images[mood] = tk.PhotoImage(file=str(app.asset_base / 'assets' / 'twigs_frames' / (mood + '.png'))).subsample(2, 2)
            except tk.TclError:
                self.images[mood] = app.pet_image
        self.sprite = self.create_image(84, 83, image=self.images['neutral'])
        self.particle = self.create_text(145, 35, text='', fill='#eda8ba', font=('Segoe UI', 18, 'bold'))
        self.current_action = ''
        self.until = 0.0
        self.timer = None
        self.bind('<Destroy>', self.on_destroy, add='+')
        self.bind('<Enter>', self.on_hover, add='+')
        self.update_frame()

    def on_destroy(self, event):
        if event.widget is self and self.timer:
            try:
                self.after_cancel(self.timer)
            except tk.TclError:
                pass
            self.timer = None

    def on_hover(self, event):
        now = time.monotonic()
        if (self.app.twigs['motion'] and not self.app.twigs['pet'].get('sleeping')
                and now >= self.personality.until):
            self.react('hover')

    def react(self, action):
        self.current_action = action
        self.personality.react(action, time.monotonic())
        self.until = self.personality.until
        self.draw()

    def draw(self):
        pet = self.app.twigs['pet']
        now = time.monotonic()
        motion = self.app.twigs['motion']
        mood, active = self.personality.frame(pet, motion, now)
        self.itemconfigure(self.sprite, image=self.images[mood])
        x, y = 84.0, 83.0
        if motion:
            # Slow breathing plus small, distinct gestures. All motion is visual only.
            y += math.sin(now * 1.15) * (0.7 if pet.get('sleeping') else 1.3)
            if active in ('look', 'hover'):
                x += math.sin(now * 2.0) * 2.5
            elif active == 'settle':
                y += math.sin(now * 2.3) * 1.8
            elif active == 'sway':
                x += math.sin(now * 1.8) * 2
            elif active == 'dance':
                x += math.sin(now * 5) * 7
                y += math.sin(now * 5) * 3
            elif active == 'play':
                y -= abs(math.sin(now * 4)) * 9
            elif active in ('pet', 'treat') and not pet.get('sleeping'):
                x += math.sin(now * 3) * 2
        self.coords(self.sprite, x, y)
        mark = {'pet': '♥', 'feed': '♥', 'treat': '♥', 'play': '✦', 'dance': '♪',
                'sleep': 'z', 'wake': '✦', 'proxy_on': '✦', 'reply': '♥'}.get(active, '')
        # Suppress decorative motion/particles in reduced-motion mode.
        self.itemconfigure(self.particle, text=mark if motion else '')
        if mark and motion:
            self.coords(self.particle, 145, 35 - (now * 8 % 14))

    def update_frame(self):
        self.draw()
        self.timer = self.after(50 if self.app.twigs['motion'] else 350, self.update_frame)
