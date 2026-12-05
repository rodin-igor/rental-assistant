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
    body {{ font-family: system-ui, sans-serif; margin: 2rem auto; padding: 0 1rem;
           max-width: 54rem; color: #243044; background: #f7f9fc; line-height: 1.5; }}
    section {{ padding: 1rem; margin-bottom: 1rem; border: 1px solid #ccd3dd;
              border-radius: .6rem; background: white; }}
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
