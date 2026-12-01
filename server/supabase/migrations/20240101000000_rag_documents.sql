-- ============================================================
-- Pico Bot RAG — Supabase pgvector Migration
-- Run this in: Supabase Dashboard → SQL Editor
-- OR: supabase db push (if using Supabase CLI)
-- ============================================================

-- 1. Enable pgvector extension (only needed once per project)
create extension if not exists vector
  with schema extensions;


-- 2. RAG documents table
--    embedding column: 768 dimensions = text-embedding-004
create table if not exists public.rag_documents (
  id          bigserial primary key,
  content     text        not null,
  embedding   vector(768) not null,
  metadata    jsonb       not null default '{}',
  created_at  timestamptz not null default now()
);

comment on table  public.rag_documents               is 'Knowledge-base chunks with pgvector embeddings for RAG retrieval.';
comment on column public.rag_documents.content       is 'Raw text chunk from the source document.';
comment on column public.rag_documents.embedding     is '768-dim vector from Google text-embedding-004.';
comment on column public.rag_documents.metadata      is 'Source file path, chunk index, page number, etc.';


-- 3. HNSW index for fast approximate nearest-neighbour search
--    (cosine distance — matches the retrieval function below)
create index if not exists rag_documents_embedding_idx
  on public.rag_documents
  using hnsw (embedding vector_cosine_ops)
  with (m = 16, ef_construction = 64);


-- 4. RPC function called by the Python retriever
--    Returns rows ordered by cosine similarity, filtered by threshold.
create or replace function public.match_rag_documents (
  query_embedding  vector(768),
  match_count      int     default 4,
  match_threshold  float   default 0.5
)
returns table (
  id          bigint,
  content     text,
  metadata    jsonb,
  similarity  float
)
language sql stable
as $$
  select
    id,
    content,
    metadata,
    1 - (embedding <=> query_embedding) as similarity
  from public.rag_documents
  where 1 - (embedding <=> query_embedding) >= match_threshold
  order by similarity desc
  limit match_count;
$$;

comment on function public.match_rag_documents is
  'Cosine similarity search over rag_documents. Called by the Python RAG retriever.';


-- 5. Row Level Security
--    Documents are public for SELECT (agents read them server-side with service role).
--    INSERT/DELETE restricted to service role only.
alter table public.rag_documents enable row level security;

-- Allow anon/authenticated to read (the agent uses service role, but this is safe)
create policy "rag_documents: allow read"
  on public.rag_documents
  for select
  using (true);

-- Only service role can insert / update / delete (enforced via RLS + API key)
create policy "rag_documents: service role insert"
  on public.rag_documents
  for insert
  with check (auth.role() = 'service_role');

create policy "rag_documents: service role delete"
  on public.rag_documents
  for delete
  using (auth.role() = 'service_role');

-- 6. Table & function grants
grant all on public.rag_documents to service_role;
grant select on public.rag_documents to authenticated, anon;
grant execute on function public.match_rag_documents to service_role, authenticated, anon;
