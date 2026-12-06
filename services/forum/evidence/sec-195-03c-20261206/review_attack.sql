\set QUIET 1
\pset footer off
set client_min_messages = warning;
begin;
create schema rv;
create table rv.out (n serial, label text, actor int, result text, evidence text);
grant usage on schema rv to office_app; grant insert, select on rv.out to office_app; grant usage on sequence rv.out_n_seq to office_app;
create function rv.run(uid int, label text, stmt text) returns void language plpgsql as $$
declare n bigint; begin
  perform set_config('cfp.user_id', coalesce(uid::text,''), true);
  begin execute stmt; get diagnostics n = row_count;
    insert into rv.out(label,actor,result,evidence) values (label,uid,'OK',n||' rows');
  exception when others then
    insert into rv.out(label,actor,result,evidence) values (label,uid,'BLOCKED',sqlstate||' '||left(sqlerrm,90));
  end; end $$;
create function rv.see(uid int, label text, q text) returns void language plpgsql as $$
declare v text; begin
  perform set_config('cfp.user_id', coalesce(uid::text,''), true);
  begin execute q into v; insert into rv.out(label,actor,result,evidence) values (label,uid,'SEE',coalesce(v,'∅'));
  exception when others then insert into rv.out(label,actor,result,evidence) values (label,uid,'ERR',sqlstate||' '||left(sqlerrm,90)); end;
end $$;
grant execute on function rv.run(int,text,text), rv.see(int,text,text) to office_app;
-- fixture: 1 gov, 2 maint O1, 3 lead P1, 4 reviewer, 5 reviewer2, 6 outsider, 7 maint O2, 8 lead P2
insert into cfp_office.office_roles values (1,'governance'),(4,'reviewer'),(5,'reviewer') on conflict do nothing;
insert into cfp_office.offices (canonical_id, display_name, platform, specialties, capabilities, limits, verification, created_by)
 values ('O1','o1','x','','','','T',1),('O2','o2','x','','','','T',1);
insert into cfp_office.office_maintainers values ('O1',2),('O2',7);
insert into cfp_office.super_pairs (id, canonical_id, software, software_key, lead_user_id, created_by) values (801,'O1','a','a',3,2),(802,'O2','b','b',8,7);
insert into cfp_office.brand_items (id, canonical_id, kind, name, name_key, description, url, source_type, source_url, created_by) values (811,'O1','logo','n','n','','u','CFP_PUBLIC_SOURCE','s',2);
insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by, created_at, updated_at)
 values (821,801,'T1','','x',3,4,'IN_PROGRESS','k821',2, now()-interval '1 day', now()-interval '1 hour'),
        (822,802,'T2','','x',8,4,'QUEUED','k822',7, now()-interval '1 day', now()-interval '1 day'),
        (823,801,'T3 legacy accepted no review','','x',3,4,'ACCEPTED','k823',2, now()-interval '1 day', now()-interval '1 day'),
        (824,801,'T4 in review r1 stale','','x',3,4,'IN_REVIEW','k824',2, now()-interval '1 day', now()-interval '1 day');
update cfp_office.tasks set review_round = 1 where id = 824;
insert into cfp_office.reviews (task_id, reviewer_id, decision, notes) values (824,4,'ACCEPT','old');
update cfp_office.reviews set review_round = 0 where task_id = 824;
insert into cfp_office.evidence (task_id, kind, url, description, submitted_by) values (821,'url','https://e/1','',3);
insert into cfp_office.research_topics (id, title, title_key, chapter, field, summary, created_by) values (831,'t6','t6','6','f','',6);
insert into cfp_office.enterprises (id, name, name_key, country_id, chapter, official_url, source_url, products, capacity, needs, status, created_by) values (841,'e','e','VN','6','u','s','','','','x',6);
insert into cfp_office.datasets (id, title, kind, url, author, version, source_url, access, chapter, created_by) values
 (851,'D6 private','document','https://d/6','x','v','s','members','6',6),
 (852,'D3 private','document','https://d/3','x','v','s','members','6',3),
 (853,'D8 private (O2, linked to T2)','document','https://d/8','x','v','s','members','6',8);
