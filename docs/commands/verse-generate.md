# verse-generate

Complete orchestration for verse content generation including scene description generation, multimedia (images and audio), and embeddings. Supports batch processing with range syntax.

## Synopsis

```bash
verse-generate --collection COLLECTION --verse N [OPTIONS]
verse-generate --collection COLLECTION --verse M-N [OPTIONS]  # Batch processing
```

## Description

The `verse-generate` command is a complete orchestrator for verse content generation. **By default**, it executes the multimedia workflow:
- For the full lifecycle from initialization to deployment, see `docs/end-to-end-workflow.md`.
- Reads canonical Devanagari text from local sources
- Automatically generates scene descriptions using GPT-4 (saved to `data/scenes/<collection>.md`)
- Generates images using DALL-E 3 based on scene descriptions
- Generates audio pronunciations using ElevenLabs (full-speed and slow-speed)

Embeddings are **not** updated by default. Use `--embeddings` to opt-in, or run `verse-embeddings` separately after batch generation.

Additionally, you can regenerate AI content (transliteration, meaning, translation, story) from the canonical source using `--regenerate-content`.

## Collection transliteration schemes

Select a standard in the **consumer project's** `_data/collections.yml`:

```yaml
sundar-kaand:
  enabled: true
  transliteration_scheme: iso15919
```

Omit the setting, or use `iast`, to preserve the existing IAST generation
behavior. `iso15919` uses the established `indic-transliteration` library's
`sanscript.ISO` scheme. There is no custom Awadhi profile. Invalid schemes,
custom `transliteration_profile` keys and malformed configuration fail before
inference, including dry runs. CLI preflight checks the scheme before overview
images or other media generation, and direct text-generation calls also check it.

For ISO 15919, the SDK derives the full transliteration and every word-meaning
`roman` value directly from canonical Devanagari after the model response is
parsed, before either creation or regeneration returns content to a file writer.
It does not depend on the model obeying transliteration instructions. Both
source-word lists must cover all canonical words; missing or foreign words fail
with a field-specific error and no automatic paid retry. ISO parsing retains
invalid pronunciation entries so validation cannot silently overlook them. Blank
or omitted model ROMAN values are accepted and derived from the source word;
the model's bilingual meanings are preserved.

The library is pinned for reproducible conversion. Its default ISO scheme uses:

| Devanagari | ISO 15919 |
| --- | --- |
| चढि | caḍhi |
| बिसेषी | bisēṣī |
| उतंग | utaṁga |
| चहु | cahu |
| चउहट्ट | ca:uhaṭṭa |
| पइसार | pa:isāra |

These settings retain written anusvara as ṁ and candrabindu as m̐, use ē/ō
for long e/o, r̥ for ऋ, and colons to distinguish adjacent vowels. No Hindi
schwa deletion or optional contextual-nasal substitution is applied. Dandas
are retained; Devanagari digits become Latin digits under the library scheme.
Unicode output is normalized to NFC. Full verse whitespace is flattened to a
single line; source words retain their own whitespace.

`phonetic_notes` remain separate language-specific pronunciation guidance and
are not forced to use transliteration spellings. Source Devanagari, meanings,
commentary and existing files are not rewritten automatically. Dry runs retain
placeholder text. New generation still requires editorial review for Awadhi
pronunciation and meaning. Other Indic source scripts are not supported by this
Devanagari conversion entry point.

