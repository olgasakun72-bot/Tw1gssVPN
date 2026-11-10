"""Window lifecycle tests run where Tk and a display are available (Windows CI)."""
import copy
import os
import socket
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
                app.copy_brave()
                self.assertIn(f'socks5://127.0.0.1:{port}', app.clipboard_get())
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


if __name__ == '__main__':
    unittest.main()
