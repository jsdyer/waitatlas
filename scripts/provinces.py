"""Read Manitoba medians and Québec queue snapshots with separate measures."""
import calendar
import csv
import hashlib
import io
import json
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

MB = 'https://www.gov.mb.ca/health/waittime/'
MB_FILES = {
    'cataract': ('cataract', {'Cataract': 'Cataract Surgery'},
                 'Monthly median in weeks. First and second eyes are combined.'),
    'hipknee': ('all_hipknee', {'Total Surgeries': 'All hip and knee surgery',
                'Total Hip': 'Hip Replacement', 'Hip Revision': 'Hip replacement revision',
                'Knee Replacement': 'Knee Replacement', 'Knee Revision': 'Knee replacement revision'},
                'Monthly median in weeks. Primary and revision operations have separate sheets. The combined series overlaps them.'),
    'cardiac': ('heart', {'Cardiac': 'Cardiac surgery'},
                'Monthly median in days. CABG means coronary artery bypass graft. Combined rows overlap the individual urgency groups.'),
}
QC_SLUG = 'chirurgies-portrait-de-la-liste-d-attente'
QC = 'https://www.donneesquebec.ca/recherche/'
QC_API = QC + 'api/3/action/package_show?id=' + QC_SLUG
QC_REGIONS = dict(enumerate([
    'Bas-Saint-Laurent', 'Saguenay–Lac-Saint-Jean', 'Capitale-Nationale',
    'Mauricie et Centre-du-Québec', 'Estrie', 'Montréal', 'Outaouais',
    'Abitibi-Témiscamingue', 'Côte-Nord', 'Nord-du-Québec',
    'Gaspésie–Îles-de-la-Madeleine', 'Chaudière-Appalaches', 'Laval',
    'Lanaudière', 'Laurentides', 'Montérégie'
], 1))
SPECIALTIES = {
    'Total': 'All listed specialties', 'Chirurgie_generale': 'General surgery',
    'Chirurgie_orthopedique': 'Orthopaedic surgery', 'Chirurgie_plastique': 'Plastic surgery',
    'Chirurgie_vasculaire': 'Vascular surgery', 'Neurochirurgie': 'Neurosurgery',
    'Obstetrique_et_gynecologie': 'Obstetrics and gynaecology', 'Ophtalmologie': 'Ophthalmology',
    'ORL_chirurgie_cervico_faciale': 'Ear, nose, throat and head and neck surgery',
    'Urologie': 'Urology', 'Autres': 'Other operating room procedures',
}
BANDS = ['0 à 6 mois', '6 à 12 mois', "Plus d'1 an"]
N = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'


