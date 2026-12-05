"""Render source listing fields for the dedicated detail page."""

from html import escape
from urllib.parse import quote

from app.agent import Listing, SearchFilters
from app.listings import SimilarityResults
from app.similarity_plot import render_similarity_plot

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
        f'in descriptions and amenities.</p>{render_similarity_plot(selected, results)}'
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
  <script src="/assets/likes.js" defer></script>
  <script src="/assets/similarity-plots.js" defer></script>
</head>
<body class="listing-detail">
  <nav class="page-links">
    <a href="/">Rental search</a>
    <a href="/liked-listings">Liked listings</a>
  </nav>
  <main>
    <h1>{title}</h1>
    <p>{location} · Historical rental listing</p>
    <div class="detail-actions">
      <button class="secondary like-button" type="button" data-like-id="{escape(listing.id)}"
        aria-label="Like {title}" aria-pressed="false" disabled>Like</button>
      <p class="like-status" data-like-status role="status"></p>
    </div>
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
