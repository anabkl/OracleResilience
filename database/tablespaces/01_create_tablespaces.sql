-- OracleResilience — dedicated tablespaces for the insurance schema.
-- Run as SYSDBA, inside the project PDB (ALTER SESSION SET CONTAINER).
-- Idempotent: skips creation if the tablespace already exists; never drops.
--
-- Sizing is deliberately small (lab-scale, autoextend capped) given the
-- ~20 GB free-disk budget documented in docs/architecture/environment.md.
--
-- Datafile paths are hardcoded to match the existing reused instance's own
-- naming convention (/opt/oracle/oradata/FREE/FREEPDB1/...) — see ADR-0003.
-- This project intentionally reuses the user's existing oracle-free
-- container/PDB rather than a fresh one, so there is exactly one real
-- target and no need to parametrize the path.

ALTER SESSION SET CONTAINER = &1;

SET SERVEROUTPUT ON

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM dba_tablespaces WHERE tablespace_name = 'TBS_INSURANCE_DATA';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE q'[
      CREATE TABLESPACE TBS_INSURANCE_DATA
      DATAFILE '/opt/oracle/oradata/FREE/FREEPDB1/tbs_insurance_data01.dbf' SIZE 200M
      AUTOEXTEND ON NEXT 50M MAXSIZE 2G
      SEGMENT SPACE MANAGEMENT AUTO
    ]';
    DBMS_OUTPUT.PUT_LINE('Created tablespace TBS_INSURANCE_DATA.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('TBS_INSURANCE_DATA already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM dba_tablespaces WHERE tablespace_name = 'TBS_INSURANCE_IDX';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE q'[
      CREATE TABLESPACE TBS_INSURANCE_IDX
      DATAFILE '/opt/oracle/oradata/FREE/FREEPDB1/tbs_insurance_idx01.dbf' SIZE 100M
      AUTOEXTEND ON NEXT 25M MAXSIZE 1G
      SEGMENT SPACE MANAGEMENT AUTO
    ]';
    DBMS_OUTPUT.PUT_LINE('Created tablespace TBS_INSURANCE_IDX.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('TBS_INSURANCE_IDX already exists — skipping.');
  END IF;
END;
/

EXIT;
