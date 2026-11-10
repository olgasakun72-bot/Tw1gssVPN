"""Local, lightweight variety for Twigs; no sensing, network or persistent data.

The personality is deliberately a small simulation, not a claim of real emotions.
A clock and RNG can be supplied by callers/tests.
"""
import random


PRESETS = {
    'Нежная': {'warmth': 2, 'humor': 0, 'boldness': 0},
    'Игривая': {'warmth': 2, 'humor': 2, 'boldness': 1},
    'Саркастичная': {'warmth': 1, 'humor': 2, 'boldness': 2},
    'Дерзкая': {'warmth': 0, 'humor': 1, 'boldness': 2},
}
REACTIONS = {
    'pet': ('shy', 'happy', 'excited'),
    'feed': ('happy', 'curious', 'excited'),
    'treat': ('happy', 'surprise', 'excited', 'shy'),
    'play': ('happy', 'curious', 'excited', 'surprise'),
    'dance': ('happy', 'excited', 'curious'),
    'sleep': ('sleep',), 'wake': ('surprise', 'curious'),
    'proxy_on': ('happy', 'excited', 'curious'),
    'proxy_off': ('neutral', 'shy', 'thoughtful'),
    'proxy_error': ('sad', 'surprise', 'thoughtful'),
    'reply': ('curious', 'happy', 'shy', 'thoughtful'),
    'observe': ('curious', 'thoughtful'), 'music': ('happy', 'excited', 'curious'),
    'hover': ('curious', 'shy', 'thoughtful'),
}

PHRASES = {
    'feed': ('Мур! Спасибо за еду!', 'Вкусно, спасибо!', 'Мисочка опустела.', 'Обед удался!', 'Вот это забота!', 'С удовольствием угощусь.', 'Мур, я сыта и довольна.', 'Кажется, я нашла вкусный момент дня.'),
    'pet': ('Мррр… Как приятно!', 'Ещё немного? ♡', 'Уютно рядом с тобой.', 'Мур-мур!', 'О, любимые почесушки!', 'Вот так, за ушком.', 'Лапки расслабились.', 'Спасибо за внимание!', 'Сижу и мурчу.', 'Это было очень кстати.'),
    'pet_sleep': ('Мрр… даже во сне приятно.', 'Тихое сонное мурчание…', 'Мур… я ещё сплю.', 'Тсс… сны такие уютные.'),
    'treat': ('Вкусняшка! Спасибо!', 'О, это мне? Мур!', 'Какое приятное угощение!', 'Люблю сюрпризы!', 'Угощение принято с благодарностью.', 'Маленький праздник для меня!', 'Вкуснотища!', 'Запомню этот щедрый жест.'),
    'play': ('Ура, поиграем!', 'Лови меня!', 'Ещё раз! Мне весело.', 'Мои лапки готовы!', 'Кто тут самый быстрый?', 'Бежим за воображаемым мячиком!', 'Вот это игра!', 'Прыжок — и я победила!'),
    'dance': ('Танцую для тебя!', 'Лапки сами пустились в пляс!', 'Поймала ритм!', 'Мой фирменный танец!', 'Топ-топ, мур-мур!', 'Вращение хвостиком!', 'Музыка в голове уже играет.', 'Танцевальный перерыв!'),
    'sleep': ('Спокойной ночи…', 'Устроюсь поудобнее…', 'Мрр… пора отдохнуть.', 'Сворачиваюсь клубочком.', 'До встречи во сне…', 'Пушистый режим отдыха включён.', 'Тсс… я засыпаю.', 'Найду уютное местечко.'),
    'wake': ('Доброе утро!', 'Уже просыпаюсь…', 'Я снова рядом!', 'Потягушки!', 'Мур, я проснулась.', 'Кажется, я отдохнула.', 'Открываю один глаз…', 'Ну что, продолжаем?'),
}

