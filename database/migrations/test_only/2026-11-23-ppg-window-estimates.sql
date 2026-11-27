-- TEST-ONLY additive migration for compact MAX30102 PPG windows.
--
-- Intended target: careloop_repair_test on 127.0.0.1:3307, using the
-- existing dedicated test instance and guarded connection path. `USE` checks
-- only the selected schema; SQL cannot prove the connected host, port, or
-- data directory. Execution requires the existing external fail-closed
-- CareLoop test launcher/guard and a live identity preflight that confirms
-- 127.0.0.1:3307, careloop_repair_test, and the dedicated test data directory.
-- Never apply to MySQL80 or the protected `careloop` database.
--
-- One-time preflight: verify raw_sensor_readings exists as InnoDB, has its
-- existing project columns, primary key, unique (device_id, measured_at_utc)
-- key, and devices composite foreign key. Verify every column below is absent.
-- If any addition is already present or differs, stop and compare metadata;
-- this migration intentionally does not replace or rebuild existing objects.
-- It requires MySQL 8.0.12+ instant ADD COLUMN support; ALGORITHM=INSTANT
-- explicitly refuses a table-copy fallback if the table is not eligible.
-- It stores a 26-point real waveform preview per 100-sample algorithm window,
-- limiting storage growth while retaining enough points for a demo graph.
-- Existing raw readings remain unchanged and new columns default to NULL.

USE `careloop_repair_test`;

ALTER TABLE `raw_sensor_readings`
  ADD COLUMN `ppg_sample_rate_hz` smallint unsigned DEFAULT NULL,
  ADD COLUMN `ppg_sample_count` smallint unsigned DEFAULT NULL,
  ADD COLUMN `ppg_waveform_json` json DEFAULT NULL,
  ADD COLUMN `ppg_algorithm_id` varchar(64) DEFAULT NULL,
  ADD COLUMN `experimental_pulse_bpm` smallint unsigned DEFAULT NULL,
  ADD COLUMN `experimental_spo2_percent` tinyint unsigned DEFAULT NULL,
  ADD COLUMN `ppg_quality_status` enum(
    'No_Contact',
    'Motion_Affected',
    'Poor_Signal',
    'Partial_Estimate',
    'Estimate_Available'
  ) DEFAULT NULL,
  ADD COLUMN `motion_range_x_raw` smallint unsigned DEFAULT NULL,
  ADD COLUMN `motion_range_y_raw` smallint unsigned DEFAULT NULL,
  ADD COLUMN `motion_range_z_raw` smallint unsigned DEFAULT NULL,
  ALGORITHM=INSTANT;

-- Rollback guidance (manual, not automatic): dropping these columns destroys
-- all waveform and estimate data recorded after this migration. Before any
-- rollback, verify the same guarded target, make a protected backup, and prove
-- the new columns contain no needed data. Do not delete rows or drop columns
-- if ownership or data retention requirements are uncertain.
