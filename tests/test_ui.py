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
    from widgets import Drawer, Island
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

    def test_round_button_and_drawer_are_the_interface(self):
        with patch('tw1gss.load_settings', return_value=dict(BASE_SETTINGS)), \
             patch('tw1gss.save_settings'), \
             patch('tw1gss.updater.check_for_update', return_value=None), \
             patch('twigs_state.load', return_value=quiet_twigs()), \
             patch('twigs_state.save'):
            app = tw1gss.App()
            try:
                app.update()
                # the big round button is the only connect control
                self.assertEqual(app.page_key, 'home')
                self.assertEqual(app.power.state, 'off')
                self.assertFalse(hasattr(app, 'react_pet'))
                self.assertFalse(hasattr(app, 'pet_image'))
                # drawer opens with an animated slide and closes with its X
                app.toggle_drawer(True)
                self.assertTrue(app.drawer_open)
                self.assertEqual(len(app.drawer.items), 5)
                self.assertIn('Сайт', [item[1] for item in app.drawer.items])
                app.drawer.animate(True, Drawer.STEPS)
                self.assertEqual(app.drawer.slide, 1.0)
                app.drawer._click(type('E', (), {'x': app.drawer.WIDTH - 30, 'y': 36})())
                self.assertFalse(app.drawer_open)
                # pages keep their own island and the island is the picker
                for key in ('servers', 'settings', 'help', 'home'):
                    app.show_page(key)
                    app.update()
                    self.assertIsNotNone(app.island)
                self.assertFalse(app.island.expanded)
                app.island.toggle_expanded(True)
                self.assertTrue(app.island.expanded)
                self.assertIsNone(app.island._row_rects()[2])   # offline: no disconnect row
            finally:
                app.close()

    def test_quiet_and_motion_preferences_are_saved(self):
        saved = {}
        with patch('tw1gss.load_settings', return_value=dict(BASE_SETTINGS)), \
             patch('tw1gss.save_settings'), \
             patch('tw1gss.updater.check_for_update', return_value=None), \
             patch('twigs_state.load', return_value=quiet_twigs()), \
             patch('twigs_state.save', side_effect=lambda value: saved.update(value)) as save:
            app = tw1gss.App()
            try:
                app.update()
                app.show_page('settings')
                app.update()
                app.motion_var.set(False)
                app.on_motion()
                app.quiet_var.set(True)
                app.on_quiet()
                self.assertFalse(app.motion)
                self.assertTrue(app.quiet)
                self.assertTrue(saved['quiet'])
                self.assertFalse(saved['motion'])
                self.assertGreaterEqual(save.call_count, 2)
            finally:
                app.close()


if __name__ == '__main__':
    unittest.main()
