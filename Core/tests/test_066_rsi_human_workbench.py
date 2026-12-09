"""RSI human participation is research triage, not an authorization bypass."""
from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from kiro_byo.governance import rsi_extension, rsi_workspace
from kiro_byo.paths import use_app_home

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / 'Core'


def _install(home):
    root = ROOT / 'Gaia'
    if not (root / "manifest.json").is_file():
        import pytest
        pytest.skip("private Gaia source not distributed publicly")
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    out = BytesIO()
    with ZipFile(out, 'w') as z:
        for file in ['manifest.json', *sorted(manifest['files'])]:
            z.write(root / file, arcname=file)
    with use_app_home(home):
        rsi_extension.install(out.getvalue(), home)
        rsi_extension.set_enabled(True, home)


PLAN = {'hypothesis': 'A lower fallback budget may reduce failed tasks',
        'metric': 'Compare task failure rate on a fixed paired suite',
        'falsification': 'Candidate is no better or regresses on held-out tasks',
        'target_module': 'Dyna'}


def test_disabled_gaia_never_loads_research_or_creates_state(tmp_path, monkeypatch):
    def forbidden():
        raise AssertionError('should never load disabled plugin')
    monkeypatch.setattr(rsi_extension, 'research_module', forbidden)
    with pytest.raises(ValueError, match='explicitly enabled'):
        rsi_workspace.propose_research(tmp_path, PLAN)
    with pytest.raises(ValueError, match='explicitly enabled'):
        rsi_workspace.detail(tmp_path, 'RESEARCH')
    with pytest.raises(ValueError, match='unknown RSI'):
        rsi_workspace.detail(tmp_path, 'INVALID')
    assert not (tmp_path / 'data').exists()


def test_operator_research_plan_and_assessment_are_append_only_and_non_authoritative(tmp_path):
    _install(tmp_path)
    with use_app_home(tmp_path):
        created = rsi_workspace.propose_research(tmp_path, PLAN)
        assert created['status'] == 'proposal_only'
        assert created['execution'] == 'none'
        assert created['approval'] == 'none'
        before = rsi_workspace.detail(tmp_path, 'RESEARCH')
        assert before['draft_count'] == 1
        assert before['human_plan_assessment_supported'] is True
        assert before['drafts'][0]['plan_assessment_count'] == 0
        note = rsi_workspace.assess_research(tmp_path, {
            'proposal_id': created['id'], 'decision': 'ready_for_evaluation',
            'note': 'Please test the predefined held-out dataset first.'})
        assert note['actor'] == 'local_operator_not_authenticated'
        assert note['authority'] == 'research_triage_only'
        assert not note['production_effect']
        rsi_workspace.assess_research(tmp_path, {
            'proposal_id': created['id'], 'decision': 'needs_evidence',
            'note': 'Need reproducible task-level quality evidence.'})
        after = rsi_workspace.detail(tmp_path, 'RESEARCH')
        assert after['drafts'][0]['plan_assessment_count'] == 2
        assert after['drafts'][0]['last_plan_assessment']['decision'] == 'needs_evidence'
        assert after['drafts'][0]['status'] == 'proposal_only'
        assert after['controls']['plan_reviews_are_sv_ssv_evidence'] is False
        assert after['controls']['actor_identity_attested'] is False
        assert not (tmp_path / 'data/rsi/gaia.json').exists()
        assert not (tmp_path / 'data/rsi/evals.json').exists()
        assert not (tmp_path / 'data/routing').exists()
        assert rsi_workspace.detail(tmp_path, 'SSV')['approved_roles'] == []
        assert rsi_workspace.detail(tmp_path, 'SV')['suites'] == []


