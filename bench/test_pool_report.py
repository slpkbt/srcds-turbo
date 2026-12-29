"""In-memory tests only. The numbers here do not enter any published experiment."""
import csv
from io import StringIO
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree

import pool_report as pool


def fixture():
    rows = [list(pool.HEADER)]
    for rnd in range(5):
        for slot in range(6):
            w = (0, 1, 2, 4, 6, 8)[(rnd + slot) % 6]
            wall = (1500 + rnd) / max(w, 1)
            rate = 1536000 / wall
            rows.append([rnd + 1, slot + 1, w, 20, 1536, 4096, 1024, f"{wall:.6f}", f"{rate:.6f}",
                         "45.000000" if w else "1400.000000", "1450.000000", "1.000000", "3.000000",
                         16 if w else 1, 0, 0, 1572864, 8164800, 1352001600])
    return rows


def parse(rows):
    stream = StringIO()
    csv.writer(stream).writerows(rows)
    stream.seek(0)
    path = Mock()
    path.open.return_value = stream
    return pool.read(path)


class ReportTests(unittest.TestCase):
    def test_render(self):
        report, svg = pool.render(parse(fixture()))
        self.assertIn("8.00×", report)
        self.assertIn("1,572,864", report)
        self.assertIn("20 available logical CPUs", report)
        titles = ElementTree.fromstring(svg).findall(".//{*}title")
        self.assertEqual(sum(t.text.startswith(("Direct · ", "Pool · ")) for t in titles), 6)

    def test_trials_required_exactly_once(self):
        rows = fixture()
        for variant in (rows[:-1], rows + rows[1:2], rows[:1] + rows[2:3] + rows[1:2] + rows[3:]):
            with self.assertRaises(ValueError):
                parse(variant)

    def test_invalid_measurements(self):
        for name, changed in (("jobs_per_sec", "10.000000"), ("p50_ms", "5.000000"), ("p99_ms", "nan"),
                              ("process_cpu_ms", "1.000000"), ("dropped", 1), ("points", 8), ("peak_outstanding", 17), ("available_cpus", 4),
                              ("pending", 1), ("nearest_sum", 1), ("hits", 0), ("workers", 8)):
            with self.subTest(field=name), self.assertRaises(ValueError):
                rows = fixture()
                rows[2][pool.HEADER.index(name)] = changed
                parse(rows)


if __name__ == "__main__":
    unittest.main()
