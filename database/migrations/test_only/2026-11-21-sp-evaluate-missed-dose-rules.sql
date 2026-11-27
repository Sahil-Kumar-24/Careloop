-- Focused test-only migration for careloop_repair_test.
-- Minimal stand-ins are used because this disposable DB lacks medication rule tables.
-- The flags stand-in has a dependent flag_events FK and no AUTO_INCREMENT on flag_id;
-- the procedure allocates a test flag ID while serializing evaluations on rule rows.
USE careloop_repair_test;

SELECT DATABASE() AS active_database, @@port AS active_port;
CREATE TABLE IF NOT EXISTS careloop_repair_test.prescriptions (
    prescription_id INT NOT NULL AUTO_INCREMENT,
    patient_id INT NOT NULL,
    active_status TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (prescription_id),
    KEY idx_test_prescription_patient_active (patient_id, active_status),
    CONSTRAINT fk_test_prescription_patient
        FOREIGN KEY (patient_id) REFERENCES careloop_repair_test.patients (patient_id)
) ENGINE=InnoDB;

SELECT DATABASE() AS active_database, @@port AS active_port;
CREATE TABLE IF NOT EXISTS careloop_repair_test.alert_rules (
    rule_id INT NOT NULL AUTO_INCREMENT,
    patient_id INT NOT NULL,
    rule_type ENUM('Missed_Doses') NOT NULL,
    threshold_value DECIMAL(7,2) NOT NULL,
    window_hours SMALLINT NOT NULL,
    severity ENUM('Review_Soon', 'Urgent_Review') NOT NULL,
    approved_by_staff_id INT NOT NULL,
    approved_at DATETIME NOT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (rule_id),
    KEY idx_test_alert_rule_patient (patient_id),
    KEY idx_test_alert_rule_active (rule_type, is_active, rule_id),
    CONSTRAINT fk_test_alert_rule_patient
        FOREIGN KEY (patient_id) REFERENCES careloop_repair_test.patients (patient_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_test_alert_rule_staff
        FOREIGN KEY (approved_by_staff_id) REFERENCES careloop_repair_test.care_staff (staff_id)
) ENGINE=InnoDB;

SELECT DATABASE() AS active_database, @@port AS active_port;
ALTER TABLE careloop_repair_test.flags
    ADD COLUMN rule_id INT DEFAULT NULL AFTER patient_id,
    ADD COLUMN source_ref_id BIGINT DEFAULT NULL AFTER source_type,
    ADD KEY idx_test_flag_patient_rule_status (patient_id, rule_id, status),
    ADD CONSTRAINT fk_test_flag_rule
        FOREIGN KEY (rule_id) REFERENCES careloop_repair_test.alert_rules (rule_id)
        ON DELETE SET NULL;

SELECT DATABASE() AS active_database, @@port AS active_port;
DELIMITER $$
CREATE DEFINER = `careloop_api`@`127.0.0.1` PROCEDURE careloop_repair_test.sp_evaluate_missed_dose_rules(
    IN p_now DATETIME
)
MODIFIES SQL DATA
proc: BEGIN
    DECLARE v_done BOOLEAN DEFAULT FALSE;
    DECLARE v_rule_id INT;
    DECLARE v_patient_id INT;
    DECLARE v_threshold DECIMAL(7,2);
    DECLARE v_window_hours SMALLINT;
    DECLARE v_severity VARCHAR(20);
    DECLARE v_missed_count BIGINT UNSIGNED;
    DECLARE v_existing_count BIGINT UNSIGNED;
    DECLARE v_flag_id BIGINT;

    DECLARE rules_cursor CURSOR FOR
        SELECT rule_id, patient_id, threshold_value, window_hours, severity
          FROM careloop_repair_test.alert_rules
         WHERE rule_type = 'Missed_Doses'
           AND is_active = 1
         ORDER BY rule_id
         FOR UPDATE;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = TRUE;

    IF p_now IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'p_now is required';
    END IF;

    OPEN rules_cursor;
    rules_loop: LOOP
        FETCH rules_cursor
         INTO v_rule_id, v_patient_id, v_threshold, v_window_hours, v_severity;

        IF v_done THEN
            LEAVE rules_loop;
        END IF;

        SELECT COUNT(*)
          INTO v_missed_count
          FROM careloop_repair_test.medication_logs AS ml
          JOIN careloop_repair_test.prescriptions AS pr
            ON pr.prescription_id = ml.prescription_id
         WHERE pr.patient_id = v_patient_id
           AND pr.active_status = 1
           AND ml.status = 'Missed'
           AND ml.scheduled_for >= DATE_SUB(p_now, INTERVAL v_window_hours HOUR)
           AND ml.scheduled_for <= p_now;

        SELECT COUNT(*)
          INTO v_existing_count
          FROM careloop_repair_test.flags AS f
         WHERE f.patient_id = v_patient_id
           AND f.rule_id = v_rule_id
           AND f.status IN ('Open', 'Acknowledged');

        IF v_missed_count >= v_threshold AND v_existing_count = 0 THEN
            SELECT COALESCE(MAX(flag_id), 0) + 1
              INTO v_flag_id
              FROM careloop_repair_test.flags;

            INSERT INTO careloop_repair_test.flags
                (flag_id, patient_id, rule_id, source_type, source_ref_id, reason, severity)
            VALUES
                (v_flag_id, v_patient_id, v_rule_id, 'Medication', NULL,
                 CONCAT('Missed dose threshold reached: ', v_missed_count,
                        ' missed dose(s) within ', v_window_hours, ' hours.'),
                 v_severity);
        END IF;
    END LOOP;
    CLOSE rules_cursor;
END$$
DELIMITER ;