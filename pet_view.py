"""Pet, observation and audio behaviour shared by the current interface.

Kept separate from layout so the adaptive UI can be redesigned without touching
privacy-sensitive logic (observation, AI phrases, sounds, themes).
"""
import copy
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox

import local_assistant
import observer
import twigs_state
from desktop_pet import DesktopPet
from pet_personality import Personality
from theme import ACCENT, ACCENT2, BG, BORDER, DIM, MUTED, SURFACE, SURFACE_ALT, TEXT, font


class PetMixin:
    def persist_twigs(self):
        try:
            twigs_state.save(self.twigs)
        except OSError as exc:
            # Never silently claim sensitive data or settings were saved.
            messagebox.showerror('Не удалось сохранить данные Твигса', str(exc), parent=self)

    def update_twigs_visibility(self):
        button = self.nav_buttons.get('twigs')
        if button:
            if self.twigs['pet_enabled']:
                button.pack(fill='x', pady=1)
            else:
                button.pack_forget()
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.obs_status.set('Наблюдение доступно только в Windows' if sys.platform != 'win32' else ('Наблюдение включено' if self.twigs['observe'] else 'Наблюдение выключено'))
        self.paint_watch_indicator()
        if self.desktop_pet_window:
            if not self.twigs['pet_enabled'] or not self.twigs['desktop_pet']:
                self.hide_desktop_pet()
            else:
                self.desktop_pet_window.refresh()

    def paint_watch_indicator(self):
        """Small corner mark that observation is active; drawn, never blurred."""
        try:
            if self.twigs['observe']:
                self.toast_tone('Наблюдение включено — данные остаются на устройстве.', 'warn')
            self.paint_utility()
        except (AttributeError, tk.TclError):
            pass

    def react_pet(self, action):
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.pet_view.react(action)
        if self.desktop_pet_window and self.desktop_pet_window.winfo_exists():
            self.desktop_pet_window.view.react(action)

    def interact_pet(self, action):
        self.pet_ai_generation += 1
        try:
            twigs_state.interact(self.twigs, action)
        except ValueError as exc:
            return str(exc)
        result = self.pet_personality.phrase(action, sleeping=self.twigs['pet'].get('sleeping', False), settings=self.twigs['personality'])
        self.pet_reaction.set(result)
        self.react_pet(action)
        self.persist_twigs()
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.refresh_pet()
        self.maybe_generate_pet_phrase(action)
        return result

    def maybe_generate_pet_phrase(self, action):
        config = copy.deepcopy(self.twigs['personality'])
        model = self.twigs['model']
        now = time.monotonic()
        if not config['ai_phrases'] or not model or self.pet_ai_busy or now - self.last_pet_ai_time < 10:
            return
        self.last_pet_ai_time = now
        self.pet_ai_busy = True
        token = self.pet_ai_generation
        names = {'pet': 'погладили', 'feed': 'покормили', 'treat': 'угостили', 'play': 'поиграли',
                 'dance': 'предложили танцевать', 'sleep': 'уложили спать', 'wake': 'разбудили'}
        event = names[action]
        def work():
            try:
                text = local_assistant.chat(model, [('user', 'Тебя ' + event + '. Ответь одной короткой фразой без кавычек.')], personality=config)
            except Exception:
                text = ''  # The immediate offline phrase remains in place.
            self.pet_ai_results.put((token, config, model, ' '.join(text.split())[:240]))
        threading.Thread(target=work, daemon=True).start()

    def on_root_window_change(self, event):
        if event.widget is self and not self.closing.is_set():
            self.after(150, self.sync_desktop_pet)

    def sync_desktop_pet(self):
        if self.closing.is_set():
            return
        state = self.state()
        if state == 'iconic':
            # Never leave observation running with every indication hidden.
            if self.twigs['observe'] and (not self.twigs['pet_enabled'] or not self.twigs['desktop_pet']):
                self.twigs['observe'] = False
                if self.twigs_window and self.twigs_window.winfo_exists():
                    self.twigs_window.observe_var.set(False)
                self.observation_changed()
                self.persist_twigs()
            if self.twigs_window and self.twigs_window.winfo_exists() and self.twigs_window.state() != 'withdrawn':
                self.twigs_window.withdraw()
                self.panel_hidden_by_minimize = True
            if self.twigs['pet_enabled'] and self.twigs['desktop_pet'] and not self.desktop_suppressed and not self.desktop_pet_window:
                self.desktop_pet_window = DesktopPet(self)
        elif state == 'normal':
            if self.desktop_pet_window:
                self.hide_desktop_pet()
            if self.panel_hidden_by_minimize and self.twigs_window and self.twigs_window.winfo_exists():
                self.twigs_window.deiconify()
            self.panel_hidden_by_minimize = False
            self.desktop_suppressed = False

    def hide_desktop_pet(self):
        desktop, self.desktop_pet_window = self.desktop_pet_window, None
        if desktop:
            self.desktop_suppressed = True
            desktop.destroy()

    def restore_from_desktop(self):
        self.deiconify()
        self.lift()
        self.sync_desktop_pet()

    def open_twigs(self):
        if self.twigs_window and self.twigs_window.winfo_exists():
            self.twigs_window.lift()
        else:
            self.twigs_window = TwigsPanel(self)

    def open_preferences(self):
        self.open_twigs()
        self.twigs_window.tabs.select(self.twigs_window.prefs_tab)

    def observation_changed(self):
        self.observation_generation += 1
        if not self.twigs['observe']:
            self.current_snapshot = ''
            self.last_snapshot = ''
        self.update_twigs_visibility()
        if self.twigs['observe']:
            self.observe_now()

    def observe_now(self):
        if not self.twigs['observe'] or self.observation_busy:
            return
        self.observation_busy = True
        generation = self.observation_generation
        self.last_observation_time = time.monotonic()
        def work():
            try:
                self.observation_queue.put((generation, observer.snapshot(), None))
            except Exception as exc:
                self.observation_queue.put((generation, None, str(exc)))
        threading.Thread(target=work, daemon=True).start()

    def poll_observation(self):
        try:
            while True:
                generation, data, error = self.observation_queue.get_nowait()
                if isinstance(data, dict) and 'reaction' in data:
                    self.reaction_busy = False
                    if (generation == self.observation_generation and self.twigs['observe'] and not error
                            and data.get('personality') == self.twigs['personality']
                            and data.get('revision') == self.personality_revision):
                        text = str(data['reaction'])[:1000]
                        self.pet_reaction.set('Твигс: ' + text)
                        self.react_pet('reply')
                        self.twigs['chat'].append('Твигс: ' + text)
                        self.twigs['chat'] = self.twigs['chat'][-100:]
                        self.persist_twigs()
                        if self.twigs_window and self.twigs_window.winfo_exists():
                            self.twigs_window.append_chat('Твигс: ' + text, persist=False)
                    continue
                self.observation_busy = False
                if generation != self.observation_generation or not self.twigs['observe']:
                    continue
                if error:
                    if self.twigs_window and self.twigs_window.winfo_exists():
                        self.twigs_window.obs_status.set('Ошибка наблюдения: ' + error)
                    continue
                self.current_snapshot = json.dumps({'media': data.get('media'),
                                                       'titles': data.get('titles', [])[:20],
                                                       'processes': data.get('processes', [])[:40]},
                                                      ensure_ascii=False)[:3000]
                media = data.get('media') or {}
                if media.get('title'):
                    self.pet_reaction.set('Твигс: слушаем ' + str(media['title'])[:55])
                elif self.twigs['pet_enabled']:
                    self.pet_reaction.set('Твигс: я рядом!')
                signature = (media.get('title'), media.get('artist'), tuple(sorted(data.get('titles', []))), tuple(sorted(data.get('processes', []))))
                if (self.twigs['pet_enabled'] and self.twigs.get('auto_react') and self.twigs['model']
                        and signature != self.last_reaction_signature and not self.reaction_busy
                        and time.monotonic() - self.last_reaction_time >= 90):
                    self.last_reaction_signature = signature
                    self.last_reaction_time = time.monotonic()
                    self.reaction_busy = True
                    context, model, token = self.current_snapshot, self.twigs['model'], self.observation_generation
                    personality = copy.deepcopy(self.twigs['personality'])
                    revision = self.personality_revision
                    def react():
                        try:
                            response = local_assistant.chat(model, [('user', 'Коротко прокомментируй контекст. Не выдумывай детали.')], context, personality)
                            self.observation_queue.put((token, {'reaction': response, 'personality': personality, 'revision': revision}, None))
                        except Exception as exc:
                            self.observation_queue.put((token, {'reaction': '', 'personality': personality, 'revision': revision}, str(exc)))
                    threading.Thread(target=react, daemon=True).start()
                if self.current_snapshot != self.last_snapshot:
                    if self.twigs['pet_enabled']:
                        self.react_pet('music' if media.get('title') else 'observe')
                    self.twigs['observations'].append(self.current_snapshot)
                    self.twigs['observations'] = self.twigs['observations'][-100:]
                    self.persist_twigs()
                    self.last_snapshot = self.current_snapshot
                if self.twigs_window and self.twigs_window.winfo_exists():
                    media = data.get('media') or {}
                    self.twigs_window.obs_status.set(f'Наблюдение включено • окон: {len(data["titles"])} • трек: {media.get("title") or "нет данных"}')
        except queue.Empty:
            pass
        if self.twigs['observe'] and not self.observation_busy and time.monotonic() - self.last_observation_time >= 30:
            self.observe_now()
        self.after(1000, self.poll_observation)

    def pet_tick(self):
        if self.twigs['pet_enabled']:
            twigs_state.tick(self.twigs)
            self.persist_twigs()
            if self.twigs_window and self.twigs_window.winfo_exists():
                self.twigs_window.refresh_pet()
        self.after(60000, self.pet_tick)

    def play_sound(self, name):
        if not self.twigs['sound'] or sys.platform != 'win32':
            return
        try:
            import winsound
            winsound.PlaySound(str(self.asset_base / 'assets' / 'sounds' / (name + '.wav')),
                               winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError):
            pass

    def animate_page(self, page, generation):
        # A brief text reveal; never delays navigation or changes proxy state.
        labels = []
        def collect(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Label) and child is not self.status_label:
                    try:
                        labels.append((child, child.cget('fg'), child.cget('bg')))
                    except tk.TclError:
                        pass
                collect(child)
        collect(page)
        def frame(step):
            if not self.winfo_exists():
                return
            if generation != self.page_generation:
                for label, foreground, _background in labels:
                    try:
                        label.config(fg=foreground)
                    except tk.TclError:
                        pass
                return
            amount = min(1, step / 5)
            for label, foreground, background in labels:
                try:
                    fg = label.winfo_rgb(foreground)
                    bg = label.winfo_rgb(background)
                    rgb = tuple(int((b * (1 - amount) + f * amount) / 257) for f, b in zip(fg, bg))
                    label.config(fg='#%02x%02x%02x' % rgb)
                except tk.TclError:
                    pass
            if step < 5:
                self.after(25, lambda: frame(step + 1))
        frame(1)
