import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const src=readFileSync(new URL('../ui/index.mjs',import.meta.url),'utf8')
const css=readFileSync(new URL('../ui/styles.mjs',import.meta.url),'utf8')
const workspace=readFileSync(new URL('../ui/workspace.mjs',import.meta.url),'utf8')
test('single pinned-model picker with native background styling and no extra controls',()=>{
 const section=src.slice(src.indexOf("className:'ka-task-model-section ka-task-decision'"),src.indexOf("h(Panel,{title:tr('task_sources.title')"))
 assert.equal((section.match(/h\(KSelect/g)||[]).length,1)
 assert.ok(section.includes('ka-task-background-fields')&&section.includes("side:'bottom-only'"))
 assert.ok(!section.includes('formDecision.mode')&&!section.includes('task_decision.auto'))
 assert.ok(src.includes("{value:'',label:tr('task_decision.local')}")&&src.includes("mode:model?'ai':'local'"))
 assert.ok(css.includes('grid-template-areas:"schedules models" "activity activity"'))
})
test('upward menu and right-to-up arrow are isolated to the opted-in picker',()=>{
 assert.ok(css.includes('.ka-select-up .ka-select-menu{top:auto;bottom:calc(100% + 4px)'))
 assert.ok(css.includes('.ka-select-up .ka-select-arrow svg{transform:rotate(0)}'))
 assert.ok(css.includes('.ka-select-up .ka-select-trigger[aria-expanded="true"] .ka-select-arrow svg{transform:rotate(-90deg)}'))
 assert.match(workspace,/ka-task-model-section\{[^}]*overflow:visible/)
})
test('existing route record shows actual audit source, judge and cost, without reconstructing unknown history',()=>{
 assert.ok(src.includes("status=audit.status||(d.selection_source==='ai_form_decision'?'ai':'')"))
 assert.ok(src.includes('audit.judge_provider,audit.judge_model'))
 assert.ok(src.includes('audit.input_tokens+audit.output_tokens'))
})
