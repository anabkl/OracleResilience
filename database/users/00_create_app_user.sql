-- OracleResilience — creates the insurance application schema owner.
--
-- This is a LOCAL user (scoped to the project PDB only, not a common user),
-- created explicitly here because OracleResilience reuses a pre-existing
-- Oracle container (the user's own `oracle-free` coursework instance)
-- rather than a fresh one — so the image's own APP_USER/APP_USER_PASSWORD
-- first-boot auto-creation mechanism never runs. See ADR-0003.
--
-- Run as SYSDBA, inside the project PDB. Idempotent: skipped if the user
-- already exists; never drops or alters an existing account's data.
--
-- Usage: sqlplus / as sysdba @00_create_app_user.sql <PDB_NAME> <APP_USER> <APP_PASSWORD>

ALTER SESSION SET CONTAINER = &1;
DEFINE app_user = &2
DEFINE app_password = &3

SET SERVEROUTPUT ON

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM dba_users WHERE username = UPPER('&app_user');
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE USER &app_user IDENTIFIED BY "&app_password"';
    DBMS_OUTPUT.PUT_LINE('Created user &app_user.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('User &app_user already exists — leaving it untouched.');
  END IF;
END;
/

EXIT;
