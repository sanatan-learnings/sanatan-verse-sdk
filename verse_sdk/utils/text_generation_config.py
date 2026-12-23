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
    return TextGenerationConfig(base_url, model, api_key_env, api_key)
