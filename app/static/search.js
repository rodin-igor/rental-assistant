const field = (id) => document.getElementById(id);
const textFields = ['city', 'state'];
const numberFields = ['max_monthly_rent'];
const petFields = ['dogs_allowed', 'cats_allowed'];
const bedroomMin = field('bedroom-min');
const bedroomMax = field('bedroom-max');
const bedroomLimit = Number(bedroomMax.max);
const bedroomList = new Intl.ListFormat('en', {type: 'disjunction'});
const previousButtons = [field('previous-page-top'), field('previous-page')];
const nextButtons = [field('next-page-top'), field('next-page')];
const filterLabels = {
  city: 'City', state: 'State', bedrooms: 'Bedrooms', max_monthly_rent: 'Max rent',
  dogs_allowed: 'Dogs', cats_allowed: 'Cats', amenities: 'Amenities',
};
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
const amenityNames = new Set([...amenityIcons.keys()].map(name => name.toLowerCase()));
const filtersCleared = 'Filters cleared.';
const emptyFilters = () => ({
  city: null, state: null, bedrooms: [],
  max_monthly_rent: null, dogs_allowed: null, cats_allowed: null, amenities: [],
});
const state = {
  appliedFilters: emptyFilters(),
  bedroomChoices: [],
  draftFilters: null,
  clarificationQuestion: null,
  history: [],
  listingIds: null,
  page: null,
  busy: false,
};

function setBusy(busy) {
  state.busy = busy;
  for (const id of ['submit', 'clear-chat', 'apply-button', 'message', 'filter-fields', 'page-size']) {
    field(id).disabled = busy;
  }
  for (const button of previousButtons) {
    button.disabled = busy || !state.page || state.page.page === 1;
  }
  for (const button of nextButtons) button.disabled = busy || !state.page?.has_next;
}

function requestStatus(text, error = false) {
  field('request-status').textContent = text;
  field('request-status').className = error ? 'error' : '';
}

function icon(name) {
  const namespace = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(namespace, 'svg');
  const use = document.createElementNS(namespace, 'use');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '/assets/icons.svg#' + name);
  svg.append(use);
  return svg;
}

function amenityOption(label, iconName) {
  const control = document.createElement('label');
  control.className = 'amenity';
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.name = 'amenities';
  input.value = label;
  control.append(input, icon(iconName), label);
  return control;
}

function selectedOptions(container) {
  return [...field(container).querySelectorAll('input:checked')].map(input => input.value);
}

const bedroomLabel = (count) => count === 0 ? 'Studio' : String(count);

function showBedroomRange(counts) {
  state.bedroomChoices = counts;
  const first = counts[0] ?? 0;
  const last = counts.at(-1) ?? bedroomLimit;
  const fitsRange = last <= bedroomLimit && (!counts.length || counts.length === last - first + 1);
  bedroomMin.value = String(Math.min(first, bedroomLimit));
  bedroomMax.value = String(Math.min(last, bedroomLimit));
  bedroomMin.setAttribute('aria-valuetext', bedroomLabel(Number(bedroomMin.value)));
  bedroomMax.setAttribute('aria-valuetext', bedroomLabel(Number(bedroomMax.value)));
  bedroomMin.parentElement.toggleAttribute('data-overlap', bedroomMin.value === bedroomMax.value);
  const selection = field('range-selection');
  selection.hidden = !fitsRange;
  selection.style.left = `${Number(bedroomMin.value) / bedroomLimit * 100}%`;
  selection.style.right = `${100 - Number(bedroomMax.value) / bedroomLimit * 100}%`;
  field('bedroom-range-note').hidden = fitsRange;
  let label = 'Any bedrooms';
  if (counts.length === 1) {
    label = first === 0 ? 'Studio' : `${first} ${first === 1 ? 'bedroom' : 'bedrooms'}`;
  } else if (counts.length > 1) {
    label = fitsRange ? `${bedroomLabel(first)}–${last} bedrooms`
      : `${bedroomList.format(counts.map(bedroomLabel))} bedrooms`;
  }
  field('bedroom-range-value').textContent = label;
}

function selectBedroomRange(event) {
  const min = Number(bedroomMin.value);
  const max = Number(bedroomMax.value);
  const start = event.target === bedroomMin ? Math.min(min, max) : min;
  const end = event.target === bedroomMax ? Math.max(min, max) : max;
  const counts = start === 0 && end === bedroomLimit
    ? []
    : Array.from({length: end - start + 1}, (_, index) => start + index);
  showBedroomRange(counts);
}

function amenityRequirements() {
  const freeText = field('amenities').value.split(',').map(term => term.trim()).filter(Boolean);
  const terms = [...selectedOptions('amenity-options'), ...freeText];
  return [...new Map(terms.map(term => [term.toLowerCase(), term])).values()];
}

function refreshFilterChoices() {
  const count = amenityRequirements().length;
  field('amenity-count').textContent = count ? `(${count} selected)` : '';
}

