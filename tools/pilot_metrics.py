#!/usr/bin/env python3
"""Analyze paired, privacy-minimized writing-workflow pilot data.

This tool describes observed pilot outcomes; it does not establish causality,
statistical significance, or commercial value by itself.
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Iterable

FIELDS = (
    "pair_id",
    "condition",
    "minutes",
    "accepted",
    "revisions",
    "factual_errors",
    "quality_score",
)
CONDITIONS = ("baseline", "workflow")
PAIR_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")


class PilotDataError(ValueError):
    """Raised when pilot input is incomplete or invalid."""


def _number(value: str, field: str, line: int, *, integer: bool = False) -> float | int:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise PilotDataError(f"line {line}: {field} must be numeric") from None
    if not math.isfinite(number):
        raise PilotDataError(f"line {line}: {field} must be finite")
    if integer and not number.is_integer():
        raise PilotDataError(f"line {line}: {field} must be a whole number")
    return int(number) if integer else number


def load_pairs(path: Path) -> list[dict[str, dict[str, float | int | str]]]:
    """Read and validate exactly one baseline/workflow row per matched pair."""
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise PilotDataError(f"cannot read {path}: {exc}") from exc

    grouped: dict[str, dict[str, dict[str, float | int | str]]] = defaultdict(dict)
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise PilotDataError("CSV is empty or has no header")
        if tuple(reader.fieldnames) != FIELDS:
            raise PilotDataError("CSV header must be exactly: " + ",".join(FIELDS))

        for line, raw in enumerate(reader, start=2):
            if raw is None or all(value is None or not value.strip() for value in raw.values()):
                continue
            if None in raw:
                raise PilotDataError(f"line {line}: unexpected extra CSV column")
            row = {key: (value or "").strip() for key, value in raw.items()}
            pair_id = row["pair_id"]
            if not PAIR_ID_RE.fullmatch(pair_id):
                raise PilotDataError(
                    f"line {line}: pair_id must be 1–128 letters, digits, or . _ : - characters"
                )
            condition = row["condition"]
            if condition not in CONDITIONS:
                raise PilotDataError(f"line {line}: condition must be baseline or workflow")
            if condition in grouped[pair_id]:
                raise PilotDataError(f"line {line}: duplicate {condition} row for pair {pair_id}")

            minutes = _number(row["minutes"], "minutes", line)
            accepted = _number(row["accepted"], "accepted", line, integer=True)
            revisions = _number(row["revisions"], "revisions", line, integer=True)
            errors = _number(row["factual_errors"], "factual_errors", line, integer=True)
            quality = _number(row["quality_score"], "quality_score", line)
            if minutes <= 0:
                raise PilotDataError(f"line {line}: minutes must be greater than zero")
            if accepted not in (0, 1):
                raise PilotDataError(f"line {line}: accepted must be 0 or 1")
            if revisions < 0 or errors < 0:
                raise PilotDataError(f"line {line}: revisions and factual_errors cannot be negative")
            if not 1 <= quality <= 5:
                raise PilotDataError(f"line {line}: quality_score must be between 1 and 5")

            grouped[pair_id][condition] = {
                "minutes": minutes,
                "accepted": accepted,
                "revisions": revisions,
                "factual_errors": errors,
                "quality_score": quality,
            }

    if not grouped:
        raise PilotDataError("CSV contains no observations")
    incomplete = [pair_id for pair_id, rows in grouped.items() if set(rows) != set(CONDITIONS)]
    if incomplete:
        raise PilotDataError("each pair needs one baseline and one workflow row; incomplete: "
                             + ", ".join(sorted(incomplete)[:10]))
    return [grouped[pair_id] for pair_id in sorted(grouped)]


def percentile(sorted_values: list[float], probability: float) -> float:
    """Linearly interpolated percentile for a non-empty sorted list."""
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = (len(sorted_values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def bootstrap_mean_ci(
    values: list[float], *, seed: int = 20261215, iterations: int = 5000
) -> tuple[float, float]:
    """Percentile bootstrap interval, resampling matched pairs, not individual rows."""
    if not values:
        raise ValueError("values cannot be empty")
    if len(values) == 1:
        return values[0], values[0]
    rng = random.Random(seed)
    n = len(values)
    means = [sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(iterations)]
    means.sort()
    return percentile(means, 0.025), percentile(means, 0.975)


def _mean(rows: list[dict[str, float | int | str]], field: str) -> float:
    return statistics.fmean(float(row[field]) for row in rows)


def _accepted_quality_rows(
    rows: list[dict[str, float | int | str]], quality_threshold: float
) -> int:
    return sum(
        int(row["accepted"] == 1
            and row["factual_errors"] == 0
            and row["quality_score"] >= quality_threshold)
        for row in rows
    )


def analyze(
    pairs: list[dict[str, dict[str, float | int | str]]],
    *,
    quality_threshold: float = 4.0,
    seed: int = 20261215,
    bootstrap_iterations: int = 5000,
) -> dict:
    if not pairs:
        raise PilotDataError("no complete matched pairs")
    arms = {name: [pair[name] for pair in pairs] for name in CONDITIONS}
    summaries = {}
    for name, rows in arms.items():
        minutes = sum(float(row["minutes"]) for row in rows)
        good = _accepted_quality_rows(rows, quality_threshold)
        summaries[name] = {
            "n": len(rows),
            "mean_minutes": _mean(rows, "minutes"),
            "acceptance_rate": _mean(rows, "accepted"),
            "mean_revisions": _mean(rows, "revisions"),
            "mean_factual_errors": _mean(rows, "factual_errors"),
            "mean_quality": _mean(rows, "quality_score"),
            "valid_accepted": good,
            "valid_per_hour": good / minutes * 60 if minutes else 0.0,
        }

    time_saving = [
        (float(pair["baseline"]["minutes"]) - float(pair["workflow"]["minutes"]))
        / float(pair["baseline"]["minutes"])
        for pair in pairs
    ]
    time_ci = bootstrap_mean_ci(time_saving, seed=seed, iterations=bootstrap_iterations)
    deltas = {
        "acceptance_pp": [
            float(pair["workflow"]["accepted"]) - float(pair["baseline"]["accepted"])
            for pair in pairs
        ],
        "quality": [
            float(pair["workflow"]["quality_score"]) - float(pair["baseline"]["quality_score"])
            for pair in pairs
        ],
        "revisions_reduced": [
            float(pair["baseline"]["revisions"]) - float(pair["workflow"]["revisions"])
            for pair in pairs
        ],
        "errors_reduced": [
            float(pair["baseline"]["factual_errors"]) - float(pair["workflow"]["factual_errors"])
            for pair in pairs
        ],
    }
    throughput_ratio = None
    baseline_rate = summaries["baseline"]["valid_per_hour"]
    if baseline_rate > 0:
        throughput_ratio = summaries["workflow"]["valid_per_hour"] / baseline_rate

    return {
        "n_pairs": len(pairs),
        "quality_threshold": quality_threshold,
        "arms": summaries,
        "time_saving_fraction_mean": statistics.fmean(time_saving),
        "time_saving_fraction_median": statistics.median(time_saving),
        "time_saving_fraction_ci95_bootstrap": time_ci,
        "time_saving_wins": sum(value > 0 for value in time_saving),
        "time_saving_ties": sum(value == 0 for value in time_saving),
        "time_saving_losses": sum(value < 0 for value in time_saving),
        "paired_deltas": {
            field: {
                "mean": statistics.fmean(values),
                "median": statistics.median(values),
                "positive_pairs": sum(value > 0 for value in values),
                "ties": sum(value == 0 for value in values),
                "negative_pairs": sum(value < 0 for value in values),
            }
            for field, values in deltas.items()
        },
        "valid_output_throughput_ratio": throughput_ratio,
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_report(result: dict, *, source_name: str = "pilot data") -> str:
    arms = result["arms"]
    rows = []
    for condition in CONDITIONS:
        item = arms[condition]
        rows.append(
            f"| {condition} | {item['n']} | {item['mean_minutes']:.1f} | "
            f"{_pct(item['acceptance_rate'])} | {item['mean_revisions']:.2f} | "
            f"{item['mean_factual_errors']:.2f} | {item['mean_quality']:.2f} | "
            f"{item['valid_accepted']} | {item['valid_per_hour']:.2f} |"
        )
    ci_low, ci_high = result["time_saving_fraction_ci95_bootstrap"]
    throughput = result["valid_output_throughput_ratio"]
    throughput_text = "undefined (baseline throughput is zero)" if throughput is None else f"{throughput:.2f}×"
    delta = result["paired_deltas"]
    warning = (
        "**Small-sample caution:** fewer than 20 matched pairs; treat all estimates as exploratory."
        if result["n_pairs"] < 20 else
        "**Inference caution:** bootstrap intervals are descriptive; the design, raters and task matching determine what can be inferred."
    )
    return "\n".join([
        "# Writing workflow pilot — observed outcomes",
        "",
        f"Source: `{source_name}`  ",
        f"Complete matched pairs: **{result['n_pairs']}**  ",
        f"Valid-output quality threshold: **{result['quality_threshold']:.1f}/5**",
        "",
        warning,
        "",
        "| Condition | Pairs | Mean min/output | Accepted | Mean revisions | Mean factual errors | Mean quality / 5 | Accepted + zero errors + quality threshold | Such outputs/hour |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        *rows,
        "",
        "## Paired differences (workflow relative to baseline)",
        "",
        f"- Mean time reduction: **{_pct(result['time_saving_fraction_mean'])}** "
        f"(median {_pct(result['time_saving_fraction_median'])}; descriptive paired bootstrap 95% interval "
        f"{_pct(ci_low)} to {_pct(ci_high)}).",
        f"- Time wins / ties / losses: **{result['time_saving_wins']} / {result['time_saving_ties']} / {result['time_saving_losses']}** pairs.",
        f"- Acceptance rate difference: **{delta['acceptance_pp']['mean'] * 100:+.1f} percentage points** on average.",
        f"- Quality score difference: **{delta['quality']['mean']:+.2f}/5** on average.",
        f"- Revisions reduced: **{delta['revisions_reduced']['mean']:+.2f}** per matched task on average.",
        f"- Factual errors reduced: **{delta['errors_reduced']['mean']:+.2f}** per matched task on average.",
        f"- Ratio of accepted, error-free, threshold-quality outputs per hour: **{throughput_text}**.",
        "",
        "## Interpretation limits",
        "",
        "- This report summarizes submitted observations; it does not establish causality, statistical significance, market size, willingness to pay, or company valuation.",
        "- The bootstrap resamples matched pairs. It cannot correct biased task selection, order effects, unblinded ratings, inconsistent model settings, or non-independent participants.",
        "- Define success thresholds with the customer before collecting results. Do not select thresholds after seeing this report.",
        "- `accepted` should mean the customer actually accepted the output in their workflow. Quality should be scored by a target reader using a fixed rubric, preferably blind to condition.",
        "- `factual_errors` should be counted against supplied source material. Do not treat a low AI-flavor score as evidence of factual correctness.",
        "- This tool stores no prose and uploads nothing. Keep `pair_id` pseudonymous; never put names, emails, prompts, customer text, or confidential identifiers in the CSV.",
        "",
    ])


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize paired writing-workflow pilot outcomes")
    parser.add_argument("csv", type=Path, help="local CSV with one baseline and one workflow row per matched pair")
    parser.add_argument("--quality-threshold", type=float, default=4.0,
                        help="minimum target-reader score (1–5) for a valid output; default: 4")
    parser.add_argument("--seed", type=int, default=20261215, help="bootstrap seed for reproducible report")
    parser.add_argument("--iterations", type=int, default=5000, help="bootstrap resamples; default: 5000")
    parser.add_argument("--output", type=Path, help="write Markdown report here instead of stdout")
    args = parser.parse_args(argv)
    if not 1 <= args.quality_threshold <= 5:
        parser.error("--quality-threshold must be between 1 and 5")
    if args.iterations < 100:
        parser.error("--iterations must be at least 100")
    try:
        pairs = load_pairs(args.csv)
        result = analyze(pairs, quality_threshold=args.quality_threshold,
                         seed=args.seed, bootstrap_iterations=args.iterations)
        report = render_report(result, source_name=args.csv.name)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(report, encoding="utf-8")
            print(f"Wrote {args.output}")
        else:
            print(report, end="")
    except (OSError, PilotDataError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
