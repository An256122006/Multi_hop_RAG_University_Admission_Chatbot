-- ============================================================================
-- PTIT EduGuide: Users, RBAC (admin | student), Refresh Tokens & Avatars Bucket
-- ============================================================================

-- 1. Application users table (private to backend service_role via strict RLS)
create table if not exists public.app_users (
    id uuid primary key,
    email text not null unique,
    phone text not null unique,
    full_name text not null,
    password_hash text not null,
    role text not null default 'student' check (role in ('admin', 'student')),
    avatar_url text,
    is_active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_app_users_role on public.app_users (role);

-- 2. Refresh token store (7-day JWT refresh tokens with rotation & revocation)
create table if not exists public.app_refresh_tokens (
    jti text primary key,
    user_id uuid not null references public.app_users (id) on delete cascade,
    token_hash text not null,
    expires_at timestamptz not null,
    revoked boolean not null default false,
    created_at timestamptz not null default now()
);

create index if not exists idx_app_refresh_tokens_user_id
    on public.app_refresh_tokens (user_id);
create index if not exists idx_app_refresh_tokens_expires_at
    on public.app_refresh_tokens (expires_at);

-- Strict RLS: deny all direct anon/authenticated PostgREST access (backend service_role only)
alter table public.app_users enable row level security;
alter table public.app_refresh_tokens enable row level security;

revoke all on public.app_users from anon, authenticated;
revoke all on public.app_refresh_tokens from anon, authenticated;

-- 3. Supabase Storage Bucket for User Avatars (public read, 5MB limit, images only)
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'avatars',
    'avatars',
    true,
    5242880,
    array['image/jpeg', 'image/png', 'image/webp', 'image/gif']
)
on conflict (id) do update set
    public = true,
    file_size_limit = 5242880,
    allowed_mime_types = array['image/jpeg', 'image/png', 'image/webp', 'image/gif'];

drop policy if exists "Public read avatars bucket" on storage.objects;
create policy "Public read avatars bucket"
    on storage.objects
    for select
    to anon, authenticated
    using (bucket_id = 'avatars');
