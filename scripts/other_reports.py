"""Separate Alberta fiscal, Saskatchewan monthly/quarterly and Ontario queue measures."""
import csv
from datetime import datetime, timedelta
import hashlib
import io
import json
import re
import subprocess

from atlantic import one, table_rows

AB = 'https://open.alberta.ca/'
SK = 'https://www.saskatchewan.ca/residents/health/accessing-health-care-services/surgery/surgical-performance-and-wait-times'
TABLEAU = 'https://public.tableau.com/views/'
ON = 'https://fao-on.org/en/report/health-2023/'
MONTHLY = 'All surgeries by month'
QUARTERLY = 'All surgeries by quarter and hospital area'
INFO = {
    'ab': dict(title='Alberta Hospital and Surgical Health Services annual report',
               page=AB+'publications/3111-0797', url=AB+'publications/3111-0797',
               licence='Contains information licensed under the Open Government Licence – Alberta.',
               licence_url=AB+'licence',
               definition='Fiscal years start in April. The clock runs from ready to treat until surgery. The priority procedure table reports weeks. Cancer categories use days and cover adults at adult facilities. Breast includes reconstruction. Cancer volumes can include cases without valid wait dates.'),
    'sk': dict(title='Saskatchewan Surgical Registry', page=SK, url=SK,
               licence='Government of Saskatchewan. Selected statistics for non-commercial use.',
               licence_url='https://www.saskatchewan.ca/copyright',
               definition='Days from booking to surgery, excluding days unavailable. All specialties and emergencies are included. Most endoscopy is excluded. Monthly waits cover the province. Quarterly results group hospitals by area and include the queue at quarter end. Official charts roll forward.'),
    'on': dict(title='Ontario historical surgical queues · Financial Accountability Office of Ontario',
               page=ON, url=ON+'#tabA-2',
               licence='Selected figures from Ontario Health Sector Spending Plan Review, Table A-2, based on Ontario Health data. © King’s Printer for Ontario, 2023.',
               definition='Historical average number on the surgical waiting list for each service. The first three years cover January to December. The 2022 average covers January to September only. These counts cannot tell you how many days someone waited.'),
}


def pdf(raw):
    if not raw.startswith(b'%PDF-'):
        raise ValueError('Expected a public PDF report')
    try:
        return subprocess.run(['pdftotext','-layout','-','-'], input=raw, capture_output=True,
                              check=True, timeout=60).stdout.decode()
    except subprocess.SubprocessError as exc:
        raise ValueError('Could not read public report') from exc


def count(s):
    return int(one(r'^([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)$', s).replace(',', ''))


def base(code, name, region, period, order, url):
    return dict(province=code.upper(), procedure=name, region=region,
                facility='Provincial' if region=='Total' else 'Hospital area',
                period=period, order=order, source_id=code, report=url)


def waits(code, name, region, period, order, url, unit, median, high, completed=None, waiting=None):
    if not 0 <= median <= high:
        raise ValueError('Invalid wait percentiles')
    return dict(base(code,name,region,period,order,url), unit=unit, median=median, p90=high,
                completed=completed, waiting=waiting)


def ontario(get):
    text=get(ON,'on-report').decode()
    table=one(r'<table\b[^>]*id="tabA-2"[^>]*>(.*?)</table>', text)
    headings,*rows=table_rows(table)
    if ('Average surgical waitlist by service area' not in table or 'January to September for 2022' not in table
            or headings[:5]!=['Service Area','2019','2020','2021','2022'] or len(rows)<20):
        raise ValueError('Review Ontario archive headings and coverage')
    for row in rows:
        if len(row)!=6 or not row[0]:
            raise ValueError('Incomplete Ontario service')
        name='All services' if row[0]=='Total' else row[0]
        for year,value in zip(headings[1:5],row[1:5]):
            period=('Jan–Sep ' if year=='2022' else 'Jan–Dec ')+year
            yield dict(base('on',name,'Total',period,int(year),ON+'#tabA-2'),
                       unit='people', average_waiting=count(value))


def sk_months(text):
    values={}
    for row in csv.DictReader(io.StringIO(text)):
        month=datetime.strptime(row['Month of month_end_date'],'%B %Y')
        key=row['Measure Names']
        pair=values.setdefault(month,{})
        if key in pair or key not in ('Median','90th percentile'):
            raise ValueError('Unexpected Saskatchewan measure')
        pair[key]=float(one(r'^([0-9]+(?:[.][0-9]+)?)$',row['Measure Values']))
    if len(values)<200:
        raise ValueError('Short Saskatchewan history')
    previous=None
    for month,pair in sorted(values.items()):
        if len(pair)!=2 or (previous and month.year*12+month.month!=previous+1):
            raise ValueError('Missing Saskatchewan month or percentile')
        previous=month.year*12+month.month
        yield waits('sk',MONTHLY,'Total',month.strftime('%b %Y'),month.year*100+month.month,
                    TABLEAU+'Mediantrend/Pctldash?:showVizHome=no','days',pair['Median'],pair['90th percentile'])


