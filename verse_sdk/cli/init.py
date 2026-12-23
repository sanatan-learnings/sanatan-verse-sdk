#!/usr/bin/env python3
"""
Project initialization command - scaffolds directory structure for a new verse project.

This command creates the recommended directory structure and template files
for starting a new verse collection project with sanatan-verse-sdk.

Usage:
    # Initialize in current directory
    verse-init

    # Initialize with custom project name
    verse-init --project-name my-verse-project

    # Initialize with example collection
    verse-init --with-example hanuman-chalisa

    # Initialize minimal structure (no examples)
    verse-init --minimal
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

import yaml

from verse_sdk.utils.credentials import resolve_api_key

# Template files content
ENV_EXAMPLE_CONTENT = """# Copy to .env and add your keys

# https://platform.openai.com/api-keys
OPENAI_API_KEY=sk-your_openai_key_here
# https://elevenlabs.io/app/settings/api-keys
ELEVENLABS_API_KEY=your_elevenlabs_key_here
# Optional: verse-generate text backend (defaults to OpenAI / gpt-4).
# NVIDIA_API_KEY=
# VERSE_TEXT_BASE_URL=https://integrate.api.nvidia.com/v1
# VERSE_TEXT_MODEL=your-nvidia-model-id
# VERSE_TEXT_API_KEY_ENV=NVIDIA_API_KEY
# Optional model-specific generation controls (verify provider/model support):
# VERSE_TEXT_MAX_TOKENS=8192
# VERSE_TEXT_EXTRA_BODY='{"chat_template_kwargs":{"enable_thinking":false}}'
# These settings apply to verse/scene text, not images, audio, or embeddings.
# https://elevenlabs.io/app/voice-library (premade = free tier)
ELEVENLABS_VOICE_ID=EXAVITQu4vr4xnSDxMaL
# https://huggingface.co/settings/tokens
HF_TOKEN=your_huggingface_token_here

# Optional: local PyPI publish (maintainers only; CI uses PYPI_API_TOKEN secret)
# https://pypi.org/manage/account/token/
# TWINE_USERNAME=__token__
# TWINE_PASSWORD=pypi-your-token
"""

COLLECTIONS_YML_CONTENT = """# Collection registry
# Add your verse collections here

# Example:
# hanuman-chalisa:
#   enabled: true
#   name:
#     en: "Hanuman Chalisa"
#     hi: "हनुमान चालीसा"
#   subdirectory: "hanuman-chalisa"
#   permalink_base: "/hanuman-chalisa"
#   total_verses: 43
#   # subject and subject_type are optional here if set in _data/verse-config.yml defaults
#   # subject: Hanuman
#   # subject_type: deity
#   # banner_theme: shiva   # optional UI header palette override (e.g., shiva, saffron, krishna, rama)
"""

VERSE_CONFIG_CONTENT = """# Project-level configuration for sanatan-verse-sdk
# These defaults apply to all collections unless overridden at the collection level.

defaults:
  # subject: Hanuman        # primary deity / subject of this project
  # subject_type: deity     # deity | avatar | concept | figure
  # banner_theme: saffron   # optional default UI header palette override
  # voice_id: EXAVITQu4vr4xnSDxMaL   # optional: ElevenLabs voice for verse-audio (premade = free tier)

  # subject and subject_type are used by verse-puranic-context to filter
  # RAG retrieval to episodes where the subject is a direct participant.
  # Collections can override by setting subject / subject_type in collections.yml.
"""

GITIGNORE_CONTENT = """# Project-generated images are required by the Jekyll templates (static hosting) (#149).
# ElevenLabs MP3 output is not gitignored — commit for Jekyll/static hosting (#126).

# Jekyll build output (local preview; regenerated each build) (#134)
_site/
.jekyll-cache/

# Optional: local Jekyll overrides (root URL while keeping GH Pages in _config.yml) (#152)
_config.local.yml

# Environment
.env
.venv/
venv/
env/

# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python

# IDEs
.vscode/
.idea/
*.swp
*.swo
*~

# OS
.DS_Store
Thumbs.db
"""

GEMFILE_CONTENT = """source "https://rubygems.org"

gem "jekyll", "~> 4.3"
gem "webrick", "~> 1.8"
gem "jekyll-seo-tag", "~> 2.8"
"""

CONFIG_LOCAL_YML_EXAMPLE = """# Local Jekyll override: site root at http://127.0.0.1:4000/ while _config.yml keeps GitHub Pages url/baseurl.
#
#   cp _config.local.yml.example _config.local.yml
#   bundle exec jekyll serve --config _config.yml,_config.local.yml
#
# _config.local.yml is gitignored.

url: "http://127.0.0.1:4000"
baseurl: ""
"""

README_TEMPLATE = """# {banner_title}

