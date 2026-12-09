import {accountView,resolveAccount} from './account_view.mjs'
import {modelDisplayName,createModelDisplayResolver,turnModelName,createProviderDisplayResolver} from './model_display.mjs'
import { Component, Fragment, createElement as h, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import * as CrewSdk from '@kirocrew/app-sdk'
import {createPortal} from 'react-dom'
import {capabilityResearchTemplate,capabilityAiGuide,inspectCapabilityImport,CapabilityImportError,reorderModelIds,modelSelectionKey,resolveSelectedModelRows,resolveExportModelRows} from './model_capability_json.mjs'
import {reorderVisibleModelIds,orderedProviderModels,edgeScrollVelocity,createModelOrderQueue} from './model_order.mjs'
import {inspectPluginZip} from './plugin_zip_picker.mjs'
import {createModeSwitchQueue,optimisticMode,selectRecentModeRoute,enumerateModeChoices,visibleModeChoices,shouldCommitModeChoice,modelUsageSegments} from './mode_switch.mjs'
import { MODEL_JSON_MESSAGES } from './model_json_messages.mjs'
import {recentStatus,rememberStatus,PREFERENCE_PATHS,preferenceValue,patchPreference} from './perf_state.mjs'
import {createThinkingWriteQueue,confirmedThinkingPreference,mergeConfirmedThinking} from './thinking_queue.mjs'
import {createLocaleCoordinator,canShowLocalizedPage} from './locale_gate.mjs'
import {emptyTurnSummary,projectTurnSummary,waitForRecordsPreview,RECORD_SOURCE_GROUPS,recordSourceGroup,routeReasoningPlan,requestReasoningDetails,requestFormIdentity,requestFormFilterKey,formatRecordTimestamp,sharedUsageMetrics,mergeAccountLocalUsage} from './records_sync.mjs'
import {uiCopy,workspaceCopy} from './ux_locale_fallback.mjs'
import {modeDetailsTitle} from './mode_detail_locale.mjs'
import {utilityCopy} from './utility_purpose_locale.mjs'
import {taskSourceCopy} from './task_source_locale.mjs'
import {taskDecisionCopy} from './task_decision_locale.mjs'
import {capabilityFieldCopy} from './capability_field_locale.mjs'
import {isTextComposing,trapDialogTab} from './interaction_keys.mjs'
import {groupTrace,stageTrace,traceOutcome} from './execution_view.mjs'
import {CSS} from './styles.mjs'
import {WORKSPACE_CSS} from './workspace.mjs'
const { useTheme } = CrewSdk

const APP='kiro-byo'
const API=`/api/apps/${APP}`
const UI_ICON_URL=new URL('./icon.svg',import.meta.url).href

// Kiro BYO owns its UI language; ACP sessions and model language policy do not.
const UI_LOCALES=['zh-CN','zh-TW','en','ja','ko']
const LOCALE_OPTIONS=[['auto','Follow KiroCrew / System'],['zh-CN','简体中文'],['zh-TW','繁體中文'],['en','English'],['ja','日本語'],['ko','한국어']]
const LOCALE_CACHE=new Map()
let ACTIVE_MESSAGES={},EN_MESSAGES={},ACTIVE_UI_LOCALE='en'
function tr(key,variables={}){
  const value=workspaceCopy(key,ACTIVE_UI_LOCALE) ?? (key==='mode.details_title'
    ?modeDetailsTitle(ACTIVE_UI_LOCALE,ACTIVE_MESSAGES)
    :key.startsWith('task_sources.')||key==='records.group.chat'
    ?taskSourceCopy(key,ACTIVE_UI_LOCALE,ACTIVE_MESSAGES)
    :key.startsWith('task_decision.')
    ?taskDecisionCopy(key,ACTIVE_UI_LOCALE,ACTIVE_MESSAGES,EN_MESSAGES)
    :key.startsWith('adaptive.field.')
    ?capabilityFieldCopy(key,ACTIVE_UI_LOCALE,ACTIVE_MESSAGES,EN_MESSAGES)
    :key.startsWith('ux.')||key.startsWith('records.center.crew_context_')||key.startsWith('records.metric.')
    ?uiCopy(key,ACTIVE_UI_LOCALE,ACTIVE_MESSAGES,EN_MESSAGES)
    :ACTIVE_MESSAGES[key]??(key.startsWith('model_json.')?MODEL_JSON_MESSAGES[ACTIVE_UI_LOCALE]?.[key]:undefined)??EN_MESSAGES[key]??MODEL_JSON_MESSAGES.en[key]??key)
  return String(value).replace(/\{(v\d+)\}/g,(_,slot)=>String(variables[slot]??''))
}
function tOptional(key,fallback,variables={}){
  const value=ACTIVE_MESSAGES[key]??EN_MESSAGES[key]
  return typeof value==='string'?tr(key,variables):fallback
}
function localizedType(pack,id,kind,fallback){
  return tOptional(`mode.${pack}.${id}.${kind}`,fallback)
}
function localizedModeDescription(pack,fallback){
  return tOptional(`mode.${pack}.description`,fallback)
}
// A tier_pool is an internal routing preference, not a user-facing model class.
// Present the same localized strategy in the Type card and its detail panel.
function modeModelStrategy(pack,id,tier){
  const fallback=tOptional(`mode.strategy.${tier||'any'}`,tier||'—')
  return tOptional(`mode.${pack}.${id}.model_strategy`,fallback)
}
function modeModelStrategyNote(pack,id){
  return tOptional(`mode.${pack}.${id}.model_strategy_note`,'')
}
function localizedHealth(health,installed){
  return tOptional(`health.${health?.state}`,health?.label||(installed?tr('ui.644fe1d5daf6'):tr('ui.e07fd6e05785')))
}
function resolveUiLocale(preference){
  if(UI_LOCALES.includes(preference))return preference
  // No assumed undocumented KiroCrew API; DOM lang is used only if provided.
  const declared=String(document.documentElement.lang||'').toLowerCase()
  const lang=declared||String(navigator.languages?.[0]||navigator.language||'en').toLowerCase()
  if(lang.startsWith('zh'))return /(?:hant|tw|hk|mo)/.test(lang)?'zh-TW':'zh-CN'
  const base=lang.split('-')[0]
  return UI_LOCALES.includes(base)?base:'en'
}
async function loadLocale(locale){
  if(!LOCALE_CACHE.has(locale)){
    const promise=api(`/locales/${encodeURIComponent(locale)}`).then(result=>result.messages)
    LOCALE_CACHE.set(locale,promise)
  }
  try{return await LOCALE_CACHE.get(locale)}catch(error){LOCALE_CACHE.delete(locale);throw error}
}
const ERROR_CODES={
  SESSION_BUSY:'Session is busy',
  INTEGRATION_INCOMPATIBLE:'KiroCrew integration is incompatible',
  PROVIDER_AUTH_FAILED:'Provider authentication failed',
  MODEL_NOT_AVAILABLE:'Model is unavailable'
}




function injectStyles(){const css=CSS+WORKSPACE_CSS;let el=document.getElementById('kiro-byo-app-style');if(!el){el=document.createElement('style');el.id='kiro-byo-app-style';document.head.appendChild(el)}if(el.textContent!==css)el.textContent=css}
injectStyles()

async function api(path,options={}){const r=await fetch(`${API}${path}`,{headers:{'Content-Type':'application/json',...(options.headers||{})},...options});const text=await r.text();let data={};try{data=text?JSON.parse(text):{}}catch(_){data={error:text||`HTTP ${r.status}`}}if(!r.ok){const error=new Error(data.code&&ERROR_CODES[data.code]?`${tr('error.'+data.code)} — ${data.error||''}`:data.error||`HTTP ${r.status}`);error.status=r.status;error.code=data.code||null;throw error}return data}
// Cross-surface notification only. Crew owns model selection and its query cache.
// The event never rewrites a concrete model pin or a running ACP session.
function notifyCrewModeChanged(mode){
  const message={kind:'catalog-changed',mode:String(mode||'').toLowerCase()};
  try{window.dispatchEvent(new CustomEvent('kiro-byo:catalog-changed',{detail:message}))}catch(_){/* embedded host may isolate events */}
  try{const channel=new BroadcastChannel('kiro-byo:mode-catalog');channel.postMessage(message);channel.close()}catch(_){/* older WebViews */}
}
function ms(v){const n=Number(v||0);if(!Number.isFinite(n)||n<=0)return '—';return n>=1000?tr("ui.0cc05a38ad9b",{v0:((n/1000).toFixed(n>=10000?1:2))}):`${Math.round(n)} ms`}
function nfmt(v){const n=Number(v||0);return Number.isFinite(n)?n.toLocaleString(ACTIVE_UI_LOCALE):'0'}
function reportedNumber(row,key,flag=''){if(!row||!Object.prototype.hasOwnProperty.call(row,key))return '—';if(flag&&!row[flag]&&Number(row[key]||0)===0)return '—';if(!flag&&['input_tokens','output_tokens'].includes(key)&&Number(row[key])===0&&row[`${key}_reported`]!==true)return '—';if(row[key]==null)return '—';const n=Number(row[key]);return Number.isFinite(n)?n.toLocaleString(ACTIVE_UI_LOCALE):'—'}
// Single-call observations are optional: never derive a peak from a turn sum,
// a child aggregate or a missing provider counter.
function directUsageDisplay(row){const valid=v=>Number.isSafeInteger(v)&&v>=0;const fmt=v=>valid(v)?v.toLocaleString(ACTIVE_UI_LOCALE):'—';const count=row?.direct_input_observations,total=row?.direct_usage_rounds;const known=valid(count)&&count>0&&valid(total)&&count<=total;return {direct:known?fmt(row.direct_input_tokens):'—',peak:known?fmt(row.peak_direct_input_tokens):'—',coverage:valid(count)&&valid(total)&&total>0&&count<=total?`${fmt(count)} / ${fmt(total)}`:'—',child:fmt(row?.child_input_tokens)}}
function outcomeZh(v){return ({success:tr("ui.33246f6a5e5b"),completed:tr("ui.33246f6a5e5b"),error:tr("ui.3e3c8068bb0e"),failed:tr("ui.3e3c8068bb0e"),cancelled:tr("ui.a5ffdc95eeb0"),interrupted:tr("ui.8dd5ad764e4b")})[String(v||'').toLowerCase()]||String(v||tr("ui.d9c32a4c3dda"))}
function selectionSourceZh(v){return ({default_type:tr("ui.dad7bf8e4606"),default_model:tr("ui.b5bff31cdd01"),host_session_new:tr("ui.eabc5c2a23c2"),user_set_config:tr("ui.2b832b7bf9d5"),background_type:tr('ux.detail.background'),background_auto:tr('ux.detail.background'),background_auto_restore:tr('ui.65e3f3bb2c69'),host_session_restore:tr('ui.65e3f3bb2c69'),restore_fallback:tr("ui.9f1ebf998e30"),restored_legacy:tr("ui.3bc5e57cf857"),restored:tr("ui.65e3f3bb2c69")})[String(v||'').toLowerCase()]||String(v||'—')}
function pct(v){const n=Number(v);return Number.isFinite(n)?`${(n*100).toFixed(1)}%`:'—'}
function dateLabel(timestamp,options,locale=ACTIVE_UI_LOCALE){
  const stamp=Number(timestamp)
  const date=new Date(stamp*1000)
  if(!stamp||!Number.isFinite(date.getTime()))return '—'
  return date.toLocaleString(locale,options)
}
function when(ts){return dateLabel(ts,{hour:'2-digit',minute:'2-digit',second:'2-digit'})}
function ago(ts){const n=Number(ts||0);if(!n)return '—';const d=Math.max(0,Date.now()/1000-n);if(d<60)return tr("ui.4dd1fe7b4410",{v0:(Math.round(d))});if(d<3600)return tr("ui.8b57684641ae",{v0:(Math.round(d/60))});if(d<86400)return tr("ui.2cde41fb3126",{v0:(Math.round(d/3600))});return tr("ui.e3f51ebedf11",{v0:(Math.round(d/86400))})}
function duration(start,end=0){const a=Number(start||0),b=Number(end||0)||Date.now()/1000;if(!a)return '—';const d=Math.max(0,b-a);if(d<60)return tr("ui.0cc05a38ad9b",{v0:(d.toFixed(d<10?1:0))});if(d<3600)return tr("ui.aa3b9a346645",{v0:(Math.floor(d/60)),v1:(Math.round(d%60))});return tr("ui.26fd45c24cf5",{v0:(Math.floor(d/3600)),v1:(Math.round((d%3600)/60))})}
function shortId(v,n=8){const s=String(v||'');return s?s.slice(0,n):'—'}
function humanSize(v){const n=Number(v);if(!Number.isFinite(n)||n<=0)return tr("ui.6cad9198f25d");if(n>=1_000_000)return `${(n/1_000_000).toFixed(1)}M`;if(n>=1000)return `${Math.round(n/1000)}K`;return String(n)}
function labelModality(v){return ({text:tr("ui.f1926e9b3365"),image:tr("ui.be8da62ea113"),audio:tr("ui.461189f186ab"),video:tr("ui.fa4e33b69853"),file:tr("ui.49deaf7da20d"),pdf:'PDF'})[String(v||'').toLowerCase()]||String(v||'')}
function statusZh(v){return ({running:tr("ui.0a7f07c38d74"),planned:tr("ui.25d23b92b225"),completed:tr("ui.e99b48a29bdf"),failed:tr("ui.3e3c8068bb0e"),cancelled:tr("ui.a5ffdc95eeb0"),paused:tr("ui.fcbae46bf890"),interrupted:tr("ui.8dd5ad764e4b"),skipped:tr("ui.9f38afd41e89"),active:tr("ui.b2548636f024"),ready:tr("ui.b796f2d4ca85"),clean:tr("ui.f78d037abccd"),pending_restart:tr("ui.27500c2eebaf"),unknown_side_effect:tr("ui.6b3e2e728632"),resuming:tr("ui.d6426a51e583"),retrying:tr("ui.b780130147a0"),replanning:tr("ui.1f4bc0ae8d31")})[String(v||'').toLowerCase()]||String(v||tr("ui.d9c32a4c3dda"))}
const CANONICAL_FORM_NAMES=Object.freeze({sky:'Sky Type',multi:'Multi Type',power:'Power Type',glitter:'Glitter Type',miracle:'Miracle Type',flash:'Flash Type',strong:'Strong Type'})
function canonicalFormName(id,fallback=''){
  const key=String(id||'').trim().toLowerCase()
  return Object.hasOwn(CANONICAL_FORM_NAMES,key)?CANONICAL_FORM_NAMES[key]:fallback||String(id||'')||'—'
}
function modePackName(mode){return mode?.pack_short_name||mode?.pack_label||mode?.pack||'—'}
function modePolicyName(mode){return canonicalFormName(mode?.policy,mode?.policy_label||mode?.policy_short_name)}
function catalogPack(catalog,packId){return (catalog?.packs||[]).find(p=>String(p.id)===String(packId))||null}
function catalogPolicyName(catalog,packId,policyId,fallback=''){
  const policy=catalogPack(catalog,packId)?.policies?.find(row=>row.id===policyId)
  return canonicalFormName(policyId,policy?.display_name||fallback)
}
function catalogPackName(catalog,packId){const pack=catalogPack(catalog,packId);return pack?.short_name||pack?.display_name||packId||'Mode'}
function traceEventLabel(v){const e=String(v||'');const exact={
  'selection.changed':tr("ui.16a7ffe2cb93"),'selection.resolved':tr("ui.39dd76a98dc5"),'selection.truth.corrected':tr("ui.cf4c0e2cc998"),
  'model.route.selected':tr("ui.6a9a70d4f864"),'model.route.bypassed':tr("ui.7a3fa4031a2d"),'model.route.failed':tr("ui.7ce558f0b86c"),'model.route.fallback':tr("ui.aa0e1429cb6f"),
  'provider.round.started':tr("ui.c06f797917ad"),'provider.round.completed':tr("ui.6d1d5d894ac6"),'provider.round.failed':tr("ui.c4973fc6f7fb"),'provider.retry':tr("ui.c4ad7956ba97"),
  'tool.call.started':tr("ui.8f575364b6b1"),'tool.call.completed':tr("ui.a7977ccccd5c"),'tool.search.completed':tr("ui.bc406aea95c1"),'tool.effect.classified':tr("ui.d071721560fd"),
  'run.checkpoint':tr("ui.4d0bb80d4197"),'run.recovery.requested':tr("ui.d763f5b7e4dc"),'run.recovery.pending':tr("ui.27500c2eebaf"),'run.recovery.rewound':tr("ui.fdf98891579a"),
  'turn.completed':tr("ui.da7931911ee1"),'turn.failed':tr("ui.8fdc4112a445"),'turn.cancelled':tr("ui.f2187b0114d3"),'turn.interrupted':tr("ui.e55694b68aef"),'turn.phase':tr("ui.c660d858935a"),
  'agent.plan.created':tr("ui.508fcc213a9c"),'agent.plan.completed':tr("ui.7ce214760278"),'agent.subagents.started':tr("ui.0d3fa1c60e8c"),'agent.subagent.provider_started':tr("ui.65f077df8a95"),'agent.subagent.provider_completed':tr("ui.aefaeef0adca"),'agent.subagent.retry':tr("ui.b99b37fba584"),'agent.subagent.continued':tr("ui.da6da95669c2"),'agent.team.created':tr("ui.7be95316b28f")
};if(exact[e])return exact[e];if(e.startsWith('agent.'))return tr("ui.702e924409eb");if(e.startsWith('run.'))return tr("ui.639e68d6945d");if(e.startsWith('acp.'))return tr("ui.39bc371a17d5");if(e.startsWith('execution.guard.'))return tr("ui.8e2d00b45e62");return e||tr("ui.550e3280629d")}
function toneForStatus(v){const s=String(v||'').toLowerCase();if(['completed','success','ok','ready','clean'].includes(s))return 'ok';if(['failed','error','unknown_side_effect'].includes(s))return 'err';if(['running','planned','paused','interrupted','pending_restart','cancelled'].includes(s))return 'warn';return ''}
function dot(tone=''){return h('span',{className:`ka-dot ${tone==='err'?'err':tone==='warn'?'warn':''}`})}
function statusColor(v){const tone=toneForStatus(v);return tone==='err'?'ka-err':tone==='warn'?'ka-warn':tone==='ok'?'ka-ok':''}
function traceEventColor(v){return /(?:^|[._])(?:failed|error)(?:$|[._])/i.test(String(v||''))?'ka-err':''}
function thinkingText(r){const t=r?.thinking||{};if(t.supported===false)return tr("ui.ef8274b96890");if(t.supported!==true)return tr("ui.6cad9198f25d");if(t.can_disable===true)return tr("ui.846a2fc20e24");if(t.can_disable===false)return tr("ui.8279cf29368b");return tr("ui.454244e3279e")}
function effortText(r){const t=r?.thinking||{},e=r?.effort||{},xs=Array.isArray(e.levels)?e.levels:[];if(xs.length>1)return tr("ui.d5333c537d11",{v0:(xs.length),v1:(xs.join(' / '))});if(xs.length===1)return tr("ui.6e0192f0b2a2",{v0:(xs[0])});if(t.supported===false)return tr("ui.eec46c136f61");if(t.supported===true&&t.can_disable===true)return tr("ui.417a8508a868");return tr("ui.6cad9198f25d")}

// Keep management navigation recognizable without relying on font glyph variants.
const NAV_ICON_PATHS={
  overview:['M3 10.5 12 3l9 7.5','M5 9.5V21h14V9.5','M9 21v-7h6v7'],
  providers:['M8.5 7.5 6 5','M15.5 7.5 18 5','M8 3v5','M16 3v5','M7 8h10v4a5 5 0 0 1-10 0V8Z','M12 17v4'],
  models:['M9 9h6v6H9z','M4 9V5a1 1 0 0 1 1-1h4','M15 4h4a1 1 0 0 1 1 1v4','M20 15v4a1 1 0 0 1-1 1h-4','M9 20H5a1 1 0 0 1-1-1v-4','M9 1v3','M15 1v3','M9 20v3','M15 20v3','M1 9h3','M1 15h3','M20 9h3','M20 15h3'],
  modes:['M4 7h16','M4 17h16','M8 4v6','M16 14v6','M8 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6','M16 20a3 3 0 1 0 0-6 3 3 0 0 0 0 6'],
  accounts:['M20 21a8 8 0 0 0-16 0','M12 13a5 5 0 1 0 0-10 5 5 0 0 0 0 10'],
  tasks:['M5 4h14a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z','M8 2v4','M16 2v4','M3 10h18','M8 15l2 2 5-5'],
  records:['M3 12a9 9 0 1 0 3-6.7','M3 4v5h5','M12 7v5l4 2'],
  settings:['M12 2l1.7 2.3 2.8-.4.9 2.7 2.7.9-.4 2.8L22 12l-2.3 1.7.4 2.8-2.7.9-.9 2.7-2.8-.4L12 22l-1.7-2.3-2.8.4-.9-2.7-2.7-.9.4-2.8L2 12l2.3-1.7-.4-2.8 2.7-.9.9-2.7 2.8.4L12 2Z','M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7']
}
const NAV_ICON_VIEWBOX={"tasks":"0.0000 -0.5000 24 24","records":"-0.0000 0.0082 24 24"}
function NavIcon({name,framed=false}){
  const paths=(NAV_ICON_PATHS[name]||NAV_ICON_PATHS.overview).map((d,i)=>h('path',{key:i,d}))
  const viewBox=NAV_ICON_VIEWBOX[name]||'0 0 24 24'
  const attrs={fill:'none',stroke:'currentColor',strokeWidth:1.7,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true}
  if(!framed)return h('svg',{...attrs,viewBox},...paths)
  // The ring and glyph share one coordinate system and one rasterization.
  // Keep the original 15-unit glyph viewport and its corrected path bounds.
  const [x,y]=viewBox.split(' ').map(Number)
  return h('svg',{...attrs,className:'ka-nav-pictogram',viewBox:'0 0 22 22',width:22,height:22},
    h('circle',{className:'ka-nav-ring',cx:11,cy:11,r:10.5,strokeWidth:1}),
    h('g',{className:'ka-nav-glyph',transform:`translate(11 11) scale(0.625) translate(${-12-x} ${-12-y})`},...paths))
}
function sidebarModeDetails(mode){
  // Mode-pack metadata is authoritative here. Never show a Type's
  // policy label, worker limits or review policy in the Mode summary.
  const pack=catalogPack(mode.catalog||{},mode.pack)
  return {
    name:pack?.short_name||modePackName(mode),
    description:workspaceCopy(`mode.${String(mode.pack||'').toLowerCase()}.sidebar_description`,ACTIVE_UI_LOCALE) ?? tr("ui.c7cb1e2fc295"),
    medium:workspaceCopy(`mode.${String(mode.pack||'').toLowerCase()}.sidebar_description_medium`,ACTIVE_UI_LOCALE),
    compact:workspaceCopy(`mode.${String(mode.pack||'').toLowerCase()}.sidebar_description_compact`,ACTIVE_UI_LOCALE),
  }
}

function Panel({title,description,action,children,className=''}){return h('section',{className:`ka-panel ${className}`},(title||description||action)?h('div',{className:'ka-panel-head'},h('div',null,title?h('h2',null,title):null,description?h('p',null,description):null),action?h('div',{className:'ka-panel-actions'},action):null):null,h('div',{className:'ka-panel-body'},children))}
function Tabs({items,value,onChange,className=''}){return h('div',{className:`ka-tabs ${className}`},...items.map(x=>h('button',{key:x.id,className:`ka-tab ${value===x.id?'on':''}`,onClick:()=>onChange(x.id)},x.label,x.count!=null?` ${x.count}`:'')))}
function Metrics({items,cols=4}){return h('div',{className:'ka-metrics',style:{'--cols':String(cols)}},...items.map((x,i)=>h('div',{className:'ka-metric',key:x.k||i},h('div',{className:'k'},x.k),h('div',{className:`v ${x.tone||''}`},x.v),x.sub?h('div',{className:'sub'},x.sub):null)))}
function Modal({title,children,onClose,actions,large=false,focusTrap=true}){
  const dialogRef=useRef(null)
  useEffect(()=>{
    if(!focusTrap)return
    const previous=document.activeElement
    dialogRef.current?.focus()
    return()=>{if(previous?.isConnected)previous.focus()}
  },[focusTrap])
  return h('div',{className:'ka-modal-backdrop',onMouseDown:e=>{if(e.target===e.currentTarget)onClose?.()}},
    h('div',{className:`ka-modal ${large?'large':''}`,role:'dialog','aria-modal':'true','aria-label':title,
      ref:dialogRef,...(focusTrap?{tabIndex:-1}:{}),onKeyDown:e=>{
        if(e.key==='Escape'&&!isTextComposing(e)){e.preventDefault();e.stopPropagation();onClose?.()}
        else if(focusTrap)trapDialogTab(e,dialogRef.current)
      }},h('div',{className:'ka-modal-head'},h('h2',null,title),h('button',{className:'ka-btn ghost small',onClick:onClose},tr("ui.6c14bd7f6f9e"))),h('div',{className:'ka-modal-body'},children),actions?h('div',{className:'ka-modal-foot'},actions):null))
}
// Coordinates are in the viewport; an explicit direction never flips.
function taskSelectPlacement(anchor,viewport,contentHeight,side){
  const gap=4,edge=6,cap=360
  const above=Math.max(0,anchor.top-gap-viewport.top-edge),below=Math.max(0,viewport.bottom-edge-anchor.bottom-gap)
  const wanted=Math.min(cap,contentHeight)
  const placement=side==='top'||(side!=='bottom-only'&&below<wanted&&above>below)?'top':'bottom'
  const maxHeight=Math.min(cap,placement==='top'?above:below)
  const width=Math.min(anchor.width,Math.max(0,viewport.right-viewport.left-edge*2))
  const left=Math.max(viewport.left+edge,Math.min(anchor.left,viewport.right-edge-width))
  return {placement,left,top:placement==='bottom'?anchor.bottom+gap:null,bottom:placement==='top'?anchor.top-gap:null,maxHeight}
}
function KSelect({value,onChange,options=[],groups=[],ariaLabel=tr("ui.70b208202ce5"),placeholder=tr("ui.382f4b5559b3"),disabled=false,side="bottom",floating:preferFloating=true}){
  const floating=preferFloating
  const [open,setOpen]=useState(false),[focus,setFocus]=useState(-1),ref=useRef(null),menuRef=useRef(null),triggerRef=useRef(null),scrollFocus=useRef(false)
  const flat=[...(groups||[]).flatMap(g=>g.options||[]),...(options||[])]
  const selected=flat.find(o=>String(o.value)===String(value))
  const available=flat.map((o,i)=>!o.disabled?i:-1).filter(i=>i>=0)
  const selectedIndex=flat.findIndex(o=>!o.disabled&&String(o.value)===String(value))
  const closeMenu=(restore=false)=>{if(restore)triggerRef.current?.focus({preventScroll:true});setOpen(false)}
  const choose=o=>{if(!o||o.disabled)return;closeMenu(true);onChange?.(o.value)}
  const openMenu=()=>{scrollFocus.current=true;setFocus(selectedIndex>=0?selectedIndex:available[0]??-1);setOpen(true)}
  const onKeys=e=>{
    if(disabled||isTextComposing(e))return
    // Native option buttons handle Enter/Space themselves; do not steal activation.
    if(e.target?.classList?.contains('ka-select-option')&&e.key!=='Escape'){
      if(!floating||!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return
      triggerRef.current?.focus({preventScroll:true})
    }
    if(e.key==='Escape'&&open){e.preventDefault();e.stopPropagation();closeMenu(true);return}
    if(e.key==='ArrowDown'||e.key==='ArrowUp'||e.key==='Home'||e.key==='End'){
      e.preventDefault()
      if(!open){openMenu();return}
      if(!available.length)return
      scrollFocus.current=true
      if(e.key==='Home'||e.key==='End'){setFocus(e.key==='Home'?available[0]:available[available.length-1]);return}
      const at=available.indexOf(focus)
      setFocus(available[(at+(e.key==='ArrowDown'?1:-1)+available.length)%available.length])
      return
    }
    if(open&&e.key==='Tab'){setOpen(false);return}
    if(open&&(e.key==='Enter'||e.key===' ')){
      e.preventDefault();choose(flat[focus]);return
    }
  }
  useEffect(()=>{
    if(!open)return
    const close=e=>{const path=e.composedPath?.()||[];if(ref.current&&!ref.current.contains(e.target)&&!menuRef.current?.contains(e.target)&&!path.includes(ref.current)&&!path.includes(menuRef.current))setOpen(false)}
    document.addEventListener('pointerdown',close,true)
    return()=>document.removeEventListener('pointerdown',close,true)
  },[open])
  useLayoutEffect(()=>{
    if(!floating||!open||disabled)return
    const menu=menuRef.current,trigger=triggerRef.current,wrap=ref.current
    if(!menu||!trigger||!wrap)return
    // Mount the picker directly in BYO's root, outside every scroll panel.
    // Crew provides ReactDOM; this also works in WebViews without native Popover.
    const root=wrap.closest('.ka-root')
    if(!root)return
    const place=()=>{
      const r=trigger.getBoundingClientRect(),bounds=root.getBoundingClientRect()
      const viewport={left:Math.max(0,bounds?.left??0),top:Math.max(0,bounds?.top??0),right:Math.min(window.innerWidth,bounds?.right??window.innerWidth),bottom:Math.min(window.innerHeight,bounds?.bottom??window.innerHeight)}
      // A shared picker must also respect the clipping ancestors of model, record
      // and settings panels; close the overlay when the anchor scrolls out of view.
      let clip={...viewport}
      for(let parent=wrap.parentElement;parent&&parent!==root;parent=parent.parentElement){
        const css=getComputedStyle(parent),b=parent.getBoundingClientRect()
        if(/auto|scroll|hidden|clip/.test(css.overflowY)){clip.top=Math.max(clip.top,b.top);clip.bottom=Math.min(clip.bottom,b.bottom)}
        if(/auto|scroll|hidden|clip/.test(css.overflowX)){clip.left=Math.max(clip.left,b.left);clip.right=Math.min(clip.right,b.right)}
      }
      if(r.top<clip.top-1||r.bottom>clip.bottom+1||r.left<clip.left-1||r.right>clip.right+1){setOpen(false);return}
      const sx=bounds.width/(root.offsetWidth||bounds.width)||1,sy=bounds.height/(root.offsetHeight||bounds.height)||1
      const width=Math.max(0,Math.min(r.width,viewport.right-viewport.left-12))
      menu.style.width=`${width/sx}px`
      const {placement,left,top,bottom,maxHeight}=taskSelectPlacement(r,viewport,(menu.scrollHeight+2)*sy,side)
      if(maxHeight<20||width<20){setOpen(false);return}
      wrap.dataset.placement=placement
      Object.assign(menu.style,{left:`${(left-bounds.left)/sx}px`,top:top==null?'auto':`${(top-bounds.top)/sy}px`,bottom:bottom==null?'auto':`${(bounds.bottom-bottom)/sy}px`,maxHeight:`${maxHeight/sy}px`,visibility:'visible'})
    }
    place()
    const onScroll=e=>{if(e.target!==menu&&!(e.target instanceof Node&&menu.contains(e.target)))place()}
    // A capture listener observes the real scroll container; menu scrolling never moves the anchor.
    window.addEventListener('scroll',onScroll,true)
    window.addEventListener('resize',place)
    const observer=typeof ResizeObserver==='function'?new ResizeObserver(place):null
    observer?.observe(trigger)
    if(wrap.closest('.ka-root'))observer?.observe(wrap.closest('.ka-root'))
    return()=>{
      window.removeEventListener('scroll',onScroll,true);window.removeEventListener('resize',place);observer?.disconnect()
      delete wrap.dataset.placement
    }
  },[floating,open,disabled,side])
  useEffect(()=>{if(disabled&&open)setOpen(false)},[disabled,open])
  useLayoutEffect(()=>{
    if(!open||focus<0)return
    const option=menuRef.current?.querySelectorAll('.ka-select-option')?.[focus]
    if(!floating&&!scrollFocus.current)return
    if(!scrollFocus.current||!option||!menuRef.current)return
    scrollFocus.current=false
    const menu=menuRef.current,r=option.getBoundingClientRect(),m=menu.getBoundingClientRect()
    // Only scroll the popup itself: scrollIntoView would also move its ancestor task panel.
    if(r.top<m.top+menu.clientTop)menu.scrollTop+=r.top-m.top-menu.clientTop
    else if(r.bottom>m.top+menu.clientTop+menu.clientHeight)menu.scrollTop+=r.bottom-m.top-menu.clientTop-menu.clientHeight
  },[focus,open,floating])
  let idx=-1
  const option=o=>{
    idx+=1
    const i=idx
    return h('button',{key:String(o.value),className:`ka-select-option ${String(o.value)===String(value)?'selected':''} ${focus===i?'focused':''}`,
      role:'option','aria-selected':String(o.value)===String(value),disabled:!!o.disabled,onMouseEnter:()=>{if(!floating)scrollFocus.current=true;setFocus(i)},onClick:()=>choose(o),tabIndex:open?0:-1},
      h('span',{className:'ka-select-option-label'},o.label),String(o.value)===String(value)?h('span',{className:'ka-select-check','aria-hidden':true},'✓'):null)
  }
  const root=floating&&open?ref.current?.closest('.ka-root'):null
  const menu=open&&!disabled?h('div',{ref:menuRef,className:`ka-select-menu${root?' ka-select-overlay':''}`,role:'listbox','aria-label':ariaLabel,...(root?{style:{visibility:'hidden'}}:{})},
      ...(groups||[]).map(g=>h('div',{key:g.label},h('div',{className:'ka-select-group-label'},g.label),...(g.options||[]).map(option))),
      ...(options||[]).map(option)):null
  return h('div',{className:`ka-select-wrap${side==='top'?' ka-select-up':''}${floating?' ka-select-floating':''}`,ref,onKeyDown:onKeys,onBlur:e=>{if(open&&e.relatedTarget&&!e.currentTarget.contains(e.relatedTarget)&&!menuRef.current?.contains(e.relatedTarget))setOpen(false)}},
    h('button',{ref:triggerRef,className:'ka-select-trigger','aria-expanded':open,'aria-haspopup':'listbox','aria-label':ariaLabel,
      title:selected?.label||placeholder,disabled,onClick:()=>open?closeMenu():openMenu()},
      h('span',null,selected?.label||placeholder),
      h('span',{className:'ka-select-arrow'},h('svg',{viewBox:'0 0 20 20',width:14,height:14,'aria-hidden':'true'},
        h('path',{d:'M7 5 L14 10 L7 15 Z',fill:'currentColor'})))),
    menu&&root?createPortal(menu,root):menu)
}

function ProviderForm({presets,onSaved}){
  const [presetId,setPresetId]=useState('')
  const [protocol,setProtocol]=useState('')
  const [base,setBase]=useState('')
  const [key,setKey]=useState('')
  const [name,setName]=useState('')
  const [models,setModels]=useState('')
  const [busy,setBusy]=useState(false)
  const [testing,setTesting]=useState(false)
  const [testResult,setTestResult]=useState(null)
  const [msg,setMsg]=useState('')
  const preset=useMemo(()=>presets.find(p=>p.id===presetId)||{},[presets,presetId])
  const groups=[
    ['china',tr("ui.48693bef39a7")],['global',tr("ui.07d4aa2c3828")],['custom',tr("ui.61cb43475b3a")]
  ].map(([id,label])=>({
    label,
    options:presets.filter(p=>(p.category||'global')===id).map(p=>({
      value:p.id,
      label:`${p.display_name}${p.available?'':tr("ui.0cd31f6b2cef")}`,
      disabled:!p.available
    }))
  })).filter(g=>g.options.length)

  useEffect(()=>{
    if(!preset.id)return
    setProtocol('')
    setBase(preset.default_base_url||'')
    setKey('')
    setName('')
    setModels('')
    setMsg('')
    setTestResult(null)
  },[preset.id,preset.default_base_url])

  const currentBase=String(base||'').trim().replace(/\/+$/,'')
  const officialBases=useMemo(()=>[
    preset.default_base_url,...(preset.official_base_urls||[])
  ].map(v=>String(v||'').trim().replace(/\/+$/,'')).filter(Boolean),[preset.default_base_url,preset.official_base_urls])
  const customEndpoint=!!(preset.id&&preset.id!=='custom'&&currentBase&&!officialBases.includes(currentBase))
  const isCustom=preset.id==='custom'
  const invalidate=()=>{setTestResult(null);setMsg('')}
  const onPresetChange=value=>setPresetId(value)
  const onKeyChange=e=>{invalidate();setKey(e.target.value)}
  const onBaseChange=e=>{invalidate();setBase(e.target.value)}
  const onNameChange=e=>{invalidate();setName(e.target.value)}
  const onModelsChange=e=>{invalidate();setModels(e.target.value)}
  const protocolOptions=preset.transport_options||[]
  const selectedProtocol=customEndpoint?'':(protocolOptions.some(o=>o.value===protocol)?protocol:preset.transport)
  const payload=()=>({preset_id:preset.id,base_url:base,api_key:key,name,models,create_new:true,...(protocolOptions.length>1&&selectedProtocol?{transport:selectedProtocol}:{})})

  const testConnection=async()=>{
    if(!preset.id)return
    setTesting(true);setMsg('');setTestResult(null)
    try{
      const result=await api('/providers/test',{method:'POST',body:JSON.stringify(payload())})
      setTestResult(result)
    }catch(e){setMsg(e.message)}finally{setTesting(false)}
  }

  const save=async()=>{
    if(!preset.id)return
    setBusy(true);setMsg('')
    try{
      const result=await api('/providers',{method:'POST',body:JSON.stringify(payload())})
      await onSaved?.(result.provider)
      setPresetId('');setBase('');setKey('');setName('');setModels('');setTestResult(null)
    }catch(e){setMsg(e.message)}finally{setBusy(false)}
  }

  return h('div',{className:'ka-provider-add-form'},
    h(KSelect,{value:presetId,onChange:onPresetChange,groups,ariaLabel:tr("ui.df922fe2f1ef"),placeholder:tr("ui.fc0727d75e4f")}),
    preset.id?h('div',{className:'ka-provider-add-fields'},
      isCustom?h('label',{className:'ka-field'},h('span',null,tr("ui.acd8a5043158")),h('input',{className:'ka-input',value:base,onChange:onBaseChange,placeholder:'http://127.0.0.1:11434/v1'})):null,
      isCustom?h('div',{className:'ka-note'},tr('providers.custom_connection_hint')):null,
      h('label',{className:'ka-field'},
        h('span',null,'API Key'),
        h('input',{className:'ka-input',type:'password',value:key,onChange:onKeyChange,autoComplete:'new-password',placeholder:preset.requires_api_key?tr("ui.1bbd8de23659"):tr("ui.53e32830a538")})
      ),
      h('div',{className:'ka-provider-add-meta'},
        h('div',{className:'k'},tr("ui.acd8a5043158")),h('div',{className:'v'},base||'—'),
        h('div',{className:'k'},tr("ui.b0c431675bce")),h('div',{className:'v'},protocolOptions.length>1&&!customEndpoint?h(KSelect,{value:selectedProtocol,options:protocolOptions,onChange:value=>{invalidate();setProtocol(value)},disabled:testing||busy,ariaLabel:tr("ui.b0c431675bce")}):customEndpoint?'OpenAI Compatible':preset.transport_strategy_label||preset.transport_label||'OpenAI Compatible')
      ),
      h('details',{className:'ka-advanced'},
        h('summary',null,tr("ui.dd07e641ca66")),
        h('div',{className:'ka-col',style:{marginTop:'8px'}},
          isCustom?null:h('label',{className:'ka-field'},h('span',null,tr("ui.acd8a5043158")),h('input',{className:'ka-input',value:base,onChange:onBaseChange,placeholder:'https://api.example.com/v1'})),
          h('label',{className:'ka-field'},h('span',null,tr("ui.9c0531d66ee4")),h('input',{className:'ka-input',value:name,onChange:onNameChange,placeholder:tr("ui.1b045ec30ff4")})),
          h('label',{className:'ka-field'},h('span',null,tr("ui.556506458b4e")),h('textarea',{className:'ka-textarea',value:models,onChange:onModelsChange,placeholder:tr("ui.ccedb5d48a49")}))
        ),
        customEndpoint?h('div',{className:'ka-callout warn',style:{marginTop:'8px'}},tr("ui.ec7e6d6a9c88")):null
      ),
      testResult?.ok?h('div',{className:'ka-provider-test-ok'},tr("providers.test.discovery_totals",{v0:(testResult.model_count??0),v1:(testResult.agent_model_count??0)})):null,
      msg?h('div',{className:'ka-provider-test-err'},msg,
        /provide model ids manually/i.test(msg)?h('div',{style:{marginTop:'5px'}},tr('providers.manual_catalogue_hint')):null):null,
      h('div',{className:'ka-provider-add-actions'},
        h('button',{className:'ka-btn',disabled:testing||busy||!preset.available||(preset.requires_api_key&&!key)||(isCustom&&!currentBase),onClick:testConnection},testing?tr("ui.49562bf14c82"):tr("ui.10b7d8ecccef")),
        h('button',{className:'ka-btn primary',disabled:busy||testing||!preset.available||(preset.requires_api_key&&!key)||(isCustom&&!currentBase),onClick:save},busy?tr("ui.af31a0f473da"):tr("ui.94191ce210d3"))
      )
    ):null
  )
}

function LatencyTrend({hourly=[]}){
  // Measure the actual plot area instead of letterboxing a fixed-size SVG in a
  // taller overview panel. No external chart dependency or synthetic samples.
  const containerRef=useRef(null)
  const [bounds,setBounds]=useState({width:600,height:310})
  useEffect(()=>{
    const container=containerRef.current
    if(!container)return
    const measure=()=>{
      const width=Math.max(260,Math.round(container.clientWidth))
      const height=Math.max(160,Math.round(container.clientHeight))
      setBounds(prev=>prev.width===width&&prev.height===height?prev:{width,height})
    }
    measure()
    if(typeof ResizeObserver==='undefined')return
    const observer=new ResizeObserver(measure)
    observer.observe(container)
    return ()=>observer.disconnect()
  },[])
  const {width,height}=bounds
  const padL=48,padR=16,padT=20,padB=26
  const plotW=width-padL-padR,plotH=height-padT-padB
  const samples=hourly.map((bucket,i)=>({index:i,ms:Number(bucket.avg_ms),hour:Number(bucket.hour),n:Number(bucket.requests||0)}))
  const valid=samples.filter(x=>Number.isFinite(x.ms)&&x.ms>0)
  if(!valid.length)return h('div',{className:'ka-latency-chart-wrap',ref:containerRef},h('div',{className:'ka-empty'},tr('chart.no_samples')))
  const maxMs=Math.max(...valid.map(x=>x.ms))*1.12
  const x=i=>padL+(samples.length<=1?plotW/2:i*plotW/(samples.length-1))
  const y=ms=>padT+plotH-Math.min(1,ms/maxMs)*plotH
  const group=[];let segment=[]
  for(const row of samples){
    if(Number.isFinite(row.ms)&&row.ms>0)segment.push(row)
    else if(segment.length){group.push(segment);segment=[]}
  }
  if(segment.length)group.push(segment)
  return h('div',{className:'ka-latency-chart-wrap',ref:containerRef},h('svg',{viewBox:`0 0 ${width} ${height}`,className:'ka-latency-chart',role:'img','aria-label':tr('chart.aria'),preserveAspectRatio:'xMidYMid meet'},
    ...[0,0.25,0.5,0.75,1].map((v,i)=>h('g',{key:i},
      h('line',{x1:padL,y1:y(maxMs*v),x2:width-padR,y2:y(maxMs*v),stroke:'currentColor',strokeOpacity:0.12}),
      h('text',{x:padL-7,y:y(maxMs*v)+3,fill:'currentColor',fontSize:10,textAnchor:'end'},(maxMs*v/1000).toFixed(1)+'s')
    )),
    ...group.map((run,i)=>h('polyline',{key:i,fill:'none',stroke:'var(--ka-accent)',strokeWidth:2.6,strokeLinecap:'round',strokeLinejoin:'round',points:run.map(row=>`${x(row.index)},${y(row.ms)}`).join(' ')})),
    ...valid.map(row=>h('circle',{key:row.index,cx:x(row.index),cy:y(row.ms),r:3.7,fill:'var(--ka-accent)',stroke:'var(--ka-surface)',strokeWidth:1.5},
      h('title',null,`${dateLabel(row.hour)} · ${ms(row.ms)} (${nfmt(row.n)})`)
    ))
  ))
}

function OverviewPage({status,ops,onNavigate,verificationError,onRetry}){
  if(status?.partial){
    const providers=(status.providers||[]).filter(p=>p.enabled!==false)
    const count=providers.reduce((n,p)=>n+(p.models?.length||0),0)
    return h('div',{className:'ka-page ka-overview-page'},
      h(Metrics,{items:[
        {k:tr('ui.703c9eb0f092'),v:String(providers.length)},
        {k:tr('ui.98fd0cbd9c31'),v:String(count)},
        {k:tr('ui.23ba1958581f'),v:modePackName(status.mode||{})},
        {k:'KiroCrew',v:'…'}
      ]}),
      h(Panel,{title:tr(verificationError?'perf.host_failed':'perf.verifying_host'),description:tr(verificationError?'perf.host_failed_note':'perf.verifying_note')},
        verificationError?h('div',null,h('div',{className:'ka-err',role:'alert'},verificationError),h('button',{className:'ka-btn small',onClick:onRetry},tr('perf.retry_host'))):h('div',{className:'ka-muted',role:'status','aria-busy':true},tr('perf.background_validation'))))
  }
  const o=status.overview||{}
  const d=Array.isArray(status.diagnostics?.hourly)?status.diagnostics:(Array.isArray(ops?.summary?.hourly)?ops.summary:(o.diagnostics||status.diagnostics||{}))
  const providers=(status.providers||[]).filter(p=>p.enabled!==false)
  const pc=o.provider_count??providers.length
  const mc=o.model_count??providers.reduce((n,p)=>n+(p.models?.length||0),0)
  const integ=o.integration||status.integration||{}
  const mode=status.mode||{}
  const harness=status.harness||integ.harness||{}
  const harnessSelected=!!harness.kiro_byo_selected
  const configured=pc>0
  // The backend overview owns the operational-health decision. A successful
  // Gateway integration can be fully operational even when the separate
  // Harness selector cache has not refreshed to "kiro-byo". Do not keep the
  // setup wizard on screen after the backend has declared the app ready.
  const backendReady=o.health?.state==='ready'
  // A source-guarded host integration is not a native executable override.
  // Installation is not ACP proof, but it must not be displayed as "missing".
  const hostIntegrationMode=integ.deployment_mode==='source-guarded-acp-gateway'
  const hostInstalled=hostIntegrationMode&&!!integ.installed
  const hostReady=hostInstalled&&!integ.restart_required&&!integ.repairable&&
    (!!integ.active||!!integ.restart_observed)
  const integrated=hostIntegrationMode
    ?hostReady
    :!!integ.native_engine?.verified_by_session&&!integ.legacy_patches_present
  // Fallback for older status payloads; current payloads use authoritative
  // backend health. Merely missing a selector flag must not hide telemetry.
  const showOperationalDashboard=backendReady||(configured&&integrated&&harnessSelected)
  const failed=d.failed||0
  const banner=(o.alerts||[])[0]

  // Overview is for aggregate health/trends. Completed request details and
  // recoverable run checkpoints have their own pages and must not be treated
  // as a live activity feed merely because a saved Run says "running".
  const hourly=Array.isArray(d.hourly)?d.hourly:[]
  const hoursWithLatency=hourly.filter(bucket=>Number(bucket.requests||0)>0&&Number(bucket.avg_ms)>0).length
  const last24=d.last24||{}
  const total24=Number(last24.requests||0)
  const success24=Number(last24.success||0)
  const failure24=Number(last24.failed||0)
  const performancePanel=h(Panel,{
    title:tr("ui.f82648443829"),
    description:tr("ui.5efa61683f7f"),
    action:h('button',{className:'ka-btn ghost small',onClick:()=>onNavigate('records')},tr("ui.485bf02b047a"))
  },h('div',{className:'ka-overview-trends'},
    h('div',{className:'ka-overview-trend-metrics'},
      h('div',{className:'ka-perf-item'},h('div',{className:'label'},tr("ui.3b97aae18731")),h('div',{className:'value'},nfmt(total24))),
      h('div',{className:'ka-perf-item'},h('div',{className:'label'},tr("ui.df9dc72f2d6e")),h('div',{className:total24?'value ka-ok':'value'},total24?pct(success24/total24):'—')),
      h('div',{className:'ka-perf-item'},h('div',{className:'label'},tr("ui.3e3c8068bb0e")),h('div',{className:'value ka-err'},nfmt(failure24))),
      h('div',{className:'ka-perf-item'},h('div',{className:'label'},tr("ui.b83484682e7b")),h('div',{className:'value'},ms(last24.avg_total_ms)))
    ),
    h('div',{className:'ka-overview-chart-head'},tr('chart.hourly_average'),h('span',{className:'ka-muted'},tr('chart.actual_samples'))),
    h(LatencyTrend,{hourly}),
    hoursWithLatency===1?h('div',{className:'ka-overview-single-note'},tr('chart.single_hour_sample')):null,
    h('div',{className:'ka-overview-chart-axis'},h('span',null,tr("ui.eb3f3f03b43b")),h('span',null,tr("ui.a511e8442ff2"))),
    !total24?h('div',{className:'ka-muted',style:{fontSize:'10px'}},tr("ui.6dea020d8cec")):null
  ))

  const providerPanel=h(Panel,{title:tr("ui.ed8f7c5676e5"),className:'ka-overview-providers',action:h('button',{className:'ka-btn ghost small',onClick:()=>onNavigate('providers')},tr('ui.703c9eb0f092'))},
    h('div',{className:'ka-provider-health-list'},
      ...providers.map(p=>h('div',{className:'ka-provider-health-row',key:p.id},
        h('div',{className:'ka-provider-health-name'},dot(p.credential?.configured||!p.credential?.required?'':'warn'),h('span',null,p.name)),
        h('div',{className:'ka-provider-health-meta'},
          h('div',null,tr("ui.46f98924944e",{v0:(p.model_count||p.models?.length||0)})),
          h('div',null,p.transport_label||'Provider')
        )
      ))
    )
  )

  const readyOverview=h('div',{className:'ka-overview-main ka-overview-trend-layout'},
    performancePanel,
    h('div',{className:'ka-overview-side'},providerPanel,
      h(Panel,{className:'ka-overview-measures'},
        h('div',{className:'ka-overview-mini'},
          ...[[tr('ui.f4b9b82a1821'),ms(last24.median_upstream_ms)],[tr('ui.cd53a7b1b38f'),ms(last24.median_tool_ms)],[tr('ui.fa5077f212e3'),(d.usage_summary?d.usage_summary.cache_read_token_share:d.cache_hit_rate)==null?'—':pct(d.usage_summary?d.usage_summary.cache_read_token_share:d.cache_hit_rate)]].map(([label,value],i)=>
            h('div',{className:'ka-overview-mini-stat',key:i},h('span',null,label),h('b',null,value),
              i===2&&d.cache_hit_rate!=null&&Number.isFinite(Number(d.cache_hit_rate))&&Number(d.cache_hit_rate)>=0&&Number(d.cache_hit_rate)<=1?h('div',{className:'ka-bar','aria-hidden':true},h('i',{style:{width:`${Number(d.cache_hit_rate)*100}%`}})):null)))))
  )

  const setupOverview=h('div',{className:'ka-overview-main ka-overview-setup'},
    h(Panel,{title:tr("ui.60ff13354933"),description:tr("ui.46b8eeb03fc9"),className:'ka-setup-panel'},
      h('div',{className:'ka-setup-steps'},
        h('div',{className:'ka-card soft ka-setup-step'},
          h('div',{className:'ka-setup-step-copy'},
            h('div',{className:'ka-card-title'},tr("ui.5b2a5cfa0dda")),
            h('div',{className:'ka-muted ka-setup-step-desc'},tr("ui.061a2091ba95"))
          ),
          h('button',{className:'ka-btn primary',onClick:()=>onNavigate('providers')},configured?tr("ui.5be9cb29c036"):tr("ui.3f55a222eae4"))
        ),
        h('div',{className:'ka-card soft ka-setup-step'},
          h('div',{className:'ka-setup-step-copy'},
            h('div',{className:'ka-card-title'},tr("ui.127d6d58af42")),
            h('div',{className:'ka-muted ka-setup-step-desc'},tr("ui.564aad5ca53d"))
          ),
          h('button',{className:'ka-btn',onClick:()=>onNavigate('integration')},integrated?tr("ui.857329ea0167"):tr("ui.c6597da6a476"))
        ),
        h('div',{className:'ka-card soft ka-setup-step'},
          h('div',{className:'ka-setup-step-copy'},
            h('div',{className:'ka-card-title'},tr("ui.d6672a63fbea")),
            h('div',{className:'ka-muted ka-setup-step-desc'},harnessSelected?tr("ui.fe0e37449253"):tr("ui.727d65957cca"))
          ),
          h('button',{className:'ka-btn',onClick:()=>onNavigate('integration')},harnessSelected?tr("ui.25d284315063"):tr("ui.e17629d98c86"))
        )
      )
    ),
    h(Panel,{title:tr("ui.d27e7c503367")},
      h('dl',{className:'ka-kv'},
        h('dt',null,tr("ui.112c8e39cb01")),h('dd',{className:'ka-ok'},tr("ui.516eef3948e0")),
        h('dt',null,tr("ui.1ad60374f24a")),h('dd',null,tr("ui.60930bc026c0",{v0:(o.native_tool_count??status.native_tools?.length??0)})),
        h('dt',null,tr("ui.87b911936bdc")),h('dd',null,tr("ui.61ac71edf17f",{v0:(o.session_capability_count??status.runtime_capabilities?.session_capabilities?.length??0)})),
        h('dt',null,tr("ui.acdf4e545ad5")),h('dd',{className:failed?'ka-err':'ka-ok'},tr("ui.60930bc026c0",{v0:(failed)}))
      )
    )
  )

  return h('div',{className:'ka-page ka-overview-page'},
    banner&&banner.id!=='ready'?h('div',{className:`ka-banner ${banner.tone==='error'?'err':'warn'}`},
      h('div',{className:'ka-banner-icon'},banner.tone==='error'?'×':'!'),
      h('div',{style:{flex:1}},h('strong',null,tOptional(`alert.${banner.id}.title`,banner.title)),h('small',null,banner.id==='integration-session-evidence'&&integ.host_acp_diagnostic?tOptional(`integration.host_acp_diagnostic.${integ.host_acp_diagnostic}`,banner.detail):tOptional(`alert.${banner.id}.detail`,banner.detail,{v0:failed}))),
      h('button',{className:'ka-btn small',onClick:()=>onNavigate(banner.action||'overview')},banner.action==='providers'?tr("ui.cb8504781dcf"):banner.action==='integration'?tr("ui.c6597da6a476"):banner.action==='records'?tr("ui.e1be09cd83b3"):tr("ui.f7acefd2d4cd"))
    ):null,
    h(Metrics,{items:[
      {k:tr("ui.703c9eb0f092"),v:String(pc),sub:pc?tr("ui.dc7cd22f34a0"):tr("ui.5838d0141870")},
      {k:tr("ui.98fd0cbd9c31"),v:String(mc),sub:mc?tr("ui.4b49af04273e"):tr("ui.c9d9e1442190")},
      {k:tr("ui.23ba1958581f"),v:String(mode?.pack||'').toLowerCase()==='core'?'—':modePackName(mode),sub:'Mode'},
      {k:'KiroCrew',v:hostInstalled?(hostReady?tr('ui.df74584c3c8b'):
        (integ.restart_required?tr('integration.legacy_restart'):tr('integration.legacy_verification_pending'))):
        integrated?(harnessSelected?tr("ui.df74584c3c8b"):tr("ui.db8cba8ce2ab")):tr("ui.6789578c2eba"),sub:o.crew_version||status.integration?.crew_version||'—',tone:(backendReady||integrated)?'ka-ok':'ka-warn'}
    ]}),
    showOperationalDashboard?readyOverview:setupOverview
  )
}

function ProvidersPage({providers,presets,onReload,onNavigate,onOpenModels,focusProvider=null}){
  const [selectedId,setSelectedId]=useState(providers[0]?.id||'')
  const [key,setKey]=useState('')
  const [manualIds,setManualIds]=useState('')
  const [busy,setBusy]=useState(false)
  const [inventory,setInventory]=useState(null)
  const [inspecting,setInspecting]=useState(false)
  const [inventoryFilter,setInventoryFilter]=useState('all')
  const [modelSearch,setModelSearch]=useState('')
  const [modelVisibilityFilter,setModelVisibilityFilter]=useState('active')
  const [selectedModels,setSelectedModels]=useState([])
  const [changingVisibility,setChangingVisibility]=useState(false)
  const [togglingProvider,setTogglingProvider]=useState(false)
  const providerToggleLock=useRef(false)
  const inventoryRevision=useRef(0)
  useEffect(()=>{
    if(focusProvider&&providers.some(p=>p.id===focusProvider))setSelectedId(focusProvider)
  },[focusProvider,providers])

  useEffect(()=>{
    if(providers.length&&!providers.some(p=>p.id===selectedId)) setSelectedId(providers[0].id)
  },[providers,selectedId])
  useEffect(()=>{inventoryRevision.current+=1;setInventory(null);setInspecting(false);setInventoryFilter('all');setModelSearch('');setModelVisibilityFilter('active');setSelectedModels([])},[selectedId])

  const p=providers.find(x=>x.id===selectedId)
  const inspectCatalog=async()=>{
    if(!p)return
    const revision=++inventoryRevision.current
    setInspecting(true)
    try{
      const result=await api(`/providers/${encodeURIComponent(p.id)}/inspect-catalog`,{method:'POST',body:'{}'})
      if(revision===inventoryRevision.current){setInventory(result.inventory||null);setInventoryFilter('all')}
    }catch(e){if(revision===inventoryRevision.current)alert(e.message)}
    finally{if(revision===inventoryRevision.current)setInspecting(false)}
  }

  const refresh=async()=>{
    if(!p)return
    // A late inventory response must not restore a pre-refresh model list.
    inventoryRevision.current+=1
    setInspecting(false)
    setBusy(true)
    try{
      await api(`/providers/${encodeURIComponent(p.id)}/refresh`,{method:'POST',body:'{}'})
      setInventory(null)
      await onReload()
    }catch(e){alert(e.message)}finally{setBusy(false)}
  }

  const addModels=async()=>{
    if(!p)return
    const ids=[...new Set(manualIds.split(/[\s,;]+/).map(x=>x.trim()).filter(Boolean))]
    if(!ids.length||ids.length>300)return
    setBusy(true)
    try{
      await api(`/providers/${encodeURIComponent(p.id)}/models/manual`,{
        method:'POST',body:JSON.stringify({model_ids:ids})
      })
      setManualIds('')
      await onReload()
      notifyCrewModeChanged('models')
    }catch(e){alert(e.message)}finally{setBusy(false)}
  }

  const changeVisibility=async(modelIds,hidden)=>{
    if(!p||!modelIds.length||changingVisibility)return
    if(hidden&&!confirm(tr('provider.manage.confirm_hide',{v0:modelIds.length})))return
    setChangingVisibility(true)
    try{
      await api(`/providers/${encodeURIComponent(p.id)}/model-visibility`,{
        method:'PUT',body:JSON.stringify({model_ids:modelIds,hidden})
      })
      setSelectedModels([])
      await onReload()
      notifyCrewModeChanged('models')
    }catch(e){alert(e.message)}finally{setChangingVisibility(false)}
  }
  const toggleSelectedModel=id=>setSelectedModels(prev=>prev.includes(id)?prev.filter(item=>item!==id):[...prev,id])

  const replace=async()=>{
    if(!p||!key)return
    setBusy(true)
    try{
      await api(`/providers/${encodeURIComponent(p.id)}/credential`,{method:'PUT',body:JSON.stringify({api_key:key})})
      setKey('')
      await onReload()
    }catch(e){alert(e.message)}finally{setBusy(false)}
  }

  const remove=async()=>{
    if(!p||!confirm(tr("ui.5e82d26cd633",{v0:(p.name)})))return
    try{
      await api(`/providers/${encodeURIComponent(p.id)}`,{method:'DELETE'})
      setSelectedId('')
      await onReload()
    }catch(e){alert(e.message)}
  }

  const activeProviders=providers.filter(x=>x.enabled!==false)
  const disabledProviders=providers.filter(x=>x.enabled===false)
  const toggleProvider=async x=>{
    if(providerToggleLock.current)return
    providerToggleLock.current=true;setTogglingProvider(true)
    try{
      await api(`/providers/${encodeURIComponent(x.id)}/enabled`,{method:'PUT',body:JSON.stringify({enabled:x.enabled===false})})
      inventoryRevision.current+=1;setInventory(null);setInspecting(false);setSelectedModels([])
      invalidateAccountPageCache()
      notifyCrewModeChanged('models')
      await onReload()
      if(x.enabled!==false&&x.id===selectedId)setSelectedId(activeProviders.find(y=>y.id!==x.id)?.id||x.id)
    }catch(e){alert(e.message)}finally{providerToggleLock.current=false;setTogglingProvider(false)}
  }
  const providerRow=x=>h('div',{key:x.id,className:`ka-provider-list-row ${x.id===selectedId?'on':''} ${x.enabled===false?'off':''}`},
    h('button',{type:'button',className:'ka-provider-list-copy',onClick:()=>setSelectedId(x.id)},
      h('div',{className:'title',title:x.name},x.name),
      h('span',{className:`ka-chip ${x.enabled===false?'':x.credential?.configured||!x.credential?.required?'ok':'warn'}`},
        x.enabled===false?tr('provider.toggle.off'):x.credential?.configured||!x.credential?.required?tr('ui.dc7cd22f34a0'):tr('ui.a450ea05de9f')),
      h('div',{className:'sub'},tr('ui.46f98924944e',{v0:x.model_count||x.models?.length||0}))),
    h('button',{type:'button',role:'switch','aria-checked':x.enabled!==false,
      'aria-label':`${x.name} — ${tr('provider.toggle.label')}`,title:tr('provider.toggle.label'),
      className:`ka-provider-switch ${x.enabled!==false?'on':''}`,disabled:togglingProvider||busy||changingVisibility||inspecting,
      onClick:()=>toggleProvider(x)},h('span',{'aria-hidden':true})))
  const providerList=providers.length?h('div',{className:'ka-scroll ka-list'},
    ...activeProviders.map(providerRow),
    disabledProviders.length?h('details',{className:'ka-provider-disabled-group'},
      h('summary',null,tr('provider.toggle.group',{v0:disabledProviders.length})),
      h('div',{className:'ka-list'},...disabledProviders.map(providerRow))):null
  ):h('div',{className:'ka-empty'},tr('ui.95c48c97579d'))

  let detail=h('div',{className:'ka-empty'},tr("ui.25e1d91e8328"))
  if(p?.enabled===false){
    detail=h('div',{className:'ka-empty'},tr('provider.toggle.note'),h('button',{className:'ka-btn small',disabled:togglingProvider,onClick:()=>toggleProvider(p)},tr('provider.toggle.on')))
  }else if(p){
    // Supplier management is a compact inventory, not a second capability editor.
    // Internal invocation IDs and capability provenance remain available in
    // the model drawer, but are not repeated as tiny subtitles in this list.
    const allConfiguredModels=p.models||[]
    const visibilityCounts={all:allConfiguredModels.length,
      active:allConfiguredModels.filter(m=>!m.hidden).length,
      hidden:allConfiguredModels.filter(m=>m.hidden).length}
    const shownModels=allConfiguredModels.filter(m=>
      (modelVisibilityFilter==='all'||(modelVisibilityFilter==='hidden'?m.hidden:!m.hidden))&&
      (`${modelDisplayName(m)} ${m.name||''} ${m.id||''}`.toLowerCase().includes(modelSearch.trim().toLowerCase())))
    // A live projection of the same provider-instance effective model facts used
    // by the model drawer. Unknown is not unsupported, and profile declarations
    // are never represented as verified API capabilities.
    const keyAbilities=m=>{
      const caps=m.capabilities_preview??m.capabilities??{}
      const input=Array.isArray(caps.input_modalities)?caps.input_modalities:[]
      const output=Array.isArray(caps.output_modalities)?caps.output_modalities:[]
      const has=(items,name)=>items.some(value=>String(value).trim().toLowerCase()===name)
      const manual=m.manual_capabilities?.field_status||{}
      const declared=field=>manual[field]==='active'
      const tags=[]
      if(has(input,'image'))tags.push(['vision','provider.ability.vision',declared('input_modalities')])
      if(caps.tool_use===true)tags.push(['tools','provider.ability.tools',declared('tool_use')])
      if(caps.reasoning?.thinking?.supported===true)tags.push(['reasoning','provider.ability.reasoning',declared('reasoning_supported')])
      if(has(input,'audio')||has(output,'audio'))tags.push(['audio','provider.ability.audio',declared('input_modalities')||declared('output_modalities')])
      if(has(input,'video')||has(output,'video'))tags.push(['video','provider.ability.video',declared('input_modalities')||declared('output_modalities')])
      if(m.profile_notes?.field_status?.structured_outputs==='active'&&
          m.profile_notes?.fields?.structured_outputs===true)
        tags.push(['structured','provider.ability.structured',true])
      return tags
    }
    const limitsSummary=m=>{
      const caps=m.capabilities_preview??m.capabilities??{}
      const known=x=>Number.isSafeInteger(x)&&x>0?humanSize(x):''
      const context=known(caps.context_window),output=known(caps.max_output_tokens)
      return context||output?`${context} / ${output}`:''
    }
    const modelRows=shownModels.map(m=>{
      const abilities=keyAbilities(m)
      return h('div',{className:`ka-provider-model-line ${m.hidden?'is-hidden':''}`,key:m.id},
        h('label',{className:'ka-provider-model-name'},
          h('input',{type:'checkbox',checked:selectedModels.includes(m.id),
            onChange:()=>toggleSelectedModel(m.id),'aria-label':tr('provider.manage.select_model',{v0:modelDisplayName(m)})}),
          h('strong',{title:m.id},modelDisplayName(m))
        ),
        h('button',{className:'ka-provider-model-summary ka-provider-abilities',
          title:tr('provider.ability.open'),
          'aria-label':`${tr('provider.ability.open')} · ${p.name} / ${modelDisplayName(m)}`,
          onClick:()=>onOpenModels(p.id,m.id)},
          abilities.length?h('span',{className:'ka-provider-ability-tags'},
            ...abilities.slice(0,3).map(([id,key,declared])=>
              h('span',{key:id,className:`ka-provider-ability-tag ${declared?'declared':''}`,
                title:declared?tr('provider.ability.declared'):tr('provider.ability.open')},tr(key))),
            abilities.length>3?h('span',{className:'ka-provider-ability-more'},`+${abilities.length-3}`):null
          ):h('span',{className:'ka-provider-ability-unknown'},tr('provider.ability.unknown'))
        ),
        h('span',{className:'ka-provider-model-limits',title:tr('provider.manage.limits_title')},limitsSummary(m)),
        h('span',{className:`ka-provider-visibility ${m.hidden?'hidden':''}`},m.hidden?tr('provider.manage.hidden'):tr('provider.manage.active'))
      )
    })
    const inventoryRows=(inventory?.models||[]).slice(0,300)
    const itemIsUnknown=m=>(m.task_types||[]).includes('unknown')||m.classification_evidence==='id-only-unverified'
    const counts={all:inventoryRows.length,agent:inventoryRows.filter(m=>m.agent_candidate===true&&!itemIsUnknown(m)).length,
      other:inventoryRows.filter(m=>m.agent_candidate!==true&&!itemIsUnknown(m)).length,
      unknown:inventoryRows.filter(itemIsUnknown).length}
    const visibleInventoryRows=inventoryRows.filter(m=>inventoryFilter==='all'||
      inventoryFilter==='agent'&&m.agent_candidate===true&&!itemIsUnknown(m)||
      inventoryFilter==='other'&&m.agent_candidate!==true&&!itemIsUnknown(m)||
      inventoryFilter==='unknown'&&itemIsUnknown(m))
    const inventoryDisplay=visibleInventoryRows.map(m=>
      h('div',{className:'ka-provider-model-line ka-provider-inventory-line',key:m.id},
        h('strong',{title:m.id},modelDisplayName(allConfiguredModels.find(row=>row.id===m.id)||m)),
        h('span',null,(m.task_types||[]).filter(t=>t!=='unknown').map(x=>tOptional('adaptive.option.'+x,x)).join(' / ')||tr('provider.manage.unidentified')),
        h('span',null,m.agent_candidate?tr('provider.manage.agent_candidate'):tr('provider.manage.other_type')),
        h('span',null,m.classification_evidence==='id-only-unverified'?tr('provider.manage.unverified'):tr('provider.manage.discovered'))
      )
    )
    const selectedVisible=shownModels.filter(m=>selectedModels.includes(m.id))
    const selectedActive=selectedVisible.filter(m=>!m.hidden).map(m=>m.id)
    const selectedHidden=selectedVisible.filter(m=>m.hidden).map(m=>m.id)
    detail=h('div',{className:'ka-provider-detail'},
      h('div',{className:'ka-grid2'},
        h('dl',{className:'ka-kv'},
          h('dt',null,tr("ui.69fffaf196a3")),h('dd',null,p.instance_id||p.id),
          h('dt',null,tr("ui.b0c431675bce")),h('dd',null,p.transport_label||p.provider_transport_label||'OpenAI Compatible'),
          h('dt',null,tr("ui.131caf7289b9")),h('dd',{className:p.credential?.configured||!p.credential?.required?'ka-ok':'ka-warn'},p.credential?.configured||!p.credential?.required?tr("ui.dc7cd22f34a0"):tr("ui.568323ca97c9")),
          h('dt',null,tr("ui.98fd0cbd9c31")),h('dd',null,String(p.model_count||p.models?.length||0))
        ),
        h('div',null,
          h('label',{className:'ka-field'},
            h('span',null,tr("ui.cac94abd313a")),
            h('input',{className:'ka-input',type:'password',value:key,onChange:e=>setKey(e.target.value),placeholder:tr("ui.9f42daf7576e")})
          ),
          h('div',{className:'ka-row',style:{marginTop:'7px'}},
            h('button',{className:'ka-btn small',disabled:busy||!key,onClick:replace},tr("ui.310b4df5c9bf")),
            h('button',{className:'ka-btn small',disabled:busy,onClick:refresh},busy?tr("ui.ea0ab1492cb2"):tr("ui.d5500388c783")),
            h('button',{className:'ka-btn small',disabled:busy||inspecting,onClick:inspectCatalog},inspecting?tr('model_intelligence.loading'):tr('model_intelligence.inspect')),
            h('button',{className:'ka-btn danger small',onClick:remove},tr("ui.3755f56f2f83"))
          )
        )
      ),
      h('details',{className:'ka-provider-manual-catalog',style:{marginTop:'12px'}},
        h('summary',null,tr('provider.manage.add_ids')),
        h('p',{className:'ka-muted'},tr('provider.manage.ids_help')),
        h('textarea',{className:'ka-input',rows:3,value:manualIds,
          onChange:e=>setManualIds(e.target.value),
          placeholder:'model-id-1\nmodel-id-2\nmodel-id-3',
          'aria-label':tr('provider.manage.ids_field'),style:{marginTop:'8px',width:'100%'}}),
        h('button',{className:'ka-btn small',disabled:busy||!manualIds.trim(),onClick:addModels},tr('provider.manage.save_ids'))
      ),
      h('div',{className:'ka-sep'}),
      h('div',{className:'ka-between'},
        h('strong',{className:'ka-provider-section-title'},inventory?tr('provider.manage.inventory_title'):tr('provider.manage.manage_title')),
        h('button',{className:'ka-btn ghost small',onClick:()=>inventory?setInventory(null):onNavigate('models')},
          inventory?tr('model_intelligence.back'):tr('model_intelligence.view_agent'))
      ),
      h('div',{className:'ka-provider-model-stats'},
        inventory?tr('provider.manage.inventory_summary',{v0:inventory.total||inventoryRows.length,v1:counts.agent}):
         tr('provider.manage.model_summary',{v0:visibilityCounts.all,v1:visibilityCounts.active,v2:visibilityCounts.hidden})
      ),
      inventory?h('div',{className:'ka-provider-inventory-tabs'},...['all','agent','other','unknown'].map(key=>
        h('button',{key,className:`ka-btn small ${inventoryFilter===key?'on':''}`,onClick:()=>setInventoryFilter(key)},
          `${tr('adaptive.filter.'+key)} (${counts[key]})`))):
        h('div',{className:'ka-provider-model-toolbar'},
          h('input',{className:'ka-input',type:'search',placeholder:tr('provider.manage.search_models'),value:modelSearch,
            onChange:e=>setModelSearch(e.target.value),'aria-label':tr('provider.manage.search_models')}),
          h(KSelect,{value:modelVisibilityFilter,onChange:value=>{setModelVisibilityFilter(value);setSelectedModels([])},
            ariaLabel:tr('provider.manage.visibility_label'),options:[
              {value:'active',label:tr('provider.manage.active_models')},{value:'hidden',label:tr('provider.manage.hidden')},{value:'all',label:tr('provider.manage.all_visibility')} ]}),
          h('div',{className:'ka-provider-batch-actions'},
            h('button',{className:'ka-btn small',disabled:changingVisibility||busy||!selectedActive.length,
              onClick:()=>changeVisibility(selectedActive,true)},tr('provider.manage.hide_selected',{v0:selectedActive.length})),
            h('button',{className:'ka-btn small',disabled:changingVisibility||busy||!selectedHidden.length,
              onClick:()=>changeVisibility(selectedHidden,false)},tr('provider.manage.restore_selected',{v0:selectedHidden.length}))
          )
        ),
      h('div',{className:'ka-provider-model-scroll'},
        h('div',{className:`ka-provider-model-head ${inventory?'ka-provider-inventory-line':''}`},
          h('span',null,tr('provider.manage.model')),h('span',{title:tr('provider.ability.note')},inventory?tr('provider.manage.task_type'):tr('provider.ability.header')),
          h('span',null,inventory?tr('provider.manage.applicability'):tr('model_v4.context_output')),h('span',null,tr('provider.manage.status'))
        ),
        ...(inventory?inventoryDisplay:modelRows),
        !(inventory?inventoryDisplay:modelRows).length?h('div',{className:'ka-provider-empty-models'},tr('provider.manage.no_models')):null
      ),
      !inventory?h('div',{className:'ka-provider-model-footnote'},tr('provider.ability.note'),' · ',
        tr('provider.manage.visibility_note')):null,
      h('button',{className:'ka-btn small',style:{marginTop:'8px'},onClick:()=>onOpenModels(p.id)},tr('adaptive.manage_models'))
    )
  }

  return h('div',{className:'ka-page'},
    h('div',{className:'ka-provider-layout'},
      h('div',{className:'ka-provider-left'},
        h(Panel,{title:tr("ui.3f55a222eae4"),className:'ka-provider-add'},
          h(ProviderForm,{presets,onSaved:async provider=>{await onReload();if(provider?.id)setSelectedId(provider.id)}})
        ),
        h(Panel,{title:tr("ui.e93fd8fe09b1"),description:tr("ui.bc32d0bd02f9",{v0:activeProviders.length}),className:'fill'},providerList)
      ),
      h(Panel,{title:p?p.name:tr("ui.50ab1ef28aa8"),description:p?p.base_url:tr("ui.4895ce96ce21"),className:'fill'},detail)
    )
  )
}


// R3: display-only declarations. Runtime reasoning preference and Type effort
// deliberately remain in their original controls; this editor never probes.
const MODALITIES=['text','image','audio','video','file','spatial','action','state','vector']
const TASKS=['agent_chat','text_generation','embedding','rerank','image_generation',
  'image_edit','video_generation','video_edit','music_generation','speech_synthesis','transcription',
  'audio_generation','world_generation','world_reconstruction','simulation',
  'workflow','decision','classification','scoring','reward','moderation',
  'robotics','time_series','code_generation','multimodal_understanding',
  'information_extraction','translation_summarization','object_detection','image_segmentation',
  'three_d_generation_reconstruction','tabular_prediction','bio_sequence_protein',
  'molecular_materials','action_environment_prediction','video_understanding','ocr_document_understanding','unknown']
// The status API mirrors the backend's manual-capability validator. Keep the
// constants below for older BYO hosts and UI/offline tests; on a connected host
// both the filters and the editor use the same backend vocabulary.
// Fallback only for hosts that predate the read-only task group vocabulary.
// The server owns the canonical taxonomy; the editor keeps individual task IDs.
// Backend is authoritative for protocol choices; UI fallbacks are only used
// before the first /status response. Never infer executability from a model ID.
const PROFILE_VALUE_FALLBACK={
  api_mode:['chat','responses','messages','embedding','rerank','image','audio','video','other'],
  speech_protocol:['openai_audio_speech','chat_assistant_audio'],
  transcription_protocol:['openai_audio_transcriptions'],
  media_protocol:['byo_media_v1','media_json_v1','openai_images_edits'],
  video_protocol:['openai_videos_async','openai_videos_async_json','cmr_videos_async'],
  version_status:['active','preview','legacy','deprecated','retired','unknown'],
}
function capabilityVocabulary(server){
  const list=(key,fallback)=>Array.isArray(server?.[key])&&server[key].length&&
    server[key].every(x=>typeof x==='string')?[...new Set(server[key])]:fallback
  const profileValues=Object.fromEntries(Object.entries(PROFILE_VALUE_FALLBACK).map(([key,fallback])=>{
    const source=server?.profile_values?.[key]
    return [key,Array.isArray(source)&&source.length&&source.every(x=>typeof x==='string')?
      [...new Set(source)]:fallback]
  }))
  return {task_types:list('task_types',TASKS),modalities:list('modalities',MODALITIES),
    effort_levels:list('effort_levels',LEVELS),profile_values:profileValues}
}
// UI groups are not a provider capability assertion. All persisted IDs are stable.
const BASIC_TASKS=['agent_chat','text_generation','code_generation','multimodal_understanding',
  'image_generation','video_generation','transcription','speech_synthesis','embedding','rerank']
const SPECIAL_TASK_GROUPS=[
  ['language',['classification','information_extraction','translation_summarization','moderation']],
  ['vision',['object_detection','image_segmentation','video_understanding','ocr_document_understanding']],
  ['prediction',['tabular_prediction','time_series','reward']],
  ['science',['bio_sequence_protein','molecular_materials']],
  ['spatial',['three_d_generation_reconstruction','world_generation','robotics']]
]
const KNOWN_TASK_UI=new Set([...BASIC_TASKS,...SPECIAL_TASK_GROUPS.flatMap(row=>row[1])])
// Additional model metadata is informational and never switches on an Adapter.
// The backend validates these values per provider instance and deployment.
const PROFILE_GROUPS=[
  ['agent',[
    ['parallel_tool_calls','bool','并行工具调用'],['structured_outputs','bool','结构化输出 / JSON Schema'],
    ['json_mode','bool','JSON 模式'],['computer_use','bool','计算机操作接口']]],
  ['inference',[
    ['reasoning_budget_max','int','最大思考预算'],['temperature_adjustable','bool','可调 Temperature'],
    ['top_p_adjustable','bool','可调 Top-P'],['seed_supported','bool','支持 Seed'],
    ['logprobs_supported','bool','支持 Logprobs']]],
  ['limits',[
    ['streaming','bool','流式输出'],['batch_api','bool','批量 API'],
    ['prompt_cache','bool','提示词缓存'],['requests_per_minute','int','请求/分钟 (RPM)'],
    ['tokens_per_minute','int','Tokens/分钟 (TPM)']]],
  ['cost',[
    ['price_currency','currency','计费货币（ISO 4217）'],
    ['input_price_per_million','decimal','输入价格 / 百万 Tokens'],
    ['output_price_per_million','decimal','输出价格 / 百万 Tokens'],
    ['benchmark_note','note','评测或性能备注']]],
  ['compatibility',[
    ['api_mode','api','API 任务接口'],['speech_protocol','speech','TTS 执行协议（需核实）'],
    ['transcription_protocol','asr','ASR 执行协议（需核实）'],['video_protocol','video','视频执行协议（需核实）'],['media_protocol','media','共享媒体执行协议（需核实）'],['open_weights','bool','开放权重']]],
  ['lifecycle',[
    ['version_status','status','生命周期'],['release_date','date','发布日期'],
    ['deprecation_date','date','计划弃用日期'],['replacement_model','name','替代模型'],
    ['license','name','许可证']]],
]
const PROFILE_FIELDS=PROFILE_GROUPS.flatMap(group=>group[1])
function profileDraft(model){
  const saved=model.profile_notes||{},fields=saved.fields||{},statuses=saved.field_status||{}
  return Object.fromEntries(PROFILE_FIELDS.map(([key,type])=>[key,{mode:statuses[key]==='active'?'manual':'auto',
    value:statuses[key]==='active'?String(fields[key]):''}]))
}
function supplementalChanges(current,original){
  return PROFILE_FIELDS.flatMap(([field,type])=>{
    const now=current[field],before=original[field]
    if(!now||JSON.stringify(now)===JSON.stringify(before))return []
    if(now.mode==='auto')return [{field,mode:'auto'}]
    let value=now.value
    if(type==='bool'){
      if(value!=='true'&&value!=='false')return [{field,mode:'invalid'}]
      value=value==='true'
    }else if(type==='int'){
      const number=Number(value)
      if(!/^[0-9]+$/.test(value)||!Number.isSafeInteger(number)||number<1||number>4294967295)
        return [{field,mode:'invalid'}]
      value=number
    }else if(type==='decimal'){
      if(!/^(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,8})?$/.test(value))return [{field,mode:'invalid'}]
    }else if(type==='currency'){
      if(!/^[A-Z]{3}$/.test(value))return [{field,mode:'invalid'}]
    }else if(type==='date'){
      const d=new Date(value+'T00:00:00Z')
      if(!/^\d{4}-\d{2}-\d{2}$/.test(value)||!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==value)
        return [{field,mode:'invalid'}]
    }else if(!value||value.trim()!==value||value.length>(type==='note'?1000:160))return [{field,mode:'invalid'}]
    return [{field,mode:'manual',value}]
  })
}
function supplementalPersisted(model,updates){
  const fields=model?.profile_notes?.fields||{},status=model?.profile_notes?.field_status||{}
  return updates.every(c=>c.mode==='auto'?!Object.hasOwn(fields,c.field):
    status[c.field]==='active'&&JSON.stringify(fields[c.field])===JSON.stringify(c.value))
}
const COMMON_MODALITIES=['text','image','audio','video']
const LEVELS=['minimal','low','medium','high','xhigh','max']
const FIELDS=[
  ['task_types','list',TASKS],['input_modalities','list',MODALITIES],
  ['output_modalities','list',MODALITIES],['tool_use','boolean'],
  ['reasoning_supported','boolean'],['reasoning_can_disable','boolean'],
  ['effort_supported_levels','list',LEVELS],['effort_requires_thinking','boolean'],['context_window','positive'],
  ['max_output_tokens','positive'],
]

// One field vocabulary for the drawer and both JSON interchange directions.
// Every routed/manual and supplemental field must belong to exactly one group.
const CAPABILITY_JSON_GROUPS=[
  ['tasks',['task_types']],
  ['modalities',['input_modalities','output_modalities']],
  ['agent',['tool_use','parallel_tool_calls','structured_outputs','json_mode','computer_use']],
  ['inference',['reasoning_supported','reasoning_can_disable','effort_supported_levels','effort_requires_thinking',
    'reasoning_budget_max','temperature_adjustable','top_p_adjustable','seed_supported','logprobs_supported']],
  ['limits',['context_window','max_output_tokens','streaming','batch_api','prompt_cache',
    'requests_per_minute','tokens_per_minute']],
  ['cost',['price_currency','input_price_per_million','output_price_per_million','benchmark_note']],
  ['compatibility',['api_mode','speech_protocol','transcription_protocol','video_protocol','media_protocol','open_weights']],
  ['lifecycle',['version_status','release_date','deprecation_date','replacement_model','license']]
].map(([group,names])=>[group,names.map(name=>{
  const base=FIELDS.find(field=>field[0]===name)
  const extra=PROFILE_FIELDS.find(field=>field[0]===name)
  if(!base&&!extra)throw new Error('Capability JSON mapping missing: '+name)
  return [name,(base||extra)[1],base?'capability':'profile',base?.[2]]
})])


// Keep the JSON guide and JSON validator aligned with current backend choices,
// just as the capability drawer does (rather than frozen fallback IDs).
function currentCapabilityJsonGroups(vocabulary){
  const choices=capabilityVocabulary(vocabulary)
  return CAPABILITY_JSON_GROUPS.map(([group,fields])=>[group,fields.map(([field,type,scope,options])=>[
    field,type,scope,
    field==='task_types'?choices.task_types:
      field==='input_modalities'||field==='output_modalities'?choices.modalities:
        field==='effort_supported_levels'?choices.effort_levels:
      choices.profile_values[field]||options
  ])])
}

function automaticValue(model,field){
  const caps=model.capabilities||{},thinking=caps.reasoning?.thinking||{},effort=caps.reasoning?.effort||{}
  if(field==='task_types')return model.task_types||['unknown']
  if(field==='reasoning_supported')return thinking.supported
  if(field==='reasoning_can_disable')return thinking.can_disable
  if(field==='effort_supported_levels')return effort.levels||[]
  if(field==='effort_requires_thinking')return effort.requires_thinking
  return caps[field]
}
function declaredValue(model,field){
  // Backend separates raw discovery from verified deployment-bound user declarations.
  const manual=model.manual_capabilities||{}
  if(manual.field_status?.[field]!=='active')return automaticValue(model,field)
  const caps=model.capabilities_preview||{},thinking=caps.reasoning?.thinking||{},effort=caps.reasoning?.effort||{}
  if(field==='task_types')return model.task_types_preview||model.task_types||['unknown']
  if(field==='reasoning_supported')return thinking.supported
  if(field==='reasoning_can_disable')return thinking.can_disable
  if(field==='effort_supported_levels')return effort.levels||[]
  if(field==='effort_requires_thinking')return effort.requires_thinking
  return Object.hasOwn(caps,field)?caps[field]:automaticValue(model,field)
}
function changesPersisted(model,changes){
  const manual=model?.manual_capabilities||{}, fields=manual.fields||{}
  return changes.every(change=>change.mode==='auto'?!Object.hasOwn(fields,change.field):
    manual.field_status?.[change.field]==='active' &&
    JSON.stringify(fields[change.field])===JSON.stringify(change.value))
}
function initialEdits(model){
  const records=model.manual_capabilities?.fields||{}
  return Object.fromEntries(FIELDS.map(([field,type])=>{
    const saved=Object.hasOwn(records,field)
    const raw=saved?records[field]:automaticValue(model,field)
    const value=type==='list'?Array.isArray(raw)?[...raw]:[]:
      type==='boolean'?raw===true?'true':raw===false?'false':'unknown':
      Number.isInteger(raw)&&raw>0?String(raw):''
    return [field,{mode:saved?'manual':'auto',value}]
  }))
}
function readable(value,trFn){
  if(Array.isArray(value))return value.map(v=>trFn('adaptive.option.'+v)).join(' · ')||trFn('adaptive.unknown')
  if(value===true)return trFn('adaptive.supported')
  if(value===false)return trFn('adaptive.unsupported')
  return value===null||value===undefined||value===''?trFn('adaptive.unknown'):String(value)
}
function draftChanges(edits,original){
  return FIELDS.flatMap(([field,type])=>{
    const now=edits[field],before=original[field]
    if(!now||JSON.stringify(now)===JSON.stringify(before))return []
    if(now.mode==='auto')return [{field,mode:'auto'}]
    let value=now.value
    if(type==='boolean'){
      if(value!=='true'&&value!=='false')return [{field,mode:'invalid'}]
      value=value==='true'
    }else if(type==='positive'){
      const number=Number(value)
      if(!/^[0-9]+$/.test(String(value))||!Number.isSafeInteger(number)||number<1||number>4294967295)
        return [{field,mode:'invalid'}]
      value=number
    }
    return [{field,mode:'manual',value}]
  })
}
function CapTriangle(){return h('svg',{className:'ka-cap-triangle',viewBox:'0 0 20 20',width:20,height:20,'aria-hidden':'true'},
  h('path',{d:'M8 5 L13 10 L8 15',fill:'none',stroke:'currentColor',strokeWidth:1.7,strokeLinecap:'round',strokeLinejoin:'round'}))}
function CapDetail({label,children,className='',defaultOpen=false}){
  const [opened,setOpened]=useState(defaultOpen)
  return h('details',{className:`ka-cap-detail ${className}`,open:opened,
    onToggle:event=>setOpened(event.currentTarget.open)},
    h('summary',null,h(CapTriangle),h('span',null,label)),children)
}
function ModelCapabilityEditor({provider,model,api,tr,onClose,onSaved,vocabulary=null,embedded=false,leaveGuard=null}){
  const drawerRef=useRef(null)
  const contentRef=useRef(null)
  const scrollRestore=useRef(null)
  const choices=capabilityVocabulary(vocabulary)
  const fields=FIELDS.map(([field,type,items])=>[field,type,
    field==='task_types'?choices.task_types:
    field==='input_modalities'||field==='output_modalities'?choices.modalities:
    field==='effort_supported_levels'?choices.effort_levels:items])
  const visibleTasks=choices.task_types.filter(task=>task!=='unknown')
  const basicTasks=BASIC_TASKS.filter(task=>visibleTasks.includes(task))
  const legacyTasks=visibleTasks.filter(task=>!KNOWN_TASK_UI.has(task))
  const commonModalities=COMMON_MODALITIES.filter(value=>choices.modalities.includes(value))
  const advancedModalities=choices.modalities.filter(value=>!COMMON_MODALITIES.includes(value))
  const [edits,setEdits]=useState(()=>initialEdits(model))
  const [supplemental,setSupplemental]=useState(()=>profileDraft(model))
  const [viewMode,setViewMode]=useState('auto')
  const [baseline,setBaseline]=useState(()=>({edits:initialEdits(model),profile:profileDraft(model),revision:model.edit_revision}))
  const [pendingLeave,setPendingLeave]=useState(null)
  const [busy,setBusy]=useState(false)
  const [feedback,setFeedback]=useState(null)
  const [moreOpen,setMoreOpen]=useState(false)
  const [nameEditing,setNameEditing]=useState(false)
  const [nameValue,setNameValue]=useState('')
  const [nameBusy,setNameBusy]=useState(false)
  // Runtime diagnostics remain backend-only. Opening the JSON capability editor
  // must not fetch execution traces or model delegation summaries.
  // Shares the exact same provider-config field the model list / Supplier page
  // write, so a rename here shows up there and vice versa. Never touches id.
  const saveName=async value=>{
    setNameBusy(true)
    try{
      const result=await api(`/providers/${encodeURIComponent(provider.id)}/model-display-name`,{method:'PUT',body:JSON.stringify({model_id:model.id,display_name:(value||'').trim()})})
      const committed=result.provider?.models?.find(row=>row.id===model.id)
      if(!committed)throw new Error(tr('adaptive.save_error'))
      setNameEditing(false)
      await onSaved?.(committed)
      notifyCrewModeChanged('models')
    }catch(e){alert(e.message)}finally{setNameBusy(false)}
  }
  const records=model.manual_capabilities||{}
  const fieldStatus=records.field_status||{}
  // An editing session owns a fixed baseline and revision. Background catalogue
  // updates must not turn untouched automatic fields into unsaved changes.
  const original=baseline.edits,profileOriginal=baseline.profile
  const changes=viewMode==='manual'?draftChanges(edits,original):[]
  const profileChanges=viewMode==='manual'?supplementalChanges(supplemental,profileOriginal):[]
  const dirtyCount=changes.length+profileChanges.length
  const adoptDraft=next=>{
    const nextEdits=initialEdits(next),nextProfile=profileDraft(next)
    setBaseline({edits:nextEdits,profile:nextProfile,revision:next.edit_revision})
    setEdits(nextEdits);setSupplemental(nextProfile)
  }
  const changeMode=next=>{
    scrollRestore.current=contentRef.current?.scrollTop??null
    setViewMode(next)
  }
  useLayoutEffect(()=>{
    if(scrollRestore.current!==null&&contentRef.current){
      contentRef.current.scrollTop=scrollRestore.current
      scrollRestore.current=null
    }
  },[viewMode])
  const changeField=(field,patch)=>{
    setEdits(previous=>({...previous,[field]:{...previous[field],...patch,mode:patch.mode||'manual'}}))
    setFeedback(null)
  }
  useEffect(()=>{
    if(embedded)return
    const previous=document.activeElement
    drawerRef.current?.focus()
    return()=>previous?.focus?.()
  },[embedded])
  // Every exit path uses the same three-way decision. Clean drafts never prompt.
  const requestLeave=action=>{
    if(busy||pendingLeave)return
    if(dirtyCount){setPendingLeave(()=>action);return}
    action()
  }
  useLayoutEffect(()=>{
    if(!leaveGuard)return
    leaveGuard.current=requestLeave
    return()=>{if(leaveGuard.current===requestLeave)leaveGuard.current=null}
  })
  useEffect(()=>{
    if(!dirtyCount&&!busy)return
    const protect=event=>{event.preventDefault();event.returnValue=''}
    window.addEventListener('beforeunload',protect)
    return()=>window.removeEventListener('beforeunload',protect)
  },[dirtyCount,busy])
  const close=()=>requestLeave(onClose)
  const switchMode=next=>{
    if(busy||next===viewMode)return
    if(next==='manual'){
      adoptDraft(model);changeMode('manual');setFeedback(null)
      return
    }
    requestLeave(()=>{changeMode('auto')})
  }
  useEffect(()=>{
    if(embedded)return // Never trap Tab or Escape in a permanent side pane.
    const keydown=event=>{
      if(pendingLeave||isTextComposing(event))return
      if(event.key==='Escape'){event.preventDefault();close();return}
      if(event.key!=='Tab')return
      trapDialogTab(event,drawerRef.current)
    }
    window.addEventListener('keydown',keydown)
    return()=>window.removeEventListener('keydown',keydown)
  },[busy,dirtyCount,onClose,tr,viewMode,original,pendingLeave])
  const save=async()=>{
    if(busy||!dirtyCount)return false
    if([...changes,...profileChanges].some(item=>item.mode==='invalid')){
      setFeedback({error:true,message:tr('adaptive.invalid_number_or_boolean')});return false
    }
    setBusy(true);setFeedback(null)
    try{
      // Preserve the literal wire ID, including '/' or other reserved characters.
      const result=await api(`/providers/${encodeURIComponent(provider.id)}/model-capabilities`,{
        method:'PUT',body:JSON.stringify({model_id:model.id,changes,profile_changes:profileChanges,
          ...(baseline.revision?{expected_revision:baseline.revision}:{})})
      })
      const updated=result.provider?.models?.find(row=>row.id===model.id)
      if(!updated||!changesPersisted(updated,changes)||!supplementalPersisted(updated,profileChanges))throw new Error(tr('adaptive.save_error'))
      // Verify the persisted record through a separate GET: a 200 on PUT alone
      // is not proof that the current connection actually stored the edits.
      const snapshot=await api('/providers')
      const committed=snapshot.providers?.find(p=>p.id===provider.id)?.models?.find(row=>row.id===model.id)
      if(!committed||!changesPersisted(committed,changes)||!supplementalPersisted(committed,profileChanges))throw new Error(tr('adaptive.save_error'))
      // Apply the verified GET snapshot locally before leaving edit mode; no
      // second status request is needed to clear dirty state or update the button.
      await onSaved(committed)
      notifyCrewModeChanged('models')
      adoptDraft(committed);changeMode('auto')
      setFeedback({error:false,message:tr('adaptive.saved')})
      return true
    }catch(error){setFeedback({error:true,message:error.status===404?tr('adaptive.save_route_missing'):(error.message||tr('adaptive.save_error'))});return false}
    finally{setBusy(false)}
  }
  const resetAll=async()=>{
    if(busy||(!Object.keys(records.fields||{}).length&&!Object.keys(model.profile_notes?.fields||{}).length))return
    if(!window.confirm(tr('adaptive.reset_confirm')))return
    setBusy(true);setFeedback(null);setMoreOpen(false)
    const resetChanges=Object.keys(records.fields||{}).filter(field=>fields.some(row=>row[0]===field))
      .map(field=>({field,mode:'auto'}))
    const profileReset=Object.keys(model.profile_notes?.fields||{}).map(field=>({field,mode:'auto'}))
    try{
      const path=`/providers/${encodeURIComponent(provider.id)}/model-capabilities`
      await api(path,{method:'PUT',body:JSON.stringify({model_id:model.id,changes:resetChanges,profile_changes:profileReset,
        ...(model.edit_revision?{expected_revision:model.edit_revision}:{})})})
      const snapshot=await api('/providers')
      const committed=snapshot.providers?.find(p=>p.id===provider.id)?.models?.find(row=>row.id===model.id)
      if(!committed||!changesPersisted(committed,resetChanges)||!supplementalPersisted(committed,profileReset))throw new Error(tr('adaptive.save_error'))
      await onSaved(committed);notifyCrewModeChanged('models')
      adoptDraft(committed);changeMode('auto')
      setFeedback({error:false,message:tr('adaptive.reset_done')})
    }catch(error){setFeedback({error:true,message:error.message||tr('adaptive.save_error')})}
    finally{setBusy(false)}
  }
  const copyModelInfo=async()=>{
    setMoreOpen(false)
    const snapshot={provider_id:provider.id,provider_name:provider.name,
      model_id:model.id,capabilities:model.capabilities_preview||model.capabilities,
      task_types:model.task_types_preview||model.task_types,
      manual_status:records.status||'none',profile_notes:model.profile_notes||{}}
    try{await navigator.clipboard.writeText(JSON.stringify(snapshot,null,2))
      setFeedback({error:false,message:tr('adaptive.copied')})}
    catch{setFeedback({error:true,message:tr('adaptive.copy_failed')})}
  }
  const taskCheckboxes=(items,selected,edited,field)=>h('div',{className:'ka-cap-check-grid'},
    ...items.map(item=>h('label',{className:'ka-cap-choice',key:item},
      h('input',{type:'checkbox',checked:selected.includes(item),disabled:busy||!edited,
        onChange:event=>{
          const next=event.target.checked?[...selected.filter(x=>x!=='unknown'),item]:selected.filter(x=>x!==item)
          changeField(field,{value:next})
        }}),tr('adaptive.option.'+item))))
  const taskList=(field,value,edited)=>{
    const selected=Array.isArray(value)?value:[]
    return h('div',{className:'ka-cap-list-editor'},
      h('div',{className:'ka-cap-section-caption'},tr('adaptive.basic_tasks')),
      taskCheckboxes(basicTasks,selected,edited,field),
      h(CapDetail,{label:tr('adaptive.more_specialized'),className:'ka-cap-special'},
        ...SPECIAL_TASK_GROUPS.map(([group,items])=>h('div',{className:'ka-cap-subgroup',key:group},
          h('div',{className:'ka-cap-section-caption'},tr('adaptive.task_group.'+group)),
          taskCheckboxes(items.filter(item=>visibleTasks.includes(item)),selected,edited,field))),
        h(CapDetail,{label:tr('adaptive.other_legacy_tasks')},taskCheckboxes(legacyTasks,selected,edited,field))
      )
    )
  }
  const modalityList=(field,value,edited)=>{
    const selected=Array.isArray(value)?value:[]
    return h('div',{className:'ka-cap-list-editor'},
      taskCheckboxes(commonModalities,selected,edited,field),
      h(CapDetail,{label:tr('adaptive.special_modalities')},taskCheckboxes(advancedModalities,selected,edited,field))
    )
  }
  const fieldRow=([field,type,options])=>{
    const state=edits[field],saved=Object.hasOwn(records.fields||{},field)
    const status=fieldStatus[field]
    const edited=viewMode==='manual'
    const value=edited?state.value:declaredValue(model,field)
    const showValue=type==='boolean'?(value==='true'?true:value==='false'?false:value):value
    let fieldValue
    if(field==='task_types'){
      fieldValue=taskList(field,value,edited)
    }else if(field==='input_modalities'||field==='output_modalities'){
      fieldValue=modalityList(field,value,edited)
    }else if(!edited){
      fieldValue=h('span',null,readable(showValue,tr))
    }else if(type==='list'){
      const selected=Array.isArray(state.value)?state.value:[]
      fieldValue=h('details',{className:'ka-cap-options-detail',key:field},
        h('summary',null,h(CapTriangle),selected.length?selected.map(v=>tr('adaptive.option.'+v)).join(' · '):tr('adaptive.select_options')) ,
        h('div',{className:'ka-cap-options'},...options.map(item=>h('label',{className:'ka-cap-choice',key:item},
          h('input',{type:'checkbox',checked:selected.includes(item),disabled:busy,
            onChange:event=>{
              let next=event.target.checked?[...selected.filter(x=>x!=='unknown'),item]:selected.filter(x=>x!==item)
              if(item==='unknown'&&event.target.checked)next=['unknown']
              changeField(field,{value:next})
            }}),tr('adaptive.option.'+item)
        )))
      )
    }else if(type==='positive'){
      fieldValue=h('input',{className:'ka-input',type:'number',min:1,max:4294967295,step:1,
        value:state.value,disabled:busy,'aria-label':tr('adaptive.field.'+field),
        onChange:event=>changeField(field,{value:event.target.value})})
    }else{
      fieldValue=h(KSelect,{value:state.value,disabled:busy,ariaLabel:tr('adaptive.field.'+field),
        onChange:value=>value==='unknown'?changeField(field,{mode:'auto',value:original[field].value}):changeField(field,{value}),options:[
          {value:'unknown',label:tr('adaptive.unknown')},
          {value:'true',label:tr('adaptive.supported')},
          {value:'false',label:tr('adaptive.unsupported')}
        ]})
    }
    return h('div',{className:'ka-cap-field',key:field},
      h('div',{className:'ka-cap-field-meta'},h('div',{className:'ka-cap-field-name'},tr('adaptive.field.'+field),
        saved&&status==='stale'?h('span',{className:'ka-chip warn'},tr('adaptive.stale')):null)),
      h('div',{className:'ka-cap-field-value'},fieldValue,
        edited&&saved&&status==='stale'?h('button',{className:'ka-btn ghost small',disabled:busy,
          title:tr('adaptive.reconfirm'),onClick:()=>changeField(field,{mode:'manual',reconfirm:true})},'↻'):null,
        edited&&saved?h('button',{className:'ka-btn ghost small',disabled:busy,
          title:tr('adaptive.restore'),onClick:()=>changeField(field,{mode:'auto',value:original[field].value})},'↶'):null)
    )
  }
  const section=(title,fields,subtitle='')=>h('section',{className:'ka-cap-group',key:title},
    h('h3',{className:'ka-cap-group-title'},title),
    subtitle?h('p',{className:'ka-cap-explanation'},subtitle):null,
    ...fields.map(field=>fieldRow(fields.find(row=>row[0]===field))))
  const supplementalRows=group=>PROFILE_GROUPS.find(row=>row[0]===group)?.[1].map(([field,type,label])=>{
    const saved=model.profile_notes||{},status=saved.field_status?.[field]
    const active=status==='active',value=active?saved.fields?.[field]:undefined
    const edited=viewMode==='manual',state=supplemental[field]
    const update=(value,mode='manual')=>setSupplemental(prev=>({...prev,[field]:{mode,value}}))
    let shown
    if(!edited){
      shown=h('span',null,value===undefined?'—':type==='bool'?(value?tr('adaptive.supported'):tr('adaptive.unsupported')):String(value))
    }else if(type==='bool'||type==='api'||type==='status'||type==='speech'||type==='video'||type==='asr'||type==='media'){
      const entries=type==='bool'?[["",tr('adaptive.unknown')],['true',tr('provider.manage.declared_supported')],['false',tr('provider.manage.declared_unsupported')]]:
        [["","—"],...(vocabulary?.profile_values?.[field]||PROFILE_VALUE_FALLBACK[field]||[]).map(v=>[v,v])]
      shown=h(KSelect,{value:state.value,disabled:busy,ariaLabel:tOptional('model_v5.field.'+field,label),onChange:v=>update(v,v===''?'auto':'manual'),
        options:entries.map(([value,label])=>({value,label}))})
    }else{
      shown=h('input',{className:'ka-input',type:type==='int'?'number':type==='date'?'date':'text',
        value:state.value,disabled:busy,'aria-label':tOptional('model_v5.field.'+field,label),placeholder:'—',
        onChange:e=>update(e.target.value,e.target.value===''?'auto':'manual')})
    }
    return h('div',{className:'ka-cap-field',key:field},
      h('div',{className:'ka-cap-field-meta'},h('div',{className:'ka-cap-field-name'},tOptional('model_v5.field.'+field,label)),
        status==='stale'?h('div',{className:'ka-cap-source'},tr('provider.manage.stale_declaration')):null),
      h('div',{className:'ka-cap-field-value'},shown))
  })||[]
  const overviewValue=field=>{
    const raw=declaredValue(model,field)
    if(field==='task_types'){
      const vals=Array.isArray(raw)?raw.filter(x=>x!=='unknown'):[]
      return vals.map(x=>tOptional('adaptive.option.'+x,x)).join(' / ')||'—'
    }
    if(field==='input_modalities'||field==='output_modalities'){
      return (Array.isArray(raw)?raw:[]).filter(x=>x!=='unknown').map(labelModality).join(' / ')||'—'
    }
    if(field==='tool_use'||field==='reasoning_supported'){
      return raw===true?tr('adaptive.supported'):raw===false?tr('adaptive.unsupported'):'—'
    }
    if(field==='context_window'||field==='max_output_tokens')return Number(raw)>0?humanSize(raw):'—'
    return readable(raw,tr)
  }
  const overviewFields=[
    ['task_types','model_v4.overview.task'],['input_modalities','model_v4.overview.input'],
    ['output_modalities','model_v4.overview.output'],['tool_use','model_v4.overview.tools'],
    ['reasoning_supported','model_v4.overview.reasoning'],['context_window','model_v4.overview.context'],
    ['max_output_tokens','model_v4.overview.max_output']
  ]
  const detailGroup=(label,content)=>h(CapDetail,{label:tOptional(label,label),
    key:label,className:'ka-cap-v4-section'},...content)
  const overviewHeader=h(Fragment,null,
        h('section',{className:'ka-cap-v4-overview'},
          h('h3',{className:'ka-cap-group-title'},tr('model_v4.overview')),
          h('div',{className:'ka-cap-v4-overview-grid'},...(embedded?overviewFields.filter(([field])=>['context_window','max_output_tokens'].includes(field)):overviewFields).map(([field,key])=>
            h('div',{className:'ka-cap-v4-stat',key:field},
              h('span',null,tr(key)),h('strong',null,overviewValue(field))))),
        ),
        h('h3',{className:'ka-cap-group-title ka-cap-v4-heading'},tr('model_v4.details'))
  )
  const panel=h('aside',{className:embedded?'ka-cap-drawer ka-cap-inline':'ka-cap-drawer',
      role:embedded?'region':'dialog',...(embedded?{}:{'aria-modal':'true'}),
      'aria-label':tr('adaptive.editor_title'),ref:drawerRef,tabIndex:-1},
      h('div',{className:embedded?'ka-cap-drawer-head ka-cap-compact-head':'ka-cap-drawer-head'},
        h('div',{className:'ka-cap-drawer-headline'},h('h2',null,embedded?(modelDisplayName(model)):tr('adaptive.editor_title')),
          // Inline capability settings are permanently visible beside the directory.
          // Only the optional modal editor has a close button.
          embedded?null:h('button',{className:'ka-icon-btn ka-cap-close',type:'button',onClick:close,
            'aria-label':tr('ui.close_drawer'),title:tr('ui.close_drawer')},
            h('svg',{viewBox:'0 0 24 24',width:17,height:17,fill:'none',stroke:'currentColor',
              strokeWidth:1.8,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},
              h('path',{d:'M6 6l12 12M18 6L6 18'})))),
        h('div',{className:'ka-cap-identity'},
          embedded?null:h('div',{className:'ka-cap-model-info'},
            nameEditing?
              h('div',{className:'ka-model-rename'},
                h('input',{className:'ka-input ka-model-rename-input',autoFocus:true,maxLength:80,value:nameValue,
                  placeholder:model.provider_name||model.name||model.id,disabled:nameBusy,
                  onChange:e=>setNameValue(e.target.value),
                  onKeyDown:e=>{if(isTextComposing(e))return;if(e.key==='Enter'){e.preventDefault();saveName(nameValue)}else if(e.key==='Escape'){setNameEditing(false)}}}),
                h('button',{className:'ka-icon-btn ka-rename-ok',title:'OK',disabled:nameBusy,onClick:()=>saveName(nameValue)},
                  h('svg',{viewBox:'0 0 24 24',width:15,height:15,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M20 6 9 17l-5-5'}))),
                model.display_name?h('button',{className:'ka-icon-btn',title:tr('model_rename.clear')||'恢复原名',disabled:nameBusy,onClick:()=>saveName('')},
                  h('svg',{viewBox:'0 0 24 24',width:15,height:15,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M3 12a9 9 0 1 0 9-9 9 9 0 0 0-6.7 3'}),h('path',{d:'M3 3v5h5'}))):null,
                h('button',{className:'ka-icon-btn',title:tr('ui.6c14bd7f6f9e')||'取消',disabled:nameBusy,onClick:()=>setNameEditing(false)},
                  h('svg',{viewBox:'0 0 24 24',width:15,height:15,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M18 6 6 18'}),h('path',{d:'M6 6l12 12'})))
              ):
              h('div',{className:'ka-model-name-wrap'},
                h('div',{className:'ka-model-card-name'},modelDisplayName(model)),
                h('button',{className:'ka-icon-btn ka-rename-pencil ka-rename-pencil-static',title:tr('model_rename.edit')||'改名',
                  onClick:()=>{setNameValue(model.display_name||'');setNameEditing(true)}},
                  h('svg',{viewBox:'0 0 24 24',width:14,height:14,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M12 20h9'}),h('path',{d:'M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z'})))),
            model.display_name?h('div',{className:'ka-model-card-id'},`${tr('model_rename.origin')} · ${model.provider_name||model.name||model.id}`):null,
            h('div',{className:'ka-model-card-id'},provider.name||provider.id),
            h('div',{className:'ka-model-card-id'},tr('adaptive.wire_id')+': '+model.id)),
          h('div',{className:'ka-cap-actions'},
            h('button',{className:`ka-btn ${viewMode==='manual'?'on':''}`,disabled:busy,
              'aria-pressed':viewMode==='manual',onClick:()=>switchMode(viewMode==='manual'?'auto':'manual')},
              tr('adaptive.manual')),
            h('button',{className:'ka-btn primary',disabled:busy||!dirtyCount||viewMode!=='manual',onClick:save},
              busy?tr('adaptive.saving'):tr('adaptive.save_all')),
            h('div',{className:'ka-cap-more'},
              h('button',{className:'ka-btn small',disabled:busy,'aria-expanded':moreOpen,
                'aria-label':tr('adaptive.more_actions'),title:tr('adaptive.more_actions'),onClick:()=>setMoreOpen(x=>!x)},
                h('svg',{viewBox:'0 0 24 24',width:16,height:16,fill:'none',stroke:'currentColor',strokeWidth:1.7,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('rect',{x:8,y:3,width:12,height:15,rx:3}),h('path',{d:'M16 18v1a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3h1'}))),
              moreOpen?h('div',{className:'ka-cap-more-menu'},
                h('button',{onClick:copyModelInfo},tr('adaptive.copy_model')),
                h('button',{className:'danger',disabled:!Object.keys(records.fields||{}).length&&!Object.keys(model.profile_notes?.fields||{}).length,onClick:resetAll},tr('adaptive.reset_manual'))
              ):null)
          )
        ),
        feedback?h('div',{className:`ka-cap-feedback ${feedback.error?'error':'success'}`,role:'status'},feedback.message):null,
        dirtyCount?h('div',{className:'ka-cap-explanation ka-cap-unsaved'},tr('adaptive.unsaved_count',{v0:dirtyCount})):null
      ),
      embedded?h('div',{className:'ka-cap-fixed-overview'},overviewHeader):null,
      h('div',{className:'ka-cap-drawer-content',ref:contentRef},
        // Six read-only diagnostic groups are backend-only. Keep the concise
        // JSON capability overview and editable fields; no execution evidence
        // request is triggered merely by opening this drawer.
        embedded?null:overviewHeader,
        detailGroup('model_v4.tasks',[fieldRow(fields.find(x=>x[0]==='task_types'))]),
        detailGroup('model_v4.modalities',[
          fieldRow(fields.find(x=>x[0]==='input_modalities')),
          fieldRow(fields.find(x=>x[0]==='output_modalities'))
        ]),
        detailGroup('model_v4.agent',[
          fieldRow(fields.find(x=>x[0]==='tool_use')),
          ...supplementalRows('agent')
        ]),
        detailGroup('model_v5.inference',[
          fieldRow(fields.find(x=>x[0]==='reasoning_supported')),
          fieldRow(fields.find(x=>x[0]==='reasoning_can_disable')),
          fieldRow(fields.find(x=>x[0]==='effort_supported_levels')),
          fieldRow(fields.find(x=>x[0]==='effort_requires_thinking')),
          ...supplementalRows('inference')
        ]),
        detailGroup('model_v4.limits',[
          fieldRow(fields.find(x=>x[0]==='context_window')),
          fieldRow(fields.find(x=>x[0]==='max_output_tokens')),
          ...supplementalRows('limits')
        ]),
        detailGroup('model_v5.cost',supplementalRows('cost')),
        detailGroup('model_v5.compatibility',[
          ...supplementalRows('compatibility')
        ]),
        detailGroup('model_v5.lifecycle',supplementalRows('lifecycle'))

      )
  )
  const confirmation=pendingLeave?h(Modal,{title:tr('adaptive.unsaved_title'),focusTrap:true,
    onClose:()=>{if(!busy)setPendingLeave(null)},
    actions:h('div',{className:'ka-cap-confirm-actions'},
      h('button',{className:'ka-btn',disabled:busy,onClick:()=>setPendingLeave(null)},tr('adaptive.keep_editing')),
      h('button',{className:'ka-btn danger',disabled:busy,onClick:()=>{
        const action=pendingLeave;setPendingLeave(null);adoptDraft(model);changeMode('auto');setFeedback(null);action()
      }},tr('adaptive.discard_action')),
      h('button',{className:'ka-btn primary',disabled:busy,onClick:async()=>{
        const action=pendingLeave
        const saved=await save();setPendingLeave(null)
        if(saved)action()
      }},busy?tr('adaptive.saving'):tr('adaptive.save_all')))},tr('adaptive.unsaved_prompt')):null
  const wrapped=embedded?panel:h('div',{className:'ka-cap-overlay',
    onClick:event=>{if(event.target===event.currentTarget)close()}},panel)
  return h(Fragment,null,wrapped,confirmation)
}

function ModelsPage({providers,onReload,onThinkingSaved=()=>{},onCapabilitySaved,leaveGuard,focusProvider='all',focusModel=null,vocabulary=null,onOpenProvider=()=>{}}){
  const [providerId,setProviderId]=useState(focusProvider)
  const [editing,setEditing]=useState(()=>focusModel?{providerId:focusModel.providerId,modelId:focusModel.modelId}:null)
  const leaveDetail=action=>{if(leaveGuard?.current)leaveGuard.current(action);else action()}
  useEffect(()=>{
    if(!focusModel)return
    if(editing?.providerId===focusModel.providerId&&editing?.modelId===focusModel.modelId)return
    leaveDetail(()=>{setProviderId(focusModel.providerId);setEditing({providerId:focusModel.providerId,modelId:focusModel.modelId})})
  },[focusModel?.providerId,focusModel?.modelId])
  const [query,setQuery]=useState('')
  const [busyKey,setBusyKey]=useState('')
  const [thinkingOverrides,setThinkingOverrides]=useState({})
  const [thinkingPending,setThinkingPending]=useState({})
  const [thinkingError,setThinkingError]=useState('')
  const thinkingQueueRef=useRef(null)
  if(!thinkingQueueRef.current)thinkingQueueRef.current=createThinkingWriteQueue({
    write:async(key,mode)=>{
      const [providerId,modelId]=JSON.parse(key)
      const result=await api(`/providers/${encodeURIComponent(providerId)}/model-thinking`,
        {method:'PUT',body:JSON.stringify({model_id:modelId,mode})})
      confirmedThinkingPreference(result?.provider,providerId,modelId,mode)
      return result
    },
    preview:(key,mode)=>{
      setThinkingOverrides(previous=>({...previous,[key]:mode}))
      setThinkingPending(previous=>({...previous,[key]:true}))
      setThinkingError('')
    },
    confirmed:(key,mode,result)=>{
      const [providerId,modelId]=JSON.parse(key)
      // Patch exactly one server-confirmed field. A full /status refresh can be
      // slow on Windows and must not hold this three-way control hostage.
      onThinkingSaved(providerId,modelId,result.provider)
      notifyCrewModeChanged('models')
    },
    committed:key=>setThinkingOverrides(previous=>{
      const next={...previous};delete next[key];return next
    }),
    failed:(key,error)=>{
      setThinkingOverrides(previous=>{const next={...previous};delete next[key];return next})
      setThinkingError(error?.message||String(error))
    },
    settled:key=>setThinkingPending(previous=>{const next={...previous};delete next[key];return next})
  })
  const [renaming,setRenaming]=useState(null)
  // Local provider-scoped ordering is authoritative during asynchronous saves.
  // A periodic /status read cannot visually undo a pending optimistic drag.
  const [orderOverrides,setOrderOverrides]=useState({})
  const [orderError,setOrderError]=useState('')
  const orderQueue=useRef(null)
  if(!orderQueue.current)orderQueue.current=createModelOrderQueue(
    async(provider,ids,expected)=>{
      const result=await api(`/providers/${encodeURIComponent(provider)}/models-reorder`,
        {method:'PUT',body:JSON.stringify({model_ids:ids,expected_model_ids:expected})})
      // The Crew picker must only refresh after backend persistence, never on
      // an optimistic order that a separate host surface cannot read yet.
      notifyCrewModeChanged('models')
      return result
    },
    (provider,ids)=>setOrderOverrides(old=>({...old,[provider]:ids})),
    (_provider,cause)=>setOrderError(cause?.message||String(cause))
  )
  const shownProviders=useMemo(()=>(providers||[]).map(provider=>({
    ...provider,models:orderedProviderModels(provider,orderOverrides)
  })),[providers,orderOverrides])
  const [nameDraft,setNameDraft]=useState('')
  // Rebuild translated labels on every render, including locale hot switches.
  const jsonGroups=currentCapabilityJsonGroups(vocabulary)

  const rows=useMemo(()=>{
    const q=query.trim().toLowerCase(),out=[]
    for(const p of shownProviders){
      if(providerId!=='all'&&p.id!==providerId)continue
      for(const m of p.models||[]){
        // Match the capabilities displayed on model cards. User-declared
        // values remain unverified and never enter the runtime router.
        const cap=m.capabilities_preview||m.capabilities||{}
        if(m.hidden)continue // Supplier page owns restoring hidden models.
        if(q&&!`${modelDisplayName(m)} ${m.name||''} ${m.id||''}`.toLowerCase().includes(q))continue
        out.push({provider:p,model:m,key:modelSelectionKey(p.id,m.id)})
      }
    }
    return out
  },[shownProviders,providerId,query])


  const activeRow=rows.find(row=>row.provider.id===editing?.providerId&&row.model.id===editing?.modelId)||rows[0]
  // Keep the initial selection stable across model reordering and background refreshes.
  useEffect(()=>{
    if(activeRow&&(editing?.providerId!==activeRow.provider.id||editing?.modelId!==activeRow.model.id))
      setEditing({providerId:activeRow.provider.id,modelId:activeRow.model.id})
  },[activeRow?.provider.id,activeRow?.model.id,editing?.providerId,editing?.modelId])
  const changeQuery=value=>{
    const q=value.trim().toLowerCase(),m=activeRow?.model
    if(!m||!q||`${modelDisplayName(m)} ${m.name||''} ${m.id||''}`.toLowerCase().includes(q))setQuery(value)
    else leaveDetail(()=>setQuery(value))
  }
  const changeProvider=value=>{
    if(value==='all'||!activeRow||activeRow.provider.id===value)setProviderId(value)
    else leaveDetail(()=>setProviderId(value))
  }
  const groups=useMemo(()=>{
    const map=new Map()
    for(const row of rows){
      if(!map.has(row.provider.id))map.set(row.provider.id,{provider:row.provider,rows:[]})
      map.get(row.provider.id).rows.push(row)
    }
    return [...map.values()]
  },[rows])

  const setThinking=(row,mode)=>{
    if(!row||busyKey===row.key)return
    // A model-specific queue accepts rapid changes and isolates unrelated rows.
    // The durable server result, not this preview, is the execution authority.
    thinkingQueueRef.current.choose(JSON.stringify([row.provider.id,row.model.id]),mode)
  }

  // A user-set display name is written to the shared provider config, so the
  // Supplier page edits the same value both ways. Editing never touches the
  // model id or wire target. Empty clears it back to the provider name.
  const saveDisplayName=async(row,value)=>{
    if(!row)return
    setBusyKey(row.key)
    try{
      await api(`/providers/${encodeURIComponent(row.provider.id)}/model-display-name`,{method:'PUT',body:JSON.stringify({model_id:row.model.id,display_name:(value||'').trim()})})
      setRenaming(null);setNameDraft('')
      await onReload()
      notifyCrewModeChanged('models')
    }catch(e){alert(e.message)}finally{setBusyKey('')}
  }
  const [selectedKeys,setSelectedKeys]=useState([])
  const [importReview,setImportReview]=useState(null)
  const [researchExpanded,setResearchExpanded]=useState(null)
  const [importBusy,setImportBusy]=useState(false)
  const importDialogRef=useRef(null)
  const importBusyRef=useRef(false)
  importBusyRef.current=importBusy
  useEffect(()=>{
    if(!importReview)return
    const previous=document.activeElement
    const dialog=importDialogRef.current
    dialog?.querySelector('.ka-model-import-footer button')?.focus()
    const onKey=event=>{
      if(isTextComposing(event))return
      if(event.key==='Escape'){
        if(importBusyRef.current)return
        event.preventDefault();event.stopPropagation();setImportReview(null)
      }else if(event.key==='Tab')trapDialogTab(event,dialog)
    }
    document.addEventListener('keydown',onKey,true)
    return()=>{
      document.removeEventListener('keydown',onKey,true)
      if(previous?.isConnected)previous.focus?.()
    }
  },[Boolean(importReview)])

  const [draggingKey,setDraggingKey]=useState('')
  const [dropHint,setDropHint]=useState(null)
  // During a drag, move the affected neighbours into their preview positions.
  // The source follows the pointer separately, without rewriting backend order.
  const dragPreview=useMemo(()=>{
    const shifts=new Map()
    if(!draggingKey||!dropHint)return shifts
    const source=rows.find(row=>row.key===draggingKey)
    const target=rows.find(row=>row.key===dropHint.key)
    if(!source||!target||source.provider.id!==target.provider.id)return shifts
    // Preview only rows actually visible after the current filters. Hidden
    // models still retain their original IDs in the saved backend ordering.
    const original=rows.filter(row=>row.provider.id===source.provider.id).map(row=>row.model.id)
    const preview=reorderModelIds(original,source.model.id,target.model.id,dropHint.after)
    if(!preview)return shifts
    const previewPositions=new Map(preview.map((id,index)=>[id,index]))
    original.forEach((id,index)=>{
      if(id===source.model.id)return
      const offset=previewPositions.get(id)-index
      if(offset)shifts.set(modelSelectionKey(source.provider.id,id),offset)
    })
    return shifts
  },[rows,draggingKey,dropHint])
  const fileInput=useRef(null)
  const dragRef=useRef(null)
  const suppressClick=useRef('')
  // Selection is independent of the current search/provider/task filters. A
  // previously selected model must not silently disappear from a bulk export.
  // The key uses the exact (provider ID, model ID) pair, not display names.
  const selectedRows=useMemo(()=>resolveSelectedModelRows(providers,selectedKeys),[providers,selectedKeys])
  const toggleSelected=key=>setSelectedKeys(previous=>previous.includes(key)?
    previous.filter(item=>item!==key):[...previous,key])
  const placeModel=(source,target,after)=>{
    if(!source||!target||source.provider.id!==target.provider.id)return
    const provider=shownProviders.find(p=>p.id===source.provider.id)
    if(!provider)return
    const ids=(provider.models||[]).map(m=>m.id)
    const visible=rows.filter(row=>row.provider.id===provider.id).map(row=>row.model.id)
    const next=reorderVisibleModelIds(ids,visible,source.model.id,target.model.id,after)
    if(!next)return
    setOrderError('')
    orderQueue.current.enqueue(provider.id,ids,next)
    // No full provider reload; the queue publishes to Crew after saving.
  }
  const scrollTarget=node=>{
    for(let element=node?.parentElement;element;element=element.parentElement){
      const style=getComputedStyle(element)
      if(/auto|scroll/.test(style.overflowY)&&element.scrollHeight>element.clientHeight+2)return element
    }
    return document.scrollingElement||document.documentElement
  }
  const dragScrollTop=state=>state.scroll===document.scrollingElement||state.scroll===document.documentElement?
    (window.scrollY||state.scroll.scrollTop):state.scroll.scrollTop
  const dragViewport=state=>state.scroll===document.scrollingElement||state.scroll===document.documentElement?
    {top:0,bottom:window.innerHeight}:state.scroll.getBoundingClientRect()
  const stopDrag=()=>{
    const state=dragRef.current
    if(state?.timer)clearTimeout(state.timer)
    if(state?.frame)cancelAnimationFrame(state.frame)
    state?.surface?.classList.remove('ka-model-holding','ka-model-dragging')
    state?.surface?.style.removeProperty('--ka-drag-y')
    state?.surface?.style.removeProperty('--ka-drag-x')
    state?.table?.style.removeProperty('--ka-drag-row-height')
    dragRef.current=null;setDraggingKey('');setDropHint(null)
    return state
  }
  useEffect(()=>()=>{
    const state=dragRef.current
    if(state?.timer)clearTimeout(state.timer)
    if(state?.frame)cancelAnimationFrame(state.frame)
    state?.surface?.classList.remove('ka-model-holding','ka-model-dragging')
    state?.surface?.style.removeProperty('--ka-drag-y')
    state?.surface?.style.removeProperty('--ka-drag-x')
  },[])
  const updateDragFrame=state=>{
    if(dragRef.current!==state||!state.active)return
    const scroll=dragScrollTop(state)
    const scrollDiff=scroll-state.scrollStart
    const dx=Math.max(-9,Math.min(9,(state.cx-state.x)*.2))
    state.surface.style.setProperty('--ka-drag-y',`${state.cy-state.y+scrollDiff}px`)
    state.surface.style.setProperty('--ka-drag-x',`${dx}px`)
    // Cache row geometry at pickup; scroll offsets never rely on animated
    // getBoundingClientRect() values, so neighbour transitions cannot jitter.
    const offset=state.scrollStart-scroll
    const closest=state.layout.reduce((best,entry)=>{
      const mid=entry.top+offset+entry.height/2
      const distance=Math.abs(state.cy-mid)
      return !best||distance<best.distance?{entry,distance}:best
    },null)?.entry
    const target=state.providerRows.find(row=>row.key===closest?.key)
    if(!target||target.key===state.row.key){
      state.target=null
      if(state.hintKey){state.hintKey='';setDropHint(null)}
    }else{
      const after=state.cy>closest.top+offset+closest.height/2
      const hintKey=`${target.key}:${after}`
      state.target=target;state.after=after
      if(state.hintKey!==hintKey){state.hintKey=hintKey;setDropHint({key:target.key,after})}
    }
  }
  const animateDrag=state=>{
    state.frame=null
    if(dragRef.current!==state||!state.active)return
    const bounds=state.viewport
    const velocity=edgeScrollVelocity(state.cy,bounds.top,bounds.bottom)
    const now=performance.now()
    const dt=Math.min(40,Math.max(0,now-(state.lastFrame||now)))
    state.lastFrame=now
    const previous=dragScrollTop(state)
    if(velocity){
      state.scroll.scrollTop+=velocity*dt/1000
      // In WebView some root scrollers need the Window scroll API.
      if(state.scroll===document.documentElement&&dragScrollTop(state)===previous)
        window.scrollBy(0,velocity*dt/1000)
    }
    updateDragFrame(state)
    // Only keep ticking if scrolling is actually progressing. Ordinary pointer
    // movement schedules on demand, avoiding an idle 60-fps layout workload.
    if(velocity&&dragScrollTop(state)!==previous)
      state.frame=requestAnimationFrame(()=>animateDrag(state))
  }
  const startRowHold=(event,row)=>{
    if(event.button!==0||busyKey||importBusy||
      event.target.closest('input,select,textarea,.ka-rename-pencil,.ka-model-v4-thinking,.ka-rename-ok,.ka-icon-btn'))return
    stopDrag()
    const surface=event.currentTarget
    const table=surface.closest('.ka-model-v4-table')
    const state={row,pointerId:event.pointerId,x:event.clientX,y:event.clientY,
      cx:event.clientX,cy:event.clientY,active:false,target:null,after:false,timer:null,
      surface,table,layout:[],frame:null,providerRows:[]}
    dragRef.current=state
    surface.classList.add('ka-model-holding')
    state.timer=setTimeout(()=>{
      if(dragRef.current!==state)return
      state.active=true
      try{surface.setPointerCapture?.(state.pointerId)}catch(_){stopDrag();return}
      surface.classList.remove('ka-model-holding')
      surface.classList.add('ka-model-dragging')
      if(table){
        state.scroll=scrollTarget(table)
        state.scrollStart=dragScrollTop(state)
        state.viewport=dragViewport(state)
        state.providerRows=rows.filter(item=>item.provider.id===row.provider.id)
        const providerKeys=new Set(state.providerRows.map(item=>item.key))
        state.layout=Array.from(table.querySelectorAll('.ka-model-v4-row'))
          .filter(node=>providerKeys.has(node.dataset.modelKey))
          .map(node=>{
            const rect=node.getBoundingClientRect()
            return {key:node.dataset.modelKey,top:rect.top,height:rect.height}
          })
        table.style.setProperty('--ka-drag-row-height',`${surface.getBoundingClientRect().height}px`)
        state.lastFrame=performance.now()
        state.frame=requestAnimationFrame(()=>animateDrag(state))
      }
      setDraggingKey(row.key)
    },400)
  }
  const moveRowHold=event=>{
    const state=dragRef.current
    if(!state||state.pointerId!==event.pointerId)return
    if(!state.active){
      if(Math.hypot(event.clientX-state.x,event.clientY-state.y)>9){
        clearTimeout(state.timer);state.timer=null
        state.surface.classList.remove('ka-model-holding')
        dragRef.current=null
      }
      return
    }
    event.preventDefault()
    state.cx=event.clientX;state.cy=event.clientY
    if(!state.frame)state.frame=requestAnimationFrame(()=>animateDrag(state))
  }
  const finishRowHold=event=>{
    const state=dragRef.current
    if(!state||state.pointerId!==event.pointerId)return
    if(state.active){state.cx=event.clientX;state.cy=event.clientY;updateDragFrame(state)}
    stopDrag()
    if(state.active){
      event.preventDefault()
      suppressClick.current=state.row.key
      setTimeout(()=>{if(suppressClick.current===state.row.key)suppressClick.current=''},0)
      if(state.target)placeModel(state.row,state.target,state.after)
    }
  }
  const cancelRowHold=()=>{stopDrag()}
  const downloadJson=(data,filename)=>{
    const blob=new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json;charset=utf-8'})
    const uri=URL.createObjectURL(blob),a=document.createElement('a')
    a.href=uri;a.download=filename;document.body.append(a);a.click();a.remove()
    setTimeout(()=>URL.revokeObjectURL(uri),1000)
  }
  const importFieldLabel=field=>{
    for(const [,rows] of jsonGroups){
      const definition=rows.find(([name])=>name===field)
      if(definition)return definition[2]==='profile'?
        tOptional('model_v5.field.'+field,field):tr('adaptive.field.'+field)
    }
    return field
  }
  const researchGuide=(chosenRows=null)=>{
    // AI-facing JSON is English regardless of the user's UI language.
    // User-configured model names/IDs and current values remain byte-for-byte unchanged.
    const labels={},optionLabels={}
    for(const [,fields] of jsonGroups){
      for(const [field,type,scope,options] of fields){
        const key=scope==='profile'?'model_v5.field.'+field:'adaptive.field.'+field
        labels[field]=EN_MESSAGES[key]||field
        for(const option of options||[])optionLabels[option]=EN_MESSAGES['adaptive.option.'+option]||option
      }
    }
    const availableModels=(chosenRows||providers.flatMap(provider=>(provider.models||[])
      .filter(model=>!model.hidden).map(model=>({provider,model})))).map(({provider,model})=>({
        provider_id:provider.id,model_id:model.id,provider_name:provider.name,
        model_name:modelDisplayName(model)}))
    return capabilityAiGuide(jsonGroups,{locale:'en',labels,optionLabels,availableModels})
  }
  const downloadTemplate=()=>{
    const exportRows=resolveExportModelRows(providers,[])
    if(exportRows.length>200){alert(tr('model_json.selection_limit'));return}
    downloadJson(capabilityResearchTemplate(jsonGroups,exportRows,researchGuide(exportRows)),
      'Kiro-BYO-model-capabilities-template.json')
  }
  const exportSelected=async()=>{
    if(!selectedRows.length)return
    if(selectedRows.length>200){alert(tr('model_json.selection_limit'));return}
    try{
      downloadJson(capabilityResearchTemplate(jsonGroups,selectedRows,researchGuide(selectedRows)),
        `Kiro-BYO-model-capabilities-${selectedRows.length}.json`)
    }catch(e){alert(e.message)}
  }
  const importFile=async event=>{
    const file=event.target.files?.[0]
    event.target.value=''
    if(!file)return
    if(!/\.json$/i.test(file.name)||file.size>2*1024*1024){alert(tr('model_json.invalid_file'));return}
    try{
      const text=await file.text()
      const parsed=JSON.parse(text.replace(/^\uFEFF/,''))
      const review=inspectCapabilityImport(parsed,jsonGroups,providers)
      setResearchExpanded(null)
      setImportReview({filename:file.name,review})
    }catch(e){
      const message=e instanceof CapabilityImportError?tr('model_json.validation.'+e.code,{v0:e.detail}):
        e instanceof SyntaxError?tr('model_json.invalid_json'):e.message
      alert(`${tr('model_json.invalid_file')} · ${message}`)
    }
  }
  const applyImport=async()=>{
    if(importBusy||!importReview)return
    const pending=importReview.review.filter(row=>row.differences.length)
    if(!pending.length){setImportReview(null);return}
    setImportBusy(true)
    let done=0,problem=''
    try{
      for(const row of pending){
        try{
          const path=`/providers/${encodeURIComponent(row.provider.id)}/model-capabilities`
          await api(path,{method:'PUT',body:JSON.stringify({model_id:row.model.id,
            changes:row.changes,profile_changes:row.profileChanges,
            ...(row.model.edit_revision?{expected_revision:row.model.edit_revision}:{})})})
          const result=await api('/providers')
          const persisted=result.providers?.find(p=>p.id===row.provider.id)?.models?.find(m=>m.id===row.model.id)
          if(!persisted||!changesPersisted(persisted,row.changes)||!supplementalPersisted(persisted,row.profileChanges))
            throw new Error(tr('adaptive.save_error'))
          done++
        }catch(e){problem=`${row.model.id}: ${e.message}`;break}
      }
      if(done){await onReload();notifyCrewModeChanged('models')}
      setImportReview(null)
      alert(problem?tr('model_json.partial',{v0:done,v1:problem}):tr('model_json.done',{v0:done}))
    }finally{setImportBusy(false)}
  }


  const modelRow=row=>{
    const tasks=(row.model.task_types_preview||row.model.task_types||[]).filter(x=>x!=='unknown')
    const cap=row.model.capabilities_preview||row.model.capabilities||{}
    const supportedTasks=tasks.map(x=>tOptional('adaptive.option.'+x,x)).join(' / ')
    const known=[tasks.length>0,Array.isArray(cap.input_modalities)&&cap.input_modalities.some(x=>x!=='unknown'),
      Array.isArray(cap.output_modalities)&&cap.output_modalities.some(x=>x!=='unknown'),
      typeof cap.tool_use==='boolean',Number(cap.context_window)>0,Number(cap.max_output_tokens)>0]
      .filter(Boolean).length
    const infoStatus=known===0?tr('model_v4.info.missing'):
      known===6?tr('model_v4.info.filled'):tr('model_v4.info.partial')
    const manual=row.model.manual_capabilities?.status||'none'
    const additionalCount=Object.values(row.model.profile_notes?.field_status||{}).filter(x=>x==='active').length
    const thinking=(row.model.capabilities_preview||row.model.capabilities)?.reasoning?.thinking||{}
    // Match the deployment-bound preview accepted by the backend; a manual
    // claim permits a request, but is not proof the upstream model obeys it.
    const thinkingSelectable=thinking.supported===true&&thinking.can_disable===true
    const thinkingDeclared=['reasoning_supported','reasoning_can_disable'].some(
      field=>row.model.manual_capabilities?.field_status?.[field]==='active')
    const open=()=>{
      if(activeRow?.key===row.key)return
      leaveDetail(()=>setEditing({providerId:row.provider.id,modelId:row.model.id}))
    }
    const keyMove=event=>{
      if(!event.altKey||!['ArrowUp','ArrowDown'].includes(event.key))return
      event.preventDefault()
      const visible=rows.filter(item=>item.provider.id===row.provider.id)
      const index=visible.findIndex(item=>item.key===row.key)
      const target=visible[index+(event.key==='ArrowUp'?-1:1)]
      if(target)placeModel(row,target,event.key==='ArrowDown')
    }
    const isRenaming=renaming===row.key
    const displayName=row.model.display_name||''
    const shownName=modelDisplayName(row.model)
    const providerName=row.model.provider_name||row.model.name||row.model.id
    const startRename=e=>{e.stopPropagation();setNameDraft(displayName);setRenaming(row.key)}
    const commitRename=()=>saveDisplayName(row,nameDraft)
    const nameCell=isRenaming?
      h('div',{className:'ka-model-rename'},
        h('input',{className:'ka-input ka-model-rename-input',autoFocus:true,value:nameDraft,maxLength:80,
          placeholder:providerName,disabled:busyKey===row.key,
          onChange:e=>setNameDraft(e.target.value),
          onKeyDown:e=>{if(isTextComposing(e))return;if(e.key==='Enter'){e.preventDefault();commitRename()}else if(e.key==='Escape'){setRenaming(null);setNameDraft('')}}}),
        h('button',{className:'ka-icon-btn ka-rename-ok',title:tr('ui.6ee4f1b5d4a0')||'OK',disabled:busyKey===row.key,onClick:commitRename},
          h('svg',{viewBox:'0 0 24 24',width:15,height:15,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M20 6 9 17l-5-5'}))),
        displayName?h('button',{className:'ka-icon-btn',title:tr('model_rename.clear')||'恢复原名',disabled:busyKey===row.key,onClick:()=>saveDisplayName(row,'')},
          h('svg',{viewBox:'0 0 24 24',width:15,height:15,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M3 12a9 9 0 1 0 9-9 9 9 0 0 0-6.7 3'}),h('path',{d:'M3 3v5h5'}))):null,
        h('button',{className:'ka-icon-btn',title:tr('ui.6c14bd7f6f9e')||'取消',disabled:busyKey===row.key,onClick:()=>{setRenaming(null);setNameDraft('')}},
          h('svg',{viewBox:'0 0 24 24',width:15,height:15,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M18 6 6 18'}),h('path',{d:'M6 6l12 12'})))
      ):
      h('div',{className:'ka-model-name-wrap'},
        h('button',{className:'ka-model-v4-link',title:tr('model_json.drag_hint'),onKeyDown:keyMove,onClick:()=>{if(suppressClick.current!==row.key)open()}},shownName,h('svg',{className:'ka-model-open-indicator',viewBox:'0 0 16 16',width:12,height:12,fill:'none',stroke:'currentColor',strokeWidth:1.4,'aria-hidden':true},h('path',{d:'m6 3 5 5-5 5'}))),
        h('button',{className:'ka-icon-btn ka-rename-pencil',title:tr('model_rename.edit')||'改名',onClick:startRename},
          h('svg',{viewBox:'0 0 24 24',width:14,height:14,fill:'none',stroke:'currentColor',strokeWidth:2,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M12 20h9'}),h('path',{d:'M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z'}))),
        displayName?h('span',{className:'ka-model-origin-name',title:providerName},providerName):null)
    const thinkingKey=JSON.stringify([row.provider.id,row.model.id])
    const currentThinking=thinkingOverrides[thinkingKey]??row.model.thinking_preference??'auto'
    const limitText=[cap.context_window,cap.max_output_tokens].map(value=>
      Number.isSafeInteger(value)&&value>0?humanSize(value):'—').join(' / ')
    return h('div',{className:['ka-model-v4-row',selectedKeys.includes(row.key)?'ka-model-selected':'',
      activeRow?.key===row.key?'ka-model-active':'',
      draggingKey===row.key?'ka-model-dragging':'',
      dragPreview.has(row.key)?'ka-model-drag-shift':'',
      dropHint?.key===row.key?(dropHint.after?'ka-model-drop-after':'ka-model-drop-before'):''].filter(Boolean).join(' '),
      key:row.key,'data-model-key':row.key,
      style:dragPreview.has(row.key)?{'--ka-drag-shift':String(dragPreview.get(row.key))}:undefined,
      onPointerDown:e=>startRowHold(e,row),onPointerMove:moveRowHold,
      onPointerUp:finishRowHold,onPointerCancel:cancelRowHold,onLostPointerCapture:cancelRowHold,
      onClick:event=>{if(!event.target.closest('button,input,select,textarea')&&suppressClick.current!==row.key)open()}},
      h('div',{className:'ka-model-v4-name'},
        h('input',{type:'checkbox',className:'ka-model-select',checked:selectedKeys.includes(row.key),
          'aria-label':`${tr('model_json.select')} ${shownName}`,onChange:()=>toggleSelected(row.key)}),
        h('span',{className:'ka-model-drag-grip','aria-hidden':true},
          h('svg',{viewBox:'0 0 10 16',width:10,height:16,fill:'currentColor'},
            ...[3,8,13].flatMap(y=>[3,8].map(x=>h('circle',{key:`${x}-${y}`,cx:x,cy:y,r:1.2}))))),
        nameCell),
      h('div',{className:'ka-model-v4-limits',title:tr('model_v4.context_output')},limitText),
      h('div',{className:`ka-model-v4-thinking ka-model-thinking-segment ${thinkingSelectable?'is-editable':'is-readonly'} ${thinkingPending[thinkingKey]?'is-saving':''}`,
        'aria-busy':!!thinkingPending[thinkingKey],
        title:thinkingSelectable?tr('model_v4.thinking'):tr('model_v4.thinking_unknown'),
        role:'group','aria-label':`${tr('model_v4.thinking')} ${shownName}`},
        ...['auto','on','off'].map(mode=>h('button',{key:mode,type:'button',
          className:`ka-thinking-choice ${currentThinking===mode?'on':''} ${(!thinkingSelectable&&(mode!=='auto'||currentThinking==='auto'))?'is-unavailable':''}`,
          'aria-pressed':currentThinking===mode,
          disabled:busyKey===row.key||(!thinkingSelectable&&(mode!=='auto'||currentThinking==='auto')),
          onClick:()=>setThinking(row,mode)},
          mode==='auto'?tr('ui.4afad877551a'):mode==='on'?tr('ui.b4217093bce3'):tr('ui.a3332f1c9467'))))
    )
  }
  return h('div',{className:'ka-page ka-models-v4 ka-models-quiet'},
    orderError?h('div',{className:'ka-note err',role:'alert'},tr('model_order.save_failed',{v1:orderError})):null,
    thinkingError?h('div',{className:'ka-note err',role:'alert'},thinkingError):null,
    h('div',{className:'ka-quiet-search-row ka-model-topbar'},
      h('div',{className:'ka-quiet-searchbox'},
        h('svg',{viewBox:'0 0 24 24',width:17,height:17,fill:'none',stroke:'currentColor',strokeWidth:1.8,strokeLinecap:'round','aria-hidden':true},
          h('circle',{cx:10.8,cy:10.8,r:6.4}),h('path',{d:'m16 16 4.5 4.5'})),
        h('input',{className:'ka-input ka-quiet-search',value:query,onChange:e=>changeQuery(e.target.value),
          placeholder:tr('ui.c05c7b20400b'),'aria-label':tr('ui.c05c7b20400b')})),
      h('input',{type:'file',ref:fileInput,accept:'.json,application/json',hidden:true,
        'aria-label':tr('model_json.import'),onChange:importFile}),
      h('div',{className:'ka-model-actions',role:'group','aria-label':tr('model_workspace.directory')},
        h('div',{className:'ka-quiet-inline-select'},h(KSelect,{value:providerId,onChange:changeProvider,
          ariaLabel:tr('ui.802b9b621676'),
          options:[{value:'all',label:tr('ui.802b9b621676')},...providers.map(p=>({value:p.id,label:p.name}))]})),
        h('div',{className:'ka-model-export-wrap ka-quiet-export-wrap'},
          h('button',{type:'button',className:'ka-btn ka-quiet-export',
            title:selectedRows.length?tr('model_json.export_selected',{v0:selectedRows.length}):tr('model_json.template'),
            'aria-label':selectedRows.length?tr('model_json.export_selected',{v0:selectedRows.length}):tr('model_json.template'),
            onClick:()=>selectedRows.length?exportSelected():downloadTemplate()},
            h('svg',{viewBox:'0 0 24 24',width:16,height:16,fill:'none',stroke:'currentColor',strokeWidth:1.7,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4'})),
            h('span',null,tr('model_json.export_menu')))),
        h('button',{type:'button',className:'ka-btn ka-quiet-import',disabled:importBusy,
          onClick:()=>fileInput.current?.click()},
          h('svg',{viewBox:'0 0 24 24',width:16,height:16,fill:'none',stroke:'currentColor',strokeWidth:1.7,strokeLinecap:'round',strokeLinejoin:'round','aria-hidden':true},h('path',{d:'M12 16V4m-4 4 4-4 4 4M4 16v4h16v-4'})),
          h('span',null,tr('model_json.import'))))
    ),
    h('div',{className:'ka-model-workspace'},
      h('section',{className:'ka-model-directory'},
    h('h3',{className:'ka-model-pane-title'},tr('model_workspace.directory')),
    h('div',{className:'ka-model-catalog ka-model-v4-catalog'},
      rows.length?groups.map(group=>h('section',{className:'ka-model-provider-group',key:group.provider.id},
        h('div',{className:'ka-model-provider-head'},
          h('div',{className:'ka-model-provider-title'},
            h('button',{className:'ka-model-provider-nav',title:tr('model_filter.open_provider'),
              onClick:()=>onOpenProvider(group.provider.id)},`「${group.provider.name}」`),
            h('span',{className:'ka-model-provider-count'},tr('ui.46f98924944e',{v0:group.rows.length}))),
          h('span',{className:'ka-model-provider-colhead'},tr('model_v4.context_output')),
          h('span',{className:'ka-model-provider-colhead'},tr('model_v4.thinking'))),
        h('div',{className:'ka-model-v4-table'},
          ...group.rows.map(modelRow)
        )
      )):h('div',{className:'ka-empty'},tr('ui.eaa7a843e34f'))
    )), // model-directory
    h('section',{className:'ka-model-detail-column'},
      h('h3',{className:'ka-model-pane-title'},tr('model_workspace.capabilities')),
      activeRow? h(ModelCapabilityEditor,{key:modelSelectionKey(activeRow.provider.id,activeRow.model.id),
        embedded:true,leaveGuard,
        provider:activeRow.provider,model:activeRow.model,api,tr,vocabulary,
        onClose:()=>{},onSaved:committed=>onCapabilitySaved(activeRow.provider.id,committed)}):
        h('div',{className:'ka-model-detail-empty'},tr('ui.eaa7a843e34f')))
    ), // model-workspace
    importReview?h('div',{className:'ka-cap-overlay ka-model-import-overlay',onClick:e=>{if(e.target===e.currentTarget&&!importBusy)setImportReview(null)}},
      h('section',{className:'ka-model-import-dialog',role:'dialog','aria-modal':'true','aria-label':tr('model_json.preview'),ref:importDialogRef,tabIndex:-1},
        h('h3',null,tr('model_json.preview')),
        h('p',{className:'ka-cap-hint'},importReview.filename+' · '+
          tr('model_json.preview_count',{v0:importReview.review.length,
            v1:importReview.review.reduce((n,row)=>n+row.differences.length,0)})),
        h('p',{className:'ka-cap-hint'},tr('model_json.claim_notice')),
        importReview.review.some(row=>row.research)?h('p',{className:'ka-cap-hint'},
          tr('model_json.research_summary',{v0:importReview.review.reduce((n,row)=>n+(row.research?.reviewed||0),0),
            v1:importReview.review.reduce((n,row)=>n+(row.research?.total||0),0)})+' · '+tr('model_json.research_archive')):
          h('p',{className:'ka-cap-hint'},tr('model_json.research_legacy')),
        h('div',{className:'ka-model-import-changes'},...importReview.review.map(row=>
          h('div',{key:modelSelectionKey(row.provider.id,row.model.id),className:'ka-model-import-item'},
            h('strong',null,`${row.provider.name} / ${modelDisplayName(row.model)}`),
            h('small',{className:'ka-cap-hint'},`${tr('model_json.identity')}: ${row.provider.id} / ${row.model.id}`),
            h('span',null,tr('model_json.changes',{v0:row.differences.length})),
            row.research?h('div',{className:'ka-model-import-research'},
              h('button',{className:'ka-btn',type:'button','aria-expanded':researchExpanded===modelSelectionKey(row.provider.id,row.model.id),
                onClick:()=>setResearchExpanded(old=>old===modelSelectionKey(row.provider.id,row.model.id)?null:modelSelectionKey(row.provider.id,row.model.id))},
                tr('model_json.research_summary',{v0:row.research.reviewed,v1:row.research.total})),
              researchExpanded===modelSelectionKey(row.provider.id,row.model.id)?row.research.records.map(record=>
                h('div',{key:record.field,className:'ka-model-import-research'},
                  h('strong',null,importFieldLabel(record.field)+' · '+tr('model_json.research_status.'+record.status)),
                  record.value!==null?h('span',null,JSON.stringify(record.value)):null,
                  record.note?h('span',null,record.note):null,
                  ...record.sources.map(source=>h('a',{key:source.url,href:source.url,target:'_blank',rel:'noopener noreferrer'},source.url+' · '+source.checked_on+' · '+source.source_type)))):null):null,
            ...row.differences.map(diff=>h('div',{className:`ka-model-import-diff ${diff.conflict?'is-conflict':''}`,key:diff.field},
              h('span',null,`${importFieldLabel(diff.field)} (${diff.field})`+(diff.conflict?' ⚠':'')),
              h('span',null,JSON.stringify(diff.previous)+' → '+JSON.stringify(diff.value)),
              diff.researchSources?.length?h('div',{className:'ka-model-import-research'},
                h('span',null,tr('model_json.research_sources')),
                ...diff.researchSources.map((url,i)=>h('a',{key:url,href:url,target:'_blank',rel:'noopener noreferrer',title:url},
                  url+(diff.checkedOn?.[i]?' · '+diff.checkedOn[i]:'')+
                  (diff.sourceTypes?.[i]?' · '+diff.sourceTypes[i]:''))),
                diff.researchNote?h('span',null,diff.researchNote):null):null)))),
        ),
        h('div',{className:'ka-model-import-footer'},
          h('button',{className:'ka-btn',disabled:importBusy,onClick:()=>setImportReview(null)},tr('model_json.cancel')),
          h('button',{className:'ka-btn primary',disabled:importBusy||!importReview.review.some(row=>row.differences.length),
            onClick:applyImport},importBusy?tr('adaptive.saving'):tr('model_json.confirm')))
      )):null,

  )
}

// One read-only route explanation for both the Mode overview and saved Turns.
function RouteDiagnosticDetails({diagnostic,tr,resolveModel=createModelDisplayResolver()}){
  const d=diagnostic||{},candidates=Array.isArray(d.candidates)?d.candidates:[],excluded=Array.isArray(d.excluded_models)?d.excluded_models:[]
  return h('div',{className:'ka-r43-list'},
    h('div',{className:'ka-r43-line'},h('span',null,tr('routing.eligible_models')),h('strong',null,String(d.eligible_models??'—'))),
    h('div',{className:'ka-r43-line'},h('span',null,tr('routing.r43_excluded',{v0:d.excluded_models_count??excluded.length}))),
    d.selected_rank!=null?h('div',{className:'ka-r43-line'},tr('routing.r43_selected_rank',{v0:d.selected_rank,v1:d.eligible_models??'—'})):null,
    d.score_gap_to_best!=null?h('div',{className:'ka-r43-line'},tr('routing.r43_score_gap',{v0:d.score_gap_to_best})):null,
    ...((Array.isArray(d.reasons)?d.reasons:[]).slice(0,4).map((value,i)=>h('div',{className:'ka-r43-excluded',key:`reason-${i}`},String(value)))),
    candidates.length?h('div',{className:'ka-card-title'},tr('routing.r43_candidates')):h('div',{className:'ka-r43-note'},tr('routing.r43_no_detail')),
    ...candidates.map((row,i)=>h('div',{className:'ka-r43-row',key:`candidate-${row.provider_id}-${row.model}-${i}`},
      h('span',null,`${row.provider_id} / ${resolveModel(row.provider_id,row.model,row.name)}`),
      h('strong',null,`${Number(row.score||0).toFixed(3)}${row.selected?' · '+tr('routing.r43_selected'):''}${row.served?' · '+tr('routing.r43_served'):''}`),
      row.reasons?.length?h('span',{className:'meta'},row.reasons.join(' · ')):null)),
    excluded.length?h('div',{className:'ka-card-title'},tr('routing.r43_excluded_detail')):null,
    ...excluded.map((row,i)=>h('div',{className:'ka-r43-excluded',key:`excluded-${i}`},`${row.provider_id} / ${resolveModel(row.provider_id,row.model)}: ${row.reason}`)),
    h('div',{className:'ka-r43-note'},tr('routing.r43_priors'))
  )
}

// Visualize only valid ledger shares. Unknown or inconsistent totals do not
// become an artificial 100% pie. The existing textual ledger remains authoritative.
function usageTone(index){return `color-mix(in srgb,var(--ka-accent) ${Math.max(30,100-index*10)}%,var(--ka-surface))`}
function UsageRing({rows,label}){
  const segments=modelUsageSegments(rows)
  if(!segments)return null
  return h('svg',{className:'ka-usage-ring',viewBox:'0 0 100 100',role:'img','aria-label':label},
    h('circle',{cx:50,cy:50,r:39,fill:'none',stroke:'var(--ka-border-soft)',strokeWidth:9}),
    ...segments.map(({percent,start,index})=>h('circle',{key:index,cx:50,cy:50,r:39,pathLength:100,fill:'none',stroke:usageTone(index),strokeWidth:9,strokeDasharray:`${percent} ${100-percent}`,strokeDashoffset:-start,transform:'rotate(-90 50 50)'},h('title',null,`${rows[index].name||rows[index].model||'—'} · ${Math.round(percent)}%`))),
    h('text',{x:50,y:54,textAnchor:'middle',fill:'currentColor',fontSize:18,fontWeight:650},String(rows.length)))
}

// One header slot for page-level feedback; normal writes never show a banner.
function HeaderNotice({message,error,onRetry}){
  const [open,setOpen]=useState(false),ref=useRef(null),trigger=useRef(null)
  useEffect(()=>{setOpen(false)},[message])
  useEffect(()=>{
    if(!open)return
    const outside=e=>{if(!ref.current?.contains(e.target))setOpen(false)}
    document.addEventListener('pointerdown',outside,true)
    return()=>document.removeEventListener('pointerdown',outside,true)
  },[open])
  return h('div',{className:'ka-header-notice',ref,onKeyDown:e=>{if(e.key==='Escape'&&!isTextComposing(e)){e.preventDefault();e.stopPropagation();setOpen(false);trigger.current?.focus()}}},
    h('span',{className:'ka-header-live',role:error?'alert':'status'},message),
    h('button',{type:'button',ref:trigger,className:`ka-badge ka-header-notice-trigger ${error?'err':'warn'}`,title:message,'aria-expanded':open,'aria-label':message,onClick:()=>setOpen(v=>!v)},dot(error?'err':'warn'),error?tr('header.notice_error'):tr('header.notice_sync')),
    open?h('div',{className:'ka-header-notice-pop'},h('div',null,message),onRetry?h('button',{className:'ka-btn small',onClick:onRetry},tr('perf.retry_host')):null):null)
}

function ModesPage({router,onSelectMode,modeSaving=false,onReadError,noticeText="",noticeError=false,providers=[]}){
  const resolveModel=useMemo(()=>createModelDisplayResolver(providers),[providers])
  const catalog=router?.catalog||{}
  const packs=Array.isArray(catalog.packs)?catalog.packs:[]
  // Backend catalogue owns built-in order; the declared default comes first.
  // No Mode ID may be hard-coded here when more first-party Modes are added.
  const orderedPacks=[...packs].sort((a,b)=>Number(b.default===true)-Number(a.default===true))
  // Cards browse details. A separate explicit action saves the new-chat default.
  // Neither browsing nor saving retargets a running session.
  const savedPackId=router?.pack||orderedPacks.find(p=>p.enabled!==false)?.id||''
  const packMap=new Map(packs.map(p=>[p.id,p]))
  const packId=savedPackId
  const visibleTypes=visibleModeChoices(orderedPacks,packId)
  const active=packMap.get(packId)||orderedPacks[0]||{policies:[]}
  const [routing,setRouting]=useState(null)
  const defaultType=router?.policy||active.default_policy||active.policies?.[0]?.id||''
  const [viewingType,setViewingType]=useState(defaultType)
  const viewingPackRef=useRef(packId)
  const routingPending=useRef(null)
  const lastRoutingLoad=useRef({pack:null,time:0})
  const load=useCallback(async(force=false)=>{
    if(routingPending.current?.pack===packId)return routingPending.current.promise
    if(!force&&lastRoutingLoad.current.pack===packId&&Date.now()-lastRoutingLoad.current.time<20000)return
    const pending=(async()=>{
      try{const result=await api('/routing?compact=1');if(routingPending.current?.promise===pending){setRouting(result);lastRoutingLoad.current={pack:packId,time:Date.now()};onReadError('')}}
      catch(e){if(routingPending.current?.promise===pending)onReadError(e.message)}
    })()
    routingPending.current={pack:packId,promise:pending}
    try{await pending}finally{if(routingPending.current?.promise===pending)routingPending.current=null}
  },[packId,onReadError])
  useEffect(()=>{
    if(modeSaving)return
    load().catch(()=>{})
    // Visible-page refresh only; host diagnostics are not part of this view.
    const refresh=()=>{if(!document.hidden)load().catch(()=>{})}
    document.addEventListener('visibilitychange',refresh)
    window.addEventListener('focus',refresh)
    const timer=setInterval(refresh,60000) // while visible; 20 s cooldown
    return ()=>{clearInterval(timer);document.removeEventListener('visibilitychange',refresh);window.removeEventListener('focus',refresh)}
  },[load,packId,modeSaving])

  const policies=active.policies||[]
  const policyIds=policies.map(p=>p.id).join('|')
  useEffect(()=>{
    if(viewingPackRef.current!==packId){viewingPackRef.current=packId;setViewingType(defaultType);return}
    setViewingType(prev=>policies.some(p=>p.id===prev)?prev:defaultType)
  },[packId,policyIds,defaultType])
  const liveMap=new Map(((routing?.pack===packId?routing?.policies:[])||[]).map(p=>[p.id,p]))
  const selected=policies.some(p=>p.id===viewingType)?viewingType:defaultType
  const policy=liveMap.get(selected)||policies.find(p=>p.id===selected)||{}
  const currentId=policy.id||selected
  const recent=selectRecentModeRoute(policy,routing,packId,currentId)
  const workerMode=String(policy.worker_mode||'none')
  const splitText=workerMode==='always'?(policy.lightweight_single_pass?tr('mode.worker_substantive'):tr("ui.7964d1818505")):workerMode==='adaptive'?tr("ui.74b0d1125be7"):tr("ui.6246c440c794")
  const parallelText=workerMode==='none'?tr("ui.c19a9376c09e"):policy.max_parallel?tr("ui.4e3d02888833",{v0:(policy.max_parallel)}):tr("ui.74b0d1125be7")
  const modelRangeText=modeModelStrategy(packId,currentId,policy.tier_pool)
  const modelRangeNote=modeModelStrategyNote(packId,currentId)
  const reviewText=!policy.secondary_enabled?tr("ui.6c14bd7f6f9e"):policy.secondary_always?(policy.lightweight_single_pass?tr('mode.review_substantive'):tr("ui.ba368b24db61")):tr("ui.74b0d1125be7")
  const writerText=policy.single_writer===false?tr("ui.b895ef562db8"):tr("ui.03b9f476bce9")
  const signals=recent?.signals||{}
  const profileRows=[
    [tr("ui.8a53ded169c6"),signals.complexity??recent?.complexity],
    [tr("ui.cc9c5d304794"),signals.breadth],
    [tr("ui.969642d75a78"),signals.parallelizability],
    [tr("ui.96a9697379e2"),signals.risk],
    [tr("ui.689364eeecb4"),signals.write_intensity],
    [tr("ui.f4dcf66d6ca9"),signals.verification_value]
  ]
  const usage=policy?.recent_usage||{window_hours:60,turns:0,success:0,failed:0,other:0,models:[],recent_calls:[]}
  const usageModels=Array.isArray(usage.models)?usage.models:[]
  const providerCalls=usage.provider_calls||{}
  const hasActualCalls=Number(providerCalls.calls||0)>0
  const displayedModels=hasActualCalls?(providerCalls.models||[]):usageModels
  // Show a provider suffix only where a relay and a direct provider share a name.
  const ambiguousUsageNames=new Set(displayedModels.filter(row=>displayedModels.some(other=>
    other!==row&&other.provider_id!==row.provider_id&&resolveModel(other.provider_id,other.model,other.name)===resolveModel(row.provider_id,row.model,row.name)
  )).map(row=>resolveModel(row.provider_id,row.model,row.name)))
  const usageLabel=row=>{const name=resolveModel(row.provider_id,row.model,row.name);return ambiguousUsageNames.has(name)?`${name} (${row.provider_id})`:name}
  // One ACP turn can involve several provider invocations. Prefer the actual
  // terminal-round ledger; a turn summary must never be mislabeled as calls.
  const recentCalls=hasActualCalls?(providerCalls.recent_calls||[]):(Array.isArray(usage.recent_calls)?usage.recent_calls:[])
  const displayCount=hasActualCalls?providerCalls.calls:(usage.turns??0)
  const displaySuccess=hasActualCalls?providerCalls.success:(usage.turns>0?usage.success:0)
  const displayFailed=hasActualCalls?providerCalls.failed:(usage.turns>0?usage.failed:0)
  const displayMedian=hasActualCalls?providerCalls.median_total_ms:usage.median_total_ms
  const diversity=usage.diversity||{}
  // Selecting a pack is an explicit configuration change. Use the existing
  // serialized save queue, shared optimistic state and failure rollback.
  const changePack=value=>{
    if(value===packId)return
    const target=packMap.get(value)
    if(!target||target.enabled===false)return
    const policy=target.default_policy||target.policies?.[0]?.id
    if(!policy||!target.policies?.some(p=>p.id===policy))return
    onSelectMode(value,policy)
  }
  const changeType=value=>{
    if(policies.some(p=>p.id===value))setViewingType(value)
  }

  const content=h('div',{className:'ka-mode-body'},
    h(Panel,{title:tr('mode.details_title'),description:localizedType(packId,currentId,'short',policy.short_description||policy.description||''),className:'fill ka-mode-detail'},
      h('div',{className:'ka-mode-detail-content'},
        h('dl',{className:'ka-kv ka-mode-kv'},
          h('dt',null,tr("ui.24575c56a20e")),h('dd',{title:modelRangeNote||undefined},modelRangeText),
          h('dt',null,tr("ui.a9fab3668d6a")),h('dd',null,splitText),
          h('dt',null,tr("ui.9656348a5dfa")),h('dd',null,parallelText),
          h('dt',null,tr("ui.7d3c79af948e")),h('dd',null,writerText),
          h('dt',null,tr("ui.bd31109c9bbc")),h('dd',null,reviewText),
          h('dt',null,tr("ui.2cb9f466c85d")),h('dd',{className:'ka-ok'},tr("ui.d78cde076b67"))
        ),
        h('div',{className:'ka-sep'}),
        h('div',{className:'ka-card-title'},tr("ui.8cb83534519e")),
        recent?h('div',{className:'ka-profile-bars'},...profileRows.map(([label,value])=>{
          const known=value!=null&&Number.isFinite(Number(value))
          const v=known?Math.max(0,Math.min(1,Number(value))):0
          return h('div',{className:'ka-bar-row',key:label},
            h('span',null,label),
            h('div',{className:'ka-bar'},known?h('i',{style:{width:`${v*100}%`}}):null),
            h('span',{className:'ka-muted'},known?`${Math.round(v*100)}%`:'—')
          )
        })):h('div',{className:'ka-mode-empty compact'},tr("ui.e1cabbe0a0fd"))
      )
    ),
    h(Panel,{title:tr("ui.d2e30f5367bc"),description:tr("ui.38d1cb640c3f",{v0:canonicalFormName(currentId,policy.display_name)}),className:'fill ka-mode-usage'},
        h('div',{className:'ka-mode-usage-summary'},
          h('div',{className:'ka-mode-usage-stat'},h('span',null,tr(hasActualCalls?'mode.actual_calls':usage.turns>0?'mode.turn_summaries':'mode.actual_calls')),h('b',null,displayCount==null?'—':nfmt(displayCount))),
          h('div',{className:'ka-mode-usage-stat'},h('span',null,tr("ui.51991a5d111a")),h('b',{className:'ka-ok'},displaySuccess==null?'—':nfmt(displaySuccess))),
          h('div',{className:'ka-mode-usage-stat'},h('span',null,tr("ui.3e3c8068bb0e")),h('b',{className:'ka-err'},displayFailed==null?'—':nfmt(displayFailed))),
          h('div',{className:'ka-mode-usage-stat'},h('span',null,tr("ui.4cbcfa332d26")),h('b',null,displayCount===0?tr('ui.0cc05a38ad9b',{v0:0}):ms(displayMedian)))
      ),
      h('div',{className:'ka-scroll ka-mode-usage-scroll'},
        // The Modes page is a normal usage report, not a Durable Run
        // administration view. Only show a small explanation when evidence
        // cannot support model-level counts; never display terminal jargon.
        !hasActualCalls&&(usage.turns>0||usage.terminal_runs>0)?h('div',{className:'ka-r43-note',role:'note'},
          tr(usage.turns>0?'mode.calls_source_turns':'mode.calls_unavailable')):null,
        h('div',{className:'ka-sep'}),
        h('div',{className:'ka-card-title'},tr('routing.r43_usage')),
        h('div',{className:'ka-r43-note'},tr(hasActualCalls?'mode.trace_sample':'routing.r43_sample',{v0:hasActualCalls?providerCalls.calls:diversity.sample_turns||0,v1:hasActualCalls?displayedModels.length:diversity.observed_models||0})),
        !hasActualCalls&&diversity.top_share!=null?h('div',{className:'ka-r43-note'},tr('routing.r43_top',{v0:Math.round(diversity.top_share*100)})):null,
        !hasActualCalls?h('div',{className:'ka-r43-note'},tr(diversity.sufficient_sample?'routing.r43_observed':'routing.r43_not_enough')):null,
        h('div',{className:'ka-sep'}),
        h('div',{className:'ka-card-title'},tr("ui.2e6e3c2d2418")),
        displayedModels.length?h('div',{className:'ka-usage-visual'},h(UsageRing,{rows:displayedModels,label:tr('ui.2e6e3c2d2418')}),h('div',{className:'ka-usage-list'},...displayedModels.map((row,index)=>{
          const share=typeof row.share==='number'&&Number.isFinite(row.share)&&row.share>=0&&row.share<=1?row.share:null
          return h('div',{className:'ka-usage-row',key:`${row.provider_id}/${row.model}`},
            h('div',{className:'ka-usage-name',title:`${row.provider_id} / ${row.model}`},h('span',{className:'ka-usage-swatch','aria-hidden':true,style:{background:usageTone(index)}}),usageLabel(row)),
            h('div',{className:'ka-bar'},share==null?null:h('i',{style:{width:`${share*100}%`,background:usageTone(index)}})),
            h('span',{className:'ka-usage-pct'},share==null?'—':`${Math.round(share*100)}%`),
            h('span',{className:'ka-muted ka-usage-count'},tr("ui.7953844ec64d",{v0:(row.calls??row.turns??0)}))
          )
        }))):h('div',{className:'ka-mode-empty'},tr("ui.7b81b4c10bb0")),
        h('div',{className:'ka-sep'}),
        h('div',{className:'ka-between'},h('div',{className:'ka-card-title'},tr("ui.2cea0cbc55fa")),h('span',{className:'ka-muted ka-window-note'},tr("ui.acbbb8e5a0c1"))),
        recentCalls.length?h('div',{className:'ka-recent-calls'},...recentCalls.map((row,i)=>h('div',{className:'ka-recent-call',key:`${row.timestamp}-${row.model}-${i}`},
          h('span',{className:'ka-muted'},when(row.timestamp)),
          h('span',{className:'ka-recent-model',title:`${row.provider_id} / ${row.model}`},usageLabel(row)),
          h('span',{className:statusColor(row.outcome)},row.outcome==='success'?tr("ui.51991a5d111a"):row.outcome==='cancelled'?tr("ui.4d0b4688c787"):row.outcome==='interrupted'?tr("ui.44e681a374ac"):tr("ui.3e3c8068bb0e")),
          h('span',{className:'ka-muted ka-recent-duration'},ms(row.total_ms))
        ))):h('div',{className:'ka-mode-empty compact'},tr("ui.bf21382ecd45"))
      )
    )
  )

  return h('div',{className:'ka-page ka-mode-page'},
    h('div',{className:'ka-between ka-mode-toolbar'},
      h('div',{className:'ka-row'},
        h('span',{className:'ka-muted',style:{fontSize:'10px'}},tr('ui.ed0eea8f20ba')),
        orderedPacks.length>=2&&orderedPacks.length<=3?h('div',{className:'ka-mode-segment',role:'group','aria-label':tr('ui.ed0eea8f20ba')},
          ...orderedPacks.map(p=>h('button',{type:'button',key:p.id,'aria-pressed':p.id===packId,disabled:modeSaving||p.enabled===false,onClick:()=>changePack(p.id)},p.short_name||p.display_name||p.id))):
          h('div',{className:'ka-mode-select'},h(KSelect,{value:packId,onChange:changePack,ariaLabel:tr('ui.ed0eea8f20ba'),
          options:orderedPacks.map(p=>({value:p.id,label:p.short_name||p.display_name||p.id,disabled:p.enabled===false}))}))
      ),
      h('div',{className:'ka-mode-feedback'},noticeText?h(HeaderNotice,{message:noticeText,error:noticeError}):null),
      h('span',{className:'ka-chip ok'},tr('mode.new_chat_default',{v0:catalogPolicyName(catalog,packId,defaultType)}))
    ),
    h('div',{className:'ka-type-grid ka-type-grid-all',style:{'--ka-type-count':String(Math.max(1,Math.min(4,visibleTypes.length)))}},...visibleTypes.map(({pack,policy:pol})=>{
      const live=(pack.id===packId?liveMap.get(pol.id):null)||pol
      const wm=String(live.worker_mode||'none')
      const card=wm==='always'&&live.lightweight_single_pass?tr('mode.substantive_only'):wm==='always'?tr("ui.fb68dd52a529"):wm==='adaptive'?tr("ui.4811f962a0f6"):tr("ui.6b0e2c811656")
      const chosen=pack.id===packId&&pol.id===selected
      return h('button',{key:`${pack.id}:${pol.id}`,type:'button',className:`ka-type-card ${chosen?'on':''}`,onClick:()=>changeType(pol.id),
          'aria-pressed':chosen,title:`${pack.short_name||pack.display_name||pack.id} · ${canonicalFormName(pol.id,live.display_name)}`},
        h('div',{className:'ka-type-name'},canonicalFormName(pol.id),pol.id===defaultType&&pack.id===packId?h('span',{className:'ka-chip ok',style:{marginLeft:6}},tr('mode.default_badge')):null),
        h('div',{className:'ka-type-desc'},localizedType(pack.id,pol.id,'short',live.short_description||live.description||'')),
        h('div',{className:'ka-type-meta'},h('span',{className:'ka-chip',title:modeModelStrategyNote(pack.id,pol.id)||undefined},modeModelStrategy(pack.id,pol.id,live.tier_pool)),h('span',{className:'ka-chip'},card))
      )
    })),
    content
  )
}

// App-local, memory-only warm snapshot; never runs during Crew startup.
let _accountPageCache={updated:0,data:null}
let _accountPageRevision=0
function invalidateAccountPageCache(){_accountPageRevision+=1;_accountPageCache={updated:0,data:null}}
function AccountsPage(){
  const [data,setData]=useState(()=>_accountPageCache.data||{accounts:[],providers:[],summary:{}})
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[selected,setSelected]=useState('')
  const [local,setLocal]=useState(null)
  const load=useCallback(async()=>{
    setBusy(true);setError('')
    try{
      const revision=_accountPageRevision
      const fresh=await api('/accounts')
      if(revision===_accountPageRevision){_accountPageCache={data:fresh,updated:Date.now()};setData(fresh)}
    }catch(e){setError(e.message)}finally{setBusy(false)}
  },[])
  useEffect(()=>{if(!_accountPageCache.data||Date.now()-_accountPageCache.updated>30000)load()},[load])
  useEffect(()=>{
    let live=true, pending=false, revision=''
    const refreshLocal=async()=>{
      if(!live||pending||document.hidden)return
      pending=true
      try{
        const marker=await api('/records/revision')
        if(!live||marker.revision===revision&&revision&&revision!=='unavailable')return
        const snapshot=await api('/accounts?local_only=1')
        if(live){setLocal(snapshot);revision=snapshot.unstable?'':snapshot.revision}
      }catch(_){/* Keep the last observed local counters on transient read failures. */}
      finally{pending=false}
    }
    refreshLocal()
    const timer=setInterval(refreshLocal,5000)
    return()=>{live=false;clearInterval(timer)}
  },[])
  const accounts=mergeAccountLocalUsage(data.accounts||[],local), summary=data.summary||{}, hasSnapshot=!!_accountPageCache.data
  return h('div',{className:'ka-page ka-account-page'},
    h(Metrics,{items:[{k:tr("ui.ed84264f9a04"),v:hasSnapshot?String(summary.configured_providers??0):"—"},{k:tr("ui.785dcac7bb21"),v:hasSnapshot?String(summary.capable_providers??0):"—"},{k:tr("ui.eabbc2c9be7f"),v:hasSnapshot?String(summary.ok??0):"—",tone:'ka-ok'},{k:tr("ui.126a380f09b1"),v:hasSnapshot?String(summary.errors??0):"—",tone:'ka-err'}]}),
    h(Panel,{className:'fill ka-account-status'},
      error&&accounts.length?h('div',{className:'ka-err ka-account-error',role:'alert'},error):null,
      accountView({h,tr,tOptional,nfmt,when,locale:ACTIVE_UI_LOCALE,account:resolveAccount(accounts,selected),accounts,onSelect:setSelected,onRefresh:load,busy,error,emptyMessage:busy?tr("ui.30113e6c3cee"):error?error:tr("ui.fd5c3559d1fc")}))
  )
}


function scheduleLabel(task){
  const spec=task.schedule_spec||{}
  if(spec.kind==='every'&&Number.isSafeInteger(spec.seconds)&&spec.seconds>0){
    const seconds=spec.seconds
    const [unit,divisor]=seconds%3600===0?['hour',3600]:seconds%60===0?['minute',60]:['second',1]
    const interval=new Intl.NumberFormat(ACTIVE_UI_LOCALE,{style:'unit',unit,unitDisplay:'long'}).format(seconds/divisor)
    return tr('task_view.schedule_every',{v0:interval})
  }
  if(spec.kind==='at'&&spec.timestamp&&spec.timezone){
    try{
      const time=dateLabel(spec.timestamp,{dateStyle:'medium',timeStyle:'short',timeZone:spec.timezone})
      if(time!=='—')return tr('task_view.schedule_at',{v0:time})
    }catch(_){/* Use Crew's supplied description when the WebView lacks the zone. */}
  }
  if(spec.kind==='cron'&&spec.expression){
    const clock=/^(\d{1,2})\s+(\d{1,2})\s+\*\s+\*\s+([0-7]|\*)$/.exec(spec.expression.trim())
    if(clock&&Number(clock[1])<60&&Number(clock[2])<24){
      const time=dateLabel(Date.UTC(2000,0,2,Number(clock[2]),Number(clock[1]))/1000,
        {hour:'numeric',minute:'2-digit',timeZone:'UTC'})
      if(clock[3]==='*')return tr('task_view.schedule_daily',{v0:time})
      const day=dateLabel(Date.UTC(2000,0,2+(Number(clock[3])%7))/1000,{weekday:'long',timeZone:'UTC'})
      return tr('task_view.schedule_weekly',{v0:day,v1:time})
    }
    return `Cron · ${spec.expression}`
  }
  return task.schedule||'—'
}

function TasksPage({onNavigate,providers=[],onDecisionSaved}){
  const [data,setData]=useState({tasks:[],models:[],background:{model:''}})
  const [busy,setBusy]=useState(''),[error,setError]=useState(''),[writeError,setWriteError]=useState('')
  const [loaded,setLoaded]=useState(false),[loading,setLoading]=useState(true)
  const pendingTasks=useRef(null)
  const lastTaskRefresh=useRef(0)
  const taskBusy=useRef(false)
  taskBusy.current=!!busy
  const load=useCallback(()=>{
    if(pendingTasks.current)return pendingTasks.current
    setLoading(true)
    const promise=(async()=>{
      try{const tasks=await api('/tasks');setData(tasks);setLoaded(true);setError('')}
      catch(e){setError(e.message||String(e))}
    })().finally(()=>setLoading(false))
    pendingTasks.current=promise
    promise.finally(()=>{if(pendingTasks.current===promise)pendingTasks.current=null}).catch(()=>{})
    return promise
  },[])
  useEffect(()=>{
    const refresh=()=>{
      if(document.hidden||taskBusy.current||Date.now()-lastTaskRefresh.current<15000)return
      lastTaskRefresh.current=Date.now();load().catch(()=>{})
    }
    refresh()
    const timer=setInterval(refresh,30000) // visible only, not a 12 s polling loop
    window.addEventListener('focus',refresh)
    document.addEventListener('visibilitychange',refresh)
    return()=>{clearInterval(timer);window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',refresh)}
  },[load])
  const tasks=Array.isArray(data.tasks)?data.tasks:[]
  const models=Array.isArray(data.models)?data.models:[]
  const background=data.background||{}
  const backgroundPin=value=>String(value||'').trim().toLowerCase()==='auto'?'':String(value||'').trim()
  const configuredBackground=backgroundPin(background.model)
  const mainBackend=data.main_backend||'unknown'
  const byoSelected=mainBackend==='kiro-byo'
  const editable=byoSelected&&!error
  const backendName=id=>id==='kiro-byo'?'Kiro BYO':id==='kas'?'Kiro Agent':id==='kiro'?'Kiro CLI':id==='unknown'?'—':id||'—'
  const known=new Set(models.map(m=>m.id))
  // Only the active BYO catalogue is selectable.  Historical Crew pins from
  // the official Harness are displayed separately, never reinserted as choices.
  const foreignPin=value=>!!value&&value!=='auto'&&!known.has(value)
  const optionsForTask=[{value:'',label:tr('linkage.inherit_model')},...models.map(m=>({value:m.id,label:modelDisplayName(m)}))]
  const optionsForBackground=optionsForTask.filter(option=>backgroundPin(option.value))
  const formDecision=data.form_decision||{mode:'local',model:''}
  const decisionValue=formDecision.mode==='ai'?formDecision.model:''
  const optionsForDecision=[{value:'',label:tr('task_decision.local')},...models.filter(m=>m.kind==='concrete'&&String(m.id).toLowerCase()!=='auto').map(m=>({value:m.id,label:modelDisplayName(m)}))]
  const saveDecision=model=>update('form:decision','/tasks/form-decision',{mode:model?'ai':'local',model,expected:formDecision},result=>{if(result.form_decision)onDecisionSaved?.(result.form_decision)})
  const modelLabel=value=>{const id=String(value||'').trim();if(!id)return tr('linkage.inherit_model');if(id==='auto')return 'Auto';return models.find(m=>m.id===id)?.name||id}
  const update=async(key,url,payload,onSaved)=>{
    setBusy(key);setWriteError('')
    try{const result=await api(url,{method:'PUT',body:JSON.stringify(payload)});onSaved?.(result)}
    catch(e){setWriteError(e.message)}
    finally{
      if(pendingTasks.current)await pendingTasks.current.catch(()=>{})
      await load();setBusy('')
    }
  }
  const statusText=t=>{const status=t.last_status_visible??t.last_status;return !t.enabled?tr('ui.6c7dcbb73a59'):t.last_history_cleared?tr('task_console.history_cleared'):status==='ok'?tr('ui.35b15d3f3fdc'):status==='error'?tr('ui.ec2121fd63ee'):tr('ui.2c77b2ddf86e')}
  const approvalOptions=[{value:'',label:tr('task_console.approval_default')},{value:'auto',label:tr('task_console.approval_auto')}]
  const saveApproval=(t,v)=>update(`approval:${t.id}`,`/tasks/${encodeURIComponent(t.id)}/execution`,{approval_mode:v,expected_approval_mode:t.approval_mode})
  const saveHidden=(t,v)=>update(`hidden:${t.id}`,`/tasks/${encodeURIComponent(t.id)}/execution`,{hide_in_chat:v,expected_hide_in_chat:t.hide_in_chat})
  const taskCard=t=>{
    const noModel=t.execution_kind==='script'||t.execution_kind==='command'
    const lastStatus=t.last_status_visible??t.last_status
    const title=t.name&&!t.name_missing?t.name:tr('ui.91234e26743e')
    return h('article',{className:'ka-card ka-task-console-job',key:t.id},
      h('div',{className:'ka-task-card-head'},
        h('div',null,h('div',{className:'ka-task-title'},title),
          h('div',{className:'ka-task-id',title:t.schedule},scheduleLabel(t),t.timezone?` · ${t.timezone}`:'')),
        h('span',{className:`ka-badge ${!t.last_history_cleared&&lastStatus==='error'?'err':!t.enabled?'warn':''}`,title:t.last_history_cleared?tr('task_console.history_note'):''},statusText(t))
      ),
      h('div',{className:'ka-task-console-model-row'},
        h('div',{className:'ka-task-console-model-copy'},
          h('div',{className:'ka-task-field-label'},tr('ui.f86c1057e625')),
          h('div',{className:'ka-task-console-helper'},noModel?tr('linkage.no_acp_model'):t.model?tr('task_console.explicit'):tr('task_console.inherited'))
        ),
        noModel?h('span',{className:'ka-chip'},tr('linkage.no_acp_model')):!byoSelected?
          h('span',{className:'ka-chip'},modelLabel(t.model)):
          h(KSelect,{floating:true,
            value:t.model||'',options:optionsForTask,placeholder:tr('linkage.foreign_model'),
            disabled:!editable||!!busy,onChange:v=>update(`model:${t.id}`,`/tasks/${encodeURIComponent(t.id)}/model`,{model:v,expected_model:t.model||''}),
            ariaLabel:tr('task_view.model_for',{v0:title})
          })
      ),
      !noModel&&byoSelected&&foreignPin(t.model)?h('div',{className:'ka-task-console-helper ka-err'},`${tr('linkage.foreign_model')}: ${t.model}`):null,
      !noModel?h('details',{className:'ka-task-console-details'},
        h('summary',null,tr('task_console.advanced')),
        h('div',{className:'ka-task-console-advanced'},
          h('div',{className:'ka-task-console-setting'},
            h('div',{className:'ka-task-console-model-copy'},
              h('div',{className:'ka-task-field-label'},tr('task_console.approval')),
              h('div',{className:'ka-task-console-helper'},tr('task_console.approval_help'))),
            t.approval_mode==null?h('span',{className:'ka-muted'},tr('task_console.setting_unavailable')):
              h(KSelect,{floating:true,value:t.approval_mode,disabled:!editable||!!busy,onChange:v=>saveApproval(t,v),options:approvalOptions,ariaLabel:tr('task_console.approval')})
          ),
          h('div',{className:'ka-task-console-setting'},
            h('div',{className:'ka-task-console-model-copy'},
              h('div',{className:'ka-task-field-label'},tr('task_console.hide_chat')),
              h('div',{className:'ka-task-console-helper'},tr('task_console.hide_chat_help'))),
            typeof t.hide_in_chat!=='boolean'?h('span',{className:'ka-muted'},tr('task_console.setting_unavailable')):
              h('button',{type:'button',className:'ka-task-console-switch',role:'switch','aria-checked':t.hide_in_chat,'aria-label':tr('task_console.hide_chat'),disabled:!editable||!!busy,onClick:()=>saveHidden(t,!t.hide_in_chat)})
          )
        )
      ):null,
      !t.last_history_cleared&&lastStatus==='error'&&t.last_error?h('div',{className:'ka-task-error'},t.last_error):null
    )
  }
  const taskNotice=(message,key)=>message?h('div',{className:'ka-task-error',key,role:'alert'},message):null
  const knownBackend=mainBackend!=='unknown'
  return h('div',{className:'ka-page ka-task-page ka-task-dashboard'},
    h('div',{className:'ka-scroll ka-task-console-scroll'},
      h('div',{className:'ka-task-console-hero'},
        h('div',{className:'ka-task-backend'},
          h('div',{className:'ka-task-backend-icon'},h(NavIcon,{name:'tasks'})),
          h('div',null,
            h('span',{className:'ka-muted'},tr('task_console.harness')),
            h('div',{className:'ka-task-console-hero-title'},backendName(mainBackend)))),
        h('div',{className:'ka-task-backend-actions'},
          knownBackend?h('span',{className:`ka-chip ${editable?'ok':'warn'}`},editable?tr('task_view.editable'):tr('task_console.readonly')):null,
          h('button',{type:'button',className:'ka-btn',disabled:!!busy||loading,onClick:load},loading?tr('records.center.loading'):tr('linkage.refresh')))),
      taskNotice(error,'read'),taskNotice(writeError,'write'),
      h('div',{className:'ka-task-dashboard-grid'},
        h(Panel,{title:tr('task_console.schedules'),description:tr('task_view.schedule_help'),className:'fill ka-task-schedules',
          action:loaded?h('span',{className:'ka-chip'},tr('linkage.schedule_count',{v0:tasks.length})):null},
          tasks.length?h('div',{className:'ka-task-console-job-list'},tasks.map(taskCard))
            :!loaded&&loading?h('div',{className:'ka-task-console-empty',role:'status'},tr('records.center.loading'))
            :loaded&&!error?h('div',{className:'ka-task-console-empty'},tr('ui.053fb5e4fe52')):null),
        h(Panel,{title:tr('task_workspace.models'),className:'fill ka-task-models'},
          h('section',{className:'ka-task-model-section ka-task-background'},
            h('div',{className:'ka-task-model-section-head'},h('h3',null,tr('task_view.background_model')),h('p',null,tr('task_view.background_help'))),
          loaded?h('div',{className:'ka-task-background-fields'},
            h('div',{className:'ka-task-field-label'},tr('task_console.configured')),
            byoSelected?h(KSelect,{floating:true,value:configuredBackground,disabled:!editable||!!busy||!optionsForBackground.length,
              placeholder:tr(configuredBackground?'linkage.foreign_model':'task_view.background_unset'),
              onChange:v=>update('background:model','/tasks/background-model',{model:v,expected_model:configuredBackground}),
              options:optionsForBackground,ariaLabel:tr('task_view.background_model')})
              :h('strong',null,configuredBackground?modelLabel(configuredBackground):tr('task_view.background_unset')),
            byoSelected&&!configuredBackground?h('div',{className:'ka-task-console-helper'},tr('task_view.background_requires_model')):null,
            byoSelected&&foreignPin(configuredBackground)?h('div',{className:'ka-task-console-helper ka-err'},`${tr('linkage.foreign_model')} · ${configuredBackground}`):null,
            !byoSelected?h('p',{className:'ka-task-console-helper'},tr('task_console.sync_official')):null)
            :loading?h('div',{className:'ka-task-console-empty',role:'status'},tr('records.center.loading')):null),
          h('section',{className:'ka-task-model-section ka-task-decision'},
            h('div',{className:'ka-task-model-section-head'},h('h3',null,tr('task_decision.title')),h('p',null,tr('task_decision.description'))),
          loaded?h('div',{className:'ka-task-background-fields'},
            h('div',{className:'ka-task-field-label'},tr('task_decision.model')),
            h(KSelect,{floating:true,value:decisionValue,disabled:!editable||!!busy,options:optionsForDecision,side:'bottom-only',
              placeholder:tr('linkage.foreign_model'),ariaLabel:tr('task_decision.model'),onChange:saveDecision}))
            :loading?h('div',{className:'ka-task-console-empty',role:'status'},tr('records.center.loading')):null)),
        h(Panel,{title:tr('task_sources.title'),className:'fill ka-task-activity',
          action:h('button',{type:'button',className:'ka-btn small',onClick:()=>onNavigate?.('records')},tr('task_console.open_records'))},
          h('ul',{className:'ka-task-source-list'},Object.keys(RECORD_SOURCE_GROUPS).map(group=>
            h('li',{className:'ka-task-source-row',key:group,title:tr(`task_sources.${group}`)},
              h('strong',null,tr(`records.group.${group}`)),
              h('span',null,tr(`task_sources.${group}`)))))))
    )
  )
}

function VideoJobRecords(){
  const [snapshot,setSnapshot]=useState(null),[error,setError]=useState(''),[loading,setLoading]=useState(false)
  const [open,setOpen]=useState(false),serial=useRef(0)
  useEffect(()=>()=>{serial.current+=1},[])
  const load=useCallback(async()=>{
    const id=++serial.current;setLoading(true);setError('')
    try{const value=await api('/video-jobs');if(id===serial.current)setSnapshot(value)}
    catch(e){if(id===serial.current)setError(e.message||String(e))}
    finally{if(id===serial.current)setLoading(false)}
  },[])
  const activityTime=stamp=>dateLabel(stamp,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})
  const taskNotice=(message,key)=>message?h('div',{className:'ka-task-error',key,role:'alert'},message):null
  const videoStateLabel=status=>{
    const key=({queued:'queued',in_progress:'running',completed:'completed',failed:'failed',
                cancelled:'cancelled',expired:'expired',submission_unknown:'unknown',journal_unreadable:'unreadable'})[status]
    return key?tr(`video_jobs.${key}`):String(status||'—')
  }
  const runRow=job=>{
    const tone=['failed','expired','submission_unknown','journal_unreadable'].includes(job.status)?'err':job.status==='completed'?'ok':'warn'
    return h('li',{className:'ka-task-activity-row',key:`video:${job.local_id}`},
      h('div',{className:'ka-task-activity-main'},
        h('small',{className:'ka-muted'},tr('task_view.video_event')),
        h('strong',null,compactTypeLabel(job.model)||'—'),
        h('details',{className:'ka-task-console-details'},
          h('summary',null,tr('task_view.job_details')),
          h('div',{className:'ka-task-console-helper'},`${tr('video_jobs.local_id')} · ${job.local_id}`),
          job.remote_id?h('div',{className:'ka-task-console-helper'},`${tr('video_jobs.remote_id')} · ${job.remote_id}`):null,
          h('div',{className:'ka-task-console-helper'},[job.execution_protocol,job.seconds?tr('ui.0cc05a38ad9b',{v0:job.seconds}):'',job.size].filter(Boolean).join(' · ')),
          job.path?h('div',{className:'ka-task-console-helper'},job.path):null,
          job.cancel_requested&&['queued','in_progress'].includes(job.status)?h('p',{className:'ka-warn'},tr('video_jobs.cancel_pending')):null,
          job.path&&job.integrity_recorded===false?h('p',{className:'ka-warn'},tr('video_jobs.legacy_integrity')):null,
          job.detail?h('div',{className:'ka-task-console-helper'},job.detail):null,
          h('p',{className:'ka-task-console-helper'},tr('video_jobs.readonly')))),
      h('div',{className:'ka-task-activity-end'},
        h('span',{className:`ka-chip ${tone}`},videoStateLabel(job.status)),
        h('time',null,activityTime(job.updated_at||job.created_at))))
  }
  return h('details',{className:'ka-record-disclosure ka-video-records',open,onToggle:e=>{
      const next=e.currentTarget.open;setOpen(next);if(next&&!snapshot&&!loading)load()
    }},h('summary',null,tr('video_jobs.title')),
    open?h('div',null,
      h('button',{type:'button',className:'ka-btn small',disabled:loading,onClick:load},tr(loading?'records.center.loading':'linkage.refresh')),
      taskNotice(error,'video'),
      taskNotice(snapshot?.unreadable_count?tr('video_jobs.unreadable_warning',{v0:snapshot.unreadable_count}):'','unreadable'),
      taskNotice(snapshot?.scan_truncated?tr('video_jobs.scan_truncated'):'','truncated'),
      snapshot?.has_more?h('div',{className:'ka-task-console-helper'},tr('video_jobs.more_warning')):null,
      snapshot?.jobs?.length?h('ul',{className:'ka-task-activity-list'},snapshot.jobs.map(runRow)):
        snapshot&&!snapshot.unreadable_count&&!snapshot.scan_truncated?h('div',{className:'ka-task-console-empty'},tr('video_jobs.empty')):null):null)
}

function RecordsPage({data,trace,records,work,loading=false,modeCatalog,locale,onReload,providers=[]}){
  const resolveModel=useMemo(()=>createModelDisplayResolver(providers),[providers])
  const resolveProvider=useMemo(()=>createProviderDisplayResolver(providers),[providers])
  const turnProvider=t=>resolveProvider(t.provider_id,t.provider_name)
  const providerLabel=t=>`${tr('records.center.provider')} · ${turnProvider(t)}`
  const turnName=t=>turnModelName(resolveModel,t)
  const [tab,setTab]=useState('requests'),[runtimeScope,setRuntimeScope]=useState('execution')
  const [requestSource,setRequestSource]=useState('all'),[requestQuery,setRequestQuery]=useState(''),[requestForm,setRequestForm]=useState('all')
  const recordWhen=ts=>formatRecordTimestamp(ts,locale,true)
  const recordDate=stamp=>formatRecordTimestamp(stamp,locale)
  const runtimeLabel=group=>tr(`ux.runtime.${['run','turn','session','event'].includes(group.group_type)?group.group_type:'other'}`,{
    v0:group.group_type==='event'?traceEventLabel(group.group_id):String(group.group_id||'').slice(-12)||'—',
  })
  const recordNumber=v=>{const n=Number(v||0);return Number.isFinite(n)?n.toLocaleString(locale||'en'):'—'}
  const [busy,setBusy]=useState(false)
  const [clearScope,setClearScope]=useState('all')
  const [clearFeedback,setClearFeedback]=useState(null)
  const [selectedGroup,setSelectedGroup]=useState(null)
  const [selectedTurn,setSelectedTurn]=useState(null)
  const [detailTrace,setDetailTrace]=useState([])
  const [detailBusy,setDetailBusy]=useState(false)
  const [detailError,setDetailError]=useState('')
  const [showEventRows,setShowEventRows]=useState(false)
  // A request is allowed to update the drawer only while it is the latest
  // selection. Closing it or unmounting the Records tab invalidates in-flight IO.
  const detailRequestVersion=useRef(0),groupCloseButton=useRef(null),groupTrigger=useRef(null)
  useEffect(()=>{if(selectedGroup)groupCloseButton.current?.focus()},[selectedGroup])
  useEffect(()=>()=>{detailRequestVersion.current+=1},[])
  const s=sharedUsageMetrics(data?.summary||{},data?.usage_summary??data?.summary?.usage_summary)
  const recordSummary=records?.summary||{}
  const unifiedEvents=Array.isArray(records?.events)?records.events:[]
  const runtimeGroups=Array.isArray(records?.runtime_groups)?records.runtime_groups:[]
  const turns=(data?.turns||[]).slice().reverse()
  const sourceKeys=['form_decision','session','background','knowledge','bot','conductor','worker','research','heartbeat','cron','subagent','taskrunner','workflow','workflow_author','consolidation','side','thread','secretary','guest','dashboard_agent','custom_agent','unknown']
  const sourceKey=t=>sourceKeys.includes(t.request_source)?t.request_source:t.is_background_role===true?'background':t.selection_source==='knowledge_model'?'knowledge':'unknown'
  const sourceLabel=t=>{const base=tr(`records.source.${sourceKey(t)}`);const purpose=utilityCopy(t.request_utility_purpose,ACTIVE_UI_LOCALE,ACTIVE_MESSAGES);return purpose?`${base} · ${purpose}`:base}
  const basisLabel=t=>tr(`records.basis.${['agent_id','host_role','host_channel','work_link','legacy_role','legacy_selection','decision_request'].includes(t.request_source_basis)?t.request_source_basis:'unknown'}`)
  const sourceGroup=t=>recordSourceGroup(sourceKey(t))
  const groupCounts=turns.reduce((counts,t)=>{const k=sourceGroup(t);counts[k]=(counts[k]||0)+1;return counts},{})
  const filterGroups=Object.keys(RECORD_SOURCE_GROUPS).filter(k=>groupCounts[k]>0||requestSource===k)
  const formName=f=>f.kind==='form'?catalogPolicyName(modeCatalog,f.pack,f.policy):'—'
  const formLabel=t=>{const f=requestFormIdentity(t);return f.kind==='form'?`${catalogPackName(modeCatalog,f.pack)} · ${formName(f)}`:formName(f)}
  const formEvidence=t=>{const f=requestFormIdentity(t);return f.basis==='turn_route'?tr('records.form.turn_route'):f.basis==='background_route'?tr('records.form.background_route'):f.basis==='concrete_selection'?tr('records.form.direct'):tr('records.form.unknown')}
  const formGroups=new Map()
  for(const t of turns){const f=requestFormIdentity(t),key=requestFormFilterKey(t),prior=formGroups.get(key);formGroups.set(key,{...f,key,count:(prior?.count||0)+1})}
  const formOptions=[{value:'all',label:tr('records.form.all')},...[...formGroups.values()].sort((a,b)=>a.key.localeCompare(b.key)).map(f=>({value:f.key,label:`${f.kind==='form'?catalogPackName(modeCatalog,f.pack)+' · '+formName(f):tr('records.form.none')} (${f.count})`}))]
  if(requestForm!=='all'&&!formGroups.has(requestForm))formOptions.push({value:requestForm,label:`${requestForm==='none'?tr('records.form.none'):requestForm} (0)`})
  const visibleTurns=turns.filter(t=>(requestSource==='all'||sourceGroup(t)===requestSource)&&(requestForm==='all'||requestFormFilterKey(t)===requestForm)&&[turnName(t),t.served_model,t.provider_id,turnProvider(t),sourceLabel(t),formLabel(t),requestFormFilterKey(t),requestFormFilterKey(t)==='none'?tr('records.form.none'):''].some(x=>String(x||'').toLocaleLowerCase().includes(requestQuery.trim().toLocaleLowerCase())))
  const runs=data?.runs||[]
  const events=trace?.events||[]
  const routeEvents=events.filter(e=>e.event==='model.route.selected').slice().reverse()
  const recoveredRuns=runs.filter(r=>Number(r.retry_count||0)>0||Number(r.resume_count||0)>0||Number(r.replan_count||0)>0||['pending_restart','resuming','retrying','replanning','unknown_side_effect'].includes(String(r.recovery_state||'')))
  const linkedWork=Array.isArray(work?.tasks)?work.tasks:[]
  const unlinkedCrewRuns=Array.isArray(work?.unlinkedCrewRuns)?work.unlinkedCrewRuns:[]
  const attentionItems=Array.isArray(work?.attention?.items)?work.attention.items:[]
  const safetyItems=Array.isArray(work?.attention?.safetyVerificationItems)?work.attention.safetyVerificationItems:attentionItems.filter(x=>x.executionSignal==='unknown_side_effect')
  const diagnosticItems=Array.isArray(work?.attention?.executionDiagnosticItems)?work.attention.executionDiagnosticItems:attentionItems.filter(x=>x.executionSignal!=='unknown_side_effect')
  const attentionTotal=Number(work?.attention?.totalInWindow||0)
  const attentionTriage=work?.attention?.triage||{}
  const manualVerification=Number(attentionTriage.manualVerificationInWindow||0)
  const executionDiagnostics=Number(attentionTriage.executionDiagnosticsInWindow||0)
  const workSignal=key=>tr(`work.signal.${key||'unknown'}`)

  const clearOptions=[
    ['all',tr('records.center.scope_all')],
    ['turns',tr('records.center.scope_turns')],
    ['trace',tr('records.center.scope_trace')],
    ['safe_runs',tr('records.center.scope_runs')]
  ]
  const clear=async()=>{
    if(busy)return
    const label=clearOptions.find(([v])=>v===clearScope)?.[1]||clearScope
    const confirmation=clearScope==='all'?'records.center.clear_confirm_full':'records.center.clear_confirm_scoped'
    if(!confirm(tr(confirmation,{v0:label})))return
    setBusy(true)
    setClearFeedback(null)
    try{
      const full=clearScope==='all'?'&confirm=erase-all-byo-history':''
      const result=await api(`/records?scope=${encodeURIComponent(clearScope)}${full}`,{method:'DELETE'})
      invalidateAccountPageCache()
      closeDetail()
      // Clearing may commit several ledgers before an error; re-read even on
      // failure, and distinguish an API success from a failed UI refresh.
      let refreshed=true
      try{await onReload({afterClear:true,clearResult:result})}catch(_){refreshed=false}
      const removed=result?.removed||{}
      const remaining=result?.remaining||{}
      const remainingHistory=Number(remaining.turns||0)+Number(remaining.routing||0)+Number(remaining.runtime||0)+Number(remaining.recovery||0)+Number(remaining.runs||0)
      const summary=tr('records.center.clear_result',{v0:removed.turns||0,v1:removed.trace_events||0,v2:removed.safe_runs||0})
      const note=clearScope==='all'?tr('records.center.clear_learning_preserved'):''
      const warning=(result?.verified_empty===false||remainingHistory)?tr('records.center.clear_incomplete'):(!refreshed?tr('records.center.clear_refresh_failed'):'')
      const protectedNotice=result?.retained_protected_runs?tr(result.run_page_saturated?'records.center.clear_protected_limited':'records.center.clear_protected_notice',{v0:result.retained_protected_runs}):''
      setClearFeedback({kind:warning?'warn':'ok',message:[summary,note,warning,protectedNotice].filter(Boolean).join('\n')})
    }catch(e){
      let refreshed=true
      // A partial disk clear can occur even when the endpoint reports an error.
      invalidateAccountPageCache()
      try{await onReload({afterClear:true})}catch(_){refreshed=false}
      const preflightBusy=e?.code==='HISTORY_TURN_BUSY'
      setClearFeedback({kind:preflightBusy?'warn':'err',message:(preflightBusy?tr('records.center.clear_turn_busy'):tr('records.center.clear_failed',{v0:String(e?.message||e)}))+'\n'+tr(refreshed?(preflightBusy?'records.center.clear_busy_reloaded':'records.center.clear_after_failure'):'records.center.clear_refresh_failed')})
    }finally{setBusy(false)}
  }
  const closeDetail=()=>{
    detailRequestVersion.current+=1
    setSelectedTurn(null);setSelectedGroup(null);setDetailTrace([]);setDetailError('');setDetailBusy(false);setShowEventRows(false)
    groupTrigger.current?.focus();groupTrigger.current=null
  }
  const openGroup=async (group,trigger)=>{
    groupTrigger.current=trigger
    const version=++detailRequestVersion.current
    setSelectedTurn(null);setSelectedGroup(group);setDetailTrace([]);setDetailError('');setShowEventRows(false)
    setDetailBusy(true)
    const key=group.group_type==='run'?'run_id':group.group_type==='turn'?'turn_id':group.group_type==='session'?'session_id':'event'
    try{
      const result=await api(`/runtime-trace?limit=500&${key}=${encodeURIComponent(group.group_id)}`)
      if(detailRequestVersion.current===version)setDetailTrace(result.events||[])
    }catch(e){if(detailRequestVersion.current===version)setDetailError(e.message)}
    finally{if(detailRequestVersion.current===version)setDetailBusy(false)}
  }
  const openDetail=async turn=>{
    const version=++detailRequestVersion.current
    setSelectedGroup(null);setSelectedTurn(turn);setDetailTrace([]);setDetailError('');setShowEventRows(false)
    const turnId=String(turn?.turn_id||'').trim(),runId=String(turn?.run_id||'').trim()
    if(!turnId&&!runId){setDetailBusy(false);return}
    setDetailBusy(true)
    const filter=turnId?`turn_id=${encodeURIComponent(turnId)}`:`run_id=${encodeURIComponent(runId)}`
    try{
      const r=await api(`/runtime-trace?limit=500&${filter}`)
      if(detailRequestVersion.current===version)setDetailTrace(r.events||[])
    }catch(e){if(detailRequestVersion.current===version)setDetailError(e.message)}
    finally{if(detailRequestVersion.current===version)setDetailBusy(false)}
  }

  const stat=(label,value,title)=>h('div',{className:'ka-record-stat'},h('span',{title},label),h('b',null,value))
  const emptyUsage=!loading&&data!=null&&turns.length===0&&Number(s.turns||0)===0&&!(data?.usage_summary?.completed_rounds>0)
  const emptyRecords=!loading&&records!=null&&unifiedEvents.length===0
  const usageUnknown=emptyUsage?'0':'—'
  const knownNumber=value=>value==null?(emptyRecords?'0':'—'):recordNumber(value)
  const usage=h('div',{className:'ka-record-stats'},
    h('div',{className:'ka-record-stats-card left','aria-hidden':true}),
    h('div',{className:'ka-record-stats-card right','aria-hidden':true}),
    h('div',{className:'ka-record-stats-heading'},h('strong',{title:tr('records.usage_shared_scope')},tr('records.metric.model_usage')),
      h('div',{className:'ka-record-reasoning'},h('span',null,tr('ui.c9d3b085e2f4')),h('b',null,(s.reasoning_usage_reported_turns||0)>0?recordNumber(s.reasoning_tokens):usageUnknown))),
    h('div',{className:'ka-record-stats-controls'},
      h(KSelect,{value:clearScope,disabled:busy,onChange:setClearScope,ariaLabel:tr('records.center.clear_scope'),options:clearOptions.map(([value,label])=>({value,label}))}),
      h('button',{className:'ka-btn danger small',disabled:busy,onClick:clear},tr(clearScope==='all'?'records.center.clear_all_action':'records.center.clear_selected'))),
    h('div',{className:'ka-record-stat-row left top'},
      stat(tr('ui.e8850440f247'),s.input_tokens!=null&&Number.isFinite(Number(s.input_tokens))?recordNumber(s.input_tokens):usageUnknown),
      stat(tr('ui.ded698ae1e7e'),s.output_tokens!=null&&Number.isFinite(Number(s.output_tokens))?recordNumber(s.output_tokens):usageUnknown)),
    h('div',{className:'ka-record-stat-row left bottom'},
      stat(tr('ui.987b1086b2c4'),(s.cache_usage_reported_turns||0)>0?recordNumber(s.cached_tokens):usageUnknown),
      stat(tr('records.center.cache_share'),s.cache_read_token_share==null?(emptyUsage?'0%':'—'):pct(s.cache_read_token_share),tr('records.center.cache_note'))),
    h('div',{className:'ka-record-stat-row right top'},
      stat(tr('records.center.turns'),knownNumber(s.turns??recordSummary.turns)),stat(tr('records.center.routes'),knownNumber(recordSummary.routing))),
    h('div',{className:'ka-record-stat-row right bottom'},
      stat(tr('records.center.runtime_events'),knownNumber(recordSummary.runtime)),stat(tr('records.center.protected'),knownNumber(recordSummary.protected_runs))))

  const userFacingSelection=selected=>{
    const raw=String(selected||'')
    const match=/^(?:kiro-byo-type|byo):([a-z0-9_-]+):([a-z0-9_-]+)$/.exec(raw)
    return match?(match[2]==='auto'?`${catalogPackName(modeCatalog,match[1])} · ${match[1]==='dyna'?'Flash':'Multi'}`:`${catalogPackName(modeCatalog,match[1])} · ${catalogPolicyName(modeCatalog,match[1],match[2])}`):raw||'—'
  }

  const runtime=()=>{
    const scopes=[
      {id:'execution',label:tr('execution.scope_execution')},
      {id:'session',label:tr('execution.scope_session')},
      {id:'event',label:tr('execution.scope_event')},
    ]
    const scopeOf=g=>g.group_type==='run'||g.group_type==='turn'?'execution':g.group_type
    const groups=runtimeGroups.filter(g=>scopeOf(g)===runtimeScope)
    return h(Panel,{className:'fill ka-execution-panel'},
      h('div',{className:'ka-execution-filters',role:'group','aria-label':tr('execution.scope_label')},
        scopes.map(scope=>h('button',{key:scope.id,type:'button',className:'ka-execution-filter','aria-pressed':scope.id===runtimeScope,
          onClick:()=>setRuntimeScope(scope.id)},scope.label))),
      groups.length?h('ul',{className:'ka-execution-list'},groups.map(group=>{
        const turn=turns.find(row=>group.group_type==='run'?row.run_id===group.group_id:group.group_type==='turn'&&row.turn_id===group.group_id)
        const outcome=turn?.outcome
        const types=group.event_types||{}
        const attention=['turn.failed','provider.round.failed','model.route.failed','run.recovery.rejected'].some(key=>Number(types[key]||0)>0)
        const outcomeLabel=outcome?outcomeZh(outcome):attention?tr('execution.error_event'):''
        const model=turn?.served_model?[turnProvider(turn),turnName(turn)].filter(Boolean).join(' / '):''
        return h('li',{key:group.group_type+':'+group.group_id},
          h('button',{type:'button',className:'ka-execution-item',onClick:event=>openGroup(group,event.currentTarget)},
            h('span',{className:'ka-execution-icon'},h(NavIcon,{name:group.group_type==='event'?'settings':'records'})),
            h('span',{className:'ka-execution-item-main'},
              h('strong',null,runtimeLabel(group)),
              model?h('span',{className:'ka-muted',title:model},model):null),
            h('span',{className:'ka-execution-item-time'},recordDate(group.last_at),
              h('small',null,tr('ux.runtime.event_count',{v0:group.count}))),
            outcomeLabel?h('span',{className:`ka-chip ${outcome?toneForStatus(outcome):'warn'}`},outcomeLabel):null,
            h('span',{className:'ka-execution-action'},tr('ux.runtime.inspect'),h('i',{'aria-hidden':true}))))
      })):h('div',{className:'ka-record-empty'},tr(loading?'records.center.loading':'records.center.no_events')),
      runtimeGroups.length>=100?h('div',{className:'ka-note'},tr('records.center.group_limit')):null,
      runtimeScope==='execution'?h(VideoJobRecords):null)
  }
  const requests=()=>h(Panel,{className:'fill ka-requests-panel'},
    h('div',{className:'ka-request-filters'},
      h('input',{className:'ka-input',type:'search',value:requestQuery,onChange:e=>setRequestQuery(e.target.value),placeholder:tr('records.form.search'),'aria-label':tr('records.form.search')}),
      h(KSelect,{value:requestSource,onChange:setRequestSource,ariaLabel:tr('records.source.filter'),options:[{value:'all',label:tr('records.source.all')},...filterGroups.map(value=>({value,label:`${tr(`records.group.${value}`)} (${groupCounts[value]||0})`}))]}),
      h(KSelect,{value:requestForm,onChange:setRequestForm,ariaLabel:tr('records.form.filter'),options:formOptions})),
    visibleTurns.length?h('div',{className:'ka-table-wrap'},h('table',{className:'ka-table ka-request-table'},
      h('colgroup',null,...['time','model','form','source','outcome','latency','usage'].map(k=>h('col',{key:k,className:`req-${k}`}))),
      h('thead',null,h('tr',null,...[`${tr('ui.79cc871ca992')} / ${tr('ui.76b9880829e0')}`,tr('ui.800bc641b018'),tr('records.form.title'),tr('ui.c63f79e6361e'),tr('ui.0a2c91cec6c8'),tr('records.metric.latency'),tr('ux.detail.usage')].map(x=>h('th',{key:x,scope:'col'},x)))),
      h('tbody',null,...visibleTurns.map((t,i)=>h('tr',{key:t.turn_id||i,className:'ka-record-table-row',onClick:()=>openDetail(t)},
        h('td',null,h('button',{type:'button',className:'ka-request-time',title:recordDate(t.started_at||((Number(t.timestamp||0))-(Number(t.total_ms||0)/1000))),onClick:e=>{e.stopPropagation();openDetail(t)}},recordWhen(t.started_at||((Number(t.timestamp||0))-(Number(t.total_ms||0)/1000)))),h('small',{className:'ka-muted',title:recordDate(t.completed_at||t.timestamp)},recordWhen(t.completed_at||t.timestamp))),
        h('td',null,h('strong',{title:t.served_model||'—'},turnName(t)),h('small',{className:'ka-muted'},providerLabel(t))),
        h('td',{className:'ka-request-form',title:requestFormIdentity(t).kind==='form'?formEvidence(t):undefined},h('strong',null,formName(requestFormIdentity(t))),requestFormIdentity(t).kind==='form'?h('small',{className:'ka-muted'},catalogPackName(modeCatalog,requestFormIdentity(t).pack)):null),
        h('td',{title:basisLabel(t),'aria-label':sourceLabel(t)},(()=>{const label=sourceLabel(t),separator=label.indexOf(' · ');return separator<0?h('strong',null,label):h(Fragment,null,h('strong',null,label.slice(0,separator)),h('small',{className:'ka-record-source-purpose'},label.slice(separator+3)))})()),
        h('td',{className:'ka-request-outcome',title:outcomeZh(t.outcome)},h('span',{className:statusColor(t.outcome)},outcomeZh(t.outcome))),
        h('td',{className:'ka-request-metric-cell'},h('div',{className:'ka-request-metrics ka-request-latency'},
          h('div',null,h('b',null,ms(t.total_ms)),h('span',{className:'ka-muted'},tr('records.metric.total'))),
          h('div',null,h('b',{title:tr('ui.29e30496a650')},t.first_visible_basis==='acp_reply_enqueued'?ms(t.first_visible_ms):'—'),h('span',{className:'ka-muted',title:tr('ui.29e30496a650')},tr('records.metric.first'))))),
        h('td',{className:'ka-request-metric-cell'},h('div',{className:'ka-request-metrics ka-request-usage'},
          ...[[tr('ui.e8850440f247'),reportedNumber(t,'input_tokens')],[tr('ui.ded698ae1e7e'),reportedNumber(t,'output_tokens')]].map(([label,value])=>h('div',{key:label},h('b',null,value),h('span',{className:'ka-muted'},label)))))
      )))
    )):h('div',{className:'ka-record-empty'},tr('ui.37b58f32f4bd'))
  )

  const routing=()=>h(Panel,{className:'fill'},
    routeEvents.length?h('div',{className:'ka-scroll ka-record-routing'},...routeEvents.map((e,i)=>{
      const d=e.data||{}, sig=d.signals||{}, candidates=Array.isArray(d.candidates)?d.candidates:[]
      const form=catalogPolicyName(modeCatalog,d.pack,d.policy,d.policy_label)
      const audit=d.form_decision||{}, status=audit.status||(d.selection_source==='ai_form_decision'?'ai':'')
      const method=['local','ai','fallback','skipped'].includes(status)?tr(`task_decision.record_${status}`):'—'
      const reasonKey=audit.reason?`task_decision.reason_${audit.reason}`:'', reason=reasonKey?tr(reasonKey):''
      const reasonText=['fallback','skipped'].includes(status)&&audit.reason?(reason===reasonKey?String(audit.reason):reason):''
      const judge=audit.judge_model&&audit.attempted!==false?resolveModel(audit.judge_provider,audit.judge_model):audit.configured_model?String(audit.configured_model):'—'
      const cost=Number.isFinite(audit.elapsed_ms)?`${ms(audit.elapsed_ms)}${Number.isFinite(audit.input_tokens)&&Number.isFinite(audit.output_tokens)?` · ${recordNumber(audit.input_tokens+audit.output_tokens)} Token`:''}`:'—'
      const facts=[[tr('records.center.type'),form],
        [tr('ux.detail.chosen_model'),resolveModel(d.provider_id,d.resolved_model,d.resolved_model_name)],
        [tr('records.center.provider'),resolveProvider(d.provider_id,d.provider_name)],
        [tr('task_decision.method'),reasonText?`${method} · ${reasonText}`:method],
        [tr(audit.configured_model&&(!audit.judge_model||audit.attempted===false)?'task_decision.configured_model':'task_decision.model'),judge],
        [tr('task_decision.cost'),cost]]
      const percent=value=>typeof value==='number' &&Number.isFinite(value)&&value>=0&&value<=1?`${Math.round(value*100)}%`:'—'
      const plan=routeReasoningPlan(d)
      const thinking=plan.thinking==='on'?tr('ui.b4217093bce3'):plan.thinking==='off'?tr('ui.a3332f1c9467'):plan.thinking==='default'?tr('records.route.default'):tr('records.route.unrecorded')
      const effort=plan.effort==='default'?tr('records.route.default'):plan.effort||tr('records.route.unrecorded')
      const signalRows=[[tr("ui.8a53ded169c6"),percent(sig.complexity)],[tr("ui.cc9c5d304794"),percent(sig.breadth)],[tr("ui.969642d75a78"),percent(sig.parallelizability)],[tr('records.route.planned_thinking'),thinking],[tr('records.route.planned_effort'),effort]]
      return h('article',{className:'ka-card ka-route-card',key:`${e.timestamp}-${i}`},
        h('div',{className:'ka-between'},h('b',{title:d.timestamp_basis==='turn_completion_only'?tr('records.route_time_unknown'):recordDate(audit.route_selected_at||audit.completed_at||e.timestamp)},d.timestamp_basis==='turn_completion_only'?'—':recordWhen(audit.route_selected_at||audit.completed_at||e.timestamp)),h('span',{className:'ka-muted'},d.pack?`${catalogPackName(modeCatalog,d.pack)} · ${form}`:'')),
        h('div',{className:'ka-route-grid'},...facts.map(([k,v])=>h('div',{className:'ka-route-fact',key:k},h('div',{className:'k'},k),h('div',{className:'v'},v)))),
        h('div',{className:'ka-route-signals'},...signalRows.map(([k,value])=>h('div',{className:'ka-route-signal',key:k},h('span',null,k),h('b',null,value)))),
        candidates.length?h('div',{className:'ka-route-candidates'},...candidates.slice(0,8).map((c,j)=>{const selected=String(c.provider_id||'')===String(d.provider_id||'')&&String(c.model||'')===String(d.resolved_model||'');return h('div',{className:`ka-route-candidate ${selected?'selected':''}`,key:j},h('span',null,resolveModel(c.provider_id,c.model,c.name)),h('span',null,resolveProvider(c.provider_id,c.provider_name)),h('span',null,selected?tr("ui.743aaf951e5d"):tr("ui.0461e4db1948")))})):null,
        h('details',{className:'ka-raw-event'},h('summary',null,tr("ui.7d21073549b4")),h('pre',{tabIndex:0,'aria-label':tr('ui.7d21073549b4')},JSON.stringify(d,null,2)))
      )
    })):h('div',{className:'ka-record-empty'},loading?tr('records.center.loading'):trace?.status?.mode==='off'?tr('records.trace_disabled'):tr("ui.64637cec9988"))
  )

  const recovery=()=>h(Panel,{className:'fill'},
    recoveredRuns.length?h('div',{className:'ka-record-work-list'},...recoveredRuns.map(r=>{
      const turn=turns.find(t=>String(t.run_id||'')===String(r.run_id||''))
      return h('article',{className:'ka-card ka-record-card',key:r.run_id},
        h('div',{className:'ka-record-card-head'},
          h('div',null,h('strong',null,tr('ux.recovery.entry_title')),
            h('div',{className:'ka-muted'},statusZh(r.status))),
          h('span',{className:statusColor(r.recovery_state)||'ka-muted'},statusZh(r.recovery_state))),
        h('div',{className:'ka-record-meta'},
          h('span',null,tr('ui.40354a74c249',{v0:(r.retry_count||0)})),
          h('span',null,tr('ui.b7ffa0686c65',{v0:(r.resume_count||0)})),
          h('span',null,tr('ui.be6a9c3bbfc0',{v0:(r.replan_count||0)}))),
        turn?h('button',{type:'button',className:'ka-btn small',style:{marginTop:9},onClick:()=>openDetail(turn)},tr('ux.recovery.view_request')):null,
        h('details',{className:'ka-record-disclosure'},h('summary',null,tr('ux.detail.technical')),
          h('div',{className:'ka-record-detail-grid'},
            h('div',{className:'k'},'Run ID'),h('div',{className:'v'},r.run_id),
            h('div',{className:'k'},tr('ux.detail.chosen_model')),h('div',{className:'v'},resolveModel(r.metadata?.provider_id,r.metadata?.model_id)))))
    })):h('div',{className:'ka-record-work-message'},
      h('strong',null,tr('ux.recovery.no_entries')),
      h('div',null,tr('ux.recovery.no_entries_detail')))
  )
  const workview=()=>h(Panel,{className:'fill'},
    h('div',{className:'ka-record-work-summary'},
      h('div',{className:'ka-record-work-stat'},h('span',{className:'k'},tr('ux.work.linked')),h('span',{className:'v'},linkedWork.length)),
      h('div',{className:'ka-record-work-stat'},h('span',{className:'k'},tr('ux.work.check')),h('span',{className:'v'},manualVerification)),
      h('div',{className:'ka-record-work-stat'},h('span',{className:'k'},tr('ux.work.diagnostics')),h('span',{className:'v'},executionDiagnostics))),
    attentionTotal>0?h('div',{className:'ka-record-work-message'},
      h('strong',null,tr('ux.work.attention')),
      tr('ux.work.attention_note'),
      attentionTotal>attentionItems.length?h('small',null,tr('work.attention.more',{v0:attentionTotal-attentionItems.length})):null):null,
    linkedWork.length?h('div',{className:'ka-record-work-list'},...linkedWork.map(task=>h('article',{className:'ka-card ka-record-card',key:task.taskId},
      h('div',{className:'ka-record-card-head'},
        h('div',null,h('strong',null,tr('ux.work.task_ref',{v0:shortId(task.taskId,16)})),
          h('div',{className:'ka-muted'},tr('ux.work.last_updated',{v0:recordWhen(task.lastUpdatedAt)}))),
        h('span',{className:task.requiresReview?'ka-warn':'ka-muted'},workSignal(task.executionSignal))),
      h('div',{className:'ka-record-meta'},
        h('span',null,tr('work.run_count',{v0:task.runCount||0})),
        h('span',null,tr('work.assignment_count',{v0:task.assignmentCount||0})),
        h('span',null,tr('work.session_count',{v0:task.sessionCount||0}))),
      h('details',{className:'ka-record-disclosure'},h('summary',null,tr('ux.work.execution_details')),
        ...task.runs.map(run=>h('div',{className:'ka-record-meta',key:run.runId,style:{padding:'8px 0',borderTop:'1px solid var(--ka-border-soft)',overflowWrap:'anywhere'}},
          h('span',null,`${tr('ux.work.execution')} ${shortId(run.runId,10)}`),
          h('span',null,workSignal(run.executionSignal)),
          h('span',null,run.modelId||'—'))))
    ))):h('div',{className:'ka-record-work-message'},
      h('strong',null,tr('ux.work.empty_title')),
      h('div',null,tr('ux.work.empty_explain')),
      h('small',null,tr('ux.work.scope_note'))),
    h('details',{className:'ka-record-disclosure'},
      h('summary',null,tr('ux.work.technical')),
      h('div',{className:'ka-note ka-record-scope'},tr('work.attention.note')),
      h('div',{className:'ka-note ka-record-scope'},tr('work.scope',{v0:work?.summary?.linkedTasksInWindow??0,v1:work?.summary?.linkedRunsInWindow??0}),work?.summary?.windowSaturated?' '+tr('work.retention'):''),
      ...attentionItems.map(item=>h('div',{className:'ka-record-meta',key:'attention:'+item.kind+':'+(item.taskId||item.sessionId)},
        h('span',null,item.taskId||shortId(item.sessionId,12)),h('span',null,workSignal(item.executionSignal)))),
      h('div',{className:'ka-note ka-record-scope'},tr('work.unlinked_heading',{v0:work?.summary?.unlinkedCrewRunsInWindow??0})),
      unlinkedCrewRuns.length?h('div',{className:'ka-record-work-list'},...unlinkedCrewRuns.map(run=>
        h('div',{key:run.runId,className:'ka-record-meta'},
          h('span',null,shortId(run.runId,12)),h('span',null,workSignal(run.executionSignal)),
          h('span',null,run.modelId||'—')))):h('div',{className:'ka-muted'},tr('work.unlinked_empty')))
  )
  const body=tab==='routing'?routing():tab==='runtime'?runtime():tab==='recovery'?recovery():tab==='work'?workview():requests()
  const selectedRoute=detailTrace.find(e=>e.event==='model.route.selected')?.data||{}
  const failureEvent=[...detailTrace].reverse().find(e=>/failed|error/i.test(String(e.event||''))&&(e.data?.message||e.data?.error||e.data?.reason))
  const failureReason=String(failureEvent?.data?.message||failureEvent?.data?.reason||failureEvent?.data?.error||'').trim()
  const cancelledEvent=detailTrace.find(e=>e.event==='control.cancel.requested')
  const cancelOrigin=String(selectedTurn?.cancel_source||cancelledEvent?.data?.source||'')
  const reasoningDetails=requestReasoningDetails(selectedTurn)
  const reasoningValue=value=>({on:tr('ui.b4217093bce3'),off:tr('ui.a3332f1c9467'),auto:tr('records.reasoning.auto'),
    default:tr('records.reasoning.default'),inactive:tr('records.reasoning.inactive'),mixed:tr('records.reasoning.mixed'),
    manual:tr('records.reasoning.manual'),background:tr('records.reasoning.background'),xhigh:'Extra High'}[value]||value||tr('records.route.unrecorded'))
  const reasoningValues=values=>values.length?values.map(reasoningValue).join(' / '):tr('records.route.unrecorded')
  const requestedEffort=reasoningDetails.effortMode?reasoningValue(reasoningDetails.effortMode)+(reasoningDetails.effortLevel?` (${reasoningValue(reasoningDetails.effortLevel)})`:''):tr('records.route.unrecorded')
  const drawer=selectedTurn?h('div',{className:'ka-record-drawer-backdrop',onMouseDown:e=>{if(e.target===e.currentTarget)closeDetail()}},
    h('aside',{className:'ka-record-drawer',role:'dialog','aria-modal':true,'aria-label':tr('ux.detail.title')},
      h('div',{className:'ka-record-drawer-head'},
        h('div',null,h('h2',null,tr('ux.detail.title')),
          h('div',{className:'ka-muted'},`${recordWhen(selectedTurn.started_at||((Number(selectedTurn.timestamp||0))-(Number(selectedTurn.total_ms||0)/1000)))} → ${recordWhen(selectedTurn.completed_at||selectedTurn.timestamp)}`)),
        h('button',{className:'ka-btn small',onClick:closeDetail},tr('records.center.close'))),
      h('div',{className:'ka-record-drawer-hero'},
        h('strong',null,selectedTurn.served_model?turnName(selectedTurn):tr('ux.detail.model_unknown')),
        h('div',{className:'meta'},
          h('span',{className:statusColor(selectedTurn.outcome)},outcomeZh(selectedTurn.outcome)),
          ' · ',ms(selectedTurn.total_ms),' · ',providerLabel(selectedTurn))),
      selectedTurn.outcome!=='success'&&failureReason?h('div',{className:'ka-record-failure'},
        h('strong',null,tr('ux.detail.error')),h('div',null,failureReason)):null,
      h('div',{className:'ka-record-drawer-section'},h('h3',null,tr('ux.detail.overview')),
        h('div',{className:'ka-record-detail-grid'},
          h('div',{className:'k'},tr('records.form.title')),
          h('div',{className:'v'},formLabel(selectedTurn)),
          h('div',{className:'k'},tr('records.form.evidence')),h('div',{className:'v'},formEvidence(selectedTurn)),
          h('div',{className:'k'},tr('ux.detail.source')),
          h('div',{className:'v'},sourceLabel(selectedTurn)),
          h('div',{className:'k'},tr('records.source.evidence')),h('div',{className:'v'},basisLabel(selectedTurn)),
          h('div',{className:'k'},tr('records.source.selection')),h('div',{className:'v'},selectionSourceZh(selectedTurn.selection_source)),
          selectedTurn.request_parent_session_id?h('div',{className:'k'},tr('records.source.parent')):null,
          selectedTurn.request_parent_session_id?h('div',{className:'v'},selectedTurn.request_parent_session_id):null,
          h('div',{className:'k'},tr('records.reasoning.thinking')),h('div',{className:'v'},`${reasoningValues(reasoningDetails.preferences)} → ${reasoningValues(reasoningDetails.actualThinking)}`),
          h('div',{className:'k'},tr('records.reasoning.effort')),h('div',{className:'v'},`${requestedEffort} → ${reasoningValues(reasoningDetails.actualEffort)}`),
          h('div',{className:'k'},tr('ux.detail.first_reply')),
          h('div',{className:'v'},selectedTurn.first_visible_basis==='acp_reply_enqueued'?ms(selectedTurn.first_visible_ms):'—'))),
      h('div',{className:'ka-record-drawer-section'},h('h3',null,tr('ux.detail.usage')),
        selectedTurn.outcome==='cancelled'&&(Number(selectedTurn.input_tokens)===0||Number(selectedTurn.output_tokens)===0)?h('div',{className:'ka-note'},tr('records.usage_cancelled_unknown')):null,
        h('div',{className:'ka-record-detail-grid'},
          h('div',{className:'k'},tr('records.usage_turn_input')),h('div',{className:'v'},reportedNumber(selectedTurn,'input_tokens')),
          h('div',{className:'k'},tr('records.usage_direct_input')),h('div',{className:'v'},directUsageDisplay(selectedTurn).direct),
          h('div',{className:'k'},tr('records.usage_direct_peak')),h('div',{className:'v'},directUsageDisplay(selectedTurn).peak),
          h('div',{className:'k'},tr('records.usage_direct_coverage')),h('div',{className:'v'},directUsageDisplay(selectedTurn).coverage),
          h('div',{className:'k'},tr('records.usage_child_input')),h('div',{className:'v'},directUsageDisplay(selectedTurn).child),
          h('div',{className:'k'},tr('ui.ded698ae1e7e')),h('div',{className:'v'},reportedNumber(selectedTurn,'output_tokens')),
          h('div',{className:'k'},tr('ui.c9d3b085e2f4')),h('div',{className:'v'},reportedNumber(selectedTurn,'reasoning_tokens','reasoning_usage_reported')),
          h('div',{className:'k'},tr('ui.987b1086b2c4')),h('div',{className:'v'},reportedNumber(selectedTurn,'cached_tokens','cache_usage_reported')),
          h('div',{className:'k'},tr('records.center.cache_share')),h('div',{className:'v'},Number(selectedTurn.cache_observed_input_tokens)>0?pct(selectedTurn.cache_observed_read_tokens/selectedTurn.cache_observed_input_tokens):'—'),
          h('div',{className:'k'},tr('context.cache_coverage')),h('div',{className:'v'},selectedTurn.cache_observed_input_tokens!=null?`${recordNumber(selectedTurn.cache_observed_input_tokens)} / ${recordNumber(selectedTurn.input_tokens)}`:'—'))),
      h('details',{className:'ka-record-disclosure'},h('summary',null,tr('ux.detail.model_details')),
        h('div',{className:'ka-record-detail-grid'},
          h('div',{className:'k'},tr('ux.detail.requested_model')),h('div',{className:'v'},userFacingSelection(selectedTurn.selection_requested)),
          h('div',{className:'k'},tr('adaptive.wire_id')),h('div',{className:'v'},selectedTurn.served_model||'—'),
          selectedTurn.served_model_name&&selectedTurn.served_model_name!==turnName(selectedTurn)?h('div',{className:'k'},tr('records.model_name_at_execution')):null,
          selectedTurn.served_model_name&&selectedTurn.served_model_name!==turnName(selectedTurn)?h('div',{className:'v'},selectedTurn.served_model_name):null,
          h('div',{className:'k'},tr('ux.detail.retry')),h('div',{className:'v'},`${selectedTurn.transport_retries||0} / ${selectedTurn.fallbacks||0}`),
          ...(selectedTurn.outcome==='cancelled'?[h('div',{className:'k',key:'ck'},tr('records.cancel_origin')),
            h('div',{className:'v',key:'cv'},cancelOrigin?(cancelOrigin==='client_session_cancel'?tr('records.cancel_origin_client_detail'):cancelOrigin==='client_session_close'?tr('records.cancel_origin_close_detail'):tr('records.cancel_origin_other',{v0:cancelOrigin})):tr('records.cancel_origin_unrecorded'))]:[])),
        h('div',{className:'ka-note'},reasoningDetails.recorded?tr('records.reasoning.basis'):tr('records.reasoning.legacy')),
        reasoningDetails.omitted?h('div',{className:'ka-note'},tr('records.reasoning.omitted',{v0:reasoningDetails.omitted})):null,
        reasoningDetails.calls.length?h('details',{className:'ka-record-disclosure'},
          h('summary',null,tr('records.reasoning.calls',{v0:reasoningDetails.count})),
          ...reasoningDetails.calls.map((row,i)=>h('div',{className:'ka-record-detail-grid',key:i},
            h('div',{className:'k'},`#${row.index||i+1} · ${row.role} / ${row.stage}`),
            h('div',{className:'v'},`${row.provider_id}/${row.model_id} · ${reasoningValue(row.thinking_preference)} → ${reasoningValue(row.thinking)} · ${reasoningValue(row.effort)}`)))):null,
        selectedTurn.route_diagnostics&&selectedTurn.mode_type!=='concrete'?h('details' ,{className:'ka-record-disclosure'},
          h('summary',null,tr('ux.detail.route_details')),
          h(RouteDiagnosticDetails,{diagnostic:selectedTurn.route_diagnostics,tr,resolveModel}),
          h('details',{className:'ka-raw-event'},h('summary',null,tr('ux.detail.raw_json')),
            h('pre',null,JSON.stringify(selectedTurn.route_diagnostics,null,2)))):null,
        selectedRoute&&Object.keys(selectedRoute).length?h('div',{className:'ka-record-detail-grid'},
          h('div',{className:'k'},tr('ux.detail.chosen_model')),
          h('div',{className:'v'},resolveModel(selectedRoute.provider_id,selectedRoute.resolved_model,selectedRoute.resolved_model_name))):null),
      h('details',{className:'ka-record-disclosure'},h('summary',null,tr('ux.detail.technical')),
        h('div',{className:'ka-record-detail-grid'},
          h('div',{className:'k'},tr('records.center.session')),h('div',{className:'v'},selectedTurn.session_id||'—'),
          h('div',{className:'k'},`${tr('records.center.provider')} ID`),h('div',{className:'v'},selectedTurn.provider_id||'—'),
          h('div',{className:'k'},'Turn ID'),h('div',{className:'v'},selectedTurn.turn_id||'—'),
          h('div',{className:'k'},'Run ID'),h('div',{className:'v'},selectedTurn.run_id||'—')),
        h('details',{className:'ka-record-disclosure',onToggle:event=>setShowEventRows(event.currentTarget.open)},h('summary',null,tr('ux.detail.events',{v0:detailTrace.length})),
          !selectedTurn.turn_id&&!selectedTurn.run_id?h('div',{className:'ka-note'},tr('ui.51e14f31ab30')):
          detailBusy?h('div',{className:'ka-muted'},tr('ui.902c64c0cc7a')):
          detailError?h('div',{className:'ka-err'},detailError):
          detailTrace.length&&!showEventRows?null:detailTrace.length?h('div',{className:'ka-record-trace'},...detailTrace.map((e,i)=>
            h('div',{className:'ka-record-trace-row',key:`${e.timestamp}-${i}`},
              h('span',{className:'seq'},`#${i+1}`),
              h('span',{className:`event ${traceEventColor(e.event)}`},traceEventLabel(e.event)),
              h('span',{className:'time'},recordWhen(e.timestamp)),
              h('details',null,h('summary',null,tr('ux.detail.raw_json')),
                h('pre',null,JSON.stringify(e.data||{},null,2)))))):
          h('div',{className:'ka-muted'},tr('ui.cb8f458c10d5')))))
  ):null
  const groupEvents=selectedGroup?groupTrace(detailTrace,selectedGroup):[]
  const stages=stageTrace(groupEvents)
  const groupOutcome=traceOutcome(groupEvents)
  const stageTitle=kind=>tr({
    context:'execution.stage_context',routing:'execution.stage_routing',model:'execution.stage_model',
    tools:'execution.stage_tools',agents:'execution.stage_agents',review:'execution.stage_review',
    recovery:'execution.stage_recovery',result:'execution.stage_result',
  }[kind])
  const stageFact=entry=>{
    const facts=entry.data||{}
    const model=facts.served_model||facts.resolved_model||facts.chosen_model||facts.model||facts.review_model||facts.worker_model
    const provider=facts.provider_id||facts.chosen_provider||facts.review_provider||facts.worker_provider
    const name=typeof model==='string'&&model?[provider?resolveProvider(provider,facts.provider_name):'',resolveModel(provider,model,facts.served_model?facts.served_model_name:model===facts.resolved_model?facts.resolved_model_name:'')].filter(Boolean).join(' / '):''
    const elapsed=facts.total_ms??facts.upstream_elapsed_ms??facts.elapsed_ms
    if(entry.event==='context.compaction.committed'&&facts.estimate_kind==='transcript_only'){
      return tr('context.compaction_estimate',{v0:facts.before,v1:facts.after})
    }
    if(entry.event==='context.crew_delivery'&&facts.estimate_kind==='local_heuristic'){
      return tr('context.trace_estimate',{v0:facts.estimate_before,v1:facts.estimate_after,v2:facts.input_budget,v3:facts.omitted_messages,v4:facts.clipped_tool_results})
    }
    return [name,facts.tool,facts.status?statusZh(facts.status):'',elapsed?ms(elapsed):'',facts.error_kind||facts.error_type].filter(Boolean).join(' · ')
  }
  const stageEventTitle=entry=>{
    if(entry.event==='turn.completed'&&entry.data?.outcome)return outcomeZh(entry.data.outcome)
    if(entry.event==='context.crew_received')return tr('execution.context_received')
    if(entry.event==='context.crew_delivery')return tr('execution.context_delivered')
    if(entry.event==='context.budget.applied')return tr('execution.context_budget')
    if(entry.event==='context.compaction.committed')return tr('context.compaction_committed')
    if(entry.event==='tool.dispatch.blocked')return tr('execution.tool_blocked')
    if(entry.event.startsWith('model.execution.'))return tr('execution.stage_review')
    if(/^model\.background_(?:type|auto)\.routed$/.test(entry.event))return tr('ui.6a9a70d4f864')
    return traceEventLabel(entry.event)
  }
  const processRow=(entry,index)=>{
    const facts=stageFact(entry)
    const tone=entry.event==='turn.completed'?statusColor(entry.data?.outcome):traceEventColor(entry.event)
    return h('li',{key:index,className:'ka-execution-step'},
      h('span',null,h('strong',{className:tone},stageEventTitle(entry)),facts?h('small',null,facts):null),
      h('time',null,recordWhen(entry.timestamp)))
  }
  const groupDrawer=selectedGroup?h('div',{className:'ka-record-drawer-backdrop',onMouseDown:e=>{if(e.target===e.currentTarget)closeDetail()}},
    h('aside',{className:'ka-record-drawer ka-execution-drawer',role:'dialog','aria-modal':true,'aria-label':tr('ux.runtime.title'),tabIndex:-1,
      onKeyDown:e=>{if(e.key==='Escape'){e.stopPropagation();closeDetail()}else trapDialogTab(e,e.currentTarget)}},
      h('div',{className:'ka-record-drawer-head'},
        h('div',null,h('h2',null,tr('ux.runtime.title')),h('div',{className:'ka-muted'},runtimeLabel(selectedGroup))),
        h('button',{type:'button',ref:groupCloseButton,className:'ka-btn small',onClick:closeDetail},tr('records.center.close'))),
      h('div',{className:'ka-execution-summary'},
        h('div',null,h('strong',null,recordDate(selectedGroup.first_at)),h('small',null,tr('ux.runtime.event_count',{v0:selectedGroup.count}))),
        groupOutcome?h('span',{className:`ka-chip ${toneForStatus(groupOutcome)}`},outcomeZh(groupOutcome)):null),
      detailBusy?h('div',{className:'ka-record-empty',role:'status'},tr('records.center.loading')):
        detailError?h('div',{className:'ka-record-failure',role:'alert'},detailError):
        h('div',{className:'ka-execution-drawer-content'},
          groupEvents.length<selectedGroup.count?h('div',{className:'ka-note'},tr('execution.partial_trace',{v0:groupEvents.length,v1:selectedGroup.count})):null,
          stages.length?h('ol',{className:'ka-execution-timeline','aria-label':tr('ux.runtime.title')},
            stages.map(({kind,events:steps},index)=>h('li',{key:index,className:`ka-execution-stage ${kind}`},
              h('div',{className:'ka-execution-stage-head'},h('strong',null,stageTitle(kind)),h('time',null,recordWhen(steps[0].timestamp))),
              steps.length>1?h('details',{className:'ka-execution-more'},
                h('summary',{tabIndex:0},tr('execution.earlier_steps',{v0:steps.length-1})),
                h('ul',{className:'ka-execution-steps'},steps.slice(0,-1).map(processRow))):null,
              h('ul',{className:'ka-execution-steps'},processRow(steps.at(-1),steps.length-1))))
          ):h('div',{className:'ka-record-empty'},tr(groupEvents.length?'execution.technical_only':'records.center.no_events')),
          h('details',{className:'ka-record-disclosure',onToggle:event=>setShowEventRows(event.currentTarget.open)},
            h('summary',{tabIndex:0},tr('ux.detail.technical')),
            h('div',{className:'ka-record-detail-grid'},
              h('div',{className:'k'},tr('ux.detail.group_id')),h('div',{className:'v'},selectedGroup.group_id)),
            showEventRows&&groupEvents.length?h('div',{className:'ka-record-trace'},groupEvents.map((e,i)=>
              h('div',{className:'ka-record-trace-row',key:`${e.timestamp}-${i}`},
                h('span',{className:'seq'},`#${i+1}`),h('span',{className:`event ${traceEventColor(e.event)}`},e.event||'—'),
                h('span',{className:'time'},recordWhen(e.timestamp)),
                h('details',null,h('summary',{tabIndex:0},tr('ux.detail.raw_json')),h('pre',null,JSON.stringify(e.data||{},null,2)))))):null))
    )
  ):null
  return h('div',{className:'ka-page ka-record-page',style:{position:'relative'}},
    loading?h('div',{className:'ka-note',role:'status','aria-live':'polite'},tr('records.center.loading')):null,
    usage,
    clearFeedback?h('div',{className:`ka-record-clear-feedback ${clearFeedback.kind}`,role:clearFeedback.kind==='err'?'alert':'status','aria-live':'polite'},clearFeedback.message):null,
    h('section',{className:'ka-record-workspace'},
      h('div',{className:'ka-record-tabbar'},h(Tabs,{items:[{id:'requests',label:tr('records.center.requests')},{id:'routing',label:tr('records.center.routes')},{id:'runtime',label:tr('ux.runtime.title')},{id:'recovery',label:tr('ux.recovery.title')},{id:'work',label:tr('ux.work.title')}],value:tab,onChange:setTab}),
        tab==='requests'?h('span',{className:'ka-record-count ka-muted'},`${visibleTurns.length} / ${turns.length}`):null),
      h('div',{className:'ka-record-body'},body)),
    drawer,
    groupDrawer
  )
}

// Use the actual browser file control: Windows WebView must perform the
// chooser operation in response to a real user gesture. No unverified native API.
function PluginZipField({id,file,validation,disabled,onSelect}){
  const expected=id==='gaia'?'Gaia.zip':id==='tiga'?'Tiga.zip':'Dyna.zip'
  const max=id==='gaia'?8:1
  const invalid=validation&&validation!=='checking'
  const issue=validation==='name'?tr('plugin.zip_invalid_name',{v1:expected}):
    validation==='size'?tr('plugin.zip_invalid_size',{v1:max}):
    validation==='format'?tr('plugin.zip_invalid_format'):
    validation==='read'?tr('plugin.zip_invalid_read'):''
  return h('div',{className:'ka-plugin-zip-field',
    onDragOver:event=>{if(!disabled)event.preventDefault()},
    onDrop:event=>{if(disabled)return;event.preventDefault();onSelect(id,event.dataTransfer?.files?.[0]||null)}},
    h('label',{htmlFor:'ka-plugin-zip-'+id,className:'ka-plugin-zip-label'},tr('plugin.zip_choose')),
    h('input',{id:'ka-plugin-zip-'+id,type:'file',className:'ka-plugin-zip-native',
      accept:'.zip',disabled,'aria-label':tr('plugin.zip_choose')+' '+expected,
      onChange:event=>{
        const chosen=event.currentTarget.files?.[0]||null
        // Make re-selecting the same path emit change in Chromium/WebView.
        event.currentTarget.value=''
        if(chosen)onSelect(id,chosen)
      }}),
    file?h('div',{className:'ka-plugin-zip-selection'},
      h('span',{title:file.name},tr('plugin.zip_chosen',{v1:file.name})),
      h('button',{type:'button',className:'ka-btn small',disabled,
        onClick:()=>onSelect(id,null)},tr('plugin.zip_clear'))):null,
    validation==='checking'?h('div',{className:'ka-muted',role:'status'},tr('plugin.zip_checking')):null,
    invalid?h('div',{className:'ka-note err',role:'alert'},issue):null,
    h('div',{className:'ka-muted ka-plugin-zip-hint'},tr('plugin.zip_drop_hint'))
  )
}

// Gaia RSI belongs to BYO's optional research surface, not Crew's scheduler,
// Gateway, MCP manager, or approval UI. Request data ONLY while this panel is open.
// Gaia stays optional. Only the open Settings/RSI screen fetches stage details.
// Local research assessments do not confer Crew identity or SV/SSV authority.
function RsiWorkspace(){
  const [pipeline,setPipeline]=useState(null)
  const [pipelineError,setPipelineError]=useState('')
  const [candidateJSON,setCandidateJSON]=useState('')
  const [candidateWorking,setCandidateWorking]=useState(false)
  const [candidateMessage,setCandidateMessage]=useState('')
  const [ssvCandidate,setSsvCandidate]=useState('')
  const [ssvAction,setSsvAction]=useState('activate')
  const [ssvChallenge,setSsvChallenge]=useState('')
  const [ssvSignedJSON,setSsvSignedJSON]=useState('')
  const [ssvMessage,setSsvMessage]=useState('')
  const [snapshot,setSnapshot]=useState(null)
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const [selected,setSelected]=useState('V1')
  const [detail,setDetail]=useState(null)
  const [detailLoading,setDetailLoading]=useState(false)
  const [detailError,setDetailError]=useState('')
  const [researchOpen,setResearchOpen]=useState(false)
  const [research,setResearch]=useState(null)
  const [researchError,setResearchError]=useState('')
  const [busy,setBusy]=useState(false)
  const [actionMessage,setActionMessage]=useState('')
  const [refreshTick,setRefreshTick]=useState(0)
  const [form,setForm]=useState({hypothesis:'',metric:'',falsification:'',target_module:'RSI'})
  const [reviewId,setReviewId]=useState('')
  const [reviewDecision,setReviewDecision]=useState('needs_evidence')
  const [reviewNote,setReviewNote]=useState('')
  const serial=useRef(0)
  const detailSerial=useRef(0)
  const researchSerial=useRef(0)
  const refresh=useCallback(async()=>{
    const id=++serial.current
    setLoading(true);setError('')
    try{
      const result=await api('/rsi/insights')
      if(serial.current===id)setSnapshot(result)
    }catch(e){if(serial.current===id)setError(e.message||String(e))}
    finally{if(serial.current===id)setLoading(false)}
    if(serial.current===id)setRefreshTick(v=>v+1)
  },[])
  useEffect(()=>{refresh();return()=>{serial.current+=1;detailSerial.current+=1;researchSerial.current+=1}},[refresh])
  useEffect(()=>{
    if(!snapshot?.plugin?.enabled||selected==='V1'){setDetail(null);setDetailLoading(false);return}
    const id=++detailSerial.current
    setDetail(null);setDetailLoading(true);setDetailError('')
    api(`/rsi/workbench/${selected}`).then(value=>{
      if(detailSerial.current===id)setDetail(value)
    }).catch(e=>{if(detailSerial.current===id)setDetailError(e.message||String(e))})
      .finally(()=>{if(detailSerial.current===id)setDetailLoading(false)})
    return()=>{detailSerial.current+=1}
  },[snapshot?.plugin?.enabled,selected,refreshTick])
  useEffect(()=>{
    if(!snapshot?.plugin?.enabled){setPipeline(null);return}
    let cancelled=false
    setPipelineError('')
    // Four evidence views shared the same 500-turn JSONL scan. The bundled
    // read performs it once; separate SSV stays on its own authority boundary.
    Promise.all([api('/rsi/pipeline/dashboard'),api('/rsi/ssv')])
      .then(([view,ssv])=>{if(!cancelled)setPipeline({...view,ssv})})
      .catch(err=>{if(!cancelled)setPipelineError(err.message||String(err))})
    return()=>{cancelled=true}
  },[snapshot?.plugin?.enabled,refreshTick])
  const importRSICandidate=async()=>{
    if(candidateWorking)return
    setCandidateWorking(true);setCandidateMessage('')
    try{
      const parsed=JSON.parse(candidateJSON)
      await api('/rsi/candidates/import',{method:'POST',body:JSON.stringify(parsed)})
      setCandidateJSON('')
      setCandidateMessage(tr('rsi.pipeline.imported'))
      setRefreshTick(v=>v+1)
    }catch(err){setCandidateMessage(err.message||String(err))}
    finally{setCandidateWorking(false)}
  }
  const observeRSICandidate=async candidateId=>{
    if(candidateWorking)return
    setCandidateWorking(true);setCandidateMessage('')
    try{
      await api('/rsi/candidates/observe',{method:'POST',body:JSON.stringify({candidate_id:candidateId})})
      setCandidateMessage(tr('rsi.pipeline.completed'))
      setRefreshTick(v=>v+1)
    }catch(err){setCandidateMessage(err.message||String(err))}
    finally{setCandidateWorking(false)}
  }
  const requestSSVChallenge=async()=>{
    if(!ssvCandidate.trim())return
    setSsvMessage('')
    try{
      const query='?candidate_id='+encodeURIComponent(ssvCandidate.trim())+'&action='+encodeURIComponent(ssvAction)
      const result=await api('/rsi/ssv'+query)
      setSsvChallenge(JSON.stringify(result,null,2))
    }catch(err){setSsvMessage(err.message||String(err))}
  }
  const submitSSVSigned=async()=>{
    if(candidateWorking||!ssvSignedJSON.trim())return
    setCandidateWorking(true);setSsvMessage('')
    try{
      const envelope=JSON.parse(ssvSignedJSON)
      await api('/rsi/candidates/decision',{method:'POST',body:JSON.stringify(envelope)})
      setSsvSignedJSON('');setSsvChallenge('')
      setSsvMessage(tr('rsi.ssv.applied'))
      setRefreshTick(v=>v+1)
    }catch(err){setSsvMessage(err.message||String(err))}
    finally{setCandidateWorking(false)}
  }
  const reloadResearch=useCallback(async()=>{
    const id=++researchSerial.current
    setResearchError('')
    try{
      const value=await api('/rsi/workbench/RESEARCH')
      if(researchSerial.current===id)setResearch(value)
    }catch(e){if(researchSerial.current===id)setResearchError(e.message||String(e))}
  },[])
  useEffect(()=>{
    if(researchOpen&&snapshot?.plugin?.enabled)reloadResearch()
  },[researchOpen,snapshot?.plugin?.enabled,refreshTick,reloadResearch])
  const submitPlan=async e=>{
    e.preventDefault();if(busy)return
    setBusy(true);setActionMessage('')
    try{
      await api('/rsi/research/proposals',{method:'POST',body:JSON.stringify(form)})
      setForm({hypothesis:'',metric:'',falsification:'',target_module:'RSI'})
      setActionMessage(tr('rsi.human.saved'))
      setSnapshot(v=>v?.plugin?.enabled?{...v,stages:{...v.stages,RESEARCH:{...v.stages.RESEARCH,draft_count:(v.stages.RESEARCH?.draft_count||0)+1}}}:v)
      await reloadResearch()
    }catch(err){setActionMessage(err.message||String(err))}
    finally{setBusy(false)}
  }
  const submitAssessment=async e=>{
    e.preventDefault();if(busy||!reviewId)return
    setBusy(true);setActionMessage('')
    try{
      await api('/rsi/research/assessments',{method:'POST',body:JSON.stringify({proposal_id:reviewId,decision:reviewDecision,note:reviewNote})})
      setReviewNote('');setReviewId('')
      setActionMessage(tr('rsi.human.assessment_saved'))
      await reloadResearch()
    }catch(err){setActionMessage(err.message||String(err))}
    finally{setBusy(false)}
  }
  const stages=snapshot?.stages||{}
  const names={V1:'Telemetry',V2:'Adaptive',SV:'Verification',SSV:'Governance'}
  const descriptions={V1:tr('rsi.workspace.v1'),V2:tr('rsi.workspace.v2'),SV:tr('rsi.workspace.sv'),SSV:tr('rsi.workspace.ssv')}
  const summaries={
    V1:stages.V1?.observations==null?'—':`${stages.V1.observations} ${tr('rsi.workspace.observations')}`,
    V2:tr('rsi.workspace.core_projection'),
    SV:stages.SV?.paired_cases==null?'—':`${stages.SV.paired_cases} ${tr('rsi.workspace.pairs')}`,
    SSV:stages.SSV?.pending_live==null?'—':`${stages.SSV.pending_live} ${tr('rsi.workspace.pending')}`
  }
  const statusName=status=>({available:tr('rsi.workspace.available'),unavailable:tr('rsi.workspace.unavailable'),
    dependencies_unavailable:tr('rsi.workspace.unavailable'),core_readonly_projection_not_attested:tr('rsi.workspace.unverified'),
    not_connected:tr('rsi.workspace.not_connected'),core_trace_unattested:tr('rsi.workspace.trace_unattested'),
    no_retained_events:tr('rsi.workspace.trace_empty'),no_relevant_events:tr('rsi.workspace.trace_empty'),
    tracing_disabled:tr('rsi.workspace.trace_disabled'),source_unavailable:tr('rsi.workspace.unavailable')})[status]||tr('rsi.workspace.unverified')
  const stage=stages[selected]||{}
  const metric=(label,value)=>h('div',{className:'ka-between ka-rsi-metric'},
    h('span',{className:'ka-muted'},label),h('strong',null,value===undefined||value===null?'—':String(value)))
  const rate=(label,value)=>h('div',{className:'ka-rsi-rate'},
    h('div',{className:'ka-between'},h('span',null,label),h('strong',null,typeof value==='number'?`${Math.round(value*100)}%`:'—')),
    h('div',{className:'ka-rsi-meter'},h('div',{style:{width:`${typeof value==='number'?Math.max(0,Math.min(100,value*100)):0}%`}})))
  const empty=()=>h('div',{className:'ka-muted ka-rsi-empty'},tr('rsi.human.no_data'))
  const date=value=>typeof value==='number'&&value>0?dateLabel(value):'—'
  return h('div',{className:'ka-col ka-rsi-workspace'},
    h('div',{className:'ka-card'},
      h('div',{className:'ka-between'},h('div',null,h('div',{className:'ka-card-title'},'Gaia × RSI'),
        h('div',{className:'ka-muted'},tr('rsi.human.subtitle'))),
        h('button',{className:'ka-btn small',type:'button',disabled:loading,onClick:refresh},tr('rsi.workspace.refresh'))),
      h('div',{className:'ka-note',style:{marginTop:'10px'}},tr('rsi.human.boundary'))),
    error?h('div',{className:'ka-note err',role:'alert'},error):null,
    loading&&!snapshot?h('div',{className:'ka-note'},tr('rsi.workspace.loading')):null,
    snapshot&&!snapshot.plugin?.enabled?h('div',{className:'ka-note warn'},tr('rsi.workspace.disabled')):null,
    snapshot?.plugin?.enabled?h('div',{className:'ka-col'},
      h('div',{className:'ka-card ka-rsi-pipeline'},
        h('div',{className:'ka-card-title'},tr('rsi.pipeline.title')),
        h('div',{className:'ka-note warn'},tr('rsi.pipeline.safety')),
        pipelineError?h('div',{className:'ka-note err',role:'alert'},pipelineError):null,
        !pipeline?h('div',{className:'ka-muted'},tr('rsi.human.loading_stage')):null,
        pipeline?h('div',{className:'ka-col'},
          h('div',{className:'ka-between'},
            h('strong',null,tr('rsi.pipeline.needs_you')),
            h('span',{className:'ka-muted'},tr('rsi.pipeline.observe'))),
          metric(tr('rsi.pipeline.evidence'),pipeline.overview?.data?.foreground_evidence),
          metric(tr('rsi.pipeline.background'),pipeline.overview?.data?.background_excluded),
          metric(tr('rsi.pipeline.snapshots'),pipeline.overview?.data?.strict_score_snapshots),
          metric(tr('rsi.ssv.frozen_snapshots'),pipeline.overview?.data?.frozen_route_snapshots),
          h('div',{className:'ka-card-title'},tr('rsi.pipeline.forms')),
          h('div',{className:'ka-rsi-stages'},...(pipeline.forms?.forms||[]).map(row=>
            h('div',{key:row.pack+row.form,className:'ka-rsi-stage'},
              h('strong',null,`${String(row.pack||'').toUpperCase()} · ${canonicalFormName(row.form)}`),
              h('span',{className:'ka-muted'},`${tr('rsi.pipeline.evidence')}: ${row.observed_turns}`),
              h('span',{className:'ka-muted'},row.installed?tr('rsi.pipeline.pack_ready'):tr('rsi.pipeline.pack_missing'))))),
          h('details',null,
            h('summary',null,tr('rsi.pipeline.profiles')),
            ...(pipeline.profiles?.profiles||[]).slice(0,30).map((row,i)=>h('div',{key:i,className:'ka-rsi-entry'},
              h('strong',null,`${row.provider_id} / ${row.model}`),
              h('div',{className:'ka-muted'},`${row.task_profile} · ${row.samples} ${tr('rsi.human.samples')} · ${tr('rsi.pipeline.not_quality')}`)))),
          h('details',null,
            h('summary',null,tr('rsi.pipeline.failures')),
            ...(pipeline.digest?.events||[]).map((row,i)=>h('div',{key:i,className:'ka-rsi-entry'},
              h('span',null,`${row.category} / ${row.kind} · ${row.count}`),
              h('small',{className:'ka-muted'},row.action==='investigate'?tr('rsi.pipeline.investigate'):tr('rsi.pipeline.observe'))))),
          h('div',{className:'ka-card-title'},tr('rsi.pipeline.candidates')),
          h('div',{className:'ka-muted'},tr('ux.rsi.intro')),
          h('details',{className:'ka-rsi-advanced'},
            h('summary',null,tr('ux.rsi.import_advanced')),
            h('p',null,tr('ux.rsi.json_explain')),
            h('label',null,tr('rsi.pipeline.json'),h('textarea',{rows:5,maxLength:3500,
              value:candidateJSON,onChange:e=>setCandidateJSON(e.target.value),
              placeholder:tr('ux.rsi.json_placeholder'),'aria-label':tr('rsi.pipeline.json')})),
            h('button',{type:'button',className:'ka-btn',disabled:candidateWorking||!candidateJSON.trim(),
              onClick:importRSICandidate},tr('rsi.pipeline.import'))),
          candidateMessage?h('div',{className:'ka-note',role:'status'},candidateMessage):null,
          !(pipeline.candidates?.candidates||[]).length?empty():
            (pipeline.candidates?.candidates||[]).map(row=>h('div',{key:row.candidate_id,className:'ka-rsi-entry'},
              h('div',{className:'ka-between'},h('strong',null,row.candidate_id),
                h('span',{className:'ka-muted'},row.status)),
              h('div',{className:'ka-muted'},row.reason||tr('ux.rsi.no_reason')),
              h('button',{type:'button',className:'ka-btn small',disabled:candidateWorking,
                onClick:()=>observeRSICandidate(row.candidate_id)},tr('rsi.pipeline.run')),
              row.report?h('div',{className:'ka-note'},tr('rsi.pipeline.only_sensitivity')):null,
              row.report?h('details',{className:'ka-rsi-advanced'},
                h('summary',null,tr('ux.rsi.report_advanced')),
                h('pre',{className:'ka-rsi-raw'},JSON.stringify(row.report,null,2))):null))
        ):null,
        h('details',{className:'ka-rsi-ssv'},
          h('summary',null,tr('rsi.ssv.title')),
          h('div',{className:'ka-note warn'},tr('rsi.ssv.boundary')),
          h('div',{className:'ka-muted'},`${tr('rsi.ssv.authority')}: ${pipeline?.ssv?.state||'locked'}`),
          ...(pipeline?.ssv?.active||[]).map(item=>h('div',{key:item.candidate_id,className:'ka-rsi-entry'},
             h('strong',null,item.candidate_id),h('span',{className:'ka-muted'},` · ${dateLabel(item.expires_at)}`))),
          h('label',null,tr('rsi.ssv.candidate'),h('input',{value:ssvCandidate,maxLength:80,
            onChange:e=>setSsvCandidate(e.target.value),placeholder:'candidate_id'})),
          h('label',null,tr('rsi.ssv.action'),h('select',{value:ssvAction,onChange:e=>setSsvAction(e.target.value)},
             h('option',{value:'activate'},tr('rsi.ssv.activate')),
             h('option',{value:'revoke'},tr('rsi.ssv.revoke')))),
          h('button',{type:'button',className:'ka-btn small',onClick:requestSSVChallenge,
            disabled:!ssvCandidate.trim()},tr('rsi.ssv.challenge')),
          ssvChallenge?h('textarea',{rows:7,readOnly:true,value:ssvChallenge,
            'aria-label':tr('rsi.ssv.challenge')}):null,
          h('label',null,tr('rsi.ssv.signed_response'),h('textarea',{rows:5,maxLength:8000,
            value:ssvSignedJSON,onChange:e=>setSsvSignedJSON(e.target.value)})),
          h('button',{type:'button',className:'ka-btn small',disabled:candidateWorking||!ssvSignedJSON.trim(),
            onClick:submitSSVSigned},tr('rsi.ssv.submit')),
          ssvMessage?h('div',{className:'ka-note',role:'status'},ssvMessage):null)),
      h('div',{className:'ka-rsi-stages'},...Object.keys(names).map(id=>h('button',{key:id,type:'button',className:`ka-rsi-stage ${selected===id?'on':''}`,
        'aria-pressed':selected===id,onClick:()=>setSelected(id)},
        h('strong',null,`${id} · ${names[id]}`),h('span',{className:'ka-muted'},descriptions[id]),
        h('span',{className:'ka-rsi-stage-foot'},summaries[id],h('small',null,statusName(stages[id]?.status)))))),
      h('div',{className:'ka-card'},
        h('div',{className:'ka-card-title'},`${selected} · ${names[selected]}`),
        h('div',{className:'ka-muted',style:{marginBottom:'9px'}},descriptions[selected]),
        metric(tr('rsi.workspace.evidence_status'),statusName(stage.status)),
        selected==='V1'?h('div',null,
          metric(tr('rsi.workspace.observations'),stage.observations),
          metric(tr('rsi.workspace.human_reviews'),Object.values(stage.human_reviews||{}).reduce((a,b)=>a+Number(b||0),0)),
          metric(tr('rsi.workspace.execution_receipts'),statusName(stages.CORE_EXECUTION?.status)),
          stages.CORE_EXECUTION?.status==='core_trace_unattested'?h('div',null,
            metric(tr('rsi.workspace.trace_events'),stages.CORE_EXECUTION.events),
            metric(tr('rsi.workspace.trace_tool_results'),stages.CORE_EXECUTION.event_types?.tool_result||0),
            metric(tr('rsi.workspace.trace_failures'),stages.CORE_EXECUTION.results?.failure||0),
            metric(tr('rsi.workspace.trace_denied'),stages.CORE_EXECUTION.results?.denied||0)):null):null,
        detailLoading?h('div',{className:'ka-muted'},tr('rsi.human.loading_stage')):null,
        detailError?h('div',{className:'ka-note err',role:'alert'},detailError):null,
        selected==='V2'&&detail?h('div',{className:'ka-col ka-rsi-detail'},
          h('div',{className:'ka-note'},tr('rsi.workspace.v2_note')),
          h('div',{className:'ka-card-title'},tr('rsi.human.learned_tiers')),
          detail.tiers?.length?detail.tiers.map((row,i)=>h('div',{className:'ka-rsi-entry',key:i},
            h('div',{className:'ka-between'},h('strong',null,`${row.provider_id} / ${row.model_id}`),h('strong',null,row.tier)),
            metric(tr('rsi.human.samples'),row.samples))):empty(),
          h('div',{className:'ka-card-title'},tr('rsi.human.strategy_history')),
          detail.audit?.length?detail.audit.slice().reverse().map((row,i)=>h('div',{key:i,className:'ka-rsi-history'},
            h('span',null,`${row.provider_id||'—'} / ${row.model_id||'—'}: ${row.from||'—'} → ${row.to||'—'}`),
            h('small',{className:'ka-muted'},date(row.timestamp)))):empty()):null,
        selected==='SV'&&detail?h('div',{className:'ka-col ka-rsi-detail'},
          h('div',{className:'ka-note warn'},tr('rsi.workspace.sv_note')),
          detail.suites?.length?detail.suites.map((suite,i)=>h('div',{key:i,className:'ka-rsi-entry'},
            h('div',{className:'ka-between'},h('strong',null,suite.suite_id),h('span',{className:'ka-muted'},`${suite.paired_cases||0} ${tr('rsi.workspace.pairs')}`)),
            h('div',{className:'ka-muted'},`${suite.baseline_strategy} → ${suite.candidate_strategy}`),
            rate(tr('rsi.human.baseline'),suite.baseline?.pass_rate),rate(tr('rsi.human.candidate'),suite.candidate?.pass_rate),
            metric(tr('rsi.human.candidate_only_pass'),suite.paired?.candidate_only_pass),
            metric(tr('rsi.human.baseline_only_pass'),suite.paired?.baseline_only_pass),
            h('div',{className:'ka-muted'},tr('rsi.human.exploratory')))):empty()):null,
        selected==='SSV'&&detail?h('div',{className:'ka-col ka-rsi-detail'},
          h('div',{className:'ka-note warn'},tr('rsi.workspace.ssv_note')),
          metric(tr('rsi.workspace.active'),detail.approved_roles?.length||0),
          metric(tr('rsi.workspace.pending'),detail.proposals?.filter(p=>p.status==='pending').length||0),
          detail.proposals?.length?detail.proposals.map((p,i)=>h('div',{key:i,className:'ka-rsi-entry'},
            h('div',{className:'ka-between'},h('strong',null,`${p.provider_id||'—'} / ${p.model_id||'—'}`),
              h('span',null,p.status||'—')),
            h('div',{className:'ka-muted'},`${tr('rsi.human.expires')}: ${date(p.expires_at)}`))):empty()):null,
        h('div',{className:'ka-muted',style:{marginTop:'9px'}},tr('rsi.workspace.source'),': ',stage.source||'—')),
      h('div',{className:'ka-card'},
        h('div',{className:'ka-between'},
          h('div',null,h('div',{className:'ka-card-title'},tr('rsi.human.research_lab')),
            h('div',{className:'ka-muted'},`${stages.RESEARCH?.draft_count??0} ${tr('rsi.human.plans')}`)),
          h('button',{type:'button',className:'ka-btn small',onClick:()=>setResearchOpen(v=>!v)},
            researchOpen?tr('rsi.human.collapse'):tr('rsi.human.open'))),
        h('div',{className:'ka-note',style:{marginTop:'8px'}},tr('rsi.human.research_boundary')),
        researchOpen?h('div',{className:'ka-col ka-rsi-detail',style:{marginTop:'12px'}},
          researchError?h('div',{className:'ka-note err',role:'alert'},researchError):null,
          actionMessage?h('div',{className:'ka-note',role:'status'},actionMessage):null,
          h('form',{className:'ka-rsi-manual-form',onSubmit:submitPlan},
            h('div',{className:'ka-card-title'},tr('rsi.human.new_plan')),
            h('label',null,tr('rsi.human.hypothesis'),h('textarea',{required:true,minLength:5,maxLength:400,rows:2,
              value:form.hypothesis,onChange:e=>setForm({...form,hypothesis:e.target.value})})),
            h('label',null,tr('rsi.human.metric'),h('textarea',{required:true,minLength:5,maxLength:400,rows:2,
              value:form.metric,onChange:e=>setForm({...form,metric:e.target.value})})),
            h('label',null,tr('rsi.human.falsification'),h('textarea',{required:true,minLength:5,maxLength:400,rows:2,
              value:form.falsification,onChange:e=>setForm({...form,falsification:e.target.value})})),
            h('label',null,tr('rsi.human.target'),h('select',{value:form.target_module,onChange:e=>setForm({...form,target_module:e.target.value})},
              ...['RSI','Core','Tiga','Dyna'].map(id=>h('option',{key:id,value:id},id)))),
            h('button',{type:'submit',className:'ka-btn',disabled:busy},tr('rsi.human.submit_plan'))),
          h('div',{className:'ka-card-title'},tr('rsi.human.plan_list')),
          research&&!research.human_plan_assessment_supported?h('div',{className:'ka-note warn'},tr('rsi.human.update_gaia')):null,
          research?research.drafts?.length?research.drafts.slice().reverse().map(plan=>h('div',{key:plan.id,className:'ka-rsi-entry'},
            h('div',{className:'ka-between'},h('strong',null,`${plan.target_module} · ${plan.id.slice(-9)}`),
              h('span',{className:'ka-muted'},plan.last_plan_assessment?.decision?tr(`rsi.human.${plan.last_plan_assessment.decision}`):tr('rsi.human.unreviewed'))),
            h('div',null,plan.hypothesis),
            h('div',{className:'ka-muted'},`${tr('rsi.human.metric')}: ${plan.metric}`),
            h('div',{className:'ka-muted'},`${tr('rsi.human.falsification')}: ${plan.falsification}`),
            plan.last_plan_assessment?h('div',{className:'ka-rsi-note'},
              h('small',null,`${tr('rsi.human.last_note')}: ${plan.last_plan_assessment.note}`)):null,
            research.human_plan_assessment_supported?h('button',{type:'button',className:'ka-btn small',onClick:()=>{setReviewId(plan.id);setReviewNote('')}},
              tr('rsi.human.review_plan')):null)):empty():h('div',{className:'ka-muted'},tr('rsi.human.loading_stage')),
          reviewId?h('form',{className:'ka-rsi-manual-form',onSubmit:submitAssessment},
            h('div',{className:'ka-card-title'},tr('rsi.human.review_plan')),
            h('div',{className:'ka-muted'},reviewId),
            h('label',null,tr('rsi.human.decision'),h('select',{value:reviewDecision,onChange:e=>setReviewDecision(e.target.value)},
              ...['needs_evidence','ready_for_evaluation','not_pursuing'].map(v=>h('option',{key:v,value:v},tr(`rsi.human.${v}`))))),
            h('label',null,tr('rsi.human.review_note'),h('textarea',{required:true,minLength:5,maxLength:400,rows:2,
              value:reviewNote,onChange:e=>setReviewNote(e.target.value)})),
            h('div',{className:'ka-row'},h('button',{type:'submit',className:'ka-btn',disabled:busy},tr('rsi.human.submit_assessment')),
              h('button',{type:'button',className:'ka-btn small',onClick:()=>setReviewId('')},tr('rsi.human.cancel')))):null
        ):null)
    ):null)
}

function SettingsPage({settings,status,audit,section,onSectionChange,onReload,onAuditReload,onPreferenceChange,preferenceBusy}){
  const value=settings?.reasoning_language||'auto'
  const uiValue=status?.ui_language?.value||'auto'
  const responseValue=status?.response_language?.value||'auto'
  const languageOptions=LOCALE_OPTIONS.map(([value,label])=>({value,label:value==='auto'?tr('settings.follow_system'):label}))
  const responseOptions=LOCALE_OPTIONS.map(([value,label])=>({value,label:value==='auto'?tr('settings.auto_user'):label}))
  // Preference writes update only their own field; a full /status refresh
  // would unnecessarily block a language selector behind provider probes.
  const options=(settings?.options||[]).map(x=>({value:x.value,label:x.value==='auto'?tr('settings.auto_user'):x.label}))
  const [conf,setConf]=useState(null)
  const [busy,setBusy]=useState(false)
  const [msg,setMsg]=useState('')
  const i=audit||status?.integration||{}
  const harness=i.harness||status?.harness||{}
  const harnessSelected=!!harness.kiro_byo_selected
  const mode=status?.mode||{}
  const hasRsi=!!status?.rsi?.enabled

  const [modePluginInfo,setModePluginInfo]=useState(null)
  const [modePluginFiles,setModePluginFiles]=useState({})
  const [modePluginBusy,setModePluginBusy]=useState('')
  const [modePluginMessage,setModePluginMessage]=useState('')
  const [zipValidation,setZipValidation]=useState({})
  const zipChoiceSeq=useRef({})
  const choosePluginZip=async(id,file)=>{
    const seq=(zipChoiceSeq.current[id]||0)+1
    zipChoiceSeq.current[id]=seq
    if(id==='gaia')setRsiFile(file)
    else setModePluginFiles(old=>({...old,[id]:file}))
    setZipValidation(old=>({...old,[id]:file?'checking':null}))
    if(!file)return
    const expected=id==='gaia'?'Gaia.zip':id==='tiga'?'Tiga.zip':'Dyna.zip'
    const issue=await inspectPluginZip(file,expected,id==='gaia'?8*1024*1024:1024*1024)
    if(zipChoiceSeq.current[id]!==seq)return
    setZipValidation(old=>({...old,[id]:issue}))
  }

  const loadModePlugins=useCallback(async()=>{
    try{setModePluginInfo(await api('/mode-plugins'))}
    catch(e){setModePluginMessage(e.message)}
  },[])
  const modePluginAction=async(id,action,enabled)=>{
    const file=modePluginFiles[id]
    if(action==='install'&&(!file||zipValidation[id]!==null)){setModePluginMessage(tr('plugin.select_zip'));return}
    const expectedFile=id==='tiga'?'Tiga.zip':'Dyna.zip'
    if(action==='install'&&file.name!==expectedFile){setModePluginMessage(tr('plugin.filename_required',{v1:expectedFile}));return}
    if(action==='uninstall'&&!confirm(tr('plugin.confirm_uninstall_mode',{v1:id.toUpperCase()})))return
    setModePluginBusy(id);setModePluginMessage('')
    try{
      const url=`/mode-plugins/${id}/${action==='toggle'?'enabled':action}`
      const opts=action==='install'
        ?{method:'POST',headers:{'Content-Type':'application/zip','X-BYO-Plugin-Filename':file.name},body:file}
        :action==='uninstall'?{method:'POST',body:'{}'}
        :{method:'PUT',body:JSON.stringify({enabled})}
      const result=await api(url,opts)
      setModePluginInfo(result)
      if(action==='install')choosePluginZip(id,null)
      await onReload()
      setModePluginMessage(tr('plugin.updated'))
    }catch(e){setModePluginMessage(e.message)}finally{setModePluginBusy('')}
  }

  const [rsiInfo,setRsiInfo]=useState(null)
  const [rsiFile,setRsiFile]=useState(null)
  const [rsiBusy,setRsiBusy]=useState(false)
  const [rsiMessage,setRsiMessage]=useState('')
  const loadRsi=useCallback(async()=>{
    try{setRsiInfo(await api('/rsi'));setRsiMessage('')}
    catch(e){setRsiMessage(e.message)}
  },[])
  const rsiAction=async(action,enabled)=>{
    if(action==='uninstall'&&!confirm(tr('plugin.confirm_uninstall_gaia')))return
    if(action==='install'&&(!rsiFile||zipValidation.gaia!==null)){setRsiMessage(tr('plugin.select_gaia'));return}
    if(action==='install'&&rsiFile.name!=='Gaia.zip'){setRsiMessage(tr('plugin.filename_required',{v1:'Gaia.zip'}));return}
    setRsiBusy(true);setRsiMessage('')
    try{
      const options=action==='install'
        ?{method:'POST',headers:{'Content-Type':'application/zip','X-BYO-Plugin-Filename':rsiFile.name},body:rsiFile}
        :action==='uninstall'
          ?{method:'POST',body:'{}'}
          :{method:'PUT',body:JSON.stringify({enabled})}
      const result=await api(action==='install'?'/rsi/install':action==='uninstall'?'/rsi/uninstall':'/rsi/enabled',options)
      setRsiInfo(result)
      if(action==='install')choosePluginZip('gaia',null)
      await onReload()
      if(action==='uninstall')setRsiFile(null)
      setRsiMessage(action==='install'?tr('plugin.gaia_installed'):tr('plugin.restart_notice'))
    }catch(e){setRsiMessage(e.message)}finally{setRsiBusy(false)}
  }


  const loadConf=useCallback(async()=>{
    try{setConf(await api('/acp-conformance'));setMsg('')}catch(e){setMsg(e.message)}
  },[])

  useEffect(()=>{
    if(section==='crew')onAuditReload?.().catch(()=>{})
    if(section==='compat')loadConf()
    if(section==='data')loadRsi()
    if(section==='data')loadModePlugins()
  },[section,onAuditReload,loadConf,loadRsi,loadModePlugins])

  const install=async()=>{
    if(!confirm(tr('integration.legacy_install_confirm')))return
    setBusy(true);setMsg('')
    try{
      const r=await api('/integration/install',{method:'POST',body:JSON.stringify({confirm:true})})
      const baseMsg=r.restart_required?tr("ui.3984e79f869e"):tr("ui.a2d5c25624e3")
      const effortReport=r.dashboard_model_capabilities
      setMsg(effortReport&&!effortReport.static_complete?`${baseMsg} · ${tr('integration.bot_effort_incomplete')} (${(effortReport.missing||[]).join(', ')})`:baseMsg)
      await onReload()
      await onAuditReload?.()
    }catch(e){setMsg(e.message)}finally{setBusy(false)}
  }

  const restoreIntegration=async()=>{
    if(!confirm(tr('integration.legacy_uninstall_confirm')))return
    setBusy(true);setMsg('')
    try{
      const r=await api('/integration/uninstall',{method:'POST',body:JSON.stringify({confirm:true})})
      setMsg(r.restart_required?tr('integration.legacy_restart'):tr('integration.legacy_restored'))
      await onReload()
      await onAuditReload?.()
    }catch(e){setMsg(e.message)}finally{setBusy(false)}
  }

  // RC3: source-guarded host integration is the only supported workflow.

  const uninstall=async purge=>{
    const text=purge?tr("ui.56d77cf39308"):tr("ui.45f0d3f5e2d9")
    if(!confirm(text))return
    setBusy(true);setMsg('')
    try{
      await api('/integration/uninstall',{method:'POST',body:JSON.stringify({purge_data:purge})})
      setMsg(tr("ui.0a7d30ed1731"))
      await onReload()
      await onAuditReload?.()
    }catch(e){setMsg(e.message)}finally{setBusy(false)}
  }

  const [exploration,setExploration]=useState(null)
  const [explorationBusy,setExplorationBusy]=useState(false)
  const [explorationError,setExplorationError]=useState('')
  const explorationSeq=useRef(0)
  useEffect(()=>{
    if(section!=='general')return
    const seq=++explorationSeq.current
    setExploration(null);setExplorationBusy(true);setExplorationError('')
    api('/preferences/exploration').then(data=>{if(seq===explorationSeq.current)setExploration(data.value===true)})
      .catch(e=>{if(seq===explorationSeq.current)setExplorationError(e.message)})
      .finally(()=>{if(seq===explorationSeq.current)setExplorationBusy(false)})
    return ()=>{++explorationSeq.current}
  },[section])
  const saveExploration=async value=>{
    if(explorationBusy||exploration===null)return
    const seq=++explorationSeq.current
    setExplorationBusy(true);setExplorationError('')
    try{const data=await api('/preferences/exploration',{method:'PUT',body:JSON.stringify({value})});if(seq===explorationSeq.current)setExploration(data.value===true)}
    catch(e){if(seq===explorationSeq.current)setExplorationError(e.message)}
    finally{if(seq===explorationSeq.current)setExplorationBusy(false)}
  }
  const general=h('div',null,
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr('settings.exploration')),h('div',{className:'desc'},tr('settings.exploration_help'))),
      exploration===null?h('span',{className:'ka-chip'},'—'):h(KSelect,{value:String(exploration),disabled:explorationBusy,onChange:v=>saveExploration(v==='true'),options:[{value:'false',label:tr('plugin.disabled')},{value:'true',label:tr('plugin.enabled')}],ariaLabel:tr('settings.exploration')})),
    explorationError?h('div',{className:'ka-err',role:'alert'},explorationError):null,
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.57cd4edacebb")),h('div',{className:'desc'},tr("ui.df29b78c7e7a"))),
      h('span',{className:'ka-chip'},modePackName(mode))
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.cf074b00d7cb")),h('div',{className:'desc'},tr("ui.5305c7eaf24b"))),
      h('span',{className:'ka-chip'},`${modePackName(mode)} · ${modePolicyName(mode)}`)
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.e9f394a3ef29")),h('div',{className:'desc'},tr("ui.9402de147368"))),
      h('span',{className:'ka-chip ok'},tr("ui.1407c1687a47"))
    ),
    h('div',{className:'ka-note'},tr("ui.b85d0a25f497"))
  )

  const reasoning=h('div',null,
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr('settings.ui_language')),h('div',{className:'desc'},tr('settings.ui_language_help'))),
      h(KSelect,{value:uiValue,disabled:!!preferenceBusy.ui_language,onChange:next=>onPreferenceChange('ui_language',next),options:languageOptions,ariaLabel:tr('settings.ui_language')})
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr('settings.response_language')),h('div',{className:'desc'},tr('settings.response_language_help'))),
      h(KSelect,{value:responseValue,disabled:!!preferenceBusy.response_language,onChange:next=>onPreferenceChange('response_language',next),options:responseOptions,ariaLabel:tr('settings.response_language')})
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.9ad9cf95491e")),h('div',{className:'desc'},tr("ui.17046b89e64f"))),
      h(KSelect,{value,disabled:!!preferenceBusy.reasoning_language,onChange:next=>onPreferenceChange('reasoning_language',next),options,ariaLabel:tr("ui.a9e2d3173587")})
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr('settings.visible_reasoning_note')),h('div',{className:'desc'},tr('settings.visible_reasoning_help'))),
      h('span',{className:'ka-chip'},tr('settings.provider_best_effort'))
    ),
    h('div',{className:'ka-note'},tr("ui.61ac8451619b"))
  )

  // One authoritative host config, and one BYO-local working window ceiling.
  const [contextSettings,setContextSettings]=useState(null)
  const [contextLimitDraft,setContextLimitDraft]=useState('auto')
  const [contextBusy,setContextBusy]=useState(false)
  const [contextError,setContextError]=useState('')
  const contextRequest=useRef(0)
  const contextWrite=useRef(false)
  const readContext=async()=>{
    if(contextWrite.current)return
    const seq=++contextRequest.current
    setContextBusy(true);setContextError('')
    try{
      const data=await api('/preferences/context')
      if(seq===contextRequest.current){setContextSettings(data);setContextLimitDraft(data.value)}
    }catch(e){if(seq===contextRequest.current){setContextSettings(null);setContextError(e.message)}}
    finally{if(seq===contextRequest.current)setContextBusy(false)}
  }
  useEffect(()=>{
    if(section!=='context')return
    readContext()
  },[section])
  const saveContext=async(key,value)=>{
    if(contextWrite.current||!contextSettings)return
    contextWrite.current=true;const seq=++contextRequest.current
    setContextBusy(true);setContextError('')
    try{
      if(key==='limit'){
        const data=await api('/preferences/context',{method:'PUT',body:JSON.stringify({value})})
        if(seq===contextRequest.current){setContextSettings(old=>({...old,value:data.value}));setContextLimitDraft(data.value)}
      }else{
        const crew=contextSettings.crew
        const data=await api('/preferences/crew-context',{method:'PUT',body:JSON.stringify({key,value,expected:crew.values[key],revision:crew.revision})})
        if(seq===contextRequest.current)setContextSettings(old=>({...old,crew:data}))
      }
    }catch(e){if(seq===contextRequest.current)setContextError(e.message)}
    finally{contextWrite.current=false;if(seq===contextRequest.current)setContextBusy(false)}
  }
  const contextRow=(name,desc,value)=>h('div',{className:'ka-setting-row'},
    h('div',null,h('div',{className:'name'},name),h('div',{className:'desc'},desc)),value)
  const crewContext=contextSettings?.crew
  const threshold=crewContext?.values?.autocompact_pct
  const timeout=crewContext?.values?.compact_wait_secs
  const thresholds=Array.from(new Set([...Array.from({length:18},(_,i)=>(i+1)*5),...(threshold==null?[]:[threshold])])).sort((a,b)=>a-b).map(v=>({value:String(v),label:`${v}%`}))
  const context=h('div',null,
    contextRow(tr('context.host'),tr('context.host_help'),h('span',{className:'ka-chip'},crewContext?.available?tr('context.host_connected'):tr('context.host_unavailable'))),
    contextRow(tr('context.host_threshold'),tr('context.host_threshold_help'),crewContext?.available?h(KSelect,{value:String(threshold),options:thresholds,disabled:contextBusy||!crewContext.writable?.autocompact_pct,onChange:v=>saveContext('autocompact_pct',Number(v)),ariaLabel:tr('context.host_threshold')}):h('span',{className:'ka-chip'},'—')),
    contextRow(tr('context.host_timeout'),tr('context.host_timeout_help'),crewContext?.available?h('input',{key:String(timeout),className:'ka-input',type:'number',min:0,max:3600,step:1,defaultValue:timeout,disabled:contextBusy||!crewContext.writable?.compact_wait_secs,ariaLabel:tr('context.host_timeout'),onBlur:e=>{const value=Number(e.target.value);const changed=e.target.value!==''&&value!==timeout;e.target.value=String(timeout);if(changed)saveContext('compact_wait_secs',value)},onKeyDown:e=>{if(e.key==='Enter')e.currentTarget.blur()}}):h('span',{className:'ka-chip'},'—')),
    contextRow(tr('context.limit'),tr('context.limit_help'),h('div',{className:'ka-row'},
      h('input',{className:'ka-input',value:contextLimitDraft,disabled:contextBusy||!contextSettings,ariaLabel:tr('context.limit'),placeholder:'auto',onChange:e=>setContextLimitDraft(e.target.value)}),
      h('button',{className:'ka-btn small',disabled:contextBusy||!contextSettings||contextLimitDraft===contextSettings.value,onClick:()=>saveContext('limit',contextLimitDraft.trim()||'auto')},tr('adaptive.save_all')))),
    contextRow(tr('context.capacity'),tr('context.capacity_help'),h('span',{className:'ka-chip'},tr('context.per_model'))),
    contextRow(tr('context.history'),tr('context.history_help'),h('span',{className:'ka-chip'},tr('context.full_first'))),
    contextError?h('div',{className:'ka-row'},h('span',{className:'ka-muted',role:'alert'},contextError)):null
  )

  const recovery=h('div',null,
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},'Durable Checkpoint'),h('div',{className:'desc'},tr("ui.bddd652d34d2"))),
      h('span',{className:'ka-chip ok'},tr("ui.25d284315063"))
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.5e2c13d44acd")),h('div',{className:'desc'},tr("ui.70f291f06d8f"))),
      h('span',{className:'ka-chip warn'},tr("ui.285338b19706"))
    ),
    h('div',{className:'ka-note'},tr("ui.7477e0f677ce"))
  )

  const data=h('div',null,
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.e685407c24c4")),h('div',{className:'desc'},tr("ui.aedaa0c9bf83"))),
      h('span',{className:'ka-chip ok'},tr("ui.d176bc8b831a"))
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr("ui.067e351d9058")),h('div',{className:'desc'},tr("ui.050a6c05fe20"))),
      h('span',{className:'ka-chip ok'},tr("ui.c5e68f651a85"))
    )
  )

  const rsi=h('div',{className:'ka-card ka-plugin-card ka-gaia-strip'},
    h('div',{className:'ka-gaia-heading'},
      h('div',{className:'ka-gaia-title'},
        h('div',{className:'ka-card-title'},tr('plugin.gaia_name')),
        h('span',{className:`ka-chip ${rsiInfo?.enabled?'ok':rsiInfo?.installed?'warn':''}`},
          !rsiInfo?tr('plugin.checking'):!rsiInfo.installed?tr('plugin.not_installed'):rsiInfo.enabled?tr('plugin.enabled'):tr('plugin.disabled'))),
      h('p',null,tr('plugin.gaia_retains')),
      h('details',{className:'ka-gaia-note'},
        h('summary',null,tr('plugin.gaia_install_notes')),
        h('p',null,tr('plugin.gaia_security_note')))),
    rsiInfo?.installed?h('div',{className:'ka-gaia-actions'},
      h('button',{className:'ka-btn',disabled:rsiBusy,onClick:()=>rsiAction('toggle',!rsiInfo.enabled)},rsiInfo.enabled?tr('plugin.disable'):tr('plugin.enable')),
      h('button',{className:'ka-btn danger',disabled:rsiBusy,onClick:()=>rsiAction('uninstall')},tr('plugin.uninstall'))
    ):rsiInfo?h('div',{className:'ka-gaia-actions ka-gaia-install'},
      h(PluginZipField,{id:'gaia',file:rsiFile,validation:zipValidation.gaia,disabled:rsiBusy,onSelect:choosePluginZip}),
      h('button',{className:'ka-btn primary',disabled:rsiBusy||!rsiFile||zipValidation.gaia!==null,onClick:()=>rsiAction('install')},rsiBusy?tr('plugin.installing'):tr('plugin.install_gaia'))
    ):null,
    rsiMessage?h('div',{className:'ka-note ka-gaia-feedback',role:'status'},rsiMessage):null
  )

  const modeCards=(modePluginInfo?.plugins||[{id:'tiga'},{id:'dyna'}]).map(plugin=>
    h('div',{className:'ka-card ka-plugin-card',key:plugin.id},
      h('div',{className:'ka-between'},
        h('div',{className:'ka-card-title'},plugin.id==='tiga'?tr('plugin.tiga_name'):tr('plugin.dyna_name')),
        h('span',{className:`ka-chip ${plugin.enabled?'ok':plugin.installed?'warn':''}`},
          plugin.enabled?tr('plugin.enabled'):plugin.installed?tr('plugin.disabled'):tr('plugin.not_installed'))
      ),
      plugin.installed?h('div',{className:'ka-setting-row'},
        h('span',{className:'ka-muted'},tr('plugin.mode_installed')),
        h('div',{className:'ka-row'},
          h('button',{className:'ka-btn',disabled:!!modePluginBusy,onClick:()=>modePluginAction(plugin.id,'toggle',!plugin.enabled)},plugin.enabled?tr('plugin.disable'):tr('plugin.enable')),
          h('button',{className:'ka-btn danger',disabled:!!modePluginBusy,onClick:()=>modePluginAction(plugin.id,'uninstall')},tr('plugin.uninstall'))
        )
      ):h('div',{className:'ka-col',style:{marginTop:'10px'}},
        h(PluginZipField,{id:plugin.id,file:modePluginFiles[plugin.id],validation:zipValidation[plugin.id],
          disabled:!!modePluginBusy,onSelect:choosePluginZip}),
        h('button',{className:'ka-btn primary',disabled:!!modePluginBusy||!modePluginFiles[plugin.id]||zipValidation[plugin.id]!==null,onClick:()=>modePluginAction(plugin.id,'install')},tr('plugin.install_named',{v1:plugin.id==='tiga'?'Tiga.zip':'Dyna.zip'}))
      )
    )
  )
  const plugins=h('details',{className:'ka-card ka-plugin-management',open:true},
    h('summary',{className:'ka-card-title',style:{cursor:'pointer'}},tr('plugin.management')),
    h('div',{className:'ka-plugin-grid'},
      ...modeCards,
      rsi
    ),
    modePluginMessage?h('div',{className:'ka-note'},modePluginMessage):null
  )

  // Source mode stays visible even after a failed host audit.
  const hostPreflightPassed=i.source_contract_status==='passed'&&i.supported===true
  const hostPreflightPending=!i.source_contract_status
  // App updates may change the copied Crew runtime even when the public
  // version remains unchanged across an in-place App update. Keep a safe update path; never force uninstall
  // and risk losing a valid backup merely to refresh the runtime fingerprint.
  const hostUpdateNeeded=!!i.has_recorded_state&&(!i.installed||i.runtime_current===false||!!i.repairable)
  const hostOperational=!!i.installed&&!i.restart_required&&!i.repairable&&
    (!!i.active||!!i.restart_observed)
  const hostIntegrationPanel=h('div',{className:'ka-card soft'},
    h('div',{className:'ka-between'},
      h('div',null,h('div',{className:'ka-card-title'},tr('integration.legacy_title')),
        h('div',{className:'ka-muted'},tr('integration.legacy_gateway_help'))),
      h('span',{className:`ka-chip ${hostOperational?'ok':i.installed?'warn':''}`},
        hostOperational?tr('integration.legacy_ready'):
        i.installed?(i.restart_required?tr('integration.legacy_restart'):tr('integration.legacy_verification_pending')):
        i.has_recorded_state?tr('integration.legacy_repair_pending'):tr('integration.legacy_uninstalled'))
    ),
    h('div',{className:'ka-note'},tr('integration.legacy_host_warning')),
    h('div',{className:'ka-note'},tr('integration.restore_scope_note')),
    i.installed?h('div',{className:'ka-note'},i.host_acp_verified?tr('integration.legacy_host_acp_scope'):tr('integration.legacy_proof_boundary'),!i.host_acp_verified&&i.host_acp_diagnostic?h('div',{style:{marginTop:8}},tOptional(`integration.host_acp_diagnostic.${i.host_acp_diagnostic}`,i.host_acp_diagnostic)):null):null,
    i.dashboard_model_capabilities&&!i.dashboard_model_capabilities.static_complete?h('div',{className:'ka-note warn'},tr('integration.bot_effort_incomplete'),` (${(i.dashboard_model_capabilities.missing||[]).join(', ')})`):null,
    i.acp_child_response_observed?h('div',{className:'ka-note'},tr('integration.legacy_child_acp_observed')):null,
    i.native_registration?.bot_worker_source?.gates?.ACP_BACKENDS_MEMBER_CAPABILITIES!=='declared'
      ?h('div',{className:'ka-note warn'},tr('integration.legacy_bot_saved_spec_blocked'))
      :!i.native_registration?.bot_worker_source?.bot_worker_verified
        ?h('div',{className:'ka-note warn'},tr('integration.legacy_bot_unverified')):null,
    h('div',{className:'ka-note'},
      hostPreflightPassed?tr('integration.legacy_preflight_ok'):
      hostPreflightPending?tr('integration.legacy_preflight_pending'):
      `${tr('integration.legacy_preflight_failed')}: ${i.error||'—'}`),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr('integration.legacy_check')),
        h('div',{className:'desc'},tr('integration.legacy_check_help'))),
      h('button',{className:'ka-btn',disabled:busy,onClick:()=>onAuditReload?.()},tr('integration.legacy_check'))
    ),
    h('div',{className:'ka-setting-row'},
      h('div',null,h('div',{className:'name'},tr('integration.legacy_status')),
        h('div',{className:'desc'},i.installed?(i.host_acp_verified?tr('integration.legacy_host_acp_scope'):tr('integration.legacy_selector_guide')):tr('integration.legacy_install_first'))),
      h('div',{className:'ka-row'},
        (!i.has_recorded_state||hostUpdateNeeded)?h('button',{className:'ka-btn primary',disabled:busy||!hostPreflightPassed,onClick:install},
          i.has_recorded_state?tr('integration.legacy_update'):tr('integration.legacy_install')):null,
        i.has_recorded_state?h('button',{className:'ka-btn danger',disabled:busy,onClick:restoreIntegration},tr('integration.legacy_uninstall')):null
      )
    ),
    msg?h('div',{className:'ka-note warn',role:'status'},msg):null
  )
  const crew=h('div',{className:'ka-col'},hostIntegrationPanel)

  const standard=['initialize','session/new','session/prompt','session/cancel','session/load','session/resume','session/close']
  const compat=h('div',{className:'ka-col'},
    h('div',{className:'ka-card'},
      h('div',{className:'ka-between'},h('div',{className:'ka-card-title'},tr("ui.6983521384e9")),h('button',{className:'ka-btn small',onClick:loadConf},tr("ui.4fab98659cd2"))),
      h('div',{className:'ka-muted',style:{fontSize:'9px',marginTop:'3px'}},tr("ui.1d591b5c9a7b")),
      h('div',{className:'ka-sep'}),
      conf?h('div',{className:'ka-check-list'},
        ...standard.map(x=>{const ok=(conf.standard_request_methods||[]).includes(x)||(conf.standard_notification_methods||[]).includes(x);return h('div',{className:'ka-check',key:x},h('span',null,x),h('span',{className:ok?'ka-ok':'ka-warn'},ok?'✓':'—'))}),
        h('div',{className:'ka-check'},h('span',null,'initialize schema'),h('span',{className:conf.initialize_valid?'ka-ok':'ka-err'},conf.initialize_valid?'✓':'×'))
      ):h('div',{className:'ka-empty'},tr("ui.74ed4f9c1f03"))
    ),
    h('div',{className:'ka-card'},
      h('div',{className:'ka-card-title'},tr("ui.4823bb3ab625")),
      h('div',{className:'ka-muted',style:{fontSize:'9px',marginTop:'3px'}},tr("ui.5efbcf4df2fb")),
      h('div',{className:'ka-sep'}),
      h('div',{className:'ka-check-list'},
        h('div',{className:'ka-check'},h('span',null,'KiroCrew'),h('span',{className:i.installed?'ka-ok':'ka-warn'},i.installed?tr("ui.842f7de1d95f"):tr("ui.a1123260fd7d")))
      )
    )
  )

  const rsiPage=section==='rsi'?h(RsiWorkspace):null
  const content=section==='reasoning'?reasoning:section==='context'?context:section==='recovery'?recovery:section==='data'?h('div',{className:'ka-col'},data,plugins):section==='crew'?crew:section==='compat'?compat:section==='rsi'?rsiPage:general
  const titles={general:tr("ui.f1484fa78b69"),reasoning:tr("ui.aac57c13e2bd"),context:tr("context.title"),recovery:tr("ui.79748ca1c6e5"),data:tr("ui.67f61d5b6a63"),crew:'KiroCrew',compat:tr("ui.cb7663faf617"),rsi:'RSI'}
  const navItems=[['general',tr("ui.f1484fa78b69")],['reasoning',tr("ui.aac57c13e2bd")],['context',tr('context.title')],['recovery',tr("ui.79748ca1c6e5")],['data',tr("ui.67f61d5b6a63")]]
  const integrationItems=[['crew','KiroCrew'],['compat',tr("ui.cb7663faf617")],...(hasRsi?[['rsi','RSI']]:[])]

  return h('div',{className:'ka-page'},
    h('div',{className:'ka-settings'},
      h(Panel,{title:tr("ui.f7bbde69e1e0"),className:'fill'},
        h('div',{className:'ka-setting-nav'},
          ...navItems.map(([id,label])=>h('button',{key:id,className:section===id?'on':'',onClick:()=>onSectionChange(id)},label)),
          h('div',{className:'ka-setting-nav-divider'}),
          ...integrationItems.map(([id,label])=>h('button',{key:id,className:section===id?'on':'',onClick:()=>onSectionChange(id)},label))
        )
      ),
      h(Panel,{title:titles[section]||tr("ui.f1484fa78b69"),className:'fill'},
        h('div',{className:'ka-scroll'},
          msg?h('div',{className:msg.startsWith(tr("ui.97cf72916972"))||msg.startsWith(tr("ui.e99b48a29bdf"))||msg.startsWith(tr("ui.78b38882be1a"))?'ka-ok':'ka-err',style:{fontSize:'9px',marginBottom:'8px'}},msg):null,
          content
        )
      )
    )
  )
}

class KiroByoErrorBoundary extends Component{
  constructor(props){super(props);this.state={error:null}}
  static getDerivedStateFromError(error){return {error}}
  componentDidCatch(error,info){console.error('[Kiro BYO UI] render failure',error,info)}
  render(){
    if(this.state.error){
      return h('div',{className:'ka-root'},
        h('div',{className:'ka-app'},
          h('main',{className:'ka-main'},
            h('div',{className:'ka-shell'},
              h('div',{className:'ka-card'},
                h('h2',null,tr("ui.568c8f1d870a")),
                h('div',{className:'ka-err',style:{whiteSpace:'pre-wrap',margin:'8px 0'}},String(this.state.error?.message||this.state.error)),
                h('div',{className:'ka-muted',style:{fontSize:'9px',marginBottom:'8px'}},tr("ui.1e6bee862f17")),
                h('span',{className:'ka-muted'},tr('settings.error_navigation'))
              )
            )
          )
        )
      )
    }
    return this.props.children
  }
}

// Crew App SDK exposes the resolved mode, including custom theme packs.
// data-theme is a compatibility fallback for older SDKs and custom theme slugs.
// The OS preference matters only when Crew exposes no explicit mode.
function resolveCrewScheme(theme){
  const direct=String(theme?.mode||'').trim().toLowerCase()
  if(direct==='dark'||direct==='light')return direct
  const resolved=String(theme?.resolvedMode||'').trim().toLowerCase()
  if(resolved==='dark'||resolved==='light')return resolved
  const host=String(document.documentElement.getAttribute('data-theme')||'').trim().toLowerCase()
  if(host==='dark'||host.endsWith('-dark'))return 'dark'
  if(host==='light'||host.endsWith('-light'))return 'light'
  // Old KiroCrew builds used a standalone mode hint.
  const legacy=String(document.documentElement.getAttribute('data-mode')||'').trim().toLowerCase()
  if(legacy==='dark'||legacy==='light')return legacy
  return typeof window!=='undefined'&&window.matchMedia?.('(prefers-color-scheme: dark)').matches?'dark':'light'
}

function KiroByoAppBody(){
  const modelLeaveGuard=useRef(null)
  const theme=useTheme();void theme?.themeVersion
  // Crew owns the mode and all palette tokens; never override an explicit host choice with OS preferences.
  const scheme=resolveCrewScheme(theme)
  const [uiLocale,setUiLocale]=useState(ACTIVE_UI_LOCALE)
  // A status preview must never render raw translation IDs while the locale
  // request is still in flight. Retain a warmed module-level dictionary on remount.
  const [readyLocale,setReadyLocale]=useState(()=>
    Object.keys(EN_MESSAGES).length&&Object.keys(ACTIVE_MESSAGES).length?ACTIVE_UI_LOCALE:null)
  const presetsLoaded=useRef(false)
  const [,invalidateLocales]=useState(0)
  const localeCoordinatorRef=useRef(null)
  if(!localeCoordinatorRef.current)localeCoordinatorRef.current=createLocaleCoordinator(loadLocale,(locale,en,messages)=>{
    EN_MESSAGES=en;ACTIVE_MESSAGES=messages;ACTIVE_UI_LOCALE=locale
    setUiLocale(locale);setReadyLocale(locale);invalidateLocales(value=>value+1)
  })
  const applyLocale=preference=>localeCoordinatorRef.current.request(resolveUiLocale(preference))
  const fullStatusCommitted=useRef(!!recentStatus()&&!recentStatus()?.partial)
  const latestStatusRequest=useRef(0)
  const lastStatusSuccessAt=useRef(0)
  const lastStatusAttemptAt=useRef(0)
  const [verificationError,setVerificationError]=useState('')
  const activePreferenceWrites=useRef(0)
  const pendingPreferenceKeys=useRef(new Set())
  const [preferenceBusy,setPreferenceBusy]=useState({})
  const dataReadVersions=useRef({})
  const recordsRevision=useRef('')
  const quickRecordsRequest=useRef(null)
  const dashboardRequest=useRef(null)
  const dashboardUpdatedAt=useRef(0)
  const guardedRead=useCallback(async(name,fetcher,commit)=>{
    const id=(dataReadVersions.current[name]||0)+1
    dataReadVersions.current[name]=id
    try{
      const value=await fetcher()
      if(dataReadVersions.current[name]===id)commit(value)
      return value
    }catch(e){
      if(dataReadVersions.current[name]===id)setError(e.message)
      throw e
    }
  },[])
  const [modeOverride,setModeOverride]=useState(null)
  const [modeSaving,setModeSaving]=useState(false)
  const [modeError,setModeError]=useState('')
  const [modeNotice,setModeNotice]=useState('')
  const [modeReadError,setModeReadError]=useState('')
  const modeQueueRef=useRef(null)
  if(!modeQueueRef.current)modeQueueRef.current=createModeSwitchQueue({
    write:choice=>api('/mode',{method:'PUT',body:JSON.stringify({mode:choice.pack,type:choice.policy})}),
    preview:choice=>{setModeOverride(choice);setModeSaving(true);setModeError('');setModeNotice('')},
    committed:(mode,result)=>{
      ++latestStatusRequest.current // discard stale /status started before the committed write
      setStatus(prev=>prev?{...prev,mode}:prev)
      setModeOverride(null);setModeSaving(false)
      const sync=String(result.host_sync||'')
      setModeNotice(sync==='pending'?tr('mode.host_sync_pending'):
        sync==='host_unavailable'||sync==='host_sync_unavailable'?tr('mode.host_sync_unavailable'):'')
      notifyCrewModeChanged(mode.pack)
    },
    failed:(error,lastSaved)=>{
      ++latestStatusRequest.current
      if(lastSaved)setStatus(prev=>prev?{...prev,mode:lastSaved}:prev)
      setModeOverride(null);setModeSaving(false);setModeError(error.message||String(error))
    }
  })
  const selectMode=(pack,policy)=>modeQueueRef.current.choose({pack,policy})
  const [modelFocus,setModelFocus]=useState('all')
  const [providerFocus,setProviderFocus]=useState(null)
  const [modelTarget,setModelTarget]=useState(null)
  const [tab,setTab]=useState('overview'),[settingsSection,setSettingsSection]=useState('general'),[status,setStatus]=useState(()=>recentStatus()),[presets,setPresets]=useState([]),[ops,setOps]=useState({turns:[],summary:{},runs:[]}),[trace,setTrace]=useState({events:[],status:{}}),[records,setRecords]=useState(null),[work,setWork]=useState({tasks:[],summary:{}}),[audit,setAudit]=useState(null),[error,setError]=useState('')
  const savePreference=async(key,value)=>{
    if(!Object.hasOwn(PREFERENCE_PATHS,key)||pendingPreferenceKeys.current.has(key))return
    const previous=preferenceValue(status,key)
    if(value===previous)return
    pendingPreferenceKeys.current.add(key)
    activePreferenceWrites.current+=1
    ++latestStatusRequest.current // reject in-flight stale full snapshots
    setPreferenceBusy(old=>({...old,[key]:true}))
    // No full-page loading or /status wait on this common settings path.
    if(key!=='ui_language')setStatus(old=>patchPreference(old,key,value))
    else loadLocale(resolveUiLocale(value)).catch(()=>{})
    try{
      const saved=await api(PREFERENCE_PATHS[key],{method:'PUT',body:JSON.stringify({value})})
      const accepted=key==='reasoning_language'
        ? saved.reasoning_language?.reasoning_language||value
        : saved.value||value
      if(key==='ui_language'){
        try{await applyLocale(accepted)}catch(e){setError(e.message)}
      }
      setStatus(old=>patchPreference(old,key,accepted))
    }catch(e){
      // Failed writes restore the previous preference without reverting another
      // field saved concurrently. The server remains authoritative.
      setStatus(old=>patchPreference(old,key,previous))
      setError(e.message)
    }finally{
      activePreferenceWrites.current-=1
      pendingPreferenceKeys.current.delete(key)
      setPreferenceBusy(old=>({...old,[key]:false}))
    }
  }
  const loadStatus=useCallback(async()=>{
    const requestId=++latestStatusRequest.current
    lastStatusAttemptAt.current=Date.now()
    setVerificationError('')
    const controller=new AbortController()
    const deadline=setTimeout(()=>controller.abort(),45000)
    try{
    const s=await api('/status',{signal:controller.signal})
    if(requestId===latestStatusRequest.current&&activePreferenceWrites.current===0){
      // A re-mounted App can paint a prior snapshot, then reconcile in place.
      fullStatusCommitted.current=true
      rememberStatus(s);lastStatusSuccessAt.current=Date.now();setStatus(s);setError('')
    }
    // A previous preview locale request may still be resolving. The coordinator
    // rejects stale completions. A mounted page keeps its last complete
    // dictionary until the authoritative preference is ready.
    if(requestId===latestStatusRequest.current&&activePreferenceWrites.current===0){
      try{await applyLocale(s.ui_language?.value||'auto')}
      catch(e){if(requestId===latestStatusRequest.current)setError(e.message)}
    }
    return s
  }catch(e){if(requestId===latestStatusRequest.current){const message=controller.signal.aborted?tr('perf.host_timeout'):e.message;setVerificationError(message);setError(message)}throw e}finally{clearTimeout(deadline)}},[]),loadPresets=useCallback(()=>guardedRead('presets',()=>api('/presets'),p=>setPresets(p.presets||[])),[guardedRead]),
  loadOps=useCallback(()=>guardedRead('ops',()=>api('/diagnostics?limit=50'),setOps),[guardedRead]),
  loadQuickRecords=useCallback(()=>{
    if(quickRecordsRequest.current)return quickRecordsRequest.current
    const startedAt=dashboardUpdatedAt.current
    const pending=guardedRead('quick',()=>api('/records/quick'),result=>{
      // A newer full ledger snapshot or a history purge always wins.
      if(dashboardUpdatedAt.current!==startedAt)return
      if(result?.partial&&result.diagnostics){
        setOps(previous=>({...result.diagnostics,runs:previous.runs||[]}))
        const summary=result.diagnostics.summary
        if(Array.isArray(summary?.hourly))setStatus(previous=>projectTurnSummary(previous,summary))
      }
    })
    const firstPaint=waitForRecordsPreview(pending)
    quickRecordsRequest.current=firstPaint
    pending.finally(()=>{if(quickRecordsRequest.current===firstPaint)quickRecordsRequest.current=null}).catch(()=>{})
    return firstPaint
  },[guardedRead]),
  loadDashboard=useCallback(()=>{
    // One bounded snapshot replaces four independent, overlapping Records reads.
    // Coalesce focus, poll and manual refresh to avoid competing filesystem scans.
    if(dashboardRequest.current)return dashboardRequest.current
    const pending=guardedRead('dashboard',()=>api('/records/dashboard?limit=100'),snapshot=>{
      setOps(snapshot.diagnostics||{turns:[],summary:{},runs:[]})
      // The sidebar and Overview read status.diagnostics, not the Records
      // state. Reconcile them from the same post-commit Turn snapshot.
      if(Array.isArray(snapshot.diagnostics?.summary?.hourly)){
        setStatus(previous=>projectTurnSummary(previous,{...snapshot.diagnostics.summary,usage_summary:snapshot.diagnostics.usage_summary}))
      }
      setTrace(snapshot.trace||{events:[],status:{}})
      setRecords(snapshot.records||null)
      setWork(snapshot.work||{tasks:[],summary:{}})
      recordsRevision.current=snapshot.unstable?'':String(snapshot.revision||'')
      dashboardUpdatedAt.current=Date.now()
    })
    dashboardRequest.current=pending
    pending.finally(()=>{if(dashboardRequest.current===pending)dashboardRequest.current=null}).catch(()=>{})
    return pending
  },[guardedRead]),
  reloadRecordsAfterClear=useCallback(async({afterClear=false,clearResult=null}={})=>{
    if(afterClear){
      // Fence every in-flight read that started before DELETE completed. A
      // pre-clear /status or dashboard must never resurrect erased counters.
      ++latestStatusRequest.current
      dataReadVersions.current.ops=(dataReadVersions.current.ops||0)+1
      dataReadVersions.current.dashboard=(dataReadVersions.current.dashboard||0)+1
      dataReadVersions.current.quick=(dataReadVersions.current.quick||0)+1
      quickRecordsRequest.current=null
      dashboardRequest.current=null
      recordsRevision.current=''
      dashboardUpdatedAt.current=0
      if(clearResult?.scope==='all'&&clearResult.verified_empty===true){
        // The server verified the zero-history postcondition. Update all three
        // visible projections in the same UI tick, before disk refresh finishes.
        const empty=emptyTurnSummary()
        setStatus(previous=>projectTurnSummary(previous,empty))
        setOps({turns:[],summary:empty,runs:[]})
        setTrace({events:[],status:{}})
        setRecords(null)
        setWork({tasks:[],summary:{}})
      }
    }
    return loadDashboard()
  },[loadDashboard]),
  loadAudit=useCallback(()=>guardedRead('audit',()=>api('/integration'),setAudit),[guardedRead])
  useEffect(()=>{if(status)rememberStatus(status)},[status])
  useEffect(()=>{
    // Language and status preview start independently. When the preview arrives,
    // activate its saved preference immediately rather than merely warming a
    // Promise cache: the initial React render must never expose UI key IDs.
    const initialStatus=recentStatus()
    if(initialStatus)applyLocale(initialStatus.ui_language?.value||'auto').catch(e=>setError(e.message))
    else{
      loadLocale('en').catch(()=>{})
      loadLocale(resolveUiLocale('auto')).catch(()=>{})
    }
    let mounted=true
    // Start both requests immediately. The old bootstrap waited for /preview
    // before even sending /status, adding their latencies on cold installs.
    // A late preview cannot replace an already confirmed full snapshot.
    if(!recentStatus()){
      api('/status/preview').then(preview=>{
        if(!mounted||fullStatusCommitted.current)return
        setStatus(previous=>(!previous||previous.partial)?preview:previous)
        applyLocale(preview.ui_language?.value||'auto').catch(e=>{if(mounted&&!fullStatusCommitted.current)setError(e.message)})
      }).catch(()=>{/* full status owns error reporting */})
    }
    loadStatus().catch(()=>{})
    return()=>{mounted=false;localeCoordinatorRef.current?.cancel()}
  },[loadStatus])
  // Built-in provider presets aren't needed for the first screen: fetch only
  // when the user actually opens Providers, and only once per mounted panel.
  useEffect(()=>{
    if(!status||tab!=='providers'||presetsLoaded.current)return
    loadPresets().then(()=>{presetsLoaded.current=true}).catch(()=>{})
  },[!!status,tab,loadPresets])
  // /status already owns the trend summary on current BYO builds. Avoid
  // immediately issuing a second diagnostics HTTP/JSONL read on first paint.
  // Retain the old endpoint as a compatibility fallback for legacy servers.
  useEffect(()=>{
    if(status&&!status.partial&&tab==='overview'&&!Array.isArray(status.diagnostics?.hourly))loadOps().catch(()=>{})
  },[tab,!!status,status?.diagnostics?.hourly,loadOps])
  useEffect(()=>{
    // An expensive installed /status fingerprint every 30 seconds competes with
    // the model editor. Preserve 30s records refresh, but schedule the full
    // read at most every 90s while visible; mutations update UI directly.
    const id=setInterval(()=>{
      if(typeof document!=='undefined'&&document.hidden)return
      if(tab!=='records'&&Date.now()-Math.max(lastStatusAttemptAt.current,lastStatusSuccessAt.current)>=90000)loadStatus().catch(()=>{})
      if(tab==='overview'&&status&&!status.partial&&!Array.isArray(status?.diagnostics?.hourly))loadOps().catch(()=>{})
    },30000)
    return()=>clearInterval(id)
  },[loadStatus,loadOps,tab,status?.diagnostics?.hourly])
  useEffect(()=>{
    // When Crew returns to this App, reconcile an old read-only snapshot
    // without waiting for another periodic timer. Do not hammer /status on
    // every focus event while a user is editing model settings.
    const refresh=()=>{
      if(tab==='records'||document.hidden||Date.now()-Math.max(lastStatusAttemptAt.current,lastStatusSuccessAt.current)<45000)return
      loadStatus().catch(()=>{})
    }
    window.addEventListener('focus',refresh)
    document.addEventListener('visibilitychange',refresh)
    return()=>{window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',refresh)}
  },[loadStatus,tab])
  useEffect(()=>{
    if(tab!=='records')return
    // When revisiting Records, paint the already-rendered snapshot immediately
    // and ask the cheap revision endpoint whether an expensive rescan is needed.
    // On the first visit, read only recent Turns before scanning Run/Trace files.
    let active=true
    if(!dashboardUpdatedAt.current){
      loadQuickRecords().catch(()=>{}).finally(()=>{
        if(active)loadDashboard().catch(()=>{})
      })
    }else{
      const markerCheck=async()=>{
        try{
          const marker=await api('/records/revision')
          if(active&&(marker.revision!==recordsRevision.current||Date.now()-dashboardUpdatedAt.current>=60000)){
            loadQuickRecords().catch(()=>{})
            await loadDashboard()
          }
        }catch(_){if(active)loadDashboard().catch(()=>{})}
      }
      markerCheck()
    }
    // Only an open, visible Records page polls. The poll is three filesystem
    // stat calls on the backend, not another full provider/Run/trace scan.
    // A 60s fallback covers filesystem timestamp peculiarities on Windows.
    let checking=false
    const refreshIfChanged=async()=>{
      if(!active||document.hidden||checking||dashboardRequest.current)return
      checking=true
      try{
        const marker=await api('/records/revision')
        const revision=String(marker.revision||'')
        if(active&&((revision&&revision!=='unavailable'&&revision!==recordsRevision.current)||
           Date.now()-dashboardUpdatedAt.current>=60000)){
          loadQuickRecords().catch(()=>{})
          await loadDashboard()
        }
      }catch(_){/* keep the last valid Records snapshot on transient errors */}
      finally{checking=false}
    }
    const timer=setInterval(refreshIfChanged,1000)
    const onResume=()=>{if(!document.hidden)refreshIfChanged()}
    window.addEventListener('focus',onResume)
    document.addEventListener('visibilitychange',onResume)
    return()=>{active=false;clearInterval(timer);window.removeEventListener('focus',onResume);document.removeEventListener('visibilitychange',onResume)}
  },[tab,loadDashboard,loadQuickRecords])
  useEffect(()=>{
    if(!status)return
    if(tab==='modes'&&!status.mode_plugins?.mode_available)setTab('models')
    if(tab==='settings'&&settingsSection==='rsi'&&!status.rsi?.enabled)setSettingsSection('compat')
  },[tab,status])
  // The first visit after Crew/Gateway restart has no in-memory snapshot.
  // Show an honest interactive navigation shell immediately: expensive status
  // imports, credential migration and host fingerprinting remain asynchronous.
  // No placeholder is presented as a valid account/model/authorization fact.
  if(!canShowLocalizedPage(status,readyLocale,resolveUiLocale)){
    const shellLocale=resolveUiLocale(status?.ui_language?.value||'auto')
    const labels={
      'zh-CN':['系统总览','供应商','模型','模式','账户','任务','记录','设置','正在读取配置…','重试'],
      'zh-TW':['系統總覽','供應商','模型','模式','帳戶','任務','記錄','設定','正在讀取設定…','重試'],
      en:['Overview','Providers','Models','Modes','Accounts','Tasks','Records','Settings','Loading configuration…','Retry'],
      ja:['概要','プロバイダー','モデル','モード','アカウント','タスク','記録','設定','設定を読み込み中…','再試行'],
      ko:['개요','공급자','모델','모드','계정','작업','기록','설정','설정을 불러오는 중…','다시 시도']
    }[shellLocale]||['Overview','Providers','Models','Modes','Accounts','Tasks','Records','Settings','Loading configuration…','Retry']
    const shellTabs=['overview','providers','models','accounts','tasks','records','settings']
    // Mode availability depends on an installed Tiga/Dyna policy. Do not make
    // an unsupported mode clickable before status confirms that policy.
    const shellLabelIndex={overview:0,providers:1,models:2,accounts:4,tasks:5,records:6,settings:7}
    const activeIndex=shellLabelIndex[tab]??0
    return h('div',{className:'ka-root','data-ka-scheme':scheme,lang:shellLocale,style:{colorScheme:scheme},'data-ka-loading':status?'locale':'status'},
      h('div',{className:'ka-app'},
        h('aside',{className:'ka-side'},
          h('div',{className:'ka-brand'},h('div',{className:'ka-logo'},h('img',{src:UI_ICON_URL,alt:'Kiro BYO'})),
            h('div',{className:'ka-brand-copy'},h('b',null,'Kiro BYO'),h('small',null,'ACP Harness'))),
          h('div',{className:'ka-side-status ka-shell-skeleton'},h('div',{className:'ka-skeleton-line'}),h('div',{className:'ka-skeleton-line short'})),
          h('div',{className:'ka-nav-title'},({en:'Navigation',ko:'관리'})[shellLocale]||'管理'),
          h('div',{className:'ka-side-navwrap'},h('nav',{className:'ka-nav'},...shellTabs.map((id,i)=>
            h('button',{key:id,type:'button',className:`ka-navbtn ${tab===id?'on':''}`,onClick:()=>setTab(id)},
              h('span',{className:'ka-ic'},h(NavIcon,{name:id,framed:true})),h('span',{className:'ka-nav-label'},labels[shellLabelIndex[id]])))))) ,
        h('main',{className:'ka-main'},h('div',{className:'ka-shell'},
          h('header',{className:'ka-page-head'},h('div',{className:'ka-page-copy'},h('h1',null,labels[activeIndex]))),
          h('div',{className:'ka-content'},
            h('div',{className:'ka-shell-placeholder',role:'status','aria-live':'polite','aria-busy':!error},
              h('div',{className:'ka-shell-placeholder-title'},error||labels[8]),
              error?h('button',{type:'button',className:'ka-btn',onClick:()=>loadStatus().catch(()=>{})},labels[9]):null,
              h('div',{className:'ka-shell-skeleton', 'aria-hidden':true},
                h('div',{className:'ka-skeleton-line'}),h('div',{className:'ka-skeleton-line short'}),
                h('div',{className:'ka-skeleton-card'}),h('div',{className:'ka-skeleton-card'}))))))))
  }


  const o=status.overview||{},health=status.partial&&verificationError?{state:'verification_failed',label:tr('perf.host_failed'),tone:'error'}:o.health||{},installed=!!(o.integration?.installed??status.integration?.installed),providers=status.providers||[],mode=modeOverride?optimisticMode(status.mode||{},modeOverride):status.mode||{}
  const hasModes=!!status.mode_plugins?.mode_available
  const hasRsi=!!status.rsi?.enabled
  const nav=[['overview',tr("ui.e506baa7d7a6")],['providers',tr("ui.703c9eb0f092")],['models',tr("ui.98fd0cbd9c31")],...(hasModes?[['modes',tr("ui.ed0eea8f20ba")]]:[]),['accounts',tr("ui.c3d92b20c8a3")],['tasks',tr("ui.3172b317f9fc")],['records',tr("ui.9058a1c2c59e")],['settings',tr("ui.7debf9cb0372")]]
  const titles={overview:[tr("ui.e506baa7d7a6"),tr("ui.c7bd26ca84bf")],providers:[tr("ui.703c9eb0f092"),tr("ui.a120e8a58bfd")],models:[tr("ui.98fd0cbd9c31"),tr("ui.de4dbb22e17e")],modes:[tr("ui.ed0eea8f20ba"),tr("ui.40b5c915a0a0",{v0:(modePackName(mode))})],accounts:[tr("ui.c3d92b20c8a3"),tr("ui.3fc6a60652b2")],tasks:[tr("ui.3172b317f9fc"),tr("ui.910413710270")],records:[tr('records.center.title'),tr('records.center.subtitle')],settings:[tr("ui.7debf9cb0372"),tr("ui.8bfa1775b1bf")]}
  const leaveModels=action=>{if(tab==='models'&&modelLeaveGuard.current)modelLeaveGuard.current(action);else action()}
  const navigate=id=>{
    if(id===tab)return
    leaveModels(()=>{
    if(id==='integration'){setSettingsSection('crew');setTab('settings');return}
    if(id==='settings')setSettingsSection('general')
    if(id==='models'){setModelFocus('all');setModelTarget(null)}
    setTab(id||'overview')
    })
  }

  const openModelProvider=id=>leaveModels(()=>{setProviderFocus(id);setTab('providers')})

  const openProviderModels=(id,modelId=null)=>{
    setModelFocus(id);setModelTarget(modelId?{providerId:id,modelId}:null);setTab('models')
  }

  let body
  if(tab==='overview')body=h(OverviewPage,{status,ops,onNavigate:navigate,verificationError,onRetry:()=>loadStatus().catch(()=>{})})
  else if(tab==='providers'&&status.partial)body=h('div',{className:'ka-page'},h(Panel,{title:tr('perf.verifying_host')}))
  else if(tab==='providers')body=h(ProvidersPage,{providers,presets,onReload:loadStatus,onNavigate:navigate,onOpenModels:openProviderModels,focusProvider:providerFocus})
  else if(tab==='models')body=h(ModelsPage,{providers:providers.filter(p=>p.enabled!==false),onReload:loadStatus,leaveGuard:modelLeaveGuard,onCapabilitySaved:(providerId,committed)=>{
    ++latestStatusRequest.current
    setStatus(previous=>previous?{...previous,providers:(previous.providers||[]).map(p=>p.id===providerId?{...p,models:(p.models||[]).map(m=>m.id===committed.id?{...m,...committed}:m)}:p)}:previous)
  },onThinkingSaved:(providerId,modelId,savedProvider)=>{
    ++latestStatusRequest.current;setStatus(previous=>mergeConfirmedThinking(previous,providerId,modelId,savedProvider))
  },focusProvider:modelFocus,focusModel:modelTarget,vocabulary:status.model_capability_vocabulary,onOpenProvider:openModelProvider})
  else if(tab==='modes'&&hasModes)body=h(ModesPage,{router:mode,onSelectMode:selectMode,modeSaving,onReadError:setModeReadError,noticeText:modeError?tr('mode.save_failed_rollback',{v1:modeError}):modeReadError||modeNotice,noticeError:!!(modeError||modeReadError),providers})
  else if(tab==='accounts')body=h(AccountsPage)
  else if(tab==='tasks')body=h(TasksPage,{onNavigate:navigate,providers,onDecisionSaved:formDecision=>{++latestStatusRequest.current;setStatus(previous=>previous?{...previous,mode:{...previous.mode,form_decision:formDecision}}:previous);notifyCrewModeChanged(mode.pack)}})
  else if(tab==='records')body=h(RecordsPage,{providers,data:ops,trace,records,work,loading:records===null,modeCatalog:mode.catalog||{},locale:uiLocale,onReload:reloadRecordsAfterClear})
  else if(tab==='settings'&&status.partial)body=h('div',{className:'ka-page'},h(Panel,{title:tr('perf.verifying_host'),description:tr('perf.settings_wait')}))
  else if(tab==='settings')body=h(SettingsPage,{settings:status.reasoning_language||{},status,audit:audit||status.integration,section:settingsSection,onSectionChange:setSettingsSection,onReload:async()=>{await loadStatus()},onAuditReload:loadAudit,onPreferenceChange:savePreference,preferenceBusy})
  else{setTab('overview');return null}

  const providerCount=o.provider_count??status.provider_count??providers.length,modelCount=o.model_count??providers.reduce((n,p)=>n+(p.models?.length||0),0),turns=status.partial?'—':(o.diagnostics?.turns??status.diagnostics?.turns??0),failed=status.partial?'—':(o.diagnostics?.failed??status.diagnostics?.failed??0),[title,subtitle]=titles[tab]||titles.overview
  const tone=health.tone==='error'?'err':health.tone==='warning'?'warn':''
  const modeDetails=sidebarModeDetails(mode)
  const headerError=error||''
  const headerNotice=headerError

  return h('div',{className:'ka-root','data-ka-scheme':scheme,'data-ka-page':tab,lang:uiLocale,style:{colorScheme:scheme}},
    h('div',{className:'ka-app'},
      h('aside',{className:'ka-side'},
        h('button',{className:'ka-brand',onClick:()=>navigate('overview'),title:tr("ui.2ade598e30d7")},h('div',{className:'ka-logo'},h('img',{src:UI_ICON_URL,alt:'SSSP-BYO'})),h('div',{className:'ka-brand-copy'},h('b',null,'Kiro BYO'),h('small',null,`ACP Harness · v${o.version||status.version}`))),
        h('div',{className:'ka-side-status'},
          h('div',{className:'ka-health-line'},h('div',{className:'ka-row'},dot(tone),h('strong',{title:localizedHealth(health,installed)},localizedHealth(health,installed))),h('span',{className:'ka-muted'},o.crew_version||status.integration?.crew_version||'Crew ?')),
          h('div',{className:'ka-quick'},h('span',null,h('b',null,providerCount),tr("ui.a05944829854")),h('span',null,h('b',null,modelCount),tr("ui.ed16beb8a362")),h('span',null,h('b',null,turns),tr("ui.ff45c410c613")),h('span',null,h('b',{className:'ka-err'},failed),tr("ui.1080a6069586")))
        ),
        // The section caption stays fixed; all navigation links share the available height.
        h('div',{className:'ka-nav-title'},tr("ui.4989b5cf9483")),
        h('div',{className:'ka-side-navwrap'},
          h('nav',{className:'ka-nav'},...nav.map(([id,label])=>h('button',{key:id,className:`ka-navbtn ${tab===id?'on':''}`,title:label,'aria-current':tab===id?'page':undefined,onClick:()=>navigate(id)},h('span',{className:'ka-ic'},h(NavIcon,{name:id,framed:true})),h('span',{className:'ka-nav-label'},workspaceCopy(`sidebar.nav.${id}`,uiLocale)??label))))
        ),
        hasModes?h('div',{className:'ka-side-config'},
          h('div',{className:'ka-side-config-title'},
            h('span',{className:'ka-side-config-heading',title:tr('ui.23ba1958581f')},workspaceCopy('sidebar.current_mode',uiLocale)),
            h('span',{className:'ka-chip',title:tr('ui.afbfcfa4e60e')},workspaceCopy('sidebar.runtime',uiLocale))),
          h('div',{className:'ka-side-config-mode',title:modeDetails.name},modeDetails.name),
          h('div',{className:'ka-side-config-desc',title:modeDetails.description},
            h('span',{className:'ka-side-copy-full'},modeDetails.description),
            h('span',{className:'ka-side-copy-medium'},modeDetails.medium??modeDetails.description),
            h('span',{className:'ka-side-copy-compact'},modeDetails.compact??modeDetails.description))
        ):null
      ),
      h('main',{className:'ka-main'},
        h('div',{className:'ka-shell'},
          h('header',{className:'ka-page-head'},
            h('div',{className:'ka-page-copy'},h('h1',null,title),h('p',null,subtitle)),
            h('div',{className:'ka-page-actions'},headerNotice?h(HeaderNotice,{message:headerNotice,error:!!headerError,onRetry:error&&status.partial?()=>loadStatus().catch(()=>{}):null}):h('span',{className:`ka-badge ${tone}`},dot(tone),localizedHealth(health,installed)))
          ),
          h('div',{className:'ka-content'},body)
        )
      )
    )
  )
}

export default function KiroByoApp(){return h(KiroByoErrorBoundary,null,h(KiroByoAppBody))}

function compactTypeLabel(value){return String(value||'').replace(/\bkiro-byo-type:([a-z0-9_-]+):([a-z0-9_-]+)\b/gi,'byo:$1:$2')}