def sheets(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        def xml(path):
            return ET.fromstring(book.read(path))

        def text(cell):
            return ''.join(t.text or '' for t in cell.iter(N+'t')).strip()

        strings = [text(cell) for cell in xml('xl/sharedStrings.xml')]
        links = {r.get('Id'): r.get('Target') for r in xml('xl/_rels/workbook.xml.rels')}
        for sheet in xml('xl/workbook.xml').iter(N+'sheet'):
            target = posixpath.join('xl', links[sheet.get(RID)]).lstrip('/')
            rows = []
            for row in xml(target).iter(N+'row'):
                cells = {}
                for cell in row.iter(N+'c'):
                    col = re.match('[A-Z]+', cell.get('r'))[0]
                    v = cell.findtext(N+'v', '').strip() or text(cell)
                    cells[col] = strings[int(v)] if cell.get('t') == 's' else v
                rows.append(cells)
            yield sheet.get('name'), rows


def mb_rows(raw, key):
    result, seen = [], set()
    cardiac = key == 'cardiac'
    unit = 'days' if cardiac else 'weeks'
    for sheet, rows in sheets(raw):
        name = MB_FILES[key][1][sheet]
        seen.add(sheet)
        header = next(i for i, r in enumerate(rows) if r.get('A','').startswith(
            'Level /' if cardiac else 'Regional Health Authority /'))
        if not any('wait time' in r.get('A','').lower() and unit in r['A'].lower() for r in rows[:header]):
            raise ValueError('Review Manitoba measure or units')
        periods = {}
        year = previous = None
        for col, month in sorted(rows[header+1].items()):
            if not month:
                continue
            year = int(rows[header].get(col) or year)
            m = list(calendar.month_name).index(month)
            order = year*12 + m
            if previous is not None and order != previous+1:
                raise ValueError('Nonconsecutive Manitoba month')
            previous = order
            periods[col] = (f'{year}-{m:02}', order)
        if len(periods) < 12:
            raise ValueError('Short Manitoba series')
        region = ''
        start = len(result)
        for r in rows[header+2:]:
            area = r.get('A','').split(' / ')[0].strip()
            facility = r.get('B','').split(' / ')[0].strip()
            if not any(r.get(c) for c in periods):
                break
            if cardiac:
                region, facility = 'Manitoba', area
            elif area.startswith('Manitoba'):
                region, facility = 'Total', 'Provincial'
            else:
                region = area or region
            if not region or not facility:
                raise ValueError('Missing Manitoba location or urgency group')
            for col, (period, order) in periods.items():
                v = r.get(col,'')
                if v and not re.fullmatch(r'\d+(?:\.\d+)?|(?:C/V|N/S)(?:\s*-.*)?',v):
                    raise ValueError('Review Manitoba suppression or value')
                result.append(dict(province='MB',procedure=name,region=region,facility=facility,
                    period=period,order=order,unit=unit,median=float(v) if v[:1].isdigit() else None,
                    median_raw=v,p90=None,completed=None,waiting=None,source_id='mb-'+key))
        if len(result) == start or not any(r['median'] is not None for r in result[start:]):
            raise ValueError('Empty Manitoba sheet')
    if seen != set(MB_FILES[key][1]):
        raise ValueError('Missing Manitoba procedure')
    return result


def qc_rows(raw, allow_blanks=False):
    grouped = {}
    rows = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),delimiter=';')
    if set(rows.fieldnames) != {'PeriodeAttente','Delais_d_attente','Region',*SPECIALTIES}:
        raise ValueError('Review Québec columns')
    for r in rows:
        match = re.fullmatch(r'(\d\d)(\d\d)-P(0[1-9]|1[0-3])',r['PeriodeAttente'])
        if not match or int(match[2]) != int(match[1])+1:
            raise ValueError('Review Québec fiscal period')
        period = f'20{match[1]}/{match[2]} P{match[3]}'
        code = r['Region']
        if not re.fullmatch('RSS[0-9]{2}',code):
            raise ValueError('Review Québec region')
        region = QC_REGIONS[int(code[3:])] + ' (' + code + ')'
        values = [None if allow_blanks and r[k]=='' else int(r[k]) for k in SPECIALTIES]
        known = [v for v in values if v is not None]
        if not known or min(known)<0 or (None not in values and sum(values[1:]) != values[0]):
            raise ValueError('Inconsistent Québec totals')
        bands = grouped.setdefault((period,region), [None]*3)
        i = BANDS.index(r['Delais_d_attente'])
        if bands[i] is not None:
            raise ValueError('Duplicate Québec band')
        bands[i] = values
    # Keep absent bands null. Each list is ordered as SPECIALTIES, including the source total.
    return [[period,region,*bands] for (period,region),bands in sorted(grouped.items())]


def collect(read, now, previous=None):
    records, sources = [], []
    for key,(page,_,definition) in MB_FILES.items():
        url = MB+'historical/'+key+'.xlsx'
        raw = read(url,key+'.xlsx')
        rows = mb_rows(raw,key)
        records.extend(rows)
        sources.append(dict(id='mb-'+key,title='Manitoba Health · '+page.replace('all_hipknee','hip and knee')+' surgery',
            url=url,page=MB+'surgical/'+page+'.html',retrieved_at=now,sha256=hashlib.sha256(raw).hexdigest(),
            rows=len(rows),definition=definition+' The workbook covers a rolling window. Confidential and no-service cells have no numeric wait.',
            licence='Contains information from the Government of Manitoba, licensed under the OpenMB Information and Data Use License (Manitoba.ca/OpenMB)',
            licence_url='https://www.gov.mb.ca/asset_library/en/legal/OpenMB-Information-Data-Use-Licence.pdf'))
    source,matrix = collect_quebec(read,now,previous)
    sources.append(source)
    return records,sources,matrix


