-- Run as the database owner after creating rental_app_runtime with LOGIN and
-- granting it CONNECT on this database. Provision the password separately.
GRANT USAGE ON SCHEMA public TO rental_app_runtime;

GRANT SELECT ON TABLE public.listings, public.listing_embeddings,
    public.workspaces, public.saved_searches, public.saved_search_results,
    public.liked_listings TO rental_app_runtime;

GRANT INSERT (token_hash) ON public.workspaces TO rental_app_runtime;
-- SELECT FOR UPDATE requires UPDATE on at least one workspace column.
GRANT UPDATE (created_at) ON public.workspaces TO rental_app_runtime;
GRANT INSERT (workspace_id, original_prompt, filters, conversation)
    ON public.saved_searches TO rental_app_runtime;
GRANT INSERT (search_id, listing_id, position)
    ON public.saved_search_results TO rental_app_runtime;
GRANT INSERT (workspace_id, listing_id) ON public.liked_listings TO rental_app_runtime;
GRANT DELETE ON public.liked_listings TO rental_app_runtime;
