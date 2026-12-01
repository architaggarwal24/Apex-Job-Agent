-- supabase/migrations/0001_accounts_and_sync.sql
--
-- Accounts for the Apex website and the optional sync from the desktop app
-- (core/cloud.py in the app). Run it once in the Supabase SQL editor, or with
-- `supabase db push`.
--
-- Every table has row-level security: a signed-in user can read and write only
-- rows whose user_id is their own auth.uid(). The anon key alone can do nothing.

-- ── profiles: one row per account ───────────────────────────────────
create table if not exists public.profiles (
  id           uuid primary key references auth.users (id) on delete cascade,
  display_name text check (char_length(display_name) <= 80),
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);

-- A profile row is created with every new account.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, display_name)
  values (new.id, left(coalesce(new.raw_user_meta_data ->> 'display_name', ''), 80))
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ── devices: computers that sync to the account ─────────────────────
create table if not exists public.devices (
  id           uuid primary key,
  user_id      uuid not null references auth.users (id) on delete cascade,
  name         text not null check (char_length(name) <= 80),
  app_version  text check (char_length(app_version) <= 20),
  last_seen_at timestamptz not null default now()
);
create index if not exists devices_user on public.devices (user_id);

-- ── synced_profiles: the profile summary (never identity fields) ────
create table if not exists public.synced_profiles (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  data       jsonb not null default '{}'::jsonb check (pg_column_size(data) < 64000),
  updated_at timestamptz not null default now()
);

-- ── synced_applications: one row per application, per account ──────
create table if not exists public.synced_applications (
  user_id          uuid not null references auth.users (id) on delete cascade,
  job_key          text not null check (char_length(job_key) <= 64),
  device_id        uuid references public.devices (id) on delete set null,
  title            text check (char_length(title) <= 300),
  company          text check (char_length(company) <= 200),
  location         text check (char_length(location) <= 200),
  source           text check (char_length(source) <= 40),
  stage            text check (char_length(stage) <= 40),
  ai_score         int  check (ai_score between 0 and 100),
  found_at         timestamptz,
  applied_at       timestamptz,
  stage_entered_at timestamptz,
  synced_at        timestamptz not null default now(),
  primary key (user_id, job_key)
);
create index if not exists synced_applications_stage on public.synced_applications (user_id, stage);

-- ── row-level security ──────────────────────────────────────────────
alter table public.profiles            enable row level security;
alter table public.devices             enable row level security;
alter table public.synced_profiles     enable row level security;
alter table public.synced_applications enable row level security;

drop policy if exists "own profile" on public.profiles;
create policy "own profile" on public.profiles
  for all to authenticated using (id = auth.uid()) with check (id = auth.uid());

drop policy if exists "own devices" on public.devices;
create policy "own devices" on public.devices
  for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists "own synced profile" on public.synced_profiles;
create policy "own synced profile" on public.synced_profiles
  for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists "own synced applications" on public.synced_applications;
create policy "own synced applications" on public.synced_applications
  for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());

-- ── delete my account: removes the auth user, which cascades to every table ──
create or replace function public.delete_my_account() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then
    raise exception 'not signed in';
  end if;
  delete from auth.users where id = auth.uid();
end $$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;

-- ── clear synced data but keep the account ──────────────────────────
create or replace function public.clear_my_synced_data() returns void
language sql security invoker set search_path = '' as $$
  delete from public.synced_applications where user_id = auth.uid();
  delete from public.synced_profiles     where user_id = auth.uid();
  delete from public.devices             where user_id = auth.uid();
$$;

revoke all on function public.clear_my_synced_data() from public, anon;
grant execute on function public.clear_my_synced_data() to authenticated;