function readFilters() {
  const filters = {};
  for (const key of textFields) filters[key] = field(key).value.trim() || null;
  for (const key of numberFields) {
    filters[key] = field(key).value === '' ? null : Number(field(key).value);
  }
  for (const key of petFields) {
    filters[key] = field(key).value === '' ? null : field(key).value === 'true';
  }
  filters.bedrooms = state.bedroomChoices;
  filters.amenities = amenityRequirements();
  return filters;
}

function showFilters(filters) {
  for (const key of [...textFields, ...numberFields, ...petFields]) {
    field(key).value = filters[key] === null ? '' : String(filters[key]);
  }
  showBedroomRange(filters.bedrooms);
  const selected = new Set(filters.amenities.map(term => term.toLowerCase()));
  for (const control of field('amenity-options').querySelectorAll('input')) {
    control.checked = selected.has(control.value.toLowerCase());
  }
  field('amenities').value = filters.amenities.filter(term => !amenityNames.has(term.toLowerCase())).join(', ');
  refreshFilterChoices();
}

function acceptCandidate(data) {
  if (!data.filters_updated) return;
  const candidate = structuredClone(data.filters);
  state.clarificationQuestion = data.clarification_question;
  if (state.clarificationQuestion) {
    state.draftFilters = candidate;
    field('filter-status').textContent = 'Draft needs clarification: ' + state.clarificationQuestion;
  } else {
    state.appliedFilters = candidate;
    state.draftFilters = null;
    field('filter-status').textContent = 'Filters applied.';
  }
  showFilters(candidate);
  if (data.search_performed) showListings(data.listings, data.page, data.search_query);
}

function showQuery(query) {
  const details = field('search-query');
  details.hidden = !query;
  if (!query) details.open = false;
  field('query-statement').textContent = query?.sql ?? '';
  field('query-parameters').textContent = query ? JSON.stringify(query.parameters, null, 2) : '';
}

function showListings(listings, page, query) {
  state.listingIds = listings.map((listing) => listing.id);
  state.page = page;
  showQuery(query);
  field('page-size').value = String(page.page_size);
  field('results').textContent = listings.length
    ? `Page ${page.page} · ${listings.length} matching listings shown.`
    : 'No matching listings. Try changing your filters.';
  const cards = listings.map((listing) => {
    const card = document.createElement('li');
    card.className = 'listing-card';
    const cover = document.createElement('div');
    cover.className = 'listing-cover';
    cover.append(icon('building-2'));
    const body = document.createElement('div');
    body.className = 'listing-body';
    const title = document.createElement('h3');
    const link = document.createElement('a');
    link.href = '/listings/' + encodeURIComponent(listing.id);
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
    card.append(cover, body);
    return card;
  });
  field('listing-results').replaceChildren(...cards);
}

function recordEntry(role, content, filters = null) {
  const entry = {role, content};
  if (filters !== null) entry.filters = structuredClone(filters);
  state.history.push(entry);
  const item = document.createElement('li');
  item.dataset.role = role;
  const label = document.createElement('strong');
  label.textContent = role === 'user' ? 'You' : role === 'assistant' ? 'Assistant' : 'Filters';
  const text = document.createElement('p');
  text.textContent = content;
  item.append(label, text);
  field('conversation').append(item);
}

function recordSnapshot(filters, evidence = []) {
  const status = state.clarificationQuestion
    ? 'Pending filter draft: ' + state.clarificationQuestion
    : 'Filters applied.';
  const phrases = evidence.map(({field, phrase}) => `${filterLabels[field]} ← “${phrase}”`);
  recordEntry('application', [status, ...phrases].join('\n'), filters);
}

async function rememberSearch() {
  const response = await fetch('/workspace', {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      applied_filters: state.appliedFilters,
      draft_filters: state.draftFilters,
      clarification_question: state.clarificationQuestion,
      history: state.history,
      listing_ids: state.listingIds,
      page: state.page,
    }),
  });
  if (!response.ok) throw new Error('Could not save search.');
}

async function saveCurrentSearch(message = '') {
  try {
    await rememberSearch();
    requestStatus(message);
  } catch {
    requestStatus('Your changes could not be saved. They may be lost when you reload.', true);
  }
}

function appliedFilterStatus() {
  field('filter-status').textContent = state.page
    ? 'Filters applied.'
    : 'No filters applied yet.';
}

function clearChat() {
  state.history = [];
  field('conversation').replaceChildren();
  field('message').value = '';
  if (state.draftFilters !== null) {
    state.draftFilters = null;
    state.clarificationQuestion = null;
    showFilters(state.appliedFilters);
    appliedFilterStatus();
  }
}

function clearFilters() {
  state.appliedFilters = emptyFilters();
  state.draftFilters = null;
  state.clarificationQuestion = null;
  state.listingIds = null;
  state.page = null;
  showFilters(state.appliedFilters);
  appliedFilterStatus();
  field('listing-results').replaceChildren();
  showQuery(null);
  field('results').textContent = 'Search for a city and state to see listings.';
  recordEntry('application', filtersCleared, state.appliedFilters);
}

function activeHistory() {
  const reset = state.history.findLastIndex(
    (entry) => entry.role === 'application' && entry.content === filtersCleared,
  );
  return state.history.slice(reset + 1);
}

