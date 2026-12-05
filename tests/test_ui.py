"""Window lifecycle tests run where Tk and a display are available (Windows CI)."""
import copy
import os
import socket
import threading
import time
import unittest
from unittest.mock import patch

try:
    import tkinter
    import tw1gss
    import twigs_state
except ImportError:
    tkinter = None
    tw1gss = None


@unittest.skipUnless(tw1gss is not None and (os.name == 'nt' or os.environ.get('DISPLAY')),
                     'Tk and a display are required')
class WindowTests(unittest.TestCase):
    def test_start_copy_check_stop_and_settings(self):
        with patch('tw1gss.load_settings', return_value={'port': '1080', 'preset': 'TCP: разделение', 'url': 'https://example.com/'}), \
             patch('tw1gss.save_settings'), patch('tw1gss.check_https', return_value=(200, 'OK')), \
             patch('twigs_state.load', return_value={**copy.deepcopy(twigs_state.DEFAULT), 'terms_seen': True, 'splash': False}), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            try:
                app.update()
                app.show_page('settings')
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1', 0))
                    port = sock.getsockname()[1]
                app.port.set(str(port))
                self.assertIn('несохран', app.settings_note.get())
                app.start_proxy()
                deadline = time.monotonic() + 8
                while not app.ready and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.02)
                self.assertTrue(app.ready)
                self.assertEqual(app.address.get(), f'127.0.0.1:{port}')
                self.assertEqual(str(app.port_entry['state']), 'disabled')
                if os.name == 'nt':
                    app.copy_brave()
                    self.assertIn(f'socks5://127.0.0.1:{port}', app.clipboard_get())
                else:
                    self.assertEqual(str(app.brave_button['state']), 'disabled')
                app.show_page('overview')
                app.check()
                deadline = time.monotonic() + 5
                while app.checking and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.01)
                self.assertFalse(app.checking)
                self.assertIn('200 OK', app.result.get())
                app.stop_proxy()
                self.assertEqual(app.address.get(), 'Нет активного адреса')
                self.assertEqual(str(app.port_entry['state']), 'normal')
                self.assertEqual(str(app.brave_button['state']), 'disabled')
                app.show_page('help')
                app.update()
                app.open_twigs()
                app.update()
                self.assertFalse(app.twigs['observe'])
                app.twigs_window.do_pet('feed')
                self.assertEqual(app.twigs['pet']['actions'], 1)
                app.twigs_window.close()
            finally:
                app.close()
    def test_english_preview_and_language_setting(self):
        with patch('tw1gss.load_settings', return_value={'port': '1080', 'preset': 'TCP: разделение', 'url': 'https://example.com/', 'language': 'en'}), \
             patch('tw1gss.save_settings') as save, \
             patch('twigs_state.load', return_value={**copy.deepcopy(twigs_state.DEFAULT), 'terms_seen': True, 'splash': False}), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            try:
                app.update()
                self.assertEqual(app.nav_buttons['overview'].cget('text'), '01    Overview')
                self.assertEqual(app.primary_button.cget('text'), 'Start proxy')
                self.assertEqual(app.status.get(), 'Proxy stopped')
                app.language_choice.set('Русский')
                self.assertTrue(app.save_clicked())
                self.assertEqual(save.call_args.args[0]['language'], 'ru')
            finally:
                app.close()

    def test_personality_controls_and_stale_ai_replies(self):
        with patch('tw1gss.load_settings', return_value={'port': '1080', 'preset': 'TCP: разделение', 'url': 'https://example.com/'}), \
             patch('tw1gss.save_settings'), \
             patch('twigs_state.load', return_value={**copy.deepcopy(twigs_state.DEFAULT), 'terms_seen': True, 'splash': False}), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            release = threading.Event()
            try:
                app.open_twigs()
                app.update()
                panel = app.twigs_window
                panel.personality_preset.set('Дерзкая')
                panel.select_personality_preset()
                self.assertEqual(app.twigs['personality']['traits']['boldness'], 2)
                self.assertFalse(app.twigs['personality']['adult'])
                panel.trait_vars['warmth'].set(2)
                panel.change_traits()
                self.assertEqual(app.twigs['personality']['preset'], 'Своя')
                panel.adult_var.set(True)
                with patch('twigs_panel.messagebox.askyesno', return_value=False):
                    panel.toggle_adult()
                self.assertFalse(app.twigs['personality']['adult'])
                panel.adult_var.set(True)
                with patch('twigs_panel.messagebox.askyesno', return_value=True):
                    panel.toggle_adult()
                panel.profanity_var.set(True)
                panel.insults_var.set(True)
                panel.save_personality()
                self.assertTrue(app.twigs['personality']['profanity'])
                panel.adult_var.set(False)
                panel.toggle_adult()
                self.assertFalse(app.twigs['personality']['profanity'])
                self.assertFalse(app.twigs['personality']['insults'])
                # A slow local model cannot overwrite a newer interaction.
                panel.ai_phrases_var.set(True)
                panel.save_personality()
                app.twigs['model'] = 'local-test'
                def answer(*args, **kwargs):
                    release.wait(3)
                    return 'Устаревшая реплика'
                with patch('tw1gss.local_assistant.chat', side_effect=answer) as chat:
                    app.interact_pet('feed')
                    self.assertTrue(app.pet_ai_busy)
                    newer = app.interact_pet('pet')
                    release.set()
                    deadline = time.monotonic() + 5
                    while app.pet_ai_busy and time.monotonic() < deadline:
                        app.update()
                        time.sleep(.03)
                    self.assertFalse(app.pet_ai_busy)
                    self.assertEqual(app.pet_reaction.get(), newer)
                    self.assertEqual(chat.call_count, 1)
                    self.assertNotIn('context', chat.call_args.kwargs)
            finally:
                release.set()
                app.close()

    def test_desktop_pet_minimize_restore_and_privacy(self):
        with patch('tw1gss.load_settings', return_value={'port': '1080', 'preset': 'TCP: разделение', 'url': 'https://example.com/'}), \
             patch('tw1gss.save_settings'), \
             patch('twigs_state.load', return_value={**copy.deepcopy(twigs_state.DEFAULT), 'terms_seen': True, 'splash': False}), \
             patch('twigs_state.save'), patch('tw1gss.observer.snapshot') as observe:
            app = tw1gss.App()
            try:
                app.update()
                # Test the real window manager minimize path, not just the state logic.
                app.open_twigs()
                app.update()
                panel = app.twigs_window
                app.iconify()
                deadline = time.monotonic() + 5
                while (not app.desktop_pet_window or not app.desktop_pet_window.winfo_ismapped()) and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.03)
                self.assertEqual(app.state(), 'iconic')
                self.assertIsNotNone(app.desktop_pet_window)
                self.assertTrue(app.desktop_pet_window.winfo_ismapped())
                self.assertEqual(panel.state(), 'withdrawn')
                self.assertFalse(app.twigs['observe'])
                observe.assert_not_called()
                desktop = app.desktop_pet_window
                for name in ('neutral', 'happy', 'sleep', 'surprise', 'curious', 'shy', 'thoughtful', 'excited', 'sad'):
                    self.assertIsNot(desktop.view.images[name], app.pet_image)
                desktop.perform('pet')
                self.assertEqual(app.twigs['pet']['actions'], 1)
                self.assertEqual(desktop.view.current_action, 'pet')
                desktop.perform('sleep')
                self.assertTrue(app.twigs['pet']['sleeping'])
                self.assertEqual(desktop.view.itemcget(desktop.view.sprite, 'image'), str(desktop.view.images['sleep']))
                desktop.perform('wake')
                self.assertFalse(app.twigs['pet']['sleeping'])
                app.twigs['motion'] = False
                desktop.perform('pet')
                desktop.view.draw()
                self.assertEqual(desktop.view.coords(desktop.view.sprite), [84.0, 83.0])
                self.assertEqual(desktop.view.itemcget(desktop.view.particle, 'text'), '')
                app.twigs['motion'] = True
                app.twigs['observe'] = True
                desktop.refresh()
                self.assertIn('НАБЛЮДЕНИЕ', desktop.status.get())
                with patch('desktop_pet.messagebox.askyesno', return_value=False):
                    desktop.hide_for_now()
                self.assertIs(app.desktop_pet_window, desktop)
                self.assertTrue(app.twigs['observe'])
                with patch('desktop_pet.messagebox.askyesno', return_value=True):
                    desktop.hide_for_now()
                self.assertFalse(app.twigs['observe'])
                self.assertIsNone(app.desktop_pet_window)
                app.restore_from_desktop()
                app.update()
                self.assertIsNone(app.desktop_pet_window)
                self.assertEqual(app.state(), 'normal')
                self.assertEqual(panel.state(), 'normal')
                panel.close()
                app.twigs['desktop_pet'] = False
                app.twigs['observe'] = True
                with patch.object(app, 'state', return_value='iconic'):
                    app.sync_desktop_pet()
                self.assertIsNone(app.desktop_pet_window)
                self.assertFalse(app.twigs['observe'])
            finally:
                app.close()



if __name__ == '__main__':
    unittest.main()
