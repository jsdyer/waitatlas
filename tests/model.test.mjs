import test from 'node:test';import assert from 'node:assert/strict';import {measure,shown,selection,csv} from '../web/model.mjs';
test('regional aggregates are never mixed merely because they use All Facilities',()=>{const rows=[{facility:'All Facilities',region:'Province',period:'2026 Q1'},{facility:'All Facilities',region:'Region A',period:'2026 Q1'}];assert.equal(selection(rows,{facility:'All Facilities',region:'Region A'}).length,1);});
test('zero, missing and separate consult/surgery measures stay distinct',()=>{assert.equal(shown(0,'days'),'0 days');assert.match(shown(null,'days'),/suppressed/);assert.deepEqual(measure({median:20,p90:100,consult_median:10,consult_p90:null},'consult'),{median:10,p90:null});});
test('new facilities work beyond presets and CSV neutralizes spreadsheet formulas',()=>{const rows=[{province:'NS',procedure:'New procedure',facility:'=2+2',region:'New Zone',period:'2025 Q1',unit:'days',median:0,p90:null}];assert.equal(selection(rows,{facility:'=2+2'}).length,1);assert.match(csv(rows,'surgery'),/'=2\+2/);});

import {queueRows} from '../web/model.mjs';
test('Québec exports only the selected specialty and preserves missing bands and zeros',()=>{
  const rows=queueRows([['2026/27 P08','Montréal',[32,2],null,[1,0]]],{procedure:'Urology',column:1});
  assert.equal(rows[0].waiting_0_6_months,2);
  assert.equal(rows[0].waiting_6_12_months,null);
  assert.equal(rows[0].waiting_over_1_year,0);
  const file=csv(rows,'surgery');
  assert.match(file,/waiting_over_1_year/);
  assert.match(file,/"2","","0","qc"/);
  assert.doesNotMatch(file,/median/);
});
