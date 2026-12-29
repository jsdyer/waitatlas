"""Confirm only a complete, unchanged Québec source and its exact active edition."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import vps_recovery as vps


class TestQuebec(unittest.TestCase):
    def test_fixed_endpoints_and_complete_content(self):
        with patch.object(vps, 'build_opener') as get:
            response = get.return_value.open.return_value.__enter__.return_value
            response.url = vps.CSV
            response.status = 200
            response.headers = {'Content-Length':'4'}
            response.read.return_value = b'abc'
            with self.assertRaises(ValueError):
                vps.read(vps.CSV,'q.csv')
            response.read.return_value = b'abcd'
            self.assertEqual(vps.read(vps.CSV,'q.csv'), b'abcd')
            response.headers['Content-Range']='bytes 1-4/10'
            with self.assertRaises(ValueError):
                vps.read(vps.CSV,'q.csv')
            with self.assertRaises(ValueError):
                vps.read(vps.CSV+'?next=other','q.csv')
        redirects = vps.MinistryRedirect()
        for target in vps.MINISTRY - {vps.CSV}:
            self.assertEqual(redirects.redirect_request(Request(vps.CSV),None,301,'',{},target).full_url,target)
        with self.assertRaises(ValueError):
            redirects.redirect_request(Request(vps.CSV),None,301,'',{},'https://example.org/')

    def test_no_mirror_or_fallback_when_primary_refuses(self):
        meta = json.dumps({'result':{'license_id':'cc-by','resources':[{'url':vps.CSV}]}}).encode()
        with patch.object(vps,'read',side_effect=[meta,HTTPError(vps.CSV,403,'',{},None)]) as read:
            with self.assertRaises(ValueError) as exc:
                vps.collect()
            self.assertEqual(exc.exception.__cause__.code,403)
            self.assertEqual(read.call_count,2)
        with patch.object(vps,'read',return_value=meta.replace(b'cc-by',b'review')):
            with self.assertRaises(ValueError):
                vps.collect()

    def test_only_matching_primary_proof_can_clear_one_older_warning(self):
        now = datetime.now(timezone.utc)
        stamp = now.strftime('%Y-%m-%dT%H:%M:%SZ')
        matrix = [['2026/27 P08', 'Region', [0]*11, None, None]]
        source = dict(id='qc', rows=11, url=vps.CSV, sha256='1'*64, mirror=False, retained=True,
                      retrieved_at=(now-timedelta(days=2)).isoformat(), warning='earlier copy',
                      checked_at=(now-timedelta(days=2)).isoformat(), attempted_at=(now-timedelta(hours=1)).isoformat())
        other = dict(id='nb', retained=True, checked_at='earlier', warning='earlier copy')
        status = dict(checked_at='all provinces', retained_sources=['qc','nb'], sources=[source,other])
        with tempfile.TemporaryDirectory() as temp, patch.object(vps,'DATA',Path(temp)):
            directory = vps.DATA/'procedures'
            directory.mkdir()
            (directory/'quebec.json').write_text(json.dumps(matrix))
            index=vps.DATA/'index.json'
            saved=vps.DATA/'status.json'
            index.write_text(json.dumps(dict(status, procedures=[])))
            saved.write_text(json.dumps(status))
            good=vps.proof(source,matrix)
            with self.assertRaises(ValueError):
                vps.proof(dict(source,mirror=True),matrix)
            for evidence in [dict(good, csv='a'*64), dict(good, matrix='a'*64), dict(good, extra=True),
                             dict(good, through='earlier'), {}]:
                with self.assertRaises(ValueError):
                    vps.apply(evidence,stamp)
            for offset in [-110,-70,3]:
                with self.assertRaises(ValueError):
                    vps.apply(good,(now+timedelta(minutes=offset)).strftime('%Y-%m-%dT%H:%M:%SZ'))
            self.assertEqual(json.loads(saved.read_text()),status)
            vps.apply(good,stamp)
            updated=json.loads(saved.read_text())
            self.assertEqual(updated['checked_at'],'all provinces')
            self.assertEqual(updated['retained_sources'],['nb'])
            self.assertEqual(updated['sources'][1],other)
            self.assertEqual(updated['sources'][0]['checked_at'],stamp)
            self.assertFalse(updated['sources'][0]['retained'])
            self.assertEqual(json.loads(index.read_text()),dict(updated,procedures=[]))
            with self.assertRaises(ValueError):
                vps.apply(good,stamp)


class DispatchTests(unittest.TestCase):
    def test_dispatch_is_bound_to_repository_bot_branch_attempt_and_window(self):
        import base64
        import gzip
        import vps_receipt

        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'event.json'
            env = dict(GITHUB_REPOSITORY='jsdyer/waitatlas', GITHUB_EVENT_NAME='workflow_dispatch',
                       GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1', GITHUB_ACTOR=vps_receipt.ACTOR,
                       GITHUB_TRIGGERING_ACTOR=vps_receipt.ACTOR, GITHUB_EVENT_PATH=str(path))
            for age in (0, 91, -1):
                stamp = (now - timedelta(minutes=age)).strftime('%Y-%m-%dT%H:%M:%SZ')
                record = dict(v=1,repo=env['GITHUB_REPOSITORY'],checked_at=stamp,evidence={'test':1})
                payload = base64.b64encode(gzip.compress(json.dumps(record).encode())).decode()
                path.write_text(json.dumps({'inputs':{'receipt':payload}}))
                if age == 0:
                    self.assertEqual(vps_receipt.receive(env,now), (record['evidence'],stamp))
                else:
                    with self.assertRaises(ValueError):vps_receipt.receive(env,now)
                for key,bad in [('GITHUB_REPOSITORY','jsdyer/other'), ('GITHUB_REF','refs/heads/feature'),
                                ('GITHUB_ACTOR','unknown'), ('GITHUB_TRIGGERING_ACTOR','unknown'),
                                ('GITHUB_RUN_ATTEMPT','2'), ('GITHUB_EVENT_NAME','push')]:
                    with self.assertRaises(ValueError):vps_receipt.receive({**env,key:bad},now)
