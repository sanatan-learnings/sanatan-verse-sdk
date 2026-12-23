"""Regressions from the NVIDIA Sundar Kaand text-only pilot."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from verse_sdk.cli import generate
from verse_sdk.utils.text_generation_config import TextGenerationConfig


def mock_response(monkeypatch, text, finish_reason='stop'):
    response = SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=text), finish_reason=finish_reason,
    )])
    create = Mock(return_value=response)
    monkeypatch.setattr(generate, 'get_text_generation_config', lambda: TextGenerationConfig(
        'https://api.openai.com/v1', 'gpt-4', 'OPENAI_API_KEY', 'test-key'))
    monkeypatch.setattr(generate, 'OpenAI', lambda **kwargs: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))))


def test_story_keywords_in_language_content_are_not_section_headers(monkeypatch):
    mock_response(monkeypatch, '''7. INTERPRETIVE MEANING
English: This story describes courage; its literal translation remains separate.
Hindi: इस कथा में साहस है।
8. STORY & CONTEXT:
English: This story takes place before Hanuman enters Lanka.
A second paragraph of the story stays in English.
Hindi: यह कथा हनुमान के लंका में प्रवेश करने से पहले की है।
कथा का दूसरा अनुच्छेद हिंदी में है।
9. PRACTICAL APPLICATION:
Teaching (English): The story illustrates thoughtful action.
Teaching (Hindi): कथा सोच-समझकर काम करना सिखाती है।
When to Use (English): Before a difficult task.
When to Use (Hindi): कठिन कार्य से पहले।''')
    result, _ = generate.generate_verse_content('गिरि पर चढि लंका तेहिं देखी॥', 'sundar-kaand')
    assert result['interpretive_meaning']['en'].startswith('This story describes courage')
    assert result['story']['en'] == ('This story takes place before Hanuman enters Lanka. '
                                    'A second paragraph of the story stays in English.')
    assert result['story']['hi'] == ('यह कथा हनुमान के लंका में प्रवेश करने से पहले की है। '
                                    'कथा का दूसरा अनुच्छेद हिंदी में है।')
    assert result['practical_application']['teaching']['en'] == 'The story illustrates thoughtful action.'


def test_language_state_is_reset_when_entering_a_new_section(monkeypatch):
    mock_response(monkeypatch, '''7. INTERPRETIVE MEANING
Hindi: हिंदी अर्थ।
8. STORY & CONTEXT
Unlabeled content must not inherit the preceding Hindi language.
English: English context.
Hindi: हिंदी संदर्भ।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['story'] == {'en': 'English context.', 'hi': 'हिंदी संदर्भ।'}


def test_bold_headers_and_language_labels_are_supported(monkeypatch):
    mock_response(monkeypatch, '''**1. VERSE TITLE:**
**English:** Lanka from the Mountain
**Hindi:** पर्वत से लंका दर्शन
8. **STORY & CONTEXT:**
**English:** The story begins with a view of Lanka.
**Hindi:** कथा लंका के दर्शन से शुरू होती है।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['title_en'] == 'Lanka from the Mountain'
    assert result['title_hi'] == 'पर्वत से लंका दर्शन'
    assert result['story']['en'] == 'The story begins with a view of Lanka.'
    assert result['story']['hi'] == 'कथा लंका के दर्शन से शुरू होती है।'


def test_language_on_the_section_heading_is_honored(monkeypatch):
    mock_response(monkeypatch, '''7. INTERPRETIVE MEANING
Hindi: हिंदी अर्थ।
8. STORY & CONTEXT (English):
This story stays in English.
8. STORY & CONTEXT — Hindi:
यह कथा हिंदी में है।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['story'] == {'en': 'This story stays in English.', 'hi': 'यह कथा हिंदी में है।'}


@pytest.mark.parametrize('content', [None, '', '   '])
def test_empty_final_answers_are_rejected(monkeypatch, content):
    mock_response(monkeypatch, content)
    with pytest.raises(generate.UserFriendlyError, match='no final answer'):
        generate.generate_verse_content('जय राम॥', 'test')


def test_truncated_answers_are_rejected_before_content_can_be_written(monkeypatch):
    mock_response(monkeypatch, '1. VERSE TITLE\nEnglish: Partial', finish_reason='length')
    with pytest.raises(generate.UserFriendlyError, match='truncated'):
        generate.generate_verse_content('जय राम॥', 'test')


@pytest.mark.parametrize('text,reason', [('', 'stop'), ('   ', 'stop'), ('partial scene', 'length')])
def test_empty_and_truncated_scenes_are_not_returned_as_success(monkeypatch, text, reason):
    mock_response(monkeypatch, text, finish_reason=reason)
    assert generate.generate_scene_description('जय राम॥', 'chaupai-01', 'test') is None


def test_bold_practical_application_labels_and_transliteration_wrappers(monkeypatch):
    mock_response(monkeypatch, '''2. TRANSLITERATION
*Jaya Rāma*
9. PRACTICAL APPLICATION
**Teaching (English):** Act thoughtfully.
**Teaching (Hindi):** सोच-समझकर काम करें।
**When to Use (English):** Before acting.
**When to Use (Hindi):** काम से पहले।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['transliteration'] == 'Jaya Rāma'
    assert result['practical_application']['teaching']['en'] == 'Act thoughtfully.'
    assert result['practical_application']['teaching']['hi'] == 'सोच-समझकर काम करें।'
    assert result['practical_application']['when_to_use']['en'] == 'Before acting.'
    assert result['practical_application']['when_to_use']['hi'] == 'काम से पहले।'


def test_canonical_neighbor_context_is_bounded_and_requires_matching_target(tmp_path):
    import yaml

    path = tmp_path / 'data' / 'verses'
    path.mkdir(parents=True)
    ids = [f'chaupai-{number:02d}' for number in range(1, 8)]
    data = {'_meta': {'sequence': ids}}
    data.update({key: {'devanagari': f'Canonical passage {index}'} for index, key in enumerate(ids, 1)})
    (path / 'test.yml').write_text(yaml.safe_dump(data), encoding='utf-8')
    context = generate.canonical_neighbor_context('test', 'chaupai-04', 'Canonical passage 4', tmp_path)
    for number in (2, 3, 5, 6):
        assert f'Canonical passage {number}' in context
    for number in (1, 4, 7):
        assert f'Canonical passage {number}' not in context
    assert generate.canonical_neighbor_context('test', 'chaupai-04', 'Different target', tmp_path) == ''
    assert generate.canonical_neighbor_context('missing', 'chaupai-04', 'Canonical passage 4', tmp_path) == ''


def test_decorative_rules_do_not_overwrite_transliteration_or_pollute_hindi(monkeypatch):
    mock_response(monkeypatch, '''2. TRANSLITERATION
```text
*giri para caḍhi*
*laṅkā tehiṃ dekhī*
```
---
3. PHONETIC NOTES
PHONETIC: गिरि | PRONUNCIATION: gi-ri | EMPHASIS: first
6. LITERAL TRANSLATION
English: He saw Lanka.
Hindi: उन्होंने लंका देखी।
***
7. INTERPRETIVE MEANING
English: An interpretation.
Hindi: एक व्याख्या।
___
8. STORY & CONTEXT
English: The story remains separate.
Hindi: कथा अलग रहती है।
---''')
    result, _ = generate.generate_verse_content('गिरि पर चढि लंका तेहिं देखी॥', 'test')
    assert result['transliteration'] == 'giri para caḍhi laṅkā tehiṃ dekhī'
    assert result['literal_translation']['hi'] == 'उन्होंने लंका देखी।'
    assert result['interpretive_meaning']['hi'] == 'एक व्याख्या।'
    assert result['story']['hi'] == 'कथा अलग रहती है।'


@pytest.mark.parametrize('text', [
    '---\n***\n___',
    '1. VERSE TITLE\nEnglish:\nHindi:\n2. TRANSLITERATION\n6. LITERAL TRANSLATION\nEnglish:\nHindi:',
    '~~~ text\n---\n~~~',
])
def test_empty_parsed_content_is_rejected_without_counting_canonical_text(monkeypatch, text):
    mock_response(monkeypatch, text)
    with pytest.raises(generate.UserFriendlyError, match='no parsed verse content'):
        generate.generate_verse_content('जय राम॥', 'test')


def test_dash_prefixed_story_prose_does_not_reset_translation_language(monkeypatch):
    mock_response(monkeypatch, '''6. LITERAL TRANSLATION
English: First sentence.
Story — the two accounts differ.
The next sentence stays in English.
Hindi: हिंदी अनुवाद।
3. PHONETIC NOTES — complete pronunciation guide for the ENTIRE verse (not just the first line):
PHONETIC: जय | PRONUNCIATION: ja-ya | EMPHASIS: first''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['literal_translation']['en'] == ('First sentence. Story — the two accounts differ. '
                                                    'The next sentence stays in English.')
    assert result['phonetic_notes'][0]['word'] == 'जय'


def test_heading_labels_require_a_boundary_before_a_language_qualifier():
    for prose in ['StoryEnglish: prose', 'Storyteller — Hindi:', 'TRANSLITERATIONEnglish: prose']:
        assert generate.content_section_header(prose) is None


@pytest.mark.parametrize('label', ['**English**:', '**English:**'])
def test_colon_inside_or_outside_bold_language_label_is_accepted(monkeypatch, label):
    mock_response(monkeypatch, f'''6. LITERAL TRANSLATION
Hindi: पहले का हिंदी पाठ।
{label} The English answer.
**Hindi**: हिंदी उत्तर।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['literal_translation']['en'] == 'The English answer.'
    assert result['literal_translation']['hi'] == 'हिंदी उत्तर।'


@pytest.mark.parametrize('fence', ['~~~', '~~~ text', '``` text', '```python title="example"'])
def test_markdown_fences_never_leak_into_generated_fields(monkeypatch, fence):
    mock_response(monkeypatch, f'''2. TRANSLITERATION
{fence}
Jaya Rāma
{fence}
6. LITERAL TRANSLATION
Hindi: जय राम।
{fence}''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['transliteration'] == 'Jaya Rāma'
    assert result['literal_translation']['hi'] == 'जय राम।'


def test_inline_section_language_labels_do_not_overwrite_preceding_section(monkeypatch):
    mock_response(monkeypatch, '''7. INTERPRETIVE MEANING
English: Interpretation.
Hindi: व्याख्या।
8. STORY & CONTEXT: English: He saw Lanka.
Hindi: उन्होंने लंका देखी।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['interpretive_meaning'] == {'en': 'Interpretation.', 'hi': 'व्याख्या।'}
    assert result['story'] == {'en': 'He saw Lanka.', 'hi': 'उन्होंने लंका देखी।'}


def test_bold_language_qualifier_on_section_heading_is_honored(monkeypatch):
    mock_response(monkeypatch, '''8. STORY & CONTEXT — **Hindi**:
उन्होंने लंका देखी।''')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result['story']['hi'] == 'उन्होंने लंका देखी।'


@pytest.mark.parametrize('language,title,key', [('English', 'Lanka from the Mountain', 'title_en'),
                                               ('Hindi', 'पर्वत से लंका दर्शन', 'title_hi')])
def test_language_qualified_title_heading_accepts_plain_title(monkeypatch, language, title, key):
    mock_response(monkeypatch, f'1. VERSE TITLE ({language}):\n{title}')
    result, _ = generate.generate_verse_content('जय राम॥', 'test')
    assert result[key] == title


def test_context_filters_legacy_sequence_entries_before_choosing_neighbors(tmp_path):
    import yaml

    directory = tmp_path / 'data' / 'verses'
    directory.mkdir(parents=True)
    ids = [f'chapter-01-shloka-{index:02d}' for index in range(1, 6)]
    data = {'_meta': {'sequence': [ids[0], ids[1], 'verse-03', ids[2], 'verse-04', ids[3], ids[4]]},
            'verse-03': {'devanagari': 'Stale legacy text'}, 'verse-04': {'devanagari': 'More stale text'}}
    data.update({key: {'devanagari': f'Canonical {index}'} for index, key in enumerate(ids, 1)})
    (directory / 'test.yml').write_text(yaml.safe_dump(data), encoding='utf-8')
    context = generate.canonical_neighbor_context('test', ids[2], 'Canonical 3', tmp_path)
    assert all(f'Canonical {index}' in context for index in (1, 2, 4, 5))
    assert 'Stale' not in context and 'stale' not in context


@pytest.mark.parametrize('target_string,neighbor_string', [(True, False), (False, True), (True, True)])
def test_context_accepts_string_or_mapping_entries_for_target_and_neighbors(tmp_path, target_string, neighbor_string):
    import yaml

    directory = tmp_path / 'data' / 'verses'
    directory.mkdir(parents=True)
    data = {'_meta': {'sequence': ['first', 'target', 'last']},
            'target': 'Target' if target_string else {'devanagari': 'Target'},
            'first': 'Before' if neighbor_string else {'devanagari': 'Before'},
            'last': 'After' if neighbor_string else {'devanagari': 'After'}}
    (directory / 'test.yml').write_text(yaml.safe_dump(data), encoding='utf-8')
    context = generate.canonical_neighbor_context('test', 'target', 'Target', tmp_path)
    assert 'Before' in context and 'After' in context
    assert generate.canonical_neighbor_context('test', 'target', 'Different text', tmp_path) == ''
