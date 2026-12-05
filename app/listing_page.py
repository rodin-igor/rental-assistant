"""Render source listing fields for the dedicated detail page."""

from html import escape
from urllib.parse import quote

from app.agent import Listing, SearchFilters
from app.listings import SIMILARITY_PLOT_LIMIT, SimilarityPoint, SimilarityResults

PET_POLICY = {True: "Allowed", False: "Not allowed", None: "Unknown"}


def filter_differences(listing: Listing, filters: SearchFilters) -> list[str]:
    differences = []
    budget = filters.max_monthly_rent
    if budget is not None and listing.monthly_rent > budget:
        differences.append(f"${listing.monthly_rent - budget:,.2f} above your budget")
    if filters.bedrooms and listing.bedrooms not in filters.bedrooms:
        differences.append(
            "Bedroom count unknown" if listing.bedrooms is None else "Outside your bedroom choices"
        )
    for name, wanted, actual in (
        ("Dogs", filters.dogs_allowed, listing.dogs_allowed),
        ("Cats", filters.cats_allowed, listing.cats_allowed),
    ):
        if wanted is not None and actual is not wanted:
            differences.append(f"{name}: {PET_POLICY[actual].lower()}")
    return differences


def _icon(name: str) -> str:
    return f'<svg aria-hidden="true"><use href="/assets/icons.svg#{name}"></use></svg>'


def _pet_fact(label: str, glyph: str, policy: bool | None) -> str:
    style = ' class="allowed"' if policy is True else ""
    return f"<span{style}>{_icon(glyph)}{label}: {PET_POLICY[policy].lower()}</span>"


def _card_facts(match: Listing) -> str:
    bedroom_labels = {None: "Unknown bedrooms", 0: "Studio"}
    bedrooms = bedroom_labels.get(match.bedrooms, f"{match.bedrooms} bed")
    amenities = "".join(
        f"<span>{_icon('check')}{escape(tag)}</span>" for tag in match.amenities[:2]
    )
    size = f"<span>{match.square_feet:,} sq ft</span>" if match.square_feet is not None else ""
    return (
        f'<div class="listing-facts"><span>{_icon("bed-double")}{bedrooms}</span>'
        f'{_pet_fact("Dogs", "dog", match.dogs_allowed)}'
        f'{_pet_fact("Cats", "cat", match.cats_allowed)}{amenities}{size}</div>'
    )


def recommendation_card(
    match: Listing, score: float, selected_amenities: set[str], filters: SearchFilters | None
) -> str:
    shared = [tag for tag in match.amenities if tag.casefold() in selected_amenities]
    overlap = f"<p>Both list {escape(', '.join(shared))}</p>" if shared else ""
    differences = filter_differences(match, filters) if filters is not None else []
    notes = f'<p class="differences">{escape(" · ".join(differences))}</p>' if differences else ""
    path = quote(match.id, safe="")
    title = escape(match.title or "Apartment listing")
    return (
        f'<li class="listing-card"><div class="listing-cover">{_icon("building-2")}</div>'
        f'<div class="listing-body"><h3><a href="/listings/{path}">{title}</a></h3>'
        f'<p class="listing-location">{escape(f"{match.city}, {match.state}")}</p>'
        f'<p class="listing-rent">${match.monthly_rent:,.2f} / mo</p>{_card_facts(match)}'
        f'<p class="recommendation-score">Cosine similarity {score:.3f}</p>'
        f'{overlap}{notes}</div></li>'
    )


def _plot_dot(point: SimilarityPoint, x: float, y: float, kind: str, label: str) -> str:
    radius = 3 if kind == "candidate" else 6
    title = f"{label}: ${point.monthly_rent:,.2f} per month, cosine similarity {point.score:.3f}"
    return (
        f'<circle class="plot-{kind}" cx="{x:.1f}" cy="{y:.1f}" r="{radius}">'
        f"<title>{escape(title)}</title></circle>"
    )


