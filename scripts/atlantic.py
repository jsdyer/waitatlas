"""Selected aggregate statistics from two provincial surgery reports."""
from html import unescape
import hashlib
import re
import time
from urllib.error import HTTPError, URLError

NB = 'https://www1.gnb.ca/0217/surgicalwaittimes/Reports/Index-e.aspx'
NL = 'https://www.gov.nl.ca/hcs/wait-times/'
NB_PROCEDURES = {
    8: ('Carpal tunnel surgery', 'Carpal Tunnel Surgery'),
    9: ('Cataract surgery', 'Cataract Surgery'),
    10: ('Cholecystectomy', 'Gallbladder Surgery'),
    11: ('Coronary Artery Bypass Graft (CABG)', 'Coronary Artery Bypass Graft'),
    15: ('Hernia repair', 'Hernia Repair'),
    18: ('Hip replacement', 'Hip Replacement'),
    19: ('Hysterectomy', 'Hysterectomy'),
    21: ('Knee replacement', 'Knee Replacement'),
}
NL_PROCEDURES = {
    'cataract-surgery': 'Cataract Surgery (first eye)',
    'total-hip-replacement-surgery': 'Hip Replacement',
    'total-knee-replacement-surgery': 'Knee Replacement',
}
INFO = {
    'nb': dict(title='New Brunswick Surgical Access Registry', page=NB, url=NB,
               licence='Selected figures from the Government of New Brunswick. Crown copyright.',
               licence_url='https://www.gnb.ca/en/admin/disclaimer.html',
               definition='Province-wide days from being ready and agreeing to surgery until completion. Emergency procedures and days unavailable are excluded. The provincial link opens the latest hospital breakdown, which may cover a later quarter.'),
    'nl': dict(title='Newfoundland and Labrador historical zone reports', page=NL+'data/', url=NL+'data/',
               licence='Government of Newfoundland and Labrador, Health and Community Services. Provincial terms apply.',
               licence_url='https://www.gov.nl.ca/disclaimer/',
               definition='Historical zone results in days from the decision to proceed until surgery. Cataract counts cover first eyes only. Eastern coverage varies by procedure. Fiscal years start in April. Some quarters are absent. Small numbers can make the percentiles fluctuate.'),
}


