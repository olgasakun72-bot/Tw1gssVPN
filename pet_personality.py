"""Local, lightweight variety for Twigs; no sensing, network or persistent data.

The personality is deliberately a small simulation, not a claim of real emotions.
A clock and RNG can be supplied by callers/tests.
"""
import random


REACTIONS = {
    'pet': ('shy', 'happy', 'shy'),
    'feed': ('happy', 'curious', 'happy'),
    'treat': ('happy', 'surprise', 'shy'),
    'play': ('happy', 'curious', 'surprise'),
    'dance': ('happy', 'curious'),
    'sleep': ('sleep',),
    'wake': ('surprise', 'curious'),
    'proxy_on': ('happy', 'curious'),
    'proxy_off': ('neutral', 'shy'),
    'proxy_error': ('surprise', 'curious'),
    'reply': ('curious', 'happy', 'shy'),
    'observe': ('curious', 'shy'),
    'music': ('happy', 'curious'),
    'hover': ('curious', 'shy'),
}

PHRASES = {
    'feed': ('Мур! Спасибо за еду!', 'Вкусно! Спасибо, что покормил.', 'Спасибо! Мисочка опустела.'),
    'pet': ('Мррр… Как приятно!', 'Ещё немного? ♡', 'Уютно рядом с тобой.', 'Мур-мур!'),
    'pet_sleep': ('Мрр… даже во сне приятно.', 'Тихое сонное мурчание…'),
    'treat': ('Вкусняшка! Спасибо!', 'О, это мне? Мур!', 'Какое приятное угощение!'),
    'play': ('Ура, поиграем!', 'Лови меня!', 'Ещё раз! Мне весело.'),
    'dance': ('Танцую для тебя!', 'Лапки сами пустились в пляс!', 'Поймала ритм!'),
    'sleep': ('Спокойной ночи…', 'Устроюсь поудобнее…', 'Мрр… пора отдохнуть.'),
    'wake': ('Доброе утро!', 'Уже просыпаюсь…', 'Я снова рядом!'),
}


class Personality:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.last = {}
        self.action = ''
        self.expression = 'neutral'
        self.until = 0.0
        self.next_idle = 0.0
        self.next_blink = 0.0
        self.blink_until = 0.0

    def choose(self, key, choices):
        choices = tuple(choices)
        alternatives = tuple(x for x in choices if x != self.last.get(key))
        choice = self.rng.choice(alternatives or choices)
        self.last[key] = choice
        return choice

    def phrase(self, action, sleeping=False):
        key = 'pet_sleep' if action == 'pet' and sleeping else action
        return self.choose('phrase:' + key, PHRASES[key])

    def react(self, action, now):
        self.action = action
        self.expression = self.choose('reaction:' + action, REACTIONS.get(action, ('neutral',)))
        self.until = now + (1.3 if action == 'hover' else self.rng.uniform(1.8, 2.7))
        self.next_idle = self.until + self.rng.uniform(5, 12)
        self.blink_until = 0.0

    def frame(self, pet, motion, now):
        """Return expression and action. Idle/blink never touch the stored pet."""
        if pet.get('sleeping'):
            return 'sleep', self.action if now < self.until else ''
        if now < self.until and (motion or self.action not in ('look', 'settle', 'sway', 'hover', 'blink')):
            return self.expression, self.action
        if not motion:
            # Reinitialise timers so turning animation back on doesn't trigger a burst.
            self.next_idle = self.next_blink = self.blink_until = 0.0
            return self.base_mood(pet), ''
        if not self.next_blink:
            self.next_blink = now + self.rng.uniform(3.0, 7.0)
        if now >= self.next_blink:
            self.blink_until = now + self.rng.uniform(.12, .21)
            self.next_blink = now + self.rng.uniform(3.0, 7.0)
        if now < self.blink_until:
            return 'sleep', 'blink'
        if not self.next_idle:
            self.next_idle = now + self.rng.uniform(5, 12)
        if now >= self.next_idle:
            if pet['energy'] <= 20:
                choices = ('shy', 'sleep', 'neutral')
            elif pet['hunger'] <= 25:
                choices = ('curious', 'shy', 'surprise')
            elif pet['mood'] <= 25:
                choices = ('shy', 'neutral', 'curious')
            else:
                choices = ('curious', 'shy', 'happy', 'neutral')
            self.action = self.choose('idle_action', ('look', 'settle', 'sway'))
            self.expression = self.choose('idle_expression', choices)
            self.until = now + self.rng.uniform(.7, 1.6)
            self.next_idle = self.until + self.rng.uniform(5, 12)
            return self.expression, self.action
        return self.base_mood(pet), ''

    @staticmethod
    def base_mood(pet):
        if pet['energy'] <= 15 or pet['mood'] <= 15:
            return 'shy'
        if pet['hunger'] <= 20:
            return 'curious'
        return 'neutral'
