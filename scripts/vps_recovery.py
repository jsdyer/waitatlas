"""Verify an unchanged Québec edition independently of the other provinces."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

from provinces import QC_API, SPECIALTIES, collect_quebec

DATA = Path(__file__).resolve().parents[1] / 'web/data'
CSV = 'https://www.msss.gouv.qc.ca/professionnels/statistiques/documents/chirurgie/Chirurgie_ListeAttente.csv'
MINISTRY = {CSV, CSV.replace('www.msss.gouv.qc.ca', 'msss.gouv.qc.ca'),
            CSV.replace('www.msss.gouv.qc.ca', 'msss.gouv.qc.ca:443')}


class MinistryRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url != CSV or newurl not in MINISTRY - {CSV}:
            raise ValueError('Unexpected source redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read(url, name):
    if (url, name) not in ((QC_API, 'qc'), (CSV, 'q.csv')):
        raise ValueError('Only the official catalogue and ministry CSV are supported')
    req = Request(url, headers={'User-Agent': 'CoolCode WaitAtlas (+https://coolcode.ca/waitatlas/)'})
    with build_opener(MinistryRedirect()).open(req, timeout=45) as response:
        expected = {QC_API} if url == QC_API else MINISTRY
        if response.status != 200 or response.url not in expected or response.headers.get('Content-Range'):
            raise ValueError('Expected a complete Québec response')
        length = response.headers.get('Content-Length')
        raw = response.read(4_000_001)
        if not 0 < len(raw) <= 4_000_000 or (length is not None and len(raw) != int(length)):
            raise ValueError('Incomplete Québec response')
        return raw


def proof(source, matrix):
    # Compare both bytes and interpretation. Source and column order are reviewed
    # separately to catch a parser change even when the ministry file is identical.
    if (source['url'] != CSV or source['mirror'] is not False or not matrix
            or source['rows'] != len(matrix) * len(SPECIALTIES)):
        raise ValueError('Expected a complete ministry edition')
    data = json.dumps([list(SPECIALTIES.items()), matrix], separators=(',', ':')).encode()
    return {'csv':source['sha256'], 'matrix':sha256(data).hexdigest(), 'through':matrix[-1][0]}


def collect():
    # This callback rejects mirror reads. Preserve transport errors so the
    # isolated collector can distinguish a refusal from a schema change.
    def primary(url, name):
        try:
            return read(url, name)
        except OSError as exc:
            raise ValueError('Ministry check unavailable') from exc
    return proof(*collect_quebec(primary, datetime.now(timezone.utc).isoformat(), None))


def apply(evidence, checked_at):
    at = datetime.strptime(checked_at, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if at.strftime('%Y-%m-%dT%H:%M:%SZ') != checked_at or not now - timedelta(minutes=90) <= at <= now:
        raise ValueError('Receipt expired or dated in the future')
    status, index = [json.loads((DATA / name).read_text()) for name in ('status.json', 'index.json')]
    if (status != {k:v for k,v in index.items() if k != 'procedures'}
            or status['retained_sources'] != [s['id'] for s in status['sources'] if s['retained']]):
        raise ValueError('Resolve inconsistent provincial records first')
    source, = [s for s in status['sources'] if s['id'] == 'qc']
    rows = json.loads((DATA / 'procedures/quebec.json').read_text())
    if evidence != proof(source, rows):
        raise ValueError('Québec edition changed. Review a full refresh.')
    if (source['retained'] is not True or
            any(at <= datetime.fromisoformat(source[key].replace('Z', '+00:00'))
                for key in ('retrieved_at', 'checked_at', 'attempted_at'))):
        raise ValueError('No older retained Québec check to replace')
    source.update(checked_at=checked_at, attempted_at=checked_at, retrieved_at=checked_at,
                  collection_method='independent_full_refresh', warning=None, retained=False)
    source.pop('independent_check', None)
    status['retained_sources'].remove('qc')
    index.update(status)
    for name, doc in [('index.json', index), ('status.json', status)]:
        (DATA / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
