-- Run only on the isolated pilot. Requires both designated test owners, no real seats used.
begin;
do $$
declare x record;
begin
 for x in select o.name,u.id,u.email from public.fb_orgs o join auth.users u on u.id=o.id
          where o.name in ('اختبار استباق مقهى','اختبار استباق مطعم') and u.email_confirmed_at is not null
          and not exists(select 1 from public.estibaq_portal_admins a where a.user_id=u.id)
 loop
   perform set_config(case when x.name='اختبار استباق مقهى' then 'test.cafe' else 'test.restaurant' end,
       jsonb_build_object('sub',x.id,'email',lower(x.email),'role','authenticated')::text,true);
 end loop;
 if exists(select 1 from public.estibaq_portal_slots where seat in (29,30)) then raise exception 'requires two unused seats'; end if;
 -- Only temporary fixtures, assigned using existing test identities. No auth updates.
 insert into public.estibaq_portal_slots(seat,email,mode,created_by,claimed_by)
 select seat,current_setting(key)::jsonb->>'email','invite',
        (current_setting(key)::jsonb->>'sub')::uuid,(current_setting(key)::jsonb->>'sub')::uuid
 from (values(29,'test.cafe'),(30,'test.restaurant')) t(seat,key);
 insert into public.estibaq_portal_applications(owner_id,business_name,activity,city,declared_count,branches,status)
 select claimed_by,'Rollback test',case seat when 29 then 'cafe' else 'restaurant' end,'Test',1,
        '[{"name":"Branch","city":"Test"}]','pending'
 from public.estibaq_portal_slots where seat in (29,30);
end $$;
set local role anon;
do $$ begin
 begin perform id from public.estibaq_field_counts; raise exception 'anon read';
 exception when insufficient_privilege then null; end;
end $$;
reset role;
set local role authenticated;
do $$ begin
 perform set_config('request.jwt.claims',current_setting('test.cafe'),true);
 begin
  insert into public.estibaq_field_counts(application_id,branch_no,topic,day,orders,affected,source)
  values ((select id from public.estibaq_portal_applications where owner_id=auth.uid()),1,'delay',current_date-1,500,3,'manual');
  raise exception 'pending write';
 exception when insufficient_privilege then null; end;
end $$;
reset role;
update public.estibaq_portal_applications set status='approved' where owner_id in
 (select claimed_by from public.estibaq_portal_slots where seat in (29,30));
set local role authenticated;
do $$
declare k text; a uuid; obs uuid; prior uuid; counter int=0;
begin
 foreach k in array array['test.cafe','test.restaurant'] loop
   perform set_config('request.jwt.claims',current_setting(k),true);
   select id into strict a from public.estibaq_portal_applications where owner_id=auth.uid();
   if exists(select from public.estibaq_field_counts) or exists(select from public.estibaq_field_reviews)
      or exists(select from public.estibaq_field_completions) then raise exception 'tenant read'; end if;
   if counter>0 then
    begin
     insert into public.estibaq_field_reviews(observation_id,problem,finding) values(prior,false,'foreign');
     raise exception 'foreign review';
    exception when insufficient_privilege then null; end;
   end if;
   begin
    insert into public.estibaq_field_counts(application_id,branch_no,topic,day,orders,affected,source)
    values(a,2,'delay',current_date-1,500,12,'manual'); raise exception 'invalid branch';
   exception when insufficient_privilege then null; end;
   insert into public.estibaq_field_counts(application_id,branch_no,topic,day,orders,affected,source)
     values(a,1,'delay',current_date-2,1000,3,'manual') returning id into prior;
   begin
    insert into public.estibaq_field_reviews(observation_id,problem,finding) values(prior,false,'missing baseline');
    raise exception 'no comparison';
   exception when insufficient_privilege then null; end;
   insert into public.estibaq_field_counts(application_id,branch_no,topic,day,orders,affected,source)
     values(a,1,'delay',current_date-1,1000,30+counter,'csv') returning id into obs;
   begin
    insert into public.estibaq_field_counts(application_id,branch_no,topic,day,orders,affected,source)
      values(a,1,'delay',current_date-1,1000,80,'csv'); raise exception 'duplicate';
   exception when unique_violation then null; end;
   insert into public.estibaq_field_reviews(observation_id,problem,finding,action,responsible)
     values(obs,true,'finding','action','team');
   insert into public.estibaq_field_completions(observation_id,note,minutes_saved)
     values(obs,'done',10);
   if (select count(*) from public.estibaq_field_counts)<>2 or
      (select count(*) from public.estibaq_field_reviews)<>1 or
      (select count(*) from public.estibaq_field_completions)<>1 then raise exception 'own read'; end if;
   begin update public.estibaq_field_counts set affected=0 where id=obs; raise exception 'update allowed';
   exception when insufficient_privilege then null; end;
   counter:=counter+1;
 end loop;
end $$;
reset role;
-- Simulate the admin guard with a test actor only, within this transaction.
do $$ begin
 perform set_config('request.jwt.claims',current_setting('test.cafe'),true);
 insert into public.estibaq_portal_admins(user_id) values(auth.uid());
end $$;
update public.estibaq_portal_slots set enabled=false where seat=30;
set local role authenticated;
do $$ begin
 perform set_config('request.jwt.claims',current_setting('test.restaurant'),true);
 if exists(select from public.estibaq_field_counts) or exists(select from public.estibaq_field_reviews)
    or exists(select from public.estibaq_field_completions) then raise exception 'disabled access'; end if;
end $$;
rollback;
select 'PASS two tenants, approval, isolation, review, action, duplicate, immutable, disabled, rollback' as result;
