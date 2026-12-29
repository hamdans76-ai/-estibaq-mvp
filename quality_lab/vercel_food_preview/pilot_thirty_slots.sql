-- Estibaq isolated restaurant/cafe pilot: 30 seats, invite-bound email, no seed data.
do $$ begin
 if exists(select 1 from public.estibaq_portal_applications) or exists(select 1 from public.estibaq_portal_invites) then raise exception 'Existing pilot registrations require review'; end if;
end $$;
create schema if not exists estibaq_portal_private;
revoke all on schema estibaq_portal_private from public;
grant usage on schema estibaq_portal_private to anon;
create table public.estibaq_portal_slots (
 seat smallint primary key check(seat between 1 and 30),
 email text not null unique check(email=lower(btrim(email)) and length(email) between 3 and 254 and email ~ '^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$'),
 invite_code uuid not null unique default gen_random_uuid(),
 created_by uuid not null references auth.users(id) default auth.uid(),
 claimed_by uuid unique references auth.users(id),
 enabled boolean not null default true,
 mode text not null check(mode in ('invite','direct')),
 draft jsonb,
 created_at timestamptz not null default now(),
 check ((mode='invite' and draft is null) or (mode='direct' and draft is not null and jsonb_typeof(draft)='object' and octet_length(draft::text)<=16000))
);
alter table public.estibaq_portal_slots enable row level security;
revoke all on public.estibaq_portal_slots from public,anon,authenticated;
grant select,insert(seat,email,mode,draft),update(enabled,claimed_by) on public.estibaq_portal_slots to authenticated;
create policy portal_slots_admin_read on public.estibaq_portal_slots for select to authenticated using(exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
create policy portal_slots_member_read on public.estibaq_portal_slots for select to authenticated using(enabled and email=lower(coalesce((select auth.jwt())->>'email','')) and (claimed_by is null or claimed_by=(select auth.uid())));
create policy portal_slots_admin_insert on public.estibaq_portal_slots for insert to authenticated with check(created_by=(select auth.uid()) and claimed_by is null and enabled and exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
create policy portal_slots_admin_update on public.estibaq_portal_slots for update to authenticated using(exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid()))) with check(exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
create policy portal_slots_member_claim on public.estibaq_portal_slots for update to authenticated using(enabled and claimed_by is null and email=lower(coalesce((select auth.jwt())->>'email',''))) with check(enabled and claimed_by=(select auth.uid()) and email=lower(coalesce((select auth.jwt())->>'email','')));
create function estibaq_portal_private.slot_update_guard() returns trigger language plpgsql security invoker set search_path='' as $$
begin
 if exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())) then
  if new.claimed_by is distinct from old.claimed_by then raise exception 'Access denied'; end if;
 elsif old.claimed_by is not null or new.claimed_by is distinct from auth.uid() or new.enabled is distinct from old.enabled or not old.enabled then raise exception 'Access denied';
 end if;
 return new;
end $$;
revoke all on function estibaq_portal_private.slot_update_guard() from public,anon,authenticated;
create trigger portal_slots_update_guard before update on public.estibaq_portal_slots for each row execute function estibaq_portal_private.slot_update_guard();
-- Non-exposed security definer: anon only, returns boolean for exact random code and email, no data returned.
create function estibaq_portal_private.invite_check(p_email text,p_code uuid) returns boolean language sql stable security definer set search_path='' as $$
 select auth.uid() is null and exists(select 1 from public.estibaq_portal_slots s where s.email=lower(btrim(p_email)) and s.invite_code=p_code and s.enabled and s.claimed_by is null);
$$;
revoke all on function estibaq_portal_private.invite_check(text,uuid) from public,anon,authenticated;
grant execute on function estibaq_portal_private.invite_check(text,uuid) to anon;
create function public.estibaq_portal_invite_check(p_email text,p_code uuid) returns boolean language sql stable security invoker set search_path='' as $$
 select estibaq_portal_private.invite_check(p_email,p_code);
$$;
revoke all on function public.estibaq_portal_invite_check(text,uuid) from public,anon,authenticated;
grant execute on function public.estibaq_portal_invite_check(text,uuid) to anon;
drop policy portal_application_read on public.estibaq_portal_applications;
create policy portal_application_read on public.estibaq_portal_applications for select to authenticated using((owner_id=(select auth.uid()) and exists(select 1 from public.estibaq_portal_slots s where s.claimed_by=(select auth.uid()) and s.enabled and s.email=lower(coalesce((select auth.jwt())->>'email','')))) or exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
drop policy portal_application_submit on public.estibaq_portal_applications;
create policy portal_application_submit on public.estibaq_portal_applications for insert to authenticated with check(owner_id=(select auth.uid()) and status='pending' and exists(select 1 from public.estibaq_portal_slots s where s.claimed_by=(select auth.uid()) and s.enabled and s.email=lower(coalesce((select auth.jwt())->>'email',''))) and not exists(select 1 from public.estibaq_portal_admins a where a.user_id=(select auth.uid())));
