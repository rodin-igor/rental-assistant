"""Render similarity scatter plots and their comparison controls."""

from dataclasses import dataclass
from html import escape
from math import ceil
from typing import Literal

from app.agent import Listing
from app.listings import SIMILARITY_PLOT_LIMIT, SimilarityPoint, SimilarityResults


@dataclass(frozen=True)
class Metric:
    field: Literal["monthly_rent", "bedrooms", "square_feet", "bathrooms"]
    label: str
    empty_label: str
    padding: float
    prefix: str = ""
    unit: str = ""
    step: float | None = None

    def format(self, value: float) -> str:
        return f"{self.prefix}{value:,.2f}".rstrip("0").rstrip(".") + self.unit


METRICS = (
    Metric("monthly_rent", "Monthly rent", "monthly rent", 50, prefix="$"),
    Metric("bedrooms", "Bedrooms", "bedroom count", .3, step=1),
    Metric("square_feet", "Square feet", "square footage", 25, unit=" sq ft"),
    Metric("bathrooms", "Bathrooms", "bathroom count", .2, step=.5),
)


def _plot_dot(point: SimilarityPoint, x: float, y: float, kind: str, label: str) -> str:
    radius = 3 if kind == "candidate" else 6
    title = f"{label}, cosine similarity {point.score:.3f}"
    return (
        f'<circle class="plot-{kind}" cx="{x:.1f}" cy="{y:.1f}" r="{radius}">'
        f"<title>{escape(title)}</title></circle>"
    )


def _y_ticks(metric: Metric, lowest: float, highest: float) -> list[float]:
    if metric.step is None:
        return [round(lowest + (highest - lowest) * i / 4) for i in range(5)]
    step = metric.step * max(1, ceil((highest - lowest) / 4 / metric.step))
    start = ceil(lowest / metric.step) * metric.step
    if start > highest:
        return [(lowest + highest) / 2]
    return [start + step * index for index in range(int((highest - start) / step) + 1)]


def _plot_chart(
    points: list[SimilarityPoint], labels: dict[str, tuple[str, str]], metric: Metric
) -> str:
    measurements: list[tuple[SimilarityPoint, float]] = [
        (point, value) for point in points if (value := getattr(point, metric.field)) is not None
    ]
    if not measurements:
        return f"<p>No {metric.empty_label} is available for these listings.</p>"
    score_start = max(-1, min(point.score for point in points) - .02)
    low = max(0, min(value for _, value in measurements) - metric.padding)
    high = max(value for _, value in measurements) + metric.padding

    def x_at(score: float) -> float:
        return 92 + 502 * (score - score_start) / (1 - score_start)

    def y_at(value: float) -> float:
        return 197 - 179 * (value - low) / (high - low)

    dots: dict[str, list[str]] = {"candidate": [], "recommendation": [], "selected": []}
    for point, value in measurements:
        kind, label = labels.get(point.id, ("candidate", f"Listing {point.id}"))
        dots[kind].append(
            _plot_dot(point, x_at(point.score), y_at(value), kind, f"{label}: {metric.format(value)}")
        )
    value_ticks = "".join(
        f'<path d="M92 {y_at(tick):.1f}H594"/>'
        f'<text x="84" y="{y_at(tick) + 4:.1f}" text-anchor="end">{metric.format(tick)}</text>'
        for tick in _y_ticks(metric, low, high)
    )
    score_ticks = "".join(
        f'<text x="{x_at(tick):.1f}" y="217" text-anchor="middle">{tick:.2f}</text>'
        for tick in (score_start + (1 - score_start) * i / 4 for i in range(5))
    )
    marks = "".join(dot for group in dots.values() for dot in group)
    omitted = len(points) - len(measurements)
    note = f"<p>{omitted} with unknown {metric.empty_label} omitted.</p>" if omitted else ""
    return f"""<svg viewBox="0 0 620 248" role="img"
        aria-label="{metric.label} versus cosine similarity">
        <g class="plot-ticks">{value_ticks}{score_ticks}</g>{marks}
        <text transform="translate(14 108) rotate(-90)" text-anchor="middle">{metric.label}</text>
        <text x="343" y="239" text-anchor="middle">Cosine similarity</text>
      </svg>{note}"""


def _plot_figure(metric: Metric, chart: str) -> str:
    options = "".join(
        f'<option value="{choice.field}"{" selected" if choice == metric else ""}>'
        f'{choice.label}</option>' for choice in METRICS
    )
    return f"""<figure class="similarity-figure">
      <div class="plot-heading">
        <h3>{metric.label}</h3>
        <details class="plot-settings">
          <summary aria-label="Plot options for {metric.label}"><span aria-hidden="true">i</span></summary>
          <div class="plot-settings-panel">
            <p>Cosine similarity to this apartment runs along the horizontal axis.</p>
            <label>Vertical axis
              <select data-plot-metric>{options}</select>
            </label>
          </div>
        </details>
      </div>
      <div data-plot-chart="{metric.field}">{chart}</div>
    </figure>"""


def render_similarity_plots(selected: Listing, results: SimilarityResults) -> str:
    anchor = SimilarityPoint(
        id=selected.id, monthly_rent=selected.monthly_rent, score=1, bedrooms=selected.bedrooms,
        bathrooms=selected.bathrooms, square_feet=selected.square_feet,
    )
    points = [*results.points, anchor]
    labels = {
        match.id: ("recommendation", match.title or "Recommended listing")
        for match in results.matches
    }
    labels[anchor.id] = ("selected", selected.title or "Selected listing")
    charts = {metric: _plot_chart(points, labels, metric) for metric in METRICS}
    figures = "".join(_plot_figure(metric, charts[metric]) for metric in METRICS[:3])
    alternatives = "".join(
        f'<template data-plot-template="{metric.field}">{charts[metric]}</template>'
        for metric in METRICS[3:]
    )
    return f"""<div class="similarity-plots">{figures}{alternatives}</div>
      <ul class="plot-legend">
        <li class="legend-selected">Selected listing</li>
        <li class="legend-recommendation">Recommendations</li>
        <li class="legend-candidate">Other listings with embeddings</li>
      </ul>
      <p class="plot-caption">Up to {SIMILARITY_PLOT_LIMIT} closest listings in this city and state.
        Cosine similarity is 1 minus cosine distance. Higher scores indicate closer matches.</p>"""
