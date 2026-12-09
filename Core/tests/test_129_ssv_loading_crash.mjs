import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const ui=readFileSync(new URL('../ui/index.mjs',import.meta.url),'utf8');
const start=ui.indexOf('function RsiWorkspace(){');
const end=ui.indexOf('function SettingsPage(',start);
assert.ok(start>=0 && end>start,'RSI workspace must exist');
const source=ui.slice(start,end);

function renderRsi({pipeline=null,pluginEnabled=true}={}){
  let cursor=0;
  const snapshot={plugin:{enabled:pluginEnabled},stages:{V1:{status:'available',observations:1}}};
  const useState=initial=>{
    const idx=cursor++;
    return [idx===0?pipeline:idx===10?snapshot:initial,()=>{}];
  };
  const h=(type,props,...children)=>({type,props,children});
  const component=new Function('h','useState','useRef','useEffect','useCallback','tr','api','dateLabel','canonicalFormName',
    `${source}\nreturn RsiWorkspace;`)(
      h,useState,()=>({current:0}),()=>{},fn=>fn,key=>key,async()=>({}),
      stamp=>new Date(stamp*1000).toISOString(),form=>form
    );
  return component();
}
function allText(node){
  if(node==null)return [];
  if(Array.isArray(node))return node.flatMap(allText);
  if(typeof node!=='object')return [String(node)];
  return allText(node.children);
}

test('Gaia enabled with pending RSI pipeline must not crash the app shell',()=>{
  const view=renderRsi({pipeline:null,pluginEnabled:true});
  const text=allText(view).join(' ');
  assert.match(text,/rsi\.human\.loading_stage/);
  assert.match(text,/rsi\.ssv\.authority/);
});

test('SSV panel renders signed state and active overlays after asynchronous completion',()=>{
  const view=renderRsi({pipeline:{ssv:{state:'locked',active:[{candidate_id:'candidate-1',expires_at:1795190400}]}}});
  const text=allText(view).join(' ');
  assert.match(text,/rsi\.ssv\.authority: locked/);
  assert.match(text,/candidate-1/);
});

test('SSV response may be absent without crashing, while Gaia is enabled',()=>{
  const view=renderRsi({pipeline:{overview:{data:{foreground_evidence:0}}}});
  const text=allText(view).join(' ');
  assert.match(text,/rsi\.ssv\.authority/);
});

test('Disabled Gaia does not render the SSV approval panel',()=>{
  const view=renderRsi({pipeline:null,pluginEnabled:false});
  const text=allText(view).join(' ');
  assert.doesNotMatch(text,/rsi\.ssv\.authority/);
});
