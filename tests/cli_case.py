"""CLI 테스트 공통 도구."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from budget_app.cli.parser import main


class CliTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data_dir = self.root / "data"

    def run_cli(self, *argv, inputs=()):
        """(종료 코드, stdout, stderr). 입력이 모자라면 EOF."""
        out, err = io.StringIO(), io.StringIO()
        answers = iter(inputs)

        def fake_input(prompt=""):
            try:
                return next(answers)
            except StopIteration:
                raise EOFError from None

        with redirect_stdout(out), redirect_stderr(err):
            with mock.patch("builtins.input", fake_input):
                try:
                    code = main(["--data-dir", str(self.data_dir), *argv])
                except SystemExit as exit_:
                    code = exit_.code
        return code, out.getvalue(), err.getvalue()

    def add(self, date, amount, category="food", type_="expense", memo="", tags=""):
        inputs = [date, type_, category, str(amount), memo, tags]
        code, out, err = self.run_cli("add", inputs=inputs)
        self.assertEqual(code, 0, err)
        return out.strip().rpartition("=")[2]
