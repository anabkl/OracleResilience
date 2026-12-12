-- OracleResilience — grants EXECUTE on DBMS_FLASHBACK's SCN function to the
-- app schema owner. Not present by default (confirmed: no PUBLIC or
-- INSURANCE_APP grant exists on a stock oracle-free instance) and needed
-- so the synthetic data/transaction generator can stamp every row it
-- inserts with the exact SCN at insertion time, from inside the app's own
-- session — no SYSDBA or V$ access required for this.
--
-- Idempotent: ignores ORA-01927 ("GRANT option not granted") style
-- re-grant noise by simply re-issuing the grant, which Oracle accepts
-- harmlessly if already in place.
--
-- Usage: docker exec -i oracle-free sqlplus -s / as sysdba "@/dev/stdin" FREEPDB1 insurance_app
--        < database/users/03_grant_flashback_scn.sql

WHENEVER SQLERROR EXIT SQL.SQLCODE
SET SERVEROUTPUT ON

ALTER SESSION SET CONTAINER = &1;

GRANT EXECUTE ON SYS.DBMS_FLASHBACK TO &2;

EXIT;