async function resetWorkspace(reset, message) {
  if (state.busy) return;
  setBusy(true);
  try {
    reset();
    await saveCurrentSearch(message);
  } finally {
    setBusy(false);
  }
}

async function restoreSavedSearch() {
  setBusy(true);
  try {
    const response = await fetch('/workspace');
    if (!response.ok) throw new Error('Could not restore search.');
    const saved = await response.json();
    if (!saved) return;
    state.appliedFilters = saved.applied_filters;
    state.draftFilters = saved.draft_filters;
    state.clarificationQuestion = saved.clarification_question;
    for (const entry of saved.history) {
      recordEntry(entry.role, entry.content, entry.filters ?? null);
    }
    showFilters(state.draftFilters ?? state.appliedFilters);
    if (saved.page !== null) showListings(saved.listings, saved.page, saved.search_query);
    if (state.clarificationQuestion) {
      field('filter-status').textContent = 'Draft needs clarification: ' + state.clarificationQuestion;
    } else {
      appliedFilterStatus();
    }
  } catch {
    requestStatus('Your saved search could not be restored. Reload to try again.', true);
  } finally {
    setBusy(false);
  }
}

async function post(path, payload) {
  const response = await fetch(path, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let message = 'The request failed. Your changes are preserved; please try again.';
    try {
      const data = await response.json();
      if (typeof data.detail === 'string') message = data.detail;
      else if (response.status === 422) message = 'Check the entered values and try again.';
    } catch { /* Use the safe fallback for non-JSON errors. */ }
    throw new Error(message);
  }
  return response.json();
}

field('search-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (state.busy) return;
  const message = field('message').value.trim();
  if (!message) { requestStatus('Please enter a rental request.', true); return; }
  setBusy(true);
  requestStatus('Understanding your request...');
  try {
    const data = await post('/search', {
      message, filters: state.appliedFilters,
      page_size: Number(field('page-size').value),
      draft_filters: state.draftFilters,
      clarification_question: state.clarificationQuestion,
      history: activeHistory(),
    });
    acceptCandidate(data);
    recordEntry('user', message);
    const reply = [data.message, data.filters_updated && data.clarification_question]
      .filter((text, index, all) => text && all.indexOf(text) === index).join('\n');
    recordEntry('assistant', reply);
    if (data.filters_updated) recordSnapshot(data.filters, data.filter_evidence);
    field('message').value = '';
    await saveCurrentSearch();
  } catch (error) {
    requestStatus(error.message || 'Unable to send. Your changes are preserved.', true);
  } finally {
    setBusy(false);
  }
});

field('filters-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (state.busy) return;
  const filters = readFilters();
  setBusy(true);
  requestStatus('Applying your filters...');
  try {
    const data = await post('/filters/apply', {
      filters, page_size: Number(field('page-size').value),
    });
    acceptCandidate(data);
    recordSnapshot(data.filters);
    field('message').value = '';
    await saveCurrentSearch();
  } catch (error) {
    requestStatus(error.message || 'Unable to apply. Your changes are preserved.', true);
  } finally {
    setBusy(false);
  }
});

field('filter-fields').addEventListener('input', () => {
  refreshFilterChoices();
  field('filter-status').textContent = 'Unapplied edits. Click Apply filters to use them.';
});

bedroomMin.addEventListener('input', selectBedroomRange);
bedroomMax.addEventListener('input', selectBedroomRange);

field('message').addEventListener('keydown', (event) => {
  if (event.key !== 'Enter' || !event.ctrlKey || event.isComposing) return;
  event.preventDefault();
  if (!state.busy && !event.repeat) field('search-form').requestSubmit(field('submit'));
});

field('listing-results').addEventListener('click', (event) => {
  if (state.busy) event.preventDefault();
});

async function changePage(page) {
  if (state.busy || !state.page) return;
  setBusy(true);
  try {
    const data = await post('/listings/page', {
      filters: state.appliedFilters, page, page_size: Number(field('page-size').value),
    });
    if (!data.search_performed) throw new Error('Apply a complete location before browsing.');
    showListings(data.listings, data.page, data.search_query);
    await saveCurrentSearch();
  } catch (error) {
    field('page-size').value = String(state.page.page_size);
    requestStatus(error.message || 'Unable to load this result page.', true);
  } finally {
    setBusy(false);
  }
}

for (const button of previousButtons) {
  button.addEventListener('click', () => changePage(state.page.page - 1));
}
for (const button of nextButtons) {
  button.addEventListener('click', () => changePage(state.page.page + 1));
}
field('page-size').addEventListener('change', () => changePage(1));
field('clear-chat').addEventListener('click', () => resetWorkspace(clearChat, 'Chat cleared.'));
field('clear-filters').addEventListener('click', () => resetWorkspace(clearFilters, filtersCleared));

field('amenity-options').replaceChildren(...[...amenityIcons].map(
  ([label, glyph]) => amenityOption(label, glyph),
));
showBedroomRange([]);
restoreSavedSearch();
