-- NOT APPROVED FOR EXECUTION.
-- Focused additive compatibility migration for one synthetic sensor-ingestion test.
-- Intended target ONLY: 127.0.0.1:3307/careloop_repair_test.
-- Never apply to the original project database.
--
-- Mandatory external target gate: execute only through the existing fail-closed
-- guarded connection/execution method, which must abort unless the actual server
-- is 127.0.0.1:3307 and the selected database is exactly careloop_repair_test.
-- `USE careloop_repair_test` below selects a schema; it cannot verify host or
-- port. The SELECT of DATABASE() and @@port is informational and does not stop
-- this script. Without the external gate, this migration is not approved to run.
--
-- Mandatory preflight before execution:
--   1. Confirm the external gate above is active; independently verify
--      SELECT DATABASE(), @@port returns careloop_repair_test, 3307 before
--      allowing any migration statement to execute.
--   2. Confirm alert_rules has exactly the existing rule_type members
--      Missed_Doses and No_Data_Hours, has no measurement_type column, and
--      has no equivalent sensor measurement CHECK constraint. Its
--      window_hours definition/default and all existing keys/FKs must match
--      the test-only migrations; this migration does not alter window_hours.
--   3. Confirm devices has device_id VARCHAR(60), patient_id INT,
--      registered_at, last_seen_at, a patient FK, and no conflicting key or
--      column definition. Confirm its device_id character set/collation will
--      match the new sensor_readings.device_id column.
--   4. Confirm sensor_readings and both named triggers below are absent.
--      This file intentionally does not use CREATE ... IF NOT EXISTS for
--      triggers or tables. Stop and reconcile metadata if any object exists.
--   5. Inspect the complete existing flags metadata. Confirm the trigger
--      columns patient_id, rule_id, source_type, source_ref_id, reason,
--      severity, and status exist with compatible types; source_type accepts
--      Sensor; status has a usable default or permits the project's Open
--      default behavior; severity/reason are writable; and flag_id has a
--      known generation/default behavior. Confirm its patient_id FK targets
--      patients.patient_id and its rule_id FK targets alert_rules.rule_id,
--      including the actual delete actions. Confirm any other constraints
--      relevant to omitting status or flag_id. The test stand-in is known to
--      lack AUTO_INCREMENT on flag_id: because the trigger insert omits that
--      column, this test must have no applicable active Reading_Above or
--      Reading_Below rule, so its INSERT ... SELECT produces zero flag rows.
--      If any row could be inserted and flag_id cannot be generated safely,
--      stop; do not alter flags in this migration.
--   6. Inspect the complete existing patients metadata before creating a
--      synthetic patient. Confirm patient_id is an INT primary key compatible
--      in signedness/type with devices.patient_id and flags.patient_id; check
--      all NOT NULL columns, defaults, unique/check constraints, and the exact
--      values needed for a synthetic insert. Confirm devices, flags, and
--      alert_rules patient foreign keys target this primary/unique key with
--      compatible types and expected delete actions. Populate every required
--      no-default field from the actual metadata; do not assume the original
--      project table definition is the test stand-in definition.
--      The complete test-only CREATE definitions for patients and flags are
--      not present in the migration sources, so missing metadata is a stop
--      condition, not permission to guess or alter those tables.
--
-- MySQL DDL implicitly commits. This file is not transactional or repeatable.
-- The account executing CREATE TRIGGER becomes the trigger definer and needs
-- the privileges used by the trigger bodies.
--
-- Cleanup/rollback guidance (manual only; do not run blindly): preserve the
-- agreed no-rule test expectation of zero flags. Capture the exact synthetic
-- reading_id(s) returned by the test before cleanup. If any flag has a
-- source_ref_id matching one of those IDs, establish ownership using the exact
-- captured reading IDs and synthetic fixture IDs; do not delete by source_type
-- or patient_id alone. If ownership is uncertain, stop and report. For records
-- proven to belong to this test, remove dependent escalation/task/event/audit
-- rows first in the order required by their actual FKs, then the exact flag
-- row(s), then the synthetic reading(s). The trigger itself creates no event,
-- audit, task, or escalation rows. Drop these triggers before schema rollback;
-- remove sensor_readings only after the exact synthetic records are reviewed
-- and cleaned. Remove the measurement CHECK/column and restore the prior
-- two-member rule_type enum only after confirming no sensor rule data depends
-- on them. Remove uq_test_device_patient only if this migration added it and
-- no foreign key depends on it. Preserve unrelated and pre-existing data and
-- objects. No rollback statements are included here.

USE careloop_repair_test;

SELECT DATABASE() AS active_database, @@port AS active_port;

-- Preserve both rule_type values established by the test-only migrations and
-- append only the two types referenced by the project sensor trigger.
-- Do not run if preflight finds any additional existing enum members.
ALTER TABLE careloop_repair_test.alert_rules
    MODIFY COLUMN rule_type ENUM(
        'Missed_Doses',
        'No_Data_Hours',
        'Reading_Above',
        'Reading_Below'
    ) NOT NULL,
    ADD COLUMN measurement_type ENUM('Heart_Rate', 'SpO2') DEFAULT NULL,
    ADD CONSTRAINT chk_test_alert_rule_measurement
        CHECK (
            rule_type NOT IN ('Reading_Above', 'Reading_Below')
            OR measurement_type IS NOT NULL
        );

SELECT DATABASE() AS active_database, @@port AS active_port;

