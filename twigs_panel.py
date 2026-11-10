"""Optional local pet, privacy controls and Ollama integration."""
import copy
import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

import local_assistant
import observer
import twigs_state
from mascot import MascotView


class TwigsPanel(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title('Твигс · настройки и питомец')
        self.geometry('760x700')
        self.minsize(650, 580)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.messages = queue.Queue()
        self.obs_generation = 0
        self.obs_busy = False
        self.chat_busy = False
        self.snapshot_text = ''
        self.last_reaction = 0
        self.vars = {}
        tabs = ttk.Notebook(self)
        tabs.pack(fill='both', expand=True, padx=14, pady=14)
        self.tabs = tabs
        self.pet_tab = ttk.Frame(tabs, padding=15)
        self.chat_tab = ttk.Frame(tabs, padding=15)
        self.prefs_tab = ttk.Frame(tabs, padding=15)
        self.privacy_tab = ttk.Frame(tabs, padding=15)
        for tab, label in ((self.pet_tab, 'Твигс'), (self.chat_tab, 'Общение'), (self.prefs_tab, 'Внешний вид'), (self.privacy_tab, 'Данные')):
            tabs.add(tab, text=label)
        self.make_pet()
        self.make_chat()
        self.make_prefs()
        self.make_privacy()
        self.refresh_pet()
        self.after(250, self.pump)

    def header(self, parent, title, sub):
        ttk.Label(parent, text=title, font=('Segoe UI', 16, 'bold')).pack(anchor='w')
        ttk.Label(parent, text=sub, wraplength=650, justify='left').pack(anchor='w', pady=(4, 14))

    def make_pet(self):
        self.header(self.pet_tab, 'Твигс', 'Питомец отдыхает, пока приложение закрыто. Уход и разговоры хранятся локально.')
        self.pet_view = MascotView(self.pet_tab, self.app, background='#1b2729')
        self.pet_view.pack(anchor='w')
        self.pet_info = tk.StringVar()
        ttk.Label(self.pet_tab, textvariable=self.pet_info, font=('Segoe UI', 11), justify='left').pack(anchor='w', pady=8)
        row = ttk.Frame(self.pet_tab)
        row.pack(anchor='w')
        for label, action in [('Покормить', 'feed'), ('Погладить', 'pet'), ('Поиграть', 'play'), ('Угостить', 'treat')]:
            ttk.Button(row, text=label, command=lambda a=action: self.do_pet(a)).pack(side='left', padx=(0, 6))
        row = ttk.Frame(self.pet_tab)
        row.pack(anchor='w', pady=(6, 0))
        for label, action in [('Потанцевать', 'dance'), ('Уложить спать', 'sleep'), ('Разбудить', 'wake')]:
            ttk.Button(row, text=label, command=lambda a=action: self.do_pet(a)).pack(side='left', padx=(0, 6))
        self.pet_comment = self.app.pet_reaction
        ttk.Label(self.pet_tab, textvariable=self.pet_comment, wraplength=620).pack(anchor='w', pady=16)
        ttk.Label(self.pet_tab, text='Это игровой режим, а не показания реального животного.', wraplength=620).pack(anchor='w')

    def refresh_pet(self):
        p = self.app.twigs['pet']
        self.pet_info.set(f"Сытость  {p['hunger']} / 100     Настроение  {p['mood']} / 100     Энергия  {p['energy']} / 100\n{'Спит' if p.get('sleeping') else 'Бодрствует'}  ·  Взаимодействий: {p['actions']}")

    def do_pet(self, action):
        result = self.app.interact_pet(action)
        self.pet_comment.set(result)
        self.refresh_pet()

    def make_chat(self):
        self.header(self.chat_tab, 'Общение с Твигсом', 'Оllama и модель должны быть установлены на этом компьютере. Загрузка моделей не запускается автоматически.')
        row = ttk.Frame(self.chat_tab)
        row.pack(fill='x', pady=(0, 8))
        ttk.Label(row, text='Локальная модель:').pack(side='left')
        self.model = tk.StringVar(value=self.app.twigs['model'])
        self.model_box = ttk.Combobox(row, textvariable=self.model, state='readonly', width=22)
        self.model_box.pack(side='left', padx=8)
        self.model_box.bind('<<ComboboxSelected>>', self.model_selected)
        ttk.Button(row, text='Найти модели', command=self.find_models).pack(side='left')
        ttk.Button(row, text='Как настроить?', command=self.setup_ollama).pack(side='left', padx=8)
        self.chat_log = tk.Text(self.chat_tab, height=13, wrap='word', state='disabled', bg='#111b1d', fg='#eaf0eb', insertbackground='#eaf0eb', relief='flat')
        self.chat_log.pack(fill='both', expand=True, pady=(0, 8))
        for line in self.app.twigs['chat']:
            self.append_chat(line, persist=False)
        row = ttk.Frame(self.chat_tab)
        row.pack(fill='x')
        self.chat_text = tk.StringVar()
        self.entry = ttk.Entry(row, textvariable=self.chat_text)
        self.entry.pack(side='left', fill='x', expand=True)
        self.entry.bind('<Return>', lambda event: self.send_chat())
        self.send_button = ttk.Button(row, text='Отправить', command=self.send_chat)
        self.send_button.pack(side='left', padx=(8, 0))
        self.chat_status = tk.StringVar(value='Данные отправляются только локальному Ollama на 127.0.0.1:11434.')
        ttk.Label(self.chat_tab, textvariable=self.chat_status, wraplength=650).pack(anchor='w', pady=(8, 0))
        ttk.Label(self.chat_tab, text='Твигс может ошибаться. Команды «включи прокси» и «выключи прокси» выполняются только после подтверждения; ответы модели не выполняют действий.', wraplength=650).pack(anchor='w', pady=(4, 0))

    def append_chat(self, line, persist=True):
        self.chat_log.config(state='normal')
        self.chat_log.insert('end', line + '\n\n')
        self.chat_log.see('end')
        self.chat_log.config(state='disabled')
        if persist:
            self.app.twigs['chat'].append(line[:2000])
            self.app.twigs['chat'] = self.app.twigs['chat'][-100:]
            self.app.persist_twigs()

    def setup_ollama(self):
        window = tk.Toplevel(self)
        window.title('Подключение локального ИИ')
        window.geometry('620x420')
        window.transient(self)
        frame = ttk.Frame(window, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Локальный ИИ: шаг за шагом', font=('Segoe UI', 15, 'bold')).pack(anchor='w')
        text = ('1. Установите Ollama с официального сайта https://ollama.com/download и запустите его.\n\n'
                '2. Установите подходящую модель самостоятельно. Например, в терминале Windows можно выполнить команду ниже. '
                'Скачивание требует интернет и место на диске; скорость работы зависит от компьютера.\n\n'
                '3. Вернитесь сюда, нажмите «Найти модели» и выберите установленную модель. '
                'Tw1gss не скачивает модели и общается только с 127.0.0.1:11434.')
        ttk.Label(frame, text=text, justify='left', wraplength=550).pack(anchor='w', pady=14)
        ttk.Label(frame, text='ollama pull qwen2.5:1.5b', font=('Consolas', 11)).pack(anchor='w', pady=5)
        ttk.Button(frame, text='Скопировать команду', command=lambda: self.app.copy_text('ollama pull qwen2.5:1.5b')).pack(anchor='w', pady=8)
        ttk.Button(frame, text='Закрыть', command=window.destroy).pack(anchor='e')

    def model_selected(self, event=None):
        self.app.twigs['model'] = self.model.get()
        self.app.persist_twigs()
        self.chat_status.set('Модель выбрана. При включённом наблюдении данные могут передаваться локальной модели.')

    def find_models(self):
        self.chat_status.set('Ищем локальный Ollama и установленные модели…')
        def work():
            try:
                self.messages.put(('models', local_assistant.models()))
            except Exception as exc:
                self.messages.put(('error', f'Не удалось подключиться к Ollama: {exc}. Установите и запустите Ollama и модель самостоятельно.'))
        threading.Thread(target=work, daemon=True).start()

    def send_chat(self):
        text = self.chat_text.get().strip()
        if not text or self.chat_busy:
            return
        normalized = ' '.join(text.lower().strip(' .!?').split())
        commands = {'включи прокси': True, 'запусти прокси': True,
                    'выключи прокси': False, 'останови прокси': False}
        if normalized in commands:
            desired = commands[normalized]
            self.chat_text.set('')
            self.append_chat('Вы: ' + text)
            verb = 'запустить' if desired else 'остановить'
            if not messagebox.askyesno('Подтверждение действия', f'Разрешить Твигсу {verb} прокси?', parent=self):
                self.append_chat('Твигс: Хорошо, ничего не меняю.')
                return
            if desired and not self.app.ready:
                self.app.start_proxy()
            elif not desired and self.app.ready:
                self.app.stop_proxy()
            if desired and self.app.pending_proxy:
                self.append_chat('Твигс: Запускаю прокси, состояние появится на странице обзора.')
            else:
                success = self.app.ready == desired
                self.append_chat('Твигс: Готово.' if success else 'Твигс: Не удалось изменить состояние прокси.')
            return
        model = self.model.get()
        if not model:
            messagebox.showinfo('Нужна модель', 'Установите и запустите Ollama, затем нажмите «Найти модели».', parent=self)
            return
        self.app.twigs['model'] = model
        self.chat_text.set('')
        self.append_chat('Вы: ' + text)
        history = []
        for line in self.app.twigs['chat'][-12:]:
            if line.startswith('Вы: '):
                history.append(('user', line[4:]))
            elif line.startswith('Твигс: '):
                history.append(('assistant', line[7:]))
        context = self.app.current_snapshot if self.app.twigs['observe'] else ''
        self.chat_busy = True
        self.send_button.config(state='disabled')
        self.chat_status.set('Твигс думает…')
        def work():
            try:
                self.messages.put(('reply', local_assistant.chat(model, history, context)))
            except Exception as exc:
                self.messages.put(('error', f'Не удалось получить ответ: {exc}'))
        threading.Thread(target=work, daemon=True).start()

    def make_prefs(self):
        self.header(self.prefs_tab, 'Внешний вид и звук', 'Настройки действуют на этом устройстве. Отключение эффектов не отключает прокси.')
        for key, label in [('splash', 'Показывать заставку при запуске'), ('motion', 'Анимации интерфейса'),
                           ('sound', 'Фирменные звуки'), ('pet_enabled', 'Показывать питомца'),
                           ('desktop_pet', 'Твигс на рабочем столе при сворачивании'),
                           ('desktop_reactions', 'Показывать реплики на рабочем столе (могут быть личными)'),
                           ('auto_react', 'Автоматические реакции локального ИИ')]:
            var = tk.BooleanVar(value=self.app.twigs[key])
            self.vars[key] = var
            ttk.Checkbutton(self.prefs_tab, text=label, variable=var, command=self.save_preferences).pack(anchor='w', pady=3)
        ttk.Separator(self.prefs_tab).pack(fill='x', pady=10)
        ttk.Label(self.prefs_tab, text='Цветовая тема', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        row = ttk.Frame(self.prefs_tab)
        row.pack(fill='x', pady=5)
        self.theme = tk.StringVar(value=self.app.twigs['theme'])
        box = ttk.Combobox(row, textvariable=self.theme, values=('Зелёная', 'Синяя', 'Красная', 'Монохромная', 'Своя'), state='readonly')
        box.pack(side='left')
        box.bind('<<ComboboxSelected>>', lambda event: self.change_theme())
        ttk.Button(row, text='Сбросить цвета', command=self.reset_colors).pack(side='left', padx=8)
        ttk.Label(self.prefs_tab, text='Свои цвета:').pack(anchor='w', pady=(9, 3))
        row = ttk.Frame(self.prefs_tab)
        row.pack(anchor='w')
        for label, key in [('Фон', 'background'), ('Панель', 'surface'), ('Текст', 'text'), ('Акцент', 'accent')]:
            ttk.Button(row, text=label, command=lambda k=key: self.choose_color(k)).pack(side='left', padx=(0, 7))
        ttk.Label(self.prefs_tab, text='При низкой контрастности появится предупреждение. Темы можно сбросить.', wraplength=640).pack(anchor='w', pady=8)

    def save_preferences(self):
        for key, var in self.vars.items():
            self.app.twigs[key] = bool(var.get())
        if not self.app.twigs['pet_enabled'] and self.app.twigs['observe']:
            self.app.twigs['observe'] = False
            self.observe_var.set(False)
            self.app.observation_changed()
        self.app.persist_twigs()
        self.app.update_twigs_visibility()

    def change_theme(self):
        self.app.set_theme(self.theme.get())

    def reset_colors(self):
        self.theme.set('Зелёная')
        self.app.set_theme('Зелёная')

    def choose_color(self, key):
        picked = colorchooser.askcolor(color=self.app.twigs['colors'][key], parent=self, title='Выберите цвет')[1]
        if picked:
            self.theme.set('Своя')
            self.app.set_theme('Своя', key, picked)

    def make_privacy(self):
        self.header(self.privacy_tab, 'Данные и разрешения', 'Снимки экрана и сообщения Telegram не читаются. Названия окон могут содержать личную информацию.')
        self.observe_var = tk.BooleanVar(value=self.app.twigs['observe'])
        ttk.Checkbutton(self.privacy_tab, text='Наблюдать названия окон и список процессов', variable=self.observe_var, command=self.toggle_observation).pack(anchor='w')
        self.obs_status = tk.StringVar(value='Наблюдение включено' if self.app.twigs['observe'] else 'Наблюдение выключено')
        ttk.Label(self.privacy_tab, textvariable=self.obs_status, wraplength=640).pack(anchor='w', pady=(4, 8))
        ttk.Label(self.privacy_tab, text='Windows может предоставлять текущий трек, альбом и позицию через системный медиа-сеанс. Не все приложения передают эти данные.', wraplength=640).pack(anchor='w')
        row = ttk.Frame(self.privacy_tab)
        row.pack(fill='x', pady=12)
        ttk.Button(row, text='Обновить сейчас', command=self.observe_once).pack(side='left')
        ttk.Button(row, text='Очистить историю', command=self.clear_history).pack(side='left', padx=8)
        ttk.Separator(self.privacy_tab).pack(fill='x', pady=8)
        ttk.Label(self.privacy_tab, text='Резервная копия', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        ttk.Label(self.privacy_tab, text='Экспорт — обычный файл JSON. История может содержать имена чатов, приложений и другую личную информацию.', wraplength=640).pack(anchor='w', pady=6)
        row = ttk.Frame(self.privacy_tab)
        row.pack(anchor='w')
        ttk.Button(row, text='Экспортировать…', command=self.export).pack(side='left')
        ttk.Button(row, text='Импортировать…', command=self.import_backup).pack(side='left', padx=8)

    def toggle_observation(self):
        if self.observe_var.get() and not self.app.twigs['pet_enabled']:
            self.observe_var.set(False)
            messagebox.showinfo('Твигс выключен', 'Сначала включите питомца в настройках внешнего вида.', parent=self)
            return
        if self.observe_var.get():
            ok = messagebox.askyesno('Разрешение на наблюдение', 'Твигс будет регулярно получать названия открытых окон, список процессов и доступные метаданные музыки. Данные могут быть личными, сохраняются локально и передаются в локальную модель при общении и автоматических реакциях, если она выбрана. Снимки экрана и сообщения не читаются.\n\nВключить?', parent=self)
            if not ok:
                self.observe_var.set(False)
                return
        self.obs_generation += 1
        self.app.twigs['observe'] = bool(self.observe_var.get())
        self.app.persist_twigs()
        self.app.observation_changed()
        self.obs_status.set('Наблюдение включено • данные могут содержать личную информацию' if self.observe_var.get() else 'Наблюдение выключено')

    def observe_once(self):
        if not self.app.twigs['observe']:
            messagebox.showinfo('Наблюдение выключено', 'Сначала включите наблюдение с отдельным разрешением.', parent=self)
            return
        self.app.observe_now()

    def clear_history(self):
        if messagebox.askyesno('Очистить историю', 'Удалить локальную историю чата и наблюдений?', parent=self):
            self.app.twigs['chat'] = []
            self.app.twigs['observations'] = []
            self.app.current_snapshot = ''
            self.chat_log.config(state='normal')
            self.chat_log.delete('1.0', 'end')
            self.chat_log.config(state='disabled')
            self.app.persist_twigs()

    def export(self):
        include_settings = messagebox.askyesno('Экспорт', 'Включить настройки оформления?', parent=self)
        include_chat = messagebox.askyesno('Экспорт', 'Включить историю чата и наблюдений? Она может содержать личную информацию.', parent=self)
        filename = filedialog.asksaveasfilename(parent=self, defaultextension='.json', filetypes=[('JSON', '*.json')])
        if filename:
            try:
                Path(filename).write_text(json.dumps(twigs_state.export_data(self.app.twigs, include_settings, include_chat), ensure_ascii=False, indent=2), encoding='utf-8')
            except OSError as exc:
                messagebox.showerror('Ошибка экспорта', str(exc), parent=self)

    def import_backup(self):
        filename = filedialog.askopenfilename(parent=self, filetypes=[('JSON', '*.json')])
        if not filename:
            return
        try:
            file = Path(filename)
            if file.stat().st_size > twigs_state.MAX_FILE:
                raise ValueError('Файл слишком большой')
            data = json.loads(file.read_text(encoding='utf-8'))
            updated = twigs_state.import_data(data, self.app.twigs)
            if not messagebox.askyesno('Импорт', 'Заменить текущие данные питомца данными из файла?', parent=self):
                return
            self.app.twigs = updated
            self.app.persist_twigs()
            self.app.set_theme(updated['theme'])
            messagebox.showinfo('Импорт', 'Данные импортированы. Откройте окно Твигса заново для обновления настроек.', parent=self)
            self.close()
        except (OSError, ValueError, UnicodeError) as exc:
            messagebox.showerror('Ошибка импорта', str(exc), parent=self)

    def pump(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == 'models':
                    self.model_box.config(values=value)
                    if self.model.get() not in value:
                        self.model.set('')
                        self.app.twigs['model'] = ''
                        self.app.persist_twigs()
                    self.chat_status.set('Выберите модель.' if value else 'У Ollama нет установленных моделей.')
                elif kind == 'reply':
                    self.chat_busy = False
                    self.send_button.config(state='normal')
                    self.append_chat('Твигс: ' + value)
                    self.chat_status.set('Ответ от локальной модели. Твигс может ошибаться.')
                elif kind == 'error':
                    self.chat_busy = False
                    self.send_button.config(state='normal')
                    self.chat_status.set(value)
        except queue.Empty:
            pass
        self.after(250, self.pump)

    def close(self):
        self.obs_generation += 1
        self.app.twigs_window = None
        self.destroy()
