"""Small opt-in translation catalog; Russian is the source language.

English is a partial preview: untranslated messages fall back to Russian.
"""
import json
import sys
from pathlib import Path

LANGUAGES = {'Русский': 'ru', 'English (partial)': 'en'}


def load_catalog(language, base=None):
    if language != 'en':
        return {}
    root = Path(base or getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    try:
        data = json.loads((root / 'locales' / 'en.json').read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    except (OSError, ValueError, UnicodeError):
        pass
    return {}


def translate(text, catalog):
    return catalog.get(text, text) if isinstance(text, str) else text
