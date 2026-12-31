# VeraProse

[![CI](https://github.com/Uthmans-7/veraprose/actions/workflows/ci.yml/badge.svg)](https://github.com/Uthmans-7/veraprose/actions/workflows/ci.yml)

> **Open-source, local-first AI writing auditor, personal voice matcher, markup shield, MCP server, and fact-locked prose naturalizer.**

Most AI humanizers force a bad trade-off: aggressive tools mangle grammar and silently corrupt numbers/citations, while conservative rewriters leave intact the exact AI syntactic skeletons flagged by modern detectors.

**VeraProse** solves this with a transparent, privacy-first **3-pass pipeline**:
1. **Local Multi-Signal Auditor & Watermark Forensics** — Sliding-window paragraph risk scoring, burstiness (sentence-length CV), Flesch readability, 12+ categories of AI writing tells, **content-masked syntactic-skeleton similarity**, zero-dependency invisible Unicode/homoglyph watermark detection & cleaning, and optional zero-shot **Binoculars + Fast-DetectGPT** neural scoring (`veraprose[ml]`).
2. **Markup-Safe Shield** — Locks YAML frontmatter, Markdown fenced/inline code, tables, link URLs, LaTeX math (`$...$`, `$$...$$`, environments), and LaTeX commands (`\cite{}`, `\ref{}`, `\label{}`) behind sentinel tokens and restores them byte-for-byte.
3. **Personal Voice Profiler + Atomic Fact Guard** — Matches your own writing cadence from 1–5 samples while deterministically locking numbers, percentages, currencies, dates, citations (`[1]`, `(Smith et al., 2024)`, `Smith et al. (2024)`), quotes, URLs, and epistemic hedges (*"estimated"*, *"suggests"*, *"may"*), triggering an automatic bounded repair pass if any anchor is dropped.

---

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

### 2. Extract & verify atomic factual anchors
```bash
veraprose facts --file draft.md
veraprose facts --file draft.md --verify rewritten.md
```

### 3. Build your personal voice profile
```bash
veraprose voice create my-style sample1.txt sample2.txt
veraprose voice list
```

### 4. Rewrite with Ollama (local), BYOK cloud models, or offline `local-clean`
```bash
# 100% offline deterministic cleanup (no LLM required, preserves Markdown/LaTeX automatically)
veraprose rewrite --file paper.tex --provider local-clean

# Local Ollama model with personal voice + Fact Guard repair
veraprose rewrite --file draft.md --provider ollama --model gemma3:4b --voice my-style --mode structural

# BYOK cloud provider (Gemini / OpenAI / Anthropic / Groq / OpenRouter)
export GEMINI_API_KEY="your-key"
veraprose rewrite --file draft.md --provider gemini --mode academic --voice my-style
```

### 5. Launch the Local Web Studio (or Docker Compose)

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

## Roadmap

See [ROADMAP.md](./ROADMAP.md) for the full 4-phase plan:
- **Phase 1 (Done / v0.1.0):** Core local stylometry auditor, Atomic Fact Guard, Voice Profiler, Multi-Pass Pipeline, CLI, FastAPI + Web Studio.
- **Phase 2 (Done / v0.2.0):** Markup-safe Markdown/LaTeX shield, `.docx`/`.pdf` loaders, watermark forensics & optional Binoculars/Fast-DetectGPT neural scoring, stdio MCP server (`veraprose-mcp`), `SKILL.md`, Docker Compose, and GitHub Actions CI.
- **Phase 3 (Next / v0.3.x):** Open `VeraBench` benchmark suite & multilingual expansion.
- **Phase 4 (v1.0.0):** Open-weight reverse-synthetic SFT + GRPO fine-tuned local GGUF model (4B–8B, Q6_K/Q8_0).

## License

MIT — see [LICENSE](./LICENSE).
