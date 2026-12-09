"""Offline contract test for the model-name safety net.

Not a live Crew/provider or Windows verification. Proves that the per-session
model catalogue always contains a named row for currentModelId, so the host
0.14 model chip / title resolve a display name instead of the raw wire id.
"""
from types import SimpleNamespace

from kiro_byo.config import KiroByoConfig, ModelSpec, ProviderSpec
from kiro_byo.acp.acp_server import AcpServer


def _config():
    model = ModelSpec('local', 'Local', 'test-model', 'Test model')
    provider = ProviderSpec('local', 'Local', 'openai-compatible', 'http://127.0.0.1:1/v1', '', (model,))
    return KiroByoConfig((provider,))


def test_background_current_type_keeps_named_row(monkeypatch):
    """A background session whose current model is a Type keeps include_types=True,
    so currentModelId stays the Type id; the background filter then drops that
    row, and the safety net must re-add it with its display name.

    (Knowledge sessions use include_types=False and normalize a Type current to
    'auto', so the raw-wire-id symptom cannot arise there.)"""
    cfg = _config()
    monkeypatch.setattr(
        AcpServer, '_type_model_entries',
        classmethod(lambda cls, c: [('kiro-byo-type:tiga:multi', 'Tiga — Multi', 'desc')]),
    )
    monkeypatch.setattr(AcpServer, '_is_kirocrew_background_session', classmethod(lambda cls, s: True))
    # Background filter keeps only explicit_background_model ids; force it to
    # drop the Type row so the net must restore it for naming.
    import kiro_byo.acp.acp_server as mod
    monkeypatch.setattr(mod, 'explicit_background_model', lambda v: '')
    session = SimpleNamespace(
        agent=SimpleNamespace(agent_id='kirocrew-lite'),
        model='kiro-byo-type:tiga:multi',
    )
    payload = AcpServer._session_models_payload(session, cfg)
    current = payload['currentModelId']
    assert current == 'kiro-byo-type:tiga:multi'
    row = next((r for r in payload['availableModels'] if r['modelId'] == current), None)
    assert row is not None, 'current model row must be present for host naming'
    assert row['name'] == 'Tiga — Multi'
    assert 'kiro-byo-type' not in row['name']


def test_background_current_concrete_keeps_named_row(monkeypatch):
    """A background session filtered to its pinned model still names the row."""
    cfg = _config()
    monkeypatch.setattr(AcpServer, '_is_kirocrew_background_session', classmethod(lambda cls, s: True))
    # Background filter keeps only explicit_background_model ids; force it to
    # drop everything so the safety net must re-add the current concrete model.
    import kiro_byo.acp.acp_server as mod
    monkeypatch.setattr(mod, 'explicit_background_model', lambda v: '')
    session = SimpleNamespace(
        agent=SimpleNamespace(agent_id='kirocrew-lite'),
        model='Test model',
    )
    payload = AcpServer._session_models_payload(session, cfg)
    current = payload['currentModelId']
    row = next((r for r in payload['availableModels'] if r['modelId'] == current), None)
    assert row is not None
    assert row['name'] == 'Test model'


def test_safety_net_does_not_duplicate_when_present():
    """When the current row already exists, the net adds nothing (regression)."""
    cfg = _config()
    session = SimpleNamespace(
        agent=SimpleNamespace(agent_id='kirocrew-knowledge'),
        model='Test model',
    )
    payload = AcpServer._session_models_payload(session, cfg)
    ids = [r['modelId'] for r in payload['availableModels']]
    assert ids == ['auto', 'Test model']
    assert ids.count('Test model') == 1
