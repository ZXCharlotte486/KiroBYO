"""Read-only, lazy RSI stage projection. No extra KiroCrew runtime or host writes."""
from __future__ import annotations
from pathlib import Path
from typing import Any
from . import rsi_extension
from ..paths import use_app_home

def snapshot(home: Path) -> dict[str, Any]:
    """Lazy, read-only Gaia workspace. Crew owns permissions and task execution.

    No Gaia import or private-ledger touch occurs for an inactive extension.
    This App-only projection has no authorization or quality-certification role.
    """
    with use_app_home(home):
        plugin = rsi_extension.status(home)
        identity = {name: plugin.get(name) for name in ('installed', 'enabled', 'version')}
        if not plugin['enabled']:
            return {'schema': 1, 'plugin': identity, 'stages': {}, 'lineage': [],
                    'automatic_execution': False, 'quality_proof': False}
        module = rsi_extension.views_module()
        if module is None:
            raise ValueError('Gaia is disabled; no RSI data may be loaded')
        view = module.evidence_lineage_view()
        if not isinstance(view, dict) or view.get('schema') != 1:
            raise ValueError('Unsupported Gaia evidence view')
        stages = view.get('stages')
        if not isinstance(stages, dict) or not all(isinstance(stages.get(k), dict)
                for k in ('V1', 'V2', 'SV', 'SSV', 'RESEARCH', 'CORE_EXECUTION')):
            raise ValueError('Incomplete Gaia evidence view')
        # Reuse Core's *existing* bounded trace, never establish another ledger.
        # These are local, unsigned observations; the private Gaia SV/SSV
        # records and their authorization checks remain completely untouched.
        from .rsi_execution_evidence import snapshot as core_trace_snapshot
        digest = getattr(module, 'execution_trace_digest_v1', None)
        combined_stages = dict(stages)
        if callable(digest):
            combined_stages['CORE_EXECUTION'] = core_trace_snapshot(home, digest)
        lineage = list(view.get('lineage', [])[:8])
        if combined_stages['CORE_EXECUTION'].get('status') == 'core_trace_unattested':
            lineage = [
                {**edge, 'relation': 'local unsigned Core event metadata only; not SV/SSV eligible'}
                if edge.get('from') == 'CORE_EXECUTION' else edge
                for edge in lineage if isinstance(edge, dict)
            ]
        # Existing bounded, aggregate-only stage projections: no raw run IDs,
        # prompts, tool arguments, personal identifiers, or new Crew gateways.
        return {'schema': 1, 'plugin': identity, 'stages': combined_stages,
                'lineage': lineage,
                'automatic_execution': False, 'quality_proof': False}




def _enabled_gaia(home: Path) -> None:
    if not rsi_extension.status(home).get('enabled'):
        raise ValueError('Gaia must be explicitly enabled for RSI research')


def detail(home: Path, stage: str) -> dict[str, Any]:
    """Stage-specific, lazy and bounded evidence. No Crew/production writes."""
    if not isinstance(stage, str) or stage not in {'V2', 'SV', 'SSV', 'RESEARCH'}:
        raise ValueError('unknown RSI workbench stage')
    with use_app_home(home):
        _enabled_gaia(home)
        if stage == 'V2':
            # Reuse the one Core learned-tiers state. Speed is not task quality.
            from ..learned_tiers import LearnedTierStore
            tiers = LearnedTierStore()
            rows = [{'provider_id': provider, 'model_id': model, 'tier': item.tier,
                     'samples': item.samples, 'updated_at': item.updated_at}
                    for (provider, model), item in sorted(tiers.all_learned().items())[:40]]
            audit = [{key: event.get(key) for key in
                      ('timestamp', 'provider_id', 'model_id', 'from', 'to', 'samples')}
                     for event in tiers.recent_audit(25) if isinstance(event, dict)]
            return {'stage': stage, 'tiers': rows, 'audit': audit,
                    'quality_proof': False, 'readonly': True}
        views = rsi_extension.views_module()
        if views is None:
            raise ValueError('Gaia research view unavailable')
        if stage == 'RESEARCH':
            research_module = rsi_extension.research_module()
            supported = bool(research_module and callable(getattr(
                research_module.RSIResearchStore, 'review_plan', None)))
            return {'stage': stage, **views.research_drafts_view(),
                    'human_plan_assessment_supported': supported,
                    'authority': 'non_attested_research_triage_only'}
        if stage == 'SV':
            evidence = views.evaluation_view()
            return {'stage': stage, 'suites': evidence.get('suites', [])[-35:],
                    'pair_task_identity_verified': False,
                    'reviewer_identity_attested': False, 'readonly': True}
        ledger_module = rsi_extension.gaia_module()
        if ledger_module is None:
            raise ValueError('Gaia governance view unavailable')
        evidence = ledger_module.GaiaLedger().snapshot()
        return {'stage': stage,
                'proposals': [{key: row.get(key) for key in
                               ('id', 'provider_id', 'model_id', 'status', 'expires_at', 'kind')}
                              for row in evidence.get('proposals', [])[:30]],
                'approved_roles': [{key: row.get(key) for key in
                                    ('provider_id', 'model_id', 'tier', 'expires_at')}
                                   for row in evidence.get('approved_roles', [])[:30]],
                'suspended_roles': evidence.get('suspended_roles', [])[:20],
                'approval_available_via_app': False,
                'actor_identity_attested': False, 'readonly': True}


def propose_research(home: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Human/AI-origin idea, never a command to execute or change a tier."""
    import uuid
    if not isinstance(body, dict) or set(body) != {
            'hypothesis', 'metric', 'falsification', 'target_module'}:
        raise ValueError('invalid research plan fields')
    with use_app_home(home):
        _enabled_gaia(home)
        research = rsi_extension.research_module()
        if research is None:
            raise ValueError('Gaia research module unavailable')
        return research.RSIResearchStore().propose(
            'operator-' + uuid.uuid4().hex, hypothesis=body['hypothesis'],
            metric=body['metric'], falsification=body['falsification'],
            target_module=body['target_module'])


def assess_research(home: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Non-authoritative plan triage. Never calls GaiaLedger.review/decide."""
    if not isinstance(body, dict) or set(body) != {'proposal_id', 'decision', 'note'}:
        raise ValueError('invalid research assessment fields')
    with use_app_home(home):
        _enabled_gaia(home)
        research = rsi_extension.research_module()
        if research is None or not callable(getattr(research.RSIResearchStore, 'review_plan', None)):
            raise ValueError('Installed Gaia plugin lacks research assessments; update Gaia.zip')
        return research.RSIResearchStore().review_plan(
            body['proposal_id'], decision=body['decision'], note=body['note'])
