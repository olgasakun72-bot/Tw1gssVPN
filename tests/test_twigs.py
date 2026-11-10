import asyncio
import copy
import datetime
import sys
import types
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

    def test_sleep_and_wake_actions_and_tick(self):
        data = copy.deepcopy(twigs_state.DEFAULT)
        twigs_state.interact(data, 'sleep')
        self.assertTrue(data['pet']['sleeping'])
        with self.assertRaisesRegex(ValueError, 'спит'):
            twigs_state.interact(data, 'play')
        twigs_state.tick(data)
        self.assertEqual(data['pet']['energy'], 79)
        self.assertEqual(data['pet']['hunger'], 74)
        twigs_state.interact(data, 'wake')
        twigs_state.interact(data, 'dance')
        self.assertFalse(data['pet']['sleeping'])
        self.assertEqual(data['pet']['energy'], 74)
        twigs_state.tick(data)
        self.assertEqual(data['pet']['energy'], 73)

    def test_desktop_defaults_and_legacy_state(self):
        state = twigs_state.validated({'pet': {'hunger': 44}, 'observe': True})
        self.assertTrue(state['desktop_pet'])
        self.assertFalse(state['desktop_reactions'])
        self.assertFalse(state['pet']['sleeping'])
        self.assertTrue(state['observe'])
        state['desktop_pet'] = False
        exported = twigs_state.export_data(state, include_settings=True)
        self.assertFalse(exported['preferences']['desktop_pet'])
        self.assertNotIn('observe', exported['preferences'])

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

    def test_personality_defaults_validation_backup_and_no_permission_import(self):
        fresh = copy.deepcopy(twigs_state.DEFAULT)
        self.assertFalse(fresh['personality']['adult'])
        self.assertFalse(fresh['personality']['ai_phrases'])
        data = twigs_state.validated({'personality': {'preset': 'Неизвестный',
            'traits': {'warmth': 99, 'humor': True, 'boldness': -10},
            'adult': False, 'profanity': True, 'insults': True}})
        self.assertEqual(data['personality']['preset'], 'Нежная')
        self.assertEqual(data['personality']['traits'], {'warmth': 2, 'humor': 0, 'boldness': 0})
        self.assertFalse(data['personality']['profanity'])
        self.assertFalse(data['personality']['insults'])
        source = copy.deepcopy(fresh)
        source['personality'].update({'adult': True, 'profanity': True, 'insults': True, 'ai_phrases': True,
                                      'preset': 'Дерзкая', 'traits': {'warmth': 0, 'humor': 1, 'boldness': 2}})
        exported = twigs_state.export_data(source)
        prefs = exported['preferences']['personality']
        self.assertNotIn('adult', prefs)
        self.assertNotIn('ai_phrases', prefs)
        prefs.update({'adult': True, 'profanity': True, 'insults': True, 'ai_phrases': True})
        imported = twigs_state.import_data(exported, fresh)
        self.assertEqual(imported['personality']['preset'], 'Дерзкая')
        for key in ('adult', 'profanity', 'insults', 'ai_phrases'):
            self.assertFalse(imported['personality'][key])
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'twigs.json'
            twigs_state.save(source, file)
            self.assertEqual(twigs_state.load(file)['personality'], source['personality'])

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

    def test_media_metadata_snapshot(self):
        class Props:
            title, artist, album_title = 'Song', 'Artist', 'Album'
        class Timeline:
            position, end_time = datetime.timedelta(seconds=42), datetime.timedelta(seconds=180)
        class Playback:
            playback_status = 'playing'
        class Session:
            source_app_user_model_id = 'player'
            async def try_get_media_properties_async(self):
                return Props()
            def get_timeline_properties(self):
                return Timeline()
            def get_playback_info(self):
                return Playback()
        class Manager:
            @classmethod
            async def request_async(cls):
                return cls()
            def get_current_session(self):
                return Session()
        names = ('winrt', 'winrt.windows', 'winrt.windows.media', 'winrt.windows.media.control')
        modules = {name: types.ModuleType(name) for name in names}
        modules[names[-1]].GlobalSystemMediaTransportControlsSessionManager = Manager
        with patch.dict(sys.modules, modules):
            data = asyncio.run(observer.media_snapshot())
        self.assertEqual((data['title'], data['artist'], data['album']), ('Song', 'Artist', 'Album'))
        self.assertEqual((data['position'], data['duration']), (42, 180))

    def test_observation_is_empty_on_non_windows(self):
        with patch('observer.os.name', 'posix'):
            self.assertEqual(observer.snapshot(), {'titles': [], 'processes': [], 'media': None})


if __name__ == '__main__':
    unittest.main()
