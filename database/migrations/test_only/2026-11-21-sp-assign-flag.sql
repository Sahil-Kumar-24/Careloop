-- Test-only migration for the disposable careloop_repair_test database.
-- Adds the owner column required by the endpoint, then creates sp_assign_flag.
-- No DROP, reset, or project-data statements are included.
USE careloop_repair_test;

SELECT DATABASE() AS active_database;

ALTER TABLE careloop_repair_test.flags
    ADD COLUMN owner_staff_id INT DEFAULT NULL,
    ADD KEY idx_repair_flag_owner (owner_staff_id),
    ADD CONSTRAINT fk_repair_flag_owner
        FOREIGN KEY (owner_staff_id) REFERENCES careloop_repair_test.care_staff (staff_id);

SELECT DATABASE() AS active_database;

DELIMITER $$
CREATE DEFINER = `careloop_api`@`127.0.0.1` PROCEDURE careloop_repair_test.sp_assign_flag(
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
DELIMITER ;
