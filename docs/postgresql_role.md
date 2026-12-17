# PostgreSQL role `rental_app_runtime`

Cloud Run uses this role to access Neon. Create the role with `LOGIN` and grant
it `CONNECT` before running [the SQL grants](../db/roles/rental_app_runtime.sql)
as the database owner.

The role can read all columns in these `public` tables.

| Table | Allowed writes |
| --- | --- |
| `listings` | None |
| `listing_embeddings` | None |
| `workspaces` | Insert `token_hash`. Update `created_at` to allow row locking with `SELECT FOR UPDATE`. |
| `saved_searches` | Insert `workspace_id`, `original_prompt`, `filters`, `conversation`. |
| `saved_search_results` | Insert `search_id`, `listing_id`, `position`. |
| `liked_listings` | Insert `workspace_id`, `listing_id`. Delete likes. |
