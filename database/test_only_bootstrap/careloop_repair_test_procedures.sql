-- TEST-ONLY procedure installer for a fresh database built from the full schema copy.
-- Contains only eight procedure definitions from the repaired partial-schema migrations.
-- Partial-schema CREATE TABLE/ALTER TABLE changes and sensor compatibility DDL are omitted.
-- The full base schema already supplies those tables, fields, sensor readings, and triggers.
-- Do not also execute the original per-procedure migrations on this full-schema path.
-- Explicit source DEFINERs are normalized to CURRENT_USER; import as the isolated test owner.
-- External gate must verify 127.0.0.1:3307 and the dedicated datadir; USE cannot verify host/port.
-- First install only: preflight that these procedure names are absent. Not executed.
USE careloop_repair_test;
DELIMITER $$

-- Procedure body sourced from 2026-11-21-sp-acknowledge-flag.sql.
CREATE PROCEDURE sp_acknowledge_flag(
    IN p_flag_id BIGINT,
    IN p_staff_id INT,
    IN p_note VARCHAR(500),
    IN p_create_task BOOLEAN
)
MODIFIES SQL DATA
proc: BEGIN
    DECLARE v_found BOOLEAN DEFAULT TRUE;
    DECLARE v_status VARCHAR(20);
    DECLARE v_patient_id INT;
    DECLARE v_severity VARCHAR(20);
    DECLARE v_reason VARCHAR(255);
    DECLARE v_followup_id BIGINT DEFAULT NULL;
    DECLARE v_now DATETIME;

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_found = FALSE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
    SET v_now = NOW();

    SELECT status, patient_id, severity, reason
      INTO v_status, v_patient_id, v_severity, v_reason
      FROM flags
     WHERE flag_id = p_flag_id
     FOR UPDATE;

    IF NOT v_found THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag not found';
    END IF;

    IF v_status <> 'Open' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag is not in Open status';
    END IF;

    UPDATE flags
       SET status = 'Acknowledged',
           acknowledged_by_staff_id = p_staff_id,
           acknowledged_at = v_now
     WHERE flag_id = p_flag_id
       AND status = 'Open';

    UPDATE escalations
       SET delivery_status = 'Acknowledged',
           responded_at = v_now
     WHERE flag_id = p_flag_id
       AND delivery_status IN ('Queued', 'Sent');

    INSERT INTO flag_events (flag_id, event_type, staff_id, note, created_at)
    VALUES (p_flag_id, 'Acknowledged', p_staff_id, NULLIF(TRIM(p_note), ''), v_now);

    IF p_create_task THEN
        INSERT INTO follow_up_tasks
            (patient_id, flag_id, assigned_staff_id, reason, priority, status, due_at, created_at)
        VALUES
            (v_patient_id, p_flag_id, p_staff_id,
             LEFT(CONCAT('Follow-up for acknowledged flag #', p_flag_id, ': ', v_reason), 255),
             CASE v_severity
                 WHEN 'Urgent_Review' THEN 'Urgent_Review'
                 WHEN 'Review_Soon' THEN 'Review_Soon'
                 ELSE 'Routine'
             END,
             'Pending', DATE_ADD(v_now, INTERVAL 4 HOUR), v_now);
        SET v_followup_id = LAST_INSERT_ID();
    END IF;

    INSERT INTO audit_log
        (actor_type, actor_id, action, entity_type, entity_id, details, created_at)
    VALUES
        ('Staff', CAST(p_staff_id AS CHAR), 'FLAG_ACKNOWLEDGED', 'flag', p_flag_id,
         JSON_OBJECT('patient_id', v_patient_id,
                     'note', NULLIF(TRIM(p_note), ''),
                     'create_task', p_create_task,
                     'followup_id', v_followup_id),
         v_now);

    COMMIT;
END$$

