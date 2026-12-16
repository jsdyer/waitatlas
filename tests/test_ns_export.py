from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import refresh


class TestNovaScotiaExport(unittest.TestCase):
    def test_publisher_count(self):
        self.assertEqual(refresh.expected_rows(b'[{"count":"523822"}]'), 523822)
        for bad in (b'[]', b'[{"count":"1,000"}]', b'[{"count":0}]'):
            with self.assertRaises(ValueError):
                refresh.expected_rows(bad)

    def test_short_export_does_not_publish(self):
        row = dict(Period='2025_q1', Provider='', Facility='Example', Procedure='Test',
                   Zone='North', Surgery_Median='1,222', Surgery_90th='2,333',
                   Consult_Median='', Consult_90th='1,251.5')
        with self.assertRaisesRegex(ValueError, "Expected 2"):
            refresh.ns_rows([row], 2)
        records, excluded = refresh.ns_rows([row, dict(row, Provider='Example')], 2)
        self.assertEqual(excluded, 1)
        self.assertEqual(records[0]['median'], 1222)
        self.assertEqual(records[0]['p90'], 2333)
        self.assertEqual(records[0]['consult_p90'], 1251.5)
        self.assertIsNone(records[0]['consult_median'])
