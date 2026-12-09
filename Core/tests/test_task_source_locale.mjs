import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {RECORD_SOURCE_GROUPS} from '../ui/records_sync.mjs'
import {TASK_SOURCE_MESSAGES,taskSourceCopy} from '../ui/task_source_locale.mjs'
test('six canonical groups have localized descriptions with stale-host fallback',()=>{
 const groups=Object.keys(RECORD_SOURCE_GROUPS)
 assert.equal(groups.length,6)
 for(const [locale,copy] of Object.entries(TASK_SOURCE_MESSAGES)){
  const actual=JSON.parse(readFileSync(new URL(`../src/kiro_byo/locales/${locale}.json`,import.meta.url)))
  assert.deepEqual(Object.keys(copy).sort(),['title',...groups].map(x=>`task_sources.${x}`).sort())
  for(const [key,value] of Object.entries(copy)){
   assert.equal(actual[key],value)
   assert.equal(taskSourceCopy(key,locale,{}),value)
   assert.equal(taskSourceCopy(key,locale,{[key]:key}),value)
  }
  for(const group of groups)assert.ok(actual[`records.group.${group}`])
  assert.equal(taskSourceCopy('records.group.chat',locale,{}),actual['records.group.chat'])
  assert.equal(taskSourceCopy('records.group.chat',locale,{'records.group.chat':'old chat label'}),actual['records.group.chat'])
  assert.equal(taskSourceCopy('task_sources.chat',locale,{'task_sources.chat':'old chat description'}),actual['task_sources.chat'])
  assert.ok(!('records.group.decision' in actual))
  assert.ok(!('task_sources.decision' in actual))
  assert.ok(actual['records.source.form_decision'])
 }
})
