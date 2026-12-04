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

from unittest.mock import patch
from provinces import SPECIALTIES, qc_rows, mb_rows

class AdditionalSources(unittest.TestCase):
    def test_qc_identifies_region_period_and_missing_band(self):
        header='PeriodeAttente;Delais_d_attente;Region;'+';'.join(SPECIALTIES)+'\n'
        line='2627-P08;0 à 6 mois;RSS06;2;2;0;0;0;0;0;0;0;0;0\n'
        row,=qc_rows((header+line).encode())
        self.assertEqual(row[:2],['2026/27 P08','Montréal (RSS06)'])
        self.assertEqual(row[2][0],2)
        self.assertEqual(row[3:],[None,None])
        for bad in [line+line,line.replace('2;2','3;2'),line.replace('P08','P14')]:
            with self.assertRaises(ValueError):qc_rows((header+bad).encode())

    def test_mb_month_rollover_and_privacy(self):
        months='September October November December January February March April May June July August September'.split()
        rows=[{'A':'Cataract Surgery Wait Times (in weeks)'},
              {'A':'Regional Health Authority / Office','C':'2025','G':'2026'},
              dict(zip('CDEFGHIJKLMNO',months)),
              {'A':'Winnipeg','B':'One','C':'0','D':'C/V - V.C.','G':'12'},
              {'B':'Two','C':'N/S - A.S.','D':'7'},
              {'A':'Surgeries performed'}]
        with patch('provinces.sheets',return_value=[('Cataract',rows)]):
            data=mb_rows(b'','cataract')
            self.assertEqual(len(data),26)
            self.assertEqual(data[0]['median'],0)
            self.assertIsNone(data[1]['median'])
            self.assertEqual(data[4]['period'],'2026-01')
            self.assertEqual(data[13]['region'],'Winnipeg')
            self.assertIsNone(data[13]['median'])
            rows[1]['G']='2027'
            with self.assertRaises(ValueError):mb_rows(b'','cataract')

    def test_index_and_rows_agree(self):
        data=Path(__file__).resolve().parents[1]/'web/data'
        ix=json.loads((data/'index.json').read_text())
        self.assertEqual(ix['record_count'],sum(e['rows'] for e in ix['procedures']))
        self.assertEqual(ix['record_count'],sum(s['rows'] for s in ix['sources']))
        self.assertTrue({'BC','MB','NS','QC'} <= {e['province'] for e in ix['procedures']})
