# VeraProse

[![CI](https://github.com/Uthmans-7/veraprose/actions/workflows/ci.yml/badge.svg)](https://github.com/Uthmans-7/veraprose/actions/workflows/ci.yml)

> Improve writing, protect meaning, and keep the author in control.

VeraProse is an MIT-licensed Python toolkit and local writing studio. Audit a draft, edit offline with Local Clean, or compare your own rewrite with the original. The optional model providers receive the text you send them. Review suggestions before using them.

The **Style pattern score** summarizes local writing patterns on a 0–100 scale. It does not predict Turnitin or any other AI detector. The JSON fields `overall_risk_score`, `risk_band` and per-window `risk_score` retain their existing names.

Read the [Fact Guard limits](FACT_GUARD.md) and [VeraBench comparisons](verabench/README.md).

## What this can and cannot do

Fact Guard catches changes to recognized numbers, dates and citations. It highlights wording changes sentence by sentence, but it cannot yet tell a safe rewording from a harmful one. Compare each suggestion with the original before accepting it.

Only a clear decision sets `passed` to true. The `anchor_match_score` measures how many source anchors still match. It can be 100% even when the meaning changes.

## Quick Start

```bash
git clone https://github.com/Uthmans-7/veraprose.git
cd veraprose
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Optional extras:
# pip install -e ".[docs]"   # .docx and .pdf document support
# pip install -e ".[ml]"     # Local Binoculars + Fast-DetectGPT neural scoring
```

### 1. Audit any draft locally (`.txt`, `.md`, `.tex`, `.docx`, `.pdf`)
```bash
veraprose audit --file draft.md
veraprose audit --file draft.md --deep      # Adds local Binoculars + Fast-DetectGPT if [ml] installed
veraprose clean-watermarks --file draft.md  # Strips hidden zero-width & homoglyph watermarks
```

### 2. Compare the source with an edited draft
```bash
printf '%s\n' 'Lea hired Ivan in 2018.' > example-edit.txt
veraprose facts --text 'Ivan hired Lea in 2018.' --verify example-edit.txt --json
python -m verabench
```

The example matches the year but reports a possible role reversal. Check the decision and issues even when all anchors match.

### 3. Build your personal voice profile
```bash
veraprose voice create my-style sample1.txt sample2.txt
veraprose voice list
```

### 4. Rewrite with Ollama (local), BYOK cloud models, or offline `local-clean`
```bash
# Offline pattern cleanup with markup protection enabled by default
veraprose rewrite --file paper.tex --provider local-clean

# Local Ollama model with personal voice + Fact Guard repair
veraprose rewrite --file draft.md --provider ollama --model gemma3:4b --voice my-style --mode structural

# BYOK cloud provider (Gemini / OpenAI / Anthropic / Groq / OpenRouter)
export GEMINI_API_KEY="your-key"
veraprose rewrite --file draft.md --provider gemini --mode academic --voice my-style
```

### 5. Launch the Local Web Studio (or Docker Compose)

Open http://127.0.0.1:8000 after starting the server. Paste text, keep Local Clean selected and click Audit Locally or Naturalize + Verify Facts. Studio currently accepts pasted text. The optional CLI document loaders extract text only.

By default the HTTP Host header must name localhost or 127.0.0.1 on any valid port. For Docker or LAN access, set `VERAPROSE_ALLOWED_HOSTS=studio.lan,192.168.1.8` in the server environment, including inside the container. Use exact comma-separated DNS names or IPv4 addresses without schemes, ports or wildcards. This extends the loopback list. It does not change the bind address or CORS configuration. Host checks do not authenticate clients. Restrict network access and avoid exposing a server with provider credentials to untrusted clients.

```bash
veraprose serve --port 8000

# Or via Docker (with optional Ollama sidecar):
docker compose up --build
docker compose --profile ollama up --build
```

---

## Agent Integrations (MCP Server & Agent Skill)

### MCP Server (`veraprose-mcp`) for Claude Code, Cursor, Codex & Windsurf
Add VeraProse to your MCP config (`claude_desktop_config.json`, `.cursor/mcp.json`, etc.):

```json
{
  "mcpServers": {
    "veraprose": {
      "command": "veraprose-mcp"
    }
  }
}
```
Exposes 5 tools natively: `audit_prose`, `extract_facts`, `verify_facts`, `build_voice_profile`, and `naturalize_prose`.

### Agent Skill (`SKILL.md`)
Install directly into Agent Skills-compatible coding agents:
```bash
npx skills add Uthmans-7/veraprose
```

---

## Public demo

The [`demo`](demo) folder holds a small public page that rewrites a text with Groq, shows every change, and lets the reader keep or undo each one. Changed facts and likely meaning changes start as the original. It can also compare two texts you already have. Rewrites are limited to 2,000 characters and comparisons to 5,000. Visitors can't enter API keys or custom URLs, and nothing is stored. It is separate from the local Studio, which should stay on your own machine.

Set `GROQ_API_KEY` in the host's environment settings to switch rewriting on. Without it, the saved example and the comparison still work. The daily limit in `demo/api/index.py` is counted per server instance, so it is only approximate. Add a rate limit at the host before sharing a page with rewriting switched on.

To deploy it on Vercel, import this repository, set the root directory to `demo` and leave the framework preset as "Other". `demo/requirements.txt` pins the VeraProse commit it runs, so update that commit when Core changes.

## Roadmap

See the [roadmap](ROADMAP.md) for planned work.

## License

MIT — see [LICENSE](./LICENSE).