Verse collection project powered by [Sanatan Verse SDK](https://github.com/sanatan-learnings/sanatan-verse-sdk).

## About

This project is a verse-based devotional website scaffolded with **Sanatan Verse SDK**. It renders bilingual verse reading (canonical text + structured/AI-assisted fields) and supports images and audio for guided study.

## Features

- Collection-based navigation (home + per-collection pages + verse pages)
- Bilingual verse presentation for focused devotional reading
- Themeable images (covers + verse cards) and optional pronunciation audio
- Verse UX with previous/next navigation and pronunciation guidance
- Jekyll output tailored for GitHub Pages hosting

## For Developers

**Jekyll output:** `bundle exec jekyll serve` / `jekyll build` writes the compiled site to `_site/` (and cache under `.jekyll-cache/`). Source of truth is this repo (`index.html`, `_verses/`, `images/`, `audio/`, etc.); `_site/` is regenerated each build and is gitignored.

1. **Install dependencies**
   ```bash
   # Always install inside a virtual environment (recommended)
   python3 -m venv .venv
   source .venv/bin/activate
   # Windows: .venv\\Scripts\\activate
   pip install sanatan-verse-sdk
   ```

2. **Configure API keys**
   ```bash
   cp .env.example .env
   # Edit .env and add your API keys
   ```

3. **Add/extend an existing collection (recommended workflow)**
   - Put canonical plain-text input here:
     - `data/sources/<collection>.txt` (or `data/sources/<collection>/*.txt`)
   - Generate canonical YAML (from your source text):
     - `verse-parse-source --collection <collection>`
     - Output: `data/verses/<collection>.yaml`
   - Generate the next missing verse(s) in the sequence:
     - `verse-generate --collection <collection> --next`
     - For additional flags (including `--all`, `--image`, `--audio`, `--embeddings`, `--regenerate-content`), see
       https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/commands/verse-generate.md
   - Review/edit the generated markdown in:
     - `_verses/<collection>/`
   - (Optional) Regenerate AI content after edits/review:
     - `verse-generate --collection <collection> --verse <position> --regenerate-content`

4. **Add a new collection**
   - Scaffold the new collection structure with:
     - `verse-init --collection <new-collection> --num-verses 3`
   - Then follow the "Add/extend an existing collection" workflow above for that new collection.

5. **Serve locally**
   ```bash
   bundle install
   bundle exec jekyll serve
   ```
   Keep this running and refresh the browser after generating/updating verses.

Home page hero cover image is generated from `data/scenes/site.yml` into `images/site/<theme>/cover.png`.

### GitHub Pages (project site)

For a **project site** (e.g. `https://YOUR_ORG.github.io/YOUR_REPO/`), set in `_config.yml`:

- `url: "https://YOUR_ORG.github.io"`
- `baseurl: "/YOUR_REPO"`

Scaffolded Liquid uses `relative_url` so images and links work with `baseurl`. From an existing repo:

```bash
verse-site-pages --org <org> --repo <repo>
```

**Local preview (matches production paths):** after setting `url`/`baseurl`, open  
`http://127.0.0.1:4000/YOUR_REPO/` (same path as on GitHub Pages).

**Local preview at site root:** copy `_config.local.yml.example` to `_config.local.yml`, then:

```bash
bundle exec jekyll serve --config _config.yml,_config.local.yml
```

Open `http://127.0.0.1:4000/`. (`_config.local.yml` is gitignored.)

### Project Structure

```
{project_name}/
├── _data/
│   ├── collections.yml          # Collection registry
│   └── verse-config.yml         # Project-level defaults (subject, subject_type)
├── _verses/
│   └── <collection-key>/        # Verse markdown files
├── data/
│   ├── themes/
│   │   └── <collection-key>/    # Theme configurations
│   ├── verses/
│   │   └── <collection>.yaml    # Canonical verse text
│   ├── scenes/                  # Scene descriptions for image generation
│   ├── sources/                 # Source texts for RAG indexing
│   ├── puranic-index/           # Indexed Puranic episodes
│   └── embeddings/              # Vector embeddings
│       └── puranic/             # Puranic source embeddings
├── images/                      # Generated images (gitignored)
├── audio/                       # Generated MP3s (commit for static hosting)
└── .env                         # API keys (gitignored)
```

### Documentation

- [Usage Guide](https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/usage.md)
- [Commands Reference](https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/README.md)
- [Troubleshooting](https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/troubleshooting.md)

## License

MIT
"""

JEKYLL_CONFIG_TEMPLATE = """url: "{jekyll_url}"
baseurl: "{jekyll_baseurl}"
title: "{banner_title}"
description: "Verse collection project powered by Sanatan Verse SDK"
banner_title: "{banner_title}"
banner_subtitle: "Sacred verses & guided study"
home_hero_subtitle_en: "Ask questions, explore verses, and deepen your devotional study with guided AI support."
home_hero_subtitle_hi: "प्रश्न पूछें, श्लोकों का अध्ययन करें और मार्गदर्शित AI के साथ अपनी साधना को गहरा बनाएं।"
project_repository_url: "{project_repository_url}"
usage_guide_url: "#"
ask_shiva_url: "#"
search_verses_url: "#"
shiva_quiz_url: "#"
contribute_url: "#"
markdown: kramdown
collections:
  verses:
    output: true
    permalink: /:path/
plugins:
  - jekyll-seo-tag
defaults:
  - scope:
      path: ""
      type: verses
    values:
      layout: verse
exclude:
  - README.md
  - venv/
  - .venv/
"""

DEFAULT_LAYOUT_TEMPLATE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link rel="icon" href="{{ '/favicon.ico' | relative_url }}" type="image/x-icon">
    <title>{{ page.title | default: site.title }}</title>
    <link rel="stylesheet" href="{{ '/assets/css/style.css' | relative_url }}">
    <link rel="stylesheet" href="{{ '/assets/css/print.css' | relative_url }}" media="print">
    {% seo %}
  </head>
  {% assign active_collection_key = page.collection_key | default: page.collection %}
  {% assign active_collection_cfg = site.data.collections[active_collection_key] %}
  {% assign verse_defaults = site.data["verse-config"].defaults %}
  {% assign configured_banner_theme = active_collection_cfg.banner_theme | default: verse_defaults.banner_theme | default: site.banner_theme %}
  {% assign subject_hint = active_collection_cfg.subject | default: verse_defaults.subject | default: active_collection_key | default: site.title %}
  {% assign subject_hint_lc = subject_hint | downcase %}
  {% assign auto_banner_theme = 'saffron' %}
  {% if subject_hint_lc contains 'shiv' or subject_hint_lc contains 'shiva' %}
    {% assign auto_banner_theme = 'shiva' %}
  {% elsif subject_hint_lc contains 'krishna' %}
    {% assign auto_banner_theme = 'krishna' %}
  {% elsif subject_hint_lc contains 'ram' or subject_hint_lc contains 'rama' %}
    {% assign auto_banner_theme = 'rama' %}
  {% endif %}
  {% assign banner_theme = configured_banner_theme | default: auto_banner_theme %}
  <body class="banner-theme-{{ banner_theme | slugify }}">
    <header>
      <div class="container">
        <div class="header-content">
          <div class="header-title">
            <h1><a href="{{ '/' | relative_url }}">{{ site.banner_title | default: site.title }}</a></h1>
            <p class="subtitle">{{ site.banner_subtitle | default: site.description }}</p>
          </div>
          <div class="header-controls">
            <div class="language-switcher">
              <label for="languageSelect" class="sr-only">Language</label>
              <select id="languageSelect" onchange="switchLanguage(this.value)">
                <option value="en">🌐 English</option>
                <option value="hi">🌐 हिन्दी</option>
              </select>
            </div>
          </div>
        </div>
      </div>
    </header>
    <main class="container">
      {{ content }}
    </main>
    <footer class="site-footer">
      <div class="container footer-inner">
        <p class="footer-blessing">
          <span data-lang="en">May divine wisdom guide your study and practice.</span>
          <span data-lang="hi">ईश्वरीय ज्ञान आपकी साधना और अध्ययन का मार्गदर्शन करे।</span>
        </p>
        <nav class="footer-links" aria-label="Footer links">
          <a href="{{ site.project_repository_url | default: '#' }}" target="_blank" rel="noopener">GitHub</a>
          <a href="{{ site.usage_guide_url | default: '#' }}" target="_blank" rel="noopener">Usage Guide</a>
          <a href="{{ site.ask_shiva_url | default: '#' }}" target="_blank" rel="noopener">Ask Shiva</a>
          <a href="{{ site.shiva_quiz_url | default: '#' }}">Shiva Quiz</a>
          <a href="{{ site.contribute_url | default: '#' }}" target="_blank" rel="noopener">Contribute</a>
        </nav>
      </div>
    </footer>
    <script src="{{ '/assets/js/navigation.js' | relative_url }}"></script>
    <script src="{{ '/assets/js/language.js' | relative_url }}"></script>
    <script src="{{ '/assets/js/theme.js' | relative_url }}"></script>
    <script src="{{ '/assets/js/guidance.js' | relative_url }}"></script>
  </body>
</html>
"""

INDEX_HTML_TEMPLATE = """---
layout: home
title: __PROJECT_NAME__
---

{% assign has_enabled = false %}
{% assign featured_key = '' %}
{% for pair in site.data.collections %}
  {% assign key = pair[0] %}
  {% assign cfg = pair[1] %}
  {% if cfg.enabled %}
    {% assign has_enabled = true %}
    {% if featured_key == '' %}
      {% assign featured_key = key %}
    {% endif %}
  {% endif %}
{% endfor %}

{% if featured_key != '' %}
  {% assign featured_cfg = site.data.collections[featured_key] %}
  {% assign verse_defaults = site.data["verse-config"].defaults %}
  {% assign featured_theme_name = featured_cfg.image_theme | default: featured_cfg.theme | default: featured_cfg.default_theme | default: verse_defaults.image_theme | default: verse_defaults.theme | default: verse_defaults.default_theme | default: 'modern-minimalist' %}
{% endif %}

<section class="collections-section">
{% if featured_key != '' %}
<section class="hero home-hero">
  <div class="home-hero-media">
    {% assign _home_hero_img = '/images/site/' | append: featured_theme_name | append: '/cover.png' %}
    <img class="collection-hero-image" src="{{ _home_hero_img | relative_url }}" alt="{{ site.title }} title image" />
  </div>
  <div class="home-hero-copy">
    {% if site.home_hero_title_en or site.home_hero_title_hi %}
    <h1>
      <span data-lang="en">{{ site.home_hero_title_en }}</span>
      <span data-lang="hi">{{ site.home_hero_title_hi | default: site.home_hero_title_en }}</span>
    </h1>
    {% endif %}
    <p class="home-hero-subtitle">
      <span data-lang="en">{{ site.home_hero_subtitle_en | default: site.banner_subtitle }}</span>
      <span data-lang="hi">{{ site.home_hero_subtitle_hi | default: site.banner_subtitle_hi | default: site.home_hero_subtitle_en | default: site.banner_subtitle }}</span>
    </p>
    <div class="button-row">
      <a class="button" href="{{ site.ask_shiva_url | default: '#' }}">
        <span data-lang="en">Ask Shiva</span>
        <span data-lang="hi">शिव से पूछें</span>
      </a>
      <a class="button secondary" href="{{ site.search_verses_url | default: '#' }}">
        <span data-lang="en">Search Verses</span>
        <span data-lang="hi">श्लोक खोजें</span>
      </a>
      <a class="button secondary" href="{{ site.shiva_quiz_url | default: '#' }}">
        <span data-lang="en">Shiva Quiz</span>
        <span data-lang="hi">शिव क्विज़</span>
      </a>
    </div>
  </div>
</section>
{% endif %}

  <h2><span data-lang="en">{{ site.data.translations.en.home.sacred_text | default: "Sacred Text" }}</span><span data-lang="hi">{{ site.data.translations.hi.home.sacred_text | default: "पवित्र ग्रंथ" }}</span></h2>
{% if has_enabled %}
<div class="home-collections-grid">
{% for pair in site.data.collections %}
  {% assign key = pair[0] %}
  {% assign cfg = pair[1] %}
  {% unless cfg.enabled %}{% continue %}{% endunless %}
  {% assign verse_defaults = site.data["verse-config"].defaults %}
  {% assign theme_name = cfg.image_theme | default: cfg.theme | default: cfg.default_theme | default: verse_defaults.image_theme | default: verse_defaults.theme | default: verse_defaults.default_theme | default: 'modern-minimalist' %}
  {% assign generated_count = 0 %}
  {% for verse in site.verses %}
    {% if verse.collection_key == key %}
      {% assign generated_count = generated_count | plus: 1 %}
    {% endif %}
  {% endfor %}
  {% assign _coll_path = '/' | append: key | append: '/' %}
  {% assign _coll_cover = '/images/' | append: key | append: '/' | append: theme_name | append: '/cover.png' %}
  <a class="home-collection-card" href="{{ _coll_path | relative_url }}">
    <div class="home-collection-card-bg" style="background-image: url('{{ _coll_cover | relative_url }}');"></div>
    <div class="home-collection-card-overlay">
      <div class="home-collection-card-header">
        <div class="home-collection-title">{{ cfg.name.en | default: key }}</div>
        {% if cfg.name.hi %}<div class="home-collection-title-hi">{{ cfg.name.hi }}</div>{% endif %}
      </div>
      {% assign author_en = cfg.author.en | default: cfg.author_en | default: cfg.author %}
      {% assign author_hi = cfg.author.hi | default: cfg.author_hi | default: cfg.author %}
      {% if author_en or author_hi %}
      <p class="home-collection-author">
        <span data-lang="en">{{ author_en }}</span>
        <span data-lang="hi">{{ author_hi | default: author_en }}</span>
      </p>
      {% endif %}
      {% assign desc_en = cfg.description.en | default: cfg.description_en | default: cfg.description %}
      {% assign desc_hi = cfg.description.hi | default: cfg.description_hi | default: cfg.description %}
      {% if desc_en or desc_hi %}
      <p class="home-collection-description">
        <span data-lang="en">{{ desc_en }}</span>
        <span data-lang="hi">{{ desc_hi | default: desc_en }}</span>
      </p>
      {% endif %}
      <div class="home-collection-card-footer">
        <span class="home-collection-meta">
          {% if cfg.total_verses %}
            {{ generated_count }} of {{ cfg.total_verses }} verses
          {% else %}
            {{ generated_count }} verses
          {% endif %}
        </span>
        <span class="home-collection-cta">
          <span data-lang="en">Explore</span>
          <span data-lang="hi">और देखें</span>
        </span>
      </div>
    </div>
  </a>
{% endfor %}
</div>
{% else %}
No enabled collections found in `_data/collections.yml`.
{% endif %}
</section>
"""

HOME_LAYOUT_TEMPLATE = """---
layout: default
---

{{ content }}
"""

COLLECTION_LAYOUT_TEMPLATE = """---
layout: default
---

{% assign collection_key = page.collection_key | default: page.slug %}
{% assign collection_cfg = site.data.collections[collection_key] %}
{% assign verse_defaults = site.data["verse-config"].defaults %}
{% assign theme_name = collection_cfg.image_theme | default: collection_cfg.theme | default: collection_cfg.default_theme | default: verse_defaults.image_theme | default: verse_defaults.theme | default: verse_defaults.default_theme | default: 'modern-minimalist' %}
{% assign collection_name_en = collection_cfg.name.en | default: collection_cfg.name_en | default: collection_key %}
{% assign collection_name_hi = collection_cfg.name.hi | default: collection_cfg.name_hi %}
{% assign first_verse_url = '' %}
{% for verse in site.verses %}
  {% if verse.collection_key == collection_key %}
    {% assign first_verse_url = verse.url %}
    {% break %}
  {% endif %}
{% endfor %}

<section class="collection-hero card">
  <h1>
    <span data-lang="en">{{ collection_name_en }}</span>
    <span data-lang="hi">{{ collection_name_hi | default: collection_name_en }}</span>
  </h1>
  <p class="collection-intro">
    <span data-lang="en">Explore verses, visuals, and devotional context for this collection.</span>
    <span data-lang="hi">इस संग्रह के श्लोक, चित्र और भक्ति-संदर्भ देखें।</span>
  </p>
  <div class="collection-hero-media">
    {% assign _collection_cover = '/images/' | append: collection_key | append: '/' | append: theme_name | append: '/cover.png' %}
    <img class="collection-hero-image" src="{{ _collection_cover | relative_url }}" alt="{{ collection_cfg.name.en | default: collection_key }} title" />
  </div>
  {% assign verse_count = 0 %}
  {% for verse in site.verses %}
    {% if verse.collection_key == collection_key %}
      {% assign verse_count = verse_count | plus: 1 %}
    {% endif %}
  {% endfor %}
  <p class="collection-meta">Total verses: {{ collection_cfg.total_verses | default: verse_count }}</p>
  {% if first_verse_url != '' %}
  <div class="button-row">
    <a class="button" href="{% if first_verse_url contains '://' %}{{ first_verse_url }}{% else %}{{ first_verse_url | relative_url }}{% endif %}">
      <span data-lang="en">Start Reading</span>
      <span data-lang="hi">पठन प्रारंभ करें</span>
    </a>
  </div>
  {% endif %}
</section>

{% assign _all_collection_verses = site.verses | where: 'collection_key', collection_key %}
{% assign _sorted_verses = _all_collection_verses | sort: 'verse_number' | sort: 'chapter' %}

{% assign _chapters_concat = '' %}
{% for verse in _sorted_verses %}
  {% if verse.chapter %}
    {% assign chapter_marker = verse.chapter | append: '||' %}
    {% unless _chapters_concat contains chapter_marker %}
      {% assign _chapters_concat = _chapters_concat | append: chapter_marker %}
    {% endunless %}
  {% endif %}
{% endfor %}

{% assign _chapter_list = _chapters_concat | split: '||' %}

{% if _sorted_verses.size == 0 %}
  <div class="card-subtitle">No verses generated yet for this collection.</div>
{% else %}
  {% if _chapter_list.size == 0 %}
    {% assign _chapter_list = '1' | split: ',' %}
  {% endif %}

  {% for chapter_number in _chapter_list %}
    {% if chapter_number == '' %}{% continue %}{% endif %}
    {% assign chapter_verses = _sorted_verses | where: 'chapter', chapter_number %}
    {% if chapter_verses.size == 0 %}
      {% continue %}
    {% endif %}
    {% assign chapter_count = chapter_verses.size %}
    {% assign sample = chapter_verses.first %}
    {% assign chapter_title = sample.chapter_title | default: '' %}
    {% assign verse_type = sample.verse_type | default: 'Shloka' %}
    <section class="collection-chapter-section">
      <header class="collection-chapter-header">
        <h2 class="collection-chapter-title">
          🎵 Chapter {{ chapter_number }}{% if chapter_title != '' %} – {{ chapter_title }}{% endif %}
        </h2>
        <span class="collection-chapter-count">
          {{ chapter_count }} {{ verse_type | downcase }}{% if chapter_count != 1 %}s{% endif %}
        </span>
      </header>
      <div class="verse-card-grid">
        {% for verse in chapter_verses %}
          {% assign verse_label = verse.title_en | default: verse.title | default: verse.verse_id | default: verse.basename %}
          {% assign verse_id = verse.verse_id | default: verse.basename %}
          {% assign verse_type = verse.verse_type | default: 'Verse' %}
          {% assign verse_num = verse.verse_number | default: forloop.index %}
          {% assign verse_image = verse.image %}
          {% if verse_image == nil or verse_image == '' %}
            {% assign verse_image = '/images/' | append: collection_key | append: '/' | append: theme_name | append: '/' | append: verse_id | append: '.png' %}
          {% endif %}
          {% assign verse_image_for_static = verse_image | remove_first: '/' %}
          {% assign verse_image_fallback = '/images/' | append: collection_key | append: '/' | append: theme_name | append: '/cover.png' %}
          {% assign has_verse_image = false %}
          {% for static_file in site.static_files %}
            {% if static_file.path == verse_image_for_static %}
              {% assign has_verse_image = true %}
              {% break %}
            {% endif %}
          {% endfor %}
          <a class="card verse-card" href="{% if verse.url contains '://' %}{{ verse.url }}{% else %}{{ verse.url | relative_url }}{% endif %}">
            {% if has_verse_image %}
            <img class="verse-card-image" src="{% if verse_image contains '://' %}{{ verse_image }}{% else %}{{ verse_image | relative_url }}{% endif %}" alt="{{ verse_label }} image" loading="lazy" />
            {% else %}
            <img class="verse-card-image" src="{{ verse_image_fallback | relative_url }}" alt="{{ verse_label }} image" loading="lazy" />
            {% endif %}
            <div class="verse-card-label">
              {{ verse_type | upcase }} {{ verse_num }}
            </div>
            <div class="verse-card-title">{{ verse_label }}</div>
          </a>
        {% endfor %}
      </div>
    </section>
  {% endfor %}
{% endif %}
"""

VERSE_LAYOUT_TEMPLATE = """---
layout: default
---
{% comment %}
  Rich verse layout aligned with verse-generate frontmatter (issue #121).
  Keys: title_en/title_hi, devanagari, transliteration, phonetic_notes, word_meanings,
  literal_translation, interpretive_meaning, story, practical_application, puranic_context, etc.
{% endcomment %}
{% assign ck = page.collection_key | default: page.collection %}
{% assign verse_slug = page.name | replace: '.md', '' %}
{% assign theme_fallback = 'modern-minimalist' %}
{% assign auto_image = '/images/' | append: ck | append: '/' | append: theme_fallback | append: '/' | append: verse_slug | append: '.png' %}

<article class="verse-page">
  <header class="verse-header">
    <nav class="verse-nav" aria-label="Verse navigation">
      {% if page.previous_verse %}
        <a class="verse-nav-link" href="{{ page.previous_verse | relative_url }}"><span data-lang="en">← Previous</span><span data-lang="hi">← पिछला</span></a>
      {% else %}
        <span class="verse-nav-spacer"></span>
      {% endif %}
      {% if page.next_verse %}
        <a class="verse-nav-link" href="{{ page.next_verse | relative_url }}"><span data-lang="en">Next →</span><span data-lang="hi">अगला →</span></a>
      {% endif %}
    </nav>

    <h1 class="verse-title">
      {% if page.title_en or page.title_hi %}
        <span data-lang="en">{{ page.title_en | default: page.title | default: verse_slug }}</span>
        <span data-lang="hi">{{ page.title_hi | default: page.title_hi | default: page.title_en | default: page.title | default: verse_slug }}</span>
      {% else %}
        {{ page.title | default: verse_slug }}
      {% endif %}
    </h1>

    {% if page.chapter or page.verse_number or page.section_verse_number %}
      {% assign _raw_type = page.verse_type | downcase | default: '' %}
      {% assign _display_type_en = 'Verse' %}
      {% assign _display_type_hi = 'श्लोक' %}
      {% if _raw_type == 'shloka' or _raw_type == 'chapter' %}
        {% assign _display_type_en = 'Shloka' %}
        {% assign _display_type_hi = 'श्लोक' %}
      {% elsif _raw_type == 'chaupai' %}
        {% assign _display_type_en = 'Chaupai' %}
        {% assign _display_type_hi = 'चौपाई' %}
      {% elsif _raw_type == 'doha' %}
        {% assign _display_type_en = 'Doha' %}
        {% assign _display_type_hi = 'दोहा' %}
      {% endif %}
      <p class="verse-meta muted">
        {% if page.chapter %}<span data-lang="en">Chapter {{ page.chapter }}</span><span data-lang="hi">अध्याय {{ page.chapter }}</span>{% endif %}
        {% if page.verse_number %}
          {% if page.chapter %} · {% endif %}
          <span data-lang="en">{{ _display_type_en }} {{ page.verse_number }}</span>
          <span data-lang="hi">{{ _display_type_hi }} {{ page.verse_number }}</span>
        {% endif %}
        {% if page.section_verse_number and page.section_verse_number != page.verse_number %}
          · <span data-lang="en">#{{ page.section_verse_number }}</span><span data-lang="hi">#{{ page.section_verse_number }}</span>
        {% endif %}
      </p>
    {% endif %}
  </header>

  {% assign _verse_hero_img = page.image | default: auto_image %}
  <figure class="verse-figure">
    {% if _verse_hero_img contains '://' %}
    <img class="verse-hero-image" src="{{ _verse_hero_img }}" alt="{{ page.title_en | default: page.title | default: verse_slug }}" loading="lazy" />
    {% else %}
    <img class="verse-hero-image" src="{{ _verse_hero_img | relative_url }}" alt="{{ page.title_en | default: page.title | default: verse_slug }}" loading="lazy" />
    {% endif %}
  </figure>

  {% if page.devanagari != blank %}
  <section class="verse-section" aria-labelledby="heading-original">
    <h2 id="heading-original"><span data-lang="en">Original text</span><span data-lang="hi">मूल पाठ</span></h2>
    <p class="verse-devanagari" lang="sa">{{ page.devanagari | newline_to_br }}</p>
  </section>
  {% endif %}

  {% if page.transliteration != blank %}
  <section class="verse-section" aria-labelledby="heading-translit">
    <h2 id="heading-translit"><span data-lang="en">Simplified transliteration</span><span data-lang="hi">सरलीकृत लिप्यंतरण</span></h2>
    <p class="verse-transliteration">{{ page.transliteration | newline_to_br }}</p>
  </section>
  {% endif %}

  {% assign _au_full = page.audio_full | default: page.audio %}
  {% assign _au_slow = page.audio_slow %}
  {% assign _has_phonetic = false %}
  {% if page.phonetic_notes and page.phonetic_notes.size > 0 %}
    {% assign _has_phonetic = true %}
  {% endif %}
  {% if _has_phonetic or _au_full or _au_slow %}
  <section class="verse-section verse-section-pronunciation" aria-labelledby="heading-phonetic">
    <h2 id="heading-phonetic"><span data-lang="en">Pronunciation guide</span><span data-lang="hi">उच्चारण मार्गदर्शन</span></h2>
    {% if _au_full or _au_slow %}
    <div class="verse-pronunciation-audios">
      {% if _au_full %}
      <div class="verse-audio-block">
        <p class="verse-audio-label"><span data-lang="en">Full speed</span><span data-lang="hi">पूर्ण गति</span></p>
        <audio class="verse-audio" controls preload="metadata">
          <source src="{% if _au_full contains '://' %}{{ _au_full }}{% else %}{{ _au_full | relative_url }}{% endif %}" type="audio/mpeg" />
        </audio>
      </div>
      {% endif %}
      {% if _au_slow %}
      <div class="verse-audio-block">
        <p class="verse-audio-label"><span data-lang="en">Slow speed (learning)</span><span data-lang="hi">धीमी गति (अध्ययन)</span></p>
        <audio class="verse-audio" controls preload="metadata">
          <source src="{% if _au_slow contains '://' %}{{ _au_slow }}{% else %}{{ _au_slow | relative_url }}{% endif %}" type="audio/mpeg" />
        </audio>
      </div>
      {% endif %}
    </div>
    {% endif %}
    {% if _has_phonetic %}
    <div class="table-wrap">
      <table class="verse-table verse-phonetic-table">
        <thead>
          <tr>
            <th><span data-lang="en">Word</span><span data-lang="hi">शब्द</span></th>
            <th><span data-lang="en">Pronunciation</span><span data-lang="hi">उच्चारण</span></th>
            <th><span data-lang="en">Emphasis</span><span data-lang="hi">बलाघात</span></th>
          </tr>
        </thead>
        <tbody>
          {% for n in page.phonetic_notes %}
          <tr>
            <td lang="sa">{{ n.word }}</td>
            <td>{{ n.phonetic }}</td>
            <td>{% if n.emphasis %}{{ n.emphasis }}{% else %}—{% endif %}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
    {% endif %}
  </section>
  {% endif %}

  {% if page.word_meanings and page.word_meanings.size > 0 %}
  <section class="verse-section" aria-labelledby="heading-words">
    <h2 id="heading-words"><span data-lang="en">Word-by-word meaning</span><span data-lang="hi">शब्दार्थ</span></h2>
    <div class="table-wrap">
      <table class="verse-table verse-word-table">
        <thead>
          <tr>
            <th><span data-lang="en">Sanskrit</span><span data-lang="hi">संस्कृत</span></th>
            <th><span data-lang="en">Roman</span><span data-lang="hi">रोमन</span></th>
            <th><span data-lang="en">Meaning</span><span data-lang="hi">अर्थ</span></th>
          </tr>
        </thead>
        <tbody>
          {% for wm in page.word_meanings %}
          <tr>
            <td lang="sa">{{ wm.word }}</td>
            <td>{{ wm.roman }}</td>
            <td class="verse-meaning-cell">
              {% assign m = wm.meaning %}
              {% if m.en or m.hi %}
                <span data-lang="en">{{ m.en | default: '—' }}</span>
                <span data-lang="hi">{{ m.hi | default: m.en | default: '—' }}</span>
              {% elsif m != blank %}
                {{ m }}
              {% endif %}
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </section>
  {% endif %}

  {% if page.literal_translation %}
  {% assign lt = page.literal_translation %}
  {% if lt.en != blank or lt.hi != blank %}
  <section class="verse-section" aria-labelledby="heading-literal">
    <h2 id="heading-literal"><span data-lang="en">Literal translation</span><span data-lang="hi">शाब्दिक अनुवाद</span></h2>
    <div class="verse-prose">
      <span data-lang="en">{{ lt.en | markdownify }}</span>
      <span data-lang="hi">{{ lt.hi | default: lt.en | markdownify }}</span>
    </div>
  </section>
  {% endif %}
  {% endif %}

  {% if page.interpretive_meaning %}
  {% assign im = page.interpretive_meaning %}
  {% if im.en != blank or im.hi != blank %}
  <section class="verse-section" aria-labelledby="heading-interpretive">
    <h2 id="heading-interpretive"><span data-lang="en">Interpretive meaning</span><span data-lang="hi">व्याख्यात्मक अर्थ</span></h2>
    <div class="verse-prose">
      <span data-lang="en">{{ im.en | markdownify }}</span>
      <span data-lang="hi">{{ im.hi | default: im.en | markdownify }}</span>
    </div>
  </section>
  {% endif %}
  {% endif %}

  {% if page.meaning != blank %}
  <section class="verse-section" aria-labelledby="heading-meaning">
    <h2 id="heading-meaning"><span data-lang="en">Meaning</span><span data-lang="hi">अर्थ</span></h2>
    <div class="verse-prose">{{ page.meaning | markdownify }}</div>
  </section>
  {% endif %}

  {% if page.translation and page.translation.en != blank %}
  <section class="verse-section" aria-labelledby="heading-translation">
    <h2 id="heading-translation"><span data-lang="en">Translation</span><span data-lang="hi">अनुवाद</span></h2>
    <div class="verse-prose">{{ page.translation.en | markdownify }}</div>
  </section>
  {% endif %}

  {% if page.story %}
  {% assign st = page.story %}
  {% if st.en != blank or st.hi != blank %}
  <section class="verse-section" aria-labelledby="heading-story">
    <h2 id="heading-story"><span data-lang="en">Story & context</span><span data-lang="hi">कथा व संदर्भ</span></h2>
    <div class="verse-prose">
      <span data-lang="en">{{ st.en | markdownify }}</span>
      <span data-lang="hi">{{ st.hi | default: st.en | markdownify }}</span>
    </div>
  </section>
  {% endif %}
  {% endif %}

  {% if page.practical_application %}
  {% assign pa = page.practical_application %}
  {% assign patech = pa.teaching %}
  {% assign pawhen = pa.when_to_use %}
  {% assign show_pa = false %}
  {% if patech %}{% if patech.en != blank or patech.hi != blank %}{% assign show_pa = true %}{% endif %}{% endif %}
  {% if pawhen %}{% if pawhen.en != blank or pawhen.hi != blank %}{% assign show_pa = true %}{% endif %}{% endif %}
  {% if show_pa %}
  <section class="verse-section" aria-labelledby="heading-practical">
    <h2 id="heading-practical"><span data-lang="en">Practical application</span><span data-lang="hi">व्यावहारिक अनुप्रयोग</span></h2>
    {% if patech %}
      {% if patech.en != blank or patech.hi != blank %}
      <h3 class="verse-subhead"><span data-lang="en">Teaching</span><span data-lang="hi">शिक्षा</span></h3>
      <div class="verse-prose">
        <span data-lang="en">{{ patech.en | markdownify }}</span>
        <span data-lang="hi">{{ patech.hi | default: patech.en | markdownify }}</span>
      </div>
      {% endif %}
    {% endif %}
    {% if pawhen %}
      {% if pawhen.en != blank or pawhen.hi != blank %}
      <h3 class="verse-subhead"><span data-lang="en">When to use</span><span data-lang="hi">कब उपयोग करें</span></h3>
      <div class="verse-prose">
        <span data-lang="en">{{ pawhen.en | markdownify }}</span>
        <span data-lang="hi">{{ pawhen.hi | default: pawhen.en | markdownify }}</span>
      </div>
      {% endif %}
    {% endif %}
  </section>
  {% endif %}
  {% endif %}

  {% if page.puranic_context and page.puranic_context.size > 0 %}
  <section class="verse-section" aria-labelledby="heading-puranic">
    <h2 id="heading-puranic"><span data-lang="en">Puranic context</span><span data-lang="hi">पौराणिक संदर्भ</span></h2>
    {% for entry in page.puranic_context %}
      <article class="puranic-entry">
        {% assign et = entry.title %}
        {% if et.en or et.hi %}
          <h3 class="puranic-entry-title">
            <span data-lang="en">{{ et.en | default: et }}</span>
            <span data-lang="hi">{{ et.hi | default: et.en | default: et }}</span>
          </h3>
        {% elsif et != blank %}
          <h3 class="puranic-entry-title">{{ et }}</h3>
        {% endif %}
        {% assign ss = entry.story_summary %}
        {% if ss.en != blank or ss.hi != blank %}
          <div class="verse-prose puranic-summary">
            <span data-lang="en">{{ ss.en | markdownify }}</span>
            <span data-lang="hi">{{ ss.hi | default: ss.en | markdownify }}</span>
          </div>
        {% elsif ss != blank %}
          <div class="verse-prose puranic-summary">{{ ss | markdownify }}</div>
        {% endif %}
        {% if entry.source_texts and entry.source_texts.size > 0 %}
          <ul class="puranic-sources">
            {% for st in entry.source_texts %}
              <li>
                <strong>{{ st.text }}</strong>
                {% if st.section %}<span class="puranic-section"> — {{ st.section }}</span>{% endif %}
                {% if st.excerpt %}<div class="puranic-excerpt">{{ st.excerpt | markdownify }}</div>{% endif %}
              </li>
            {% endfor %}
          </ul>
        {% endif %}
      </article>
    {% endfor %}
  </section>
  {% endif %}

  {% assign _body = content | strip %}
  {% if _body != "" %}
  <section class="verse-section verse-body-md">
    <div class="verse-prose">{{ content }}</div>
  </section>
  {% endif %}
</article>
"""

COLLECTION_INDEX_TEMPLATE = """---
layout: collection
title: {display_name}
collection_key: {collection_key}
---

<section class="hero">
  <h2>{display_name}</h2>
  <p>Use this page to review generated verses, title/card images, and collection metadata.</p>
</section>
"""

EXAMPLE_THEME_YML = """name: Modern Minimalist
description: Clean, minimal design with spiritual focus

theme:
  generation:
    style_modifier: |
      Style: Modern minimalist Indian devotional art. Clean composition with balanced negative space.
      Soft, warm color palette featuring deep saffron, spiritual blue, gentle gold accents, and cream tones.
      Simplified forms with spiritual elegance. Subtle divine glow and ethereal lighting.
      Contemporary interpretation of traditional Indian spiritual art.
      Portrait orientation (1024x1792), will be cropped to 1024x1536 for final display.

# Image generation settings
size: "1024x1792"        # Portrait format (recommended)
quality: "standard"      # Options: standard ($0.04), hd ($0.08)
style: "natural"         # Options: natural, vivid
"""

STYLE_CSS_TEMPLATE = """:root {
  --bg: #f7f3ea;
  --surface: #fffaf0;
  --surface-strong: #fffdf8;
  --text: #1f1a14;
  --muted: #5f5243;
  --accent: #b35c1e;
  --accent-soft: #f6e2c5;
  --border: #e4d8c2;
  --banner-grad-start: #fff3db;
  --banner-grad-mid: #ffe7c5;
  --banner-grad-end: #f3d7aa;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: Georgia, "Times New Roman", serif;
  background: radial-gradient(circle at top, #fff7ea 0%, var(--bg) 45%, #f0e8dc 100%);
  color: var(--text);
  line-height: 1.6;
}
header {
  border-bottom: 1px solid var(--border);
  background: linear-gradient(120deg, var(--banner-grad-start), var(--banner-grad-mid) 55%, var(--banner-grad-end));
  backdrop-filter: blur(4px);
}
body.banner-theme-shiva {
  --accent: #2a5fa8;
  --accent-soft: #d7e8ff;
  --border: #c9d9ef;
  --banner-grad-start: #e8f1ff;
  --banner-grad-mid: #d2e4ff;
  --banner-grad-end: #bfd8ff;
}
body.banner-theme-krishna {
  --accent: #225ab8;
  --accent-soft: #dbe6ff;
  --border: #c8d5f2;
  --banner-grad-start: #eef2ff;
  --banner-grad-mid: #dbe5ff;
  --banner-grad-end: #ccd9ff;
}
body.banner-theme-rama {
  --accent: #3f7a3b;
  --accent-soft: #dff0d9;
  --border: #cfe5c8;
  --banner-grad-start: #f1fae8;
  --banner-grad-mid: #deefcf;
  --banner-grad-end: #cde6ba;
}
.container {
  max-width: 1080px;
  margin: 0 auto;
}
.header-content {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  padding: 0.9rem 1rem;
}
.header-title h1 {
  margin: 0;
}
.header-title h1 a {
  display: inline-block;
  text-decoration: none;
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--accent);
}
.subtitle {
  color: var(--muted);
  margin-top: 0.2rem;
  margin-bottom: 0;
}
.header-controls {
  display: flex;
  align-items: center;
}
main.container {
  max-width: 1080px;
  margin: 0 auto;
  padding: 2rem 1rem 4rem;
}
h1, h2, h3 { color: var(--accent); }
h1 { margin-top: 0; }
a {
  color: var(--accent);
  text-decoration-thickness: 1px;
  text-underline-offset: 2px;
}
code {
  background: rgba(0, 0, 0, 0.05);
  border-radius: 4px;
  padding: 0.1rem 0.35rem;
}
.hero {
  border: 1px solid var(--border);
  border-radius: 16px;
  background: linear-gradient(165deg, #fffdf8 0%, #fff6e7 70%, #ffe9cc 100%);
  padding: 1.5rem;
  box-shadow: 0 10px 28px rgba(82, 52, 22, 0.08);
}
.hero p {
  color: var(--muted);
  margin-bottom: 0;
}
.button-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.7rem;
  margin-top: 1rem;
}
.button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--accent);
  background: var(--accent);
  color: #fff7ec;
  text-decoration: none;
  border-radius: 999px;
  padding: 0.5rem 1rem;
  font-size: 0.95rem;
}
.button.secondary {
  background: var(--accent-soft);
  color: #7a4214;
  border-color: #d3aa74;
}
.card-grid,
.collections-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 1rem;
  margin-top: 1.2rem;
}
.card,
.collection-card {
  display: block;
  text-decoration: none;
  color: inherit;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--surface-strong);
  padding: 0.9rem;
  box-shadow: 0 8px 18px rgba(61, 39, 16, 0.05);
}
.card img,
.collection-card img {
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  height: auto;
  border-radius: 10px;
  border: 1px solid #ead8bc;
  margin-bottom: 0.75rem;
}
.card-title {
  font-size: 1.05rem;
  font-weight: 700;
}
.card-subtitle {
  opacity: 0.85;
  margin-top: 0.25rem;
}
.collection-hero-image {
  width: 100%;
  max-width: 900px;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  height: auto;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--surface-strong);
}
.collection-hero {
  margin-bottom: 1.1rem;
}
.collection-hero-media {
  display: flex;
  justify-content: center;
  margin: 1rem 0 0.7rem;
}
/* Home only: compact centered banner (#130); collection index keeps larger hero */
.home-hero {
  text-align: center;
}
.home-hero .home-hero-media {
  margin: 0 auto 1rem;
  max-width: 28rem;
}
.home-hero .collection-hero-image {
  width: 100%;
  max-width: 28rem;
  max-height: 14rem;
  aspect-ratio: 16 / 9;
  object-fit: cover;
}
.home-hero .button-row {
  justify-content: center;
}
.home-hero-copy {
  max-width: 40rem;
  margin-left: auto;
  margin-right: auto;
}
.collection-intro,
.collection-meta {
  color: var(--muted);
}
.home-collections-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.2rem;
  margin-top: 1.2rem;
}
@media (max-width: 768px) {
  .home-collections-grid {
    grid-template-columns: 1fr;
  }
}

/* Issue #146: chapter grid uses `verse-card-grid` */
.verse-card-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1.2rem;
  margin-top: 1rem;
}
@media (max-width: 900px) {
  .verse-card-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .verse-card-grid {
    grid-template-columns: 1fr;
  }
}
.home-collection-card {
  position: relative;
  display: block;
  border-radius: 18px;
  overflow: hidden;
  text-decoration: none;
  color: inherit;
  min-height: 220px;
  background: #1b1209;
  box-shadow: 0 12px 26px rgba(43, 26, 8, 0.35);
}
.home-collection-card-bg {
  position: absolute;
  inset: 0;
  background-size: cover;
  background-position: center;
  filter: blur(4px);
  transform: scale(1.08);
  opacity: 0.45;
}
.home-collection-card::before {
  content: "";
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at top left, rgba(255, 255, 255, 0.22), transparent 55%),
              linear-gradient(145deg, rgba(8, 4, 0, 0.9), rgba(4, 2, 0, 0.96));
  mix-blend-mode: multiply;
}
.home-collection-card-overlay {
  position: relative;
  z-index: 1;
  padding: 1.1rem 1.2rem 1rem;
  display: flex;
  flex-direction: column;
  height: 100%;
  color: #fff9f0;
}
.home-collection-card-header {
  margin-bottom: 0.35rem;
}
.home-collection-title {
  font-size: 1.15rem;
  font-weight: 700;
}
.home-collection-title-hi {
  font-size: 1rem;
  opacity: 0.9;
}
.home-collection-author {
  font-size: 0.9rem;
  opacity: 0.9;
  margin: 0.1rem 0 0.3rem;
}
.home-collection-description {
  font-size: 0.9rem;
  line-height: 1.35;
  opacity: 0.9;
  margin: 0 0 0.4rem;
}
.home-collection-card-footer {
  margin-top: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  font-size: 0.85rem;
}
.home-collection-meta {
  opacity: 0.9;
}
.home-collection-cta {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.25rem 0.7rem;
  border-radius: 999px;
  border: 1px solid rgba(255, 244, 225, 0.7);
  background: linear-gradient(135deg, rgba(255, 222, 153, 0.16), rgba(255, 191, 105, 0.32));
  font-weight: 600;
  white-space: nowrap;
}
.site-footer {
  border-top: 1px solid var(--border);
  background: var(--surface);
  margin-top: 2rem;
}
.footer-inner {
  padding: 1.2rem 1rem 1.6rem;
  text-align: center;
}
.footer-blessing {
  margin: 0 0 0.6rem;
  color: var(--muted);
}
.footer-links {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 0.9rem;
  font-size: 0.95rem;
}
.footer-links a {
  text-decoration: none;
}
.verse-list {
  list-style: none;
  padding: 0;
  margin: 1rem 0 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.7rem;
}
.verse-list li a {
  display: block;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface-strong);
  padding: 0.6rem 0.8rem;
  text-decoration: none;
}
.muted {
  color: var(--muted);
  font-size: 0.95rem;
}
.verse-page {
  max-width: 720px;
  margin: 0 auto;
}
.verse-nav {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  margin-bottom: 1rem;
  flex-wrap: wrap;
}
.verse-nav-link {
  font-weight: 600;
}
.verse-nav-spacer {
  flex: 1;
  min-width: 0;
}
.verse-title {
  margin-bottom: 0.35rem;
}
.verse-figure {
  margin: 1.25rem 0;
  text-align: center;
}
.verse-hero-image {
  max-width: 100%;
  height: auto;
  border-radius: 14px;
  border: 1px solid var(--border);
  box-shadow: 0 8px 24px rgba(61, 39, 16, 0.08);
}
.verse-audio-wrap {
  margin: 1rem 0 1.5rem;
}
.verse-pronunciation-audios {
  display: flex;
  flex-wrap: wrap;
  gap: 1.25rem 2rem;
  margin-bottom: 1.25rem;
}
.verse-audio-block {
  flex: 1 1 220px;
  min-width: 200px;
  max-width: 100%;
}
.verse-audio-label {
  margin: 0 0 0.35rem;
  font-weight: 700;
  font-size: 0.95rem;
  color: var(--accent);
}
.verse-audio {
  width: 100%;
  max-width: 100%;
}
.verse-section {
  margin-top: 2rem;
  padding: 1.25rem 1.35rem;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--surface-strong);
  box-shadow: 0 6px 18px rgba(61, 39, 16, 0.04);
}
.verse-section h2 {
  margin-top: 0;
  font-size: 1.15rem;
  border-bottom: 1px solid var(--border);
  padding-bottom: 0.5rem;
  margin-bottom: 0.85rem;
}
.verse-subhead {
  font-size: 1.02rem;
  margin: 1.25rem 0 0.5rem;
  color: var(--text);
}
.verse-devanagari {
  font-size: 1.45rem;
  line-height: 1.75;
  font-family: "Noto Serif Devanagari", "Mukta Mahee", "Kohinoor Devanagari", Georgia, serif;
}
.verse-transliteration {
  font-size: 1.08rem;
  line-height: 1.65;
  color: var(--muted);
}
.table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.verse-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.95rem;
}
.verse-table th,
.verse-table td {
  border: 1px solid var(--border);
  padding: 0.5rem 0.65rem;
  text-align: left;
  vertical-align: top;
}
.verse-table th {
  background: var(--accent-soft);
  color: #5a3d12;
}
.verse-phonetic-table th:nth-child(1),
.verse-phonetic-table td:nth-child(1) {
  width: 22%;
}
.verse-word-table th:nth-child(1),
.verse-word-table td:nth-child(1) {
  width: 20%;
}
.verse-prose {
  line-height: 1.7;
}
.verse-prose p {
  margin: 0.5rem 0 0;
}
.verse-prose p:first-child {
  margin-top: 0;
}
.puranic-entry {
  margin-top: 1.25rem;
  padding-top: 1rem;
  border-top: 1px dashed var(--border);
}
.puranic-entry:first-of-type {
  margin-top: 0;
  padding-top: 0;
  border-top: none;
}
.puranic-sources {
  margin: 0.75rem 0 0;
  padding-left: 1.2rem;
  color: var(--muted);
}
.puranic-excerpt {
  margin-top: 0.35rem;
  font-size: 0.92rem;
  color: var(--text);
}
.verse-body-md {
  margin-top: 2rem;
}
"""

PRINT_CSS_TEMPLATE = """main.container {
  max-width: none;
  padding: 0;
}
header,
.language-switcher {
  display: none !important;
}
"""

NAVIGATION_JS_TEMPLATE = """// Navigation hooks placeholder for scaffold parity.
"""

LANGUAGE_JS_TEMPLATE = """function switchLanguage(lang) {
  document.documentElement.setAttribute("lang", lang);
  const enNodes = document.querySelectorAll('[data-lang="en"]');
  const hiNodes = document.querySelectorAll('[data-lang="hi"]');
  enNodes.forEach((n) => { n.style.display = lang === "en" ? "" : "none"; });
  hiNodes.forEach((n) => { n.style.display = lang === "hi" ? "" : "none"; });
  localStorage.setItem("site-language", lang);
}

document.addEventListener("DOMContentLoaded", () => {
  const lang = localStorage.getItem("site-language") || "en";
  const select = document.getElementById("languageSelect");
  if (select) select.value = lang;
  switchLanguage(lang);
});
"""

THEME_JS_TEMPLATE = """// Theme hooks placeholder for scaffold parity.
"""

GUIDANCE_JS_TEMPLATE = """// Guidance hooks placeholder for scaffold parity.
"""

TRANSLATIONS_EN_TEMPLATE = """home:
  sacred_text: "Sacred Text"
nav:
  home: "Home"
"""

TRANSLATIONS_HI_TEMPLATE = """home:
  sacred_text: "पवित्र ग्रंथ"
nav:
  home: "मुखपृष्ठ"
"""

SITE_SCENES_YML_CONTENT = """_meta:
  description: Site-level scene prompts
scenes:
  cover:
    title: Site Cover
    description: |
      Devotional website cover image with calm sacred atmosphere, clean composition, and warm spiritual lighting.
      Keep framing landscape-friendly (16:9) for homepage hero usage.
"""


def _default_collection_scene_entries(collection: str) -> dict:
    display_name = collection.replace('-', ' ').title()
    context = _infer_collection_scene_context(collection)
    return {
        "cover": {
            "title": f"{display_name} Cover",
            "description": (
                f"{display_name}: {context['title_focus']}.\n"
                f"Primary subject: {context['subject']} in a {context['setting']}.\n"
                f"Mood and lighting: {context['mood']} with soft divine glow.\n"
                f"Symbolic details: {context['imagery']}.\n"
                "Keep framing landscape-friendly (16:9) for collection card and collection hero usage."
            ),
        },
    }


def _infer_collection_scene_context(collection: str) -> dict:
    """Infer lightweight scene context from collection key for better default prompts."""
    tokens = set(collection.replace("_", "-").lower().split("-"))
    subject = "the central spiritual figure"
    setting = "sacred Indian visual environment"
    mood = "devotional, serene, and uplifting"
    imagery = "traditional symbols, temple textures, and sacred light motifs"
    title_focus = "Heroic devotional portrait composition"

    if "hanuman" in tokens:
        subject = "Lord Hanuman"
        setting = "Ramayana-inspired sacred setting with subtle Vanara-warrior cues"
        mood = "courageous bhakti, strength, and compassion"
        imagery = "gada (mace), saffron aura, and Ram-nam devotional motifs"
        title_focus = "Powerful Hanuman portrait with compassionate expression"
    elif "shiv" in tokens or "shiva" in tokens:
        subject = "Lord Shiva"
        setting = "Kailash-inspired cosmic mountain and meditative Shaiva ambience"
        mood = "tranquil, ascetic, and deeply contemplative"
        imagery = "trishul, damaru, crescent moon, rudraksha, and sacred ash motifs"
        title_focus = "Majestic Shiva portrait balancing stillness and power"
    elif "krishna" in tokens:
        subject = "Lord Krishna"
        setting = "Vrindavan-inspired devotional setting with natural elegance"
        mood = "playful divine love, grace, and wisdom"
        imagery = "flute, peacock feather, lotus, and gentle pastoral elements"
        title_focus = "Radiant Krishna portrait with divine charm"
    elif "ram" in tokens or "rama" in tokens:
        subject = "Lord Rama"
        setting = "Ayodhya or forest-epic devotional backdrop"
        mood = "dharma, nobility, and compassionate leadership"
        imagery = "bow-arrow, royal dharmic motifs, and warm golden light"
        title_focus = "Noble Rama portrait conveying dharma and compassion"
    elif "gita" in tokens or "bhagavad" in tokens:
        subject = "Lord Krishna and Arjuna"
        setting = "Kurukshetra-inspired sacred battlefield transformed into spiritual teaching space"
        mood = "clarity, guidance, and spiritual resolve"
        imagery = "chariot symbolism, dharma motifs, and luminous teaching aura"
        title_focus = "Krishna as divine teacher guiding Arjuna"
    elif "puran" in tokens or "puranam" in tokens or "bhagavat" in tokens:
        subject = "a revered deity with Rishi narration context"
        setting = "Puranic storytelling environment with temple and manuscript aesthetics"
        mood = "timeless wisdom, sacred storytelling, and devotion"
        imagery = "palm-leaf manuscript motifs, sages, and mythic sacred symbols"
        title_focus = "Mythic Puranic title portrait with narrative depth"

    return {
        "subject": subject,
        "setting": setting,
        "mood": mood,
        "imagery": imagery,
        "title_focus": title_focus,
    }


def upsert_collection_scene_entries(scenes_file: Path, collection: str) -> bool:
    """Ensure cover scene entry exists in collection scene YAML."""
    defaults = _default_collection_scene_entries(collection)
    display_name = collection.replace('-', ' ').title()

    if scenes_file.exists():
        raw = scenes_file.read_text(encoding="utf-8")
        data = yaml.safe_load(raw) or {}
        if not isinstance(data, dict):
            data = {}
    else:
        data = {}

    meta = data.get("_meta")
    if not isinstance(meta, dict):
        meta = {}
    meta.setdefault("collection", collection)
    meta.setdefault("description", f"Scene descriptions for {display_name} image generation")
    data["_meta"] = meta

    scenes = data.get("scenes")
    if not isinstance(scenes, dict):
        scenes = {}

    changed = False
    for key, value in defaults.items():
        if key not in scenes or not isinstance(scenes[key], dict):
            scenes[key] = value
            changed = True
        else:
            if "title" not in scenes[key]:
                scenes[key]["title"] = value["title"]
                changed = True
            if "description" not in scenes[key]:
                scenes[key]["description"] = value["description"]
                changed = True

    data["scenes"] = scenes

    if not scenes_file.exists():
        changed = True

    if changed:
        scenes_file.write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000),
            encoding="utf-8"
        )
    return changed


