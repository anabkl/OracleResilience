-- OracleResilience — PAYMENTS table (FK -> POLICIES and/or CLAIMS,
-- depending on payment_type). payment_reference is the business-level
-- unique marker used together with TRANSACTION_AUDIT to verify recovery
-- completeness and measure data loss.
-- Run connected AS THE APPLICATION SCHEMA OWNER, inside the project PDB.
-- Idempotent: skipped if the table already exists; never drops data.

SET SERVEROUTPUT ON

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_tables WHERE table_name = 'PAYMENTS';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE q'[
      CREATE TABLE PAYMENTS (
        payment_id          NUMBER GENERATED ALWAYS AS IDENTITY (START WITH 1 INCREMENT BY 1),
        payment_reference   VARCHAR2(40)  NOT NULL,
        payment_type        VARCHAR2(20)  NOT NULL,
        policy_id           NUMBER,
        claim_id            NUMBER,
        amount              NUMBER(12,2)  NOT NULL,
        payment_date        TIMESTAMP(6)  DEFAULT SYSTIMESTAMP NOT NULL,
        payment_method      VARCHAR2(30)  NOT NULL,
        created_at          TIMESTAMP(6)  DEFAULT SYSTIMESTAMP NOT NULL,
        CONSTRAINT pk_payments PRIMARY KEY (payment_id)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT uq_payments_reference UNIQUE (payment_reference)
          USING INDEX TABLESPACE TBS_INSURANCE_IDX,
        CONSTRAINT fk_payments_policy FOREIGN KEY (policy_id)
          REFERENCES POLICIES (policy_id),
        CONSTRAINT fk_payments_claim FOREIGN KEY (claim_id)
          REFERENCES CLAIMS (claim_id),
        CONSTRAINT chk_payments_type CHECK (payment_type IN ('PREMIUM','CLAIM_SETTLEMENT')),
        CONSTRAINT chk_payments_amount CHECK (amount > 0),
        CONSTRAINT chk_payments_method CHECK (payment_method IN ('BANK_TRANSFER','CARD','CHECK','CASH')),
        CONSTRAINT chk_payments_link CHECK (
          (payment_type = 'PREMIUM'          AND policy_id IS NOT NULL AND claim_id IS NULL) OR
          (payment_type = 'CLAIM_SETTLEMENT' AND claim_id  IS NOT NULL AND policy_id IS NULL)
        )
      ) TABLESPACE TBS_INSURANCE_DATA
    ]';
    DBMS_OUTPUT.PUT_LINE('Created table PAYMENTS.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Table PAYMENTS already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_PAYMENTS_POLICY';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_PAYMENTS_POLICY ON PAYMENTS (policy_id) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_PAYMENTS_POLICY.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_PAYMENTS_POLICY already exists — skipping.');
  END IF;
END;
/

DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_PAYMENTS_CLAIM';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_PAYMENTS_CLAIM ON PAYMENTS (claim_id) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_PAYMENTS_CLAIM.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_PAYMENTS_CLAIM already exists — skipping.');
  END IF;
END;
/

-- Critical for RPO measurement: fast range scans by payment_date to find
-- "latest payment before/after a given recovery point".
DECLARE
  v_count NUMBER;
BEGIN
  SELECT COUNT(*) INTO v_count FROM user_indexes WHERE index_name = 'IX_PAYMENTS_DATE';
  IF v_count = 0 THEN
    EXECUTE IMMEDIATE 'CREATE INDEX IX_PAYMENTS_DATE ON PAYMENTS (payment_date) TABLESPACE TBS_INSURANCE_IDX';
    DBMS_OUTPUT.PUT_LINE('Created index IX_PAYMENTS_DATE.');
  ELSE
    DBMS_OUTPUT.PUT_LINE('Index IX_PAYMENTS_DATE already exists — skipping.');
  END IF;
END;
/

EXIT;
