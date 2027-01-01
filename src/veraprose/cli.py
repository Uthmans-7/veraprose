"""Rich Typer CLI for VeraProse."""

from __future__ import annotations

import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from veraprose.analyzer import audit_text
from veraprose.documents import read_document, write_document
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.models import FactAuditReport, RewriteMode, RewriteRequest
from veraprose.neural_detector import analyze_watermarks, strip_invisible_watermarks
from veraprose.pipeline import run_pipeline
from veraprose.providers import list_providers
from veraprose.voice import (
    build_voice_profile,
    list_voice_profiles,
    load_voice_profile,
    save_voice_profile,
)

app = typer.Typer(
    name="veraprose",
    help="VeraProse — Local-first AI writing auditor, personal voice matcher, and prose editor with factual review.",
    no_args_is_help=True,
)
voice_app = typer.Typer(help="Create and inspect personal author voice profiles.")
app.add_typer(voice_app, name="voice")

console = Console()


def _read_text_arg(text: str | None, file: Path | None) -> str:
    if file is not None:
        return read_document(file)
    if text is not None:
        return text
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise typer.BadParameter("Provide --text, --file, or pipe text via stdin.")


@app.command()
def audit(
    text: str | None = typer.Option(None, "--text", "-t", help="Text to audit."),
    file: Path | None = typer.Option(  # noqa: B008 - Typer parameter metadata
        None, "--file", "-f", exists=True, help="Path to .txt, .md, .tex, .docx, or .pdf file."
    ),
    deep: bool = typer.Option(
        False, "--deep", help="Run optional local neural detectors (Binoculars + Fast-DetectGPT) if veraprose[ml] is installed."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit raw JSON output."),
) -> None:
    """Audit text locally for AI clichés, burstiness, readability, watermarks, and optional neural signals."""
    content = _read_text_arg(text, file)
    report = audit_text(content, include_watermarks=True, include_neural=deep)
    if as_json:
        typer.echo(report.model_dump_json(indent=2))
        return

    color = (
        "green" if report.risk_band == "low"
        else "yellow" if report.risk_band == "moderate"
        else "dark_orange" if report.risk_band == "elevated"
        else "red"
    )
    wm = report.watermark_report
    wm_line = ""
    if wm:
        wm_status = (
            f"[red]{wm.invisible_char_count} hidden chars, {wm.homoglyph_word_count} homoglyphs[/red]"
            if wm.has_hidden_artifacts
            else "[green]Clean[/green]"
        )
        wm_line = f"\nWatermarks: {wm_status}"

    neural_line = ""
    if report.neural_signals:
        from rich.markup import escape as rich_escape

        ns = report.neural_signals
        if ns.available:
            neural_line = (
                f"\nNeural ({ns.verdict.upper()}): Binoculars={ns.binoculars_score}  |  "
                f"Fast-DetectGPT Z={ns.fast_detectgpt_z}"
            )
        else:
            neural_line = f"\nNeural: [yellow]{rich_escape(ns.message)}[/yellow]"

    console.print(
        Panel(
            f"[bold {color}]Style pattern score: {report.overall_risk_score:.1f} / 100 ({report.risk_band.upper()})[/bold {color}]\n"
            "It does not predict Turnitin or any other AI detector.\n"
            f"Words: {report.metrics.word_count}  |  Sentences: {report.metrics.sentence_count}  |  "
            f"Avg Len: {report.metrics.avg_sentence_length}  |  Burstiness CV: {report.metrics.burstiness_cv}\n"
            f"Flesch Ease: {report.metrics.flesch_reading_ease}  |  FK Grade: {report.metrics.flesch_kincaid_grade}  |  "
            f"Clichés: {report.metrics.cliche_count}  |  Passive: {report.metrics.passive_voice_ratio:.0%}"
            + wm_line
            + neural_line,
            title="VeraProse Local Audit",
        )
    )

    if report.flagged_spans:
        tbl = Table(title=f"Flagged Patterns ({len(report.flagged_spans)})")
        tbl.add_column("Severity", style="bold")
        tbl.add_column("Rule")
        tbl.add_column("Matched Span")
        tbl.add_column("Suggestion")
        for sp in report.flagged_spans[:20]:
            tbl.add_row(sp.severity, sp.rule_id, sp.text[:55], sp.suggestion)
        console.print(tbl)

    if report.recommendations:
        console.print("\n[bold]Recommendations:[/bold]")
        for rec in report.recommendations:
            console.print(f"  • {rec}")


@app.command("clean-watermarks")
def clean_watermarks_cmd(
    text: str | None = typer.Option(None, "--text", "-t", help="Text to clean."),
    file: Path | None = typer.Option(None, "--file", "-f", exists=True, help="Input file."),  # noqa: B008 - Typer parameter metadata
    output: Path | None = typer.Option(None, "--output", "-o", help="Optional output file."),  # noqa: B008 - Typer parameter metadata
) -> None:
    """Detect and strip invisible Unicode watermarks and mixed-script homoglyphs offline."""
    content = _read_text_arg(text, file)
    wm = analyze_watermarks(content)
    cleaned = strip_invisible_watermarks(content)
    if output is not None:
        write_document(output, cleaned)
        console.print(
            f"Cleaned {wm.invisible_char_count} hidden char(s) and {wm.homoglyph_word_count} homoglyph word(s) → {output}"
        )
    else:
        typer.echo(cleaned)


def _print_sentence_reviews(report: FactAuditReport) -> None:
    """Print each sentence review with its level and reasons."""
    for item in report.sentence_reviews:
        reasons = "\n".join(f"  - {r.message}" for r in item.reasons)
        console.print(
            f"[{item.level}]\n"
            f"Original  {item.original or '∅'}\n"
            f"Edited    {item.edited or '∅'}\n"
            f"{item.changed_words}\n{reasons}",
            markup=False,
        )


@app.command()
def facts(
    text: str | None = typer.Option(None, "--text", "-t", help="Source text."),
    file: Path | None = typer.Option(None, "--file", "-f", exists=True, help="Source file."),  # noqa: B008 - Typer parameter metadata
    verify_file: Path | None = typer.Option(  # noqa: B008 - Typer parameter metadata
        None, "--verify", exists=True, help="Optional rewritten file to verify against source."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit raw JSON."),
) -> None:
    """Extract atomic factual anchors or verify a rewrite against the original source."""
    source = _read_text_arg(text, file)
    if verify_file is not None:
        candidate = read_document(verify_file)
        report = verify_facts(source, candidate)
        if as_json:
            typer.echo(report.model_dump_json(indent=2))
            return
        match_score = "N/A" if report.anchor_match_score is None else f"{report.anchor_match_score}%"
        status = "[green]No blocking changes detected[/green]" if report.decision == "clear" else "[yellow]Review needed[/yellow]"
        console.print(
            Panel(
                f"Fact Guard: {status}\n"
                f"Matched: {report.preserved_count}/{report.total_facts} hard anchors ({match_score})",
                title="VeraProse Fact Verification",
            )
        )
        _print_sentence_reviews(report)
        for issue in report.issues:
            if issue.kind == "content_changed":
                continue
            console.print(f"  [{issue.severity.upper()}] {issue.message}", markup=False)
        return

    manifest = extract_facts(source)
    if as_json:
        typer.echo(manifest.model_dump_json(indent=2))
        return
    tbl = Table(title=f"Extracted Fact Manifest ({len(manifest.items)} anchors)")
    tbl.add_column("Kind", style="cyan")
    tbl.add_column("Value", style="bold")
    tbl.add_column("Context")
    for item in manifest.items:
        tbl.add_row(item.kind, item.value, item.context)
    console.print(tbl)


@voice_app.command("create")
def voice_create(
    name: str = typer.Argument(..., help="Profile name (e.g., 'academic', 'blog')."),
    files: list[Path] = typer.Argument(..., exists=True, help="One or more writing sample files."),  # noqa: B008 - Typer parameter metadata
) -> None:
    """Extract and save a personal voice profile from your own writing samples."""
    samples = [read_document(p) for p in files]
    profile = build_voice_profile(name, samples)
    saved_path = save_voice_profile(profile)
    console.print(
        Panel(
            f"[bold green]Saved voice profile '{profile.name}'[/bold green] → {saved_path}\n\n"
            f"{profile.style_directive}",
            title="VeraProse Voice Profiler",
        )
    )


@voice_app.command("list")
def voice_list() -> None:
    """List saved personal voice profiles."""
    names = list_voice_profiles()
    if not names:
        console.print("No voice profiles saved yet. Create one with: veraprose voice create <name> sample.txt")
        return
    for n in names:
        console.print(f"  • {n}")


@voice_app.command("show")
def voice_show(name: str = typer.Argument(..., help="Profile name.")) -> None:
    """Inspect a saved voice profile."""
    profile = load_voice_profile(name)
    typer.echo(profile.model_dump_json(indent=2))


@app.command()
def providers() -> None:
    """List supported local and BYOK LLM providers."""
    tbl = Table(title="VeraProse Supported Providers")
    tbl.add_column("ID", style="cyan bold")
    tbl.add_column("Provider")
    tbl.add_column("Default Model")
    tbl.add_column("Env Var")
    tbl.add_column("Ready")
    for row in list_providers():
        tbl.add_row(
            row["id"],
            row["label"],
            row["default_model"],
            row["env_var"] or "—",
            "[green]yes[/green]" if row["configured"] else "[yellow]needs key[/yellow]",
        )
    console.print(tbl)


@app.command()
def rewrite(
    text: str | None = typer.Option(None, "--text", "-t", help="Draft text to rewrite."),
    file: Path | None = typer.Option(  # noqa: B008 - Typer parameter metadata
        None, "--file", "-f", exists=True, help="Input file (.txt, .md, .tex, .docx, .pdf)."
    ),
    output: Path | None = typer.Option(None, "--output", "-o", help="Write rewritten text to file."),  # noqa: B008 - Typer parameter metadata
    provider: str = typer.Option("local-clean", "--provider", "-p", help="Provider ID (local-clean, ollama, openai, anthropic, gemini, groq, openrouter)."),
    model: str | None = typer.Option(None, "--model", "-m", help="Override default model for provider."),
    mode: RewriteMode = typer.Option("balanced", "--mode", help="Editing mode: balanced, structural, academic, casual, minimal."),  # noqa: B008 - Typer parameter metadata
    voice: str | None = typer.Option(None, "--voice", "-v", help="Saved voice profile name to match."),
    api_key: str | None = typer.Option(None, "--api-key", help="Optional BYOK API key."),
    base_url: str | None = typer.Option(None, "--base-url", help="Optional custom provider URL."),
    repair_passes: int = typer.Option(1, "--repair-passes", min=0, max=3, help="Max Fact Guard auto-repair passes."),
    preserve_markup: bool = typer.Option(True, "--preserve-markup/--no-preserve-markup", help="Lock Markdown code blocks/tables and LaTeX math/citations untouched."),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON result."),
) -> None:
    """Rewrite a draft and review markup and factual changes."""
    content = _read_text_arg(text, file)
    voice_profile = load_voice_profile(voice) if voice else None

    req = RewriteRequest(
        text=content,
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        mode=mode,
        voice_profile=voice_profile,
        max_repair_passes=repair_passes,
        preserve_markup=preserve_markup,
    )
    result = run_pipeline(req)

    if output is not None:
        write_document(output, result.rewritten)

    if as_json:
        typer.echo(result.model_dump_json(indent=2))
        return

    console.print(Panel(result.rewritten, title=f"Rewritten Output ({result.provider} / {result.model})"))
    console.print(
        f"[bold]Style pattern score:[/bold] {result.audit_before.overall_risk_score:.1f} → {result.audit_after.overall_risk_score:.1f}  |  "
        f"[bold]Fact Guard:[/bold] {result.fact_audit.decision.upper()}  |  "
        f"[bold]Skeleton Sim:[/bold] {result.skeleton_comparison.function_word_skeleton_similarity:.2f}  |  "
        f"[bold]Locked Markup:[/bold] {result.locked_markup_blocks}  |  "
        f"[bold]Repairs:[/bold] {result.repair_passes}\nIt does not predict Turnitin or any other AI detector."
    )
    _print_sentence_reviews(result.fact_audit)
    for w in result.warnings:
        console.print(f"[yellow]Note:[/yellow] {w}")


@app.command()
def mcp() -> None:
    """Start the VeraProse stdio MCP server for Claude Code, Cursor, Codex, and Windsurf."""
    from veraprose.mcp_server import main as mcp_main

    mcp_main()


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
) -> None:
    """Start the local VeraProse FastAPI server and Web Studio UI."""
    import uvicorn

    console.print(f"[bold green]Starting VeraProse Web Studio[/bold green] at http://{host}:{port}")
    uvicorn.run("veraprose.api:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