def create_directory_structure(base_path: Path, minimal: bool = False) -> None:
    """
    Create the recommended directory structure.

    Args:
        base_path: Base directory path
        minimal: If True, create minimal structure without example files
    """
    # Required directories
    directories = [
        "_data",
        "_layouts",
        "_verses",
        "data/themes",
        "data/verses",
        "data/scenes",
    ]

    # Optional directories (created automatically by commands, but good to have)
    if not minimal:
        directories.extend([
            "images",
            "audio",
            "data/sources",
            "data/puranic-index",
            "data/embeddings",
        ])

    for dir_path in directories:
        full_path = base_path / dir_path
        full_path.mkdir(parents=True, exist_ok=True)
        print(f"✓ Created {dir_path}/")


def normalize_repo_url(remote_url: str) -> str:
    """Normalize common git remote URL forms to browser-friendly HTTPS URL."""
    url = (remote_url or "").strip()
    if not url:
        return ""
    if url.startswith("git@github.com:"):
        path = url[len("git@github.com:"):]
        if path.endswith(".git"):
            path = path[:-4]
        return f"https://github.com/{path}"
    if url.startswith("https://github.com/") or url.startswith("http://github.com/"):
        if url.endswith(".git"):
            return url[:-4]
        return url
    return url


def detect_project_repository_url(base_path: Path) -> str:
    """Detect git origin URL for the target project, falling back to placeholder."""
    placeholder = "https://github.com/<your-org>/<your-repo>"
    try:
        result = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            cwd=base_path,
            check=True,
            capture_output=True,
            text=True,
        )
        normalized = normalize_repo_url(result.stdout)
        return normalized or placeholder
    except Exception:
        return placeholder


