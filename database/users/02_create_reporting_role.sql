-- OracleResilience — read-only reporting role over the insurance schema.
-- Separate from the backup (SYSBACKUP) and monitoring (SELECT_CATALOG_ROLE)
-- accounts: this role is for future read-only reporting access to BUSINESS
-- DATA specifically, not Oracle dictionary/performance views.
--
-- MUST run after database/ddl/*.sql (tables must exist first).
-- Usage: sqlplus / as sysdba @02_create_reporting_role.sql <PDB_NAME> <APP_SCHEMA>

ALTER SESSION SET CONTAINER = &1;
DEFINE app_schema = &2

SET SERVEROUTPUT ON

BEGIN
  EXECUTE IMMEDIATE 'CREATE ROLE INSURANCE_READONLY';
  DBMS_OUTPUT.PUT_LINE('Created role INSURANCE_READONLY.');
EXCEPTION
  WHEN OTHERS THEN
    IF SQLCODE = -1921 THEN -- ORA-01921: role name conflicts with another user or role name
      DBMS_OUTPUT.PUT_LINE('Role INSURANCE_READONLY already exists — skipping.');
    ELSE
      RAISE;
    END IF;
END;
/

GRANT SELECT ON &app_schema..CLIENTS            TO INSURANCE_READONLY;
GRANT SELECT ON &app_schema..POLICIES           TO INSURANCE_READONLY;
GRANT SELECT ON &app_schema..CLAIMS             TO INSURANCE_READONLY;
GRANT SELECT ON &app_schema..PAYMENTS           TO INSURANCE_READONLY;
GRANT SELECT ON &app_schema..TRANSACTION_AUDIT  TO INSURANCE_READONLY;

EXIT;
