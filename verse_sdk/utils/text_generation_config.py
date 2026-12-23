"""Endpoint-scoped configuration for verse-generate's text requests."""

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class TextGenerationConfig:
    base_url: str
    model: str
    api_key_env: str
    api_key: str = field(repr=False)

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
    parsed = urlsplit(base_url)
    if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Text base URL must be an absolute HTTP(S) URL without credentials, query, or fragment')
    if not model:
        raise ValueError('VERSE_TEXT_MODEL must not be empty')
    if not api_key_env or not api_key_env.isidentifier():
        raise ValueError('VERSE_TEXT_API_KEY_ENV must name an environment variable (for example NVIDIA_API_KEY)')
    api_key = os.getenv(api_key_env, '').strip()
    if not api_key:
        raise ValueError(f'{api_key_env} not set (required for text generation)')
    return TextGenerationConfig(base_url, model, api_key_env, api_key)
