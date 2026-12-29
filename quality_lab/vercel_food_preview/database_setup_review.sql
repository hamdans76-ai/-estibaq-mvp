-- Additive onboarding schema for the approved isolated estibaq-fb-pilot project; never apply to production.
-- No seed data or default administrator.
begin;
create table public.estibaq_portal_admins (
  user_id uuid primary key references auth.users(id) on delete cascade
);
create table public.estibaq_portal_invites (
  user_id uuid primary key references auth.users(id) on delete cascade,
  enabled boolean not null default true
);
create function public.estibaq_portal_valid_branches(v jsonb, n int)
returns boolean language plpgsql immutable security invoker set search_path = pg_catalog as $$
declare item jsonb; seen text[] := array[]::text[]; k text;
begin
  if jsonb_typeof(v) is distinct from 'array' then return false; end if;
  if jsonb_array_length(v) <> n or n not between 1 and 50 then return false; end if;
  for item in select jsonb_array_elements(v) loop
    if jsonb_typeof(item) is distinct from 'object' then return false; end if;
    if not (item ? 'name' and item ? 'city') or (select count(*) from jsonb_object_keys(item)) <> 2 then return false; end if;
    if jsonb_typeof(item->'name') is distinct from 'string' or jsonb_typeof(item->'city') is distinct from 'string' then return false; end if;
    if length(trim(item->>'name')) not between 1 and 120 or length(trim(item->>'city')) not between 1 and 100 then return false; end if;
    k := lower(trim(item->>'name')) || chr(31) || lower(trim(item->>'city'));
    if k=any(seen) then return false; end if; seen:=array_append(seen,k);
  end loop;
  return true;
end;
$$;
create table public.estibaq_portal_applications (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null unique references auth.users(id) on delete restrict,
  business_name text not null check (length(trim(business_name)) between 1 and 150),
  activity text not null check(activity in ('restaurant','cafe','restaurant_cafe')),
  city text not null check(length(trim(city)) between 1 and 100),
  declared_count int not null check(declared_count between 1 and 50),
  branches jsonb not null check(public.estibaq_portal_valid_branches(branches,declared_count)),
  status text not null default 'pending' check(status in ('pending','approved','rejected')),
  created_at timestamptz not null default now()
);
alter table public.estibaq_portal_admins enable row level security;
alter table public.estibaq_portal_applications enable row level security;
alter table public.estibaq_portal_invites enable row level security;
revoke all on public.estibaq_portal_admins, public.estibaq_portal_applications, public.estibaq_portal_invites from public, anon, authenticated;
grant select on public.estibaq_portal_admins, public.estibaq_portal_invites to authenticated;
create policy portal_invite_self_read on public.estibaq_portal_invites for select to authenticated using(user_id=(select auth.uid()) and enabled);
grant select on public.estibaq_portal_applications to authenticated;
grant insert(owner_id,business_name,activity,city,declared_count,branches) on public.estibaq_portal_applications to authenticated;
grant update(status) on public.estibaq_portal_applications to authenticated;
create policy portal_admin_self_read on public.estibaq_portal_admins for select to authenticated using(user_id=(select auth.uid()));
create policy portal_application_read on public.estibaq_portal_applications for select to authenticated using((owner_id=(select auth.uid()) and exists(select 1 from public.estibaq_portal_invites i where i.user_id=(select auth.uid()) and i.enabled)) or exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
create policy portal_application_submit on public.estibaq_portal_applications for insert to authenticated with check(owner_id=(select auth.uid()) and status='pending' and exists(select 1 from public.estibaq_portal_invites i where i.user_id=(select auth.uid()) and i.enabled) and not exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
create policy portal_application_review on public.estibaq_portal_applications for update to authenticated using(status='pending' and exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid()))) with check(status in ('approved','rejected') and exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
-- Bootstrap platform owner manually by verified auth.users UUID, never through a public endpoint.
commit;
