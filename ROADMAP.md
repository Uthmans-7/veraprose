# VeraProse roadmap

Improve writing, protect meaning and keep the author in control. Keep the core MIT-licensed and usable locally. The sequence below describes project milestones independent of earlier package version numbers.

## 1. Core and VeraBench · awaiting review

The Python SDK, CLI, FastAPI service and existing Studio share Fact Guard. Review the [implementation](FACT_GUARD.md) and [synthetic baseline](verabench/README.md) together. Before relying on the results, recruit independent reviewers, measure unnecessary interruptions and collect new licensed evaluation pairs. Keep authorship scoring outside the fidelity benchmark.

## 2. Studio · proposed after review

Start with a born-digital, single-column PDF. Show page-labeled paragraphs and individual changes for author approval. Export notes separately and leave the original untouched. Evaluate DOCX next. Defer OCR, complex layouts and layout-preserving export.

## Later work

- Test wheels and source distributions from clean environments, include local Studio assets, check dependency licenses and document safe handling of secrets. Public releases require explicit approval.
- Validate the existing MCP interface, then consider VS Code, CI checks and document editor integrations.
- Publish contribution guidance, licensing expectations for benchmark submissions and an issue triage process with maintainer approval.
