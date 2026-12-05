const amenityIcons = new Map([
  ['AC', 'fan'], ['Alarm', 'bell-ring'], ['Basketball', 'circle-dot'],
  ['Cable or Satellite', 'satellite-dish'], ['Clubhouse', 'users-round'], ['Dishwasher', 'utensils'],
  ['Doorman', 'concierge-bell'], ['Elevator', 'arrow-up-down'], ['Fireplace', 'flame'],
  ['Garbage Disposal', 'trash-2'], ['Gated', 'fence'], ['Golf', 'flag'], ['Gym', 'dumbbell'],
  ['Hot Tub', 'bath'], ['Internet Access', 'wifi'], ['Luxury', 'sparkles'],
  ['Parking', 'car-front'], ['Patio/Deck', 'trees'], ['Playground', 'ferris-wheel'],
  ['Pool', 'waves'], ['Refrigerator', 'refrigerator'], ['Storage', 'boxes'],
  ['TV', 'tv'], ['Tennis', 'circle-dot'], ['View', 'binoculars'],
  ['Washer Dryer', 'washing-machine'], ['Wood Floors', 'panels-top-left'],
]);

function icon(name) {
  const namespace = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(namespace, 'svg');
  const use = document.createElementNS(namespace, 'use');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '/assets/icons.svg#' + name);
  svg.append(use);
  return svg;
}

function renderListingCard(listing, showDetailLink = false) {
  const card = document.createElement('li');
  card.className = 'listing-card';
  const cover = document.createElement('div');
  cover.className = 'listing-cover';
  cover.append(icon('building-2'));
  const body = document.createElement('div');
  body.className = 'listing-body';
  const title = document.createElement('h3');
  const link = document.createElement('a');
  const detailPath = '/listings/' + encodeURIComponent(listing.id);
  link.href = detailPath;
  link.textContent = listing.title || 'Apartment listing';
  title.append(link);
  const location = document.createElement('p');
  location.className = 'listing-location';
  location.textContent = `${listing.city}, ${listing.state}`;
  const price = document.createElement('p');
  price.className = 'listing-rent';
  const rent = new Intl.NumberFormat('en-US', {
    style: 'currency', currency: 'USD', maximumFractionDigits: 2,
  }).format(listing.monthly_rent);
  price.textContent = rent + ' / mo';
  const facts = document.createElement('div');
  facts.className = 'listing-facts';
  function addFact(label, glyph, className = '') {
    const fact = document.createElement('span');
    fact.className = className;
    fact.append(icon(glyph), label);
    facts.append(fact);
  }
  const bedrooms = listing.bedrooms === null ? 'Unknown bedrooms'
    : listing.bedrooms === 0 ? 'Studio' : `${listing.bedrooms} bed`;
  addFact(bedrooms, 'bed-double');
  for (const [label, glyph, allowed] of [
    ['Dogs', 'dog', listing.dogs_allowed], ['Cats', 'cat', listing.cats_allowed],
  ]) {
    const policy = allowed === null ? 'unknown' : allowed ? 'allowed' : 'not allowed';
    addFact(`${label}: ${policy}`, glyph, allowed ? 'allowed' : '');
  }
  for (const amenity of listing.amenities.slice(0, 2)) {
    addFact(amenity, amenityIcons.get(amenity) || 'check');
  }
  body.append(title, location, price, facts);
  const actions = document.createElement('div');
  actions.className = 'listing-actions';
  actions.append(createLikeButton(listing.id, link.textContent));
  if (showDetailLink) {
    const details = document.createElement('a');
    details.className = 'detail-link';
    details.href = detailPath;
    details.textContent = 'View details';
    details.setAttribute('aria-label', 'View details for ' + link.textContent);
    actions.append(details);
  }
  body.append(actions);
  card.append(cover, body);
  return card;
}
