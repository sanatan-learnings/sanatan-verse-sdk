"""Profile selection, collection isolation and pre-publication rejection."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from verse_sdk.cli import generate
from verse_sdk.utils.transliteration import (
    AWADHI,
    IAST,
    collection_profile,
    prompt_instructions,
    validate_content,
)


def configure(tmp_path, monkeypatch, profile=AWADHI):
    monkeypatch.chdir(tmp_path)
    (tmp_path / '_data').mkdir()
    (tmp_path / '_data/collections.yml').write_text(yaml.safe_dump({
        'sundar-kaand': {'transliteration_profile': profile},
        'other': {'enabled': True},
    }))


def content(source='चढि बिसेषी उतंग चहु', readings=None):
    readings = readings or ['chaḍhi', 'biseṣhī', 'utaṅga', 'chahu']
    return {'transliteration': ' '.join(readings),
            'word_meanings': [{'word': w, 'roman': r} for w, r in zip(source.split(), readings)],
            'phonetic_notes': [{'word': w, 'phonetic': r} for w, r in zip(source.split(), readings)]}


def test_profile_is_opt_in_and_scoped_to_collection(tmp_path, monkeypatch):
    assert collection_profile('sundar-kaand', tmp_path) == IAST
    configure(tmp_path, monkeypatch)
    assert collection_profile('sundar-kaand') == AWADHI
    assert collection_profile('other') == IAST
    assert collection_profile('absent') == IAST
    assert 'IAST format' in prompt_instructions(IAST)
    validate_content({}, 'चढि', IAST)  # Legacy behavior remains unchanged.


@pytest.mark.parametrize('value', ['typo', None, 1, {}, []])
def test_bad_profile_fails_before_provider_request(tmp_path, monkeypatch, value):
    configure(tmp_path, monkeypatch, value)
    client = Mock()
    monkeypatch.setattr(generate, 'OpenAI', client)
    with pytest.raises(generate.UserFriendlyError, match='transliteration configuration'):
        generate.generate_verse_content('चढि', 'sundar-kaand')
    client.assert_not_called()


@pytest.mark.parametrize('registry', ['[]', 'sundar-kaand: null', 'sundar-kaand: [broken]', '[invalid'])
def test_malformed_registry_fails_closed(tmp_path, registry):
    (tmp_path / '_data').mkdir()
    (tmp_path / '_data/collections.yml').write_text(registry)
    with pytest.raises((ValueError, yaml.YAMLError)):
        collection_profile('sundar-kaand', tmp_path)


def test_valid_content_is_not_modified():
    data = content()
    original = deepcopy(data)
    validate_content(data, 'चढि बिसेषी उतंग चहु', AWADHI)
    assert data == original


@pytest.mark.parametrize(('source', 'reading'), [
    ('चढि', 'caḍhi'), ('बिसेषी', 'biseṣī'), ('उतंग', 'utaṃga'),
    ('उतंग', 'utaṇga'), ('चहु', 'cahu'), ('कछु', 'kachu'),
    ('रच्छहीं', 'rachchahī̃'), ('चहुँ', 'chahuṃ'), ('चहुँ', 'chahu~'),
    ('चउहट्ट', 'chauhaṭṭa'), ('पइसार', 'paisāra'),
])
def test_spelling_drift_in_any_structured_field_is_rejected(source, reading):
    for field, key in [('transliteration', None), ('word_meanings', 'roman'), ('phonetic_notes', 'phonetic')]:
        # Each isolated invalid field fails before a writer receives any draft.
        good = {'चढि': 'chaḍhi', 'बिसेषी': 'biseṣhī', 'उतंग': 'utaṅga', 'चहु': 'chahu',
                'कछु': 'kachhu', 'रच्छहीं': 'rachchhahī̃', 'चहुँ': 'chahũ',
                'चउहट्ट': 'cha-uhaṭṭa', 'पइसार': 'pa-isāra'}[source]
        data = content(source, [good])
        if key:
            data[field][0][key] = reading
        else:
            data[field] = reading
        with pytest.raises(ValueError, match=field):
            validate_content(data, source, AWADHI)


@pytest.mark.parametrize('field', ['phonetic_notes', 'word_meanings'])
def test_missing_and_foreign_words_are_rejected(field):
    for replacement in [[], [{'word': 'राम', 'roman': 'rāma', 'phonetic': 'rā-ma'}],
                        [{'word': 'चढि', 'roman': 'chaḍhi', 'phonetic': 'cha-ḍhi'}]]:
        data = content()
        data[field] = replacement
        with pytest.raises(ValueError, match=field):
            validate_content(data, 'चढि बिसेषी उतंग चहु', AWADHI)


def test_sanskrit_anusvara_and_awadhi_nasal_vowels_are_distinct():
    data = content('रामं', ['rāmaṃ'])
    validate_content(data, 'रामं', AWADHI, 'shloka-01')
    with pytest.raises(ValueError, match='Awadhi vowels'):
        validate_content(data, 'रामं', AWADHI, 'chaupai-01')
    assert 'Sanskrit shloka' in prompt_instructions(AWADHI, 'shloka-01')
    for source, roman in [('लंका', 'laṅkā'), ('सुंदरायतना', 'sundarāyatanā'),
                          ('नहीं', 'nahī̃'), ('चहुँ', 'chahũ')]:
        validate_content(content(source, [roman]), source, AWADHI)


def test_generation_prompt_and_rejection_precede_return_to_writer(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    monkeypatch.setenv('OPENAI_API_KEY', 'test-only')
    response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
        message=SimpleNamespace(content='''2. TRANSLITERATION:
caḍhi
3. PHONETIC NOTES:
PHONETIC: चढि | PRONUNCIATION: ca-ḍhi | EMPHASIS: first
4. WORD-BY-WORD MEANINGS:
WORD: चढि | ROMAN: caḍhi | EN: climbed | HI: चढ़कर'''))])
    create = Mock(return_value=response)
    monkeypatch.setattr(generate, 'OpenAI', lambda **kw: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    with pytest.raises(generate.UserFriendlyError, match='use ch for च'):
        generate.generate_verse_content('चढि', 'sundar-kaand', 'chaupai-31')
    prompt = create.call_args.kwargs['messages'][-1]['content']
    assert AWADHI in prompt
    assert 'छ → chh' in prompt
    assert 'IAST format, single line' not in prompt
    assert not (tmp_path / '_verses').exists()
    response.choices[0].message.content = response.choices[0].message.content.replace('caḍhi', 'chaḍhi').replace('ca-ḍhi', 'cha-ḍhi')
    result, _ = generate.generate_verse_content('चढि', 'sundar-kaand', 'chaupai-31')
    assert result['transliteration'] == 'chaḍhi'


def test_dry_run_does_not_validate_mock_text(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    result, cost = generate.generate_verse_content('चढि', 'sundar-kaand', dry_run=True)
    assert result['transliteration'] == '[mock transliteration]'
    assert cost == 0
