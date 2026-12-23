# VeraProse Roadmap

> **Mission:** Build the open-source gold standard for **fact-locked, voice-matched, structure-first prose naturalization** paired with a **transparent local multi-signal writing auditor** — 100% privacy-respecting (Ollama / local models + BYOK), zero subscriptions, zero word-salad synonym tricks.

---

## Why VeraProse Exists (Core R&D Thesis)

Existing AI humanizers fail for three measurable reasons:
1. **The Bypass vs. Meaning Trade-Off:** Aggressive commercial tools achieve higher detector bypass rates by warping facts, inflating length, or destroying grammar. Conservative tools preserve meaning but leave intact the exact AI syntactic skeletons flagged by Turnitin (`AIW-2` / `AIR-1` / Bypasser layer) and Pangram 4.
2. **Bypasser Fingerprints:** Rule-based word spinners and generic one-shot LLM paraphrasers share predictable statistical artifacts that modern detectors now train specifically to catch.
3. **Silent Fact & Qualifier Drift:** Rewriters frequently drop citations, alter numbers, or strengthen hedged statements (*"an estimated 4.2%"* → *"4.2%"*, *"suggests"* → *"proves"*).

VeraProse addresses all three through **structure-first rewriting + personal voice profiling + deterministic atomic fact verification + local multi-signal auditing**.

---

## Phase 1 — Core Engine, CLI & Local Web Studio (v0.1.x — In Progress)

**Goal:** Ship an immediately usable, zero-lock-in Python library, CLI, REST API, and local Web Studio that works offline (heuristic audit + local Ollama) and with BYOK frontier providers.

- [x] **Repository & Packaging Foundation**
  - Clean `src/` layout, MIT license, `pyproject.toml`, `veraprose` CLI entrypoint, automated `pytest` suite.
