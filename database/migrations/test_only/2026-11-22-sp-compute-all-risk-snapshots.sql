-- Focused migration for the disposable careloop_repair_test database only.
-- Verify DATABASE() = 'careloop_repair_test' and @@port = 3307 before applying.
-- This is intentionally a placeholder: composite risk calculation remains
-- unimplemented because the formula and patient eligibility policy are undocumented.
-- It does not reuse the separate clinician-entered LACE score.

USE careloop_repair_test;

SELECT DATABASE() AS active_database, @@port AS active_port;

DELIMITER $$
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
