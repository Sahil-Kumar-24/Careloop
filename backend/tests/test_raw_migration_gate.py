import unittest

from scripts.apply_careloop_raw_sensor_migration import (
    _has_create_privilege,
    approved_create_statement,
)


class RawMigrationGateTests(unittest.TestCase):
    def test_migration_runner_accepts_only_the_additive_raw_table_statement(self):
        statement = approved_create_statement()
        self.assertTrue(statement.startswith("CREATE TABLE IF NOT EXISTS `raw_sensor_readings` ("))
        self.assertIn("FOREIGN KEY (`device_id`,`patient_id`)", statement)
        self.assertIn("REFERENCES `devices` (`device_id`,`patient_id`)", statement)
        self.assertNotRegex(statement, r"^\s*(DROP|ALTER|TRUNCATE|INSERT|UPDATE|DELETE|REPLACE|CALL)\b")

    def test_create_grant_check_accepts_test_schema_or_global_create_only(self):
        class Cursor:
            def __init__(self, grant):
                self.grant = grant

            def execute(self, statement):
                self.statement = statement

            def fetchall(self):
                return [{"grant": self.grant}]

        self.assertTrue(
            _has_create_privilege(Cursor("GRANT CREATE ON `careloop_repair_test`.* TO `tester`@`localhost`"))
        )
        self.assertTrue(_has_create_privilege(Cursor("GRANT ALL PRIVILEGES ON *.* TO `tester`@`localhost`")))
        self.assertFalse(
            _has_create_privilege(Cursor("GRANT CREATE USER ON *.* TO `tester`@`localhost`"))
        )
        self.assertFalse(_has_create_privilege(Cursor("GRANT CREATE ON `careloop`.* TO `tester`@`localhost`")))


if __name__ == "__main__":
    unittest.main()
