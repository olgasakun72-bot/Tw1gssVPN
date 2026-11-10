import http.server
import json
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import local_assistant


class Stub(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.server.redirect:
            self.send_response(302)
            self.send_header('Location', 'https://example.org/')
            self.end_headers()
            return
        data = json.dumps({'models': [{'name': 'test:1'}]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.server.received = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({'message': {'content': 'Привет!'}}).encode())

    def log_message(self, *args):
        pass


class LocalAssistantNetworkTests(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        self.server.redirect = False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = patch('local_assistant.BASE', f'http://127.0.0.1:{self.server.server_port}')
        self.base.start()

    def tearDown(self):
        self.base.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_local_models_and_chat(self):
        self.assertEqual(local_assistant.models(), ['test:1'])
        self.assertEqual(local_assistant.chat('test:1', [('user', 'Привет')]), 'Привет!')
        self.assertFalse(self.server.received['stream'])
        self.assertNotIn('tools', self.server.received)

    def test_personality_instructions_and_no_implicit_adult_mode(self):
        local_assistant.chat('test:1', [('user', 'привет')])
        system = self.server.received['messages'][0]['content']
        self.assertIn('Без мата, оскорблений и взрослых тем', system)
        config = {'adult': True, 'profanity': True, 'insults': False,
                  'traits': {'warmth': 0, 'humor': 2, 'boldness': 2}}
        local_assistant.chat('test:1', [('user', 'привет')], personality=config)
        system = self.server.received['messages'][0]['content']
        for expected in ('Мат допустим', 'Не оскорбляй', 'дерзко', 'игриво'):
            self.assertIn(expected, system)
        self.assertNotIn('tools', self.server.received)

    def test_remote_redirect_is_never_followed(self):
        self.server.redirect = True
        with self.assertRaises(HTTPError) as err:
            local_assistant.models()
        self.assertEqual(err.exception.code, 302)


if __name__ == '__main__':
    unittest.main()
