-- ============================================================================
-- PTIT EduGuide: Full 100% Supabase Persistence Schema
-- Tables: llm_providers, failover_events, indexed_documents, chat_logs,
--         feedback, unanswered_questions, knowledge_graph_snapshots
-- Storage: documents bucket (private, backend service_role managed)
-- RPC: get_admin_analytics_summary() (service_role only)
-- ============================================================================

-- 1. LLM Providers & Encrypted API Key Pool (Admin-only)
create table if not exists public.llm_providers (
    id text primary key,
    name text not null,
    provider_type text not null,
    base_url text not null,
    model_name text not null,
    api_key_encrypted text not null,
    api_key_masked text not null,
    priority integer not null default 10,
    is_enabled boolean not null default true,
    timeout_seconds double precision not null default 25.0,
    status text not null default 'healthy',
    cooldown_until timestamptz,
    consecutive_failures integer not null default 0,
    total_requests integer not null default 0,
    total_successes integer not null default 0,
    total_failures integer not null default 0,
    avg_latency_ms double precision not null default 0.0,
    last_error text,
    last_used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_llm_providers_priority_enabled
    on public.llm_providers (priority asc, created_at asc)
    where is_enabled = true;

-- 2. Failover Audit Events
create table if not exists public.failover_events (
    id bigint generated always as identity primary key,
    request_id text not null,
    from_provider_id text references public.llm_providers (id) on delete set null,
    from_provider_name text,
    to_provider_id text references public.llm_providers (id) on delete set null,
    to_provider_name text,
    error_type text not null,
    error_message text not null,
    http_status integer,
    created_at timestamptz not null default now()
);

create index if not exists idx_failover_events_created_at
    on public.failover_events (created_at desc);
create index if not exists idx_failover_events_from_provider
    on public.failover_events (from_provider_id);
create index if not exists idx_failover_events_to_provider
    on public.failover_events (to_provider_id);

-- 3. Indexed Documents Registry
create table if not exists public.indexed_documents (
    doc_id text primary key,
    doc_title text not null,
    doc_type text not null,
    academic_year text not null,
    source_path text not null,
    storage_path text,
    source_url text,
    checksum text not null,
    page_count integer not null default 1,
    parent_chunk_count integer not null default 0,
    child_chunk_count integer not null default 0,
    index_status text not null default 'indexed',
    error_message text,
    indexed_at timestamptz not null default now()
);

create index if not exists idx_indexed_documents_indexed_at
    on public.indexed_documents (indexed_at desc);

-- 4. Chat Logs (All Q&A History)
create table if not exists public.chat_logs (
    id text primary key,
    session_id text not null,
    user_id uuid references public.app_users (id) on delete set null,
    user_email text,
    question text not null,
    rewritten_question text,
    route text not null,
    sub_queries_json jsonb not null default '[]'::jsonb,
    answer text not null,
    citations_json jsonb not null default '[]'::jsonb,
    provider_id text,
    provider_name text,
    model_name text,
    failover_triggered boolean not null default false,
    ttft_ms double precision,
    total_latency_ms double precision,
    cache_hit boolean not null default false,
    created_at timestamptz not null default now()
);

create index if not exists idx_chat_logs_created_at
    on public.chat_logs (created_at desc);
create index if not exists idx_chat_logs_user_id_created
    on public.chat_logs (user_id, created_at desc);
create index if not exists idx_chat_logs_route
    on public.chat_logs (route);

-- 5. User Feedback (Thumbs Up/Down + Comments)
create table if not exists public.feedback (
    id bigint generated always as identity primary key,
    chat_log_id text not null references public.chat_logs (id) on delete cascade,
    session_id text not null,
    user_id uuid references public.app_users (id) on delete set null,
    user_email text,
    rating smallint not null check (rating in (-1, 1)),
    comment text,
    created_at timestamptz not null default now()
);

create index if not exists idx_feedback_chat_log_id
    on public.feedback (chat_log_id);
create index if not exists idx_feedback_user_id
    on public.feedback (user_id);
create index if not exists idx_feedback_rating_id
    on public.feedback (rating, id desc);

-- 6. Unanswered / Needs-Review Questions Queue
create table if not exists public.unanswered_questions (
    id bigint generated always as identity primary key,
    chat_log_id text references public.chat_logs (id) on delete set null,
    user_id uuid references public.app_users (id) on delete set null,
    user_email text,
    question text not null,
    reason text not null,
    status text not null default 'unresolved' check (status in ('unresolved', 'resolved')),
    admin_note text,
    created_at timestamptz not null default now(),
    resolved_at timestamptz
);

create index if not exists idx_unanswered_status_id
    on public.unanswered_questions (status, id desc);
create index if not exists idx_unanswered_chat_log_id
    on public.unanswered_questions (chat_log_id);
create index if not exists idx_unanswered_user_id
    on public.unanswered_questions (user_id);

-- 7. Knowledge Graph Snapshot (NetworkX GraphRAG stored in Supabase)
create table if not exists public.knowledge_graph_snapshots (
    graph_key text primary key default 'ptit_main',
    node_count integer not null default 0,
    edge_count integer not null default 0,
    graph_json jsonb not null default '{}'::jsonb,
    updated_at timestamptz not null default now()
);

-- 8. Strict RLS on all backend-managed tables (deny direct anon/authenticated PostgREST access)
alter table public.llm_providers enable row level security;
alter table public.failover_events enable row level security;
alter table public.indexed_documents enable row level security;
alter table public.chat_logs enable row level security;
alter table public.feedback enable row level security;
alter table public.unanswered_questions enable row level security;
alter table public.knowledge_graph_snapshots enable row level security;

revoke all on public.llm_providers from anon, authenticated;
revoke all on public.failover_events from anon, authenticated;
revoke all on public.indexed_documents from anon, authenticated;
revoke all on public.chat_logs from anon, authenticated;
revoke all on public.feedback from anon, authenticated;
revoke all on public.unanswered_questions from anon, authenticated;
revoke all on public.knowledge_graph_snapshots from anon, authenticated;

-- 9. Supabase Storage Bucket for Uploaded Knowledge Base Documents (private, service_role managed)
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'documents',
    'documents',
    false,
    52428800,
    array[
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/markdown',
        'text/plain',
        'text/html',
        'application/octet-stream'
    ]
)
on conflict (id) do update set
    public = false,
    file_size_limit = 52428800;

