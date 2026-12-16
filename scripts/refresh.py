"""Collect selected public provincial aggregates. No patient-level data or CIHI reuse."""
from pathlib import Path
from datetime import datetime,timezone
import atlantic,other_reports
from provinces import collect,SPECIALTIES
import argparse,csv,io,json,hashlib,re,urllib.request,zipfile,xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
BC='https://catalogue.data.gov.bc.ca/api/3/action/package_show?id=bc-surgical-wait-times'
NS='https://data.novascotia.ca/api/v3/views/wu5w-qxki/export.csv'
COUNT_URL = "https://data.novascotia.ca/resource/wu5w-qxki.json?$select=count(*)"


def expected_rows(raw):
    entry, = json.loads(raw)
    n = str(entry["count"])
    if not n.isascii() or not n.isdecimal() or int(n) <= 0:
        raise ValueError("Invalid Nova Scotia source count")
    return int(n)


def require_complete(actual, expected):
    if expected is not None and actual != expected:
        raise ValueError(f"Nova Scotia CSV incomplete or changed. Expected {expected} rows, received {actual}.")


NS_META='https://data.novascotia.ca/api/views/wu5w-qxki.json'
N='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'

def fetch(url,limit=40_000_000):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CoolCode WaitAtlas (+https://coolcode.ca/waitatlas/)'}),timeout=90)as r:data=r.read(limit+1)
    if len(data)>limit:raise ValueError('Source larger than configured bound')
    return data

def xlsx(raw):
    with zipfile.ZipFile(io.BytesIO(raw))as z:
        strings=[''.join(t.text or ''for t in item.iter(N+'t'))for item in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml'in z.namelist()else[]
        header=None
        with z.open('xl/worksheets/sheet1.xml')as stream:
            for event,row in ET.iterparse(stream,events=['end']):
                if row.tag!=N+'row':continue
                values={}
                for cell in row:
                    col=re.match('[A-Z]+',cell.attrib['r']).group();value=cell.find(N+'v');value=value.text if value is not None else ''.join(t.text or ''for t in cell.iter(N+'t'))
                    if cell.attrib.get('t')=='s':value=strings[int(value)]
                    values[col]=value or ''
                if header is None:header=values
                else:yield {name:values.get(col,'')for col,name in header.items()}
                row.clear()

def number(value):
    raw=str(value if value is not None else '').strip()
    try:n=float(raw)
    except ValueError:return None
    if n<0 or n!=n or n==float('inf'):raise ValueError('Invalid wait-time value')
    return round(n,6)

def bc_rows(rows,source_id):
    required={'FISCAL_YEAR','QUARTER','HEALTH_AUTHORITY','HOSPITAL_NAME','PROCEDURE_GROUP','WAITING','COMPLETED','PERCENTILE_COMP_50TH','PERCENTILE_COMP_90TH'}
    result=[]
    for r in rows:
        if not required.issubset(r):raise ValueError('BC spreadsheet schema changed')
        if not re.fullmatch(r'20\d{2}/\d{2}',r['FISCAL_YEAR']) or not re.fullmatch('Q[1-4]',r['QUARTER']):raise ValueError('Unrecognized BC reporting period')
        row={'province':'BC','procedure':r['PROCEDURE_GROUP'],'facility':r['HOSPITAL_NAME'],'region':r['HEALTH_AUTHORITY'],'period':r['FISCAL_YEAR']+' '+r['QUARTER'],'order':int(r['FISCAL_YEAR'][:4])*10+int(r['QUARTER'][1]),'unit':'weeks','source_id':source_id,'consult_median':None,'consult_p90':None}
        for key,column in [('median','PERCENTILE_COMP_50TH'),('p90','PERCENTILE_COMP_90TH'),('waiting','WAITING'),('completed','COMPLETED')]:row[key]=number(r[column]);row[key+'_raw']=r[column]
        result.append(row)
    return result

def ns_rows(rows, expected=None):
    rows = list(rows)
    require_complete(len(rows), expected)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("Incomplete wait time row")
    result=[];excluded=0
    for r in rows:
        if not {'Period','Procedure','Facility','Surgery_Median','Surgery_90th','Consult_Median','Consult_90th'}.issubset(r):raise ValueError('NS CSV schema changed')
        match=re.fullmatch(r'(20\d{2})_q([1-4])',r['Period'])
        if not match or r.get('Provider'):excluded+=1;continue
        row={'province':'NS','procedure':r['Procedure'].strip(),'facility':r['Facility'].strip(),'region':r['Zone'].strip(),'period':match[1]+' Q'+match[2],'order':int(match[1])*10+int(match[2]),'unit':'days','source_id':'ns','waiting':None,'completed':None,'waiting_raw':'','completed_raw':''}
        for key,column in [('median','Surgery_Median'),('p90','Surgery_90th'),('consult_median','Consult_Median'),('consult_p90','Consult_90th')]:
            raw = r[column]
            # The v3 full CSV formats thousands, e.g. "1,241". Preserve the
            # previous numeric representation and leave suppression codes alone.
            if re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?', raw.strip()):
                raw = raw.replace(',', '')
            row[key] = number(raw)
            row[key+'_raw'] = raw
        result.append(row)
    return result,excluded

def main(cache=None):
    now=datetime.now(timezone.utc).isoformat();package=json.loads((cache/'bc-waits').read_bytes()if cache else fetch(BC))['result']
    if package.get('license_id')!='2':raise ValueError('Review BC source licence')
    resources=[r for r in package['resources']if 'quarterly' in r['name'].lower()]
    if len(resources)!=2:raise ValueError('Review changed quarterly resource inventory')
    records=[];sources=[]
    for i,r in enumerate(resources):
        source_id='bc-interim'if 'interim'in r['name'].lower()else'bc-historical'
        raw=(cache/('bc-waits-2.xlsx'if source_id=='bc-interim'else'bc-waits-0.xlsx')).read_bytes()if cache else fetch(r['url'])
        rows=bc_rows(xlsx(raw),source_id)
        if len(rows)<1000:raise ValueError('BC capture unexpectedly small')
        records.extend(rows);sources.append({'id':source_id,'title':r['name'],'url':r['url'],'page':'https://catalogue.data.gov.bc.ca/dataset/bc-surgical-wait-times','resource_updated':r.get('last_modified'),'retrieved_at':now,'sha256':hashlib.sha256(raw).hexdigest(),'licence':'Open Government Licence – British Columbia','rows':len(rows),'definition':'Weeks from the health authority receiving the booking form to scheduled surgery; unscheduled surgery excluded. Volumes below five and corresponding waits are suppressed. Fiscal quarters begin in April.'})
    expected = None if cache else expected_rows(fetch(COUNT_URL))
    raw=(cache/'ns-waits.csv').read_bytes()if cache else fetch(NS);meta=json.loads((cache/'ns-waits-meta').read_bytes()if cache else fetch(NS_META));rows,excluded=ns_rows(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''), strict=True), expected)
    if len(rows)<100:raise ValueError('NS capture unexpectedly small')
    records.extend(rows);sources.append({'id':'ns','title':'Nova Scotia Surgical Wait Times','url':NS,'page':'https://data.novascotia.ca/Health-and-Wellness/Surgical-Wait-Times/wu5w-qxki','resource_updated':datetime.fromtimestamp(meta['rowsUpdatedAt'],timezone.utc).isoformat(),'retrieved_at':now,'sha256':hashlib.sha256(raw).hexdigest(),'licence':'Open Government Licence – Nova Scotia','rows':len(rows),'coverage':meta['metadata']['custom_fields']['Detailed Metadata'].get('Time Period Coverage'),'excluded_rolling_or_provider_rows':excluded,'definition':'Days from decision to surgery, excluding emergencies and patient-unavailable days. Consult waits are a separate referral-to-consult measure for patients who needed surgery. Rolling/provider rows are excluded from this dated facility trend explorer.'})
    out=ROOT/'web/data'
    saved={}
    previous=None
    if (out/'index.json').exists():
        saved=json.loads((out/'index.json').read_text())
        qc=next((s for s in saved['sources'] if s['id']=='qc'),None)
        if qc:
            previous=(qc,json.loads((out/'procedures/quebec.json').read_text()))
    added,extra,matrix=collect(lambda url,name:(cache/name).read_bytes() if cache else fetch(url),now,previous)
    records.extend(added)
    sources.extend(extra)
    for source in sources:
        source.update(checked_at=source['retrieved_at'],attempted_at=now)
        source.setdefault('retained',False)
        source.setdefault('warning',None)
    for reports in (atlantic,other_reports):
        add_reports(reports,out,saved,records,sources,lambda url,name:(cache/name).read_bytes() if cache else fetch(url),now)
    publish(out,records,sources,matrix,now)