def human_readable_site_title(slug: str) -> str:
    """
    Turn directory/repo slug into a banner title (e.g. shiva-gpt → Shiva GPT). (#134)
    """
    if not slug or not str(slug).strip():
        return "My Verse Site"
    special = {
        "gpt": "GPT",
        "api": "API",
        "ai": "AI",
        "sdk": "SDK",
        "ui": "UI",
        "rss": "RSS",
        "wasm": "WASM",
        "io": "IO",
    }
    parts = [p for p in re.split(r"[-_\s]+", slug.strip()) if p]
    if not parts:
        return slug.strip()
    words = []
    for p in parts:
        low = p.lower()
        if low in special:
            words.append(special[low])
        elif len(p) == 1:
            words.append(p.upper())
        else:
            words.append(p[0].upper() + p[1:].lower())
    return " ".join(words)


def _yaml_escape_double(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def github_pages_url_base(github_org: str, github_repo: str) -> tuple:
    """Return (jekyll_url, jekyll_baseurl, project_repository_url) for a GitHub Pages project site."""
    org = (github_org or "").strip().strip("/")
    repo = (github_repo or "").strip().strip("/")
    if not org or not repo:
        raise ValueError("github_org and github_repo are required")
    return (
        f"https://{org}.github.io",
        f"/{repo}",
        f"https://github.com/{org}/{repo}",
    )


def merge_jekyll_github_pages_config(
    base_path: Path,
    *,
    jekyll_url: str,
    jekyll_baseurl: str,
    project_repository_url: str = "",
) -> None:
    """Set url, baseurl, and optionally project_repository_url in _config.yml (idempotent)."""
    cfg_path = base_path / "_config.yml"
    data: dict = {}
    if cfg_path.exists():
        try:
            data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            raise RuntimeError(f"Could not parse {cfg_path}: {e}") from e
    if not isinstance(data, dict):
        data = {}
    data["url"] = jekyll_url
    data["baseurl"] = jekyll_baseurl
    if project_repository_url:
        data["project_repository_url"] = project_repository_url
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=999),
        encoding="utf-8",
    )