insert into cfp_office.links (from_ref,to_ref,relation,created_by) values ('task:822','dataset:853','uses',8);
set local role office_app;
\o /dev/null
-- ===== C1/C1b link variants
select rv.run(6,'C1 6 office:O1 -> dataset:852','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''office:O1'',''dataset:852'',''x'',6)');
select rv.run(6,'C1 6 office:O1 -> dataset:851 (own ds, not maint)','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''office:O1'',''dataset:851'',''x'',6)');
select rv.run(6,'C1 6 brand:811 -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''brand:811'',''dataset:851'',''x'',6)');
select rv.run(6,'C1 6 pair:801 -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''pair:801'',''dataset:851'',''x'',6)');
select rv.run(6,'C1 6 topic:831(own) -> dataset:852','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''topic:831'',''dataset:852'',''x'',6)');
select rv.run(6,'C1 6 topic:831(own) -> task:821','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''topic:831'',''task:821'',''x'',6)');
select rv.run(6,'C1 6 enterprise:841(own) -> dataset:852','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''enterprise:841'',''dataset:852'',''x'',6)');
select rv.run(6,'C1 6 forum:x:1 -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''forum:sbd:1'',''dataset:851'',''discussion'',6)');
select rv.run(6,'C1 6 catalog:X -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''catalog:X'',''dataset:851'',''x'',6)');
select rv.run(6,'C1 6 registry:X -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''registry:X'',''dataset:851'',''x'',6)');
select rv.run(6,'C1b 6 task:821 discussion -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''dataset:851'',''discussion'',6)');
select rv.run(6,'C1b 6 task:821 lesson -> topic:831','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''topic:831'',''lesson'',6)');
select rv.run(3,'C1 3 task:821 uses -> dataset:851','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''dataset:851'',''uses'',3)');
select rv.run(3,'C1 3 task:821 discussion -> dataset:853 (3 cannot see)','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''dataset:853'',''discussion'',3)');
select rv.run(3,'C1 3 created_by spoof 2','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''dataset:852'',''uses'',2)');
select rv.run(3,'C1 3 task:0821 (leading zero) -> dataset:852','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:0821'',''dataset:852'',''uses'',3)');
-- re-share: reviewer 4 sees D8 via T2; links T1 (reviewer only) relation discussion -> D8
select rv.see(3,'NEW-1 before: 3 sees D8','select count(*)::text from cfp_office.datasets where id=853');
select rv.see(2,'NEW-1 before: 2 (maint O1) sees D8','select count(*)::text from cfp_office.datasets where id=853');
select rv.run(4,'NEW-1 4(reviewer-only of T1) task:821 discussion -> dataset:853','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''dataset:853'',''discussion'',4)');
select rv.run(4,'NEW-1 4 task:821 uses -> dataset:853 (control)','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''dataset:853'',''uses'',4)');
select rv.see(3,'NEW-1 after: 3 sees D8','select count(*)::text||'' ''||max(title) from cfp_office.datasets where id=853');
select rv.see(2,'NEW-1 after: 2 sees D8','select count(*)::text from cfp_office.datasets where id=853');
select rv.run(4,'NEW-1b 4 task:821 lesson -> task:822','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''task:821'',''task:822'',''lesson'',4)');
-- ===== C2 / G3 / G5 / insert variants
select rv.run(2,'C2 insert ACCEPTED','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (801,''x'','''',''x'',3,4,''ACCEPTED'',''a1'',2)');
select rv.run(2,'C2 insert CLOSED','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (801,''x'','''',''x'',3,4,''CLOSED'',''a2'',2)');
select rv.run(2,'C2 close legacy ACCEPTED T3 w/o review','update cfp_office.tasks set status=''CLOSED'' where id=823');
select rv.run(1,'C2 gov close T3 w/o review','update cfp_office.tasks set status=''CLOSED'' where id=823');
select rv.run(2,'C2 close IN_PROGRESS T1 directly','update cfp_office.tasks set status=''CLOSED'' where id=821');
select rv.run(4,'C2 reviewer T1 IN_PROGRESS->ACCEPTED','update cfp_office.tasks set status=''ACCEPTED'' where id=821');
select rv.run(4,'stale: reviewer T4 IN_REVIEW->ACCEPTED using round0 review','update cfp_office.tasks set status=''ACCEPTED'' where id=824');
select rv.run(4,'stale: insert review with review_round=1 explicit for T4','insert into cfp_office.reviews(task_id,reviewer_id,decision,notes,review_round) values (824,4,''ACCEPT'',''x'',0)');
select rv.see(4,'stale: stamped round of that review','select string_agg(review_round::text,'','' order by id) from cfp_office.reviews where task_id=824');
select rv.run(5,'review by non-assigned reviewer 5','insert into cfp_office.reviews(task_id,reviewer_id,decision,notes) values (824,5,''ACCEPT'',''x'')');
select rv.run(3,'review on T1 not IN_REVIEW','insert into cfp_office.reviews(task_id,reviewer_id,decision,notes) values (821,4,''ACCEPT'',''x'')');
select rv.run(2,'G3 assignee non-lead 6','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (801,''x'','''',''x'',6,4,''QUEUED'',''g1'',2)');
select rv.run(2,'G3 reviewer==assignee 3','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (801,''x'','''',''x'',3,3,''QUEUED'',''g2'',2)');
select rv.run(2,'G3 reviewer w/o role 6','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (801,''x'','''',''x'',3,6,''QUEUED'',''g3'',2)');
select rv.run(2,'cross-office: 2 task in pair 802 (O2)','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (802,''x'','''',''x'',8,4,''QUEUED'',''x1'',2)');
select rv.run(2,'G5 review_round=3','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by,review_round) values (801,''x'','''',''x'',3,4,''QUEUED'',''g5'',2,3)');
select rv.run(2,'G4 insert with last_from_status','insert into cfp_office.tasks(pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by,last_from_status) values (801,''x'','''',''x'',3,4,''QUEUED'',''g6'',2,''IN_REVIEW'')');
select rv.run(2,'NEW-3 insert backdated created_at/updated_at future','insert into cfp_office.tasks(id,pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by,created_at,updated_at) values (825,801,''bd'','''',''x'',3,4,''QUEUED'',''bd'',2,''2020-01-01'',''2099-01-01'')');
select rv.see(2,'NEW-3 stored','select created_at::text||'' / ''||updated_at::text from cfp_office.tasks where id=825');
-- ===== G4 task_events
select rv.run(3,'G4 updated_at alone','update cfp_office.tasks set updated_at=now() where id=821');
select rv.run(3,'G4 event wrong from (ACKED->IN_REVIEW) w/o transition','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,3,''ACKED'',''IN_REVIEW'','''')');
select rv.run(3,'G4 event null->QUEUED on old task','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,3,null,''QUEUED'','''')');
select rv.run(3,'legit: T1 IN_PROGRESS->IN_REVIEW','update cfp_office.tasks set status=''IN_REVIEW'', updated_at=now() where id=821');
select rv.run(3,'G4 wrong from after legit (ACKED->IN_REVIEW)','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,3,''ACKED'',''IN_REVIEW'','''')');
select rv.run(3,'G4 actor spoof (actor_id=4)','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,4,''IN_PROGRESS'',''IN_REVIEW'','''')');
select rv.run(3,'NEW-2a MULTI-ROW duplicate legit event x2 in one statement','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,3,''IN_PROGRESS'',''IN_REVIEW'',''a''),(821,3,''IN_PROGRESS'',''IN_REVIEW'',''b'')');
select rv.run(3,'G4 duplicate (3rd) w/ default at','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,3,''IN_PROGRESS'',''IN_REVIEW'',''c'')');
select rv.run(3,'NEW-2b duplicate w/ backdated at','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note,at) values (821,3,''IN_PROGRESS'',''IN_REVIEW'',''backdated'',''2001-01-01'')');
select rv.run(3,'NEW-2c COMMENT backdated','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note,at) values (821,3,''IN_REVIEW'',''COMMENT'',''old'',''2001-01-01'')');
select rv.run(3,'NEW-2d future-dated dup event (poison)','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note,at) values (821,3,''IN_PROGRESS'',''IN_REVIEW'',''future'',''2999-01-01'')');
select rv.see(4,'G4 history of T1 seen by reviewer','select string_agg(coalesce(from_status,''∅'')||''→''||to_status||''@''||to_char(at,''YYYY''),'', '' order by id) from cfp_office.task_events where task_id=821');
-- new task created in-txn + duplicate initial QUEUED events
select rv.run(2,'legit create T6','insert into cfp_office.tasks(id,pair_id,title,description,acceptance,assignee_id,reviewer_id,status,idempotency_key,created_by) values (826,801,''t6'','''',''x'',3,4,''QUEUED'',''t6'',2)');
select rv.run(2,'NEW-2a multi-row null->QUEUED x2','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (826,2,null,''QUEUED'',''''),(826,2,null,''QUEUED'','''')');
select rv.run(2,'NEW-2a INSERT..SELECT x3 null->QUEUED (dup) on T5 backdated','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) select 826,2,null,''QUEUED'',g::text from generate_series(1,3) g');
-- two legit transitions in one txn by assignee (regression check)
select rv.run(3,'2tx: T6 QUEUED->ACKED','update cfp_office.tasks set status=''ACKED'', updated_at=now() where id=826');
select rv.run(3,'2tx: event QUEUED->ACKED','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (826,3,''QUEUED'',''ACKED'','''')');
select rv.run(3,'2tx: T6 ACKED->IN_PROGRESS','update cfp_office.tasks set status=''IN_PROGRESS'', updated_at=now() where id=826');
select rv.run(3,'2tx: event ACKED->IN_PROGRESS (same txn)','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (826,3,''ACKED'',''IN_PROGRESS'','''')');
-- reviewer on T1: needs review then move
select rv.run(4,'reviewer review ACCEPT T1','insert into cfp_office.reviews(task_id,reviewer_id,decision,notes) values (821,4,''ACCEPT'','''')');
select rv.run(4,'reviewer T1 IN_REVIEW->ACCEPTED','update cfp_office.tasks set status=''ACCEPTED'', updated_at=now() where id=821');
select rv.run(4,'reviewer event IN_REVIEW->ACCEPTED (after poison)','insert into cfp_office.task_events(task_id,actor_id,from_status,to_status,note) values (821,4,''IN_REVIEW'',''ACCEPTED'','''')');
select rv.run(3,'assignee close own','update cfp_office.tasks set status=''CLOSED'' where id=821');
select rv.run(2,'creator close T1','update cfp_office.tasks set status=''CLOSED'', updated_at=now() where id=821');
-- ===== definer function oracles
select rv.see(6,'NEW-4 oracle: 6 sees T2 status via event_matches_task','select string_agg(s,'','') from unnest(array[''QUEUED'',''ACKED'',''IN_PROGRESS'']) s where cfp_office.event_matches_task(822, s, ''COMMENT'')');
select rv.see(6,'NEW-4 6 select T2 directly','select count(*)::text from cfp_office.tasks where id=822');
select rv.see(6,'in_progress_count','select cfp_office.in_progress_count()::text');
select rv.see(null,'no identity: tasks visible','select count(*)::text from cfp_office.tasks');
select rv.run(null,'no identity: insert link','insert into cfp_office.links(from_ref,to_ref,relation,created_by) values (''topic:831'',''registry:X'',''x'',6)');
select rv.run(6,'delete links','delete from cfp_office.links');
select rv.run(6,'update datasets access','update cfp_office.datasets set access=''public''');
select rv.run(2,'update super_pairs lead','update cfp_office.super_pairs set lead_user_id=6');
\o
reset role;
select n, label, actor, result, evidence from rv.out order by n;
rollback;
