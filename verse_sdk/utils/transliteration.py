"""Standard transliteration selected by the consumer collection registry."""
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

import yaml

IAST = 'iast'
ISO15919 = 'iso15919'


def collection_scheme(collection, project_dir=None):
    """Default to legacy IAST; ISO 15919 is an explicit collection choice."""
    path = Path(project_dir or Path.cwd()) / '_data' / 'collections.yml'
    if not path.exists():
        return IAST
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Collection registry must be a mapping')
    config = data.get(collection, {})
    if not isinstance(config, dict):
        raise ValueError(f'Collection {collection} must be a mapping')
    if 'transliteration_profile' in config:
        raise ValueError('Custom transliteration_profile is unsupported; use transliteration_scheme')
    scheme = config.get('transliteration_scheme', IAST)
    if scheme not in (IAST, ISO15919):
        raise ValueError(f'Unsupported transliteration_scheme for {collection}; use {IAST} or {ISO15919}')
    return scheme


def prompt_instructions(scheme):
    if scheme == IAST:
        return 'IAST format, single line, precisely matching the Devanagari'
    if scheme != ISO15919:
        raise ValueError('Unsupported transliteration scheme')
    return '''ISO 15919:2001, single line, precisely matching the Devanagari.
The SDK derives the final TRANSLITERATION and WORD ROMAN values from canonical
Devanagari using indic-transliteration's ISO scheme; these fields are not a
phonetic transcription. Use c for च, ch for छ, ṣ for ष, ē for ए, ō for ओ,
r̥ for ऋ, ṁ for anusvara and m̐ for candrabindu. Preserve written vowels;
do not apply Hindi schwa deletion or replace anusvara with a class nasal.
Keep PHONETIC PRONUNCIATION notes separate: they explain language-specific
pronunciation, not letter-for-letter transliteration.
Include every source word in both word lists, including small particles'''


def iso15919(source):
    """Use the established library's ISO scheme without custom mapping rules.

    Library defaults retain written anusvara and use ē/ō for long e/o. NFC is
    applied only for stable Unicode comparisons. Source whitespace is preserved.
    """
    from indic_transliteration import sanscript

    result = sanscript.transliterate(source, sanscript.DEVANAGARI, sanscript.ISO)
    if re.search(r'[\u0900-\u0963\u0971-\u097f]', result):
        raise ValueError('ISO 15919 conversion left an unsupported Devanagari character')
    return unicodedata.normalize('NFC', result)


def _words(source):
    return set(re.findall(r'[\u0900-\u0963\u0971-\u097f]+', source))


def apply_scheme(content, source, scheme):
    """Derive ISO reading fields before writers receive a successful draft.

    Canonical text, meanings and phonetic notes are never rewritten. Invalid
    or incomplete source-word lists fail closed; no paid retry is performed.
    IAST keeps the historical model-generated behavior unchanged.
    """
    if scheme == IAST:
        return content
    if scheme != ISO15919:
        raise ValueError('Unsupported transliteration scheme')
    result = deepcopy(content)
    result['transliteration'] = ' '.join(iso15919(source).split())
    required = _words(source)
    for name in ('word_meanings', 'phonetic_notes'):
        entries = result.get(name)
        if not isinstance(entries, list) or not entries:
            raise ValueError(f'{name}: missing source-word reading list')
        covered = set()
        for i, item in enumerate(entries):
            if not isinstance(item, dict) or not isinstance(item.get('word'), str):
                raise ValueError(f'{name}.{i}: missing source word')
            words = _words(item['word'])
            if not words or not words <= required or item['word'] not in source:
                raise ValueError(f'{name}.{i}: word is not in canonical source')
            covered.update(words)
            if name == 'word_meanings':
                item['roman'] = iso15919(item['word'])
            elif not isinstance(item.get('phonetic'), str) or not item['phonetic'].strip():
                raise ValueError(f'{name}.{i}: missing pronunciation note')
        if covered != required:
            raise ValueError(f'{name}: missing source words: {", ".join(sorted(required - covered))}')
    return result
