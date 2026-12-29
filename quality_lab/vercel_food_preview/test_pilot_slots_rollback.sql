begin;
select set_config('test.admin',jsonb_build_object('sub',u.id,'email',u.email,'role','authenticated')::text,true) from auth.users u join public.estibaq_portal_admins a on a.user_id=u.id;
select set_config('test.member1',jsonb_build_object('sub',id,'email',lower(email),'role','authenticated')::text,true) from auth.users where email_confirmed_at is not null and not exists(select 1 from public.estibaq_portal_admins a where a.user_id=id) order by id limit 1;
select set_config('test.member2',jsonb_build_object('sub',id,'email',lower(email),'role','authenticated')::text,true) from auth.users where email_confirmed_at is not null and not exists(select 1 from public.estibaq_portal_admins a where a.user_id=id) order by id offset 1 limit 1;
set local role authenticated;
select set_config('request.jwt.claims',current_setting('test.admin'),true);
insert into public.estibaq_portal_slots(seat,email,mode) values (1,current_setting('test.member1')::jsonb->>'email','invite'),(2,current_setting('test.member2')::jsonb->>'email','invite');
select set_config('test.code',(select invite_code::text from public.estibaq_portal_slots where seat=1),true);
do $$ begin
 if (select count(*) from public.estibaq_portal_slots)<>2 then raise exception 'admin read failed'; end if;
 begin
  insert into public.estibaq_portal_slots(seat,email,mode) values(31,'capacity-test@example.invalid','invite');
  raise exception 'seat 31 unexpectedly accepted';
 exception when check_violation then null; end;
end $$;
reset role;
set local role anon;
select set_config('request.jwt.claims','{}',true);
do $$ begin
 if not public.estibaq_portal_invite_check(current_setting('test.member1')::jsonb->>'email',current_setting('test.code')::uuid) then raise exception 'valid invitation failed'; end if;
 if public.estibaq_portal_invite_check(current_setting('test.member2')::jsonb->>'email',current_setting('test.code')::uuid) then raise exception 'wrong email accepted'; end if;
 begin perform count(*) from public.estibaq_portal_slots; raise exception 'anonymous read permitted'; exception when insufficient_privilege then null; end;
end $$;
reset role; set local role authenticated;
select set_config('request.jwt.claims',current_setting('test.member1'),true);
do $$ begin
 if (select count(*) from public.estibaq_portal_slots)<>1 then raise exception 'member leak'; end if;
 update public.estibaq_portal_slots set claimed_by=auth.uid() where seat=1;
 if not exists(select 1 from public.estibaq_portal_slots where seat=1 and claimed_by=auth.uid()) then raise exception 'claim failed'; end if;
 begin insert into public.estibaq_portal_slots(seat,email,mode) values(3,'blocked@example.invalid','invite'); raise exception 'member insert succeeded'; exception when insufficient_privilege then null; end;
 insert into public.estibaq_portal_applications(owner_id,business_name,activity,city,declared_count,branches) values(auth.uid(),'Rolled back test','cafe','Test',1,'[{"name":"Test","city":"Test"}]'::jsonb);
 if (select count(*) from public.estibaq_portal_applications)<>1 then raise exception 'app submit failed'; end if;
end $$;
select set_config('request.jwt.claims',current_setting('test.member2'),true);
do $$ begin if (select count(*) from public.estibaq_portal_applications)<>0 then raise exception 'cross tenant leak'; end if; end $$;
select set_config('request.jwt.claims',current_setting('test.admin'),true);
update public.estibaq_portal_slots set enabled=false where seat=1;
select set_config('request.jwt.claims',current_setting('test.member1'),true);
do $$ begin
 if (select count(*) from public.estibaq_portal_slots)<>0 or (select count(*) from public.estibaq_portal_applications)<>0 then raise exception 'disabled tenant still sees records'; end if;
end $$;
rollback;
select 'passed: role isolation, wrong email, anon deny, seat 31 deny, member claim, disabled access; rolled back' as result;