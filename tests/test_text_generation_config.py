"""Provider configuration and request routing for verse-generate text calls."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from verse_sdk.cli import generate
from verse_sdk.utils.text_generation_config import get_text_generation_config


@pytest.fixture(autouse=True)
def clean_provider_environment(monkeypatch):
    for name in ('VERSE_TEXT_BASE_URL', 'VERSE_TEXT_MODEL', 'VERSE_TEXT_API_KEY_ENV',
                 'OPENAI_BASE_URL', 'OPENAI_API_KEY', 'NVIDIA_API_KEY', 'ELEVENLABS_API_KEY',
                 'VERSE_TEXT_MAX_TOKENS', 'VERSE_TEXT_EXTRA_BODY'):
        monkeypatch.delenv(name, raising=False)


def configure_nvidia(monkeypatch):
    monkeypatch.setenv('VERSE_TEXT_BASE_URL', 'https://integrate.api.nvidia.com/v1')
    monkeypatch.setenv('VERSE_TEXT_MODEL', 'provider/test-model')
    monkeypatch.setenv('VERSE_TEXT_API_KEY_ENV', 'NVIDIA_API_KEY')
    monkeypatch.setenv('NVIDIA_API_KEY', 'test-nvidia-secret')


def test_legacy_defaults_and_secret_not_in_repr(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-secret')
    config = get_text_generation_config()
    assert config.base_url == 'https://api.openai.com/v1'
    assert config.model == 'gpt-4'
    assert config.api_key_env == 'OPENAI_API_KEY'
    assert config.api_key == 'test-openai-secret'
    assert config.uses_legacy_gpt4_pricing
    assert config.api_key not in repr(config)


def test_scoped_endpoint_overrides_sdk_fallback_without_mutating_environment(monkeypatch):
    configure_nvidia(monkeypatch)
    monkeypatch.setenv('OPENAI_BASE_URL', 'https://existing.example/v1')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-other-secret')
    config = get_text_generation_config()
    assert config.base_url == 'https://integrate.api.nvidia.com/v1'
    assert config.api_key == 'test-nvidia-secret'
    assert not config.uses_legacy_gpt4_pricing
    import os
    assert os.environ['OPENAI_BASE_URL'] == 'https://existing.example/v1'
    assert os.environ['OPENAI_API_KEY'] == 'test-other-secret'


def test_openai_base_url_remains_a_fallback(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-secret')
    monkeypatch.setenv('OPENAI_BASE_URL', 'http://localhost:8000/v1')
    assert get_text_generation_config().base_url == 'http://localhost:8000/v1'


def test_missing_selected_key_does_not_fall_back_to_openai(monkeypatch):
    configure_nvidia(monkeypatch)
    monkeypatch.delenv('NVIDIA_API_KEY')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-other-secret')
    with pytest.raises(ValueError, match='NVIDIA_API_KEY not set'):
        get_text_generation_config()


@pytest.mark.parametrize(('name', 'value'), [
    ('VERSE_TEXT_BASE_URL', 'not-a-url'),
    ('VERSE_TEXT_BASE_URL', 'https://user:password@example.com/v1'),
    ('VERSE_TEXT_BASE_URL', 'https://example.com/v1?key=secret'),
    ('VERSE_TEXT_BASE_URL', 'https://example.com:not-a-port/v1'),
    ('VERSE_TEXT_BASE_URL', 'https://example.com:99999/v1'),
    ('VERSE_TEXT_BASE_URL', 'https://example.com:0/v1'),
    ('VERSE_TEXT_BASE_URL', 'https://:443/v1'),
    ('VERSE_TEXT_BASE_URL', 'https://[invalid-ipv6/v1'),
    ('VERSE_TEXT_MODEL', '  '),
    ('VERSE_TEXT_API_KEY_ENV', 'not-an-env-var'),
])
def test_invalid_configuration_is_rejected_without_echoing_value(monkeypatch, name, value):
    configure_nvidia(monkeypatch)
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError) as error:
        get_text_generation_config()
    assert value not in str(error.value)


def fake_openai(monkeypatch, text='1. VERSE TITLE\nEnglish: A title\nHindi: शीर्षक'):
    create = Mock(return_value=SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=200),
    ))
    constructor = Mock(return_value=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(generate, 'OpenAI', constructor)
    return constructor, create


def test_content_uses_selected_endpoint_model_and_key(monkeypatch, capsys):
    configure_nvidia(monkeypatch)
    constructor, create = fake_openai(monkeypatch)
    tracker = generate.CostTracker()
    result, cost = generate.generate_verse_content('जय राम॥', 'test', 'chaupai-01', cost_tracker=tracker)
    constructor.assert_called_once_with(api_key='test-nvidia-secret', base_url='https://integrate.api.nvidia.com/v1')
    assert create.call_args.kwargs['model'] == 'provider/test-model'
    assert result['devanagari'] == 'जय राम॥'
    assert cost == 0
    assert tracker.get_total() == 0
    assert 'not estimated' in capsys.readouterr().out


def test_default_openai_request_and_pricing_are_preserved(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-secret')
    constructor, create = fake_openai(monkeypatch)
    tracker = generate.CostTracker()
    _, cost = generate.generate_verse_content('जय राम॥', 'test', cost_tracker=tracker)
    constructor.assert_called_once_with(api_key='test-openai-secret', base_url='https://api.openai.com/v1')
    assert create.call_args.kwargs['model'] == 'gpt-4'
    assert cost == pytest.approx(0.015)


def test_scene_text_uses_same_configuration_and_discloses_excluded_cost(monkeypatch, capsys):
    configure_nvidia(monkeypatch)
    constructor, create = fake_openai(monkeypatch, 'A scene description')
    assert generate.generate_scene_description('जय राम॥', 'chaupai-01', 'test') == 'A scene description'
    assert constructor.call_args.kwargs['base_url'] == 'https://integrate.api.nvidia.com/v1'
    assert create.call_args.kwargs['model'] == 'provider/test-model'
    assert 'Scene text generation cost is not estimated' in capsys.readouterr().out


def test_default_scene_text_does_not_warn_about_custom_provider_cost(monkeypatch, capsys):
    monkeypatch.setenv('OPENAI_API_KEY', 'test-openai-secret')
    fake_openai(monkeypatch, 'A scene description')
    generate.generate_scene_description('जय राम॥', 'chaupai-01', 'test')
    assert 'not estimated' not in capsys.readouterr().out


def test_missing_credential_raises_friendly_error_before_request(monkeypatch):
    configure_nvidia(monkeypatch)
    monkeypatch.delenv('NVIDIA_API_KEY')
    constructor, _ = fake_openai(monkeypatch)
    with pytest.raises(generate.UserFriendlyError, match='NVIDIA_API_KEY not set'):
        generate.generate_verse_content('जय राम॥', 'test')
    constructor.assert_not_called()


def test_dry_run_needs_no_text_credentials(monkeypatch):
    constructor, _ = fake_openai(monkeypatch)
    result, cost = generate.generate_verse_content('जय राम॥', 'test', dry_run=True)
    assert result['devanagari'] == 'जय राम॥'
    assert cost == 0
    constructor.assert_not_called()


def create_project(tmp_path, existing=False):
    verses = tmp_path / 'data' / 'verses'
    verses.mkdir(parents=True)
    (verses / 'test.yml').write_text('chaupai-01:\n  devanagari: जय राम॥\n', encoding='utf-8')
    if existing:
        pages = tmp_path / '_verses' / 'test'
        pages.mkdir(parents=True)
        (pages / 'chaupai-01.md').write_text('existing verse', encoding='utf-8')


def test_text_only_preflight_accepts_nvidia_without_openai_key(monkeypatch, tmp_path):
    configure_nvidia(monkeypatch)
    create_project(tmp_path)
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', False, False, True, False, tmp_path)
    assert ok, errors


def test_new_page_preflight_checks_text_credentials_even_without_regeneration_flag(tmp_path):
    create_project(tmp_path)
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', False, False, False, False, tmp_path)
    assert not ok
    assert any('OPENAI_API_KEY not set' in error for error in errors)


def test_media_and_embedding_keys_still_validated_separately(monkeypatch, tmp_path):
    configure_nvidia(monkeypatch)
    create_project(tmp_path)
    monkeypatch.setattr(generate, 'validate_scene_description_exists', lambda *args: True)
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', True, True, True, True, tmp_path)
    assert not ok
    assert 'OPENAI_API_KEY not set (required for image/embeddings)' in errors
    assert 'ELEVENLABS_API_KEY not set (required for audio)' in errors


def test_existing_audio_only_page_does_not_require_text_key(monkeypatch, tmp_path):
    create_project(tmp_path, existing=True)
    monkeypatch.setenv('ELEVENLABS_API_KEY', 'test-audio-secret')
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', False, True, False, False, tmp_path)
    assert ok, errors


@pytest.mark.parametrize('scene_mode', ['prefer-existing', 'require', 'auto-generate'])
@pytest.mark.parametrize('scene_exists', [False, True])
def test_image_preflight_requires_text_key_only_for_generated_scenes(monkeypatch, tmp_path, scene_mode, scene_exists):
    create_project(tmp_path, existing=True)
    monkeypatch.setenv('VERSE_TEXT_API_KEY_ENV', 'NVIDIA_API_KEY')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-image-secret')
    if scene_exists:
        scenes = tmp_path / 'data' / 'scenes'
        scenes.mkdir()
        (scenes / 'test.yml').write_text(
            'scenes:\n  chaupai-01:\n    title: Curated\n    description: Curated scene\n', encoding='utf-8')

    ok, errors = generate.validate_generation_requirements(
        'test', 'chaupai-01', True, False, False, False, tmp_path, scene_mode=scene_mode)
    needs_text = scene_mode == 'auto-generate' or (scene_mode == 'prefer-existing' and not scene_exists)
    requires_missing_scene = scene_mode == 'require' and not scene_exists
    assert any('NVIDIA_API_KEY not set' in error for error in errors) == needs_text
    assert any('Scene description required' in error for error in errors) == requires_missing_scene
    assert ok == (not needs_text and not requires_missing_scene)


def test_new_image_page_still_requires_text_even_with_curated_scene(monkeypatch, tmp_path):
    create_project(tmp_path)
    monkeypatch.setenv('VERSE_TEXT_API_KEY_ENV', 'NVIDIA_API_KEY')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-image-secret')
    monkeypatch.setattr(generate, 'validate_scene_description_exists', lambda *args: True)
    ok, errors = generate.validate_generation_requirements(
        'test', 'chaupai-01', True, False, False, False, tmp_path, scene_mode='require')
    assert not ok
    assert any('NVIDIA_API_KEY not set' in error for error in errors)


@pytest.mark.parametrize(('flag', 'mode'), [
    ('--require-scene', 'require'),
    ('--prefer-existing-scene', 'prefer-existing'),
    ('--auto-generate-scene', 'auto-generate'),
])
def test_cli_passes_selected_scene_mode_to_preflight(monkeypatch, tmp_path, flag, mode):
    import sys

    class PreflightReached(Exception):
        pass

    create_project(tmp_path, existing=True)
    monkeypatch.chdir(tmp_path)
    # Existing helpers bind their default project directory at import time.
    validate_collection = generate.validate_collection
    infer_verse_id = generate.infer_verse_id
    monkeypatch.setattr(generate, 'validate_collection', lambda collection: validate_collection(collection, tmp_path))
    monkeypatch.setattr(generate, 'infer_verse_id', lambda collection, position: infer_verse_id(collection, position, tmp_path))
    monkeypatch.setattr(sys, 'argv', ['verse-generate', '--collection', 'test', '--verse', '1', '--image', flag, '--yes'])

    def capture_preflight(*args, **kwargs):
        assert kwargs['scene_mode'] == mode
        raise PreflightReached

    monkeypatch.setattr(generate, 'validate_generation_requirements', capture_preflight)
    with pytest.raises(PreflightReached):
        generate.main()


def test_provider_request_controls_are_forwarded_for_content_and_scenes(monkeypatch):
    configure_nvidia(monkeypatch)
    monkeypatch.setenv('VERSE_TEXT_MAX_TOKENS', '8192')
    monkeypatch.setenv('VERSE_TEXT_EXTRA_BODY', '{"chat_template_kwargs":{"enable_thinking":false}}')
    _, create = fake_openai(monkeypatch)
    generate.generate_verse_content('जय राम॥', 'test')
    assert create.call_args.kwargs['max_tokens'] == 8192
    assert create.call_args.kwargs['stream'] is False
    assert create.call_args.kwargs['extra_body'] == {'chat_template_kwargs': {'enable_thinking': False}}
    generate.generate_scene_description('जय राम॥', 'chaupai-01', 'test')
    assert create.call_args.kwargs['max_tokens'] == 8192
    assert create.call_args.kwargs['stream'] is False
    assert create.call_args.kwargs['extra_body'] == {'chat_template_kwargs': {'enable_thinking': False}}


def test_default_token_budget_and_extra_body_are_not_sent(monkeypatch):
    configure_nvidia(monkeypatch)
    _, create = fake_openai(monkeypatch)
    generate.generate_verse_content('जय राम॥', 'test')
    assert 'max_tokens' not in create.call_args.kwargs
    assert 'extra_body' not in create.call_args.kwargs


@pytest.mark.parametrize(('name', 'value'), [
    ('VERSE_TEXT_MAX_TOKENS', '0'), ('VERSE_TEXT_MAX_TOKENS', '-1'),
    ('VERSE_TEXT_MAX_TOKENS', '1.5'), ('VERSE_TEXT_MAX_TOKENS', ''),
    ('VERSE_TEXT_EXTRA_BODY', '{bad-json'), ('VERSE_TEXT_EXTRA_BODY', '[]'),
    ('VERSE_TEXT_EXTRA_BODY', 'null'), ('VERSE_TEXT_EXTRA_BODY', '{"messages":[]}'),
    ('VERSE_TEXT_EXTRA_BODY', '{"provider_value":NaN}'),
    ('VERSE_TEXT_EXTRA_BODY', '{"model":"another-model"}'),
    ('VERSE_TEXT_EXTRA_BODY', '{"stream":true}'),
    ('VERSE_TEXT_EXTRA_BODY', '{"max_tokens":12}'),
])
def test_invalid_request_controls_fail_preflight(monkeypatch, tmp_path, name, value):
    configure_nvidia(monkeypatch)
    create_project(tmp_path)
    monkeypatch.setenv(name, value)
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', False, False, True, False, tmp_path)
    assert not ok
    assert len(errors) == 1
    assert name in errors[0]


def test_request_options_do_not_expose_mutable_config(monkeypatch):
    configure_nvidia(monkeypatch)
    monkeypatch.setenv('VERSE_TEXT_EXTRA_BODY', '{"chat_template_kwargs":{"enable_thinking":false}}')
    config = get_text_generation_config()
    options = config.request_options
    options['extra_body']['chat_template_kwargs']['enable_thinking'] = True
    assert config.extra_body['chat_template_kwargs']['enable_thinking'] is False


@pytest.mark.parametrize('extra', ['{"option":1e999}', '{"nested":{"option":-1e999}}'])
def test_overflowed_json_numbers_are_rejected_during_preflight(monkeypatch, tmp_path, extra):
    configure_nvidia(monkeypatch)
    create_project(tmp_path)
    monkeypatch.setenv('VERSE_TEXT_EXTRA_BODY', extra)
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', False, False, True, False, tmp_path)
    assert not ok
    assert any('VERSE_TEXT_EXTRA_BODY' in error for error in errors)


def test_conflicting_completion_budget_is_rejected_during_preflight(monkeypatch, tmp_path):
    configure_nvidia(monkeypatch)
    create_project(tmp_path)
    monkeypatch.setenv('VERSE_TEXT_MAX_TOKENS', '8192')
    monkeypatch.setenv('VERSE_TEXT_EXTRA_BODY', '{"max_completion_tokens":1024}')
    ok, errors = generate.validate_generation_requirements('test', 'chaupai-01', False, False, True, False, tmp_path)
    assert not ok
    assert any('max_completion_tokens' in error for error in errors)


def test_completion_budget_alone_is_forwarded_to_content_and_scene_requests(monkeypatch):
    configure_nvidia(monkeypatch)
    monkeypatch.setenv('VERSE_TEXT_EXTRA_BODY', '{"max_completion_tokens":8192}')
    _, create = fake_openai(monkeypatch)
    generate.generate_verse_content('जय राम॥', 'test')
    assert 'max_tokens' not in create.call_args.kwargs
    assert create.call_args.kwargs['extra_body'] == {'max_completion_tokens': 8192}
    generate.generate_scene_description('जय राम॥', 'chaupai-01', 'test')
    assert 'max_tokens' not in create.call_args.kwargs
    assert create.call_args.kwargs['extra_body'] == {'max_completion_tokens': 8192}
