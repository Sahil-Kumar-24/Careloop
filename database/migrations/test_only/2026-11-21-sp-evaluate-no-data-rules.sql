-- Focused test-only migration for careloop_repair_test.
-- The procedure reads devices.last_seen_at / registered_at; sensor_readings is not required.
-- flags.flag_id in this partial test schema has no AUTO_INCREMENT, so the routine assigns
-- a test flag ID while active no-data rule rows are locked.
USE careloop_repair_test;

SELECT DATABASE() AS active_database, @@port AS active_port;
ALTER TABLE careloop_repair_test.alert_rules
    MODIFY COLUMN rule_type ENUM('Missed_Doses', 'No_Data_Hours') NOT NULL,
    MODIFY COLUMN window_hours SMALLINT DEFAULT NULL;

SELECT DATABASE() AS active_database, @@port AS active_port;
CREATE TABLE IF NOT EXISTS careloop_repair_test.devices (
    device_id VARCHAR(60) NOT NULL,
    patient_id INT NOT NULL,
    registered_at DATETIME DEFAULT NULL,
    last_seen_at DATETIME DEFAULT NULL,
    PRIMARY KEY (device_id),
    KEY idx_test_device_patient (patient_id),
    CONSTRAINT fk_test_device_patient
        FOREIGN KEY (patient_id) REFERENCES careloop_repair_test.patients (patient_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

SELECT DATABASE() AS active_database, @@port AS active_port;
DELIMITER $$
CREATE DEFINER = `careloop_api`@`127.0.0.1` PROCEDURE careloop_repair_test.sp_evaluate_no_data_rules(
    IN p_now DATETIME
)
MODIFIES SQL DATA
proc: BEGIN
    DECLARE v_done BOOLEAN DEFAULT FALSE;
    DECLARE v_rule_id INT;
    DECLARE v_patient_id INT;
    DECLARE v_threshold DECIMAL(7,2);
    DECLARE v_severity VARCHAR(20);
    DECLARE v_device_count BIGINT UNSIGNED;
    DECLARE v_freshness DATETIME;
    DECLARE v_cutoff DATETIME;
    DECLARE v_existing_count BIGINT UNSIGNED;
    DECLARE v_flag_id BIGINT;

    DECLARE rules_cursor CURSOR FOR
        SELECT rule_id, patient_id, threshold_value, severity
          FROM careloop_repair_test.alert_rules
         WHERE rule_type = 'No_Data_Hours'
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
         INTO v_rule_id, v_patient_id, v_threshold, v_severity;

        IF v_done THEN
            LEAVE rules_loop;
        END IF;

        SELECT COUNT(*), MAX(COALESCE(d.last_seen_at, d.registered_at))
          INTO v_device_count, v_freshness
          FROM careloop_repair_test.devices AS d
         WHERE d.patient_id = v_patient_id;

        IF v_device_count > 0 AND v_freshness IS NOT NULL THEN
            SET v_cutoff = DATE_SUB(p_now, INTERVAL v_threshold HOUR);

            IF v_freshness <= v_cutoff THEN
                SELECT COUNT(*)
                  INTO v_existing_count
                  FROM careloop_repair_test.flags AS f
                 WHERE f.patient_id = v_patient_id
                   AND f.rule_id = v_rule_id
                   AND f.status IN ('Open', 'Acknowledged');

                IF v_existing_count = 0 THEN
                    SELECT COALESCE(MAX(flag_id), 0) + 1
                      INTO v_flag_id
                      FROM careloop_repair_test.flags;

                    INSERT INTO careloop_repair_test.flags
                        (flag_id, patient_id, rule_id, source_type,
                         source_ref_id, reason, severity)
                    VALUES
                        (v_flag_id, v_patient_id, v_rule_id, 'Device', NULL,
                         CONCAT('No device data received for at least ',
                                v_threshold, ' hours.'),
                         v_severity);
                END IF;
            END IF;
        END IF;
    END LOOP;
    CLOSE rules_cursor;
END$$
DELIMITER ;