def similarity_plot(selected: Listing, results: SimilarityResults) -> str:
    anchor = SimilarityPoint(id=selected.id, monthly_rent=selected.monthly_rent, score=1)
    points = [*results.points, anchor]
    lowest_score = max(-1, min(point.score for point in points) - .02)
    score_span = 1 - lowest_score
    lowest_rent = max(0, min(point.monthly_rent for point in points) - 50)
    rent_span = max(point.monthly_rent for point in points) + 50 - lowest_rent
    recommendations = {match.id: match.title or "Recommended listing" for match in results.matches}
    dots: dict[str, list[str]] = {"candidate": [], "recommendation": [], "selected": []}
    for point in points:
        x = 78 + 518 * (point.score - lowest_score) / score_span
        y = 197 - 179 * (point.monthly_rent - lowest_rent) / rent_span
        kind = "recommendation" if point.id in recommendations else "candidate"
        if point.id == anchor.id:
            kind = "selected"
        label = (
            (selected.title or "Selected listing")
            if kind == "selected"
            else recommendations.get(point.id, f"Listing {point.id}")
        )
        dots[kind].append(_plot_dot(point, x, y, kind, label))
    ticks = "".join(
        f'<path d="M78 {197 - 179 * fraction:.1f}H596"/>'
        f'<text x="70" y="{201 - 179 * fraction:.1f}" text-anchor="end">'
        f'${lowest_rent + rent_span * fraction:,.0f}</text>'
        f'<text x="{78 + 518 * fraction:.1f}" y="217" text-anchor="middle">'
        f'{lowest_score + score_span * fraction:.2f}</text>'
        for fraction in (0, .25, .5, .75, 1)
    )
    marks = "".join(dot for group in dots.values() for dot in group)
    return f"""<figure class="similarity-figure">
      <svg viewBox="0 0 620 248" role="img" aria-labelledby="plot-title plot-description">
        <title id="plot-title">Monthly rent and cosine similarity</title>
        <desc id="plot-description">Rent increases upwards. Similarity to the selected
          apartment increases to the right. The recommended listings are highlighted
          and their scores are listed on the cards below.</desc>
        <g class="plot-ticks">{ticks}</g>{marks}
        <text transform="translate(14 108) rotate(-90)" text-anchor="middle">Monthly rent</text>
        <text x="337" y="239" text-anchor="middle">Cosine similarity</text>
      </svg>
      <figcaption>
        <ul class="plot-legend">
          <li class="legend-selected">Selected listing</li>
          <li class="legend-recommendation">Recommendations</li>
          <li class="legend-candidate">Other listings with embeddings</li>
        </ul>
        <p>Up to {SIMILARITY_PLOT_LIMIT} closest listings in this city and state.
          Cosine similarity is 1 minus cosine distance. Higher scores indicate closer matches.</p>
      </figcaption>
    </figure>"""


def render_recommendations(
    selected: Listing, results: SimilarityResults | None, filters: SearchFilters | None
) -> str:
    if results is None:
        return "<p>Similar apartments are temporarily unavailable.</p>"
    if not results.matches:
        return "<p>No similar apartments are available for this listing yet.</p>"
    tags = {tag.casefold() for tag in selected.amenities}
    scores = {point.id: point.score for point in results.points}
    cards = "".join(
        recommendation_card(match, scores[match.id], tags, filters) for match in results.matches
    )
    return (
        "<p>Other listings in the same city and state, ranked by similarity "
        f'in descriptions and amenities.</p>{similarity_plot(selected, results)}'
        f'<ul class="listing-grid">{cards}</ul>'
    )


def render_listing(
    listing: Listing, matches: SimilarityResults | None, filters: SearchFilters | None = None
) -> str:
    title = escape(listing.title or "Apartment listing")
    location = escape(f"{listing.city}, {listing.state}")
    description = escape(listing.description or "No description provided.")
    fields = {
        "Monthly rent": f"${listing.monthly_rent:,.2f}",
        "Bedrooms": listing.bedrooms,
        "Bathrooms": listing.bathrooms,
        "Square feet": listing.square_feet,
        "Address": listing.address,
        "Dogs": PET_POLICY[listing.dogs_allowed],
        "Cats": PET_POLICY[listing.cats_allowed],
        "Amenities": ", ".join(listing.amenities) or None,
        "Source": listing.source,
        "Listing ID": listing.id,
    }
    details = "".join(
        f"<div><dt>{label}</dt><dd>{escape(str(value) if value is not None else 'Unknown')}</dd></div>"
        for label, value in fields.items()
    )
    recommendations = render_recommendations(listing, matches, filters)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} | Rental Assistant</title>
  <link rel="stylesheet" href="/assets/search.css">
</head>
<body class="listing-detail">
  <nav><a href="/">Rental search</a></nav>
  <main>
    <h1>{title}</h1>
    <p>{location} · Historical rental listing</p>
    <section class="panel" aria-label="Listing details"><dl>{details}</dl></section>
    <section class="panel" aria-labelledby="description">
      <h2 id="description">Listing description</h2><p class="description">{description}</p>
    </section>
    <section class="panel" aria-labelledby="similar-apartments">
      <h2 id="similar-apartments">Similar apartments</h2>
      {recommendations}
    </section>
  </main>
</body>
</html>"""