References: [ISO 15919:2001](https://www.iso.org/standard/28333.html) and
[indic-transliteration](https://github.com/indic-transliteration/indic_transliteration_py).

## Text generation backend

`verse-generate` supports OpenAI-compatible Chat Completions endpoints for verse analysis and scene descriptions. Configure these environment variables directly or in the project's `.env` file:

| Variable | Default | Purpose |
| --- | --- | --- |
| `VERSE_TEXT_BASE_URL` | `OPENAI_BASE_URL`, or `https://api.openai.com/v1` | Base URL including `/v1`; the client appends `/chat/completions` |
| `VERSE_TEXT_MODEL` | `gpt-4` | Exact model ID offered by that endpoint |
| `VERSE_TEXT_API_KEY_ENV` | `OPENAI_API_KEY` | Name of the environment variable containing the selected provider's key |
| `VERSE_TEXT_MAX_TOKENS` | Provider default | Optional positive limit on generated tokens; some providers include reasoning in this budget |
| `VERSE_TEXT_EXTRA_BODY` | `{}` | Optional JSON object of provider-specific request fields |

For NVIDIA Build, put this in `.env` (never commit the real key):

```dotenv
NVIDIA_API_KEY=your-nvidia-key
VERSE_TEXT_BASE_URL=https://integrate.api.nvidia.com/v1
VERSE_TEXT_MODEL=your-nvidia-model-id
VERSE_TEXT_API_KEY_ENV=NVIDIA_API_KEY
```

For models that expose thinking controls, configure the exact fields documented
by that provider/model. For example, NVIDIA Build's Qwen4 endpoint supports:

```dotenv
VERSE_TEXT_MODEL=qwen/qwen4-35b-a3b
VERSE_TEXT_MAX_TOKENS=8192
VERSE_TEXT_EXTRA_BODY='{"chat_template_kwargs":{"enable_thinking":false}}'
```

These settings apply to both verse analysis and scene descriptions. The client
explicitly requests a non-streaming final answer. Invalid budgets/JSON fail
preflight; extra body fields cannot override the selected model, messages,
streaming mode, temperature, token limit, or client credentials. Providers may
reject unsupported extra fields, so do not reuse a model's controls blindly.
Extra-body numbers must be finite, including values nested inside provider options.
If a provider requires `max_completion_tokens`, put it in `VERSE_TEXT_EXTRA_BODY`
and leave `VERSE_TEXT_MAX_TOKENS` unset; configuring both budgets is rejected.

The SDK rejects empty final answers, parsed responses with no generated content,
and token-truncated responses before
returning successful content. Increase the token limit or reduce the provider's
reasoning budget before retrying a truncated response. A token limit does not
bound server queue time or request duration.

Verse analysis uses up to two canonical entries before and after the target as
read-only context when `_meta.sequence` is available and the target text matches
the canonical entry. Only the target is translated. The prompt asks the model
to ground factual narrative claims in those passages and keep interpretation
separate; this does not replace editorial review of translations or claims.

The response parser recognizes section headings at line boundaries, handles
Markdown language labels, and resets language state between sections. Ordinary
sentences containing words such as "story" or "literal translation" remain in
their current language field rather than being mistaken for headings.
Decorative divider lines and code fences are ignored, and wrapped transliteration
lines are joined so a trailing Markdown rule cannot replace the transliteration.

Then generate text only:

```bash
verse-generate --collection sundar-kaand --next --regenerate-content
# Or a range of canonical sequence positions:
verse-generate --collection sundar-kaand --verse 36-45 --regenerate-content
```

Despite its name, `--regenerate-content` also creates missing pages from canonical text. For existing pages it replaces generated content. A range includes existing pages, so review the selected positions before rerunning a batch.

Use `--regenerate-content` alone to omit image, audio, scene-description, and embedding generation. The text-only path needs only the selected text credential; it does not require `OPENAI_API_KEY` when another key variable is selected. Missing pages require text credentials even in media-only mode because their initial content must be generated.

For an existing page, image generation needs text credentials only when its scene will be generated: always with `--auto-generate-scene`, or when missing with `--prefer-existing-scene` (the default). Reusing a curated scene does not require the selected text key. `--require-scene` fails preflight if the scene is absent instead of attempting text generation.

These scoped settings do not reconfigure image, audio, embedding, or other CLI clients. Image/embedding generation still requires its existing credentials. Prefer `VERSE_TEXT_BASE_URL` over changing the global `OPENAI_BASE_URL` when keeping those clients on OpenAI.

The provider/model must accept the request's messages and temperature parameters and return the requested analysis format. Model-specific output quality and format adherence need evaluation before bulk generation. The existing GPT-4 cost estimate is used only for `gpt-4` at the standard OpenAI endpoint; other text requests report that their costs are not estimated.

**Batch Processing**: Use range syntax `--verse M-N` (e.g., `1-10`) to generate multiple verses in one command.

**Site display**: Projects initialized with `verse-init` ship `_layouts/verse.html` that renders the YAML frontmatter produced here (`devanagari`, `transliteration`, `word_meanings`, `literal_translation`, `interpretive_meaning`, `story`, `practical_application`, etc.). See `docs/commands/verse-init.md` § `_layouts/verse.html`.

## Options

### Required

- `--collection NAME` - Collection key (e.g., `hanuman-chalisa`, `sundar-kaand`)
- Choose one selector: `--verse N|M-N`, `--next`, or `--all`

### Optional

- `--next` - Auto-detect and generate the next missing verse in sequence (requires canonical YAML file)
- `--all` - Generate full canonical sequence (equivalent to `--verse 1-N`)
- `--image` - Generate image only
- `--audio` - Generate audio only
- `--regenerate-content` - Regenerate AI content (transliteration, meaning, translation, story) from canonical Devanagari text in `data/verses/{collection}.yaml`
- `--embeddings` - Update vector embeddings after generation (opt-in; use `verse-embeddings` for batch updates)
- `--theme NAME` - Image theme name (default: modern-minimalist)
- `--verse-id ID` - Override verse identifier (e.g., chaupai_05, doha_01). Auto-detected if not specified
- `--verbose` - Show full nested subcommand logs (including `verse-images`/`verse-audio` details)
- `--quiet` - Minimal output (compact progress + errors)
- `--generate-overview-images` - Force cover overview image check on this run (default auto-check only when verse 1 is included)
- `--cleanup-stale` - When chapter-based canonical IDs exist, delete legacy/non-canonical `_verses/<collection>/verse-*.md` files that are not referenced by the canonical sequence
- `--list-collections` - List all available collections

## Examples

### List Available Collections

```bash
verse-generate --list-collections
```

### Auto-Detect Next Missing Verse

Generate the next verse that hasn't been implemented yet:

```bash
verse-generate --collection bhagavad-gita --next
```

**How it works:**
1. Reads the canonical verse sequence from `data/verses/bhagavad-gita.yaml`
2. Checks which verses already have files in `_verses/bhagavad-gita/`
3. Finds the **first missing verse** (lowest number not yet implemented)
4. Generates all content for that verse

**Example:**
- Canonical file has verses: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
- Existing files: verse-01.md, verse-02.md, verse-03.md, verse-06.md, verse-07.md
- Missing: verse-04, verse-05, verse-08, verse-09, verse-10
- `--next` will generate: **verse-04** (first missing)

**Requirements:**
- Canonical YAML file must exist at `data/verses/<collection>.yaml`
- File defines the proper verse sequence
- If file is missing, use `verse-add` or `verse-validate --fix` to create it

**Important:** Canonical sequence is read only from `data/verses/<collection>.yaml`.  
If `_meta.sequence` appears in `data/scenes/<collection>.yml`, it is ignored.

**Strict canonical verse-id mapping (issue #142):**
When a chapter-based canonical sequence exists in `data/verses/<collection>.yaml`, `--verse N` resolves to the verse-id at position `N` from that canonical sequence and will not target legacy `verse-XX` naming unless it is explicitly part of the canonical sequence. If legacy files like `_verses/<collection>/verse-01.md` exist but do not match the canonical mapping, a warning is printed (use `--cleanup-stale` to remove them).

### Complete Workflow (Default)

The simplest form runs the complete workflow:

```bash
verse-generate --collection hanuman-chalisa --verse 15
```

This automatically:
1. Reads canonical Devanagari text from local source
2. Generates scene description using GPT-4 (saved to `data/scenes/hanuman-chalisa.md`)
3. Generates DALL-E 3 image using scene description (modern-minimalist theme)
4. Generates full-speed audio pronunciation
5. Generates slow-speed audio pronunciation (0.75x)

Embeddings are **not** updated by default. Run `verse-embeddings` once after batch generation.

Default mode keeps nested command output concise. Use `--verbose` to inspect full internal logs.
Collection `cover` auto-check runs only for first-verse flows (when verse position 1 is in scope), unless `--generate-overview-images` is explicitly passed.

### Batch Processing

Generate multiple verses in one command using range syntax:

```bash
# Generate verses 1 through 10
verse-generate --collection hanuman-chalisa --verse 1-10

# Generate verses 5 through 20 with custom theme
verse-generate --collection sundar-kaand --verse 5-20 --theme kids-friendly

# Generate full canonical sequence (equivalent to --verse 1-N)
verse-generate --collection sundar-kaand --all

# Generate range, then update embeddings once at the end
verse-generate --collection hanuman-chalisa --verse 1-10
verse-embeddings --multi-collection --collections-file _data/collections.yml --verses-dir _verses

# Generate range with content regeneration
verse-generate --collection sundar-kaand --verse 1-5 --regenerate-content
```

**Batch Features:**
- Progress tracking shows "Processing verse X/Y: Verse N"
- Embeddings updated once at the end (optimized for batch)
- Continues on errors (doesn't stop entire batch)
- Summary shows success/failure breakdown

### Update Embeddings

Embeddings are off by default. To update them after generation:

```bash
# Include embeddings for a single verse
verse-generate --collection hanuman-chalisa --verse 15 --embeddings

# Or run verse-embeddings once after batch generation (recommended)
verse-embeddings --multi-collection --collections-file _data/collections.yml \
  --verses-dir _verses
```

### Custom Theme

Use a different theme:

```bash
verse-generate --collection hanuman-chalisa --verse 15 --theme kids-friendly
```

### Generate Specific Components

```bash
# Only image
verse-generate --collection sundar-kaand --verse 3 --image --theme modern-minimalist

# Only audio
verse-generate --collection sankat-mochan-hanumanashtak --verse 5 --audio

# Image and audio with specific theme
verse-generate --collection hanuman-chalisa --verse 20 --image --audio --theme kids-friendly
```

### Regenerate AI Content

When you update the canonical Devanagari text in `data/verses/{collection}.yaml` and want to regenerate all AI-generated content:

```bash
# Regenerate only AI content (transliteration, meaning, translation, story)
verse-generate --collection sundar-kaand --verse 3 --regenerate-content

# Regenerate AI content AND multimedia
verse-generate --collection sundar-kaand --verse 3 --regenerate-content --image --audio

# Regenerate content only
verse-generate --collection sundar-kaand --verse 3 --regenerate-content
```

This reads the canonical Devanagari text from `data/verses/{collection}.yaml` and uses GPT-4 to generate:
- Transliteration (IAST format)
- Word-by-word meaning
- English translation
- Story & context (2-3 paragraphs)
- Practical applications (2-3 ways to apply teachings)

### Different Collections

```bash
# Hanuman Chalisa
verse-generate --collection hanuman-chalisa --verse 12

# Sundar Kaand (verse ID auto-detected)
verse-generate --collection sundar-kaand --verse 3

# Sankat Mochan Hanumanashtak
verse-generate --collection sankat-mochan-hanumanashtak --verse 7
```

## Generated Files

When generating multimedia (default, or with `--image --audio`), the command creates:

1. **Scene description**: `data/scenes/<collection-key>.md`
   - Automatically generated using GPT-4 from canonical Devanagari text
   - Always regenerated to ensure consistency with source text
   - Format: `### Verse N: title` followed by `**Scene Description:**`

2. **Image**: `images/<collection-key>/<theme-name>/verse-NN.png`
   - Generated by DALL-E 3 using scene description
   - Portrait format (1024x1792)
   - Styled according to theme configuration

3. **Audio files**: `audio/<collection-key>/<verse-id>-full.mp3` and `<verse-id>-slow.mp3`
   - Full speed and slow (learning) speed

4. **Verse frontmatter** (when audio succeeds): `audio_full`, `audio_slow`, and legacy `audio` (same as full) as site paths, e.g. `/audio/<collection>/<verse-id>-full.mp3`, so `_layouts/verse.html` can show both players in the pronunciation guide.

## Workflow

```bash
# 1. List available collections
verse-generate --list-collections

# 2. Generate everything for a verse (uses default modern-minimalist theme)
verse-generate --collection hanuman-chalisa --verse 15

# 3. Review generated files
open images/hanuman-chalisa/modern-minimalist/verse-15.png
afplay audio/hanuman-chalisa/verse_15_full.mp3

# 4. Commit
git add images/ audio/
git commit -m "Add media for Hanuman Chalisa verse 15"
```

### Regenerate Specific Components

```bash
# Regenerate just the image (with default theme)
verse-generate --collection hanuman-chalisa --verse 15 --image

# Regenerate just the image with custom theme
verse-generate --collection hanuman-chalisa --verse 15 --image --theme kids-friendly

# Regenerate just the audio
verse-generate --collection hanuman-chalisa --verse 15 --audio
```

## Requirements

- **For --image**: `OPENAI_API_KEY` + theme config in `data/themes/<collection-key>/<theme-name>.yml`
  - Scene descriptions are automatically generated in `data/scenes/<collection-key>.md` if they don't exist
- **For --audio**: `ELEVENLABS_API_KEY` + verse file with `devanagari:` field
- **For --regenerate-content**: the selected text API key (`OPENAI_API_KEY` by default; see [backend settings](#text-generation-backend)) + canonical text in `data/verses/<collection>.yaml` or `.yml`
- **For --update-embeddings**: `OPENAI_API_KEY` for generating vector embeddings
- Collection must be enabled in `_data/collections.yml`

## Notes

- **Default behavior**: Generates image + audio with `modern-minimalist` theme. Embeddings are **not** updated by default.
- **Embeddings**: Use `--embeddings` to update after a single verse, or run `verse-embeddings` once after batch generation
- **Batch processing**: Use range syntax `--verse M-N` to generate multiple verses (e.g., `1-10`, `5-20`)
- **Scene descriptions**: Automatically generated using GPT-4 and saved to `data/scenes/<collection-key>.md`
  - Scene descriptions are always regenerated from the canonical Devanagari text for consistency
- Use `--image` or `--audio` to generate only specific components
- Use `--theme` to change from the default `modern-minimalist` theme
- Verse ID is automatically detected from existing verse files (e.g., if `chaupai_05.md` exists, uses `chaupai_05`)
- Use `--verse-id` to override auto-detection when multiple files match (e.g., both `chaupai_05.md` and `doha_05.md` exist)
- For new verses without files, defaults to `verse_{N:02d}` format
- Theme configuration must exist in `data/themes/<collection-key>/<theme-name>.yml` for image generation
- Audio generation reads from the `devanagari:` field in verse files
- Only enabled collections (in `collections.yml`) can be processed

## See Also

- [verse-translate](verse-translate.md) - Translate verses into multiple languages
- [verse-status](verse-status.md) - Check status and validate text
- [verse-sync](verse-sync.md) - Sync verse text with canonical source
- [verse-images](verse-images.md) - Image generation details
- [verse-audio](verse-audio.md) - Audio generation details
- [verse-embeddings](verse-embeddings.md) - Vector embeddings for semantic search
- [Troubleshooting](../troubleshooting.md) - Common issues
