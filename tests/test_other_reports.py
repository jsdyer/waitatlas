import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from other_reports import capture, sk_areas, sk_months, ab_rows, ontario


class ReportTests(unittest.TestCase):
    def rows(self,province,procedure):
        data=ROOT/'web/data'
        ix=json.loads((data/'index.json').read_text())
        entry=next(e for e in ix['procedures'] if (e['province'],e['procedure'])==(province,procedure))
        return json.loads((data/'procedures'/(entry['file']+'.json')).read_text())

    def test_published_units_and_partial_year(self):
        def selected(prov,proc,period):
            return next(r for r in self.rows(prov,proc) if r['period']==period)
        hip=selected('AB','Hip Replacement','2025-26')
        self.assertEqual((hip['median'],hip['p90'],hip['unit']),(19.3,57.2,'weeks'))
        cancer=selected('AB','Breast cancer surgery','2025-26')
        self.assertEqual((cancer['median'],cancer['p90'],cancer['unit'],cancer['completed']),(28,57,'days',4766))
        queue=selected('ON','Orthopaedic Surgery','Jan–Sep 2022')
        self.assertEqual(queue['average_waiting'],58718)
        self.assertNotIn('median',queue)
        self.assertEqual(selected('SK','All surgeries by month','Apr 2020')['median'],0)
        self.assertEqual(selected('SK','All surgeries by month','Sep 2019')['median'],24.5)

    def test_area_totals_reconcile_and_period_matches_queue_date(self):
        text='Actual patient waits for procedures performed Apr 2026 to Jun 2026 and patients waiting on 30-Jun-2026\nAll Surgeries Median wait 90th percentile\n'
        text+=''.join(f'0{i} Area {i} 100 10 20 40 5%\n' for i in range(1,7))
        text+='99 Total 600 10 20 240 5%'
        self.assertEqual(sk_areas(text)[0]['period'],'Apr–Jun 2026')
        for bad in [text.replace('600','601'),text.replace('30-Jun','20-Jun'),text.replace('Total','Unknown')]:
            with self.assertRaises(ValueError):sk_areas(bad)

    def test_missing_or_mislabeled_sources_fail(self):
        with self.assertRaises(ValueError):list(sk_months(''))
        with self.assertRaises(ValueError):list(ab_rows('wrong table','url',2025))
        with self.assertRaises(ValueError):list(ontario(lambda u,k:b'no table'))

    def test_bad_report_keeps_original_date_and_flags_source(self):
        prior=({'rows':1,'retrieved_at':'2026-01-01','checked_at':'2026-01-01'},[{'procedure':'example','region':'Total','order':2022}])
        source,rows=capture('on',lambda u,k:b'not a report','2026-02-01',prior)
        self.assertEqual(rows,prior[1])
        self.assertTrue(source['retained'])
        self.assertEqual(source['checked_at'],'2026-01-01')
        self.assertEqual(source['attempted_at'],'2026-02-01')

    def test_new_alberta_edition_preserves_older_years_and_rejects_regression(self):
        def row(year):return dict(procedure='New procedure',region='Total',order=year)
        prior=({'rows':1,'retrieved_at':'2026-01-01'},[row(2025)])
        with patch('other_reports.alberta',return_value=[row(2026)]):
            source,rows=capture('ab',None,'2026-02-01',prior)
            self.assertEqual({r['order'] for r in rows},{2025,2026})
        with patch('other_reports.alberta',return_value=[row(2024)]):
            source,rows=capture('ab',None,'2026-02-01',prior)
            self.assertTrue(source['retained'])