def mirror_csv(raw):
    result=json.loads(raw)['result']
    records=result['records']
    if result['total'] != len(records) or result.get('total_was_estimated'):
        raise ValueError('Incomplete Québec mirror')
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=['PeriodeAttente','Delais_d_attente','Region',*SPECIALTIES],delimiter=';')
    writer.writeheader()
    for record in records:
        record.pop('_id')
        record['Delais_d_attente']=record.pop("Delais_d'attente")
        writer.writerow(record)
    return out.getvalue().encode()


def preserves_coverage(matrix, previous):
    # Older mirrors and partial replacement files must never displace more complete rows.
    def present(data):
        return {(p,r,i,j) for p,r,*bands in data for i,b in enumerate(bands)
                if b is not None for j,v in enumerate(b) if v is not None}
    return present(previous) <= present(matrix)


def retain(previous, reason):
    if previous is None:
        raise ValueError('Cannot seed Québec data. '+reason)
    source,matrix=previous
    if not matrix or source['rows'] != len(matrix)*len(SPECIALTIES):
        raise ValueError('Invalid previous Québec capture')
    warning=reason+' Showing the saved Québec edition through '+matrix[-1][0]+', retrieved '+source['retrieved_at'][:10]+'.'
    print('::warning::'+warning)
    return dict(source,retained=True,warning=warning),matrix


def collect_quebec(read,now,previous):
    try:
        meta = json.loads(read(QC_API,'qc'))['result']
    except OSError:
        return retain(previous,'The Québec catalogue could not be reached.')
    if meta['license_id']!='cc-by':
        raise ValueError('Review Québec licence')
    resource, = [r for r in meta['resources'] if r['url'].endswith('Chirurgie_ListeAttente.csv')]
    url = resource['url']
    if not url.startswith('https://www.msss.gouv.qc.ca/'):
        raise ValueError('Review Québec publisher URL')
    mirror=False
    try:
        raw = read(url,'q.csv')
    except OSError as error:
        reason='The Québec ministry download returned HTTP '+str(error.code)+'.' if hasattr(error,'code') else 'The Québec ministry download could not finish.'
        url=QC+'api/3/action/datastore_search?resource_id='+resource['id']+'&limit=10000'
        try:
            raw=read(url,'ds')
        except OSError:
            return retain(previous,reason+' The provincial mirror could not be reached.')
        mirror=True
    matrix = qc_rows(mirror_csv(raw) if mirror else raw, allow_blanks=mirror)
    if previous and not preserves_coverage(matrix,previous[1]):
        label=reason+' The provincial mirror' if mirror else 'The new ministry file'
        return retain(previous,label+' omits previously published data'+(' and ends at '+matrix[-1][0] if matrix else '')+'.')
    if mirror and previous and matrix[-1][0]==previous[1][-1][0] and matrix!=previous[1]:
        return retain(previous,reason+' The same-period mirror differs from the saved edition.')
    if len(matrix)<1000 or len({r[1] for r in matrix})<16:
        raise ValueError('Short Québec history')
    source=dict(id='qc',mirror=mirror,title='Québec · Ministère de la Santé et des Services sociaux, SIMASS',
        page=QC+'dataset/'+QC_SLUG,url=url,retrieved_at=now,sha256=hashlib.sha256(raw).hexdigest(),
        rows=len(matrix)*len(SPECIALTIES),licence='Chirurgies – Portrait de la liste d’attente. CC BY 4.0. CoolCode translated labels and regrouped published counts.',
        licence_url='https://creativecommons.org/licenses/by/4.0/',
        definition='Each fiscal period shows the operating room queue at period end. Waiting starts at the decision to operate. Québec has 13 periods per fiscal year. The same case may appear in several periods. Cardiac and vascular coverage is partial. Other procedures include non-surgical procedures under general anaesthesia.')
    return source,matrix