def _site_pages_index_title(base_path: Path, fallback_slug: str) -> str:
    cfg_path = base_path / "_config.yml"
    if cfg_path.exists():
        try:
            d = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            if isinstance(d, dict):
                t = d.get("banner_title") or d.get("title")
                if isinstance(t, str) and t.strip():
                    return _yaml_escape_double(t.strip())
        except Exception:
            pass
    return _yaml_escape_double(human_readable_site_title(fallback_slug))


def apply_github_pages_site(
    base_path: Path,
    *,
    jekyll_url: str,
    jekyll_baseurl: str,
    project_repository_url: str = "",
) -> None:
    """
    Merge GitHub Pages url/baseurl into _config.yml and rewrite index + collection/verse layouts
    with relative_url-safe Liquid. Safe to run repeatedly (#152).
    """
    base_path = base_path.resolve()
    if not base_path.is_dir():
        raise RuntimeError(f"Not a directory: {base_path}")
    merge_jekyll_github_pages_config(
        base_path,
        jekyll_url=jekyll_url,
        jekyll_baseurl=jekyll_baseurl,
        project_repository_url=project_repository_url or "",
    )
    idx_title = _site_pages_index_title(base_path, base_path.name)
    updates = {
        "index.html": INDEX_HTML_TEMPLATE.replace("__PROJECT_NAME__", idx_title),
        "_layouts/collection.html": COLLECTION_LAYOUT_TEMPLATE,
        "_layouts/verse.html": VERSE_LAYOUT_TEMPLATE,
    }
    for rel, content in updates.items():
        dest = base_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")


