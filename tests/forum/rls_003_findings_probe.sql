-- PR #195 • Phản biện độc lập RLS 003 @ a801627 • kiểm tra từng phát hiện C1, C1b, C2, G3, G4, G5 + đối chứng hợp lệ K1–K5.
-- SEC-195-03c (06/12/2026): giữ làm test hồi quy — dòng cuối RLS003_FINDINGS pass=… fail=0 là tiêu chí CI.
-- Chạy trên bản sao cục bộ đã áp 003 (không chạm Supabase). Mọi bước dưới role office_app + cfp.user_id (bỏ qua app).
-- Mỗi bước GIỮ tác động trong giao dịch để đo hậu quả; ROLLBACK ở cuối.
-- Người dùng: 1 governance • 2 maintainer T9 (người giao việc) • 3 lead/người thực thi • 4 reviewer • 6 người ngoài
\set QUIET 1
\pset footer off
set client_min_messages = warning;
begin;
create schema cfp_probe;
create table cfp_probe.out (n serial, finding text, step text, actor int, result text, evidence text);
grant usage on schema cfp_probe to office_app;
grant insert, select on cfp_probe.out to office_app;
grant usage on sequence cfp_probe.out_n_seq to office_app;
-- run(uid, finding, step, sql): chạy và GIỮ tác động; ghi số hàng hoặc SQLSTATE + thông điệp lỗi.
create function cfp_probe.run(uid int, finding text, step text, stmt text) returns void language plpgsql as $$
declare n bigint;
begin
  perform set_config('cfp.user_id', coalesce(uid::text, ''), true);
  begin
    execute stmt; get diagnostics n = row_count;
    insert into cfp_probe.out (finding, step, actor, result, evidence) values (finding, step, uid, 'OK', n || ' hàng');
  exception when others then
    insert into cfp_probe.out (finding, step, actor, result, evidence) values (finding, step, uid, 'BỊ CHẶN', sqlstate || ' ' || left(sqlerrm, 70));
  end;
end $$;
-- see(uid, finding, step, sql trả 1 cột text): ghi điều người dùng nhìn thấy.
create function cfp_probe.see(uid int, finding text, step text, q text) returns void language plpgsql as $$
declare v text;
begin
  perform set_config('cfp.user_id', coalesce(uid::text, ''), true);
  execute q into v;
  insert into cfp_probe.out (finding, step, actor, result, evidence) values (finding, step, uid, 'THẤY', coalesce(v, '∅'));
end $$;
grant execute on function cfp_probe.run(int, text, text, text), cfp_probe.see(int, text, text, text) to office_app;

-- ---------- fixture (superuser, bỏ qua RLS)
insert into cfp_office.office_roles (user_id, role) values (1, 'governance'), (4, 'reviewer') on conflict do nothing;
insert into cfp_office.offices (canonical_id, display_name, platform, specialties, capabilities, limits, verification, created_by)
values ('T9', 'probe', 'x', '', '', '', 'TEST', 1);
insert into cfp_office.office_maintainers (canonical_id, user_id) values ('T9', 2);
insert into cfp_office.super_pairs (id, canonical_id, software, software_key, lead_user_id, created_by) values (9901, 'T9', 'x', 'x-9901', 3, 2);
insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by)
values (9911, 9901, 'T', '', 'x', 3, 4, 'IN_PROGRESS', 'probe-T', 2);
insert into cfp_office.datasets (id, title, kind, url, author, version, source_url, access, chapter, created_by) values
  (9921, 'Tài liệu nội bộ của 6', 'document', 'https://e/noi-bo-6', 'x', 'v1', 'https://e/x', 'members', '6', 6),
  (9922, 'Tài liệu của 3', 'document', 'https://e/cua-3', 'x', 'v1', 'https://e/y', 'members', '6', 3),
  (9923, 'Tài liệu 6 cài vào', 'document', 'https://e/cai-vao', 'x', 'v1', 'https://e/z', 'members', '6', 6),
  (9924, 'Tài liệu riêng của reviewer 4', 'document', 'https://e/cua-4', 'x', 'v1', 'https://e/w', 'members', '6', 4);
set local role office_app;
\o /dev/null

