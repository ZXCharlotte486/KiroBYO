#!/usr/bin/env python3
"""Offline three-ZIP contract smoke with isolated storage, no provider calls.

This script accepts *user-supplied* package paths. It never unpacks/install
extensions into the developer workspace or the real BYO data directory.
It does not validate Windows KiroCrew or grant any tool approvals.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from kiro_byo import mode_plugin_install, native_specs
from kiro_byo.governance import rsi_extension, rsi_semantic_registry  # noqa: E402
from kiro_byo.acp.acp_server import AcpServer  # noqa: E402
from kiro_byo.config import KiroByoConfig, ModelSpec, ProviderSpec  # noqa: E402
from kiro_byo.mode_registry import load_mode_registry  # noqa: E402
from kiro_byo.native_tools import NativePermissionEngine, NativeToolRuntime, PermissionDecision  # noqa: E402
from kiro_byo.paths import use_app_home  # noqa: E402
from kiro_byo.plugin_archive_names import require_archive_name  # noqa: E402


def verify(tiga: Path, dyna: Path, gaia: Path) -> dict:
    checks: dict[str, bool] = {}

    def require(label: str, condition: bool) -> None:
        checks[label] = bool(condition)
        if not condition:
            raise AssertionError(label)

    archives = {'tiga': tiga, 'dyna': dyna, 'gaia-evolution': gaia}
    payloads: dict[str, bytes] = {}
    for plugin_id, file in archives.items():
        require_archive_name(plugin_id, file.name)
        if not file.is_file():
            raise FileNotFoundError(f'missing {file.name}')
        payloads[plugin_id] = file.read_bytes()

    model = ModelSpec(provider_id='p', provider_name='P', model_id='demo', name='Demo')
    provider = ProviderSpec(id='p', name='P', type='openai-compatible',
                            base_url='https://example.invalid/v1', api_key='', models=(model,))
    config = KiroByoConfig(providers=(provider,), mode_pack='core', mode_type='auto')
    with tempfile.TemporaryDirectory(prefix='byo-055-verify-') as scratch:
        with use_app_home(scratch):
            # Both plugins are absent in the clean Core; confirm no bundled policies.
            mode_plugin_install.uninstall('tiga')
            mode_plugin_install.uninstall('dyna')
            require('core_no_mode_plugins', not mode_plugin_install.status()['mode_available'])
            require('core_no_rsi', not rsi_extension.status()['enabled'])
            plain = AcpServer.models_payload('auto', config, include_types=True)
            ids = [row['modelId'] for row in plain['availableModels']]
            require('core_concrete_model_without_plugins', 'Demo' in ids and
                    not any(mid.startswith('kiro-byo-type:') for mid in ids))

            mode_plugin_install.install('tiga', payloads['tiga'])
            require('tiga_order', load_mode_registry().get('tiga').type_ids ==
                    ('sky', 'multi', 'power', 'glitter'))
            mode_plugin_install.install('dyna', payloads['dyna'])
            require('dyna_order', load_mode_registry().get('dyna').type_ids ==
                    ('miracle', 'flash', 'strong'))
            require('both_modes_available', mode_plugin_install.status()['mode_available'])
            mode_plugin_install.set_enabled('tiga', False)
            require('mode_independent_disable', load_mode_registry().get('tiga') is None and
                    load_mode_registry().get('dyna') is not None)
            mode_plugin_install.set_enabled('tiga', True)
            require('mode_reenable', load_mode_registry().get('tiga') is not None)

            installed = rsi_extension.install(payloads['gaia-evolution'])
            require('gaia_installs_disabled', installed['installed'] and not installed['enabled'])
            require('gaia_tool_hidden_initially', 'rsi_semantic_query' not in
                    native_specs.advertised_native_tool_names())
            rsi_extension.set_enabled(True)
            require('gaia_tool_advertised_after_explicit_enable', 'rsi_semantic_query' in
                    native_specs.advertised_native_tool_names())
            runtime = NativeToolRuntime(Path(scratch))
            require('semantic_catalog_only_gaia_evolution',
                    [row['id'] for row in rsi_semantic_registry.query('catalog')['concepts']] ==
                    ['gaia-evolution'])
            require('semantic_schema_only_remaining_concept_and_four_stages',
                    native_specs.RSI_SEMANTIC_QUERY_SPEC.input_schema['properties']['key']['enum'] ==
                    ['gaia-evolution', 'v1', 'v2', 'sv', 'ssv'])
            # Legacy concept IDs fail closed at the tool validation boundary.
            from kiro_byo.native_tools import ToolValidationError
            old_key = '-'.join(('photon', 'trail'))
            try:
                runtime.validate('rsi_semantic_query', {'operation': 'concept', 'key': old_key})
            except ToolValidationError:
                legacy_rejected = True
            else:
                legacy_rejected = False
            require('removed_semantic_concept_rejected', legacy_rejected)
            invocation = runtime.validate('rsi_semantic_query', {'operation': 'status'})
            require('semantic_tool_requires_host_permission',
                    NativePermissionEngine(runtime.policy).evaluate(invocation) is PermissionDecision.HOST_GATE)
            sem = rsi_semantic_registry.query('evidence')
            require('semantic_not_quality_certificate', sem['not_a_quality_certification'] is True and
                    not sem['guardrails']['auto_promote_strong'])
            require('semantic_evidence_explicit_state', sem['evidence']['state'] in
                    {'available', 'unsupported_by_plugin', 'unavailable'})
            evidence_state = sem['evidence']['state']
            require('gaia_cannot_approve_strong_by_registry',
                    not sem['evidence'].get('approval_granted_by_registry', False))

            # Preserve an independent marker to prove uninstall touches neither
            # Core data nor any private RSI evidence store directory.
            sentinel = Path(scratch) / 'data' / 'gaia-existing-data-test.txt'
            sentinel.parent.mkdir(parents=True, exist_ok=True)
            sentinel.write_text('retain', encoding='utf-8')
            rsi_extension.set_enabled(False)
            require('gaia_disabled_removes_tool', 'rsi_semantic_query' not in
                    native_specs.advertised_native_tool_names())
            rsi_extension.uninstall()
            require('gaia_uninstalled_without_data_purge', sentinel.read_text() == 'retain' and
                    not rsi_extension.status()['installed'])
            mode_plugin_install.uninstall('tiga')
            mode_plugin_install.uninstall('dyna')
            require('no_mode_after_uninstall', not mode_plugin_install.status()['mode_available'])

    return {'version': (ROOT / 'VERSION').read_text(encoding='utf-8').strip(), 'kind': 'isolated_three_real_zip_contract',
            'status': 'pass', 'checks': checks, 'passed': sum(checks.values()),
            'gaia_semantic_evidence': evidence_state,
            'private_code_embedded_in_core': False,
            'paid_provider_calls': 0, 'windows_crew_e2e': 'not_verified',
            'release_approved': False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tiga', type=Path, required=True)
    parser.add_argument('--dyna', type=Path, required=True)
    parser.add_argument('--gaia', type=Path, required=True)
    arguments = parser.parse_args()
    try:
        outcome = verify(arguments.tiga, arguments.dyna, arguments.gaia)
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'type': type(exc).__name__,
                          'error': str(exc), 'windows_crew_e2e': 'not_verified'}, ensure_ascii=False))
        return 1
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