TONE = {
    'warm': ('Рада, что ты рядом.', 'Обнимаю пушистым настроением.', 'Ты умеешь заботиться.', 'Мне с тобой спокойно.', 'Посылаю немного тепла.', 'Мур для тебя.', 'Как хорошо, что мы встретились.'),
    'playful': ('Мур-приключение продолжается!', 'Мои лапки одобряют.', 'Сегодня явно день пушистых побед.', 'А теперь маленький победный прыжок!', 'Лапки голосуют за продолжение.', 'Это было забавно!', 'Мур-миссия почти выполнена.'),
    'wry': ('Запишу это в кошачий протокол.', 'Конечно, всё по моему плану.', 'Я ничего не комментирую. Пока.', 'Мой внутренний критик пока доволен.', 'Сделаем вид, что так и задумано.', 'Отчёт будет после обеда.', 'Я тщательно это обмуркаю.'),
    'bold': ('Так держать, человек.', 'Ладно, это было неплохо.', 'Кажется, мы сработались.', 'Неплохо. Но я видела лучше.', 'Продолжай, мне нравится твой подход.', 'Договорились, командир.', 'Мур. Я одобряю.'),
}
DARK_ASIDES = ('Вечность отдыха откладывается до завтра.', 'Планы на жизнь: пережить этот день и не потерять миску.', 'Ирония судьбы снова на подработке.', 'Мир хаотичен, но миска стоит ровно.', 'Мой план на конец света — сначала поспать.', 'Дедлайны смертны. Надеюсь.', 'Сегодня вселенная разрешила маленькую победу.')
ADULT_ASIDES = ('Вот это, блядь, момент!', 'Ну и денёк, пиздец.', 'Заебись, вот это да!', 'Нихрена себе поворот!')
INSULT_ASIDES = ('Ну ты даёшь, балбес!', 'Вот ты хитрюга!', 'Эх ты, шутник.')


class Personality:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.last = {}
        self.bags = {}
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

    def phrase(self, action, sleeping=False, settings=None):
        settings = settings or {}
        key = 'pet_sleep' if action == 'pet' and sleeping else action
        # Shuffle without replacement: use every line before repeating it.
        pool = PHRASES[key]
        bag = self.bags.setdefault(key, [])
        if not bag:
            bag.extend(pool)
            self.rng.shuffle(bag)
            if len(bag) > 1 and bag[-1] == self.last.get('phrase:' + key):
                bag[0], bag[-1] = bag[-1], bag[0]
        base = bag.pop()
        self.last['phrase:' + key] = base
        if key == 'pet_sleep':
            return base
        traits = settings.get('traits', PRESETS['Нежная'])
        warmth, humor, boldness = (traits.get(k, 0) for k in ('warmth', 'humor', 'boldness'))
        styles = (['warm'] * warmth + ['playful'] * humor + ['bold'] * boldness
                  + ['wry'] * min(humor, boldness))
        tone = self.rng.choice(styles) if styles else None
        suffix = self.choose('tone:' + tone, TONE[tone]) if tone else ''
        if settings.get('adult'):
            extra = self.choose('adult', ADULT_ASIDES) if settings.get('profanity') else self.choose('dark', DARK_ASIDES)
            suffix = (suffix + ' ' + extra).strip()
            if settings.get('insults'):
                suffix += ' ' + self.choose('insult', INSULT_ASIDES)

        return base + (' ' + suffix if suffix else '')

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
                choices = ('sad', 'shy', 'neutral', 'thoughtful')
            else:
                choices = ('curious', 'shy', 'happy', 'neutral', 'thoughtful', 'excited')
            self.action = self.choose('idle_action', ('look', 'settle', 'sway'))
            self.expression = self.choose('idle_expression', choices)
            self.until = now + self.rng.uniform(.7, 1.6)
            self.next_idle = self.until + self.rng.uniform(5, 12)
            return self.expression, self.action
        return self.base_mood(pet), ''

    @staticmethod
    def base_mood(pet):
        if pet['energy'] <= 15:
            return 'shy'
        if pet['mood'] <= 15:
            return 'sad'
        if pet['hunger'] <= 20:
            return 'curious'
        return 'neutral'
