-- ============================================================================
-- PTIT Multi-hop RAG: Supabase pgvector + Full-Text Search (tsvector) + RRF
-- Replaces Qdrant with native PostgreSQL 17 Hybrid Vector + Lexical Search.
-- ============================================================================

-- 1. Install pgvector cleanly in the `extensions` schema (Supabase best practice)
create extension if not exists vector with schema extensions;

-- 2. Parent chunks table (intact Điều/Khoản or full Markdown tables for LLM grounding)
create table if not exists public.ptit_parent_chunks (
    parent_id text primary key,
    doc_id text not null,
    doc_title text not null,
    doc_type text not null,
    academic_year text not null default '2025-2026',
    section_hierarchy text not null,
    page_number integer not null default 1 check (page_number >= 1),
    content_type text not null default 'text',
    source_url text not null default '',
    content text not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_ptit_parent_chunks_doc_id
    on public.ptit_parent_chunks (doc_id);
create index if not exists idx_ptit_parent_chunks_doc_type_year
    on public.ptit_parent_chunks (doc_type, academic_year);

-- 3. Child chunks table (384-dim pgvector HNSW + Vietnamese accent-aware GIN FTS)
-- Note: Default dimension 384 matches FastEmbed `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`.
-- If upgrading to BGE-M3 (1024) or OpenAI text-embedding-3-small (1536), alter vector(384).
create table if not exists public.ptit_child_chunks (
    chunk_id text primary key,
    parent_id text not null references public.ptit_parent_chunks (parent_id) on delete cascade,
    doc_id text not null,
    doc_title text not null,
    doc_type text not null,
    academic_year text not null default '2025-2026',
    section_hierarchy text not null,
    page_number integer not null default 1 check (page_number >= 1),
    content_type text not null default 'text',
    source_url text not null default '',
    content text not null,
    search_text text not null,
    fts tsvector generated always as (to_tsvector('simple', coalesce(search_text, ''))) stored,
    embedding extensions.vector(384) not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_ptit_child_chunks_parent_id
    on public.ptit_child_chunks (parent_id);
create index if not exists idx_ptit_child_chunks_doc_id
    on public.ptit_child_chunks (doc_id);
create index if not exists idx_ptit_child_chunks_doc_type_year
    on public.ptit_child_chunks (doc_type, academic_year);
create index if not exists idx_ptit_child_chunks_fts
    on public.ptit_child_chunks using gin (fts);
create index if not exists idx_ptit_child_chunks_embedding_hnsw
    on public.ptit_child_chunks using hnsw (embedding extensions.vector_cosine_ops);

-- 4. Row Level Security (RLS): public read-only access for reference docs; writes restricted to service_role
alter table public.ptit_parent_chunks enable row level security;
alter table public.ptit_child_chunks enable row level security;

drop policy if exists "Public read PTIT parent chunks" on public.ptit_parent_chunks;
create policy "Public read PTIT parent chunks"
    on public.ptit_parent_chunks
    for select
    to anon, authenticated
    using (true);

drop policy if exists "Public read PTIT child chunks" on public.ptit_child_chunks;
create policy "Public read PTIT child chunks"
    on public.ptit_child_chunks
    for select
    to anon, authenticated
    using (true);

grant usage on schema public to anon, authenticated;
grant select on public.ptit_parent_chunks to anon, authenticated;
grant select on public.ptit_child_chunks to anon, authenticated;

-- 5. RPC #1: Dense Vector Semantic Search (CLO1 Naive Dense baseline)
create or replace function public.match_ptit_chunks_dense(
    query_embedding extensions.vector(384),
    match_count int default 10,
    filter_doc_type text default null,
    filter_academic_year text default null,
    filter_doc_id text default null
)
returns table (
    chunk_id text,
    parent_id text,
    content text,
    parent_text text,
    doc_id text,
    doc_title text,
    doc_type text,
    academic_year text,
    section_hierarchy text,
    page_number int,
    content_type text,
    source_url text,
    score double precision
)
language sql
stable
security invoker
set search_path = ''
as $$
    select
        c.chunk_id,
        c.parent_id,
        c.content,
        p.content as parent_text,
        c.doc_id,
        c.doc_title,
        c.doc_type,
        c.academic_year,
        c.section_hierarchy,
        c.page_number,
        c.content_type,
        c.source_url,
        (1.0 - (c.embedding operator(extensions.<=>) query_embedding))::double precision as score
    from public.ptit_child_chunks c
    join public.ptit_parent_chunks p on p.parent_id = c.parent_id
    where (filter_doc_type is null or c.doc_type = filter_doc_type)
      and (filter_academic_year is null or c.academic_year = filter_academic_year)
      and (filter_doc_id is null or c.doc_id = filter_doc_id)
    order by c.embedding operator(extensions.<=>) query_embedding asc
    limit least(greatest(match_count, 1), 100);
$$;

-- 6. RPC #2: Lexical Full-Text Search (tsvector + ts_rank_cd)
create or replace function public.search_ptit_chunks_fts(
    query_tsquery text,
    match_count int default 10,
    filter_doc_type text default null,
    filter_academic_year text default null,
    filter_doc_id text default null
)
returns table (
    chunk_id text,
    parent_id text,
    content text,
    parent_text text,
    doc_id text,
    doc_title text,
    doc_type text,
    academic_year text,
    section_hierarchy text,
    page_number int,
    content_type text,
    source_url text,
    score double precision
)
language sql
stable
security invoker
set search_path = ''
as $$
    with q as (
        select pg_catalog.to_tsquery('pg_catalog.simple', query_tsquery) as tsq
    )
    select
        c.chunk_id,
        c.parent_id,
        c.content,
        p.content as parent_text,
        c.doc_id,
        c.doc_title,
        c.doc_type,
        c.academic_year,
        c.section_hierarchy,
        c.page_number,
        c.content_type,
        c.source_url,
        pg_catalog.ts_rank_cd(c.fts, q.tsq)::double precision as score
    from public.ptit_child_chunks c
    join public.ptit_parent_chunks p on p.parent_id = c.parent_id
    cross join q
    where c.fts @@ q.tsq
      and (filter_doc_type is null or c.doc_type = filter_doc_type)
      and (filter_academic_year is null or c.academic_year = filter_academic_year)
      and (filter_doc_id is null or c.doc_id = filter_doc_id)
    order by score desc
    limit least(greatest(match_count, 1), 100);
$$;

-- 7. RPC #3: Native Hybrid Search (pgvector HNSW + GIN FTS + Reciprocal Rank Fusion)
create or replace function public.hybrid_search_ptit_chunks(
    query_tsquery text,
    query_embedding extensions.vector(384),
    match_count int default 12,
    full_text_weight double precision default 1.15,
    semantic_weight double precision default 1.0,
    rrf_k int default 60,
    filter_doc_type text default null,
    filter_academic_year text default null,
    filter_doc_id text default null
)
returns table (
    chunk_id text,
    parent_id text,
    content text,
    parent_text text,
    doc_id text,
    doc_title text,
    doc_type text,
    academic_year text,
    section_hierarchy text,
    page_number int,
    content_type text,
    source_url text,
    score double precision
)
language sql
stable
security invoker
set search_path = ''
as $$
    with q as (
        select case
            when coalesce(trim(query_tsquery), '') = '' then null::tsquery
            else pg_catalog.to_tsquery('pg_catalog.simple', query_tsquery)
        end as tsq
    ),
    full_text as (
        select
            c.chunk_id,
            row_number() over (order by pg_catalog.ts_rank_cd(c.fts, q.tsq) desc) as rank_ix
        from public.ptit_child_chunks c
        cross join q
        where q.tsq is not null
          and c.fts @@ q.tsq
          and (filter_doc_type is null or c.doc_type = filter_doc_type)
          and (filter_academic_year is null or c.academic_year = filter_academic_year)
          and (filter_doc_id is null or c.doc_id = filter_doc_id)
        order by rank_ix
        limit least(greatest(match_count, 1), 50) * 3
    ),
    semantic as (
        select
            c.chunk_id,
            row_number() over (order by c.embedding operator(extensions.<=>) query_embedding asc) as rank_ix
        from public.ptit_child_chunks c
        where (filter_doc_type is null or c.doc_type = filter_doc_type)
          and (filter_academic_year is null or c.academic_year = filter_academic_year)
          and (filter_doc_id is null or c.doc_id = filter_doc_id)
        order by rank_ix
        limit least(greatest(match_count, 1), 50) * 3
    ),
    fused as (
        select
            coalesce(ft.chunk_id, sem.chunk_id) as chunk_id,
            (
                coalesce(1.0 / (rrf_k + ft.rank_ix), 0.0) * full_text_weight +
                coalesce(1.0 / (rrf_k + sem.rank_ix), 0.0) * semantic_weight
            )::double precision as rrf_score
        from full_text ft
        full outer join semantic sem on ft.chunk_id = sem.chunk_id
    ),
    dedup_parent as (
        select distinct on (c.parent_id)
            c.chunk_id,
            c.parent_id,
            c.content,
            p.content as parent_text,
            c.doc_id,
            c.doc_title,
            c.doc_type,
            c.academic_year,
            c.section_hierarchy,
            c.page_number,
            c.content_type,
            c.source_url,
            f.rrf_score as score
        from fused f
        join public.ptit_child_chunks c on c.chunk_id = f.chunk_id
        join public.ptit_parent_chunks p on p.parent_id = c.parent_id
        order by c.parent_id, f.rrf_score desc
    )
    select *
    from dedup_parent
    order by score desc
    limit least(greatest(match_count, 1), 50);
$$;

grant execute on function public.match_ptit_chunks_dense(extensions.vector, int, text, text, text) to anon, authenticated;
grant execute on function public.search_ptit_chunks_fts(text, int, text, text, text) to anon, authenticated;
grant execute on function public.hybrid_search_ptit_chunks(text, extensions.vector, int, double precision, double precision, int, text, text, text) to anon, authenticated;
