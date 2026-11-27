-- Test-only migration for the disposable careloop_repair_test database.
-- The minimal symptom_reports stand-in is created only when the test database lacks it.
-- The procedure validates one report ID and performs no business writes.
USE careloop_repair_test;

SELECT DATABASE() AS active_database;

CREATE TABLE IF NOT EXISTS careloop_repair_test.symptom_reports (
    symptom_report_id BIGINT NOT NULL AUTO_INCREMENT,
    PRIMARY KEY (symptom_report_id)
) ENGINE=InnoDB;

SELECT DATABASE() AS active_database;

DELIMITER $$
CREATE DEFINER = `careloop_api`@`127.0.0.1` PROCEDURE careloop_repair_test.sp_evaluate_symptom_report(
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
DELIMITER ;