-- 10. Native Postgres Admin Analytics Aggregation RPC (service_role only)
create or replace function public.get_admin_analytics_summary()
returns jsonb
language sql
security invoker
set search_path = ''
as $$
    with chat_agg as (
        select
            count(*)::int as total_chats,
            round(coalesce(avg(ttft_ms), 0)::numeric, 1) as avg_ttft_ms,
            round(coalesce(avg(total_latency_ms), 0)::numeric, 1) as avg_total_latency_ms,
            count(*) filter (where failover_triggered)::int as total_failovers,
            count(*) filter (where cache_hit)::int as total_cache_hits
        from public.chat_logs
    ),
    route_agg as (
        select coalesce(jsonb_object_agg(route, cnt), '{}'::jsonb) as routes
        from (
            select route, count(*)::int as cnt
            from public.chat_logs
            group by route
        ) r
    ),
    fb_agg as (
        select
            count(*)::int as total,
            count(*) filter (where rating = 1)::int as thumbs_up,
            count(*) filter (where rating = -1)::int as thumbs_down
        from public.feedback
    ),
    user_agg as (
        select
            count(*)::int as total,
            count(*) filter (where role = 'admin')::int as admins,
            count(*) filter (where role = 'student')::int as students,
            count(*) filter (where is_active)::int as active
        from public.app_users
    ),
    unanswered_agg as (
        select
            count(*)::int as total,
            count(*) filter (where status = 'unresolved')::int as unresolved,
            count(*) filter (where status = 'resolved')::int as resolved
        from public.unanswered_questions
    ),
    doc_agg as (
        select count(*)::int as documents_indexed
        from public.indexed_documents
    )
    select jsonb_build_object(
        'documents_indexed', (select documents_indexed from doc_agg),
        'users', (select to_jsonb(user_agg) from user_agg),
        'unanswered', (select to_jsonb(unanswered_agg) from unanswered_agg),
        'feedback', (select to_jsonb(fb_agg) from fb_agg),
        'traffic', (
            select jsonb_build_object(
                'total_chats', c.total_chats,
                'avg_ttft_ms', c.avg_ttft_ms,
                'avg_total_latency_ms', c.avg_total_latency_ms,
                'total_failovers', c.total_failovers,
                'total_cache_hits', c.total_cache_hits,
                'routes', r.routes
            )
            from chat_agg c, route_agg r
        )
    );
$$;

revoke all on function public.get_admin_analytics_summary() from public, anon, authenticated;
grant execute on function public.get_admin_analytics_summary() to service_role;
