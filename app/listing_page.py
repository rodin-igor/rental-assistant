"""Render source listing fields for the dedicated detail page."""

from html import escape

from app.agent import Listing


def render_listing(listing: Listing) -> str:
    pets = {True: "Allowed", False: "Not allowed", None: "Unknown"}
    title = escape(listing.title or "Apartment listing")
    location = escape(f"{listing.city}, {listing.state}")
    description = escape(listing.description or "No description provided.")
    fields = {
        "Monthly rent": f"${listing.monthly_rent:,.2f}",
        "Bedrooms": listing.bedrooms,
        "Bathrooms": listing.bathrooms,
        "Square feet": listing.square_feet,
        "Address": listing.address,
        "Dogs": pets[listing.dogs_allowed],
        "Cats": pets[listing.cats_allowed],
        "Amenities": ", ".join(listing.amenities) or None,
        "Source": listing.source,
        "Listing ID": listing.id,
    }
    details = "".join(
        f"<div><dt>{label}</dt><dd>{escape(str(value) if value is not None else 'Unknown')}</dd></div>"
        for label, value in fields.items()
    )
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
  </main>
</body>
</html>"""
