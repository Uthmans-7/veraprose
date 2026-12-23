---
name: veraprose
description: Fact-locked, voice-matched, structure-first prose naturalization and local AI-tell auditing. Use when editing AI-generated drafts, removing robotic LLM phrasing, matching an author's writing style, or verifying that numbers, citations, quotes, and hedged claims survived an edit intact.
---

# VeraProse Writing Naturalizer & Fact-Lock Skill

Use this workflow whenever a user asks to humanize, naturalize, de-AI, polish, or match their personal voice on English prose (including Markdown and LaTeX documents).

## Core Principles

1. **Fact-Lock First:** Never drop, alter, round, or invent numbers, percentages, currencies, dates, proper names, URLs, quotes, or academic citations (`[1]`, `(Smith et al., 2024)`, `\cite{...}`).
2. **Preserve Epistemic Hedges:** Never strengthen hedged statements (keep `"an estimated 4.2%"`, `"suggests"`, `"may"`, `"approximately"` — never turn them into `"4.2%"` or `"proves"`).
3. **Structure-First, Never Synonym-Swapping:** Do NOT swap nouns/adjectives while leaving the same sentence skeleton intact, and NEVER inject awkward thesaurus words or fake typos. Rebuild clause order, vary sentence lengths naturally, and connect ideas by logic rather than stock transitions.
4. **Markup-Safe:** Leave code blocks, inline code, YAML frontmatter, Markdown tables, link URLs, LaTeX math (`$...$`, `$$...$$`), and LaTeX commands (`\cite{}`, `\ref{}`, `\label{}`) completely untouched.

## 3-Pass Editing Protocol

### Pass 1 — Audit & Fact Manifest
Identify all robotic patterns in the draft:
- **Staged framing:** `"It's not just X — it's Y"`, `"In today's fast-paced digital world"`, `"Here's what you need to know"`, chatbot filler (`"Great question!"`, `"I hope this helps!"`).
- **Stock transitions:** `"Furthermore,"`, `"Moreover,"`, `"Additionally,"`, `"In conclusion,"`, `"It is important to note that"`.
- **LLM lexicon & inflation:** `"delve"`, `"tapestry"`, `"testament to"`, `"beacon"`, `"pivotal"`, `"intricate"`, `"seamless"`, `"utilizes"`, `"plays a crucial role in"`.
- **Rhythm tells:** Uniform sentence lengths (low burstiness), repeated sentence openers, heavy em-dash chains, trailing participial commentary (`", underscoring strong execution..."`).

List every hard factual anchor (numbers, dates, citations, quotes, URLs) and every epistemic hedge before rewriting. If `veraprose` CLI or `veraprose-mcp` is available, run `audit_prose` and `extract_facts` first.

### Pass 2 — Voice-Matched Structural Rewrite
- If the user provided a **writing sample**, match its sentence-length cadence, formality level, contraction frequency, and punctuation habits (copy style only — never copy facts from the sample).
- Restructure monotonous paragraphs so consecutive sentences vary naturally in length and opening structure.
- Keep total word count within ±15% of the original (no fluff padding).

### Pass 3 — Atomic Fact & Skeleton Verification
Compare the rewrite against the original draft:
- Confirm 100% of numbers, percentages, currencies, dates, citations, quotes, URLs, and markup blocks survived verbatim.
- Confirm hedged claims were not overstated.
- If `veraprose` CLI or `veraprose-mcp` is installed, run `verify_facts` (or `veraprose facts --file original.md --verify rewritten.md`) and repair any flagged drift before returning the final prose.
