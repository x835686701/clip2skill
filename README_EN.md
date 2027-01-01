<div align="center">

# Clip2Skill (技炼)

**Distill short-video know-how into an AI-ready skill knowledge base.**

Douyin share text / local audio & video / transcripts → free local ASR (whisper.cpp) → LLM Skill Card distillation → Markdown library → MCP / HTTP / CLI for any AI agent.

[![CI](https://github.com/x835686701/clip2skill/actions/workflows/ci.yml/badge.svg)](https://github.com/x835686701/clip2skill/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/x835686701/clip2skill)](https://github.com/x835686701/clip2skill/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[简体中文](README.md) | **English**

[Download EXE](https://github.com/x835686701/clip2skill/releases) · [Usage Guide](docs/usage.md) · [MCP Integration](docs/mcp-integration.md) · [Contributing](CONTRIBUTING.md)

</div>

## What it does

Clip2Skill bridges the gap between valuable short-video tutorials sitting in your favorites and the AI coding assistants that could use them:

1. Paste one or more Douyin **share texts/links** (copied via Share → Copy Link in the Douyin app), import **local audio/video files**, or paste **existing transcripts**.
2. Extracts metadata and no-watermark MP4 URLs from Douyin's public mobile share pages (no cookies or browser automation required).
3. Transcribes speech offline for free via bundled **whisper.cpp** (`b5907`, SHA256-verified download at build time) — or switch to a cloud OpenAI-compatible transcription endpoint.
4. Uses any **OpenAI-compatible LLM** (DeepSeek, Volcano Ark/Doubao, Qwen, OpenAI, etc.) to distill content into a structured **Skill Card** (scenarios, principles, steps, code/prompt templates, pitfalls, checklist) and saves it as clean UTF-8 Markdown with YAML frontmatter, deduplicated by source.
5. Exposes the library to any AI client via **MCP Streamable HTTP**, **MCP stdio** (either standalone `kb_mcp_stdio.py` or directly via `Clip2Skill.exe --mcp-stdio` with zero Python dependency on the client machine), **HTTP REST**, or a **CLI + prompt rule**.

### Cost transparency

- The app itself and local offline transcription are **free and MIT-licensed**.
- LLM summarization requires an API key from your chosen provider and incurs token usage fees charged by that provider (typically fractions of a cent to a few cents per video for budget models).

## Quick start (Windows)

1. Download `Clip2Skill-windows-x64-x.y.z.zip` from [Releases](https://github.com/x835686701/clip2skill/releases) and unzip it.
2. Run `Clip2Skill.exe` (Windows SmartScreen may prompt for unsigned community builds — click "More info" → "Run anyway", or build it yourself).
3. Install `ffmpeg` and add it to `PATH` if you use local offline transcription.
4. Open **设置 (Settings)**, select an LLM preset, enter your API key (or set environment variables such as `DEEPSEEK_API_KEY`), test the connection, and save.
5. Open **一键生成 (Generate)**, paste Douyin share text, and click the one-click button.

Default knowledge base path: `D:\AI-Knowledge` (if drive D exists, otherwise `~/Documents/AI-Knowledge`). The library is plain Markdown under `skills/<category>/` — fully compatible with Git, Obsidian, and manual editing.

## Integrate with your AI client

**MCP HTTP** (while the desktop app is running):
```json
{ "mcpServers": { "clip2skill": { "type": "http", "url": "http://127.0.0.1:8765/mcp" } } }
```

**MCP stdio** (works without the GUI running, no Python needed when using the packaged EXE):
```json
{
  "mcpServers": {
    "clip2skill": {
      "command": "C:/Tools/Clip2Skill/Clip2Skill.exe",
      "args": ["--mcp-stdio", "--kb-root", "D:/AI-Knowledge"]
    }
  }
}
```

MCP tools exposed: `search_skills`, `get_skill`, `list_categories`. See [docs/mcp-integration.md](docs/mcp-integration.md) for REST endpoints and client examples.

## Build from source

Requires Python 3.10–3.12 from python.org (with Tcl/Tk for the GUI):

```bash
pip install -r requirements-dev.txt
python -m pytest            # pure offline unit tests
python src/main.py          # launch GUI from source
python scripts/build.py     # build dist/Clip2Skill.exe (fetches & verifies whisper.cpp b5907)
# Slow GitHub download from your network? Pre-download official whisper-bin-x64.zip:
python scripts/build.py --local-zip "/path/to/whisper-bin-x64.zip"
```

Tagging `vX.Y.Z` (matching `APP_VERSION` in `src/config.py`) triggers GitHub Actions to test, build, smoke-test the EXE, and publish a GitHub Release with checksums.

## Privacy & legal notes

- Local HTTP/MCP services bind only to `127.0.0.1` and reject non-local `Origin` headers.
- API keys stay on your machine (`%APPDATA%\DouyinSkillKB\config.json` or environment variables).
- Content extracted from Douyin belongs to its original creators. Use this tool for personal study, respect platform terms of service, and do not perform bulk scraping. Clip2Skill is an independent open-source project and is not affiliated with ByteDance/Douyin.

## License

[MIT](LICENSE) · Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) (whisper.cpp MIT, Whisper weights MIT).
