-- OracleResilience — CLIENTS table.
-- Run connected AS THE APPLICATION SCHEMA OWNER (never SYS/SYSDBA), inside
-- the project PDB. Idempotent: skipped if the table already exists; never
-- drops existing data.

SET SERVEROUTPUT ON

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_tables WHERE table_name = 'CLIENTS';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE q'[
      CREATE TABLE CLIENTS (
        client_id           NUMBER GENERATED ALWAYS AS IDENTITY (START WITH 1 INCREMENT BY 1),
        client_code         VARCHAR2(20)  NOT NULL,
        full_name           VARCHAR2(120) NOT NULL,
        date_of_birth       DATE          NOT NULL,
        national_id_masked  VARCHAR2(20)  NOT NULL,
        email               VARCHAR2(120),
        phone               VARCHAR2(30),
        address             VARCHAR2(200),
        city                VARCHAR2(80),
        country             VARCHAR2(80)  DEFAULT 'Morocco' NOT NULL,
        created_at          TIMESTAMP(6)  DEFAULT SYSTIMESTAMP NOT NULL,
        CONSTRAINT pk_clients PRIMARY KEY (client_id)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT uq_clients_code UNIQUE (client_code)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT chk_clients_dob CHECK (date_of_birth <= SYSDATE)
      ) TABLESPACE TBS_INSURANCE_DATA
    ]';
    DBMS_OUTPUT.PUT_LINE('Created table CLIENTS.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Table CLIENTS already exists — skipping.');
  END IF;
END;
/

-- Supporting index for lookups by city (reporting / segmentation queries).
DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_CLIENTS_CITY';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_CLIENTS_CITY ON CLIENTS (city) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_CLIENTS_CITY.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_CLIENTS_CITY already exists — skipping.');
  END IF;
END;
/

EXIT;
