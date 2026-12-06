"""Local, bounded storage for Twig's settings, pet and conversation.

No data leaves this module. Import never changes consent or observation settings.
"""
import copy
import json
from pathlib import Path

from settings import settings_path
from pet_personality import PRESETS

DEFAULT = {
    'terms_seen': False,
    'splash': True,
    'motion': True,
    'quiet': False,
    'sound': False,
    'pet_enabled': True,
    'desktop_pet': True,
    'desktop_reactions': False,
    'observe': False,
    'auto_react': True,
    'theme': 'Фиолетовая',
    'colors': {'background': '#10002b', 'surface': '#240046', 'text': '#f5edff', 'accent': '#c77dff'},
    'model': '',
    'personality': {'preset': 'Нежная', 'traits': dict(PRESETS['Нежная']),
                    'adult': False, 'profanity': False, 'insults': False, 'ai_phrases': False},
    'pet': {'hunger': 75, 'mood': 75, 'energy': 75, 'actions': 0, 'sleeping': False},
    'chat': [],
    'observations': [],
}
MAX_FILE = 1_000_000


def path():
    return settings_path().with_name('twigs.json')


def validated(data):
    result = copy.deepcopy(DEFAULT)
    if not isinstance(data, dict):
        return result
    for key in ('terms_seen', 'splash', 'motion', 'quiet', 'sound', 'pet_enabled', 'desktop_pet', 'desktop_reactions', 'observe', 'auto_react'):
        if isinstance(data.get(key), bool):
            result[key] = data[key]
    if data.get('theme') in ('Фиолетовая', 'Монохромная', 'Своя', 'Зелёная', 'Синяя', 'Красная'):
        result['theme'] = data['theme']
    if isinstance(data.get('model'), str):
        result['model'] = data['model'][:200]
    colors = data.get('colors', {})
    if isinstance(colors, dict):
        for name in result['colors']:
            v = colors.get(name)
            if isinstance(v, str) and len(v) == 7 and v[0] == '#':
                try:
                    int(v[1:], 16)
                    result['colors'][name] = v.lower()
                except ValueError:
                    pass
    personality = data.get('personality', {})
    if isinstance(personality, dict):
        target = result['personality']
        if personality.get('preset') in (*PRESETS, 'Своя'):
            target['preset'] = personality['preset']
        traits = personality.get('traits', {})
        if isinstance(traits, dict):
            for name in target['traits']:
                value = traits.get(name)
                if isinstance(value, int) and not isinstance(value, bool):
                    target['traits'][name] = max(0, min(value, 2))
        for name in ('adult', 'profanity', 'insults', 'ai_phrases'):
            if isinstance(personality.get(name), bool):
                target[name] = personality[name]
        if not target['adult']:
            target['profanity'] = target['insults'] = False
    pet = data.get('pet', {})
    if isinstance(pet, dict):
        for key in ('hunger', 'mood', 'energy', 'actions'):
            value = pet.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                result['pet'][key] = max(0, min(value, 1_000_000 if key == 'actions' else 100))
    if isinstance(pet, dict) and isinstance(pet.get('sleeping'), bool):
        result['pet']['sleeping'] = pet['sleeping']
    for key in ('chat', 'observations'):
        if isinstance(data.get(key), list):
            result[key] = [str(item)[:2000] for item in data[key][-100:] if isinstance(item, str)]
    return result


def load(file=None):
    file = Path(file) if file else path()
    try:
        if file.stat().st_size > MAX_FILE:
            raise ValueError('Слишком большой файл')
        return validated(json.loads(file.read_text(encoding='utf-8')))
    except (OSError, UnicodeError, ValueError):
        return copy.deepcopy(DEFAULT)


def save(data, file=None):
    file = Path(file) if file else path()
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_name(file.name + '.tmp')
    try:
        tmp.write_text(json.dumps(validated(data), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        tmp.replace(file)
    finally:
        tmp.unlink(missing_ok=True)


def interact(data, action):
    effects = {'feed': (18, 3, 0), 'pet': (0, 12, 0), 'play': (-4, 15, -8),
               'treat': (8, 8, 0), 'dance': (-2, 10, -5), 'sleep': (0, 0, 0), 'wake': (0, 0, 0)}
    if action not in effects:
        raise ValueError('Неизвестное действие')
    pet = data['pet']
    if pet.get('sleeping') and action not in ('wake', 'sleep', 'pet'):
        raise ValueError('Твигс спит. Сначала разбудите её.')
    if action == 'sleep':
        pet['sleeping'] = True
    elif action == 'wake':
        pet['sleeping'] = False
    for key, delta in zip(('hunger', 'mood', 'energy'), effects[action]):
        pet[key] = max(0, min(100, pet[key] + delta))
    pet['actions'] += 1


def tick(data):
    """Advance one minute of open-app time; never run on closed-app time."""
    pet = data['pet']
    pet['hunger'] = max(0, pet['hunger'] - 1)
    if pet.get('sleeping'):
        pet['energy'] = min(100, pet['energy'] + 4)
    else:
        pet['energy'] = max(0, pet['energy'] - 1)
        pet['mood'] = max(0, pet['mood'] - 1)


def export_data(data, include_settings=True, include_chat=False):
    data = validated(data)
    result = {'format': 'tw1gss-pet-v1', 'pet': data['pet']}
    if include_settings:
        result['preferences'] = {key: data[key] for key in ('splash', 'motion', 'sound', 'pet_enabled', 'desktop_pet', 'desktop_reactions', 'theme', 'colors', 'model')}
        result['preferences']['personality'] = {key: data['personality'][key] for key in ('preset', 'traits')}
    if include_chat:
        result['chat'] = data['chat']
        result['observations'] = data['observations']
    return result


def import_data(data, current):
    if not isinstance(data, dict) or data.get('format') != 'tw1gss-pet-v1' or not isinstance(data.get('pet'), dict):
        raise ValueError('Неверный формат сохранения Tw1gss')
    updated = copy.deepcopy(current)
    updated['pet'] = data['pet']
    prefs = data.get('preferences')
    if isinstance(prefs, dict):
        for key in ('splash', 'motion', 'sound', 'pet_enabled', 'desktop_pet', 'desktop_reactions', 'theme', 'colors', 'model'):
            if key in prefs:
                updated[key] = prefs[key]
        # A backup may carry style, but cannot enable adult language or AI calls.
        if isinstance(prefs.get('personality'), dict):
            for key in ('preset', 'traits'):
                if key in prefs['personality']:
                    updated['personality'][key] = prefs['personality'][key]
    for key in ('chat', 'observations'):
        if key in data:
            updated[key] = data[key]
    return validated(updated)
