import unittest
import zipfile
from datetime import datetime

from budget_app.services.backup import DATA_FILES, create_backup
from tests.cli_case import CliTestCase


class BackupTest(CliTestCase):
    def test_backup_keeps_previous_ones(self):
        self.add("2024-01-01", 1)
        now = datetime(2024, 1, 2, 3, 4, 5)
        first = create_backup(self.data_dir, now)
        second = create_backup(self.data_dir, now)
        self.assertEqual(first.name, "backup-20240102-030405.zip")
        self.assertEqual(second.name, "backup-20240102-030405-2.zip")
        with zipfile.ZipFile(first) as archive:
            self.assertEqual(sorted(archive.namelist()), sorted(DATA_FILES))
            for name in DATA_FILES:
                self.assertEqual(
                    archive.read(name), (self.data_dir / name).read_bytes()
                )

    def test_command(self):
        code, out, err = self.run_cli("backup")
        self.assertEqual(code, 0, err)
        self.assertIn("[백업 완료]", out)


if __name__ == "__main__":
    unittest.main()
