import {measure, shown, selection, csv, bands, queueRows} from './model.mjs';
const $ = id => document.getElementById(id);
function el(tag, text) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
}
let index, config, rows = [], token = 0;
const cache = new Map();
function options(id, values, preferred) {
  $(id).replaceChildren(...values.map(([value,label]) => new Option(label,value)));
  if (values.some(v => v[0] === preferred)) $(id).value = preferred;
  $(id).disabled = values.length < 2;
}
function procedures(preferred) {
  const list = index.procedures.filter(p => p.province === $('province').value);
  options('procedure',list.map(p => [p.procedure,p.procedure]),preferred);
}
function facilities(preferred) {
  const whole = ['All Facilities','Provincial','All Cardiac Surgery Combined (in days)'];
  const list = [...new Set(rows.filter(r => r.region === $('region').value).map(r => r.facility))];
  list.sort((a,b) => Number(whole.includes(b))-Number(whole.includes(a)) || a.localeCompare(b));
  options('facility',list.map(f => [f,f]),preferred);
}
function trend() {
  return selection(rows,{facility:$('facility').value, region:$('region').value}).sort((a,b)=>a.order-b.order);
}
function periods(preferred) {
  options('period',trend().reverse().map(r=>[r.period,r.period]),preferred);
  render();
}
async function load(params={}) {
  const generation = ++token;
  const province = $('province').value, queue = province === 'QC';
  const entry = index.procedures.find(p => p.province === province && p.procedure === $('procedure').value);
  $('period-controls').hidden = true;
  $('message').textContent = 'Loading the published history…';
  $('share-status').textContent = '';
  $('procedure-label').textContent = queue ? 'Specialty' : province === 'ON' ? 'Surgical service' : province === 'SK' ? 'Report' : 'Procedure';
  for (const id of ['region','facility','period','kind','export','share']) $(id).disabled = true;
  for (const id of ['summary','history','chart','definition','source-date','chart-note']) $(id).replaceChildren();
  try {
    if (!cache.has(entry.file)) {
      const response = await fetch('./data/procedures/'+entry.file+'.json');
      if (!response.ok) throw Error('Missing procedure file');
      cache.set(entry.file,await response.json());
    }
    if (generation !== token) return;
    const data = cache.get(entry.file);
    rows = queue ? queueRows(data,entry) : data;
    const whole = ['All Health Authorities','Total'];
    const regions = [...new Set(rows.map(r=>r.region))].sort((a,b)=>Number(whole.includes(b))-Number(whole.includes(a))||a.localeCompare(b));
    options('region',regions.map(v=>[v,v]),params.region || (queue?'Montréal (RSS06)':undefined));
    $('facility').parentElement.hidden = ['QC','NB','NL','AB','ON','SK'].includes(province);
    $('region').parentElement.hidden = ['NB','AB','ON'].includes(province) || (province === 'SK' && regions.length === 1);
    $('facility-label').textContent = rows[0].source_id === 'mb-cardiac' ? 'Surgery or urgency group' : 'Facility or aggregate';
    facilities(params.facility);
    $('kind').parentElement.hidden = province !== 'NS';
    $('kind').disabled = province !== 'NS';
    $('kind').value = province === 'NS' && params.kind === 'consult' ? 'consult' : 'surgery';
    periods(params.period);
    $('export').disabled = $('share').disabled = false;
  } catch {
    if (generation === token) $('message').textContent = 'This history could not load. Try another selection or open the procedure guides and official sources below.';
  }
}
function render() {
  const history = trend(), facility = $('facility').value, region = $('region').value;
  const period = $('period').value, kind = $('kind').value;
  const row = history.find(r=>r.period===period), province = row.province;
  const queue = province === 'QC', mb = province === 'MB';
  const archive = province === 'ON';
  const fields = archive ? [['average_waiting','Average number waiting']] : queue ? bands : [['median','Median (50%)'], ...(mb ? [] : [['p90','90th percentile']])];
  const values = r => queue || archive ? r : measure(r,kind);
  const display = (r,key) => {
    const v = values(r)[key];
    if (queue || archive) return v == null ? 'No published value' : v.toLocaleString('en-CA');
    if (mb && v == null) {
      if (r.median_raw.startsWith('N/S')) return 'No service reported';
      if (r.median_raw.startsWith('C/V')) return 'Withheld for privacy';
    }
    return shown(v,r.unit);
  };
  $('share-status').textContent = '';
  const card = el('article');
  card.className = 'record';
  const provincial = ['AB','NB','ON','SK'].includes(province) && region === 'Total';
  const where = provincial ? config.provinces[province] : ['QC','NL','SK'].includes(province) ? region : facility;
  const scope = archive ? 'Historical waiting list' : queue ? 'Cases still waiting' : province === 'NL' ? 'Historical zone report' : provincial ? 'Province-wide' : province === 'SK' ? 'Hospital area' : region;
  const wholeProvince=facility==='All Facilities' && region==='All Health Authorities';
  const heading=el('h2',wholeProvince ? config.provinces[province] : where);
  const context=(wholeProvince ? where+' · ' : '')+scope;
  const measurement = archive || queue ? scope : kind === 'consult' ? 'Referral to surgical consult' : 'Surgery wait';
  const category=el('p',measurement);
  category.className='eyebrow';
  card.append(category,heading,el('p',archive || queue ? period : context+' · '+period));
  const figures=el('div');
  figures.className='figures';
  for (const [key,label] of fields) {
    const metric=el('div');
    const value=el('strong',display(row,key));
    if(values(row)[key]==null) value.className='unavailable';
    metric.append(el('span',label),value);
    figures.append(metric);
  }
  card.append(figures);
  if (row.completed != null || row.waiting != null) {
    const counts=el('p');
    counts.className='counts';
    if(row.completed!=null) counts.append(el('span','Completed cases · '+row.completed.toLocaleString()));
    if(row.waiting!=null) counts.append(el('span','Waiting at period end · '+row.waiting.toLocaleString()));
    card.append(counts);
  }
  for (const field of document.querySelectorAll('.filters select')) {
    field.title=field.selectedOptions[0]?.textContent||'';
  }
  // The select is newest first, including non-consecutive reporting periods.
  const picker=$('period');
  $('period-controls').hidden=picker.options.length<2;
  $('selected-period').textContent=period;
  $('earlier').disabled=picker.selectedIndex===picker.options.length-1;
  $('later').disabled=picker.selectedIndex===0;
  if (row.report) {
    const labels = {AB:'Read the provincial annual report (PDF)', NB:'See the latest hospital breakdown in New Brunswick',
      SK:'Open the provincial chart', ON:'Read the historical table', NL:'Read this quarter’s provincial report'};
    const report = el('a',labels[province]);
    report.href = row.report;
    card.append(report);
    if (archive) {
      const current = el('a','Look up current waits at Ontario Health');
      current.href = 'https://www.ontariohealth.ca/system/reporting/wait-times';
      card.append(el('br'),current);
    }
  }
  const register = el('a', 'Check physician registration in '+config.provinces[province]+' →');
  register.href = 'https://coolcode.ca/doctorcompass/#'+new URLSearchParams({region:province,goal:'check'});
  register.referrerPolicy = 'no-referrer';
  const next = el('p');
  next.append(register);
  card.append(next);
  $('summary').replaceChildren(card);
  const table = el('table'), head = table.createTHead().insertRow();
  for (const label of ['Source period',...fields.map(f=>f[1])]) head.append(el('th',label));
  const body = table.createTBody();
  for (const r of history.slice().reverse()) {
    const tr = body.insertRow();
    tr.append(el('th',r.period),...fields.map(([key])=>el('td',display(r,key))));
  }
  $('history').replaceChildren(table);
  const recent = history.slice(-16);
  const max = Math.max(1,...recent.flatMap(r=>fields.map(([key])=>values(r)[key] ?? 0)));
  $('chart-note').textContent = (archive ? 'Average number waiting. The 2022 figure covers nine months.' : queue ? 'Cases still waiting in each time band.' :
    mb ? 'Monthly median waits.' : 'The median is the midpoint. Nine in ten waits were at or below the 90th percentile.') +
    (recent.length === 1 ? ' One period is available.' : ' Showing the latest '+recent.length+' available periods.')+
    ' Missing values have no bar.';
  $('chart').replaceChildren();
  for (const r of recent) {
    const line = el('div'), bars = el('div');
    line.className = 'chart-row';
    bars.className = 'bars';
    const pick=el('button',r.period);
    pick.type='button';
    pick.setAttribute('aria-controls','report');
    pick.setAttribute('aria-label','View report for '+r.period);
    if(r.period===period) {
      pick.setAttribute('aria-current','true');
      line.classList.add('chosen');
    }
    pick.onclick=()=>{
      picker.value=r.period;
      render();
      $('report').focus({preventScroll:true});
      $('report').scrollIntoView({block:'start'});
    };
    line.append(pick,bars);
    for (const [key,label] of fields) {
      const v = values(r)[key], bar = el('div',label+' · '+display(r,key));
      bar.className = key;
      if (v > 0) bar.style.setProperty('--width',100*v/max+'%');
      else bar.classList.add('missing');
      bars.append(bar);
    }
    $('chart').append(line);
  }
  const source = index.sources.find(s=>s.id===row.source_id);
  $('definition').textContent = source.definition;
  $('message').textContent = row.procedure+' · '+history.length+' published period'+(history.length===1?'':'s')+' · latest '+history.at(-1).period;
  if (source.warning) {
    const note = el('p',source.warning);
    note.className = 'notice';
    $('message').append(note);
  }
  const check = source.independent_check;
  if (check && check.sha256 === source.sha256) {
    const stamp = check.at.slice(0,16).replace('T',' ');
    $('message').append(el('p','A separate ministry download on '+stamp+' UTC matched the saved file and all queue results through '+check.through+'.'));
  }
  const link = el('a',source.title);
  link.href = source.page;
  $('source-date').replaceChildren(link,' · Retrieved '+(row.retrieved_at || source.retrieved_at).slice(0,10)+(source.resource_updated?' · Source updated '+source.resource_updated.slice(0,10):''));
  const u = new URL(location.href);
  u.search = new URLSearchParams({province,procedure:row.procedure,region,period,...(queue?{}:{facility,kind})});
  window.history.replaceState(null,'',u);
}
try {
  [index,config] = await Promise.all(['./data/index.json','./config.json'].map(path=>fetch(path).then(r=>r.json())));
  const params = Object.fromEntries(new URL(location.href).searchParams);
  options('province',Object.entries(config.provinces).filter(([code])=>index.procedures.some(p=>p.province===code)),params.province||config.default_province);
  procedures(params.procedure||config.default_procedure);
  $('province').onchange = () => { procedures($('procedure').value); load(); };
  $('procedure').onchange = () => load();
  $('region').onchange = () => { facilities(); periods(); };
  $('facility').onchange = () => periods();
  for (const id of ['period','kind']) $(id).onchange = render;
  for (const [id,step] of [['earlier',1],['later',-1]]) {
    $(id).onclick=()=>{
      const picker=$('period');
      const pos=picker.selectedIndex+step;
      if(pos<0||pos>=picker.options.length) return;
      picker.selectedIndex=pos;
      render();
      if($(id).disabled) $(step===1?'later':'earlier').focus({preventScroll:true});
    };
  }
  $('export').onclick = () => {
    const url = URL.createObjectURL(new Blob(['\ufeff'+csv(trend(),$('kind').value)],{type:'text/csv;charset=utf-8'}));
    const a = el('a'); a.href=url; a.download='waitatlas-published-history.csv'; a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  $('share').onclick = async () => {
    try { await navigator.clipboard.writeText(location.href); $('share-status').textContent='Link copied.'; }
    catch { $('share-status').textContent='Copy the address bar to share these selections.'; }
  };
  await load(params);
} catch {
  $('message').textContent = 'The captured data could not load. The procedure guides and official sources remain available below.';
}
