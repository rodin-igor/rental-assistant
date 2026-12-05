"""Coordinate interpretation and plain rules without putting decisions in routes."""

from openai import APIError
from pydantic_ai.exceptions import AgentRunError, ModelHTTPError
from pydantic_ai.models import Model
from starlette.concurrency import run_in_threadpool

from app import listings, workspaces
from app.agent import (
    AgentUnavailableError,
    ApplyRequest,
    Listing,
    PageInfo,
    PageRequest,
    PageSize,
    SearchFilters,
    SearchRequest,
    SearchResponse,
    interpret,
)
from app.rules import location_question, merge_filter_changes


def recommendation_context(
    listing: Listing, token: str | None
) -> tuple[listings.SimilarityResults | None, SearchFilters | None]:
    try:
        matches = listings.similar_listings(listing)
    except listings.ListingsUnavailableError:
        return None, None
    if not matches.matches:
        return matches, None
    try:
        return matches, workspaces.load_applied_filters(token)
    except workspaces.WorkspaceUnavailableError:
        return matches, None


async def _search_if_complete(
    filters: SearchFilters, message: str, question: str | None, page_size: PageSize, page: int = 1
) -> SearchResponse:
    if question is not None:
        return SearchResponse(
            message=message, filters=filters, clarification_question=question, filters_updated=True
        )
    matches = await run_in_threadpool(listings.find_listings, filters, page, page_size)
    page_info = PageInfo(page=page, page_size=page_size, has_next=len(matches) > page_size)
    return SearchResponse(
        message=message,
        filters=filters,
        listings=matches[:page_size],
        search_performed=True,
        filters_updated=True,
        page=page_info,
        search_query=listings.search_query(filters, page_info),
    )


async def apply_filters(request: ApplyRequest) -> SearchResponse:
    """Search with a direct snapshot without asking a model to interpret it."""
    question = location_question(request.filters.city, request.filters.state)
    return await _search_if_complete(
        request.filters,
        "Complete the location to apply these filters." if question else "Filters applied.",
        question,
        request.page_size,
    )


async def browse_page(request: PageRequest) -> SearchResponse:
    """Browse another page using the last applied search criteria."""
    filters = request.filters
    response = await _search_if_complete(
        filters, "Listings updated.", location_question(filters.city, filters.state),
        request.page_size, request.page,
    )
    response.filters_updated = False
    return response


async def interpret_search(request: SearchRequest, model: Model) -> SearchResponse:
    """Apply only relevant field changes, retaining incomplete candidates as drafts."""
    try:
        result = await interpret(request, model)
    except ModelHTTPError as error:
        raise AgentUnavailableError(_gateway_error_message(error.status_code)) from None
    except (AgentRunError, APIError, TimeoutError):
        raise AgentUnavailableError(
            "Chat could not process that request. Your filters are unchanged; please try again."
        ) from None

    current = request.draft_filters or request.filters
    changes = result.changes.model_dump(exclude_unset=True)
    clarification = (result.clarification_question or "").strip() or None
    if not result.relevant or (not changes and clarification is None):
        return SearchResponse(
            message=result.message,
            filters=current,
            clarification_question=request.clarification_question,
        )
    original = current.model_dump()
    candidate = SearchFilters.model_validate(merge_filter_changes(original, changes))
    question = location_question(candidate.city, candidate.state)
    response = await _search_if_complete(
        candidate, result.message, question or clarification, request.page_size
    )
    changed_fields = {field for field, value in candidate.model_dump().items() if value != original[field]}
    evidence = {
        item.field: item for item in result.filter_evidence
        if item.field in changed_fields and item.phrase.strip() and item.phrase in request.message
    }
    response.filter_evidence = list(evidence.values())
    return response


def _gateway_error_message(status_code: int) -> str:
    if status_code == 401:
        return "Gateway authentication failed. Check the server API token before trying again."
    if status_code == 429:
        return "The gateway budget is exhausted. Ask your instructor before trying again."
    return "The model is unavailable. Your filters are unchanged; please try again later."
