-- Test-only migration for the disposable careloop_repair_test database.
-- Adds the resolution fields missing from the minimal acknowledge test table,
-- then creates the resolve/dismiss procedure. No destructive statements.
USE careloop_repair_test;

ALTER TABLE flags
    ADD COLUMN resolved_at DATETIME NULL,
    ADD COLUMN resolved_by_staff_id INT NULL,
    ADD COLUMN resolution_code ENUM(
        'No_Action_Needed',
        'Patient_Contacted',
        'Appointment_Arranged',
        'Referred_To_Emergency',
        'Device_Or_Data_Issue',
        'Duplicate',
        'False_Alarm',
        'AUTO_CLOSED_DATA_RESUMED'
    ) NULL,
    ADD COLUMN resolution_note VARCHAR(500) NULL,
    ADD KEY idx_repair_flag_resolver (resolved_by_staff_id),
    ADD CONSTRAINT fk_repair_flag_resolver
        FOREIGN KEY (resolved_by_staff_id) REFERENCES care_staff (staff_id);

DELIMITER $$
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
DELIMITER ;
