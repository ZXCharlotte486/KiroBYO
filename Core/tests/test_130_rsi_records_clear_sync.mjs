import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {emptyTurnSummary,projectTurnSummary} from '../ui/records_sync.mjs';

const ui=readFileSync(new URL('../ui/index.mjs',import.meta.url),'utf8');

function oldStatus(){
  return {
    version:'0.6.2',ready:true,partial:false,
    diagnostics:{turns:30,failed:1,hourly:[{hour:1,requests:30,avg_ms:300}]},
    overview:{health:{state:'ready'},integration:{installed:true},
      diagnostics:{turns:30,failed:1},request_outcome:{turns:30,failed:1}},
  };
}

test('authoritative verified clear instantly zeros sidebar, trend and outcome',()=>{
  const old=oldStatus();
  const empty=emptyTurnSummary();
  const next=projectTurnSummary(old,empty);
  assert.equal(old.diagnostics.turns,30,'never mutate saved status');
  assert.equal(next.diagnostics.turns,0);
  assert.equal(next.diagnostics.failed,0);
  assert.equal(next.diagnostics.last24.requests,0);
  assert.deepEqual(next.diagnostics.hourly,[],'no old chart points survive');
  assert.equal(next.overview.request_outcome.turns,0);
  assert.equal(next.overview.request_outcome.failed,0);
  assert.equal(next.overview.diagnostics.turns,0);
  assert.equal(next.overview.health.state,'ready','do not reset verified host health');
  assert.equal(next.overview.integration.installed,true);
});

test('post-clear Records snapshot drives both sidebar and Overview; retained protected rows remain',()=>{
  const partial={...emptyTurnSummary(),turns:2,failed:1,last24:{requests:2,success:1,failed:1},
    hourly:[{hour:1,requests:2,avg_ms:200}]};
  const next=projectTurnSummary(oldStatus(),partial);
  assert.equal(next.diagnostics.turns,2);
  assert.equal(next.overview.request_outcome.failed,1);
  assert.equal(next.overview.diagnostics.failed,1);
  assert.equal(next.diagnostics.hourly[0].requests,2);
  assert.equal(projectTurnSummary(next,partial),next,'identical stats do not rerender');
});

test('early preview and corrupt snapshots do not claim verified stats',()=>{
  const preview={partial:true,overview:{health:{state:'checking'}}};
  assert.equal(projectTurnSummary(preview,emptyTurnSummary()),preview);
  assert.equal(projectTurnSummary(null,emptyTurnSummary()),null);
  const old=oldStatus();
  assert.equal(projectTurnSummary(old,{turns:0}),old,'no authoritative hourly series');
});

test('Records clear fences prior requests, resets verified all, and re-reads changed ledgers',()=>{
  assert.match(ui,/onReload\(\{afterClear:true,clearResult:result\}\)/);
  assert.match(ui,/onReload\(\{afterClear:true\}\)/);
  assert.match(ui,/\+\+latestStatusRequest\.current[\s\S]*?dataReadVersions\.current\.dashboard/);
  assert.match(ui,/dashboardRequest\.current=null/);
  assert.match(ui,/clearResult\?\.scope==='all'&&clearResult\.verified_empty===true/);
  assert.match(ui,/setStatus\(previous=>projectTurnSummary\(previous,\{\.\.\.snapshot\.diagnostics\.summary,usage_summary:snapshot\.diagnostics\.usage_summary\}\)\)/);
  assert.match(ui,/onReload:reloadRecordsAfterClear/);
});

test('SSV asynchronous loading must never read the null pipeline object',()=>{
  const start=ui.indexOf('function RsiWorkspace(){');
  const end=ui.indexOf('function SettingsPage(',start);
  assert.ok(start>0&&end>start);
  const source=ui.slice(start,end);
  assert.doesNotMatch(source,/pipeline\.ssv\?/);
  assert.match(source,/pipeline\?\.ssv\?\.state/);
  assert.match(source,/pipeline\?\.ssv\?\.active/);
});
