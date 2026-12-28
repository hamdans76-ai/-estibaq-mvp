create table public.fb_orgs(
 id uuid primary key default auth.uid() references auth.users,
 name text not null check(length(trim(name)) between 1 and 100),
 sector text not null check(sector in ('مطعم','مقهى'))
);
create table public.fb_team(
 org uuid references public.fb_orgs not null,
 member uuid references auth.users not null,
 primary key(org,member)
);
create index fb_member on public.fb_team(member);
create table public.fb_counts(
 org uuid references public.fb_orgs not null,
 branch text not null check(length(trim(branch)) between 1 and 80),
 issue text not null check(length(trim(issue)) between 1 and 80),
 day date not null check(day <= (now() at time zone 'Asia/Riyadh')::date),
 orders int not null check(orders between 1 and 10000000),
 complaints int not null check(complaints between 0 and least(orders,50000)),
 author uuid default auth.uid() not null,
 primary key(org,branch,issue,day)
);
create table public.fb_reviews(
 org uuid not null, branch text not null, issue text not null, day date not null,
 action text not null check(length(trim(action)) between 1 and 500),
 responsible text not null check(length(trim(responsible)) between 1 and 100),
 created timestamptz default now() not null,
 author uuid default auth.uid() not null,
 primary key(org,branch,issue,day),
 foreign key(org,branch,issue,day) references public.fb_counts
);
alter table public.fb_team enable row level security;
create policy team_read on public.fb_team for select to authenticated
 using(org=(select auth.uid()) or member=(select auth.uid()));
create policy team_add on public.fb_team for insert to authenticated with check(org=(select auth.uid()));
create policy team_remove on public.fb_team for delete to authenticated using(org=(select auth.uid()));
alter table public.fb_orgs enable row level security;
create policy org_add on public.fb_orgs for insert to authenticated with check(id=(select auth.uid()));
create policy org_read on public.fb_orgs for select to authenticated
 using(id=(select auth.uid()) or id in (select org from public.fb_team where member=(select auth.uid())));
alter table public.fb_counts enable row level security;
alter table public.fb_reviews enable row level security;
create policy count_read on public.fb_counts for select to authenticated using(org in (select id from public.fb_orgs));
create policy count_add on public.fb_counts for insert to authenticated
 with check(org in (select id from public.fb_orgs) and author=(select auth.uid()));
create policy review_read on public.fb_reviews for select to authenticated using(org in (select id from public.fb_orgs));
create policy review_add on public.fb_reviews for insert to authenticated
 with check(org=(select auth.uid()) and author=(select auth.uid()));
revoke all on public.fb_orgs,public.fb_team,public.fb_counts,public.fb_reviews from public,anon,authenticated;
grant select on public.fb_orgs,public.fb_team,public.fb_counts,public.fb_reviews to authenticated;
grant insert(name,sector) on public.fb_orgs to authenticated;
grant insert,delete on public.fb_team to authenticated;
grant insert(org,branch,issue,day,orders,complaints) on public.fb_counts to authenticated;
grant insert(org,branch,issue,day,action,responsible) on public.fb_reviews to authenticated;
