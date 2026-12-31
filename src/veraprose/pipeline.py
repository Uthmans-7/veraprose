"""Rewrite prose in multiple passes and report potential factual changes for review."""

from __future__ import annotations

from collections.abc import Callable

from veraprose.analyzer import audit_text, compare_syntactic_skeleton
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.markup import ShieldedDocument, restore_markup, shield_markup
from veraprose.models import (
    AuditReport,
    FactManifest,
    RewriteMode,
    RewriteRequest,
    RewriteResult,
    VoiceProfile,
)
from veraprose.neural_detector import strip_invisible_watermarks
from veraprose.providers import (
    call_llm,
    resolve_model,
    run_local_clean,
    strip_stock_transitions,
)
from veraprose.voice import build_voice_profile

MODE_INSTRUCTIONS: dict[RewriteMode, str] = {
    "balanced": (
        "Edit the prose so it reads clearly, naturally and directly, like a skilled "
        "human writer. Fix the flagged patterns and stiff phrasing; vary rhythm only "
        "where it helps. Leave sentences that already read well unchanged. Keep total "
        "length within ±15% of the source."
    ),
    "structural": (
        "Perform a deep structure-first rewrite: reorganize how points flow within paragraphs, merge overly choppy clauses, "
        "split monotonous sentences, and rebuild sentence openings from scratch while preserving every single fact."
    ),
    "academic": (
        "Maintain an objective, scholarly tone appropriate for peer-reviewed or university writing. "
        "Eliminate AI clichés, inflated phrasing, and formulaic transitions, while keeping terminology, citations, and hedged claims exact."
    ),
    "casual": (
        "Use natural, conversational, everyday prose with clear rhythm and contractions where appropriate. "
        "Cut stiff corporate or essay-like phrasing without dropping factual precision."
    ),
    "minimal": (
        "Make targeted, surgical copyedits only to the flagged robotic phrases, transitions, and stiff constructions. "
        "Leave already-natural sentences untouched."
    ),
}

_SYSTEM_RULES = [
    (
        'You are VeraProse, an expert human editor specializing in natural prose, '
        'personal voice matching, and strict factual fidelity.'
    ),
    '',
    'Non-negotiable rules:',
    (
        '1. NEVER drop, alter, round, or invent numbers, percentages, currencies, '
        'dates, proper names, URLs, quotes, or academic citations.'
    ),
    (
        '2. Add no new details. Do not add time frames ("during the year", "annually"),'
        ' directions ("forward", "earlier"), scope words ("overall", "all", "every"), '
        'causes, results or examples that the source does not state.'
    ),
    (
        '3. Keep the exact force of key words. "must" and "required" stay obligations '
        '(never "generally" or "usually"). Change verbs such as "added" or "removed" '
        'stay change verbs (never "now includes"). "only" keeps its restriction, and '
        '"not", "no" and "never" keep their negation. "Not only ... but also" may '
        'become "and".'
    ),
    (
        '4. NEVER strengthen epistemic qualifiers: keep hedged claims hedged (e.g., do '
        'not change "an estimated 4.2%" to "4.2%" or "suggests" to "proves").'
    ),
    (
        '5. NEVER alter, drop, or translate placeholder tokens like [[VP_LOCK_0]], '
        '[[VP_LOCK_1]] — preserve them verbatim in their exact logical positions.'
    ),
    (
        '6. Leave a sentence unchanged when it has no flagged pattern and already reads'
        ' clearly. Do not rewrite for the sake of change.'
    ),
    (
        "7. Keep the author's voice: the same person (I, we, they), tense, register and"
        ' terminology. Do not turn a report into marketing copy or add enthusiasm.'
    ),
    (
        '8. Cut stock transitions ("Furthermore,", "Moreover,", "Additionally,", "In '
        'addition,", "Consequently,") and AI clichés ("delve", "tapestry", "it\'s not '
        'just X, it\'s Y", "In today\'s fast-paced world", trailing "-ing" commentary). '
        'Join or split sentences only where it reads better.'
    ),
    (
        '9. NEVER use awkward thesaurus synonyms, broken grammar, or filler padding to '
        'disguise text.'
    ),
    (
        '10. Output ONLY the rewritten prose — no preamble, no explanations, no '
        'markdown fences.'
    ),
]
SYSTEM_PROMPT = "\n".join(_SYSTEM_RULES)