def test_bad_fields_immutable_drafts_and_reviews_do_not_corrupt_history(tmp_path):
    _install(tmp_path)
    with use_app_home(tmp_path):
        created = rsi_workspace.propose_research(tmp_path, PLAN)
        bad_plan = {**PLAN, 'target_module': 'Gateway'}
        for bad in (bad_plan, {**PLAN, 'metric': 'x'},
                    {**PLAN, 'target_module': []},
                    {**PLAN, 'extra': 'override'},
                    {**PLAN, 'hypothesis': 'hello\nAPI_KEY=123'}):
            with pytest.raises(ValueError):
                rsi_workspace.propose_research(tmp_path, bad)
        for bad in ({'proposal_id': created['id'], 'decision': 'approve', 'note': 'Looks good'},
                    {'proposal_id': created['id'], 'decision': [], 'note': 'Looks good'},
                    {'proposal_id': 'unknown', 'decision': 'needs_evidence', 'note': 'Looks good'},
                    {'proposal_id': created['id'], 'decision': 'needs_evidence', 'note': 'bad'},
                    {'proposal_id': created['id'], 'decision': 'needs_evidence', 'note': 'valid note', 'approve': True}):
            with pytest.raises(ValueError):
                rsi_workspace.assess_research(tmp_path, bad)
        assert rsi_workspace.detail(tmp_path, 'RESEARCH')['draft_count'] == 1
        assert rsi_workspace.detail(tmp_path, 'RESEARCH')['drafts'][0]['plan_assessment_count'] == 0
        from kiro_byo.governance import rsi_extension
        store = rsi_extension.research_module().RSIResearchStore()
        with pytest.raises(ValueError, match='immutable'):
            store.propose(created['id'], hypothesis=PLAN['hypothesis'],
                          metric=PLAN['metric'], falsification=PLAN['falsification'])
        rsi_extension.set_enabled(False, tmp_path)
        with pytest.raises(ValueError, match='enabled'):
            rsi_workspace.assess_research(tmp_path, {'proposal_id': created['id'],
                'decision': 'needs_evidence', 'note': 'Additional evidence required.'})
        rsi_extension.set_enabled(True, tmp_path)
        assert rsi_workspace.detail(tmp_path, 'RESEARCH')['draft_count'] == 1


def test_v2_reuses_real_core_learned_tiers_and_sv_reuses_existing_suite(tmp_path):
    _install(tmp_path)
    with use_app_home(tmp_path):
        # Existing Core storage, not an invented Gaia routing data set.
        path = tmp_path / 'data/routing/learned_tiers.json'
        path.parent.mkdir(parents=True)
        import time
        path.write_text(json.dumps({'tiers': {'prov\tmodel': {
            'tier': 'fast', 'updated_at': time.time(), 'samples': 50, 'reason': 'operational_only'}},
            'audit': [{'timestamp': time.time(), 'provider_id': 'prov', 'model_id': 'model',
                       'from': 'balanced', 'to': 'fast', 'samples': 50}]}), encoding='utf-8')
        v2 = rsi_workspace.detail(tmp_path, 'V2')
        assert v2['tiers'][0]['tier'] == 'fast'
        assert v2['tiers'][0]['samples'] == 50
        assert v2['audit'][0]['to'] == 'fast'
        assert not v2['quality_proof']
        module = rsi_extension.evals_module()
        module.RSIEvalStore().create_suite('paired-suite', 'baseline-v1', 'candidate-v2')
        sv = rsi_workspace.detail(tmp_path, 'SV')
        assert sv['suites'][0]['suite_id'] == 'paired-suite'
        assert sv['suites'][0]['paired_cases'] == 0
        assert sv['pair_task_identity_verified'] is False
        assert sv['reviewer_identity_attested'] is False
        assert not rsi_workspace.detail(tmp_path, 'SSV')['approval_available_via_app']


def test_research_ui_routes_are_opt_in_no_crew_duplicate_authority():
    src = (CORE / 'ui/index.mjs').read_text(encoding='utf-8')
    routes = (CORE / 'backend/routes.py').read_text(encoding='utf-8')
    assert "const rsiPage=section==='rsi'?h(RsiWorkspace):null" in src
    assert "api('/rsi/insights')" in src
    for piece in ("/rsi/workbench/${selected}", "api('/rsi/workbench/RESEARCH')",
                  "api('/rsi/research/proposals'", "api('/rsi/research/assessments'"):
        assert piece in src
    for route in ('AppRoute("GET", "/rsi/workbench/{stage}"',
                  'AppRoute("POST", "/rsi/research/proposals"',
                  'AppRoute("POST", "/rsi/research/assessments"'):
        assert route in routes
    assert 'GaiaLedger().decide' not in routes
    assert 'GaiaLedger().review' not in routes
    assert 'GaiaLedger().rollback' not in routes
    assert 'automatic_execution\': False' in (CORE / 'src/kiro_byo/governance/rsi_workspace.py').read_text()


def test_old_gaia_without_plan_assessment_is_reported_as_upgrade_needed(tmp_path, monkeypatch):
    _install(tmp_path)
    with use_app_home(tmp_path):
        original = rsi_extension.research_module()
    class LegacyStore(original.RSIResearchStore):
        review_plan = None
    class LegacyModule:
        RSIResearchStore = LegacyStore
    monkeypatch.setattr(rsi_extension, 'research_module', lambda: LegacyModule)
    with use_app_home(tmp_path):
        assert rsi_workspace.detail(tmp_path, 'RESEARCH')['human_plan_assessment_supported'] is False
        with pytest.raises(ValueError, match='update Gaia.zip'):
            rsi_workspace.assess_research(tmp_path, {'proposal_id': 'any',
                'decision': 'needs_evidence', 'note': 'Need extra independent evidence'})
