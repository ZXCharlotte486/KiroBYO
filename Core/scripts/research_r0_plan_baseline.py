#!/usr/bin/env python3
"""R0 offline plan probe only: no agents, API calls, or measured quality."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / 'src'))
from kiro_byo.config import KiroByoConfig, ModelSpec, ProviderSpec
from kiro_byo.policy_packs import parse_policy_pack
from kiro_byo.cardinal import mode_router as router

# Prompt fixtures only; expected dependencies are designer labels, not verified outcomes.
CASES = {
 'short': ['你好', '将 12.5 转换为百分数，只输出结果。', 'Translate hello into Chinese.', 'Extract the date from 2026-11-29.', 'Sort 3, 1, 2 ascending.'],
 'sequential': ['修改代码库：先确认接口，再修改调用方，最后运行测试。', 'Inspect schema, migrate database, then update dependent code and verify.', '先读取配置，再根据结果修改唯一入口，最后执行验证。', 'Find the root cause in logs, apply one patch, run regression tests.', '先构建依赖库，再构建应用，再验证安装。'],
 'parallel': ['独立调查三个供应商的公开文档，核实来源并综合对比。', 'Research five independent papers, compare evidence and limitations.', '全面审计代码库的五个独立模块，分别检查安全风险并综合。', 'Compare independent public datasets from three countries and cite sources.', '分别检查互不依赖的性能、可用性、文档与安全问题，汇总证据。'],
 'specialist': ['识别图片中的文字，翻译并提取字段。', 'Read the supplied chart, extract numeric values and summarize.', '分析扫描文档 OCR，提取表格并输出结构化数据。', 'Translate the supplied image text, preserving names and numbers.', 'Inspect an image of a receipt, extract totals and explain discrepancies.'],
 'judgment': ['比较两种架构的长期收益与风险，说明不确定性。', 'Evaluate competing technical explanations without inventing evidence.', '判断何时混合智能优于单模型，分析反例。', 'Assess tradeoffs of two proposed designs and identify missing evidence.', '比较可维护性、成本与风险，提出有条件的决策。'],
 'long_fault': ['检查长任务取消后的资源释放，再恢复未完成步骤并验证。', 'Diagnose a rate-limited long job and resume without duplicate writes.', '审计断电恢复后的状态一致性，避免重复付费请求。', 'Investigate a process crash, recover the durable checkpoint and verify.', '检查后台任务并发故障，按依赖修复和运行完整回归。'],
}

def fixture():
    def model(mid, quality, speed, economy, tasks, tier):
        return ModelSpec(provider_id='synthetic', provider_name='Synthetic', model_id=mid, name=mid,
            task_types=('agent_chat', *tasks), input_modalities=('text','image'), output_modalities=('text',),
            tool_use=True, agent_candidate=True, context_window=131072, reasoning_supported=True,
            effort_supported_levels=('low','medium','high'), routing_tiers=(tier,), routing_quality=quality,
            routing_speed=speed, routing_economy=economy, routing_source='manual', routing_confidence='high')
    return KiroByoConfig(providers=(ProviderSpec(id='synthetic', name='Synthetic', type='openai-compatible',
        base_url='https://no-api.invalid/v1', api_key='', models=(
            model('fast',.65,.9,.9,('translation_summarization',),'fast'),
            model('strong',.95,.5,.4,('code_generation',),'strong'),
            model('specialist',.8,.7,.6,('information_extraction','ocr'),'strong'),)),))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sources = {n:(CORE.parent/n.capitalize()/'policy.json').read_bytes() for n in ('tiga','dyna')}
    packs = {n:parse_policy_pack(json.loads(v)) for n,v in sources.items()}
    rows = []
    with tempfile.TemporaryDirectory(prefix='byo-r0-') as home, patch.dict(os.environ, {'KIRO_BYO_HOME':home}), patch.object(router,'get_policy_pack',packs.get), patch('urllib.request.urlopen',side_effect=AssertionError('network prohibited')):
        config = fixture()
        for category, prompts in CASES.items():
            for i,prompt in enumerate(prompts,1):
                for name,pack in packs.items():
                    for form in pack.policies:
                        d = router.route_model(config,pack=name,policy=form.id,prompt=prompt,history=[],has_image=category=='specialist',tools_required=category in ('sequential','parallel','long_fault'),tools_available=True,use_runtime_evidence=False)
                        assert d is not None
                        p = router.build_execution_plan(d)
                        rows.append(dict(case=f'{category}-{i}',category=category,prompt=prompt,form=f'{name}/{form.id}',model=d.model.model_id,topology=p.topology,roles=[a.role for a in p.agents],workers=len(p.workers),profile=d.signals.task_profile,parallelizability=d.signals.parallelizability,task_intents=list(d.signals.task_intents)))
    counts = {c:dict(Counter('worker_planned' if r['workers'] else 'no_worker_planned' for r in rows if r['category']==c)) for c in CASES}
    result = dict(kind='synthetic_plan_probe_not_task_execution',case_count=30,policy_count=7,rows=len(rows),provider_requests=0,quality=None,cost=None,policy_sha256={n:hashlib.sha256(v).hexdigest() for n,v in sources.items()},summary=counts,plans=rows)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(counts,ensure_ascii=False))
if __name__ == '__main__': main()