def add_reports(reports,out,saved,records,sources,get,now):
    for code in reports.INFO:
        source=next((s for s in saved.get('sources',[]) if s['id']==code),None)
        prior=None
        if source:
            old=[]
            for entry in saved['procedures']:
                if entry['province']==code.upper():
                    old.extend(json.loads((out/'procedures'/(entry['file']+'.json')).read_text()))
            prior=(source,old)
        updated,rows=reports.capture(code,get,now,prior)
        sources.append(updated)
        records.extend(rows)

def publish(out,records,sources,matrix,now):
    groups={};keys=set()
    for row in records:
        key=tuple(row[k]for k in ['province','procedure','facility','region','period'])
        if key in keys:raise ValueError('Overlapping source rows require review, not double counting')
        keys.add(key);groups.setdefault((row['province'],row['procedure']),[]).append(row)
    out.mkdir(exist_ok=True);folder=out/'procedures';folder.mkdir(exist_ok=True);index=[]
    for (province,procedure),rows in sorted(groups.items()):
        key=hashlib.sha256((province+'|'+procedure).encode()).hexdigest()[:20];rows.sort(key=lambda r:(r['order'],r['facility'],r['region']));(folder/(key+'.json')).write_text('[\n'+',\n'.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))for r in rows)+'\n]\n');index.append({'province':province,'procedure':procedure,'file':key,'rows':len(rows),'latest_period':max(rows,key=lambda r:r['order'])['period']})
    (folder/'quebec.json').write_text('[\n'+',\n'.join(json.dumps(r,ensure_ascii=False,separators=(',',':')) for r in matrix)+'\n]\n')
    for column,procedure in enumerate(SPECIALTIES.values()):
        index.append(dict(province='QC',procedure=procedure,file='quebec',column=column,rows=len(matrix),latest_period=matrix[-1][0]))
    count=sum(item['rows'] for item in index)
    status={'schema':2,'retained_sources':[s['id'] for s in sources if s['retained']],'checked_at':now,'record_count':count,'procedure_count':len(index),'sources':sources,'procedures':index}
    (out/'index.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n');(out/'status.json').write_text(json.dumps({k:v for k,v in status.items()if k!='procedures'},ensure_ascii=False,indent=2)+'\n');print(count,'dated series rows;',len(index),'province/procedure series')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source-cache',type=Path);args=parser.parse_args();main(args.source_cache)