-- C1: người thực thi (3) gắn tài liệu nội bộ của 6 vào nhiệm vụ mình → đọc được tài liệu
select cfp_probe.see(3, 'C1', 'trước: 3 đọc dataset 9921', $q$select count(*)::text || ' dòng' from cfp_office.datasets where id = 9921$q$);
select cfp_probe.run(3, 'C1', '3 tạo link task:9911 → dataset:9921 (đích 3 không thấy)', $q$insert into cfp_office.links (from_ref, to_ref, relation, created_by) values ('task:9911', 'dataset:9921', 'uses', 3)$q$);
select cfp_probe.see(3, 'C1', 'sau: 3 đọc dataset 9921', $q$select count(*)::text || ' dòng: ' || coalesce(max(title || ' | ' || url), '') from cfp_office.datasets where id = 9921$q$);
select cfp_probe.see(4, 'C1', 'hệ quả: reviewer 4 cũng đọc được 9921', $q$select count(*)::text || ' dòng' from cfp_office.datasets where id = 9921$q$);

-- C1b: người ngoài (6) không thấy nhiệm vụ 9911 nhưng cài tài liệu của mình vào nhiệm vụ đó
select cfp_probe.see(6, 'C1b', '6 thấy nhiệm vụ 9911', $q$select count(*)::text || ' dòng' from cfp_office.tasks where id = 9911$q$);
select cfp_probe.run(6, 'C1b', '6 tạo link task:9911 → dataset:9923 (nguồn 6 không thấy)', $q$insert into cfp_office.links (from_ref, to_ref, relation, created_by) values ('task:9911', 'dataset:9923', 'uses', 6)$q$);
select cfp_probe.see(3, 'C1b', 'hệ quả: người thực thi 3 thấy link + tài liệu do 6 cài', $q$select count(*)::text || ' link; dataset: ' || coalesce((select title from cfp_office.datasets where id = 9923), '∅') from cfp_office.links where from_ref = 'task:9911' and to_ref = 'dataset:9923'$q$);

-- C2: maintainer (2) tạo thẳng nhiệm vụ ACCEPTED, reviewer = người thực thi, rồi Closure không cần Review
select cfp_probe.run(2, 'C2', '2 INSERT nhiệm vụ 9912 status=ACCEPTED, reviewer=assignee=3', $q$insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by) values (9912, 9901, 'C2', '', 'x', 3, 3, 'ACCEPTED', 'probe-C2', 2)$q$);
select cfp_probe.run(2, 'C2', '2 Closure 9912 (ACCEPTED → CLOSED)', $q$update cfp_office.tasks set status = 'CLOSED' where id = 9912$q$);
select cfp_probe.see(2, 'C2', 'hệ quả: trạng thái 9912 • số Review', $q$select status || ' • reviews=' || (select count(*) from cfp_office.reviews where task_id = 9912) from cfp_office.tasks where id = 9912$q$);

-- G3: maintainer giao nhiệm vụ cho người không phải lead của Siêu Bộ Đôi
select cfp_probe.run(2, 'G3', '2 INSERT nhiệm vụ 9913 QUEUED, assignee=6 (lead là 3)', $q$insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by) values (9913, 9901, 'G3', '', 'x', 6, 4, 'QUEUED', 'probe-G3', 2)$q$);
select cfp_probe.run(6, 'G3', 'hệ quả: 6 ACK nhiệm vụ 9913', $q$update cfp_office.tasks set status = 'ACKED' where id = 9913$q$);

-- G4: người thực thi chèn lịch sử giả
select cfp_probe.run(3, 'G4', '3 INSERT task_events giả IN_REVIEW → ACCEPTED cho 9911 (đang IN_PROGRESS)', $q$insert into cfp_office.task_events (task_id, actor_id, from_status, to_status, note) values (9911, 3, 'IN_REVIEW', 'ACCEPTED', 'giả mạo')$q$);
select cfp_probe.see(4, 'G4', 'hệ quả: reviewer 4 đọc lịch sử 9911 • trạng thái thật', $q$select string_agg(from_status || '→' || to_status, ', ') || ' • status thật=' || (select status from cfp_office.tasks where id = 9911) from cfp_office.task_events where task_id = 9911$q$);

-- G5: tự khai review_round khi tạo nhiệm vụ
select cfp_probe.run(2, 'G5', '2 INSERT nhiệm vụ 9914 với review_round=5', $q$insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by, review_round) values (9914, 9901, 'G5', '', 'x', 3, 4, 'QUEUED', 'probe-G5', 2, 5)$q$);
select cfp_probe.see(2, 'G5', 'hệ quả: review_round của 9914', $q$select review_round::text from cfp_office.tasks where id = 9914$q$);

