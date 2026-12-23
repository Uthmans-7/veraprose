"""Rich Typer CLI for VeraProse."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from veraprose.analyzer import audit_text
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.models import RewriteMode, RewriteRequest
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
    help="VeraProse — Local-first AI writing auditor, personal voice matcher, and fact-locked naturalizer.",
    no_args_is_help=True,
)
voice_app = typer.Typer(help="Create and inspect personal author voice profiles.")
app.add_typer(voice_app, name="voice")

console = Console()


def _read_text_arg(text: Optional[str], file: Optional[Path]) -> str:
    if file is not None:
        return file.read_text(encoding="utf-8")
    if text is not None:
        return text
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise typer.BadParameter("Provide --text, --file, or pipe text via stdin.")


@app.command()
def audit(
    text: Optional[str] = typer.Option(None, "--text", "-t", help="Text to audit."),
    file: Optional[Path] = typer.Option(None, "--file", "-f", exists=True, help="Path to text/markdown file."),
    as_json: bool = typer.Option(False, "--json", help="Emit raw JSON output."),
) -> None:
    """Audit text locally for AI clichés, burstiness, readability, and sliding-window risk."""
    content = _read_text_arg(text, file)
    report = audit_text(content)
    if as_json:
        typer.echo(report.model_dump_json(indent=2))
        return

    color = (
        "green" if report.risk_band == "low"
        else "yellow" if report.risk_band == "moderate"
        else "dark_orange" if report.risk_band == "elevated"
        else "red"
    )
    console.print(
        Panel(
            f"[bold {color}]AI-Tell Risk Score: {report.overall_risk_score:.1f} / 100 ({report.risk_band.upper()})[/bold {color}]\n"
            f"Words: {report.metrics.word_count}  |  Sentences: {report.metrics.sentence_count}  |  "
            f"Avg Len: {report.metrics.avg_sentence_length}  |  Burstiness CV: {report.metrics.burstiness_cv}\n"
            f"Flesch Ease: {report.metrics.flesch_reading_ease}  |  FK Grade: {report.metrics.flesch_kincaid_grade}  |  "
            f"Clichés: {report.metrics.cliche_count}  |  Passive: {report.metrics.passive_voice_ratio:.0%}",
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


@app.command()
def facts(
    text: Optional[str] = typer.Option(None, "--text", "-t", help="Source text."),
    file: Optional[Path] = typer.Option(None, "--file", "-f", exists=True, help="Source file."),
    verify_file: Optional[Path] = typer.Option(
        None, "--verify", exists=True, help="Optional rewritten file to verify against source."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit raw JSON."),
) -> None:
    """Extract atomic factual anchors or verify a rewrite against the original source."""
    source = _read_text_arg(text, file)
    if verify_file is not None:
        candidate = verify_file.read_text(encoding="utf-8")
        report = verify_facts(source, candidate)
        if as_json:
            typer.echo(report.model_dump_json(indent=2))
            return
        status = "[green]PASSED[/green]" if report.passed else "[red]FAILED[/red]"
        console.print(
            Panel(
                f"Fact Guard: {status}  |  Fidelity Score: [bold]{report.fidelity_score}/100[/bold]\n"
                f"Preserved: {report.preserved_count}/{report.total_facts} hard anchors",
                title="VeraProse Fact Verification",
            )
        )
        for issue in report.issues:
            console.print(f"  [{issue.severity.upper()}] {issue.message}")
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
    files: list[Path] = typer.Argument(..., exists=True, help="One or more writing sample files."),
) -> None:
    """Extract and save a personal voice profile from your own writing samples."""
    samples = [p.read_text(encoding="utf-8") for p in files]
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
    text: Optional[str] = typer.Option(None, "--text", "-t", help="Draft text to rewrite."),
    file: Optional[Path] = typer.Option(None, "--file", "-f", exists=True, help="Input file path."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Write rewritten text to file."),
    provider: str = typer.Option("local-clean", "--provider", "-p", help="Provider ID (local-clean, ollama, openai, anthropic, gemini, groq, openrouter)."),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Override default model for provider."),
    mode: RewriteMode = typer.Option("balanced", "--mode", help="Editing mode: balanced, structural, academic, casual, minimal."),
    voice: Optional[str] = typer.Option(None, "--voice", "-v", help="Saved voice profile name to match."),
    api_key: Optional[str] = typer.Option(None, "--api-key", help="Optional BYOK API key."),
    base_url: Optional[str] = typer.Option(None, "--base-url", help="Optional custom provider URL."),
    repair_passes: int = typer.Option(1, "--repair-passes", min=0, max=3, help="Max Fact Guard auto-repair passes."),
    as_json: bool = typer.Option(False, "--json", help="Emit full JSON result."),
) -> None:
    """Run the 3-pass Structure-First, Fact-Locked VeraProse rewriting pipeline."""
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
    )
    result = run_pipeline(req)

    if output is not None:
        output.write_text(result.rewritten, encoding="utf-8")

    if as_json:
        typer.echo(result.model_dump_json(indent=2))
        return

    console.print(Panel(result.rewritten, title=f"Rewritten Output ({result.provider} / {result.model})"))
    console.print(
        f"[bold]AI-Tell Risk:[/bold] {result.audit_before.overall_risk_score:.1f} → {result.audit_after.overall_risk_score:.1f}  |  "
        f"[bold]Fact Fidelity:[/bold] {result.fact_audit.fidelity_score:.1f}/100 ({'PASS' if result.fact_audit.passed else 'CHECK'})  |  "
        f"[bold]Skeleton Sim:[/bold] {result.skeleton_comparison.function_word_skeleton_similarity:.2f}  |  "
        f"[bold]Repairs:[/bold] {result.repair_passes}"
    )
    for w in result.warnings:
        console.print(f"[yellow]Note:[/yellow] {w}")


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