def _build_rewrite_prompt(
    text: str,
    mode: RewriteMode,
    audit: AuditReport,
    manifest: FactManifest,
    voice: VoiceProfile | None,
    locked_tokens: list[str],
) -> str:
    sections: list[str] = [f"### Editing Mode: {mode}\n{MODE_INSTRUCTIONS[mode]}"]

    if locked_tokens:
        sections.append(
            "### Protected Markup Placeholders (Keep Verbatim)\n"
            + ", ".join(locked_tokens)
        )

    if voice:
        excerpts_block = "\n".join(f'- "{ex}"' for ex in voice.sample_excerpts)
        sections.append(
            f"### Target Author Voice ({voice.name})\n"
            f"{voice.style_directive}\n"
            f"Reference excerpts written by this author (match style/cadence only, never copy facts from them):\n{excerpts_block}"
        )

    if audit.flagged_spans:
        top_flags = audit.flagged_spans[:10]
        flag_lines = [
            f'- "{sp.text}" ({sp.rule_id}): {sp.suggestion}' for sp in top_flags
        ]
        sections.append(
            "### Specific Robotic Patterns Detected (Fix These)\n" + "\n".join(flag_lines)
        )

    hard_facts = [it for it in manifest.items if it.kind != "qualifier"]
    qualifiers = [it for it in manifest.items if it.kind == "qualifier"]
    if hard_facts or qualifiers:
        fact_lines = [f"- [{it.kind}] {it.value}" for it in hard_facts[:30]]
        if qualifiers:
            q_list = ", ".join(q.value for q in qualifiers[:12])
            fact_lines.append(f"- [preserve epistemic hedges] {q_list}")
        sections.append(
            "### Fact Lock Manifest (MUST Remain Accurate)\n" + "\n".join(fact_lines)
        )

    sections.append(f"### Source Draft\n{text}")
    return "\n\n".join(sections)


def _build_repair_prompt(
    original: str,
    candidate: str,
    missing_facts: list[str],
    missing_locks: list[str],
    review_notes: list[str],
    skeleton_too_close: bool,
) -> str:
    issues_lines: list[str] = []
    if missing_locks:
        issues_lines.append(
            "Missing protected markup placeholder(s) that MUST be restored verbatim: "
            + ", ".join(missing_locks)
        )
    if missing_facts:
        issues_lines.append(
            "Missing or altered factual anchors that MUST be restored accurately: "
            + ", ".join(missing_facts)
        )
    if review_notes:
        issues_lines.extend(review_notes)
    if skeleton_too_close:
        issues_lines.append(
            "The sentence architecture is still too close to the original AI draft; restructure sentence openings and clause order more naturally."
        )

    issues_lines.append(
        "Do not open sentences with stock transitions such as Furthermore, "
        "Moreover, Additionally or Consequently, and add no new details."
    )
    return (
        "Revise the candidate draft below to fix ONLY the verification issues listed, "
        "keeping the prose natural and returning ONLY the revised text.\n\n"
        "### Verification Issues to Fix\n- "
        + "\n- ".join(issues_lines)
        + f"\n\n### Original Source (ground truth for facts and placeholders)\n{original}"
        + f"\n\n### Candidate Rewrite to Repair\n{candidate}"
    )


LLMCallable = Callable[..., tuple[str, str]]


