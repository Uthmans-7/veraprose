# VeraProse roadmap

**Phase 1 is not approved. Phase 2 is blocked until Usman approves the corrective review.** This sequence follows the [master project document](https://chatgpt.com/space/page_0d7f135a891c819185d08cc04914ade5). Week ranges are estimates. Each phase needs Usman's review before advancing.

Improve writing, protect meaning and keep the author in control. Keep VeraProse local-first and MIT-licensed. Start with technical writers, researchers and AI engineers. Treat authorship signals as uncertain. No detector evasion, automatic authorship verdicts or model training are planned in this cycle.

## 1. Core reliability and VeraBench · weeks 1–2

Check the Python SDK, CLI, API and existing Studio entry points. Review credential boundaries separately. Distinguish retained anchors from preserved claims, show reasons for uncertainty and refer unsupported edits to the author. Run regression tests, lint and offline installation checks. Keep reviewable local commits and reproducible exports.

Compare the original and experimental guard with an always-review control on frozen, licensed or original examples. Keep related sources together. Report dangerous misses, acceptable edits interrupted, coverage, abstentions, category breakdowns and latency. Separate fidelity evaluation from detector studies. See [implementation limits](FACT_GUARD.md) and [VeraBench](verabench/README.md).

**Gate** — Usman reviews individual outcomes, significant regressions, security work and agreed limits. Passing tests alone cannot advance the project.

## 2. Studio pilot · weeks 3–5

After approval, import a born-digital single-column PDF. Preserve page labels and paragraph identity. Show suggestions and side-by-side differences, let the author approve individual changes and export separate review notes. Keep the original untouched. DOCX and richer exports come later. Defer OCR, complex tables and layout-preserving export.

**Gate** — Verify page references, failure messages, author decisions and unchanged originals on representative authorized documents. Demonstrate the workflow to Usman.

## 3. Polished open-source release · weeks 6–7

Prepare clean installation instructions, a real demo, examples, documented limitations, reproducible evaluation and safe packaging. Include contribution guidance, issue templates, conduct and security policies, licensing and citation details.

**Gate** — A new user independently installs and reproduces a review and benchmark. Obtain explicit approval for each push, publication or distribution step, including PyPI and Docker.

## 4. Integrations, adoption and community · weeks 8–10

With outreach approval, gather consented, anonymized feedback and check repeat use. Validate one useful integration first, such as the existing MCP prototype or a review-only documentation CI check. Consider VS Code and editor plugins when requested. Invite contributions to language rules, data and parsers.

**Gate** — Review actual adoption, return use, independent installation and contributor feedback before expanding scope. Any future training needs a separate decision, evidence of need and rights to the data.
