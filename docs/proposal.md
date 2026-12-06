# Final Project Proposal

Igor Rodin

## Project goal

I want to build an apartment rental app that helps renters find relevant listings using natural English. Users will describe what they need, and the app will turn their words into search filters. They can check the filters and change them.

## Intended user and problem

The intended users are renters who want to find a property that meets their needs. They often jump across different platforms, such as Zillow and Apartments.com. Standard filters can also feel overwhelming, especially when a user wants to describe several needs at once.

## Example input

For example, a user could write: “I want to find a 2-bedroom apartment in Downtown. It must be pet-friendly because I have a dog.” The app should identify the bedroom and pet requirements and ask what location the user means before searching.

## Sample input set

| ID | Synthetic input | Expected result |
| --- | --- | --- |
| 1 | I want a 2-bedroom apartment on Oahu Downtown. It must allow dogs. | Keep 2 bedrooms and dogs; if the model struggles to identify the location, the model asks for clarifications regarding it. |
| 2 | Find a 2-bedroom apartment in Honolulu, HI, for at most $2,500 per month that allows dogs. | Extract the filters and return only qualifying test records. |
| 3 | Keep everything else, but lower my budget to $2,200. | With ID 2 request as context, change only the maximum rent and rerun the result. |
| 4 | Find a 2-bedroom apartment in Austin, Texas, with parking. | Use Austin, TX, 2 bedrooms, and parking. Leave an unspecified budget and pet filters empty. The app checks the listing amenities and description for parking. |
| 5 | Find a 2-bedroom apartment in Honolulu, HI, for at most $100 per month. | With no such record, show no matches and suggest the user to change the request. |
| 6 | Find a cheap place near campus. | Ask which location and what budget. |
| 7 | What is the capital of France? | Explain that this app searches rentals. Do not change the current search. |
| 8 | After searching Austin, TX, for two bedrooms at or below $2,200, open a listing with a balcony and in-unit laundry. | Show the listing details and similar Austin apartments. A $2,350 one-bedroom can appear if its features are similar. Its card shows the price and bedroom differences from the original search. |

## Expected result and value

The user should see a list of properties that meet the search criteria. The original prompt and extracted filter settings will stay visible. The user can give clarifications or change the filters directly. Opening a result takes the user to a dedicated page with the full available listing details, the active filters as context, and similar apartments in the same city and state. The user can also save listings to a Liked list.

## Big-picture sketch

- Chat area: the user writes a rental request and answers questions about missing details.

- Editable filters sit above both columns. On wider screens, chat is on the left and result cards are on the right. On narrow screens, the panels stack.

- Two bedroom handles select a minimum and maximum. A range from two to four includes 2, 3, and 4 bedrooms. The full range from Studio to 9 means any bedroom count. Chat and saved searches can still use exact alternatives such as 2 or 4. The 27 labeled amenities and the keyword field stay visible across the full filter width, above the labeled pet controls.

- Result cards summarize each property and link to its detail page.

- The detail page shows the source listing description and available fields, such as rent, size, amenities, and pet policy. A Similar apartments section lets the user compare alternatives and see where they differ from the active filters.

- Liked: returns selected listings saved in persistent storage.

![Big-picture sketch](proposal_assets/image1.jpg)

## Workflow or component sketch

The following diagram shows the path from a request to a result. If required information is missing, the app asks a follow-up question.

From the results, a renter can open a listing detail page. The app uses the selected listing's city and state to find candidates and its stored embedding to rank similar apartments. The original search filters remain visible as context.

![Workflow or component sketch](proposal_assets/image2.jpg)

## Data source and access

