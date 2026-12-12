-- OracleResilience — CLAIMS table (FK -> POLICIES).
-- Run connected AS THE APPLICATION SCHEMA OWNER, inside the project PDB.
-- Idempotent: skipped if the table already exists; never drops data.

SET SERVEROUTPUT ON

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_tables WHERE table_name = 'CLAIMS';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE q'[
      CREATE TABLE CLAIMS (
        claim_id              NUMBER GENERATED ALWAYS AS IDENTITY (START WITH 1 INCREMENT BY 1),
        claim_number          VARCHAR2(30)  NOT NULL,
        policy_id             NUMBER        NOT NULL,
        claim_date            DATE          NOT NULL,
        incident_description  VARCHAR2(500),
        claim_amount          NUMBER(12,2)  NOT NULL,
        status                VARCHAR2(20)  DEFAULT 'SUBMITTED' NOT NULL,
        created_at            TIMESTAMP(6)  DEFAULT SYSTIMESTAMP NOT NULL,
        updated_at            TIMESTAMP(6),
        CONSTRAINT pk_claims PRIMARY KEY (claim_id)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT uq_claims_number UNIQUE (claim_number)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT fk_claims_policy FOREIGN KEY (policy_id)
          REFERENCES POLICIES (policy_id),
        CONSTRAINT chk_claims_status CHECK (status IN ('SUBMITTED','UNDER_REVIEW','APPROVED','REJECTED','PAID')),
        CONSTRAINT chk_claims_amount CHECK (claim_amount >= 0)
      ) TABLESPACE TBS_INSURANCE_DATA
    ]';
    DBMS_OUTPUT.PUT_LINE('Created table CLAIMS.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Table CLAIMS already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_CLAIMS_POLICY';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_CLAIMS_POLICY ON CLAIMS (policy_id) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_CLAIMS_POLICY.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_CLAIMS_POLICY already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_CLAIMS_STATUS';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_CLAIMS_STATUS ON CLAIMS (status) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_CLAIMS_STATUS.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_CLAIMS_STATUS already exists — skipping.');
  END IF;
END;
/

EXIT;