def clean(html):
    return ' '.join(unescape(re.sub('<[^>]*>', ' ', html)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S | re.I)
    if len(matches) != 1:
        raise ValueError('Expected one matching report field')
    return matches[0]


def table_rows(text):
    return [[clean(cell) for cell in re.findall(r'<t[dh]\b[^>]*>(.*?)</t[dh]>', tr, re.S | re.I)]
            for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', text, re.S | re.I)]


def result(province, name, region, period, order, url, median, p90, completed=None):
    if median > p90 or min(median, p90) < 0:
        raise ValueError('Invalid percentiles')
    return dict(province=province, procedure=name, region=region,
                facility='All Facilities' if province == 'NB' else 'Zone total',
                period=period, order=order, unit='days', median=median, p90=p90,
                completed=completed, waiting=None, consult_median=None, consult_p90=None,
                source_id=province.lower(), report=url)


def nb_row(text, expected, name, url):
    def field(key):
        return clean(one(r'id="[^"]*_WaitTimes_waitTime_'+key+r'"[^>]*>(.*?)</(?:span|th)>', text))
    if field('lblProcedureName').casefold() != (expected+', Province-wide').casefold():
        raise ValueError('Wrong NB procedure or geography')
    year, q = one(r'^(20\d\d)-Q([1-4])$', field('lblTimePeriodCode'))
    if not field('txtFiveHeader').startswith('5 out of 10') or not field('txtNineHeader').startswith('9 out of 10'):
        raise ValueError('Changed NB measures')
    table = one(r'<table\b[^>]*id="[^"]*_WaitTimes_waitTime_gvWaitTimeAll"[^>]*>(.*?)</table>', text)
    totals = [r for r in table_rows(table) if r[:2] == ['Province-wide', 'All Facilities']]
    if len(totals) != 1 or len(totals[0]) != 4:
        raise ValueError('Missing or ambiguous provincial aggregate')
    waits = [int(one(r'^(\d+) day\(s\)$', v)) for v in totals[0][2:]]
    period = ('Jan–Mar', 'Apr–Jun', 'Jul–Sep', 'Oct–Dec')[int(q)-1]+' '+year
    return result('NB', name, 'Total', period, int(year+q), url, *waits)


def nl_rows(text, year, q, name, url):
    title = clean(one(r'<h1\b[^>]*class="entry-title"[^>]*>(.*?)</h1>', text)).lower()
    if name.split()[0].lower() not in title or not re.search(r'q\s*'+str(q)+r'\b', title) or str(year) not in title:
        raise ValueError('Wrong NL edition')
    rows = table_rows(one(r'<table\b[^>]*>(.*?)</table>', text))
    zones = rows[1]
    if len(zones) < 3 or len(set(zones)) != len(zones) or any('Zone' not in z for z in zones):
        raise ValueError('Review zone headings')
    counts, med, high = rows[2:5]
    if not (counts[0].startswith('Number of') and 'completed' in counts[0]
            and med[0].startswith('5 out of 10') and high[0].startswith('9 out of 10')
            and all('days' in r[0] for r in (med, high))
            and all(len(r) == len(zones)+1 for r in (counts, med, high))):
        raise ValueError('Review NL measures')
    if 'Cataract' in name and 'first-eye' not in counts[0].lower():
        raise ValueError('Review eye coverage')
    period = ('Apr–Jun', 'Jul–Sep', 'Oct–Dec', 'Jan–Mar')[q-1]+' '+str(year+(q==4))
    for i, zone in enumerate(zones, 1):
        values = [int(one(r'^(\d+)$', r[i])) for r in (med, high, counts)]
        yield result('NL', name, zone, period, year*10+q, url, *values)


def new_brunswick(read):
    for code, (expected, name) in NB_PROCEDURES.items():
        url = NB+'?gp='+str(code)+'&tab=0'
        yield nb_row(read(url, 'nb'+str(code)), expected, name, url)


def newfoundland(read):
    listing = read(NL+'data/', 'nl-index')
    links = set(re.findall(r'href="('+re.escape(NL)+r'20\d\d-20\d\d/q[1-4]/[^"/]+?)/?"', listing))
    editions = sorted({link.rsplit('/', 1)[0] for link in links if link >= NL+'2023-2024/'})
    if not editions:
        raise ValueError('Missing NL reports')
    for base in editions:
        year, end, q = map(int, one(r'/(20\d\d)-(20\d\d)/q([1-4])$', base))
        if end != year+1:
            raise ValueError('Invalid fiscal year')
        for slug, name in NL_PROCEDURES.items():
            url = base+'/'+slug
            if url not in links:
                raise ValueError('Incomplete NL edition')
            text = read(url+'/', 'nl-'+url[len(NL):].replace('/', '-'))
            yield from nl_rows(text, year, q, name, url+'/')


def capture(code, get, now, prior=None):
    """Publish a complete province or retain its last verified capture."""
    digests = {}
    # A single gateway timeout previously cost a whole monthly edition.
    # Share one retry across the province, never retry an access refusal.
    retried = False
    def read(url, key):
        nonlocal retried
        try:
            raw = get(url, key)
        except (HTTPError, URLError, TimeoutError, ConnectionError) as error:
            if code != 'nb' or retried:
                raise
            if isinstance(error, HTTPError):
                if (error.code not in (408, 502, 503, 504, 522, 524)
                        or (error.headers and error.headers.get('Retry-After') is not None)):
                    raise
            elif not isinstance(getattr(error, 'reason', error), (TimeoutError, ConnectionError)):
                raise
            retried = True
            print('New Brunswick report temporarily unavailable. Retrying the same report once.')
            time.sleep(10)
            raw = get(url, key)
        digests[url] = hashlib.sha256(raw).hexdigest()
        return raw.decode('utf-8-sig')

    old = prior[1] if prior else []
    def key(r):
        return (r['procedure'], r['region'], r['order'])
    try:
        fresh = list((new_brunswick if code == 'nb' else newfoundland)(read))
        by_key = {key(r): r for r in fresh}
        if not fresh or len(by_key) != len(fresh):
            raise ValueError('Empty or duplicate results')
        if code == 'nb':
            if len({r['order'] for r in fresh}) != 1 or max((r['order'] for r in old), default=0) > fresh[0]['order']:
                raise ValueError('Inconsistent or older quarter')
            for r in fresh:
                r['retrieved_at'] = now
            for r in old:
                if r['order'] < fresh[0]['order']:
                    by_key[key(r)] = r
        if any(key(r) not in by_key for r in old):
            raise ValueError('Previously covered results missing')
    except (OSError, ValueError) as exc:
        if not prior or not old or prior[0]['rows'] != len(old):
            raise
        print(code, 'retaining earlier capture', type(exc).__name__, str(exc)[:150])
        return dict(prior[0], retained=True, attempted_at=now,
                    warning='The '+now[:10]+' check could not verify a complete update. Showing the last verified capture from '+prior[0]['retrieved_at'][:10]+'.'), old
    source = dict(INFO[code], id=code, rows=len(by_key), retrieved_at=now, checked_at=now,
                  attempted_at=now, retained=False, warning=None, report_hashes=digests,
                  sha256=hashlib.sha256(''.join(digests.values()).encode()).hexdigest())
    return source, list(by_key.values())
