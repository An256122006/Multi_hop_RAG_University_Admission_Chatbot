-- ============================================================================
-- PTIT EduGuide: Grant full backend `service_role` privileges on all public tables,
-- sequences, and RPC functions while keeping `anon`/`authenticated` strictly revoked
-- on all private backend-managed tables.
-- ============================================================================

grant usage on schema public to service_role;

grant select, insert, update, delete on table
    public.app_users,
    public.app_refresh_tokens,
    public.llm_providers,
    public.failover_events,
    public.indexed_documents,
    public.chat_logs,
    public.feedback,
    public.unanswered_questions,
    public.knowledge_graph_snapshots,
    public.ptit_parent_chunks,
    public.ptit_child_chunks
to service_role;

grant usage, select, update on all sequences in schema public to service_role;

grant execute on function public.get_admin_analytics_summary() to service_role;
grant execute on function public.match_ptit_chunks_dense(extensions.vector(384), int, text, text, text) to service_role;
grant execute on function public.search_ptit_chunks_fts(text, int, text, text, text) to service_role;
grant execute on function public.hybrid_search_ptit_chunks(text, extensions.vector(384), int, double precision, double precision, int, text, text, text) to service_role;

alter default privileges in schema public
    grant select, insert, update, delete on tables to service_role;
alter default privileges in schema public
    grant usage, select, update on sequences to service_role;
