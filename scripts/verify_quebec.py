"""Check a saved Québec edition from a network that can read the ministry CSV."""
from datetime import datetime, timezone
import argparse
import hashlib
import json
from pathlib import Path

from provinces import collect_quebec, qc_rows
from refresh import fetch

DATA = Path(__file__).resolve().parents[1]/'web/data'
CSV = 'https://www.msss.gouv.qc.ca/professionnels/statistiques/documents/chirurgie/Chirurgie_ListeAttente.csv'


def receipt(raw, source, matrix, now):
    digest = hashlib.sha256(raw).hexdigest()
    if source.get('mirror') or source['sha256'] != digest or qc_rows(raw) != matrix:
        raise ValueError('Ministry file differs. Review and refresh before claiming a match.')
    return dict(at=now, sha256=digest, through=matrix[-1][0], url=CSV)


def refresh_unchanged(docs, matrix):
    # Run the ordinary catalogue, licence, coverage and source checks, including
    # the ministry download. Partial, changed or mirrored records require review.
    old = next(s for s in next(iter(docs.values()))['sources'] if s['id']=='qc')
    now = datetime.now(timezone.utc).isoformat()
    source, rows = collect_quebec(lambda url, name: fetch(url), now, (old, matrix))
    if (source.get('retained') or source.get('mirror') or source['url'] != old['url']
            or source['sha256'] != old['sha256'] or rows != matrix):
        raise ValueError('Full ministry check did not match. Keep saved data and review a full refresh.')
    source.update(checked_at=now, attempted_at=now, retained=False, warning=None,
                  collection_method='independent_full_refresh')
    for doc in docs.values():
        doc['sources'] = [source if s['id']=='qc' else s for s in doc['sources']]
        doc['retained_sources'] = [s['id'] for s in doc['sources'] if s['retained']]
        # The overall timestamp describes the all-province collection.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh-unchanged', action='store_true',
                        help='Run the complete Québec collector and update only that source if unchanged.')
    args = parser.parse_args()
    docs = {path: json.loads(path.read_text()) for path in [DATA/'index.json', DATA/'status.json']}
    sources = [next(s for s in doc['sources'] if s['id']=='qc') for doc in docs.values()]
    if sources[0] != sources[1]:
        raise ValueError('Resolve inconsistent source metadata first')
    matrix = json.loads((DATA/'procedures/quebec.json').read_text())
    if args.refresh_unchanged:
        refresh_unchanged(docs, matrix)
    else:
        raw = fetch(CSV)
        check = receipt(raw, sources[0], matrix, datetime.now(timezone.utc).isoformat())
        for source in sources:
            source['independent_check'] = check
    for path, doc in docs.items():
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2)+'\n')
    print('Ministry file and all published queue rows match through', matrix[-1][0])


if __name__ == '__main__':
    main()
