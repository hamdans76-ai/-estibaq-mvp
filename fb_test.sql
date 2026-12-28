begin;
do $$
declare a uuid:=gen_random_uuid(); b uuid:=gen_random_uuid(); c uuid:=gen_random_uuid(); x uuid;
begin
insert into auth.users(id) values(a),(b),(c);
set local role authenticated;
foreach x in array array[a,b] loop
 perform set_config('request.jwt.claim.sub',x::text,true);
 insert into public.fb_orgs(name,sector) values('test',case when x=a then 'مطعم' else 'مقهى' end);
 insert into public.fb_counts(org,branch,issue,day,orders,complaints)
 values(x,'1','delay',current_date-2,1000,2),(x,'1','delay',current_date-1,1000,24);
 insert into public.fb_reviews(org,branch,issue,day,action,responsible)
 values(x,'1','delay',current_date-1,'review','owner');
 if (select count(*) from public.fb_orgs)<>1 or (select count(*) from public.fb_counts)<>2
 or (select count(*) from public.fb_reviews)<>1 then raise exception 'scope'; end if;
end loop;
begin
 insert into public.fb_counts(org,branch,issue,day,orders,complaints) values(a,'2','delay',current_date,100,2);
 raise exception 'cross write';
exception when insufficient_privilege then null; end;
perform set_config('request.jwt.claim.sub',a::text,true);
insert into public.fb_team values(a,c);
perform set_config('request.jwt.claim.sub',c::text,true);
if (select count(*) from public.fb_counts)<>2 then raise exception 'team'; end if;
insert into public.fb_counts(org,branch,issue,day,orders,complaints) values(a,'1','delay',current_date,1000,3);
begin
 insert into public.fb_reviews(org,branch,issue,day,action,responsible) values(a,'1','delay',current_date,'wrong','staff');
 raise exception 'role';
exception when insufficient_privilege then null; end;
perform set_config('request.jwt.claim.sub',a::text,true);
delete from public.fb_team where member=c;
perform set_config('request.jwt.claim.sub',c::text,true);
if exists(select from public.fb_counts) then raise exception 'revoke'; end if;
end $$;
select 'PASS' as isolation;
rollback;
