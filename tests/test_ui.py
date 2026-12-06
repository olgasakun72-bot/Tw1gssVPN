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
    from widgets import Island
except ImportError:
    tkinter = None
    tw1gss = None
    Island = None


BASE_SETTINGS = {'port': '1080', 'preset': 'TCP + TLS', 'url': 'https://example.com/',
                 'language': 'ru', 'whitelist_enabled': False, 'whitelist_hosts': '',
                 'blocked_hosts': '', 'catalog_url': '', 'catalog_seen': True,
                 'server': '', 'chain': ''}


def quiet_twigs(app_settings=None):
    return {**copy.deepcopy(twigs_state.DEFAULT), 'terms_seen': True, 'splash': False}


@unittest.skipUnless(tw1gss is not None and (os.name == 'nt' or os.environ.get('DISPLAY')),
                     'Tk and a display are required')
class WindowTests(unittest.TestCase):
    def test_connect_copy_check_stop_and_pages(self):
        with patch('tw1gss.load_settings', return_value=dict(BASE_SETTINGS)), \
             patch('tw1gss.save_settings'), patch('tw1gss.check_https', return_value=(200, 'OK')), \
             patch('tw1gss.updater.check_for_update', return_value=None), \
             patch('twigs_state.load', return_value=quiet_twigs()), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            try:
                app.update()
                for key in ('home', 'servers', 'settings', 'help'):
                    app.show_page(key)
                    app.update()
                app.show_page('settings')
                with socket.socket() as sock:
                    sock.bind(('127.0.0.1', 0))
                    port = sock.getsockname()[1]
                app.port.set(str(port))
                self.assertIn('несохран', app.update_status.get())
                app.start_proxy()
                deadline = time.monotonic() + 8
                while not app.ready and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.02)
                self.assertTrue(app.ready)
                self.assertEqual(app.address.get(), f'127.0.0.1:{port}')
                # the Dynamic Island is the only connection control
                self.assertEqual(app.island.state['status'], 'on')
                app.check()
                deadline = time.monotonic() + 5
                while app.checking and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.01)
                self.assertFalse(app.checking)
                self.assertIn('200 OK', app.result.get())
                if os.name == 'nt':
                    app.copy_brave()
                    self.assertIn(f'socks5://127.0.0.1:{port}', app.clipboard_get())
                app.stop_proxy()
                self.update_and_settle(app)
                self.assertEqual(app.island.state['status'], 'off')
                self.assertEqual(app.address.get(), 'Нет активного адреса')
                app.open_twigs()
                app.update()
                self.assertFalse(app.twigs['observe'])
                app.twigs_window.do_pet('feed')
                self.assertEqual(app.twigs['pet']['actions'], 1)
                app.twigs_window.close()
            finally:
                app.close()

    def test_island_server_picker_and_adaptive_layout(self):
        server = {'name': 'DE-1', 'country': 'DE', 'city': 'Frankfurt',
                  'host': 'de1.example.net', 'port': 1080, 'protocol': 'socks5'}
        with patch('tw1gss.load_settings', return_value=dict(BASE_SETTINGS)), \
             patch('tw1gss.save_settings'), \
             patch('tw1gss.server_catalog.load_local', return_value=[]), \
             patch('tw1gss.updater.check_for_update', return_value=None), \
             patch('twigs_state.load', return_value=quiet_twigs()), \
             patch('twigs_state.save'), \
             patch('tw1gss.server_catalog.fetch', return_value=[tw1gss.server_catalog.Server(server)]):
            app = tw1gss.App()
            try:
                app.update()
                self.assertIn(app.layout_mode, ('desktop', 'wide'))
                app.geometry('380x640')
                app.update()
                # a real window manager reports the new width; drive it directly so
                # the breakpoint switch is verified even under a headless display
                app.apply_layout(380, force=True)
                self.assertEqual(app.layout_mode, 'compact')
                app.apply_layout(1280, force=True)
                self.assertEqual(app.layout_mode, 'wide')
                app.show_page('servers')
                app.update()
                app.catalog_url.set('https://example.supabase.co/rest/v1/tw1gss_servers')
                app.refresh_catalog()
                deadline = time.monotonic() + 5
                while app.catalog_busy and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.02)
                self.assertEqual(len(app.server_list), 1)
                app.choose_server(app.server_list[0])
                app.update()
                self.assertEqual(app.island.state['country'], 'DE')
                self.assertEqual(app.island.state['city'], 'Frankfurt')
                # clicking the capsule expands the dropdown instead of leaving the page
                app.show_page('home')
                app.update()
                app.island._click(type('E', (), {'x': 30, 'y': 20, 'widget': app.island})())
                self.assertTrue(app.island.expanded)
                self.assertEqual(app.page_key, 'home')
                # picking a row from the sheet selects that server
                app.island.app.choose_server(app.server_list[0])
                app.update()
                self.assertEqual(app.server_choice.get(), app.server_list[0].key)
                self.assertEqual(app.page_key, 'home')  # picking never navigates away
            finally:
                app.close()

    def test_relay_route_and_whitelist_validation(self):
        server = {'name': 'NL-1', 'country': 'NL', 'host': 'nl.example.net', 'port': 1080}
        with patch('tw1gss.load_settings', return_value=dict(BASE_SETTINGS)), \
             patch('tw1gss.save_settings'), \
             patch('tw1gss.server_catalog.load_local',
                   return_value=[tw1gss.server_catalog.Server(server)]), \
             patch('tw1gss.updater.check_for_update', return_value=None), \
             patch('twigs_state.load', return_value=quiet_twigs()), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            try:
                app.update()
                # picking a server is enough: traffic is relayed through it
                app.server_choice.set('nl.example.net:1080')
                policy, chain = app.build_policy_and_chain(app.settings_values())
                self.assertEqual(policy.default, 'relay')
                self.assertEqual(policy.route_for('example.com'), 'relay')
                self.assertEqual([hop.host for hop in chain], ['nl.example.net'])
                # allowlisted hosts stay direct even in relay mode
                app.whitelist_hosts.set('bank.example')
                policy, _ = app.build_policy_and_chain(app.settings_values())
                self.assertEqual(policy.route_for('bank.example'), 'direct')
                # bypass without any server is rejected before starting
                app.server_choice.set('')
                app.whitelist_enabled.set(True)
                with self.assertRaises(ValueError):
                    app.build_policy_and_chain(app.settings_values())
                app.whitelist_enabled.set(False)
                app.server_choice.set('nl.example.net:1080')
                self.assertEqual(app.profile_text('TCP + TLS'), 'TCP + TLS · через NL')
            finally:
                app.close()

    @staticmethod
    def update_and_settle(app):
        for _ in range(5):
            app.update()
            time.sleep(.01)

    def test_language_choice_is_saved(self):
        with patch('tw1gss.load_settings', return_value={**BASE_SETTINGS, 'language': 'en'}), \
             patch('tw1gss.save_settings') as save, \
             patch('tw1gss.updater.check_for_update', return_value=None), \
             patch('twigs_state.load', return_value=quiet_twigs()), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            try:
                app.update()
                app.show_page('settings')
                app.update()
                self.assertEqual(app.language_choice.get(), 'English (partial)')
                app.language_choice.set(list(tw1gss.i18n.LANGUAGES)[0])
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
                with patch('pet_view.local_assistant.chat', side_effect=answer) as chat:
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
             patch('twigs_state.save'), patch('pet_view.observer.snapshot') as observe:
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
                if app.desktop_pet_window is None:
                    # Minimal windows without a window manager never deliver the
                    # Unmap notification; exercise the same handler explicitly.
                    app.sync_desktop_pet()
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
