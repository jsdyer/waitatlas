"""Static procedure pages are generated from the exact browser capture."""
import json,re,unicodedata,csv,io
from html import escape as h
from urllib.parse import urlencode

def slug(text):return re.sub('[^a-z0-9]+','-',unicodedata.normalize('NFKD',text).encode('ascii','ignore').decode().lower()).strip('-')
def value(n,unit):return 'Not published / suppressed' if n is None else f'{n:,} people' if unit=='people' else f'{n:g} {unit}'
def source_html(s):
    licence=h(s['licence'])
    if s.get('licence_url'):
        licence='<a href="'+h(s['licence_url'])+'">'+licence+'</a>'
    notice='<p class="notice">'+h(s['warning'])+'</p>' if s.get('warning') else ''
    check=s.get('independent_check')
    if check and check['sha256']==s['sha256']:
        stamp=check['at'][:16].replace('T',' ')
        notice+='<p>A separate ministry download on '+h(stamp)+' UTC matched the saved file and all queue results through '+h(check['through'])+'.</p>'
    report='' if s['url']==s['page'] else ' · <a href="'+h(s['url'])+'">Source download</a>'
    return '<article class="source"><h3>'+h(s['title'])+'</h3>'+notice+'<p>'+h(s['definition'])+'</p><p>Source updated '+h(s.get('resource_updated')or'not supplied')+' · Retrieved '+h(s['retrieved_at'][:10])+'</p><p>'+licence+'</p><a href="'+h(s['page'])+'">Official source</a>'+report+'</article>'

def fields(province):
    if province=='ON':return [('average_waiting','Average number waiting')]
    return [('median','Median')] + ([] if province=='MB' else [('p90','90th percentile')])

def card(row):
    waits=''.join('<p>'+label+' · '+h(value(row[key],row['unit']))+'</p>' for key,label in fields(row['province']))
    heading=row['facility']
    scope=row['region']
    if row['province']=='NL':
        heading,scope=scope,'Historical zone report'
    if row['province']=='NB':
        heading,scope='New Brunswick','Province-wide'
    if row['province'] in ('AB','ON','SK'):
        heading={'AB':'Alberta','ON':'Ontario','SK':'Saskatchewan'}[row['province']] if scope=='Total' else scope
        scope='Historical waiting list' if row['province']=='ON' else 'Province-wide' if scope=='Total' else 'Hospital area'
    if row.get('waiting') is not None:
        waits+='<p>Waiting at period end · '+f"{int(row['waiting']):,}"+'</p>'
    if row.get('completed') is not None:
        waits+='<p>Completed cases · '+f"{int(row['completed']):,}"+'</p>'
    if row.get('report'):
        label={'NB':'Latest hospital breakdown','AB':'Provincial annual report (PDF)','SK':'Provincial chart','ON':'Historical source table'}.get(row['province'],'Official quarterly report')
        waits+='<a href="'+h(row['report'])+'">'+label+'</a>'
    return '<article class="record"><h3>'+h(heading)+'</h3><p>'+h(scope+' · '+row['period'])+'</p>'+waits+'</article>'

def history_table(timeline,province):
    if not timeline:
        return '<p>This source has no province-wide median for this procedure. Select a facility in the explorer to see its history.</p>'
    headings=''.join('<th>'+label+'</th>' for key,label in fields(province))
    body=''
    for row in timeline:
        values=''.join('<td>'+h(value(row[key],row['unit']))+'</td>' for key,label in fields(province))
        body+='<tr><td>'+h(row['period'])+'</td>'+values+'</tr>'
    return '<div class="table-scroll"><table><thead><tr><th>Source period</th>'+headings+'</tr></thead><tbody>'+body+'</tbody></table></div>'

def bc_guide(current, whole):
    """Compare like-for-like regional medians and link to the matching histories."""
    summary = ''
    if len(whole) == 1:
        row = whole[0]
        if row['median'] is not None and row['p90'] is not None:
            summary = (f"Across BC, half of completed scheduled cases waited about {value(row['median'], row['unit'])} "
                       f"or less. About 90% waited {value(row['p90'], row['unit'])} or less.")
    regional = [r for r in current if r['facility'] == 'All Facilities' and r['region'] != 'All Health Authorities']
    facilities = [r for r in current if r['facility'] != 'All Facilities']
    peak = max([r['median'] or 0 for r in regional] + [1])
    def history(row):
        query = urlencode({key: row[key] for key in ('province', 'procedure', 'region', 'facility', 'period')})
        return '../../?' + h(query) + '#search'
    parts = ['<section class="bc-comparison"><h2>Compare health authorities</h2>',
             '<p>Bars show median waits on a common scale from zero. The wait starts when the health authority receives the booking form. Choose a region to see its history.</p>']
    for r in regional:
        bar = '' if r['median'] is None else f'<span class="track" aria-hidden="true"><i style="width:{100*r["median"]/peak:.2f}%"></i></span>'
        parts.append('<a class="region-link" href="'+history(r)+'"><span>'+h(r['region'])+'</span><strong>'+
                     h(value(r['median'], r['unit']))+'</strong>'+bar+'</a>')
    if facilities:
        parts.append('<details><summary>Find a facility and open its history</summary><ul>')
        for r in facilities:
            parts.append('<li><a href="'+history(r)+'">'+h(r['facility'])+'</a> · '+h(r['region'])+'</li>')
        parts.append('</ul></details>')
    parts.append('<a href="#provincial-history">Jump to provincial history</a></section>')
    return summary, ''.join(parts)


