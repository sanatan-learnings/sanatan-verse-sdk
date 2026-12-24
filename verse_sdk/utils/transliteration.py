"""Opt-in collection spelling profiles for generated reading aids.

Validation is deliberately conservative: reject an invalid draft, never repair
linguistic content with global substitutions or modify canonical Devanagari.
"""
import re
import unicodedata
from pathlib import Path

import yaml

IAST = 'iast'
AWADHI = 'reader-friendly-awadhi-v1'


def collection_profile(collection, project_dir=None):
    """Resolve the profile from the consumer project's collection registry."""
    path = Path(project_dir or Path.cwd()) / '_data' / 'collections.yml'
    if not path.exists():
        return IAST
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Collection registry must be a mapping')
    config = data.get(collection, {})
    if not isinstance(config, dict):
        raise ValueError(f'Collection {collection} must be a mapping')
    profile = config.get('transliteration_profile', IAST)
    if profile not in (IAST, AWADHI):
        raise ValueError(f'Unsupported transliteration_profile for {collection}; '
                         f'use {IAST} or {AWADHI}')
    return profile


def prompt_instructions(profile, verse_id=None):
    if profile == IAST:
        return 'IAST format, single line, precisely matching the Devanagari'
    if profile != AWADHI:
        raise ValueError('Unsupported transliteration profile')
    nasal = ('For this Sanskrit shloka retain anusvara ṃ where not resolved '
             'to a following consonant.' if (verse_id or '').startswith('shloka-')
             else 'Use a tilde on the vowel for nasalized Awadhi vowels: '
             'नहीं → nahī̃, चहुँ → chahũ. Do not use ṃ, ṁ or a literal ~ for these vowels.')
    return f'''Reader-friendly Awadhi profile {AWADHI}, NOT strict IAST.
Apply to TRANSLITERATION, every WORD ROMAN value and every PHONETIC PRONUNCIATION.
Use च → ch, छ → chh (च्छ → chchh), ष → ṣh. Preserve ś for श.
Examples: चढि → chaḍhi; बिसेषी → biseṣhī; चहु → chahu; कछु → kachhu.
Resolve anusvara before consonants: ṅ before k/kh/g/gh (dot ABOVE n, not ṇ),
ñ before ch/chh/j/jh, ṇ before ṭ/ṭh/ḍ/ḍh, n before t/th/d/dh, m before p/ph/b/bh.
Examples: उतंग → utaṅga, लंका → laṅkā, सुंदरायतना → sundarāyatanā.
{nasal}
Keep separate vowels: चउहट्ट → cha-uhaṭṭa; पइसार → pa-isāra.
Include EVERY source word in both word lists, including small particles.
Preserve long vowels and retroflex marks; never change the Devanagari.
Return the full verse transliteration on a single line'''


def _words(source):
    # Dandas, digits and punctuation are not lexical words.
    return set(re.findall(r'[\u0900-\u0963\u0971-\u097f]+', source))


def _check_spelling(source, roman, field, sanskrit):
    if not isinstance(roman, str) or not roman.strip():
        raise ValueError(f'{field}: missing Roman reading')
    roman = unicodedata.normalize('NFC', roman).lower()
    expected = ['chh' if c == 'छ' else 'ch' for c in re.findall('[चछ]', source)]
    if re.findall('chh|ch', roman) != expected or re.search(r'c(?!h)', roman):
        raise ValueError(f'{field}: use ch for च and chh for छ, matching source order')
    if len(re.findall('ṣh', roman)) != source.count('ष') or re.search('ṣ(?!h)', roman):
        raise ValueError(f'{field}: use ṣh for ष, matching the source')
    if '~' in roman or 'ṁ' in roman:
        raise ValueError(f'{field}: use vowel tildes, not ~ or ṁ')
    if re.search(r'ṃ-?[kgcjṭḍtdpb]', roman):
        raise ValueError(f'{field}: resolve anusvara to the following consonant nasal')
    if not sanskrit and 'ṃ' in roman:
        raise ValueError(f'{field}: use vowel tildes for nasalized Awadhi vowels')
    # Check the reported examples wherever they occur, not just pilot verse IDs.
    compact = roman.replace('-', '')
    for word, reading in [('उतंग', 'utaṅga'), ('लंका', 'laṅkā'),
                          ('चढि', 'chaḍhi'), ('बिसेषी', 'biseṣhī'), ('चहु', 'chahu')]:
        if word in _words(source) and reading not in compact:
            raise ValueError(f'{field}: {word} must read {reading}')
    for word, reading in [('चउहट्ट', 'cha-uhaṭṭa'), ('पइसार', 'pa-isāra')]:
        if word in _words(source) and reading not in roman:
            # Syllable notes may add more separators.
            if reading.replace('-', '') not in compact or not re.search(
                    'a-u' if word == 'चउहट्ट' else 'a-i', roman):
                raise ValueError(f'{field}: preserve separate vowels in {word}: {reading}')


def validate_content(content, source, profile, verse_id=None):
    """Reject profile violations before generate_verse_content returns to writers.

    IAST retains the existing SDK behavior. This checks selected spelling rules
    and source-word coverage, not complete phonetic or translation correctness.
    """
    if profile == IAST:
        return
    if profile != AWADHI:
        raise ValueError('Unsupported transliteration profile')
    sanskrit = (verse_id or '').startswith('shloka-')
    _check_spelling(source, content.get('transliteration'), 'transliteration', sanskrit)
    required = _words(source)
    for name, key in [('word_meanings', 'roman'), ('phonetic_notes', 'phonetic')]:
        entries = content.get(name)
        if not isinstance(entries, list) or not entries:
            raise ValueError(f'{name}: missing source-word reading list')
        covered = set()
        for i, item in enumerate(entries):
            if not isinstance(item, dict) or not isinstance(item.get('word'), str):
                raise ValueError(f'{name}.{i}: missing source word')
            words = _words(item['word'])
            if not words or not words <= required:
                raise ValueError(f'{name}.{i}: word is not in canonical source')
            covered.update(words)
            _check_spelling(item['word'], item.get(key), f'{name}.{i}.{key}', sanskrit)
        if covered != required:
            raise ValueError(f'{name}: missing source words: {", ".join(sorted(required - covered))}')
