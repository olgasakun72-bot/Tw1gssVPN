import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import local_assistant
import observer
import twigs_state


class TwigsTests(unittest.TestCase):
    def test_opt_in_defaults(self):
        self.assertFalse(twigs_state.DEFAULT['observe'])
        self.assertFalse(twigs_state.DEFAULT['sound'])
        self.assertTrue(twigs_state.DEFAULT['splash'])

    def test_pet_effects_are_bounded_and_closed_time_does_not_tick(self):
        data = copy.deepcopy(twigs_state.DEFAULT)
        for _ in range(30):
            twigs_state.interact(data, 'feed')
        self.assertEqual(data['pet']['hunger'], 100)
        self.assertEqual(data['pet']['actions'], 30)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'pet.json'
            twigs_state.save(data, path)
            self.assertEqual(twigs_state.load(path)['pet'], data['pet'])
        with self.assertRaises(ValueError):
            twigs_state.interact(data, 'unknown')

    def test_export_selective_and_import_never_grants_observation(self):
        data = copy.deepcopy(twigs_state.DEFAULT)
        data['observe'] = True
        data['chat'] = ['Вы: секрет']
        data['observations'] = ['личные окна']
        exported = twigs_state.export_data(data, include_settings=True, include_chat=False)
        self.assertNotIn('chat', exported)
        self.assertNotIn('observe', exported['preferences'])
        exported['preferences']['observe'] = True
        fresh = copy.deepcopy(twigs_state.DEFAULT)
        imported = twigs_state.import_data(exported, fresh)
        self.assertFalse(imported['observe'])
        self.assertEqual(imported['chat'], [])
        self.assertEqual(imported['pet'], data['pet'])
        with self.assertRaises(ValueError):
            twigs_state.import_data({'format': 'other'}, fresh)

    def test_corrupt_files_and_invalid_values(self):
        data = twigs_state.validated({'observe': 'yes', 'pet': {'hunger': -20}, 'colors': {'text': '#xxx123'}})
        self.assertFalse(data['observe'])
        self.assertEqual(data['pet']['hunger'], 0)
        self.assertEqual(data['colors']['text'], twigs_state.DEFAULT['colors']['text'])
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'pet.json'
            file.write_text('{broken', encoding='utf-8')
            self.assertEqual(twigs_state.load(file), twigs_state.DEFAULT)

    def test_local_chat_constructs_no_tools_and_stays_local(self):
        with patch('local_assistant.request', return_value={'message': {'content': 'Мур!'}}) as req:
            self.assertEqual(local_assistant.chat('test', [('user', 'Привет')], 'Spotify'), 'Мур!')
        path, payload = req.call_args.args
        self.assertEqual(path, '/api/chat')
        self.assertNotIn('tools', payload)
        self.assertFalse(payload['stream'])
        self.assertEqual(local_assistant.BASE, 'http://127.0.0.1:11434')
        with self.assertRaises(ValueError):
            local_assistant.request('/redirect')

    def test_observation_is_empty_on_non_windows(self):
        with patch('observer.os.name', 'posix'):
            self.assertEqual(observer.snapshot(), {'titles': [], 'processes': [], 'media': None})


if __name__ == '__main__':
    unittest.main()
