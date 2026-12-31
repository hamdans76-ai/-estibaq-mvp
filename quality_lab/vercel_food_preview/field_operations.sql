-- Additive migration for the isolated pilot only. No auth, mail, fb_* or seat changes.
create table public.estibaq_field_counts (
    id uuid primary key default gen_random_uuid(),
    application_id uuid not null references public.estibaq_portal_applications(id),
    branch_no smallint not null check (branch_no between 1 and 50),
    topic text not null check (topic in ('delay','clean','staff','price','drink','food','missing','delivery')),
    day date not null check (day between date '2000-01-01' and (now() at time zone 'Asia/Riyadh')::date),
    orders integer not null check (orders between 1 and 10000000),
    affected integer not null check (affected between 0 and least(orders,50000)),
    source text not null check (source in ('manual','csv')),
    created_at timestamptz not null default now(),
    unique (application_id,branch_no,topic,day)
);
create table public.estibaq_field_reviews (
    observation_id uuid primary key references public.estibaq_field_counts(id),
    problem boolean not null,
    finding text not null check (length(btrim(finding)) between 1 and 350),
    action text,
    responsible text,
    event_at timestamptz,
    created_at timestamptz not null default now(),
    check ((problem and action is not null and length(btrim(action)) between 1 and 350
            and responsible is not null and length(btrim(responsible)) between 1 and 80)
        or (not problem and action is null and responsible is null and event_at is null)),
    check (event_at is null or (isfinite(event_at) and event_at <= created_at))
);
create table public.estibaq_field_completions (
    observation_id uuid primary key references public.estibaq_field_reviews(observation_id),
    note text not null check (length(btrim(note)) between 1 and 350),
    minutes_saved integer check (minutes_saved between 0 and 1000000),
    saving_sar integer check (saving_sar between 0 and 100000000),
    created_at timestamptz not null default now()
);
alter table public.estibaq_field_counts enable row level security;
alter table public.estibaq_field_reviews enable row level security;
alter table public.estibaq_field_completions enable row level security;
revoke all on public.estibaq_field_counts,public.estibaq_field_reviews,public.estibaq_field_completions
    from public,anon,authenticated;
grant select on public.estibaq_field_counts,public.estibaq_field_reviews,public.estibaq_field_completions to authenticated;
grant insert(application_id,branch_no,topic,day,orders,affected,source) on public.estibaq_field_counts to authenticated;
grant insert(observation_id,problem,finding,action,responsible,event_at) on public.estibaq_field_reviews to authenticated;
grant insert(observation_id,note,minutes_saved,saving_sar) on public.estibaq_field_completions to authenticated;

-- The existing applications policy checks the active seat and matching JWT email.
-- Explicit ownership excludes the platform administrator's onboarding view.
create policy field_own_application on public.estibaq_field_counts for all to authenticated
using (exists (
    select 1 from public.estibaq_portal_applications a
    where a.id=application_id and a.owner_id=(select auth.uid()) and a.status='approved'
      and branch_no<=a.declared_count
      and (topic<>'drink' or a.activity<>'restaurant')
      and (topic not in ('food','missing','delivery') or a.activity<>'cafe')
      and not exists (select 1 from public.estibaq_portal_admins m where m.user_id=(select auth.uid()))
));
-- Without a WITH CHECK clause PostgreSQL uses the same USING condition for inserts.
-- The subqueries are security invoker and inherit the parent table's RLS.
create policy field_review_read on public.estibaq_field_reviews for select to authenticated
using (exists (select 1 from public.estibaq_field_counts c where c.id=observation_id));
create policy field_review_write on public.estibaq_field_reviews for insert to authenticated
with check (exists (
    select 1 from public.estibaq_field_counts c join public.estibaq_field_counts b
      on (b.application_id,b.branch_no,b.topic,b.day)=(c.application_id,c.branch_no,c.topic,c.day-1)
    where c.id=observation_id and (event_at is null or event_at >= (c.day::timestamp at time zone 'Asia/Riyadh'))
));
create policy field_completed_action on public.estibaq_field_completions for all to authenticated
using (exists (select 1 from public.estibaq_field_reviews r
    where r.observation_id=estibaq_field_completions.observation_id and r.problem));
