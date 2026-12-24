"""Standard scheme selection and deterministic ISO 15919 publication fields."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from verse_sdk.cli import generate
from verse_sdk.utils.transliteration import (
    IAST,
    ISO15919,
    apply_scheme,
    collection_scheme,
    iso15919,
    prompt_instructions,
)


def configure(tmp_path, monkeypatch, scheme=ISO15919):
    monkeypatch.chdir(tmp_path)
    (tmp_path / '_data').mkdir()
    (tmp_path / '_data/collections.yml').write_text(yaml.safe_dump({
        'sundar-kaand': {'transliteration_scheme': scheme}, 'other': {'enabled': True},
    }))


def content(source='चढि बिसेषी उतंग चहु'):
    return {'devanagari': source, 'transliteration': 'incorrect model text',
            'word_meanings': [{'word': w, 'roman': 'incorrect', 'meaning': {'en': 'meaning'}}
                              for w in source.split()],
            'phonetic_notes': [{'word': w, 'phonetic': 'reader pronunciation'}
                               for w in source.split()]}


def test_selection_is_opt_in_and_scoped(tmp_path, monkeypatch):
    assert collection_scheme('sundar-kaand', tmp_path) == IAST
    configure(tmp_path, monkeypatch)
    assert collection_scheme('sundar-kaand') == ISO15919
    assert collection_scheme('other') == IAST
    assert collection_scheme('missing') == IAST
    assert 'IAST format' in prompt_instructions(IAST)
    original = content()
    assert apply_scheme(original, original['devanagari'], IAST) is original


@pytest.mark.parametrize('value', ['reader-friendly-awadhi-v1', 'typo', None, 1, {}, []])
def test_invalid_scheme_fails_before_inference(tmp_path, monkeypatch, value):
    configure(tmp_path, monkeypatch, value)
    client = Mock()
    monkeypatch.setattr(generate, 'OpenAI', client)
    with pytest.raises(generate.UserFriendlyError, match='transliteration configuration'):
        generate.generate_verse_content('चढि', 'sundar-kaand')
    client.assert_not_called()


@pytest.mark.parametrize('registry', ['[]', 'sundar-kaand: null', '[invalid',
    'sundar-kaand: {transliteration_profile: reader-friendly-awadhi-v1}'])
def test_malformed_registry_and_custom_profiles_rejected(tmp_path, registry):
    (tmp_path / '_data').mkdir()
    (tmp_path / '_data/collections.yml').write_text(registry)
    with pytest.raises((ValueError, yaml.YAMLError)):
        collection_scheme('sundar-kaand', tmp_path)


@pytest.mark.parametrize(('source', 'expected'), [
    ('चढि', 'caḍhi'), ('बिसेषी', 'bisēṣī'), ('उतंग', 'utaṁga'), ('चहु', 'cahu'),
    ('कछु', 'kachu'), ('लंका', 'laṁkā'), ('चउहट्ट', 'ca:uhaṭṭa'), ('पइसार', 'pa:isāra'),
    ('ए ओ ऋ ॠ ऌ ॡ', 'ē ō r̥ r̥̄ l̥ l̥̄'), ('चहुँ', 'cahum̐'),
    ('च छ ष श ङ ण', 'ca cha ṣa śa ṅa ṇa'), ('कं कँ कः क्', 'kaṁ kam̐ kaḥ k'),
    ('जय राम॥१॥', 'jaya rāma॥1॥'),
])
def test_library_iso_reference_vectors(source, expected):
    import unicodedata
    assert iso15919(source) == unicodedata.normalize('NFC', expected)


def test_iso_fields_come_from_source_without_mutating_other_content():
    original = content()
    snapshot = deepcopy(original)
    result = apply_scheme(original, original['devanagari'], ISO15919)
    assert result['transliteration'] == 'caḍhi bisēṣī utaṁga cahu'
    assert result['word_meanings'][1]['roman'] == 'bisēṣī'
    assert original == snapshot
    assert result['devanagari'] == snapshot['devanagari']
    assert result['phonetic_notes'] == snapshot['phonetic_notes']
    for before, after in zip(snapshot['word_meanings'], result['word_meanings']):
        assert before['word'] == after['word']
        assert before['meaning'] == after['meaning']


@pytest.mark.parametrize('name', ['phonetic_notes', 'word_meanings'])
@pytest.mark.parametrize('replacement', [[], [{'word': 'राम', 'roman': 'rāma', 'phonetic': 'rām'}],
                                        [{'word': 'चढि', 'roman': 'chaḍhi', 'phonetic': 'cha-ḍhi'}]])
def test_missing_or_foreign_source_words_fail_closed(name, replacement):
    draft = content()
    draft[name] = replacement
    with pytest.raises(ValueError, match=name):
        apply_scheme(draft, draft['devanagari'], ISO15919)


def test_generation_uses_standard_and_retains_pronunciation(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    monkeypatch.setenv('OPENAI_API_KEY', 'test-only')
    response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
        message=SimpleNamespace(content='''2. TRANSLITERATION:
incorrect
3. PHONETIC NOTES:
PHONETIC: चढि | PRONUNCIATION: cha-ḍhi | EMPHASIS: first
4. WORD-BY-WORD MEANINGS:
WORD: चढि | ROMAN: incorrect | EN: climbed | HI: चढ़कर'''))])
    create = Mock(return_value=response)
    monkeypatch.setattr(generate, 'OpenAI', lambda **kw: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    result, _ = generate.generate_verse_content('चढि', 'sundar-kaand', 'chaupai-31')
    assert result['transliteration'] == 'caḍhi'
    assert result['word_meanings'][0]['roman'] == 'caḍhi'
    assert result['phonetic_notes'][0]['phonetic'] == 'cha-ḍhi'
    assert 'ISO 15919:2001' in create.call_args.kwargs['messages'][-1]['content']
    response.choices[0].message.content = '2. TRANSLITERATION:\ncaḍhi'
    with pytest.raises(generate.UserFriendlyError, match='missing source-word'):
        generate.generate_verse_content('चढि', 'sundar-kaand')
    assert not (tmp_path / '_verses').exists()


def test_dry_run_bypasses_conversion_of_mock_text(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    result, cost = generate.generate_verse_content('चढि', 'sundar-kaand', dry_run=True)
    assert result['transliteration'] == '[mock transliteration]'
    assert cost == 0


@pytest.mark.parametrize('dry_run', [False, True])
def test_cli_invalid_scheme_stops_before_overview_or_generation(tmp_path, monkeypatch, capsys, dry_run):
    configure(tmp_path, monkeypatch, 'not-a-standard')
    overview = Mock()
    text = Mock()
    media = Mock()
    monkeypatch.setattr(generate, 'ensure_collection_overview_images', overview)
    monkeypatch.setattr(generate, 'generate_verse_content', text)
    monkeypatch.setattr(generate, 'run_subcommand', media)
    monkeypatch.setattr('sys.argv', ['verse-generate', '--collection', 'sundar-kaand',
                                   '--verse', '1', '--image', '--yes']
                        + (['--dry-run'] if dry_run else []))
    with pytest.raises(SystemExit) as error:
        generate.main()
    assert error.value.code == 1
    assert 'Invalid transliteration configuration' in capsys.readouterr().err
    overview.assert_not_called()
    text.assert_not_called()
    media.assert_not_called()


def mock_draft(monkeypatch, text):
    response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
        message=SimpleNamespace(content=text))])
    monkeypatch.setenv('OPENAI_API_KEY', 'test-only')
    monkeypatch.setattr(generate, 'OpenAI', lambda **kw: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=Mock(return_value=response)))))


@pytest.mark.parametrize('extra', [
    'PHONETIC: राम | PRONUNCIATION: rām | EMPHASIS: first',
    'PHONETIC: जय | PRONUNCIATION: | EMPHASIS: first',
    'PHONETIC: जय',
    'PHONETIC: | PRONUNCIATION: jai | EMPHASIS: first',
])
@pytest.mark.parametrize('scheme', [ISO15919, IAST])
def test_extra_invalid_phonetic_entries_rejected_only_in_iso(tmp_path, monkeypatch, extra, scheme):
    configure(tmp_path, monkeypatch, scheme)
    mock_draft(monkeypatch, f'''2. TRANSLITERATION:
jaya
3. PHONETIC NOTES:
PHONETIC: जय | PRONUNCIATION: jai | EMPHASIS: first
{extra}
4. WORD-BY-WORD MEANINGS:
WORD: जय | ROMAN: jaya | EN: victory | HI: जय''')
    if scheme == ISO15919:
        with pytest.raises(generate.UserFriendlyError, match='phonetic_notes.1'):
            generate.generate_verse_content('जय', 'sundar-kaand')
    else:
        result, _ = generate.generate_verse_content('जय', 'sundar-kaand')
        assert len(result['phonetic_notes']) == 1


@pytest.mark.parametrize('roman_field', ['ROMAN: | ', ''])
@pytest.mark.parametrize('scheme', [ISO15919, IAST])
def test_missing_model_roman_is_derived_only_in_iso(tmp_path, monkeypatch, roman_field, scheme):
    configure(tmp_path, monkeypatch, scheme)
    mock_draft(monkeypatch, f'''2. TRANSLITERATION:
jaya
3. PHONETIC NOTES:
PHONETIC: जय | PRONUNCIATION: jai | EMPHASIS: first
4. WORD-BY-WORD MEANINGS:
WORD: जय | {roman_field}EN: victory | HI: जय''')
    result, _ = generate.generate_verse_content('जय', 'sundar-kaand')
    if scheme == ISO15919:
        assert result['word_meanings'] == [{'word': 'जय', 'roman': 'jaya',
                                          'meaning': {'en': 'victory', 'hi': 'जय'}}]
    else:
        assert result['word_meanings'] == []