def create_template_files(
    base_path: Path,
    project_name: str,
    minimal: bool = False,
    *,
    update_templates: bool = False,
    jekyll_url: str = "",
    jekyll_baseurl: str = "",
    project_repository_url: Optional[str] = None,
) -> None:
    """
    Create template configuration files.

    Args:
        base_path: Base directory path
        project_name: Project name for templates
        minimal: If True, create minimal files only
    """
    # Always create these files
    if project_repository_url is None:
        project_repository_url = detect_project_repository_url(base_path)
    banner_title = _yaml_escape_double(human_readable_site_title(project_name))
    files = {
        ".env.example": ENV_EXAMPLE_CONTENT,
        "_data/collections.yml": COLLECTIONS_YML_CONTENT,
        "_data/verse-config.yml": VERSE_CONFIG_CONTENT,
        "_data/translations/en.yml": TRANSLATIONS_EN_TEMPLATE,
        "_data/translations/hi.yml": TRANSLATIONS_HI_TEMPLATE,
        ".gitignore": GITIGNORE_CONTENT,
        "Gemfile": GEMFILE_CONTENT,
        "_config.yml": JEKYLL_CONFIG_TEMPLATE.format(
            banner_title=banner_title,
            project_repository_url=project_repository_url,
            jekyll_url=_yaml_escape_double(jekyll_url),
            jekyll_baseurl=_yaml_escape_double(jekyll_baseurl),
        ),
        "_config.local.yml.example": CONFIG_LOCAL_YML_EXAMPLE,
        "_layouts/default.html": DEFAULT_LAYOUT_TEMPLATE,
        "_layouts/home.html": HOME_LAYOUT_TEMPLATE,
        "_layouts/collection.html": COLLECTION_LAYOUT_TEMPLATE,
        "_layouts/verse.html": VERSE_LAYOUT_TEMPLATE,
        "assets/css/style.css": STYLE_CSS_TEMPLATE,
        "assets/css/print.css": PRINT_CSS_TEMPLATE,
        "assets/js/navigation.js": NAVIGATION_JS_TEMPLATE,
        "assets/js/language.js": LANGUAGE_JS_TEMPLATE,
        "assets/js/theme.js": THEME_JS_TEMPLATE,
        "assets/js/guidance.js": GUIDANCE_JS_TEMPLATE,
        "index.html": INDEX_HTML_TEMPLATE.replace("__PROJECT_NAME__", banner_title),
        "data/scenes/site.yml": SITE_SCENES_YML_CONTENT,
        "README.md": README_TEMPLATE.format(
            project_name=project_name,
            banner_title=human_readable_site_title(project_name),
        ),
    }

    # Add example theme if not minimal
    if not minimal:
        files["data/themes/.gitkeep"] = "# Theme files go in subdirectories by collection\n# Example: data/themes/hanuman-chalisa/modern-minimalist.yml\n"

    for file_path, content in files.items():
        full_path = base_path / file_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        existed_before = full_path.exists()
        if update_templates or not existed_before:
            full_path.write_text(content)
            if existed_before and update_templates:
                print(f"✓ Updated {file_path}")
            else:
                print(f"✓ Created {file_path}")
        else:
            print(f"⚠ Skipped {file_path} (already exists)")

    favicon_dest = base_path / "favicon.ico"
    if not favicon_dest.exists():
        favicon_src = Path(__file__).resolve().parent / "_scaffold_favicon.ico"
        if favicon_src.is_file():
            favicon_dest.write_bytes(favicon_src.read_bytes())
            print("✓ Created favicon.ico")
        else:
            print("⚠ Skipped favicon.ico (bundled asset missing)", file=sys.stderr)


