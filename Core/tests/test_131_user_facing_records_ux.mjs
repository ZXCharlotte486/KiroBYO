import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const source = readFileSync(new URL('../ui/index.mjs',import.meta.url),'utf8')
const css = readFileSync(new URL('../ui/styles.mjs',import.meta.url),'utf8')
const records = source.slice(source.indexOf('function RecordsPage('),source.indexOf('\nfunction PluginZipField('))
const rsi = source.slice(source.indexOf('function RsiWorkspace('),source.indexOf('\nfunction SettingsPage('))

test('RSI import and evaluation raw JSON are advanced-only; user-friendly introduction is visible',()=>{
  assert.ok(rsi.includes("tr('ux.rsi.intro')"))
  assert.ok(rsi.includes("h('details',{className:'ka-rsi-advanced'}"))
  assert.ok(rsi.includes("tr('ux.rsi.import_advanced')"))
  assert.ok(rsi.includes("tr('ux.rsi.report_advanced')"))
  assert.ok(!rsi.includes('placeholder:\'{"schema":1'))
})

test('records tabs use human-facing labels; Crew diagnostics are folded, no full-page clipping',()=>{
  for (const label of ['ux.runtime.title','ux.recovery.title','ux.work.title','ux.work.empty_title']) {
    assert.ok(records.includes(`tr('${label}')`),label)
  }
  assert.ok(records.includes("h('details',{className:'ka-record-disclosure'}"))
  assert.ok(records.includes("h('summary',null,tr('ux.work.technical'))"))
  assert.ok(css.includes('.ka-record-page .ka-panel.fill>.ka-panel-body{overflow-y:auto;'))
  assert.ok(css.includes('.ka-record-drawer{width:min(600px,65%)'))
})

test('request drawer shows result and token amounts first; route ids and events are collapsed',()=>{
  const drawer=records.slice(records.indexOf('  const drawer=selectedTurn?'),records.indexOf('  const groupDrawer=selectedGroup?'))
  for(const required of ['ux.detail.overview','ux.detail.usage','ux.detail.technical','ux.detail.model_details','ux.detail.events']){
    assert.ok(drawer.includes(required),required)
  }
  assert.ok(drawer.indexOf("tr('ux.detail.usage')")<drawer.indexOf("tr('ux.detail.technical')"))
  assert.ok(drawer.includes('role:\'dialog\''))
  assert.ok(drawer.includes("h('details',{className:'ka-record-disclosure'}"))
  assert.ok(drawer.includes('onToggle:event=>setShowEventRows(event.currentTarget.open)'))
  assert.ok(drawer.includes('detailTrace.length&&!showEventRows?null'))
})

test('Crew fonts are inherited by controls and readable caption sizing',()=>{
  assert.ok(css.includes('.ka-root :is(button,input,textarea,select,summary,option){font-family:inherit}'))
  assert.ok(css.includes('.ka-root .ka-navbtn{font-size:13px'))
  assert.ok(css.includes('.ka-record-page .ka-tab,.ka-record-page .ka-table'))
})
