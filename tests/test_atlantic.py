import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import atlantic

NB = '''<span id="a_WaitTimes_waitTime_lblProcedureName">New surgery, Province-wide</span>
<span id="a_WaitTimes_waitTime_lblTimePeriodCode">2026-Q3</span>
<th id="a_WaitTimes_waitTime_txtFiveHeader">5 out of 10 surgeries</th>
<th id="a_WaitTimes_waitTime_txtNineHeader">9 out of 10 surgeries</th>
<table id="a_WaitTimes_waitTime_gvWaitTimeAll">
<tr><td>Province-wide</td><td>All Facilities</td><td>42 day(s)</td><td>84 day(s)</td></tr></table>
<table id="a_Surgeon_WaitTimeReport1_gvWaitTimeAll">
<tr><td>Province-wide</td><td>All Facilities</td><td>1 day(s)</td><td>2 day(s)</td></tr></table>'''


class AtlanticTests(unittest.TestCase):
    @patch.dict(atlantic.NB_PROCEDURES, {555: ('New surgery', 'New Surgery')}, clear=True)
    def test_roll_forward_and_retain_on_regression_or_bad_response(self):
        def check(html, now, prior=None):
            return atlantic.capture('nb', lambda url,key: html.encode(), now, prior)
        first = check(NB, 'first')
        self.assertEqual(first[1][0]['median'], 42)
        second = check(NB.replace('2026-Q3','2026-Q4'), 'second', first)
        self.assertEqual([r['period'] for r in second[1]], ['Oct–Dec 2026','Jul–Sep 2026'])
        for bad in (NB, '<html>Error</html>', NB.replace('84 day','1 day'), NB.replace('New surgery','Wrong')):
            source, rows = check(bad, 'third', second)
            self.assertTrue(source['retained'])
            self.assertEqual(source['attempted_at'], 'third')
            self.assertEqual(source['checked_at'], 'second')
            self.assertEqual(rows, second[1])
        with self.assertRaises(ValueError):
            check('', 'first')

    @patch.dict(atlantic.NB_PROCEDURES, {555: ('New surgery', 'New Surgery')}, clear=True)
    @patch('atlantic.time.sleep')
    def test_one_timeout_retry_for_nb_preserves_editions(self, sleep):
        gateway = HTTPError(atlantic.NB, 522, 'Timed out', {}, None)
        get = Mock(side_effect=[gateway, NB.encode()])
        prior = atlantic.capture('nb', get, 'first')
        sleep.assert_called_once_with(10)
        self.assertFalse(prior[0]['retained'])
        self.assertEqual(get.call_args_list[0], get.call_args_list[1])
        with patch.dict(atlantic.NB_PROCEDURES, {556: ('Other surgery','Other') }):
            get = Mock(side_effect=[TimeoutError(), NB.encode(), URLError(TimeoutError())])
            source, rows = atlantic.capture('nb', get, 'next', prior)
            self.assertEqual(get.call_count, 3)
            self.assertTrue(source['retained'])
            self.assertEqual(source['retrieved_at'], 'first')
            self.assertEqual(rows, prior[1])
        for status, headers in ((403, {}), (429, {}), (503, {'Retry-After': '60'})):
            get = Mock(side_effect=HTTPError(atlantic.NB, status, 'Unavailable', headers, None))
            self.assertTrue(atlantic.capture('nb', get, 'later', prior)[0]['retained'])
            self.assertEqual(get.call_count, 1)
        self.assertEqual(sleep.call_count, 2)

    def test_archive_has_dates_and_zone_specific_waits(self):
        data = ROOT/'web/data'
        index = json.loads((data/'index.json').read_text())
        entry = next(e for e in index['procedures'] if e['province']=='NL' and e['procedure']=='Hip Replacement')
        rows = json.loads((data/'procedures'/(entry['file']+'.json')).read_text())
        row = next(r for r in rows if r['region']=='Central Zone' and r['period']=='Apr–Jun 2024')
        self.assertEqual((row['median'],row['p90'],row['completed']), (234,657,54))

    def test_missing_nl_cells_cannot_shift_zone_values(self):
        html = '''<h1 class="entry-title">Hip surgery Q4 2025</h1>
        <table><tr><th>Zone</th></tr><tr><th>A Zone</th><th>B Zone</th><th>C Zone</th></tr>
        <tr><td>Number of surgeries completed</td><td>1</td><td>2</td><td>3</td></tr>
        <tr><td>5 out of 10 in days</td><td>4</td><td>5</td><td>6</td></tr>
        <tr><td>9 out of 10 in days</td><td>7</td><td>8</td><td>9</td></tr></table>'''
        def parse(text):
            return list(atlantic.nl_rows(text, 2025, 4, 'Hip Replacement', 'report'))
        self.assertEqual(parse(html)[0]['period'], 'Jan–Mar 2026')
        with self.assertRaises(ValueError):
            parse(html.replace('<td>5</td>', ''))