def to_hindi_name(collection: str) -> str:
    """Best-effort Hindi/Sanskrit name for a collection key."""
    mapping = {
        "hanuman": "हनुमान",
        "chalisa": "चालीसा",
        "sundar": "सुंदर",
        "kaand": "काण्ड",
        "kand": "काण्ड",
        "shiv": "शिव",
        "shiva": "शिव",
        "puran": "पुराण",
        "puranam": "पुराण",
        "ram": "राम",
        "rama": "राम",
        "gita": "गीता",
        "bhagavad": "भगवद",
        "bhagavat": "भागवत",
        "krishna": "कृष्ण",
    }
    words = collection.replace("_", "-").split("-")
    converted = [mapping.get(word.lower(), word.title()) for word in words if word]
    return " ".join(converted) if converted else collection


def upsert_collection_entry(content: str, collection: str) -> str:
    """Insert collection entry before commented example block in collections.yml."""
    if re.search(rf"^{re.escape(collection)}:\s*$", content, flags=re.MULTILINE):
        return content

    display_name = collection.replace("-", " ").title()
    hi_name = to_hindi_name(collection)
    entry = (
        f"{collection}:\n"
        "  enabled: true\n"
        "  name:\n"
        f"    en: \"{display_name}\"\n"
        f"    hi: \"{hi_name}\"\n"
        f"  subdirectory: \"{collection}\"\n"
        f"  permalink_base: \"/{collection}\"\n"
    )

    marker = "\n# Example:"
    if marker in content:
        before, after = content.split(marker, 1)
        before = before.rstrip() + "\n\n"
        return before + entry + marker + after

    content = content.rstrip() + "\n\n"
    return content + entry


def resolve_collection_theme(base_path: Path, collection: str) -> str:
    """Resolve theme from collection/project config with safe fallback."""
    default_theme = "modern-minimalist"
    theme_keys = ("image_theme", "theme", "default_theme")

    verse_config_file = base_path / "_data" / "verse-config.yml"
    if verse_config_file.exists():
        try:
            verse_config = yaml.safe_load(verse_config_file.read_text(encoding="utf-8")) or {}
            defaults = verse_config.get("defaults", {})
            if isinstance(defaults, dict):
                for key in theme_keys:
                    value = defaults.get(key)
                    if isinstance(value, str) and value.strip():
                        default_theme = value.strip()
                        break
        except Exception:
            pass

    collections_file = base_path / "_data" / "collections.yml"
    if collections_file.exists():
        try:
            collections_cfg = yaml.safe_load(collections_file.read_text(encoding="utf-8")) or {}
            collection_cfg = collections_cfg.get(collection, {})
            if isinstance(collection_cfg, dict):
                for key in theme_keys:
                    value = collection_cfg.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        except Exception:
            pass

    return default_theme


def enrich_site_scenes_with_collection_context(base_path: Path, collection: str) -> None:
    """
    Enrich data/scenes/site.yml cover description with context from the first collection.

    This makes the home hero deity/project-aware instead of purely generic.
    """
    site_scenes_file = base_path / "data" / "scenes" / "site.yml"
    if not site_scenes_file.exists():
        return

    # Load collection + project defaults for context.
    collections_file = base_path / "_data" / "collections.yml"
    verse_config_file = base_path / "_data" / "verse-config.yml"
    collection_cfg = {}
    defaults = {}

    if collections_file.exists():
        try:
            collections_cfg = yaml.safe_load(collections_file.read_text(encoding="utf-8")) or {}
            if isinstance(collections_cfg, dict):
                cfg = collections_cfg.get(collection, {})
                if isinstance(cfg, dict):
                    collection_cfg = cfg
        except Exception:
            pass

    if verse_config_file.exists():
        try:
            verse_config = yaml.safe_load(verse_config_file.read_text(encoding="utf-8")) or {}
            if isinstance(verse_config, dict):
                defaults = verse_config.get("defaults", {}) or {}
                if not isinstance(defaults, dict):
                    defaults = {}
        except Exception:
            defaults = {}

    # Derive labels.
    collection_name_en = (
        (collection_cfg.get("name") or {}).get("en")
        if isinstance(collection_cfg.get("name"), dict)
        else None
    )
    if not isinstance(collection_name_en, str) or not collection_name_en.strip():
        collection_name_en = collection.replace("-", " ").title()

    subject = collection_cfg.get("subject") or defaults.get("subject")
    if not isinstance(subject, str) or not subject.strip():
        subject = collection_name_en

    context_line = (
        f"Home hero for {collection_name_en} ({subject}) – devotional website cover"
        " with calm sacred atmosphere and clear branding for this project."
    )

    try:
        raw = site_scenes_file.read_text(encoding="utf-8")
        data = yaml.safe_load(raw) or {}
        if not isinstance(data, dict):
            return
        scenes = data.get("scenes") or {}
        if not isinstance(scenes, dict):
            return
        cover = scenes.get("cover") or {}
        if not isinstance(cover, dict):
            return
        desc = cover.get("description")
        if isinstance(desc, str):
            if "Home hero for" in desc:
                # Already enriched; avoid duplicating the prefix.
                return
            new_desc = context_line + "\n" + desc.strip()
        else:
            new_desc = context_line
        cover["description"] = new_desc
        scenes["cover"] = cover
        data["scenes"] = scenes
        site_scenes_file.write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000),
            encoding="utf-8",
        )
    except Exception:
        # Best-effort enrichment; do not block init flow.
        return


def generate_collection_images_with_verse_images(
    base_path: Path,
    collection: str,
    theme: str = "modern-minimalist",
) -> bool:
    """Generate collection cover image by reusing verse-images CLI logic."""
    verse_images_cmd = shutil.which("verse-images")
    if verse_images_cmd:
        base_cmd = [verse_images_cmd]
    else:
        base_cmd = [sys.executable, "-m", "verse_sdk.images.generate_theme_images"]

    cmd = base_cmd + [
        "--collection", collection,
        "--theme", theme,
        "--verse", "cover",
    ]
    subprocess.run(cmd, cwd=base_path, check=True, capture_output=True, text=True)

    output_path = base_path / "images" / collection / theme / "cover.png"
    if not output_path.exists() or output_path.stat().st_size <= 0:
        raise RuntimeError(f"verse-images reported success but {output_path} was not created")

    return True


def ensure_collection_images(base_path: Path, collection: str, theme: str = "modern-minimalist") -> None:
    """Generate collection/site cover images when possible; otherwise mark them as pending."""
    openai_key = resolve_api_key("OPENAI_API_KEY", project_dir=base_path)
    if openai_key:
        try:
            if generate_collection_images_with_verse_images(base_path, collection, theme=theme):
                print(f"✓ Generated images/{collection}/{theme}/cover.png via verse-images")
                return
        except Exception as exc:
            print(f"⚠ verse-images generation failed for {collection}: {exc}")
            print(
                f"⚠ Images pending for {collection}. Run:\n"
                f"   verse-images --collection {collection} --theme {theme} --verse cover"
            )
            return

    print(
        f"◌ Images pending for {collection} (no OPENAI_API_KEY). Run:\n"
        f"   verse-images --collection {collection} --theme {theme} --verse cover"
    )

def ensure_site_images(base_path: Path, site_theme: str, site_source_collection: str) -> None:
    """
    Generate the home page hero image at images/site/<site_theme>/cover.png from data/scenes/site.yml.

    We generate a temporary/normalized image via:
      verse-images --collection site --theme <site_theme> --verse cover

    Output from verse-images:
      images/site/<site_theme>/cover.png
    """
    openai_key = resolve_api_key("OPENAI_API_KEY", project_dir=base_path)
    if not openai_key:
        print(
            "◌ Images pending for site hero (no OPENAI_API_KEY). Run:\n"
            f"   verse-images --collection site --theme {site_theme} --verse cover"
        )
        return

    # Ensure there's a theme config for site/<theme> so verse-images can style correctly.
    site_theme_file = base_path / "data" / "themes" / "site" / f"{site_theme}.yml"
    if not site_theme_file.exists():
        # Best-effort: copy from the primary collection's theme (so site visually matches).
        source_theme_file = base_path / "data" / "themes" / site_source_collection / f"{site_theme}.yml"
        site_theme_file.parent.mkdir(parents=True, exist_ok=True)
        if source_theme_file.exists():
            shutil.copy2(source_theme_file, site_theme_file)
        else:
            # Fallback to the example theme so generation can proceed.
            site_theme_file.write_text(EXAMPLE_THEME_YML, encoding="utf-8")

    # Note: `data/scenes/site.yml` is treated as the source of truth for the
    # home page hero cover prompt. We intentionally do *not* inject
    # first-collection-dependent wording here (see #155).

    try:
        generate_collection_images_with_verse_images(base_path, "site", theme=site_theme)
        site_cover_src = base_path / "images" / "site" / site_theme / "cover.png"
        if site_cover_src.exists():
            print(f"✓ Generated home hero images/site/{site_theme}/cover.png from data/scenes/site.yml")
        else:
            raise RuntimeError(f"Expected generated home hero image missing: {site_cover_src}")
    except Exception as exc:
        print(f"⚠ verse-images generation failed for site hero: {exc}")
        print(
            "⚠ Images pending for site hero. Run:\n"
            f"   verse-images --collection site --theme {site_theme} --verse cover"
        )


