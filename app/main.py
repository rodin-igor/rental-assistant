"""Routes and a minimal page for the rental assistant prototype."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import logfire
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic_ai.models import Model

from app import listings, workspaces
from app.agent import (
    AgentUnavailableError,
    ApplyRequest,
    Listing,
    PageRequest,
    SearchRequest,
    SearchResponse,
    model_dependency,
)
from app.listing_page import render_listing
from app.service import (
    apply_filters,
    browse_page,
    interpret_search,
    recommendation_context,
)

load_dotenv()

@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    token = os.getenv("LOGFIRE_TOKEN", "").strip()
    if token:
        logfire.configure(
            service_name="rental-assistant", send_to_logfire=True, token=token, console=False
        )
        logfire.instrument_pydantic_ai(include_content=False)
    yield


app = FastAPI(title="Rental Assistant", lifespan=lifespan)
ASSETS = Path(__file__).with_name("static")

app.mount("/assets", StaticFiles(directory=ASSETS), name="assets")


@app.get("/", response_class=HTMLResponse)
def home() -> FileResponse:
    """Show the rental search page."""
    return FileResponse(ASSETS / "search.html", media_type="text/html")


@app.get("/liked-listings", response_class=HTMLResponse)
def liked_listings_page() -> FileResponse:
    return FileResponse(ASSETS / "liked-listings.html", media_type="text/html")


@app.get("/likes")
def liked_listings(request: Request, response: Response) -> list[Listing]:
    response.headers["Cache-Control"] = "no-store"
    return workspaces.load_liked_listings(request.cookies.get(workspaces.COOKIE_NAME))


@app.put("/likes/{listing_id}", status_code=204)
def update_like(listing_id: str, change: workspaces.LikeUpdate, request: Request) -> Response:
    try:
        token = workspaces.set_liked_listing(
            request.cookies.get(workspaces.COOKIE_NAME), listing_id, change.liked,
        )
    except workspaces.ListingNotFoundError:
        raise HTTPException(status_code=404, detail="Listing not found.") from None
    return _workspace_write_response(request, token)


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
def listing_detail(listing_id: str, request: Request, response: Response) -> str:
    """Show a source listing by ID."""
    listing = listings.get_listing(listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found.")
    response.headers["Cache-Control"] = "no-store"
    matches, filters = recommendation_context(listing, request.cookies.get(workspaces.COOKIE_NAME))
    return render_listing(listing, matches, filters)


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
    return _workspace_write_response(request, token)


def _workspace_write_response(request: Request, token: str | None) -> Response:
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    if token is None:
        return response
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
