import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from refresh import number,ns_rows,bc_rows

class DataTests(unittest.TestCase):
    def test_suppression_is_not_zero(self):
        self.assertIsNone(number('<5'));self.assertIsNone(number(''));self.assertEqual(number('0'),0);self.assertEqual(number(0),0)
        with self.assertRaises(ValueError):number('-1')
    def test_ns_only_dated_facility_periods_not_rolling_or_providers(self):
        base={'Period':'2025_q2','Procedure':'New procedure','Facility':'New Hospital','Zone':'Zone 1','Provider':'','Surgery_Median':'0','Surgery_90th':'','Consult_Median':'14','Consult_90th':'50'}
        rows,excluded=ns_rows([base,base|{'Period':'12month_rolling'},base|{'Provider':'A provider'}]);self.assertEqual(excluded,2);self.assertEqual(rows[0]['median'],0);self.assertIsNone(rows[0]['p90']);self.assertEqual(rows[0]['consult_median'],14)
    def test_unrecognized_period_fails_before_publication(self):
        with self.assertRaises(ValueError):bc_rows([{'wrong':'schema'}],'bc')
