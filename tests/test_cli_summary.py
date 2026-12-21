import unittest

from tests.cli_case import CliTestCase


class BudgetSummaryTest(CliTestCase):
    def summary(self, *argv):
        code, out, err = self.run_cli("summary", "--month", "2024-01", *argv)
        self.assertEqual(code, 0, err)
        return out

    def test_empty_month(self):
        self.add("2023-12-31", 1)
        self.add("2024-02-01", 1)
        self.assertEqual(self.summary(), "2024-01: 데이터 없음\n")

    def test_empty_month_with_budget(self):
        self.run_cli("budget", "set", "--month", "2024-01", "--amount", "900")
        self.assertEqual(
            self.summary(), "2024-01: 데이터 없음\n예산: 900원 (사용률 0.0%)\n"
        )

    def test_totals_top_and_budget(self):
        self.add("2024-01-01", 3000, category="salary", type_="income")
        self.add("2024-01-02", 500, category="rent")
        self.add("2024-01-03", 200, category="food")
        self.add("2024-01-31", 200, category="etc")
        self.add("2024-02-01", 999)
        out = self.summary("--top", "2")
        for text in ("총 수입: 3000원", "총 지출: 900원", "잔액: 2100원"):
            self.assertIn(text, out)
        self.assertIn("지출 TOP 2\n1) rent 500원\n2) etc 200원\n", out)
        self.assertNotIn("예산", out)

        self.run_cli("budget", "set", "--month", "2024-01", "--amount", "900")
        out = self.summary()
        self.assertIn("사용률 100.0%", out)
        self.assertNotIn("경고", out)

        self.run_cli("budget", "set", "--month", "2024-01", "--amount", "600")
        out = self.summary()
        self.assertIn("사용률 150.0%", out)
        self.assertIn("[경고] 예산을 300원 초과", out)

    def test_budget_show_and_errors(self):
        self.assertIn(
            "설정된 예산이 없습니다",
            self.run_cli("budget", "show", "--month", "2024-01")[1],
        )
        self.run_cli("budget", "set", "--month", "2024-01", "--amount", "10")
        self.assertEqual(
            self.run_cli("budget", "show", "--month", "2024-01")[1],
            "2024-01 예산 10원\n",
        )
        for argv in (
            ("budget", "set", "--month", "2024-13", "--amount", "10"),
            ("budget", "set", "--month", "2024-01", "--amount", "0"),
            ("summary", "--month", "2024-01", "--top", "0"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli(*argv)[0], 1)


if __name__ == "__main__":
    unittest.main()
