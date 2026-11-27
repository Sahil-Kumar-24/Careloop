-- Test-only migration for the disposable careloop_repair_test database.
-- This file creates one procedure and contains no destructive statements.
USE careloop_repair_test;

DELIMITER $$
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
DELIMITER ;
