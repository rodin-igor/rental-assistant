CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE listings (
    id text PRIMARY KEY,
    title text,
    description text,
    city text NOT NULL CHECK (btrim(city) <> ''),
    state text NOT NULL CHECK (state ~ '^[A-Z]{2}$'),
    address text,
    monthly_rent numeric NOT NULL CHECK (monthly_rent > 0),
    bedrooms integer CHECK (bedrooms >= 0),
    bathrooms numeric CHECK (bathrooms >= 0),
    square_feet integer CHECK (square_feet >= 0),
    dogs_allowed boolean,
    cats_allowed boolean,
    amenities text[] NOT NULL DEFAULT '{}',
    latitude numeric CHECK (latitude BETWEEN -90 AND 90),
    longitude numeric CHECK (longitude BETWEEN -180 AND 180),
    source text,
    source_timestamp bigint
);

CREATE INDEX listings_location_idx ON listings (state, lower(city));

CREATE TABLE listing_embeddings (
    listing_id text PRIMARY KEY REFERENCES listings (id) ON DELETE CASCADE,
    embedding_model text NOT NULL,
    embedding vector NOT NULL CHECK (vector_norm(embedding) > 0)
);

CREATE TABLE workspaces (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    token_hash bytea NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE saved_searches (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id bigint NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    original_prompt text,
    filters jsonb NOT NULL CHECK (jsonb_typeof(filters) = 'object'),
    conversation jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(conversation) = 'array'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX saved_searches_workspace_idx ON saved_searches (workspace_id, created_at DESC);

CREATE TABLE saved_search_results (
    search_id bigint NOT NULL REFERENCES saved_searches (id) ON DELETE CASCADE,
    listing_id text NOT NULL REFERENCES listings (id),
    position integer NOT NULL CHECK (position > 0),
    PRIMARY KEY (search_id, listing_id),
    UNIQUE (search_id, position)
);

CREATE TABLE liked_listings (
    workspace_id bigint NOT NULL REFERENCES workspaces (id) ON DELETE CASCADE,
    listing_id text NOT NULL REFERENCES listings (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id, listing_id)
);