-- Procedure body sourced from 2026-11-21-sp-assign-flag.sql.
CREATE DEFINER = CURRENT_USER PROCEDURE careloop_repair_test.sp_assign_flag(
    IN p_flag_id BIGINT,
    IN p_assigning_staff_id INT,
    IN p_target_staff_id INT,
    IN p_note VARCHAR(500)
)
MODIFIES SQL DATA
proc: BEGIN
    DECLARE v_not_found BOOLEAN DEFAULT FALSE;
    DECLARE v_patient_id INT;
    DECLARE v_status VARCHAR(20);
    DECLARE v_old_owner_staff_id INT DEFAULT NULL;
    DECLARE v_first_staff_id INT;
    DECLARE v_second_staff_id INT;
    DECLARE v_locked_staff_id INT;
    DECLARE v_note VARCHAR(500);
    DECLARE v_now DATETIME;

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_not_found = TRUE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    IF p_flag_id IS NULL OR p_flag_id <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag id is required';
    END IF;

    IF p_assigning_staff_id IS NULL OR p_assigning_staff_id <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Assigning staff id is required';
    END IF;

    IF p_target_staff_id IS NULL OR p_target_staff_id <= 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Target staff id is required';
    END IF;

    SET v_now = NOW();
    SET v_note = NULLIF(TRIM(COALESCE(p_note, '')), '');

    SELECT patient_id, status, owner_staff_id
      INTO v_patient_id, v_status, v_old_owner_staff_id
      FROM careloop_repair_test.flags
     WHERE flag_id = p_flag_id
     FOR UPDATE;

    IF v_not_found THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag not found';
    END IF;

    IF v_status NOT IN ('Open', 'Acknowledged') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag is already closed';
    END IF;

    -- Lock the assigning and target staff rows in a stable order.
    SET v_first_staff_id = LEAST(p_assigning_staff_id, p_target_staff_id);
    SET v_second_staff_id = GREATEST(p_assigning_staff_id, p_target_staff_id);
    SET v_not_found = FALSE;

    SELECT staff_id
      INTO v_locked_staff_id
      FROM careloop_repair_test.care_staff
     WHERE staff_id = v_first_staff_id
     FOR UPDATE;

    IF v_not_found THEN
        IF p_assigning_staff_id = v_first_staff_id THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Assigning staff member not found';
        ELSE
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Target staff member not found';
        END IF;
    END IF;

    IF v_second_staff_id <> v_first_staff_id THEN
        SET v_not_found = FALSE;
        SELECT staff_id
          INTO v_locked_staff_id
          FROM careloop_repair_test.care_staff
         WHERE staff_id = v_second_staff_id
         FOR UPDATE;

        IF v_not_found THEN
            IF p_assigning_staff_id = v_second_staff_id THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Assigning staff member not found';
            ELSE
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Target staff member not found';
            END IF;
        END IF;
    END IF;

    -- Repeating the current assignment is a successful no-op and creates no duplicate history.
    IF v_old_owner_staff_id = p_target_staff_id THEN
        COMMIT;
        LEAVE proc;
    END IF;

    UPDATE careloop_repair_test.flags
       SET owner_staff_id = p_target_staff_id
     WHERE flag_id = p_flag_id
       AND status IN ('Open', 'Acknowledged');

    INSERT INTO careloop_repair_test.flag_events
        (flag_id, event_type, staff_id, note, created_at)
    VALUES
        (p_flag_id, 'Assigned', p_assigning_staff_id, v_note, v_now);

    INSERT INTO careloop_repair_test.audit_log
        (actor_type, actor_id, action, entity_type, entity_id, details, created_at)
    VALUES
        ('Staff', CAST(p_assigning_staff_id AS CHAR), 'FLAG_ASSIGNED', 'flag', p_flag_id,
         JSON_OBJECT('patient_id', v_patient_id,
                     'previous_owner_staff_id', v_old_owner_staff_id,
                     'target_staff_id', p_target_staff_id,
                     'note', v_note,
                     'reassigned', IF(v_old_owner_staff_id IS NULL, FALSE, TRUE)),
         v_now);

    COMMIT;
END$$

