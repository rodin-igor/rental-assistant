# PostgreSQL role

Cloud Run connects to the Neon PostgreSQL database using the dedicated role
`rental_app_runtime`. After the role was created,
[`rental_app_runtime.sql`](../db/roles/rental_app_runtime.sql) granted it
access to the `public` schema and the following table permissions.

| Table | Read | Insert columns | Other permissions |
| --- | --- | --- | --- |
| `listings` | All columns | None | None |
| `listing_embeddings` | All columns | None | None |
| `workspaces` | All columns | `token_hash` | Update `created_at` for row locking |
| `saved_searches` | All columns | `workspace_id`, `original_prompt`, `filters`, `conversation` | None |
| `saved_search_results` | All columns | `search_id`, `listing_id`, `position` | None |
| `liked_listings` | All columns | `workspace_id`, `listing_id` | Delete likes |
