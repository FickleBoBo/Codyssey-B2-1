import tempfile
import unittest
from pathlib import Path

from budget_app import storage
from budget_app.errors import CorruptDataError


class StorageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data.jsonl"

    def test_round_trip(self):
        records = [{"n": i, "memo": "한글메모" * i} for i in range(3)]
        storage.write_jsonl(self.path, records)
        self.assertEqual(list(storage.read_jsonl(self.path)), records)

    def test_missing_and_empty(self):
        self.assertEqual(list(storage.read_jsonl(self.path)), [])
        self.path.touch()
        self.assertEqual(list(storage.read_jsonl(self.path)), [])

    def test_no_final_newline_and_crlf(self):
        self.path.write_bytes(b'{"n": 1}\r\n\n{"n": 2}')
        self.assertEqual(list(storage.read_jsonl(self.path)), [{"n": 1}, {"n": 2}])

    def test_corrupt_line(self):
        for content in (b'{"n": 1}\n{"n":', b"[1]\n", b"\xff\xfe\n"):
            with self.subTest(content=content):
                self.path.write_bytes(content)
                with self.assertRaises(CorruptDataError):
                    list(storage.read_jsonl(self.path))

    def test_failed_write_keeps_original(self):
        storage.write_jsonl(self.path, [{"n": 1}])

        def records():
            yield {"n": 2}
            raise RuntimeError("중간 실패")

        with self.assertRaises(RuntimeError):
            storage.write_jsonl(self.path, records())
        self.assertEqual(list(storage.read_jsonl(self.path)), [{"n": 1}])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])


if __name__ == "__main__":
    unittest.main()