def create_example_collection(
    base_path: Path,
    collection: str,
    num_verses: int = 3,
    ensure_site_cover: bool = False,
) -> str:
    """
    Create an example collection with sample files.

    Args:
        base_path: Base directory path
        collection: Collection name (e.g., 'hanuman-chalisa')
        num_verses: Number of sample verses to create (default: 3)
    """
    print(f"\nCreating collection: {collection}")
    print("-" * 50)

    # Create collection directory
    collection_dir = base_path / "_verses" / collection
    collection_dir.mkdir(parents=True, exist_ok=True)

    active_theme = resolve_collection_theme(base_path, collection)

    # Create canonical verse YAML file
    verses_yaml = base_path / "data" / "verses" / f"{collection}.yaml"
    verses_yaml.parent.mkdir(parents=True, exist_ok=True)
    if not verses_yaml.exists():
        yaml_content = f"""# Canonical verse text for {collection}
# This is the authoritative source for Devanagari text

_meta:
  collection: {collection}
  source: "[Add source URL here]"
  description: "{collection.replace('-', ' ').title()}"

  # Optional: Define reading sequence for ordered playback
  sequence:
"""
        for i in range(1, num_verses + 1):
            yaml_content += f"    - verse-{i:02d}\n"

        yaml_content += """
# Add your verses here with canonical Devanagari text
# Format 1: Dict with devanagari field (recommended for extensibility)
verse-01:
  devanagari: "[Add canonical Devanagari text here]"

verse-02:
  devanagari: "[Add canonical Devanagari text here]"

verse-03:
  devanagari: "[Add canonical Devanagari text here]"

# Format 2: Simple string (more concise)
# verse-01: "Devanagari text here"
"""
        verses_yaml.write_text(yaml_content)
        print(f"✓ Created data/verses/{collection}.yaml")

    print("\n▶ Scaffolding collection data and config...")

    # Create sample theme
    theme_file = base_path / "data" / "themes" / collection / f"{active_theme}.yml"
    theme_file.parent.mkdir(parents=True, exist_ok=True)
    if not theme_file.exists():
        theme_file.write_text(EXAMPLE_THEME_YML)
        print(f"✓ Created data/themes/{collection}/{active_theme}.yml")

    # Create minimal scene descriptions file (YAML format in data/scenes/)
    scenes_file = base_path / "data" / "scenes" / f"{collection}.yml"
    scenes_file.parent.mkdir(parents=True, exist_ok=True)
    if upsert_collection_scene_entries(scenes_file, collection):
        print(f"✓ Created data/scenes/{collection}.yml")

    # Create canonical plain-text source placeholder for parse-source auto-discovery
    source_file = base_path / "data" / "sources" / f"{collection}.txt"
    source_file.parent.mkdir(parents=True, exist_ok=True)
    if not source_file.exists():
        source_content = f"""# Source text for {collection}
# Paste canonical plain-text verses here (UTF-8).
# Then run:
#   verse-parse-source --collection {collection}
"""
        source_file.write_text(source_content)
        print(f"✓ Created data/sources/{collection}.txt")

    # Update collections.yml
    collections_file = base_path / "_data" / "collections.yml"
    if collections_file.exists():
        content = collections_file.read_text(encoding="utf-8")
        updated = upsert_collection_entry(content, collection)
        if updated != content:
            collections_file.write_text(updated, encoding="utf-8")
            print(f"✓ Added {collection} to _data/collections.yml")

    # Create collection landing page for local Jekyll preview.
    collection_page = base_path / collection / "index.html"
    collection_page.parent.mkdir(parents=True, exist_ok=True)
    if not collection_page.exists():
        display_name = collection.replace("-", " ").title()
        collection_page.write_text(
            COLLECTION_INDEX_TEMPLATE.format(display_name=display_name, collection_key=collection),
            encoding="utf-8"
        )
        print(f"✓ Created {collection}/index.html")

    print("\n▶ Generating collection and site images (optional)...")
    # Ensure canonical title/card images, preferring verse-images generation logic.
    ensure_collection_images(base_path, collection, theme=active_theme)
    if ensure_site_cover:
        ensure_site_images(base_path, site_theme=active_theme, site_source_collection=collection)

    print(f"\n✅ Collection '{collection}' initialized (canonical placeholders: {num_verses})")
    return active_theme


def print_collection_next_steps(
    collection: str,
    num_verses: int,
    additional_collections: int = 0,
    theme: str = "modern-minimalist",
) -> None:
    """Print consolidated next steps for initialized collections."""
    print("📝 Next steps:")
    print("   1. Configure environment before generation:")
    print("      cp .env.example .env")
    print("      Set OPENAI_API_KEY (and ELEVENLABS_API_KEY if generating audio)")
    print("   2. Add canonical source text (plain text), either:")
    print(f"      - Directory mode: data/sources/{collection}/...")
    print(f"      - Single-file mode: data/sources/{collection}.txt")
    print("   3. Generate canonical YAML from source text:")
    print(f"      verse-parse-source --collection {collection}")
    print(f"      Output: data/verses/{collection}.yaml")
    print(f"      (Optional fallback: edit data/verses/{collection}.yaml manually)")
    print(f"   4. Optional: customize theme in data/themes/{collection}/{theme}.yml")
    print("   5. Generate the first verse and assets:")
    print(f"      verse-generate --collection {collection} --verse 1")
    print(
        "      Collection cover image is auto-generated in this first-verse flow when OPENAI_API_KEY is available."
    )
    print("      # Creates:")
    print(f"      #   - Verses: _verses/{collection}/")
    print(f"      #   - Covers: images/site/{theme}/cover.png and images/{collection}/{theme}/cover.png")
    print(
        f"      #   - Home hero cover prompt: data/scenes/site.yml -> images/site/{theme}/cover.png"
        f" (scene prompts also available at data/scenes/{collection}.yml)"
    )
    print(f"   6. Review/edit generated verses in _verses/{collection}/ for quality")
    print("   7. Preview locally and verify output:")
    print("      bundle install")
    print("      bundle exec jekyll serve")
    print("")
    print("   ✅ Core flow complete (steps 1-7).")
    print("   Optional next steps:")
    print("   8. Optional next: generate full collection:")
    print(f"      verse-generate --collection {collection} --all")
    print(f"      # or explicit range: verse-generate --collection {collection} --verse 1-{num_verses}")
    print(f"      # or iterative: verse-generate --collection {collection} --next")
    print("   9. Optional quality check: verse-validate")
    print("   10. Optional advanced workflows: verse-embeddings / verse-index-sources / verse-puranic-context / verse-deploy")
    print("   11. Docs for advanced workflows: https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/usage.md")
    if additional_collections > 0:
        print(f"   12. Repeat steps 2-11 for the other {additional_collections} collection(s).")


def print_generic_next_steps() -> None:
    """Print next steps when no collection templates were created."""
    print("📝 Next steps:")
    print("   1. Copy .env.example to .env and add your API keys")
    print("   2. Edit _data/collections.yml to define your collections")
    print("   3. Add canonical verse text to data/verses/<collection>.yaml")
    print("   4. Run: verse-validate")


def init_project(
    project_name: Optional[str] = None,
    minimal: bool = False,
    collections: Optional[List[str]] = None,
    num_verses: int = 3,
    assume_yes: bool = False,
    update_templates: bool = False,
    *,
    github_org: Optional[str] = None,
    github_repo: Optional[str] = None,
) -> None:
    """
    Initialize a new verse project.

    Args:
        project_name: Name for the project (creates subdirectory if provided)
        minimal: Create minimal structure without examples
        collections: List of collection names to create
        num_verses: Number of sample verses per collection (default: 3)
    """
    # Determine base path
    if project_name:
        base_path = Path.cwd() / project_name
        if base_path.exists():
            print(f"Error: Directory '{project_name}' already exists")
            sys.exit(1)
        base_path.mkdir(parents=True, exist_ok=True)
        print(f"📁 Initializing project in: {base_path}")
    else:
        base_path = Path.cwd()
        # Check if directory is empty (excluding hidden files)
        if any(base_path.iterdir()):
            if assume_yes:
                response = "y"
            else:
                response = input("⚠️  Current directory is not empty. Continue? [y/N] ")

            if response.lower() != "y":
                print("Aborted.")
                sys.exit(0)
        print("📁 Initializing project in current directory")

    print()

    # Create structure
    print("Creating directory structure...")
    create_directory_structure(base_path, minimal)
    print()

    # Create template files
    print("Creating template files...")
    display_name = project_name if project_name else base_path.name
    jekyll_url, jekyll_baseurl = "", ""
    proj_repo: Optional[str] = None
    if github_org and github_repo:
        jekyll_url, jekyll_baseurl, proj_repo = github_pages_url_base(github_org, github_repo)
    create_template_files(
        base_path,
        display_name,
        minimal,
        update_templates=update_templates,
        jekyll_url=jekyll_url,
        jekyll_baseurl=jekyll_baseurl,
        project_repository_url=proj_repo,
    )
    print()

    # Create collections if requested
    if collections:
        print()
        print("=" * 70)
        print("Creating Collections")
        print("=" * 70)
        collection_themes = {}
        for collection in collections:
            ensure_site = collection == collections[0]
            collection_themes[collection] = create_example_collection(
                base_path,
                collection,
                num_verses,
                ensure_site_cover=ensure_site,
            )

    # Success message
    print()
    print("=" * 70)
    print("✅ Project initialized successfully!")
    print("=" * 70)
    print()
    if collections:
        primary_collection = collections[0]
        print_collection_next_steps(
            collection=primary_collection,
            num_verses=num_verses,
            additional_collections=max(0, len(collections) - 1),
            theme=collection_themes.get(primary_collection, "modern-minimalist"),
        )
    else:
        print_generic_next_steps()
    print()
    print("📚 Documentation: https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/usage.md")
    print()


def main():
    """Main entry point for verse-init command."""
    parser = argparse.ArgumentParser(
        description="Initialize a new verse project with recommended structure",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Initialize in current directory
  verse-init

  # Create new project directory
  verse-init --project-name my-verse-project

  # Initialize with one collection
  verse-init --collection hanuman-chalisa

  # Initialize with multiple collections
  verse-init --collection hanuman-chalisa --collection sundar-kaand

  # Specify number of sample verses
  verse-init --collection my-collection --num-verses 5

  # Complete setup
  verse-init --project-name my-project --collection hanuman-chalisa --num-verses 10

  # Minimal structure (no examples)
  verse-init --minimal

  # GitHub Pages project site (url/baseurl + repo link in _config.yml)
  verse-init --project-name my-site --github-pages myorg my-repo

For more information:
  https://github.com/sanatan-learnings/sanatan-verse-sdk/blob/main/docs/usage.md
        """
    )

    parser.add_argument(
        "--project-name",
        help="Project name (creates subdirectory)"
    )

    parser.add_argument(
        "--collection",
        action="append",
        dest="collections",
        metavar="NAME",
        help="Create collection with template files (can be used multiple times)"
    )

    parser.add_argument(
        "--num-verses",
        type=int,
        default=3,
        metavar="N",
        help="Number of sample verses to create per collection (default: 3)"
    )

    parser.add_argument(
        "--with-example",
        metavar="COLLECTION",
        help="[Deprecated] Use --collection instead"
    )

    parser.add_argument(
        "--minimal",
        action="store_true",
        help="Create minimal structure without example files"
    )

    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Assume yes for confirmation prompts (skip interactive input)"
    )

    parser.add_argument(
        "--update-templates",
        action="store_true",
        help="Overwrite existing SDK scaffolded templates/assets (layouts, CSS, JS, config templates)."
    )

    parser.add_argument(
        "--github-pages",
        nargs=2,
        metavar=("ORG", "REPO"),
        help="GitHub Pages project site: set url=https://ORG.github.io, baseurl=/REPO, project_repository_url (with verse-init).",
    )

    args = parser.parse_args()

    # Handle deprecated --with-example flag
    collections = args.collections or []
    if args.with_example:
        print("⚠️  Note: --with-example is deprecated, use --collection instead")
        collections.append(args.with_example)

    try:
        gh = args.github_pages
        init_project(
            project_name=args.project_name,
            minimal=args.minimal,
            collections=collections if collections else None,
            num_verses=args.num_verses,
            assume_yes=args.yes,
            update_templates=args.update_templates,
            github_org=gh[0] if gh else None,
            github_repo=gh[1] if gh else None,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