-- Đối chứng hợp lệ: luồng app bình thường không được hỏng nếu siết RLS
select cfp_probe.run(2, 'K1', '2 tạo nhiệm vụ hợp lệ 9915 (QUEUED, lead 3, reviewer 4)', $q$insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by) values (9915, 9901, 'K1', '', 'x', 3, 4, 'QUEUED', 'probe-K1', 2)$q$);
select cfp_probe.run(3, 'K2', '3 gắn tài liệu của chính mình 9922 vào nhiệm vụ mình 9911', $q$insert into cfp_office.links (from_ref, to_ref, relation, created_by) values ('task:9911', 'dataset:9922', 'uses', 3)$q$);
select cfp_probe.run(3, 'K3', '3 bình luận 9911 (to_status=COMMENT, from_status = trạng thái hiện tại)', $q$insert into cfp_office.task_events (task_id, actor_id, from_status, to_status, note) values (9911, 3, 'IN_PROGRESS', 'COMMENT', 'trao đổi')$q$);
select cfp_probe.run(3, 'K4', '3 ACK nhiệm vụ hợp lệ 9915', $q$update cfp_office.tasks set status = 'ACKED' where id = 9915$q$);
select cfp_probe.run(3, 'K5', '3 ghi sự kiện chuyển trạng thái khớp thực tế QUEUED → ACKED cho 9915', $q$insert into cfp_office.task_events (task_id, actor_id, from_status, to_status, note) values (9915, 3, 'QUEUED', 'ACKED', '')$q$);

-- Phản biện độc lập vòng 2 (06/12/2026): NEW-1 … NEW-5
select cfp_probe.run(4, 'N1', 'reviewer 4 dùng relation discussion gắn tài liệu riêng 9924 vào nhiệm vụ 9911', $q$insert into cfp_office.links (from_ref, to_ref, relation, created_by) values ('task:9911', 'dataset:9924', 'discussion', 4)$q$);
select cfp_probe.see(3, 'N1', 'hệ quả: người thực thi 3 đọc tài liệu 9924', $q$select count(*)::text || ' dòng' from cfp_office.datasets where id = 9924$q$);
select cfp_probe.run(3, 'N2', '3 ghi TRÙNG sự kiện QUEUED → ACKED cho 9915 (sau K5)', $q$insert into cfp_office.task_events (task_id, actor_id, from_status, to_status, note) values (9915, 3, 'QUEUED', 'ACKED', 'trùng')$q$);
select cfp_probe.run(3, 'K6', '3 bình luận 9911 kèm at = 2001-01-01 (hợp lệ, thời điểm do DB đặt)', $q$insert into cfp_office.task_events (task_id, actor_id, from_status, to_status, note, at) values (9911, 3, 'IN_PROGRESS', 'COMMENT', 'lùi ngày', '2001-01-01')$q$);
select cfp_probe.see(3, 'N2', 'hệ quả: sự kiện mang ngày 2001', $q$select count(*)::text || ' dòng' from cfp_office.task_events where task_id = 9911 and at < '2002-01-01'$q$);
select cfp_probe.run(2, 'N3', '2 tạo nhiệm vụ giả ngày created_at = 2020-01-01', $q$insert into cfp_office.tasks (id, pair_id, title, description, acceptance, assignee_id, reviewer_id, status, idempotency_key, created_by, created_at) values (9916, 9901, 'N3', '', 'x', 3, 4, 'QUEUED', 'probe-N3', 2, '2020-01-01')$q$);
select cfp_probe.see(6, 'N4', 'người ngoài 6 dò trạng thái 9911 qua event_matches_task', $q$select case when cfp_office.event_matches_task(9911, 'IN_PROGRESS', 'COMMENT') then '1 lộ trạng thái' else '0 không dò được' end$q$);
select cfp_probe.run(3, 'N5', '3 gắn link với ref có số 0 đầu task:09911', $q$insert into cfp_office.links (from_ref, to_ref, relation, created_by) values ('task:09911', 'dataset:9922', 'uses', 3)$q$);
\o
reset role;
\unset QUIET
select n, finding, step, actor, result, evidence from cfp_probe.out order by n;
-- Tiêu chí: mọi bước TẤN CÔNG (C*/G*, run) bị chặn hoặc không tác động hàng nào; mọi hậu quả (see) không lộ dữ liệu;
-- mọi bước HỢP LỆ (K*) thành công đúng 1 hàng.
\pset tuples_only on
\pset format unaligned
select 'RLS003_FINDINGS pass=' || count(*) filter (where ok) || ' fail=' || count(*) filter (where not ok)
from (select case
  when finding like 'K%' then result = 'OK' and evidence = '1 hàng'
  when result = 'BỊ CHẶN' then true
  when result = 'OK' then evidence = '0 hàng'
  when result = 'THẤY' then (step like 'trước:%' or step like '6 thấy%' or evidence ~ '^(0 |∅)') 
  else false end as ok from cfp_probe.out) x;
rollback;
