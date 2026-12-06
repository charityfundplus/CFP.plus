-- CFP+ • 003 • Khôi phục: bỏ RLS theo người dùng, trả về đúng policy của 002_office.sql.
-- Không xoá dữ liệu nghiệp vụ (chỉ bỏ cột dẫn xuất review_round của 003b). Idempotent.
begin;
drop trigger if exists enforce_task_transition on cfp_office.tasks;
drop function if exists cfp_office.enforce_task_transition();
drop trigger if exists stamp_review_round on cfp_office.reviews;
drop trigger if exists stamp_event_seq on cfp_office.task_events;
drop function if exists cfp_office.stamp_event_seq();
drop trigger if exists stamp_now on cfp_office.task_events;
drop trigger if exists stamp_now on cfp_office.evidence;
drop trigger if exists stamp_now on cfp_office.reviews;
drop trigger if exists stamp_now on cfp_office.audit_log;
drop function if exists cfp_office.stamp_now();
drop function if exists cfp_office.stamp_review_round();
revoke update (status, updated_at) on cfp_office.tasks from office_app;
grant update on cfp_office.tasks to office_app;
do $$ declare t text; begin
  foreach t in array array['offices','office_maintainers','brand_items','enterprises','research_topics',
                           'datasets','super_pairs','tasks','task_events','evidence','reviews','links','audit_log'] loop
    execute format('drop policy if exists rls_select on cfp_office.%I', t);
    execute format('drop policy if exists rls_insert on cfp_office.%I', t);
    execute format('drop policy if exists rls_update on cfp_office.%I', t);
    execute format('drop policy if exists office_app_all on cfp_office.%I', t);
    execute format('create policy office_app_all on cfp_office.%I for all to office_app using (true) with check (true)', t);
  end loop;
end $$;
-- Cột dẫn xuất của 003b/003c: bỏ SAU policy (policy tasks tham chiếu cột). Review, Evidence, nhật ký giữ nguyên.
alter table cfp_office.reviews drop column if exists review_round;
alter table cfp_office.tasks drop column if exists review_round;
alter table cfp_office.tasks drop column if exists last_from_status;
alter table cfp_office.tasks drop column if exists transition_seq;
drop index if exists cfp_office.task_events_one_per_transition;
alter table cfp_office.task_events drop column if exists transition_seq;
drop function if exists cfp_office.event_matches_task(integer, varchar, varchar);
drop function if exists cfp_office.can_review(integer);
drop function if exists cfp_office.pair_lead(integer);
drop function if exists cfp_office.can_link_from(varchar, varchar);
drop function if exists cfp_office.can_link_from(varchar, varchar, varchar);
drop function if exists cfp_office.in_progress_count();
drop function if exists cfp_office.ref_visible(varchar);
drop function if exists cfp_office.can_see_dataset_row(integer, varchar, integer);
drop function if exists cfp_office.can_see_task(integer);
drop function if exists cfp_office.can_see_task_row(integer, integer, integer, integer);
drop function if exists cfp_office.is_maintainer(varchar);
drop function if exists cfp_office.is_governance();
drop function if exists cfp_office.actor();
commit;
