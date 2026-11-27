-- TEST-ONLY additive migration for raw ESP32 sensor telemetry.
--
-- Intended target: careloop_repair_test on 127.0.0.1:3307 only.
-- `USE` verifies only the schema name. Before execution, an external fail-closed
-- launcher must verify the connected server is bound to 127.0.0.1:3307, uses
-- the dedicated CareLoopMySQLTest data directory, and selected this database.
-- This migration is safe to review but must not be run against MySQL80/careloop.
--
-- Prerequisites: MySQL 8.0.16+, InnoDB `devices` with unique
-- (device_id, patient_id), matching signed patient_id and utf8mb4-compatible
-- device_id columns. Confirm raw_sensor_readings does not already exist or
-- compare its complete metadata before proceeding.

USE `careloop_repair_test`;

CREATE TABLE IF NOT EXISTS `raw_sensor_readings` (
  `raw_reading_id` bigint unsigned NOT NULL AUTO_INCREMENT,
  `patient_id` int NOT NULL,
  `device_id` varchar(60) NOT NULL,
  `measured_at_utc` datetime(3) NOT NULL,
  `received_at_utc` datetime(3) NOT NULL,
  `ir_count` bigint unsigned NOT NULL,
  `red_count` bigint unsigned NOT NULL,
  `accel_x_raw` smallint NOT NULL,
  `accel_y_raw` smallint NOT NULL,
  `accel_z_raw` smallint NOT NULL,
  PRIMARY KEY (`raw_reading_id`),
  UNIQUE KEY `uq_raw_device_measured` (`device_id`,`measured_at_utc`),
  KEY `idx_raw_patient_time` (`patient_id`,`measured_at_utc`),
  CONSTRAINT `fk_raw_device_patient` FOREIGN KEY (`device_id`,`patient_id`)
    REFERENCES `devices` (`device_id`,`patient_id`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