def sk_areas(text):
    flat=' '.join(text.split())
    start,end,asof=one(r'procedures performed (\w+ \d{4}) to (\w+ \d{4}) and patients waiting on (\d+-\w+-\d{4})',flat)
    a,b=[datetime.strptime(v,'%b %Y') for v in (start,end)]
    last=datetime.strptime(asof,'%d-%b-%Y')
    if (a.year!=b.year or b.month!=a.month+2 or last.strftime('%b %Y')!=end
            or (last+timedelta(days=1)).day!=1 or '90th percentile' not in flat
            or 'Median wait' not in flat or 'All Surgeries' not in flat):
        raise ValueError('Review Saskatchewan reporting period or measures')
    period=a.strftime('%b')+'–'+end
    rows=[]
    for line in text.splitlines():
        parts=line.split()
        if not parts or not re.fullmatch(r'\d\d',parts[0]) or not parts[-1].endswith('%'):
            continue
        name=' '.join(parts[1:-5])
        done,med,high,waiting=map(count,parts[-5:-1])
        rows.append(waits('sk',QUARTERLY,name,period,b.year*100+b.month,
                          TABLEAU+'Percentile3mth/pctldash?:showVizHome=no','days',med,high,done,waiting))
    totals=[r for r in rows if r['region']=='Total']
    if len(rows)<7 or len(totals)!=1:
        raise ValueError('Incomplete hospital area report')
    for key in ('completed','waiting'):
        if sum(r[key] for r in rows)!=2*totals[0][key]:
            raise ValueError('Hospital areas do not reconcile')
    return rows


def saskatchewan(get):
    months=list(sk_months(get(TABLEAU+'Mediantrend/Pctldash.csv?:showVizHome=no','sk-months').decode('utf-8-sig')))
    areas=sk_areas(pdf(get(TABLEAU+'Percentile3mth/pctldash.pdf?:showVizHome=no','sk-areas')))
    if months[-1]['order']<areas[0]['order']:
        raise ValueError('Monthly report predates area report')
    return months+areas


def ab_rows(text,url,latest):
    flat=' '.join(text.replace('–','-').split())
    priority=one(r'wait times in weeks for priority surgical procedures \(hip, knee, and cataract\)(.*?)Source: Health Shared Services',flat)
    cancer=one(r'wait times in days for the top five cancer surgery categories 1 (.*?)Top five cancer surgery results',flat)
    years=[f'{y}-{str(y+1)[-2:]}' for y in range(latest-4,latest+1)]
    for section in (priority,cancer):
        if years[-1] not in section or ' '.join(years[:-1]) not in section:
            raise ValueError('Review Alberta reporting years')
    numbers=r'((?:[\d.,]+ ){4}[\d.,]+)'
    for label in ('Hip Replacement','Knee Replacement','Cataract'):
        med,high=one(re.escape(label)+' '+numbers+' Median '+re.escape(label)+' '+numbers+' 90th percentile',priority)
        name=label if label!='Cataract' else 'Cataract Surgery'
        for year,m,h in zip(years,med.split(),high.split()):
            yield waits('ab',name,'Total',year,int(year[:4]),url,'weeks',float(m),float(h))
    for label in ('Bladder','Breast','Colorectal','Lung','Prostate'):
        med,high,vol=one('Median '+numbers+' 90th '+label+' '+numbers+' percentile Volume '+numbers,cancer)
        for year,m,h,n in zip(years,med.split(),high.split(),vol.split()):
            yield waits('ab',label+' cancer surgery','Total',year,int(year[:4]),url,'days',count(m),count(h),count(n))


def alberta(get):
    package=json.loads(get(AB+'api/3/action/package_show?id=3111-0797','ab-index'))['result']
    if package['license_id']!='OGLA':
        raise ValueError('Review Alberta licence')
    reports=[]
    for item in package['resources']:
        url=item['url']
        match=re.fullmatch(re.escape(AB)+r'dataset/[^/]+/resource/[^/]+/download/hshs-annual-report-(20\d\d)-(20\d\d)\.pdf',url)
        if not match or int(match[2])!=int(match[1])+1:
            raise ValueError('Review Alberta annual report inventory')
        reports.append((int(match[1]),url))
    year,url=max(reports)
    return ab_rows(pdf(get(url,'ab-report')),url,year)


def capture(code,get,now,prior=None):
    digests={}
    def read(url,key):
        raw=get(url,key)
        digests[url]=hashlib.sha256(raw).hexdigest()
        return raw
    def key(row):
        return row['procedure'],row['region'],row['order']
    try:
        fresh=list({'ab':alberta,'sk':saskatchewan,'on':ontario}[code](read))
        rows={key(r):dict(r,retrieved_at=now) for r in fresh}
        if not fresh or len(rows)!=len(fresh):
            raise ValueError('Empty or duplicate results')
        first={name:min(r['order'] for r in fresh if r['procedure']==name)
               for name in {r['procedure'] for r in fresh}}
        for old in prior[1] if prior else []:
            if key(old) in rows:
                continue
            rolling=code=='ab' or (code=='sk' and old['procedure']==QUARTERLY)
            if not rolling or old['order']>=first[old['procedure']]:
                raise ValueError('Source lost previously published results')
            rows[key(old)]=old
    except (OSError,ValueError,KeyError,csv.Error) as exc:
        if not prior or not prior[1] or prior[0]['rows']!=len(prior[1]):
            raise
        print('::warning::',code,'keeping last verified edition',type(exc).__name__,str(exc)[:150])
        return dict(prior[0],retained=True,attempted_at=now,
                    warning='The '+now[:10]+' check could not verify a complete update. Showing the last verified capture from '+prior[0]['retrieved_at'][:10]+'.'),prior[1]
    source=dict(INFO[code],id=code,rows=len(rows),retrieved_at=now,checked_at=now,attempted_at=now,
                retained=False,warning=None,report_hashes=digests,
                sha256=hashlib.sha256(''.join(digests.values()).encode()).hexdigest())
    return source,list(rows.values())
