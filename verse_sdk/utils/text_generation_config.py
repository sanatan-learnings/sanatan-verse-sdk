"""Endpoint-scoped configuration for verse-generate's text requests."""

import json
import os
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, Optional
from urllib.parse import urlsplit


def _reject_non_json_number(value):
    raise ValueError('Non-finite numbers are not valid JSON')


@dataclass(frozen=True)
class TextGenerationConfig:
    base_url: str
    model: str
    api_key_env: str
    api_key: str = field(repr=False)
    max_tokens: Optional[int] = None
    extra_body: Dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def request_options(self) -> Dict[str, Any]:
        """Only configured overrides are sent; response parsing is non-streaming."""
        options = {'stream': False}
        if self.max_tokens is not None:
            options['max_tokens'] = self.max_tokens
        if self.extra_body:
            options['extra_body'] = deepcopy(self.extra_body)
        return options

    @property
    def uses_legacy_gpt4_pricing(self) -> bool:
        return self.base_url.rstrip('/') == 'https://api.openai.com/v1' and self.model == 'gpt-4'


def get_text_generation_config() -> TextGenerationConfig:
    """Resolve text settings without changing image/embedding client settings.

    OPENAI_BASE_URL remains a fallback for existing OpenAI SDK configurations.
    VERSE_TEXT_API_KEY_ENV selects an environment-variable name, not a key value.
    """
    base_url = (os.getenv('VERSE_TEXT_BASE_URL') or os.getenv('OPENAI_BASE_URL')
                or 'https://api.openai.com/v1').strip()
    model = os.getenv('VERSE_TEXT_MODEL', 'gpt-4').strip()
    api_key_env = os.getenv('VERSE_TEXT_API_KEY_ENV', 'OPENAI_API_KEY').strip()
    url_error = ('Text base URL must be an absolute HTTP(S) URL with a hostname and valid port, '
                 'without credentials, query, or fragment')
    try:
        parsed = urlsplit(base_url)
        # Accessing .port validates both syntax and range; netloc alone can
        # contain just a port (https://:443/v1) without a hostname.
        port = parsed.port
        if (parsed.scheme not in {'http', 'https'} or not parsed.hostname
                or any(character.isspace() for character in base_url)
                or (port is not None and port == 0)
                or parsed.username or parsed.password or parsed.query or parsed.fragment):
            raise ValueError(url_error)
    except ValueError:
        # urlsplit errors may include URL fragments. Keep diagnostics generic
        # so a mistakenly embedded credential is not echoed.
        raise ValueError(url_error) from None
    if not model:
        raise ValueError('VERSE_TEXT_MODEL must not be empty')
    if not api_key_env or not api_key_env.isidentifier():
        raise ValueError('VERSE_TEXT_API_KEY_ENV must name an environment variable (for example NVIDIA_API_KEY)')
    api_key = os.getenv(api_key_env, '').strip()
    if not api_key:
        raise ValueError(f'{api_key_env} not set (required for text generation)')
    max_tokens = None
    if 'VERSE_TEXT_MAX_TOKENS' in os.environ:
        try:
            max_tokens = int(os.environ['VERSE_TEXT_MAX_TOKENS'])
            if max_tokens <= 0:
                raise ValueError
        except ValueError:
            raise ValueError('VERSE_TEXT_MAX_TOKENS must be a positive integer') from None
    try:
        extra_body = json.loads(os.getenv('VERSE_TEXT_EXTRA_BODY', '{}'), parse_constant=_reject_non_json_number)
        json.dumps(extra_body, allow_nan=False)
    except (ValueError, TypeError):
        raise ValueError('VERSE_TEXT_EXTRA_BODY must be a JSON object') from None
    if not isinstance(extra_body, dict):
        raise ValueError('VERSE_TEXT_EXTRA_BODY must be a JSON object')
    reserved = {'model', 'messages', 'stream', 'temperature', 'max_tokens', 'api_key', 'base_url'}
    if reserved.intersection(extra_body):
        raise ValueError('VERSE_TEXT_EXTRA_BODY cannot override model, messages, stream, temperature, max_tokens, or client credentials')
    if max_tokens is not None and 'max_completion_tokens' in extra_body:
        raise ValueError('VERSE_TEXT_EXTRA_BODY cannot set max_completion_tokens while VERSE_TEXT_MAX_TOKENS is configured')
    return TextGenerationConfig(base_url, model, api_key_env, api_key, max_tokens, extra_body)
