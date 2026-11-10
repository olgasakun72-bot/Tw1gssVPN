import copy
import random
import unittest

from pet_personality import PHRASES, Personality
from twigs_state import DEFAULT


class PersonalityTests(unittest.TestCase):
    def setUp(self):
        self.personality = Personality(random.Random(19))
        self.pet = copy.deepcopy(DEFAULT['pet'])

    def test_action_variations_avoid_immediate_repeats(self):
        emotions = []
        phrases = []
        for index in range(20):
            self.personality.react('pet', index * 10)
            emotions.append(self.personality.frame(self.pet, True, index * 10)[0])
            phrases.append(self.personality.phrase('pet'))
        self.assertEqual(set(emotions), {'shy', 'happy'})
        self.assertGreater(len(set(phrases)), 2)
        for sequence in (emotions, phrases):
            self.assertTrue(all(a != b for a, b in zip(sequence, sequence[1:])))
        self.assertIn(self.personality.phrase('pet', sleeping=True), PHRASES['pet_sleep'])

    def test_sleep_takes_precedence_then_waking_reacts(self):
        self.personality.react('pet', 1)
        self.pet['sleeping'] = True
        self.assertEqual(self.personality.frame(self.pet, True, 1)[0], 'sleep')
        self.pet['sleeping'] = False
        self.personality.react('wake', 3)
        self.assertIn(self.personality.frame(self.pet, True, 3)[0], ('surprise', 'curious'))

    def test_idle_and_blink_are_timed_and_dont_change_pet(self):
        before = copy.deepcopy(self.pet)
        self.personality.frame(self.pet, True, 10)
        blink = self.personality.next_blink
        self.assertEqual(self.personality.frame(self.pet, True, blink), ('sleep', 'blink'))
        self.assertLessEqual(self.personality.blink_until - blink, .21)
        idle = max(self.personality.next_idle, self.personality.blink_until)
        self.personality.next_blink = idle + 100
        mood, action = self.personality.frame(self.pet, True, idle)
        self.assertIn(mood, ('curious', 'shy', 'happy', 'neutral'))
        self.assertIn(action, ('look', 'settle', 'sway'))
        self.assertEqual(before, self.pet)
        self.assertGreater(self.personality.next_idle, self.personality.until)

    def test_reduced_motion_no_idle_or_blink_but_actions_remain_visible(self):
        self.personality.react('hover', 10)
        self.assertEqual(self.personality.frame(self.pet, False, 10), ('neutral', ''))
        self.assertEqual(self.personality.frame(self.pet, False, 1000), ('neutral', ''))
        self.personality.react('pet', 1001)
        self.assertIn(self.personality.frame(self.pet, False, 1001)[0], ('shy', 'happy'))
        self.assertEqual(self.personality.frame(self.pet, False, 1010), ('neutral', ''))
        self.assertEqual(self.personality.frame(self.pet, True, 1010), ('neutral', ''))
        self.assertGreater(self.personality.next_idle, 1010)
        self.assertGreater(self.personality.next_blink, 1010)

    def test_needs_influence_idle_base_without_changes(self):
        self.pet['energy'] = 10
        self.assertEqual(self.personality.frame(self.pet, False, 2)[0], 'shy')
        self.pet['energy'] = 90
        self.pet['hunger'] = 10
        self.assertEqual(self.personality.frame(self.pet, False, 3)[0], 'curious')
        self.pet['hunger'] = 90
        self.pet['mood'] = 10
        self.assertEqual(self.personality.frame(self.pet, False, 4)[0], 'shy')


if __name__ == '__main__':
    unittest.main()
