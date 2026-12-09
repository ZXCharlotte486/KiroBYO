"""Operational Core sessions should render the full dashboard even with a stale selector flag."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "ui" / "index.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required for UI smoke")
def test_overview_uses_authoritative_health_not_harness_selector_cache() -> None:
    source = UI.read_text(encoding="utf-8")
    assert "showOperationalDashboard?readyOverview:setupOverview" in source
    start = source.index("function OverviewPage({status,ops,onNavigate,verificationError,onRetry}){")
    end = source.index("\nfunction ProvidersPage(", start)
    function = source[start:end]
    js = r'''
const vm = require('node:vm');
const assert = require('node:assert/strict');
const fn = vm.runInNewContext('('+process.argv[1]+')', {
  h: (type,props,...children)=>({type,props:props||{},children}),
  Panel: 'Panel', Metrics: 'Metrics', LatencyTrend: 'LatencyTrend',
  tr: (key)=>key, tOptional:(key)=>key, nfmt:String,
  pct:(n)=>String(n), ms:(n)=>String(n), modePackName:()=> 'Core',
  dot:(value)=>value,
});
const base={
  providers:[{id:'xiaomi', name:'Xiaomi', models:['a','b']}],
  diagnostics:{turns:10,failed:0,hourly:[],last24:{requests:2,success:2,failed:0}},
  overview:{provider_count:1,model_count:2,health:{state:'ready'},integration:{}},
  integration:{}, harness:{kiro_byo_selected:false},mode:{}
};
function isDashboard(status){
  const root=fn({status,ops:{},onNavigate:()=>{}});
  const surfaces=root.children.filter(Boolean).map(node=>node.props?.className);
  return {dashboard:surfaces.includes('ka-overview-main ka-overview-trend-layout'),
          setup:surfaces.includes('ka-overview-main ka-overview-setup')};
}
assert.deepEqual(isDashboard(base),{dashboard:true,setup:false});
const fresh = structuredClone(base);
fresh.overview.health.state='needs_integration';
fresh.overview.provider_count=0;fresh.providers=[];
assert.deepEqual(isDashboard(fresh),{dashboard:false,setup:true});
console.log('overview conditional smoke passed');
'''
    run = subprocess.run(
        ["node", "-e", js, function],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert run.returncode == 0, (run.stdout, run.stderr)
    assert "overview conditional smoke passed" in run.stdout

@pytest.mark.skipif(shutil.which('node') is None, reason='Node is needed for UI functional smoke')
def test_partial_status_failure_replaces_spinner_with_retry():
    source=UI.read_text(encoding='utf-8')
    start=source.index('function OverviewPage({status,ops,onNavigate,verificationError,onRetry}){')
    fn=source[start:source.index('\nfunction ProvidersPage(',start)]
    js=r'''
const vm=require('node:vm'),assert=require('node:assert/strict');
const fn=vm.runInNewContext('('+process.argv[1]+')',{h:(type,props,...children)=>({type,props:props||{},children}),Panel:'Panel',Metrics:'Metrics',tr:k=>k,modePackName:()=> 'Dyna'});
const status={partial:true,providers:[]};let retried=0;
const pending=fn({status});assert.equal(pending.children[1].props.title,'perf.verifying_host');
const failure=fn({status,verificationError:'test failure',onRetry:()=>retried++});
const panel=failure.children[1];assert.equal(panel.props.title,'perf.host_failed');
assert.equal(panel.children[0].children[0].props.role,'alert');
panel.children[0].children[1].props.onClick();assert.equal(retried,1);
'''
    run=subprocess.run(['node','-e',js,fn],capture_output=True,text=True,timeout=20)
    assert run.returncode==0,(run.stdout,run.stderr)
