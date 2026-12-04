"""Check a saved Québec edition from a network that can read the ministry CSV."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from provinces import qc_rows
from refresh import fetch

DATA = Path(__file__).resolve().parents[1]/'web/data'
CSV = 'https://www.msss.gouv.qc.ca/professionnels/statistiques/documents/chirurgie/Chirurgie_ListeAttente.csv'


def receipt(raw, source, matrix, now):
    digest = hashlib.sha256(raw).hexdigest()
    if source.get('mirror') or source['sha256'] != digest or qc_rows(raw) != matrix:
        raise ValueError('Ministry file differs. Review and refresh before claiming a match.')
    return dict(at=now, sha256=digest, through=matrix[-1][0], url=CSV)


def main():
    docs = {path: json.loads(path.read_text()) for path in [DATA/'index.json', DATA/'status.json']}
    sources = [next(s for s in doc['sources'] if s['id']=='qc') for doc in docs.values()]
    if sources[0] != sources[1]:
        raise ValueError('Resolve inconsistent source metadata first')
    raw = fetch(CSV)
    matrix = json.loads((DATA/'procedures/quebec.json').read_text())
    check = receipt(raw, sources[0], matrix, datetime.now(timezone.utc).isoformat())
    for source in sources:
        source['independent_check'] = check
    for path, doc in docs.items():
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2)+'\n')
    print('Ministry file and all published queue rows match through', check['through'])


if __name__ == '__main__':
    main()