def generate(stage,tool):
    data=json.loads((stage/'data/index.json').read_text());config=json.loads((stage/'config.json').read_text());sources={s['id']:s for s in data['sources']};links=[];urls=['https://coolcode.ca'+tool['url']];initial=''
    related='<p>'+''.join('<a href="'+h(x['url'])+'">'+h(x['title'])+'</a> · 'for x in config['related'])+'<a href="https://coolcode.ca/field-notes/provincial-records-without-false-equivalence/">Reading provincial records</a></p>'
    for province,procedure in config['guides']:
        entry=next((x for x in data['procedures']if x['province']==province and x['procedure']==procedure),None)
        if not entry:raise ValueError('Configured guide has no data: '+province+' '+procedure)
        rows=json.loads((stage/'data/procedures'/(entry['file']+'.json')).read_text());latest=max(r['order']for r in rows);current=[r for r in rows if r['order']==latest];current.sort(key=lambda r:(r['facility']not in ['All Facilities','Provincial'],r['facility'],r['region']));whole=[r for r in current if r['facility']in ['All Facilities','Provincial']and r['region']in ['All Health Authorities','Total']];current_period=current[0]['period'];route=slug(province+'-'+procedure);folder=stage/'procedures'/route;folder.mkdir(parents=True)
        title=procedure+' wait times in '+config['provinces'][province];url='https://coolcode.ca'+tool['url']+'procedures/'+route+'/'
        if province==config['default_province']and procedure==config['default_procedure']:initial=''.join(card(r)for r in whole)
        timeline=[r for r in rows if r['facility']in ['All Facilities','Provincial']and r['region']in ['All Health Authorities','Total']];timeline.sort(key=lambda r:r['order'],reverse=True)
        if province=='NL':
            title=procedure+' wait times in Newfoundland and Labrador (historical)'
        if province=='ON':
            title=procedure+' waiting list size in Ontario (historical)'
        if province=='SK':
            title='Saskatchewan surgical waits by '+('month' if 'month' in procedure else 'hospital area')
        explorer='../../?'+urlencode({'province':province,'procedure':procedure})+'#search'
        history='<h2 id="provincial-history">Provincial history</h2>'+history_table(timeline,province)
        if province=='NL':
            history='<p>The province reports separate zones here. Choose a zone in the explorer to see its history.</p>'
        notice='These records describe past waits. Your appointment can differ. Missing values may be suppressed or unavailable. Provincial, regional and facility results overlap.'
        if province=='ON':
            notice='These historical averages count people waiting. The 2022 figure covers January to September. <a href="https://www.ontariohealth.ca/system/reporting/wait-times">Look up current waits at Ontario Health</a>.'
        summary, comparison = bc_guide(current, whole) if province == 'BC' else ('', '')
        description = title+'. '+('Zone results from ' if province=='NL' else 'Published results from ')+current_period+' with reporting dates and official sources.'
        if province == 'BC':
            source = sources[current[0]['source_id']]
            notice += ' <a href="' + h(source['page']) + '">Check the BC source</a>.'
        if summary:
            description = title+' · '+current_period+'. '+summary
        body=(
            '<h1>'+h(title)+'</h1><p>Latest period in this capture · '+h(current_period)+'</p>'
            + ('<p class="intro">'+h(summary)+'</p>' if summary else '')
            + '<p class="notice">'+notice+'</p>'
            '<div class="actions"><a href="'+h(explorer)+'">Explore locations and periods</a>'
            '<a href="history.csv">Download the captured history</a></div>'
            +comparison+'<h2>Latest source results</h2><div class="results">'+''.join(card(r) for r in current)+'</div>'
            +history+'<h2>Source definitions and dates</h2>'
            +''.join(source_html(sources[k]) for k in sorted({r['source_id'] for r in rows}))+related
        )
        page='<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+h(title)+' · Wait Atlas</title><meta name="description" content="'+h(description,quote=True)+'"><link rel="canonical" href="'+url+'"><link rel="stylesheet" href="../../style.css"><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></head><body data-tool-id="'+tool['id']+'"><header><a href="../../">Wait Atlas</a><a href="https://coolcode.ca/">CoolCode</a></header><main><p data-coolcode-commitments>No account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></p>'+body+'</main></body></html>'
        (folder/'index.html').write_text(page);links.append('<li><a href="./procedures/'+route+'/">'+h(title)+'</a> · '+h(current_period)+'</li>');urls.append(url)
        out=io.StringIO();columns=list(rows[0]);writer=csv.DictWriter(out,fieldnames=columns);writer.writeheader()
        for r in rows:writer.writerow({k:("'"+str(v)if re.match(r'^\s*[=+@-]',str(v))else v)for k,v in r.items()})
        (folder/'history.csv').write_text('\ufeff'+out.getvalue())
    page=stage/'index.html';text=page.read_text().replace('<!-- guide-links -->','<ul class="guide-list">'+''.join(links)+'</ul>').replace('<!-- sources -->',''.join(source_html(s)for s in data['sources'])).replace('<!-- related -->',related).replace('<!-- initial-result -->',initial).replace('<!-- capture-summary -->','<p>'+f"{data['record_count']:,}"+' dated results across '+str(data['procedure_count'])+' provincial series. Collection run '+h(data['checked_at'][:10])+'. Each result shows its own reporting period and retrieval date.</p>');page.write_text(text)
    (stage/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+h(url)+'</loc></url>'for url in urls)+'</urlset>')