To simplify data collection, I plan to use the[ ](https://www.kaggle.com/datasets/shashanks1202/apartment-rent-data/data)[Apartment Rent Data dataset on Kaggle](https://www.kaggle.com/datasets/shashanks1202/apartment-rent-data/data) instead of collecting live data from different rental platforms through APIs. This dataset contains information about 100,000 apartment rentals. Although it is intended for machine learning, I think it is useful sample data for this project because it includes essential attributes such as descriptions, prices, amenities, and locations. It also includes latitude and longitude, which could be used to show properties on a map if needed.

The main limitation is that the dataset does not include property links or photos.

The deployed catalog contains 79,548 listings and their stored embeddings.
We removed 20,000 listings from 21 city/state pairs after reaching Neon's
storage limit. Searches in those areas return no listings from the current
snapshot. [Excluded cities and counts](../README.md#data)

- [Before cleanup, Neon reported that the project had reached its 1 GB storage limit.](proposal_assets/database_limit.png)
- [After cleanup, Neon reported 98.4% of the project's monthly storage allowance in use.](proposal_assets/database_limit_2.png)

The CSV has city and state fields. Version one uses those as the location
filters. It accepts full US state names and postal abbreviations, such as
Hawaii and HI, and converts known states to the dataset's two-letter codes.
It omits neighborhood from the listing schema and search filters
because the source has no dedicated neighborhood field. If the renter names a
neighborhood, the app explains this limitation and asks for city and state when
either is missing.

The raw dataset and generated CSVs are kept locally under `data/`. The
[data preparation notebook](../data/rental_data.ipynb) links to the source and
documents how to prepare the listings.

## Up to three core features

1. Plain-English search: extract location, bedrooms, budget, pet needs, and supported amenities. Ask a short follow-up question when essential information is missing

2. Editable search and listing comparison. Show the extracted filters, allow direct changes, and return matching listings. Let the renter open a result to inspect its details and compare similar apartments.

3. Liked listings. Renters can like or unlike a listing from search results or its detail page. The Liked listings page shows saved listings with a View details link and the option to unlike them.

## LLM role

The model's job is to translate a message into a small set of search fields and identify what is unclear. It will receive the conversation history and current applied filters to understand follow-ups. New or changed requirements update the relevant filters, while requirements not changed by the message are preserved. The default model is `claude-haiku-5.5` through the [course LLM gateway](https://128.171.10.83:9443/llms.txt), using its OpenAI-compatible base URL `https://128.171.10.83:9443/v1` and Chat Completions endpoint. The application will send the conversation history on each request because the gateway does not remember prior turns. The application will validate those fields and retrieve the listings.

## Data use

The LLM extracts the user's requirements, such as location, budget, bedrooms, and pet preferences. The application validates those values and uses parameterized SQL to retrieve listings that match the applied filters. Results are ordered by monthly rent from lowest to highest and paginated. The default page size is 10. Renters can select 10, 20, 50, or 100 per page and use Previous and Next above or below the results. Browsing keeps the applied filters and uses SQL directly. The expandable Why these results? section shows the parameterized SQL and the bound values for the current page.

For Similar apartments, a separate query uses the selected listing's city and state to find candidates and excludes the selected listing itself. Rent, bedroom count, size, pet policy, and other original search filters can differ. When the original filters are available, the page calls out departures such as rent above budget, a different bedroom count, or unknown dog permission. Opening a detail page uses stored listings and embeddings without a new model call.

## Saved records

Version one will use PostgreSQL on Neon to store listings and persist conversations, search history, filters, results, and liked listing IDs. Stored search results and likes will reference their listing records.

The app uses an anonymous workspace. A persistent browser cookie holds a
random workspace token and renews for 30 days whenever search state or a like
is saved. Liked listings are saved separately from the search and chat.
Neon stores the token hash, conversation, applied filters, any pending draft,
and the current page and its listing IDs in result order. The app restores the latest saved search
when the renter returns from a detail page, reloads, or reopens the app in the
same browser. Clearing the cookie or switching browsers starts a new workspace.
This workflow requires no account or login.

## Searchable text

The main search uses keyword matching in listing descriptions and amenities for requirements such as parking, a gym, or an ocean view. Keyword matches reflect the source text. For requests such as “near the ocean,” the assistant explains that distance filtering is unavailable and can suggest a coastal city and state for the renter to confirm.

Similar apartments is the user-facing semantic feature. A separate loader sends each listing's description and amenity tags to the course gateway's embeddings endpoint using `text-embedding-3-small`. It stores one 1,536-dimensional vector and the model name per listing in Neon. The loader can backfill missing embeddings across the whole dataset or in one city and state. Listings need usable description text or amenities to receive an embedding.

The detail page shows up to six other listings from the same city and state as cards with the same layout as the search results. It orders vectors from the same model by ascending pgvector cosine distance (`<=>`) and shows each recommendation's cosine similarity score, calculated as one minus that distance. A single 2D plot uses cosine similarity on the horizontal axis and monthly rent on the vertical axis by default. The info control lets the renter switch the vertical axis to bedrooms, square feet, or bathrooms. The plot uses up to 600 of the closest embedded candidates and highlights the selected listing and up to six recommendations. It omits rows missing the selected measure.

## Human review

Renters can send chat messages with the Send button or Ctrl+Enter.

When a chat message changes a filter, the filter update can show the exact phrase that prompted it. The app only displays evidence for changed fields when the phrase occurs verbatim in the latest message.

Clear chat resets the visible conversation, unsent message, and pending
clarification while keeping applied filters and results. Clear filters resets
the applied filters, pending draft, and results. Earlier chat stays visible
after clearing filters, and new requests use only messages after the reset.
Both actions save the updated state for the same browser.

Users will review the model's interpretation through visible extracted filters. Direct filter edits take effect when the user clicks Apply filters; this uses the edited values without calling the model and discards any unsent chat message. Sending a chat message ignores unapplied manual filter edits and automatically applies relevant model-extracted changes using the conversation history and current applied filters. Messages with no relevant changes leave the filters unchanged. Searches can run automatically when the request is clear. Ambiguous users' requirements will need clarifications.

## One failure case

If a request has no usable location, the app will pause the new search and ask for clarification. It will preserve earlier work and apply the new request only after the missing information is resolved.

[Failure-case test](../tests/test_workspaces.py#L136)

![A renter gives a maximum rent, and Rental Assistant asks for the city and state](evaluation_assets/test_location.png)

*The app keeps the $1,000 budget in the draft and asks for the missing
location.*


## Three acceptance criteria

1. Given a small test dataset with known matching and nonmatching records, when the user asks for a 2-bedroom apartment in Honolulu, HI, at or below $2,500 per month that allows dogs, then the app shows those filters and returns exactly the qualifying records. Records above the budget or with unknown dog permission are not displayed.
   [Matching listings test](../tests/test_search.py#L94)

2. Given an active Honolulu search with 2 bedrooms and dogs allowed, when the user says ‘Lower my budget to $2,200,’ then only the budget changes and results update.
   [Budget follow-up test](../tests/test_search.py#L56)

3. Given a user asks for a 2-bedroom apartment in Downtown, then the app asks for the city and state and does not execute the incomplete search.
   [Missing location test](../tests/test_workspaces.py#L136)

## Outside version one

- Accounts, login, and authentication

- A mobile app

- Live listing updates and automatic embedding generation. Listings are imported
  manually from the historical dataset, and embeddings are generated in a
  separate manual step.

## Deployment

The Dockerfile supports the legacy Docker builder used by the Cloud Build trigger. A build stage uses the project's Python version and pinned `uv` to install runtime dependencies from `uv.lock`. The runtime image copies the resulting virtual environment and the application code. FastAPI listens on `0.0.0.0` using `PORT`, which defaults to `8080`. The container receives the LLM gateway and token through its runtime environment.

Cloud Run uses `DATABASE_URL` from Secret Manager to connect to Neon as
`rental_app_runtime`. This role can read listings and embeddings, read and save
workspace data, and add or remove likes. PostgreSQL requires `UPDATE` on one
workspace column to lock the row while saving, so the role has that privilege
on `workspaces.created_at`. Migrations and catalog imports use a separate
database owner connection. The [runtime grants](../db/roles/rental_app_runtime.sql)
specify the tables and write privileges.

The screenshot shows the role's table-level `SELECT` grants and the `DELETE`
grant used to remove likes. The grant file above also lists the column-level
permissions used when saving workspace data and adding likes.

![Neon table-level permissions for rental_app_runtime](proposal_assets/db_role.png)

Cloud Run exposes the restricted database connection from Secret Manager as
`DATABASE_URL`.

![Cloud Run secret references for DATABASE_URL, LLM_API_TOKEN, and LOGFIRE_TOKEN](proposal_assets/secrets_cloud_run.png)

When `LOGFIRE_TOKEN` is available from Secret Manager, FastAPI sends agent traces
to Logfire with prompt and response content excluded.

## Evaluation

Run Pydantic Evals locally using a versioned set of synthetic renter requests,
current filters, and conversation context. Check the exact filter changes,
rental relevance, and the need for clarification. Apply one LLM-judge rubric to
the renter-facing replies and compare its verdicts with human ratings.
Compare the previous `gpt-oss-120b` default with `claude-haiku-5.5` using the
same cases and fixed judge. Logfire records the cases and agent traces for both
runs. Record the procedure and results in [EVALUATIONS.md](EVALUATIONS.md).

## Open questions

On the 15 shared cases with an output from both models, `claude-haiku-5.5`
and the previous `gpt-oss-120b` default tied on exact filter deltas at 14/15.
`claude-haiku-5.5` produced one more expected clarification. A targeted
retry recovered replies to the two baseline requests the gateway had
throttled. Including those replies, the judge passed 12/17 baseline replies
and 17/17 candidate replies.
The human reviewer and judge agreed on all 10 sampled replies from the first
comparison.
[Evaluation results](EVALUATIONS.md#results)

The main uncertainties are:

- Will the LLM stay within its intended tasks, such as extracting search filters instead of responding to unrelated requests?

- How accurately will it identify fields such as location, budget, bedrooms, and amenities? How will it handle missing or unclear information?

- Do recommendation rankings improve when explicit amenity overlap receives additional weight?

## Next investigation

Pilot Similar apartments with a city that has enough listings for comparison, such as Austin, TX. Inspect recommended pairs against the source descriptions and amenities to see whether the ranking produces useful alternatives. Then try a scatter plot that highlights the selected listing and its recommended neighbors.
