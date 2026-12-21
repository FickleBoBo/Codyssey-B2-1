import csv
import unittest

from tests.cli_case import CliTestCase

HEADER = "date,type,category,amount,memo,tags\n"


class CsvTest(CliTestCase):
    def import_text(self, content, encoding="utf-8"):
        source = self.root / "in.csv"
        source.write_text(content, encoding=encoding, newline="")
        return self.run_cli("import", "--from", str(source))

    def export(self, *argv, name="out.csv"):
        out = self.root / name
        code, message, err = self.run_cli("export", "--out", str(out), *argv)
        self.assertEqual(code, 0, err)
        with out.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file)), message

    def test_round_trip(self):
        self.add("2024-01-31", 2, memo='쉼표, "따옴표"', tags="a,b")
        self.add("2024-01-01", 1)
        self.add("2024-02-01", 3)
        rows, message = self.export("--month", "2024-01")
        self.assertIn("(2 records)", message)
        self.assertEqual([row["date"] for row in rows], ["2024-01-31", "2024-01-01"])
        self.assertEqual(rows[0]["memo"], '쉼표, "따옴표"')

        self.data_dir = self.root / "copy"
        code, out, err = self.run_cli("import", "--from", str(self.root / "out.csv"))
        self.assertEqual((code, out), (0, "[완료] imported=2, skipped=0\n"), err)
        self.assertEqual(self.export("--month", "2024-01")[0], rows)

    def test_period(self):
        for day in ("2024-01-01", "2024-01-15", "2024-02-01"):
            self.add(day, 1)
        rows, _ = self.export("--from", "2024-01-02", "--to", "2024-02-01")
        self.assertEqual(len(rows), 2)
        rows, _ = self.export("--month", "2024-01", "--from", "2024-01-02")
        self.assertEqual([row["date"] for row in rows], ["2024-01-15"])
        for argv in ((), ("--from", "2024-01-01")):
            with self.subTest(argv=argv):
                out = str(self.root / "x.csv")
                self.assertEqual(self.run_cli("export", "--out", out, *argv)[0], 1)

    def test_export_into_data_dir_is_refused(self):
        self.add("2024-01-01", 1)
        target = self.data_dir / "transactions.jsonl"
        before = target.read_bytes()
        code, _, _ = self.run_cli("export", "--out", str(target), "--month", "2024-01")
        self.assertEqual(code, 1)
        self.assertEqual(target.read_bytes(), before)

    def test_export_into_subfolder_or_folder_is_refused(self):
        self.add("2024-01-01", 1)
        self.run_cli("backup")
        (archive,) = (self.data_dir / "backups").iterdir()
        before = archive.read_bytes()
        for out in (archive, self.root):
            with self.subTest(out=out):
                code, _, _ = self.run_cli(
                    "export", "--out", str(out), "--month", "2024-01"
                )
                self.assertEqual(code, 1)
        self.assertEqual(archive.read_bytes(), before)

    def test_out_of_order_file_stops_every_full_read(self):
        self.add("2024-01-01", 1)
        path = self.data_dir / "transactions.jsonl"
        line = path.read_text(encoding="utf-8")
        newer = line.replace("2024-01-01", "2024-03-01").replace("000001", "000002")
        path.write_text(line + newer, encoding="utf-8")
        out = str(self.root / "x.csv")
        for argv in (
            ("search", "--from", "2024-02-01"),
            ("summary", "--month", "2024-02"),
            ("export", "--out", out, "--month", "2024-02"),
        ):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli(*argv)[0], 1)

    def test_bad_rows_are_skipped_with_bom(self):
        content = (
            HEADER
            + "2024-01-01,expense,food,100,,\n"
            + "\n"
            + "2024-13-01,expense,food,100,,\n"
            + "2024-01-02,expense,nope,100,,\n"
            + "2024-01-03,expense,food,-1,,\n"
            + "2024-01-04,expense,food\n"
            + "2024-01-05,expense,food,1,,,extra\n"
        )
        code, out, err = self.import_text(content, "utf-8-sig")
        self.assertEqual((code, out), (0, "[완료] imported=1, skipped=5\n"))
        for number in (4, 5, 6, 7, 8):
            self.assertIn(f"{number}행", err)

    def test_broken_file_saves_nothing(self):
        row = "2024-01-01,expense,food,100,,\n"
        for content, encoding in (
            ("date,type,amount\n2024-01-01,expense,1\n", "utf-8"),
            ("", "utf-8"),
            (HEADER + row + '2024-01-01,expense,food,1,"open\n' + row, "utf-8"),
            (HEADER + row + "2024-01-01,expense,food,1,점심,\n", "cp949"),
        ):
            with self.subTest(content=content):
                code, _, err = self.import_text(content, encoding)
                self.assertEqual(code, 1)
                self.assertIn("[힌트]", err)
                self.assertIn("거래가 없습니다", self.run_cli("list")[1])

    def test_missing_source(self):
        code, _, err = self.run_cli("import", "--from", str(self.root / "no.csv"))
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
