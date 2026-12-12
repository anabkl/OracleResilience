-- OracleResilience — POLICIES table (FK -> CLIENTS).
-- Run connected AS THE APPLICATION SCHEMA OWNER, inside the project PDB.
-- Idempotent: skipped if the table already exists; never drops data.

SET SERVEROUTPUT ON

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_tables WHERE table_name = 'POLICIES';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE q'[
      CREATE TABLE POLICIES (
        policy_id        NUMBER GENERATED ALWAYS AS IDENTITY (START WITH 1 INCREMENT BY 1),
        policy_number    VARCHAR2(30)  NOT NULL,
        client_id        NUMBER        NOT NULL,
        policy_type      VARCHAR2(40)  NOT NULL,
        start_date       DATE          NOT NULL,
        end_date         DATE          NOT NULL,
        premium_amount   NUMBER(12,2)  NOT NULL,
        status           VARCHAR2(20)  DEFAULT 'ACTIVE' NOT NULL,
        created_at       TIMESTAMP(6)  DEFAULT SYSTIMESTAMP NOT NULL,
        CONSTRAINT pk_policies PRIMARY KEY (policy_id)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT uq_policies_number UNIQUE (policy_number)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT fk_policies_client FOREIGN KEY (client_id)
          REFERENCES CLIENTS (client_id),
        CONSTRAINT chk_policies_type CHECK (policy_type IN ('AUTO','HOME','HEALTH','LIFE','TRAVEL')),
        CONSTRAINT chk_policies_status CHECK (status IN ('ACTIVE','CANCELLED','EXPIRED','SUSPENDED')),
        CONSTRAINT chk_policies_premium CHECK (premium_amount > 0),
        CONSTRAINT chk_policies_dates CHECK (end_date > start_date)
      ) TABLESPACE TBS_INSURANCE_DATA
    ]';
    DBMS_OUTPUT.PUT_LINE('Created table POLICIES.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Table POLICIES already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_POLICIES_CLIENT';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_POLICIES_CLIENT ON POLICIES (client_id) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_POLICIES_CLIENT.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_POLICIES_CLIENT already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_POLICIES_STATUS';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_POLICIES_STATUS ON POLICIES (status) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_POLICIES_STATUS.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_POLICIES_STATUS already exists — skipping.');
  END IF;
END;
/

EXIT;
