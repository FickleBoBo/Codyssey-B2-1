import unittest

from tests.cli_case import CliTestCase


class SearchUpdateDeleteTest(CliTestCase):
    def setUp(self):
        super().setUp()
        self.add("2024-01-05", 100, memo="Lunch 김밥", tags="meal,work")
        self.add("2024-02-01", 200, category="transport", memo="택시")
        self.add("2024-03-01", 300, category="salary", type_="income")

    def found(self, *argv):
        code, out, err = self.run_cli("search", *argv)
        self.assertEqual(code, 0, err)
        return [line.split(" | ")[0] for line in out.splitlines() if "TX-" in line]

    def test_filters(self):
        self.assertEqual(self.found(), ["TX-000003", "TX-000002", "TX-000001"])
        self.assertEqual(
            self.found("--from", "2024-01-05", "--to", "2024-02-01"),
            ["TX-000002", "TX-000001"],
        )
        self.assertEqual(self.found("--type", "income"), ["TX-000003"])
        self.assertEqual(self.found("--category", "transport"), ["TX-000002"])
        self.assertEqual(self.found("--q", "lunch"), ["TX-000001"])
        self.assertEqual(
            self.found("--tag", "work", "--type", "expense"), ["TX-000001"]
        )
        self.assertEqual(self.found("--tag", "wor"), [])
        self.assertIn("검색 결과가 없습니다", self.run_cli("search", "--q", "zz")[1])

    def test_bad_filters(self):
        for argv in (
            ("--from", "2024-02-01", "--to", "2024-01-01"),
            ("--category", "nope"),
            ("--type", "x"),
            ("--from", "2024"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli("search", *argv)[0], 1)

    def test_update_moves_and_clears(self):
        code, _, err = self.run_cli(
            "update", "--id", "TX-000001", "--date", "2024-04-01", "--memo", ""
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.found()[0], "TX-000001")
        self.assertEqual(self.found("--q", "lunch"), [])
        self.assertEqual(self.found("--tag", "meal"), ["TX-000001"])
        self.run_cli("update", "--id", "tx-000001", "--tags", "")
        self.assertEqual(self.found("--tag", "meal"), [])

    def test_update_and_delete_errors(self):
        for argv in (
            ("update", "--id", "TX-000009", "--amount", "1"),
            ("update", "--id", "TX-000001"),
            ("update", "--id", "TX-000001", "--category", "nope"),
            ("update", "--id", "TX-000001", "--amount", "-5"),
            ("delete", "--id", "TX-000009"),
        ):
            with self.subTest(argv=argv):
                code, _, err = self.run_cli(*argv)
                self.assertEqual(code, 1, err)

    def test_delete(self):
        self.assertEqual(self.run_cli("delete", "--id", "TX-000002")[0], 0)
        self.assertEqual(self.found(), ["TX-000003", "TX-000001"])
        self.assertEqual(self.add("2024-05-01", 1), "TX-000004")


if __name__ == "__main__":
    unittest.main()
