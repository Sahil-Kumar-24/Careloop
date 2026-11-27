import unittest

from scripts.least_privilege_careloop_test_app import (
    EXPECTED_PRIVILEGES,
    TARGET_DB,
    _is_desired,
    _is_exact_test_scope,
    account_literal,
    grant_info,
)


class TestApplicationGrantTests(unittest.TestCase):
    def test_mysql_account_identity_is_safely_quoted(self):
        self.assertEqual(account_literal("careloop_api@localhost"), "'careloop_api'@'localhost'")
        with self.assertRaises(RuntimeError):
            account_literal("user'; DROP DATABASE careloop@localhost")

    def test_only_test_schema_grants_are_accepted(self):
        grants = grant_info(
            [
                "GRANT USAGE ON *.* TO 'careloop_api'@'localhost'",
                "GRANT ALL PRIVILEGES ON `careloop_repair_test`.* TO 'careloop_api'@'localhost'",
            ]
        )
        self.assertTrue(_is_exact_test_scope(grants))
        self.assertFalse(
            _is_exact_test_scope(
                grants + [({"SELECT"}, "careloop.*")]
            )
        )

    def test_exact_minimum_dml_and_procedure_grants_are_recognized(self):
        privileges = ", ".join(sorted(EXPECTED_PRIVILEGES))
        grants = grant_info(
            [f"GRANT {privileges} ON `{TARGET_DB}`.* TO 'careloop_api'@'localhost'"]
        )
        self.assertTrue(_is_desired(grants))
        self.assertTrue(_is_exact_test_scope(grants))
        self.assertFalse(_is_desired(grants + [({"CREATE"}, f"{TARGET_DB}.*")]))


if __name__ == "__main__":
    unittest.main()
