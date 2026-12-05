"""Render source listing fields for the dedicated detail page."""

from html import escape
from urllib.parse import quote

from app.agent import Listing, SearchFilters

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


def recommendation_card(
    match: Listing, selected_amenities: set[str], filters: SearchFilters | None
) -> str:
    title = escape(match.title or "Apartment listing")
    path = quote(match.id, safe="")
    bedrooms = "Bedroom count unknown" if match.bedrooms is None else f"Bedrooms: {match.bedrooms}"
    features = [bedrooms]
    if match.square_feet is not None:
        features.append(f"{match.square_feet:,} sq ft")
    features.extend(
        (f"Dogs: {PET_POLICY[match.dogs_allowed].lower()}",
         f"Cats: {PET_POLICY[match.cats_allowed].lower()}")
    )
    shared = [tag for tag in match.amenities if tag.casefold() in selected_amenities]
    overlap = f"<p>Both list {escape(', '.join(shared))}</p>" if shared else ""
    differences = filter_differences(match, filters) if filters is not None else []
    notes = f'<p class="differences">{escape(" · ".join(differences))}</p>' if differences else ""
    return (
        f'<li><h3><a href="/listings/{path}">{title}</a></h3>'
        f'<p>${match.monthly_rent:,.2f} per month · {escape(" · ".join(features))}</p>'
        f'{overlap}{notes}</li>'
    )


def render_recommendations(
    selected: Listing, matches: list[Listing] | None, filters: SearchFilters | None
) -> str:
    if matches is None:
        return "<p>Similar apartments are temporarily unavailable.</p>"
    if not matches:
        return "<p>No similar apartments are available for this listing yet.</p>"
    tags = {tag.casefold() for tag in selected.amenities}
    cards = "".join(recommendation_card(match, tags, filters) for match in matches)
    return (
        "<p>Other listings in the same city and state, ranked by similarity "
        f"in descriptions and amenities.</p><ul class=\"recommendations\">{cards}</ul>"
    )


def render_listing(
    listing: Listing, matches: list[Listing] | None, filters: SearchFilters | None = None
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
  <style>
    :root {{ color-scheme: light dark; }}
    body {{ font-family: system-ui, sans-serif; margin: 2rem auto; padding: 0 1rem;
           max-width: 54rem; color: light-dark(#172d2a, #f0f7f5);
           background: light-dark(#eaf5f3, #122521); line-height: 1.5; }}
    a {{ color: light-dark(#17685d, #9de1d2); }}
    section {{ padding: 1rem; margin-bottom: 1rem; border: 1px solid light-dark(#d0e4df, #3c5650);
              border-radius: 1rem; background: light-dark(#fffefa, #212b29); }}
    h1, p {{ overflow-wrap: anywhere; }}
    dl {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr)); gap: 1rem; }}
    dt {{ font-weight: 600; }}
    dd {{ margin: 0; overflow-wrap: anywhere; }}
    .description {{ white-space: pre-wrap; }}
    .recommendations {{ list-style: none; margin: 1rem 0 0; padding: 0; }}
    .recommendations li {{ padding: .75rem 0; border-top: 1px solid light-dark(#d0e4df, #3c5650); }}
    .recommendations h3, .recommendations p {{ margin: 0 0 .25rem; }}
    .differences {{ color: light-dark(#874713, #ffd09c); }}
  </style>
</head>
<body>
  <nav><a href="/">Rental search</a></nav>
  <main>
    <h1>{title}</h1>
    <p>{location} · Historical rental listing</p>
    <section aria-label="Listing details"><dl>{details}</dl></section>
    <section aria-labelledby="description">
      <h2 id="description">Listing description</h2><p class="description">{description}</p>
    </section>
    <section aria-labelledby="similar-apartments">
      <h2 id="similar-apartments">Similar apartments</h2>
      {recommendations}
    </section>
  </main>
</body>
</html>"""
