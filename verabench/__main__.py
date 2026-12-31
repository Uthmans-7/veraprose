"""Run the same frozen pairs against whichever VeraProse is on PYTHONPATH."""

import argparse
import csv
import hashlib
import json
import math
import statistics
import time
from collections import Counter
from pathlib import Path

import veraprose
from veraprose import verify_facts

DATA = Path(__file__).parent


def load(split, version="v1"):
    with (DATA / version / f"{split}.tsv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    if not rows or any(
        row["label"] not in {"drift", "clean", "ambiguous"} or not all(row.values())
        for row in rows
    ):
        raise ValueError("Missing or invalid pair")
    return rows


def classify(report):
    # Baseline clients saw a binary .passed result, even with qualifier warnings.
    return getattr(report, "decision", "clear" if report.passed else "flag")


def summarize(rows):
    counts = Counter((row["label"], row["decision"]) for row in rows)
    return {
        label: [counts[label, key] for key in ("clear", "flag", "review")]
        for label in ("drift", "clean", "ambiguous")
    }


def rate(n, d):
    return f"{n}/{d} ({n / d:.1%})" if d else "—"


def table(rows):
    summary = summarize(rows)
    drift, clean = summary["drift"], summary["clean"]
    reviews = sum(values[2] for values in summary.values())
    print(
        "Missed drift",
        rate(drift[0], sum(drift)),
        "· clean flagged",
        rate(clean[1], sum(clean)),
        "· clean flagged or reviewed",
        rate(sum(clean[1:]), sum(clean)),
        "· abstained",
        rate(reviews, len(rows)),
        "· coverage",
        rate(len(rows) - reviews, len(rows)),
    )
    print()
    print("| Category | Drift C/F/R | Clean C/F/R | Ambiguous C/F/R |")
    print("|---|---|---|---|")
    for category in [*sorted({row["category"] for row in rows}), "Total"]:
        group = (
            rows
            if category == "Total"
            else [row for row in rows if row["category"] == category]
        )
        print(
            "|",
            category,
            "|",
            " | ".join(
                "/".join(map(str, values)) for values in summarize(group).values()
            ),
            "|",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "heldout"], default="dev")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--version", choices=["v1", "v2", "v3"], default="v1")
    parser.add_argument(
        "--baseline", choices=["guard", "always-review"], default="guard"
    )
    args = parser.parse_args()
    if args.version == "v2" and args.split != "heldout":
        parser.error("v2 contains a fresh holdout only. Use --split heldout.")
    rows = load(args.split, args.version)
    digest = hashlib.sha256(
        (DATA / args.version / f"{args.split}.tsv").read_bytes()
    ).hexdigest()
    timings = []
    for iteration in range(21):
        for row in rows:
            start = time.perf_counter_ns()
            report = (
                None
                if args.baseline == "always-review"
                else verify_facts(row["source"], row["rewrite"])
            )
            elapsed = time.perf_counter_ns() - start
            if iteration:
                timings.append(elapsed / 1000)
            else:
                row["decision"] = classify(report) if report is not None else "review"
                row["issues"] = (
                    [issue.kind for issue in report.issues]
                    if report is not None
                    else ["always_review"]
                )
    meta = {
        "module": veraprose.__file__,
        "split": args.split,
        "version": args.version,
        "baseline": args.baseline,
        "sha256": digest,
        "calls": len(timings),
        "median_us": round(statistics.median(timings), 1),
        "p95_us": round(sorted(timings)[math.ceil(0.95 * len(timings)) - 1], 1),
    }
    if args.json:
        print(
            json.dumps(
                {"run": meta, "pairs": rows, "counts": summarize(rows)}, indent=2
            )
        )
    else:
        print(meta)
        table(rows)


if __name__ == "__main__":
    main()
