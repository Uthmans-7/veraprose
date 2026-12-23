# VeraProse

> **Open-source, local-first AI writing auditor, personal voice matcher, and fact-locked prose naturalizer.**

Most AI humanizers force a bad trade-off: aggressive tools mangle grammar and silently corrupt numbers/citations, while conservative rewriters leave intact the exact AI syntactic skeletons flagged by modern detectors.

**VeraProse** solves this with a transparent, privacy-first **3-pass pipeline**:
1. **Local Multi-Signal Auditor** — Sliding-window paragraph risk scoring, burstiness (sentence-length CV), Flesch readability, 12+ categories of AI writing tells with character spans, and **content-masked syntactic-skeleton similarity**.
2. **Personal Voice Profiler** — Extracts your actual writing cadence (sentence length variance, formality, contraction rate, punctuation habits) from 1–5 samples of your own writing so prose sounds like *you*, not generic "humanizer-ese."
3. **Atomic Fact, Citation & Qualifier Guard** — Deterministically locks numbers, percentages, currencies, dates, academic citations (`[1]`, `(Smith et al., 2024)`), quotes, URLs, and epistemic hedges (*"estimated"*, *"suggests"*, *"may"*), automatically triggering a bounded repair pass if any anchor is dropped or overstated.

---

## Quick Start

```bash
git clone https://github.com/Uthmans-7/veraprose.git
cd veraprose
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 1. Audit any draft locally (100% offline, zero API keys)
```bash
veraprose audit --file draft.md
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

### 4. Rewrite with Ollama (local) or BYOK cloud models
```bash
# 100% offline deterministic cleanup (no LLM required)
veraprose rewrite --file draft.md --provider local-clean

# Local Ollama model with personal voice + Fact Guard repair
veraprose rewrite --file draft.md --provider ollama --model gemma3:4b --voice my-style --mode structural

# BYOK cloud provider (Gemini / OpenAI / Anthropic / Groq / OpenRouter)
export GEMINI_API_KEY="your-key"
veraprose rewrite --file draft.md --provider gemini --mode academic --voice my-style
```

### 5. Launch the Local Web Studio
```bash
veraprose serve --port 8000
```
Then open `http://127.0.0.1:8000` for the side-by-side editor, AI-tell heatmap, Fact Guard chips, and Voice Matcher.

---

## Python Library API

```python
from veraprose import RewriteRequest, audit_text, build_voice_profile, run_pipeline

report = audit_text("In today's fast-paced world, it is important to note...")
print(report.overall_risk_score, report.risk_band)

voice = build_voice_profile("dev-blog", ["Short sentences work. We cut latency from 14 ms to 9 ms."])
result = run_pipeline(
    RewriteRequest(
        text="Furthermore, this solution utilizes caching to optimize latency by an estimated 35%.",
        provider="ollama",
        model="gemma3:4b",
        mode="balanced",
        voice_profile=voice,
    )
)
print(result.rewritten)
print("Fact Fidelity:", result.fact_audit.fidelity_score)
```

---

## Roadmap

See [ROADMAP.md](./ROADMAP.md) for the full 4-phase plan covering:
- **Phase 1 (Done / v0.1.0):** Core local stylometry auditor, Atomic Fact Guard, Voice Profiler, Multi-Pass Pipeline, CLI, FastAPI + Web Studio.
- **Phase 2 (v0.2.x):** Local zero-shot neural detectors (Binoculars, Fast-DetectGPT, KGW Watermark), LaTeX/DOCX/PDF support, MCP server & Agent Skill.
- **Phase 3 (v0.3.x):** Open `VeraBench` benchmark suite & multilingual expansion.
- **Phase 4 (v1.0.0):** Open-weight reverse-synthetic SFT + GRPO fine-tuned local GGUF model (4B–8B, Q6_K/Q8_0).

## License

MIT — see [LICENSE](./LICENSE).
