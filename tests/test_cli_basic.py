import subprocess
import sys
import unittest
from pathlib import Path

from tests.cli_case import CliTestCase

ROOT = Path(__file__).resolve().parent.parent


class BasicCliTest(CliTestCase):
    def test_add_reprompts_and_lists(self):
        inputs = ["2024-13-40", "2024-01-15", "x", "expense", "없음", "food"]
        inputs += ["-1", "15000", "점심", "meal"]
        code, out, err = self.run_cli("add", inputs=inputs)
        self.assertEqual(code, 0, err)
        self.assertIn("[저장 완료] id=TX-000001", out)
        self.assertEqual(err.count("[오류]"), 4)
        _, out, _ = self.run_cli("list")
        self.assertIn("TX-000001 | 2024-01-15 | expense | food", out)
        self.assertIn("점심 #meal", out)

    def test_list_order_and_limit(self):
        self.add("2024-01-10", 1)
        self.add("2024-01-01", 2)
        _, out, _ = self.run_cli("list", "--limit", "1")
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("2024-01-10", out)

    def test_exit_codes(self):
        self.assertEqual(self.run_cli("list", "--limit", "0")[0], 1)
        self.assertEqual(self.run_cli("nothing")[0], 2)
        self.assertEqual(self.run_cli("add")[0], 130)
        self.assertEqual(self.run_cli("list")[:2], (0, "거래가 없습니다.\n"))

    def test_category(self):
        self.assertEqual(self.run_cli("category", "add", inputs=["식비"])[0], 0)
        self.assertEqual(self.run_cli("category", "add", "--name", "식비")[0], 1)
        self.add("2024-01-01", 1, category="식비")
        code, _, err = self.run_cli("category", "remove", "--name", "식비")
        self.assertEqual(code, 1)
        self.assertIn("1건", err)
        self.assertEqual(self.run_cli("category", "remove", "--name", "etc")[0], 0)
        self.assertNotIn("etc", self.run_cli("category", "list")[1])

    def test_last_category_cannot_be_removed(self):
        for name in ("food", "transport", "rent", "salary"):
            self.assertEqual(self.run_cli("category", "remove", "--name", name)[0], 0)
        code, _, err = self.run_cli("category", "remove", "--name", "etc")
        self.assertEqual(code, 1)
        self.assertIn("마지막 카테고리", err)
        self.assertEqual(self.run_cli("category", "list")[1], "- etc\n")

    def test_dash_value_with_equals(self):
        self.add("2024-01-01", 1)
        code, _, err = self.run_cli("update", "--id", "TX-000001", "--memo=-할인")
        self.assertEqual(code, 0, err)
        self.assertIn("-할인", self.run_cli("list")[1])

    def test_log_has_no_memo(self):
        self.add("2024-01-01", 1, memo="비밀메모")
        log = (self.data_dir / "app.log").read_text(encoding="utf-8")
        self.assertIn("add result=ok", log)
        self.assertNotIn("비밀메모", log)

    def test_corrupt_file_is_reported(self):
        self.add("2024-01-01", 1)
        path = self.data_dir / "transactions.jsonl"
        path.write_text("{broken\n", encoding="utf-8")
        code, _, err = self.run_cli("list")
        self.assertEqual(code, 1)
        self.assertIn("손상", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken\n")

    def test_data_dir_is_a_file(self):
        self.data_dir.write_text("")
        code, _, err = self.run_cli("list")
        self.assertEqual(code, 1)
        self.assertIn("[힌트]", err)

    def test_data_dir_after_command(self):
        other = self.root / "other"
        self.run_cli("list", "--data-dir", str(other))
        self.assertTrue((other / "transactions.jsonl").exists())

    def test_broken_pipe_in_real_process(self):
        for day in range(1, 4):
            self.add(f"2024-01-0{day}", 1, memo="x" * 100_000)
        command = [sys.executable, "-m", "budget_app", "list"]
        command += ["--data-dir", str(self.data_dir)]
        process = subprocess.Popen(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        process.stdout.read(10)
        process.stdout.close()
        err = process.stderr.read()
        process.stderr.close()
        self.assertEqual(process.wait(), 0, err)
        self.assertEqual(err, b"")

    def test_every_help(self):
        commands = [(), ("add",), ("list",), ("search",), ("update",), ("delete",)]
        commands += [("summary",), ("budget",), ("budget", "set"), ("budget", "show")]
        commands += [("export",), ("import",), ("backup",), ("category",)]
        commands += [("category", name) for name in ("add", "list", "remove")]
        for argv in commands:
            with self.subTest(argv=argv):
                code, out, _ = self.run_cli(*argv, "--help")
                self.assertEqual(code, 0)
                self.assertIn("--data-dir", out)


if __name__ == "__main__":
    unittest.main()