- [x] **Local Multi-Signal Stylometry & AI-Pattern Auditor (`analyzer.py`)**
  - Sliding-window paragraph risk scoring (inspired by Turnitin's overlapping window analysis).
  - Burstiness (sentence-length standard deviation & coefficient of variation), lexical diversity, readability (Flesch Reading Ease / FK Grade), passive-voice ratio, em-dash density, repetitive sentence-opener detection.
  - 20+ structural & lexical AI-tell pattern detectors (Not-X-but-Y framing, forced triads, stock transitions, inflated significance, shallow `-ing` clauses, chatbot residue, borrowed authority, etc.) with exact character spans for UI highlighting.
  - **Content-Masked Syntactic-Skeleton Similarity** — measures whether a rewrite actually changed clause architecture or merely swapped nouns/adjectives.
- [x] **Atomic Fact, Number, Citation & Qualifier Guard (`fact_guard.py`)**
  - Deterministic extraction of numbers, percentages, currencies, dates/years, academic citations (`[1]`, `(Smith, 2024)`), quoted strings, URLs, and epistemic qualifiers (*"estimated"*, *"approximately"*, *"suggests"*, *"may"*).
  - Post-rewrite verification generating a **Fact Fidelity Score (0–100)** with explicit lists of preserved, dropped, and altered claims plus qualifier-strengthening warnings.
- [x] **Personal Voice Profiler (`voice.py`)**
  - Extract a reusable stylometric voice profile from 1–5 samples of the user's own writing (sentence cadence, contraction rate, formality, punctuation habits, signature phrasing) stored locally as JSON.
  - Inject the voice fingerprint into rewrites so prose matches the *author*, not generic "humanizer style."
- [x] **Multi-Pass Structure-First Pipeline (`pipeline.py` & `providers.py`)**
  - Pluggable providers: **Ollama (local)**, OpenAI, Anthropic, Google Gemini, Groq, OpenRouter, custom OpenAI-compatible endpoints, plus a zero-API `local-clean` offline pass for deterministic cleanup.
  - **3-Pass Execution:** Audit & Fact Extraction → Structure-First Outline/Voice Rewrite → Fact Guard + Syntactic Skeleton Check + Bounded Auto-Repair Pass.
- [x] **CLI (`veraprose`) + FastAPI Server + Bundled Web Studio (`web/index.html`)**
  - `veraprose audit`, `veraprose facts`, `veraprose voice`, `veraprose rewrite`, `veraprose serve`.
  - Local Web Studio with side-by-side diff, highlighted AI-tell heatmap, Fact Guard badges, Voice Profile builder, and provider settings.

---

## Phase 2 — Local Neural Detection Signals & Agent Integrations (v0.2.0 — Completed)

**Goal:** Upgrade the local auditor with watermark forensics & optional zero-shot neural LM scoring, add Markdown/LaTeX/DOCX/PDF format safety, and plug VeraProse directly into developer/writer agent workflows.

- [x] **Optional Local Zero-Shot Neural Detectors & Watermark Forensics (`neural_detector.py`, `veraprose[ml]`)**
  - Zero-dependency invisible Unicode watermark & mixed-script homoglyph detector + cleaner (`veraprose clean-watermarks`, `/api/watermarks`), plus KGW bigram green-list baseline.
  - Optional zero-shot **Binoculars** (base/instruct cross-perplexity ratio) + **Fast-DetectGPT** (conditional probability curvature) via `veraprose audit --deep` when `veraprose[ml]` is installed.
- [x] **Document Format & Markup-Safe Shielding (`markup.py`, `documents.py`)**
  - Byte-for-byte locking of YAML frontmatter, Markdown fenced/inline code, tables, link URLs, LaTeX math (`$...$`, `$$...$$`, environments), and LaTeX citations (`\cite{}`, `\ref{}`, `\label{}`).
  - Native `.txt`, `.md`, `.tex` support plus optional `.docx` and `.pdf` via `veraprose[docs]`.
- [x] **Agent Ecosystem Distribution (`mcp_server.py`, `SKILL.md`)**
  - Zero-dependency stdio **MCP Server (`veraprose-mcp` / `veraprose mcp`)** exposing `audit_prose`, `extract_facts`, `verify_facts`, `build_voice_profile`, and `naturalize_prose` for Claude Code, Cursor, Codex, and Windsurf.
  - Standalone `SKILL.md` + `skills/veraprose/SKILL.md` for Agent Skills marketplaces.
- [x] **Docker, Self-Hosting & GitHub Actions CI**
  - Production `Dockerfile`, `docker-compose.yml` (with optional `--profile ollama` sidecar), and `.github/workflows/ci.yml` testing Python 3.10–3.12.

---

## Phase 3 — Open Benchmark Harness & Community Evaluations (v0.3.x — Weeks 5–6)

**Goal:** Replace marketing hype with reproducible, open-source numbers.

- [ ] **VeraBench Evaluation Suite (`benchmarks/`)**
  - Curated public-domain + academic + technical + blog evaluation set (200+ passages).
  - Automated multi-axis scoring:
    1. **Atomic Fact Fidelity** (number/date/citation/qualifier survival rate)
    2. **Semantic Similarity** (embedding cosine / BERTScore)
    3. **Syntactic Skeleton Novelty** (content-masked function-word dissimilarity)
    4. **Readability & Grammar** (LanguageTool / fluency checks)
    5. **Local Multi-Detector Naturalness** (Stylometry + Binoculars + Fast-DetectGPT)
- [ ] **CI Regression Gate**
  - Every PR runs benchmark smoke tests so prompt/model tweaks never silently regress factual fidelity.
- [ ] **Multilingual Support**
  - Extend stylometric dictionaries, citation parsers, and voice profilers beyond English (Spanish, French, German, Arabic, Urdu, Chinese).

---

## Phase 4 — Open-Weight Fine-Tuned Model & Training Recipe (v1.0.0 — Month 2+)

**Goal:** Build a true open-source ML moat — a small, fast, locally runnable model trained *without* overfitting to any single AI detector.

- [ ] **Reverse-Synthetic Public-Domain Dataset Pipeline**
  - Pair untouched high-quality human prose (academic open-access papers, technical docs, essays, books) with reverse-generated AI drafts (so training direction is always `AI draft → untouched human prose`).
  - Enforce strict acceptance gates (low syntactic reuse + 100% atomic fact parity).
- [ ] **SFT + DPO + GRPO Reinforcement Learning Recipe**
  - Fine-tune a compact Apache-2.0 base model (4B–8B, e.g., Qwen3 / Gemma family) with a 3-part reward:
    1. **Atomic Fact & Qualifier Fidelity** (span-level penalty on dropped/flipped claims)
    2. **Register & Voice Preservation** (prevents collapsing to one monotonous style)
    3. **Content-Masked Syntactic Skeleton Non-Reuse** (forces true structural rewriting)
  - Never train directly against a commercial detector classifier (prevents brittle decision-boundary overfitting).
- [ ] **High-Fidelity GGUF Releases (`Q6_K`, `Q8_0`, `bf16`)**
  - Publish weights, dataset, eval scripts, and Ollama `Modelfile` to Hugging Face (avoiding `<6-bit` quants where factual fidelity degrades).
- [ ] **One-Click Local Desktop / Web Distribution**
  - `veraprose model pull veraprose-4b-q6` for instant offline, zero-API-cost rewriting.

---

## Non-Goals & Responsible Use Principles

- **No fake "100% Turnitin bypass" guarantees:** Detectors evolve constantly and academic integrity belongs to the author. VeraProse is built for **natural voice editing, eliminating robotic AI prose, reducing false-positive linguistic tells, and guaranteeing factual integrity**.
- **No silent text mangling:** Every edit is inspectable via before/after diff, highlighted tell spans, and an explicit Fact Guard report.
- **Privacy by default:** Text never leaves the user's machine unless they explicitly configure a BYOK cloud provider.