-- Procedure body sourced from 2026-11-21-sp-evaluate-missed-dose-rules.sql.
CREATE DEFINER = CURRENT_USER PROCEDURE careloop_repair_test.sp_evaluate_missed_dose_rules(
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

-- Procedure body sourced from 2026-11-21-sp-evaluate-no-data-rules.sql.
CREATE DEFINER = CURRENT_USER PROCEDURE careloop_repair_test.sp_evaluate_no_data_rules(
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

-- Procedure body sourced from 2026-11-21-sp-evaluate-symptom-report.sql.
CREATE DEFINER = CURRENT_USER PROCEDURE careloop_repair_test.sp_evaluate_symptom_report(
    IN p_symptom_report_id BIGINT
)
READS SQL DATA
proc: BEGIN
    DECLARE v_report_exists BOOLEAN DEFAULT FALSE;

    IF p_symptom_report_id IS NULL OR p_symptom_report_id <= 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid symptom_report_id';
    END IF;

    SELECT EXISTS (
        SELECT 1
          FROM careloop_repair_test.symptom_reports
         WHERE symptom_report_id = p_symptom_report_id
    )
      INTO v_report_exists;

    IF NOT v_report_exists THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Symptom report not found';
    END IF;
END$$

-- Procedure body sourced from 2026-11-21-sp-mark-overdue-doses-missed.sql.
CREATE DEFINER = CURRENT_USER PROCEDURE careloop_repair_test.sp_mark_overdue_doses_missed(
    IN p_now DATETIME,
    IN p_grace_minutes INT
)
MODIFIES SQL DATA
proc: BEGIN
    DECLARE v_cutoff DATETIME;

    IF p_now IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'p_now is required';
    END IF;

    IF p_grace_minutes IS NULL OR p_grace_minutes < 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'p_grace_minutes must be zero or greater';
    END IF;

    SET v_cutoff = DATE_SUB(p_now, INTERVAL p_grace_minutes MINUTE);

    UPDATE careloop_repair_test.medication_logs
       SET status = 'Missed'
     WHERE status = 'Unconfirmed'
       AND scheduled_for <= v_cutoff;
END$$

-- Procedure body sourced from 2026-11-21-sp-resolve-flag.sql.
CREATE PROCEDURE sp_resolve_flag(
    IN p_flag_id BIGINT,
    IN p_staff_id INT,
    IN p_resolution_code VARCHAR(64),
    IN p_resolution_note VARCHAR(500),
    IN p_dismiss BOOLEAN
)
MODIFIES SQL DATA
proc: BEGIN
    DECLARE v_not_found BOOLEAN DEFAULT FALSE;
    DECLARE v_status VARCHAR(20);
    DECLARE v_severity VARCHAR(20);
    DECLARE v_patient_id INT;
    DECLARE v_staff_role VARCHAR(20);
    DECLARE v_now DATETIME;
    DECLARE v_action VARCHAR(32);
    DECLARE v_event VARCHAR(20);
    DECLARE v_final_status VARCHAR(20);

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_not_found = TRUE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
    SET v_now = NOW();

    SELECT status, severity, patient_id
      INTO v_status, v_severity, v_patient_id
      FROM flags
     WHERE flag_id = p_flag_id
     FOR UPDATE;

    IF v_not_found THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag not found';
    END IF;

    IF v_status NOT IN ('Open', 'Acknowledged') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Flag is already closed';
    END IF;

    IF p_dismiss IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Dismiss parameter is required';
    END IF;

    IF p_resolution_code IS NULL OR p_resolution_code NOT IN (
        'No_Action_Needed',
        'Patient_Contacted',
        'Appointment_Arranged',
        'Referred_To_Emergency',
        'Device_Or_Data_Issue',
        'Duplicate',
        'False_Alarm',
        'AUTO_CLOSED_DATA_RESUMED'
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Invalid resolution code';
    END IF;

    SET v_not_found = FALSE;
    SELECT staff_role
      INTO v_staff_role
      FROM care_staff
     WHERE staff_id = p_staff_id
     FOR UPDATE;

    IF v_not_found THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Staff member not found';
    END IF;

    IF v_severity = 'Urgent_Review' AND v_staff_role <> 'Doctor' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Nurse cannot resolve urgent or immediate flags. Please escalate to doctor.';
    END IF;

    IF v_severity = 'Urgent_Review' AND CHAR_LENGTH(TRIM(COALESCE(p_resolution_note, ''))) < 5 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'A clinical note of at least 5 characters is required to resolve an urgent/immediate flag.';
    END IF;

    SET v_final_status = IF(p_dismiss, 'Dismissed', 'Resolved');
    SET v_event = IF(p_dismiss, 'Dismissed', 'Resolved');
    SET v_action = IF(p_dismiss, 'FLAG_DISMISSED', 'FLAG_RESOLVED');

    UPDATE flags
       SET status = v_final_status,
           resolved_at = v_now,
           resolved_by_staff_id = p_staff_id,
           resolution_code = p_resolution_code,
           resolution_note = NULLIF(TRIM(p_resolution_note), '')
     WHERE flag_id = p_flag_id
       AND status IN ('Open', 'Acknowledged');

    INSERT INTO flag_events (flag_id, event_type, staff_id, note, created_at)
    VALUES (p_flag_id, v_event, p_staff_id, NULLIF(TRIM(p_resolution_note), ''), v_now);

    INSERT INTO audit_log
        (actor_type, actor_id, action, entity_type, entity_id, details, created_at)
    VALUES
        ('Staff', CAST(p_staff_id AS CHAR), v_action, 'flag', p_flag_id,
         JSON_OBJECT('patient_id', v_patient_id,
                     'resolution_code', p_resolution_code,
                     'resolution_note', NULLIF(TRIM(p_resolution_note), ''),
                     'dismissed', p_dismiss),
         v_now);

    COMMIT;
END$$

-- Procedure body sourced from 2026-11-22-sp-compute-all-risk-snapshots.sql.
CREATE PROCEDURE careloop_repair_test.sp_compute_all_risk_snapshots(
    IN p_now DATETIME
)
CONTAINS SQL
COMMENT 'Placeholder only; composite risk formula and eligibility policy are undocumented.'
BEGIN
    IF p_now IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'p_now must not be NULL';
    END IF;

    -- Deliberate no-op: do not calculate a score or write business data.
END$$

DELIMITER ;
