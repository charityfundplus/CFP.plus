-- Lô 26 (6789) = bản 4 của 6788 (6788-lo-co-chu-ky-20261223-b4/sql/40-so-lo-ky.sql), chỉ thêm loai 'quyet_dinh' (tài liệu ký cfp-quyet-dinh/1 của bảng vận hành).
-- 6788 • ĐỀ XUẤT migration sổ lô có chữ ký (bản 4: giờ chèn nhật ký lệnh khóa do CSDL ghi, từ chối lệnh hết hạn lúc chèn). CHƯA áp vào CSDL thật. Chạy bằng owner, chỉ sau khi Human Governance duyệt.
-- Chỉ tạo mới (IF NOT EXISTS), không xóa, không sửa bảng có sẵn của Lô 15. Role vận hành: cfpq_sbt_app (NOLOGIN tới khi anh bật).
-- Nhật ký lệnh khóa, sổ lô, kết quả lô: chỉ ghi thêm (trigger chặn UPDATE, DELETE, TRUNCATE với mọi role trừ khi owner tắt trigger).
-- Số cuối của khóa: chỉ tăng (trigger), role vận hành chỉ UPDATE cột so_cuoi.
BEGIN;
CREATE TABLE IF NOT EXISTS cfpq_sbt.hg_lo_da_nhan (
  lo_id TEXT PRIMARY KEY, loai TEXT NOT NULL CHECK (loai IN ('lo','lenh_khoa','quyet_dinh')), khoa TEXT NOT NULL,
  so_thu_tu INTEGER NOT NULL CHECK (so_thu_tu >= 1), sha256 TEXT NOT NULL, ts DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS cfpq_sbt.hg_lo_ket_qua (
  id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY, lo_id TEXT NOT NULL REFERENCES cfpq_sbt.hg_lo_da_nhan(lo_id),
  ket_qua TEXT NOT NULL, grant_ids TEXT NOT NULL, ts DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS cfpq_sbt.hg_khoa_so_cuoi (khoa TEXT PRIMARY KEY, so_cuoi INTEGER NOT NULL CHECK (so_cuoi >= 0));
CREATE TABLE IF NOT EXISTS cfpq_sbt.hg_lenh_khoa_log (
  id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY, lo_id TEXT NOT NULL UNIQUE, khoa_ky TEXT NOT NULL,
  so_thu_tu INTEGER NOT NULL, lenh_b64 TEXT NOT NULL, chu_ky TEXT NOT NULL, sha256 TEXT NOT NULL,
  ts DOUBLE PRECISION NOT NULL DEFAULT extract(epoch from clock_timestamp()));

CREATE OR REPLACE FUNCTION cfpq_sbt.hg_chi_ghi_them() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'cfpq: bang % chi duoc ghi them (khong sua, khong xoa)', TG_TABLE_NAME; END $$;
CREATE OR REPLACE FUNCTION cfpq_sbt.hg_lenh_gio_chen() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v JSONB; bay_gio DOUBLE PRECISION := extract(epoch from clock_timestamp());
BEGIN
  NEW.ts := bay_gio;                                   -- giờ chèn luôn là giờ máy chủ CSDL, đè mọi giá trị gửi lên
  BEGIN
    v := convert_from(decode(NEW.lenh_b64, 'base64'), 'UTF8')::jsonb;
  EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'cfpq: lenh khoa khong doc duoc';
  END;
  IF jsonb_typeof(v->'ky_luc') <> 'number' OR jsonb_typeof(v->'hieu_luc_den') <> 'number' THEN
    RAISE EXCEPTION 'cfpq: lenh khoa thieu ky_luc hoac hieu_luc_den'; END IF;
  IF (v->>'hieu_luc_den')::double precision < bay_gio THEN RAISE EXCEPTION 'cfpq: lenh khoa da het han'; END IF;
  IF (v->>'ky_luc')::double precision > bay_gio + 300 THEN RAISE EXCEPTION 'cfpq: lenh khoa ky cho tuong lai'; END IF;
  RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION cfpq_sbt.hg_so_chi_tang() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.khoa <> OLD.khoa OR NEW.so_cuoi < OLD.so_cuoi THEN
    RAISE EXCEPTION 'cfpq: so_cuoi chi duoc tang (khoa %)', OLD.khoa; END IF;
  RETURN NEW;
END $$;
DO $$ DECLARE t TEXT; BEGIN
  FOREACH t IN ARRAY ARRAY['hg_lo_da_nhan','hg_lo_ket_qua','hg_lenh_khoa_log'] LOOP
    EXECUTE format('DROP TRIGGER IF EXISTS hg_chi_ghi_them_u ON cfpq_sbt.%I', t);
    EXECUTE format('CREATE TRIGGER hg_chi_ghi_them_u BEFORE UPDATE OR DELETE ON cfpq_sbt.%I FOR EACH ROW EXECUTE FUNCTION cfpq_sbt.hg_chi_ghi_them()', t);
    EXECUTE format('DROP TRIGGER IF EXISTS hg_chi_ghi_them_t ON cfpq_sbt.%I', t);
    EXECUTE format('CREATE TRIGGER hg_chi_ghi_them_t BEFORE TRUNCATE ON cfpq_sbt.%I FOR EACH STATEMENT EXECUTE FUNCTION cfpq_sbt.hg_chi_ghi_them()', t);
  END LOOP;
  EXECUTE 'DROP TRIGGER IF EXISTS hg_lenh_gio_chen ON cfpq_sbt.hg_lenh_khoa_log';
  EXECUTE 'CREATE TRIGGER hg_lenh_gio_chen BEFORE INSERT ON cfpq_sbt.hg_lenh_khoa_log FOR EACH ROW EXECUTE FUNCTION cfpq_sbt.hg_lenh_gio_chen()';
  EXECUTE 'DROP TRIGGER IF EXISTS hg_so_chi_tang ON cfpq_sbt.hg_khoa_so_cuoi';
  EXECUTE 'CREATE TRIGGER hg_so_chi_tang BEFORE UPDATE ON cfpq_sbt.hg_khoa_so_cuoi FOR EACH ROW EXECUTE FUNCTION cfpq_sbt.hg_so_chi_tang()';
  EXECUTE 'DROP TRIGGER IF EXISTS hg_so_khong_xoa ON cfpq_sbt.hg_khoa_so_cuoi';
  EXECUTE 'CREATE TRIGGER hg_so_khong_xoa BEFORE DELETE ON cfpq_sbt.hg_khoa_so_cuoi FOR EACH ROW EXECUTE FUNCTION cfpq_sbt.hg_chi_ghi_them()';
END $$;

DO $$ DECLARE t TEXT; BEGIN
  FOREACH t IN ARRAY ARRAY['hg_lo_da_nhan','hg_lo_ket_qua','hg_lenh_khoa_log','hg_khoa_so_cuoi'] LOOP
    EXECUTE format('REVOKE ALL ON cfpq_sbt.%I FROM PUBLIC', t);
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN EXECUTE format('REVOKE ALL ON cfpq_sbt.%I FROM anon', t); END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN EXECUTE format('REVOKE ALL ON cfpq_sbt.%I FROM authenticated', t); END IF;
    EXECUTE format('ALTER TABLE cfpq_sbt.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE cfpq_sbt.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS cfpq_sbt_lo_ky_runtime ON cfpq_sbt.%I', t);
    EXECUTE format('CREATE POLICY cfpq_sbt_lo_ky_runtime ON cfpq_sbt.%I TO cfpq_sbt_app USING (true) WITH CHECK (true)', t);
  END LOOP;
END $$;
GRANT SELECT, INSERT ON cfpq_sbt.hg_lo_da_nhan, cfpq_sbt.hg_lo_ket_qua TO cfpq_sbt_app;
GRANT SELECT ON cfpq_sbt.hg_lenh_khoa_log TO cfpq_sbt_app;
GRANT INSERT (lo_id, khoa_ky, so_thu_tu, lenh_b64, chu_ky, sha256) ON cfpq_sbt.hg_lenh_khoa_log TO cfpq_sbt_app;   -- không có cột ts
GRANT SELECT, INSERT ON cfpq_sbt.hg_khoa_so_cuoi TO cfpq_sbt_app;
GRANT UPDATE (so_cuoi) ON cfpq_sbt.hg_khoa_so_cuoi TO cfpq_sbt_app;
COMMIT;