-- Add the exact ordered UNIQUE key needed by sensor_readings' composite FK,
-- but only when metadata shows it is absent. An existing equivalent key,
-- regardless of name, is preserved. A conflicting same-name key will fail
-- visibly and requires manual metadata review.
SET @sensor_device_patient_unique_exists := (
    SELECT EXISTS (
        SELECT 1
          FROM (
                SELECT INDEX_NAME
                  FROM INFORMATION_SCHEMA.STATISTICS
                 WHERE TABLE_SCHEMA = 'careloop_repair_test'
                   AND TABLE_NAME = 'devices'
                   AND NON_UNIQUE = 0
                 GROUP BY INDEX_NAME
                HAVING GROUP_CONCAT(
                           COLUMN_NAME ORDER BY SEQ_IN_INDEX SEPARATOR ','
                       ) = 'device_id,patient_id'
                   AND SUM(SUB_PART IS NOT NULL) = 0
          ) AS matching_unique_keys
    )
);

SET @sensor_device_patient_key_ddl := IF(
    @sensor_device_patient_unique_exists = 1,
    'SELECT ''Equivalent device/patient unique key already exists'' AS migration_note',
    'ALTER TABLE careloop_repair_test.devices ADD UNIQUE KEY uq_test_device_patient (device_id, patient_id)'
);

PREPARE sensor_device_patient_key_stmt FROM @sensor_device_patient_key_ddl;
EXECUTE sensor_device_patient_key_stmt;
DEALLOCATE PREPARE sensor_device_patient_key_stmt;

SELECT DATABASE() AS active_database, @@port AS active_port;

-- Project-compatible sensor_readings shape and indexes. The table inherits
-- the test database default character set/collation so device_id matches the
-- existing devices stand-in; preflight must confirm that compatibility.
CREATE TABLE careloop_repair_test.sensor_readings (
    reading_id BIGINT NOT NULL AUTO_INCREMENT,
    patient_id INT NOT NULL,
    device_id VARCHAR(60) NOT NULL,
    measurement_type ENUM('Heart_Rate', 'SpO2') NOT NULL,
    measurement_value DECIMAL(7,2) NOT NULL,
    unit VARCHAR(20) NOT NULL,
    measured_at DATETIME NOT NULL,
    quality_status ENUM(
        'Good', 'Questionable', 'Invalid', 'Simulated'
    ) NOT NULL DEFAULT 'Simulated',
    PRIMARY KEY (reading_id),
    UNIQUE KEY uq_test_device_measure_time
        (device_id, measurement_type, measured_at),
    KEY idx_test_reading_device_patient (device_id, patient_id),
    KEY idx_test_reading_patient_type_time
        (patient_id, measurement_type, measured_at),
    CONSTRAINT fk_test_reading_device_patient
        FOREIGN KEY (device_id, patient_id)
        REFERENCES careloop_repair_test.devices (device_id, patient_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

DELIMITER $$

-- Equivalent to database/schema.sql: set invalid plausibility readings to
-- Invalid; do not reject or otherwise rewrite the inserted reading.
CREATE TRIGGER careloop_repair_test.trg_sensor_plausibility
BEFORE INSERT ON sensor_readings
FOR EACH ROW
BEGIN
    IF (NEW.measurement_type = 'Heart_Rate'
            AND (NEW.measurement_value < 20 OR NEW.measurement_value > 250))
       OR (NEW.measurement_type = 'SpO2'
            AND (NEW.measurement_value < 50 OR NEW.measurement_value > 100)) THEN
        SET NEW.quality_status = 'Invalid';
    END IF;
END$$

-- Equivalent to database/schema.sql: evaluate only active, patient-specific
-- reading rules for Good/Simulated values, suppress on an existing active flag
-- for the rule, then monotonically update the device heartbeat.
CREATE TRIGGER careloop_repair_test.trg_sensor_rules_after_insert
AFTER INSERT ON sensor_readings
FOR EACH ROW
BEGIN
    IF NEW.quality_status IN ('Good', 'Simulated') THEN
        INSERT INTO flags
            (patient_id, rule_id, source_type, source_ref_id, reason, severity)
        SELECT NEW.patient_id,
               r.rule_id,
               'Sensor',
               NEW.reading_id,
               CONCAT(
                   NEW.measurement_type, ' reading ', NEW.measurement_value, ' ', NEW.unit,
                   IF(r.rule_type = 'Reading_Above', ' is above ', ' is below '),
                   'the clinician-approved limit of ', r.threshold_value,
                   IF(NEW.quality_status = 'Simulated', ' (simulated reading)', '')
               ),
               r.severity
          FROM alert_rules AS r
         WHERE r.patient_id = NEW.patient_id
           AND r.is_active = TRUE
           AND r.measurement_type = NEW.measurement_type
           AND ((r.rule_type = 'Reading_Above'
                    AND NEW.measurement_value > r.threshold_value)
             OR (r.rule_type = 'Reading_Below'
                    AND NEW.measurement_value < r.threshold_value))
           AND NOT EXISTS (
                SELECT 1
                  FROM flags AS f
                 WHERE f.rule_id = r.rule_id
                   AND f.status IN ('Open', 'Acknowledged')
           );
    END IF;

    UPDATE devices
       SET last_seen_at = GREATEST(
               COALESCE(last_seen_at, NEW.measured_at), NEW.measured_at
           )
     WHERE device_id = NEW.device_id;
END$$

DELIMITER ;
