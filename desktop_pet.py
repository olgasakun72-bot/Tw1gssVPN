"""An optional, movable companion shown only while the main window is minimized."""
import sys
import tkinter as tk
from tkinter import messagebox

from mascot import MascotView

KEY = '#010203'
FALLBACK = '#172322'


class DesktopPet(tk.Toplevel):
    WIDTH = 212
    HEIGHT = 255

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.withdraw()
        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.configure(bg=KEY if sys.platform == 'win32' else FALLBACK)
        background = KEY if sys.platform == 'win32' else FALLBACK
        if sys.platform == 'win32':
            try:
                self.attributes('-transparentcolor', KEY)
            except tk.TclError:
                background = FALLBACK
                self.configure(bg=background)
        self.title('Твигс')
        x = max(0, self.winfo_screenwidth() - self.WIDTH - 50)
        y = max(0, self.winfo_screenheight() - self.HEIGHT - 100)
        self.geometry(f'{self.WIDTH}x{self.HEIGHT}+{x}+{y}')
        self.body = tk.Frame(self, bg=background)
        self.body.pack(fill='both', expand=True)
        bar = tk.Frame(self.body, bg='#263a36')
        bar.pack(fill='x', padx=6, pady=(5, 0))
        self.status = tk.StringVar()
        tk.Label(bar, textvariable=self.status, bg='#263a36', fg='#d8e8d9', font=('Segoe UI', 8, 'bold'), anchor='w').pack(side='left', padx=8, fill='x', expand=True)
        tk.Button(bar, text='···', command=self.open_menu, bg='#263a36', fg='#d8e8d9', relief='flat', bd=0, cursor='hand2').pack(side='left')
        tk.Button(bar, text='×', command=self.hide_for_now, bg='#263a36', fg='#d8e8d9', relief='flat', bd=0, cursor='hand2').pack(side='right', padx=4)
        self.view = MascotView(self.body, app, background=background)
        self.view.pack(pady=(1, 0))
        self.speech = tk.StringVar(value='Нажми, чтобы погладить ♡')
        self.speech_label = tk.Label(self.body, textvariable=self.speech, bg='#263a36', fg='#f1f5ed',
                                     font=('Segoe UI', 9), justify='center', wraplength=190, padx=8, pady=5)
        self.speech_label.pack(fill='x', padx=6)
        self.menu = tk.Menu(self, tearoff=False)
        self.menu.add_command(label='Открыть Tw1gss', command=self.restore)
        self.menu.add_separator()
        for label, action in [('Погладить', 'pet'), ('Покормить', 'feed'), ('Угостить', 'treat'),
                              ('Поиграть', 'play'), ('Потанцевать', 'dance'), ('Уложить спать', 'sleep'), ('Разбудить', 'wake')]:
            self.menu.add_command(label=label, command=lambda a=action: self.perform(a))
        self.menu.add_separator()
        self.menu.add_command(label='Остановить наблюдение', command=self.disable_observation)
        self.menu.add_command(label='Спрятать до открытия окна', command=self.hide_for_now)
        self.origin = None
        self.moved = False
        for widget in (self.body, bar, self.view):
            widget.bind('<ButtonPress-1>', self.begin_drag, add='+')
            widget.bind('<B1-Motion>', self.drag, add='+')
            widget.bind('<ButtonRelease-1>', self.end_drag, add='+')
            widget.bind('<Double-Button-1>', self.restore, add='+')
            widget.bind('<Button-3>', self.open_menu, add='+')
        self.bind('<Escape>', lambda event: self.hide_for_now())
        self.bind('<Return>', lambda event: self.restore())
        self.protocol('WM_DELETE_WINDOW', self.hide_for_now)
        self.reaction_trace = self.app.pet_reaction.trace_add('write', self.reaction_changed)
        self.refresh()
        self.deiconify()

    def begin_drag(self, event):
        self.origin = (event.x_root, event.y_root, self.winfo_x(), self.winfo_y())
        self.moved = False

    def drag(self, event):
        if not self.origin:
            return
        sx, sy, x, y = self.origin
        dx, dy = event.x_root - sx, event.y_root - sy
        if abs(dx) + abs(dy) > 4:
            self.moved = True
            # Keep the borderless widget reachable on the primary screen.
            nx = max(0, min(x + dx, self.winfo_screenwidth() - self.WIDTH))
            ny = max(0, min(y + dy, self.winfo_screenheight() - self.HEIGHT))
            self.geometry(f'+{nx}+{ny}')

    def end_drag(self, event):
        if self.origin and not self.moved:
            self.perform('pet')
        self.origin = None

    def restore(self, event=None):
        self.app.restore_from_desktop()

    def open_menu(self, event=None):
        x = event.x_root if event else self.winfo_pointerx()
        y = event.y_root if event else self.winfo_pointery()
        try:
            self.menu.tk_popup(x, y)
        finally:
            self.menu.grab_release()

    def perform(self, action):
        result = self.app.interact_pet(action)
        self.speech.set(result)

    def reaction_changed(self, *args):
        if self.app.twigs['desktop_reactions']:
            # The user opted in to displaying potentially private context on screen.
            text = ' '.join(self.app.pet_reaction.get().split())[:120]
            self.speech.set(text or 'Я рядом!')

    def refresh(self):
        self.status.set('НАБЛЮДЕНИЕ ВКЛЮЧЕНО' if self.app.twigs['observe'] else 'ТВИГС  •  ПКМ: МЕНЮ')
        if not self.app.twigs['desktop_reactions']:
            self.speech.set('Нажми, чтобы погладить ♡')

    def disable_observation(self):
        if self.app.twigs['observe']:
            self.app.twigs['observe'] = False
            if self.app.twigs_window and self.app.twigs_window.winfo_exists():
                self.app.twigs_window.observe_var.set(False)
            self.app.observation_changed()
            self.app.persist_twigs()
        self.refresh()

    def hide_for_now(self):
        if self.app.twigs['observe']:
            if not messagebox.askyesno('Наблюдение включено', 'Чтобы не скрывать индикатор наблюдения, перед тем как спрятать Твигс, нужно отключить наблюдение. Отключить и спрятать?', parent=self):
                return
            self.disable_observation()
        self.app.hide_desktop_pet()

    def destroy(self):
        if self.reaction_trace:
            try:
                self.app.pet_reaction.trace_remove('write', self.reaction_trace)
            except tk.TclError:
                pass
            self.reaction_trace = None
        super().destroy()
