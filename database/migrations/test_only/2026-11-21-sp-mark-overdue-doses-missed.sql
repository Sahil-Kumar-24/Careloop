-- Test-only migration for the disposable careloop_repair_test database.
-- medication_logs is a stand-in because the test database has no medication schema;
-- prescriptions and its foreign key are intentionally not recreated.
USE careloop_repair_test;

SELECT DATABASE() AS active_database;

CREATE TABLE IF NOT EXISTS careloop_repair_test.medication_logs (
    medication_log_id BIGINT NOT NULL AUTO_INCREMENT,
    prescription_id INT NOT NULL,
    scheduled_for DATETIME NOT NULL,
    status ENUM('Taken_Confirmed', 'Missed', 'Skipped', 'Unconfirmed') NOT NULL DEFAULT 'Unconfirmed',
    reminder_sent_at DATETIME DEFAULT NULL,
    recorded_at DATETIME DEFAULT NULL,
    recorded_by ENUM('Patient', 'Caregiver', 'System') DEFAULT NULL,
    patient_note VARCHAR(255) DEFAULT NULL,
    PRIMARY KEY (medication_log_id),
    UNIQUE KEY uq_test_rx_schedule (prescription_id, scheduled_for),
    KEY idx_test_medlog_status_time (status, scheduled_for),
    CONSTRAINT chk_test_confirmed_has_time
        CHECK (status NOT IN ('Taken_Confirmed', 'Skipped') OR recorded_at IS NOT NULL)
) ENGINE=InnoDB;

SELECT DATABASE() AS active_database;

DELIMITER $$
CREATE DEFINER = `careloop_api`@`127.0.0.1` PROCEDURE careloop_repair_test.sp_mark_overdue_doses_missed(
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
DELIMITER ;
