# Changelog

## [0.103.0] - 2026-12-23

### Added

- Configure verse and scene text generation through `VERSE_TEXT_BASE_URL`,
  `VERSE_TEXT_MODEL`, and `VERSE_TEXT_API_KEY_ENV`, supporting NVIDIA Build and
  other OpenAI-compatible Chat Completions endpoints (#157).
- Document provider settings in command help, environment examples, and newly
  scaffolded projects. Existing OpenAI/GPT-4 defaults remain available.

### Fixed

- Validate the selected text credential only when content or a scene needs
  generation; respect curated scenes and the selected scene mode.
- Reject malformed text endpoints, including missing hosts and invalid ports.
- Explicitly disclose excluded costs for custom-provider verse and scene text
  requests instead of applying the legacy GPT-4 estimate.
