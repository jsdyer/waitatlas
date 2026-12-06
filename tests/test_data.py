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

class RetentionTests(unittest.TestCase):
    def test_older_or_narrower_mirror_keeps_saved_history_and_date(self):
        from provinces import preserves_coverage, retain
        old=[['2026/27 P08','Montréal',[1],None,[3]]]
        self.assertFalse(preserves_coverage([['2026/27 P04','Montréal',[1],None,[3]]],old))
        self.assertFalse(preserves_coverage([['2026/27 P08','Montréal',[1],None,None]],old))
        self.assertTrue(preserves_coverage(old+[['2026/27 P09','Montréal',[2],None,[4]]],old))
        source,matrix=retain((dict(rows=len(SPECIALTIES),retrieved_at='2026-12-04T14:00:00Z'),old),'Mirror unavailable.')
        self.assertTrue(source['retained'])
        self.assertIn('2026-12-04',source['warning'])
        self.assertEqual(matrix,old)
        with self.assertRaises(ValueError):retain(None,'Missing')

    def test_mirror_does_not_turn_blanks_into_zero(self):
        from provinces import mirror_csv,preserves_coverage
        row={key:'0' for key in SPECIALTIES}
        row.update(_id=1,PeriodeAttente='2627-P08',Region='RSS06',Urologie=None)
        row["Delais_d'attente"]='0 à 6 mois'
        payload=json.dumps({'result':{'total':1,'records':[row]}}).encode()
        new=qc_rows(mirror_csv(payload),allow_blanks=True)
        self.assertIsNone(new[0][2][list(SPECIALTIES).index('Urologie')])
        old=[['2026/27 P08',new[0][1],[0]*len(SPECIALTIES),None,None]]
        self.assertFalse(preserves_coverage(new,old))


class IndependentCheckTests(unittest.TestCase):
    def test_separate_check_requires_both_exact_file_and_matching_published_rows(self):
        import hashlib
        from unittest.mock import patch
        from verify_quebec import receipt
        source=dict(sha256=hashlib.sha256(b'file').hexdigest(),retained=True,warning='runner failed')
        with patch('verify_quebec.qc_rows',return_value=[['period',1]]):
            check=receipt(b'file',source,[['period',1]],'now')
            self.assertEqual(check['through'],'period')
            self.assertTrue(source['retained'])
            self.assertEqual(source['warning'],'runner failed')
            with self.assertRaises(ValueError):receipt(b'other',source,[['period',1]],'now')
            with self.assertRaises(ValueError):receipt(b'file',source,[['period',2]],'now')

    def test_full_retry_requires_direct_unchanged_collection_and_keeps_other_dates(self):
        from verify_quebec import refresh_unchanged
        qc=dict(id='qc',url='ministry',sha256='saved',retained=True)
        other=dict(id='bc',checked_at='earlier',retained=True)
        doc=dict(checked_at='overall',sources=[qc,other],retained_sources=['qc','bc'])
        matrix=[['period',1]]
        fresh=dict(qc,retained=False)
        with patch('verify_quebec.collect_quebec') as collect:
            for source, rows in [(qc,matrix),(dict(fresh,mirror=True),matrix),
                                 (dict(fresh,sha256='new'),matrix),(fresh,[['period',2]])]:
                collect.return_value=(source,rows)
                with self.assertRaises(ValueError):refresh_unchanged({'status':doc},matrix)
                self.assertEqual(doc['sources'],[qc,other])
            collect.return_value=(fresh,matrix)
            refresh_unchanged({'status':doc},matrix)
        self.assertEqual(doc['checked_at'],'overall')
        self.assertEqual(doc['retained_sources'],['bc'])
        self.assertEqual(doc['sources'][1],other)
        self.assertEqual(doc['sources'][0]['collection_method'],'independent_full_refresh')
