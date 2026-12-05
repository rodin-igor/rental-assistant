"""Routes and a minimal page for the rental assistant prototype."""

import os
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic_ai.models import Model

from app import listings, workspaces
from app.agent import (
    AgentUnavailableError,
    ApplyRequest,
    PageRequest,
    SearchRequest,
    SearchResponse,
    model_dependency,
)
from app.listing_page import render_listing
from app.service import apply_filters, browse_page, interpret_search

load_dotenv()

app = FastAPI(title="Rental Assistant")

PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Rental Assistant</title>
  <style>
    * { box-sizing: border-box; }
    body { font-family: system-ui, sans-serif; margin: 2rem auto; padding: 0 1rem;
           max-width: 68rem; color: #243044; background: #f7f9fc; line-height: 1.5; }
    h1 { margin-bottom: .25rem; }
    h2 { margin-top: 0; }
    .layout { display: grid; grid-template-columns: minmax(15rem, 1fr) 2fr; gap: 1rem; }
    section, aside { border: 1px solid #ccd3dd; border-radius: .6rem; background: white;
                     padding: 1.1rem; margin-bottom: 1rem; }
    label { display: block; margin-top: .75rem; font-weight: 600; }
    input, select, textarea, button { font: inherit; }
    input, select, textarea { width: 100%; padding: .5rem; border: 1px solid #9baabc;
                             border-radius: .3rem; color: inherit; background: white; }
    textarea { resize: vertical; }
    button { margin-top: .75rem; padding: .5rem 1rem; border-radius: .3rem;
             border: 1px solid #24476f; background: #24476f; color: white; cursor: pointer; }
    button:disabled { opacity: .6; cursor: wait; }
    button.secondary { color: #24476f; background: white; }
    :focus-visible { outline: 3px solid #d59a32; outline-offset: 2px; }
    fieldset { border: 0; padding: 0; margin: 0; min-width: 0; }
    summary { cursor: pointer; font-weight: 700; }
    .hint { color: #59697c; font-size: .9rem; }
    #conversation { list-style: none; padding: 0; }
    #conversation li { border-radius: .4rem; padding: .7rem; margin-bottom: .6rem;
                        background: #f0f4f9; overflow-wrap: anywhere; }
    #conversation li[data-role="user"] { background: #e5eefb; margin-left: 1rem; }
    #conversation li[data-role="application"] { background: #f4f5f6; font-size: .9rem; }
    #conversation p { white-space: pre-wrap; margin: .25rem 0 0; }
    #request-status, #filter-status { white-space: pre-wrap; }
    .error { color: #982e24; }
    #listing-results { list-style: none; padding: 0; }
    #listing-results li { border-top: 1px solid #e1e6ee; padding: .75rem 0;
                          overflow-wrap: anywhere; }
    #listing-results a { font-weight: 700; color: #24476f; }
    #listing-results p { margin: .15rem 0 0; }
    .pagination { display: flex; gap: .5rem; flex-wrap: wrap; align-items: end; }
    .pagination select { width: auto; }
    @media (max-width: 42rem) { .layout { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <h1>Rental Assistant</h1>
  <p>Describe what you need, then review your filters or edit them directly.</p>
  <div class="layout">
    <aside aria-label="Search filters">
      <details id="filters-details">
        <summary>Editable filters</summary>
        <p class="hint">Click Apply filters to use direct edits. Applying also clears any unsent message.</p>
        <form id="filters-form" action="/filters/apply" method="post">
          <fieldset id="filter-fields">
            <label for="city">City</label><input id="city" name="city">
            <label for="state">State</label><input id="state" name="state">
            <label for="bedrooms">Bedrooms</label>
            <input id="bedrooms" name="bedrooms" type="number" step="1">
            <label for="max_monthly_rent">Maximum monthly rent ($)</label>
            <input id="max_monthly_rent" name="max_monthly_rent" type="number" step="any">
            <label for="dogs_allowed">Dogs allowed</label>
            <select id="dogs_allowed" name="dogs_allowed">
              <option value="">Unspecified</option>
              <option value="true">Yes</option><option value="false">No</option>
            </select>
            <label for="cats_allowed">Cats allowed</label>
            <select id="cats_allowed" name="cats_allowed">
              <option value="">Unspecified</option>
              <option value="true">Yes</option><option value="false">No</option>
            </select>
            <label for="amenities">Amenities (comma-separated)</label>
            <input id="amenities" name="amenities">
            <button id="apply-button" type="submit">Apply filters</button>
            <button class="secondary" id="clear-filters" type="button">Clear filters</button>
          </fieldset>
        </form>
      </details>
      <p id="filter-status" role="status">No filters applied yet.</p>
    </aside>
    <main>
      <section aria-labelledby="chat-heading">
        <h2 id="chat-heading">Chat</h2>
        <ol id="conversation" aria-label="Conversation" aria-live="polite"></ol>
        <form id="search-form" action="/search" method="post">
          <label for="message">Describe your rental needs</label>
          <textarea id="message" name="message" rows="3" required
            placeholder="Two bedrooms in Honolulu, HI, up to $2,500, with dogs allowed"></textarea>
          <p class="hint">Press Ctrl+Enter to send. Chat uses your applied filters and conversation.</p>
          <button id="submit" type="submit">Send</button>
          <button class="secondary" id="clear-chat" type="button">Clear chat</button>
        </form>
        <p id="request-status" role="status" aria-live="polite"></p>
      </section>
      <section aria-labelledby="results-heading">
        <h2 id="results-heading">Results</h2>
        <p id="results" role="status">Search for a city and state to see listings.</p>
        <div class="pagination" aria-label="Result pages">
          <label for="page-size">Listings per page
            <select id="page-size">
              <option value="10">10</option>
              <option value="20">20</option>
              <option value="50">50</option>
              <option value="100">100</option>
            </select>
          </label>
          <button id="previous-page" type="button" disabled>Previous</button>
          <button id="next-page" type="button" disabled>Next</button>
        </div>
        <ul id="listing-results"></ul>
      </section>
    </main>
  </div>
  <script>
    const field = (id) => document.getElementById(id);
    const textFields = ['city', 'state'];
    const numberFields = ['bedrooms', 'max_monthly_rent'];
    const petFields = ['dogs_allowed', 'cats_allowed'];
    const filtersCleared = 'Filters cleared.';
    const emptyFilters = () => ({
      city: null, state: null, bedrooms: null,
      max_monthly_rent: null, dogs_allowed: null, cats_allowed: null, amenities: [],
    });
    const state = {
      appliedFilters: emptyFilters(),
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
      field('previous-page').disabled = busy || !state.page || state.page.page === 1;
      field('next-page').disabled = busy || !state.page?.has_next;
    }

    function requestStatus(text, error = false) {
      field('request-status').textContent = text;
      field('request-status').className = error ? 'error' : '';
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
      filters.amenities = field('amenities').value.split(',')
        .map((item) => item.trim()).filter(Boolean);
      return filters;
    }

    function showFilters(filters) {
      for (const key of [...textFields, ...numberFields, ...petFields]) {
        field(key).value = filters[key] === null ? '' : String(filters[key]);
      }
      field('amenities').value = filters.amenities.join(', ');
      field('filters-details').open = true;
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
      if (data.search_performed) showListings(data.listings, data.page);
    }

    function showListings(listings, page) {
      state.listingIds = listings.map((listing) => listing.id);
      state.page = page;
      field('page-size').value = String(page.page_size);
      field('results').textContent = listings.length
        ? `Page ${page.page} · ${listings.length} matching listings shown.`
        : 'No matching listings. Try changing your filters.';
      const cards = listings.map((listing) => {
        const card = document.createElement('li');
        const link = document.createElement('a');
        link.href = '/listings/' + encodeURIComponent(listing.id);
        link.textContent = listing.title || 'Apartment listing';
        const summary = document.createElement('p');
        const rent = new Intl.NumberFormat('en-US', {
          style: 'currency', currency: 'USD', maximumFractionDigits: 2,
        }).format(listing.monthly_rent);
        const bedrooms = listing.bedrooms === null ? 'Unknown bedrooms'
          : listing.bedrooms === 0 ? 'Studio' : `${listing.bedrooms} bed`;
        summary.textContent = `${listing.city}, ${listing.state} · ${rent}/mo · ${bedrooms}`;
        card.append(link, summary);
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

    function recordSnapshot(filters) {
      recordEntry('application', state.clarificationQuestion
        ? 'Pending filter draft: ' + state.clarificationQuestion
        : 'Filters applied.', filters);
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
        if (saved.page !== null) showListings(saved.listings, saved.page);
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
        if (data.filters_updated) recordSnapshot(data.filters);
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
      field('filter-status').textContent = 'Unapplied edits. Click Apply filters to use them.';
    });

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
        showListings(data.listings, data.page);
        await saveCurrentSearch();
      } catch (error) {
        field('page-size').value = String(state.page.page_size);
        requestStatus(error.message || 'Unable to load this result page.', true);
      } finally {
        setBusy(false);
      }
    }

    field('previous-page').addEventListener('click', () => changePage(state.page.page - 1));
    field('next-page').addEventListener('click', () => changePage(state.page.page + 1));
    field('page-size').addEventListener('change', () => changePage(1));
    field('clear-chat').addEventListener('click', () => resetWorkspace(clearChat, 'Chat cleared.'));
    field('clear-filters').addEventListener('click', () => resetWorkspace(clearFilters, filtersCleared));

    restoreSavedSearch();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    """Show the prototype page."""
    return PAGE


@app.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest, model: Annotated[Model, Depends(model_dependency)]
) -> SearchResponse:
    """Interpret a new message using the supplied history and current state."""
    return await interpret_search(request, model)


@app.post("/filters/apply", response_model=SearchResponse)
async def apply(request: ApplyRequest) -> SearchResponse:
    """Accept direct edits without model access."""
    return await apply_filters(request)


@app.get("/listings/{listing_id}", response_class=HTMLResponse)
def listing_detail(listing_id: str) -> str:
    """Show a source listing by ID."""
    listing = listings.get_listing(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    return render_listing(listing)


@app.post("/listings/page", response_model=SearchResponse)
async def listing_page(request: PageRequest) -> SearchResponse:
    return await browse_page(request)


@app.get("/workspace")
def load_workspace(request: Request, response: Response) -> workspaces.RestoredWorkspace | None:
    response.headers["Cache-Control"] = "no-store"
    return workspaces.load_workspace(request.cookies.get(workspaces.COOKIE_NAME))


@app.put("/workspace", status_code=204)
def save_workspace(snapshot: workspaces.WorkspaceSnapshot, request: Request) -> Response:
    token = workspaces.save_workspace(request.cookies.get(workspaces.COOKIE_NAME), snapshot)
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.set_cookie(
        workspaces.COOKIE_NAME,
        token,
        max_age=workspaces.COOKIE_MAX_AGE,
        httponly=True,
        secure=request.url.scheme == "https" or bool(os.getenv("K_SERVICE")),
        samesite="lax",
    )
    return response


@app.exception_handler(AgentUnavailableError)
@app.exception_handler(listings.ListingsUnavailableError)
@app.exception_handler(workspaces.WorkspaceUnavailableError)
async def unavailable(
    request: Request,
    error: AgentUnavailableError | listings.ListingsUnavailableError | workspaces.WorkspaceUnavailableError,
) -> JSONResponse:
    """Return only application-authored errors, never raw provider details."""
    return JSONResponse(status_code=503, content={"detail": str(error)})