def run_pipeline(
    request: RewriteRequest,
    llm_fn: LLMCallable | None = None,
) -> RewriteResult:
    """Execute the 3-pass VeraProse pipeline (Audit -> Markup Shield & Rewrite -> Fact Guard/Repair)."""
    # Pass 1: Local audit + optional watermark cleaning + optional markup shielding
    audit_before = audit_text(request.text)
    shielded: ShieldedDocument | None = (
        shield_markup(request.text) if request.preserve_markup else None
    )
    exposed = shielded.masked_text if shielded else request.text
    prose_input = strip_invisible_watermarks(exposed) if request.clean_watermarks else exposed
    manifest = extract_facts(prose_input)

    voice = request.voice_profile
    if voice is None and request.voice_samples:
        voice = build_voice_profile("inline-voice", request.voice_samples)

    warnings: list[str] = []
    repair_passes = 0

    if prose_input != exposed:
        warnings.append("Normalized Unicode in unprotected prose. Review the edited text.")

    # Pass 2: Rewriting
    if request.provider == "local-clean":
        resolved_model = resolve_model(request.provider, request.model)
        rewritten_masked = run_local_clean(prose_input)
        warnings.append(
            "Used 'local-clean' offline mode (safe pattern cleanup only). "
            "Connect Ollama or a BYOK model for full structural & voice-matched rewriting."
        )
    else:
        invoke = llm_fn or call_llm
        prompt = _build_rewrite_prompt(
            text=prose_input,
            mode=request.mode,
            audit=audit_text(prose_input, include_watermarks=False),
            manifest=manifest,
            voice=voice,
            locked_tokens=list(shielded.tokens.keys()) if shielded else [],
        )
        rewritten_masked, resolved_model = invoke(
            provider=request.provider,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=prompt,
            model=request.model,
            api_key=request.api_key,
            base_url=request.base_url,
            temperature=request.temperature,
        )
        rewritten_masked = strip_stock_transitions(rewritten_masked)

        # Pass 3: Fact Guard + Markup Lock Check + Syntactic Skeleton Check + Bounded Repair Loop
        for _ in range(request.max_repair_passes):
            fact_check = verify_facts(prose_input, rewritten_masked)
            skel_check = compare_syntactic_skeleton(prose_input, rewritten_masked)
            missing_locks = (
                restore_markup(rewritten_masked, shielded)[1] if shielded else []
            )

            skeleton_too_close = (
                request.mode != "minimal"
                and (
                    skel_check.verbatim_5gram_overlap > 0.35
                    or skel_check.function_word_skeleton_similarity > 0.65
                )
            )
            needs_repair = (fact_check.decision == "flag") or bool(missing_locks) or skeleton_too_close
            if not needs_repair:
                break

            repair_prompt = _build_repair_prompt(
                original=prose_input,
                candidate=rewritten_masked,
                missing_facts=[f.value for f in fact_check.dropped_facts],
                missing_locks=missing_locks,
                review_notes=[w.message for w in fact_check.issues if w.severity == "warning"],
                skeleton_too_close=skeleton_too_close,
            )
            rewritten_masked, resolved_model = invoke(
                provider=request.provider,
                system_prompt=SYSTEM_PROMPT,
                user_prompt=repair_prompt,
                model=request.model,
                api_key=request.api_key,
                base_url=request.base_url,
                temperature=max(0.2, request.temperature - 0.2),
            )
            # Models often keep a stock opener; remove it deterministically.
            rewritten_masked = strip_stock_transitions(rewritten_masked)
            repair_passes += 1

    # Restore protected Markdown/LaTeX blocks
    missing_final_locks: list[str] = []
    if shielded and shielded.locked_count > 0:
        rewritten, missing_final_locks = restore_markup(rewritten_masked, shielded)
        if missing_final_locks:
            warnings.append(
                f"Warning: {len(missing_final_locks)} protected markup block(s) could not be restored verbatim."
            )
    else:
        rewritten = rewritten_masked

    # Final verification metrics (measured on prose layer so code/LaTeX doesn't skew stylometry)
    audit_after = audit_text(rewritten)
    fact_audit = verify_facts(prose_input, rewritten_masked)
    skeleton_comparison = compare_syntactic_skeleton(prose_input, rewritten_masked)

    if fact_audit.decision != "clear":
        warnings.append(
            "Fact Guard found possible factual changes. Review the issue details before publishing."
        )
    if fact_audit.qualifier_warnings:
        warnings.append(
            "Fact Guard detected possible epistemic qualifier drift; double-check hedged claims."
        )
    if skeleton_comparison.length_ratio > 1.35:
        warnings.append(
            f"Output expanded significantly (length ratio {skeleton_comparison.length_ratio:.2f}x)."
        )

    return RewriteResult(
        original=request.text,
        rewritten=rewritten,
        provider=request.provider,
        model=resolved_model,
        mode=request.mode,
        audit_before=audit_before,
        audit_after=audit_after,
        fact_audit=fact_audit,
        skeleton_comparison=skeleton_comparison,
        repair_passes=repair_passes,
        locked_markup_blocks=shielded.locked_count if shielded else 0,
        warnings=warnings,
    )
