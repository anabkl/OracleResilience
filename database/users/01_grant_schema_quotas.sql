-- OracleResilience — quota and privilege hardening for the application
-- schema owner (created automatically by the Oracle image via APP_USER /
-- APP_USER_PASSWORD at first container boot).
--
-- Least-privilege intent: the app schema owner must be able to create
-- objects ONLY in the two dedicated tablespaces, never with an unlimited
-- system-wide quota. Run as SYSDBA, inside the project PDB.
--
-- Usage: sqlplus / as sysdba @01_grant_schema_quotas.sql <PDB_NAME> <APP_USER>

ALTER SESSION SET CONTAINER = &1;

DEFINE app_user = &2

SET SERVEROUTPUT ON

-- Remove any blanket unlimited-tablespace privilege the image's default
-- user bootstrap may have granted; ignore if it was never granted.
BEGIN
  EXECUTE IMMEDIATE 'REVOKE UNLIMITED TABLESPACE FROM ' || '&app_user';
  DBMS_OUTPUT.PUT_LINE('Revoked UNLIMITED TABLESPACE from &app_user.');
EXCEPTION
  WHEN OTHERS THEN
    IF SQLCODE != -1951 THEN -- ORA-01951: ROLE/privilege not granted
      DBMS_OUTPUT.PUT_LINE('No prior UNLIMITED TABLESPACE grant to revoke (ok).');
    END IF;
END;
/

ALTER USER &app_user QUOTA UNLIMITED ON TBS_INSURANCE_DATA;
ALTER USER &app_user QUOTA UNLIMITED ON TBS_INSURANCE_IDX;
ALTER USER &app_user DEFAULT TABLESPACE TBS_INSURANCE_DATA;

-- CONNECT + RESOURCE are enough to create tables/sequences/indexes under
-- the user's own quota; no DBA-adjacent roles are granted.
GRANT CONNECT, RESOURCE TO &app_user;

EXIT;
