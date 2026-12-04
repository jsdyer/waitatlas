export function measure(row,kind='surgery'){return kind==='consult'?{median:row.consult_median,p90:row.consult_p90}:{median:row.median,p90:row.p90};}
export function shown(value,unit){return value===null||value===undefined?'Not published / suppressed':Number(value).toLocaleString('en-CA',{maximumFractionDigits:1})+' '+unit;}
export function selection(rows,{facility='',region='',period=''}={}){return rows.filter(r=>(!facility||r.facility===facility)&&(!region||r.region===region)&&(!period||r.period===period));}
export function csv(rows,kind){const columns=rows[0]?.province==='ON'?['province','procedure','region','period','average_waiting','unit','source_id']:rows[0]?.province==='QC'?['province','procedure','region','period','waiting_0_6_months','waiting_6_12_months','waiting_over_1_year','source_id']:['province','procedure','facility','region','period','unit','measure','median','p90','waiting','completed','source_id'];if(rows[0]?.report)columns.push('report');const quote=v=>'"'+String(v??'').replaceAll('"','""')+'"';return columns.map(quote).join(',')+'\r\n'+rows.map(r=>{const merged={...r,...measure(r,kind),measure:kind};return columns.map(k=>{let v=String(merged[k]??'');if(/^\s*[=+@-]/.test(v))v="'"+v;return quote(v)}).join(',')}).join('\r\n');}

export const bands = [
  ['waiting_0_6_months', '0–6 months'],
  ['waiting_6_12_months', '6–12 months'],
  ['waiting_over_1_year', 'Over 1 year']
];

export function queueRows(matrix, entry) {
  return matrix.map(([period, region, ...counts], order) => ({
    province:'QC', procedure:entry.procedure, region, period, order,
    facility:'Regional queue', source_id:'qc',
    ...Object.fromEntries(bands.map(([key], i) => [key, counts[i]?.[entry.column] ?? null]))
  }));
}
