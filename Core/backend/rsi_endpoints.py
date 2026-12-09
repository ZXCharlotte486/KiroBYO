"""On-demand Gaia/RSI HTTP handlers, separate from the KiroCrew Gateway routes.

Imported only when an RSI endpoint is called; permission enforcement, request
invalidation and error handling remain in routes.guarded. Nothing here changes
production approval, policy overlays or Agent scheduling.
"""
from __future__ import annotations

import asyncio
from typing import Any
from aiohttp import web

async def get_rsi_plugin(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """One local Gaia RSI ZIP; nothing resembling a general plugin manager."""
    from ..src.kiro_byo.governance import rsi_extension
    home = await app_home(ctx)
    return ok(await asyncio.to_thread(rsi_extension.status, home))


async def get_rsi_insights(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """Opt-in Settings page only; never polled from Crew/Gateway startup."""
    home = await app_home(ctx)
    from ..src.kiro_byo.governance import rsi_workspace
    return ok(await asyncio.to_thread(rsi_workspace.snapshot, home))


async def get_rsi_workbench(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """Explicitly opened stage details only; no automatic gateway polling."""
    from ..src.kiro_byo.governance import rsi_workspace
    home = await app_home(ctx)
    stage = str(request.match_info.get('stage') or '')
    return ok(await asyncio.to_thread(rsi_workspace.detail, home, stage))


async def _rsi_limited_json(request: web.Request) -> dict[str, Any]:
    if request.content_type != 'application/json':
        raise ValueError('JSON content type is required')
    body = await request.content.read(4097)
    if len(body) > 4096 or not request.content.at_eof():
        raise ValueError('RSI request is too large')
    import json
    data = json.loads(body.decode('utf-8'))
    if not isinstance(data, dict):
        raise ValueError('JSON object required')
    return data


async def post_rsi_research(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """App-local research plan only, NOT an authenticated approval."""
    from ..src.kiro_byo.governance import rsi_workspace
    body = await _rsi_limited_json(request)
    home = await app_home(ctx)
    return ok(await asyncio.to_thread(rsi_workspace.propose_research, home, body))


async def post_rsi_research_review(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """Unattested review notes: never enter SV/SSV authorization paths."""
    from ..src.kiro_byo.governance import rsi_workspace
    body = await _rsi_limited_json(request)
    home = await app_home(ctx)
    return ok(await asyncio.to_thread(rsi_workspace.assess_research, home, body))


async def get_rsi_pipeline(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """On-demand observations only; never evaluated in startup/status paths."""
    from ..src.kiro_byo.governance import rsi_pipeline
    home = await app_home(ctx)
    page = str(request.match_info.get('page') or '')
    functions = {'overview': rsi_pipeline.overview, 'forms': rsi_pipeline.forms,
                 'profiles': rsi_pipeline.profiles, 'digest': rsi_pipeline.digest,
                 'candidates': rsi_pipeline.candidates, 'dashboard': rsi_pipeline.dashboard}
    if page not in functions:
        raise ValueError('unsupported RSI observation page')
    return ok(await asyncio.to_thread(functions[page], home))


async def post_rsi_candidate_import(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """Records one local, unapproved research candidate; no production mutation."""
    from ..src.kiro_byo.governance import rsi_pipeline
    body = await _rsi_limited_json(request)
    home = await app_home(ctx)
    return ok(await asyncio.to_thread(rsi_pipeline.import_candidate, home, body))


async def post_rsi_candidate_observe(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """Explicit zero-Provider offline sensitivity, not a quality/route eval."""
    from ..src.kiro_byo.governance import rsi_pipeline
    body = await _rsi_limited_json(request)
    if set(body) != {'candidate_id'}:
        raise ValueError('candidate_id is required')
    home = await app_home(ctx)
    return ok(await asyncio.to_thread(rsi_pipeline.run_observation, home, body['candidate_id']))


async def get_rsi_ssv(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """Read signed overlay status, or an external-signature challenge."""
    from ..src.kiro_byo.governance import rsi_governance
    home=await app_home(ctx)
    from urllib.parse import parse_qs
    args=parse_qs(request.query_string)
    action=(args.get('action') or [''])[0]
    ident=(args.get('candidate_id') or [''])[0]
    if action or ident:
        return ok(await asyncio.to_thread(rsi_governance.approval_challenge,home,ident,action))
    return ok(await asyncio.to_thread(rsi_governance.status,home))


async def post_rsi_candidate_decision(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    """An App request has no authority: verify an off-device Ed25519 signature."""
    from ..src.kiro_byo.governance import rsi_governance
    body=await _rsi_limited_json(request)
    home=await app_home(ctx)
    try:
        return ok(await asyncio.to_thread(rsi_governance.signed_action,home,body))
    except PermissionError:
        return err(PermissionError('SSV authorization rejected; external signature required'),403)


async def install_rsi_plugin(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    from ..src.kiro_byo.governance import rsi_extension
    from ..src.kiro_byo.plugin_archive_names import require_archive_name
    require_archive_name('gaia-evolution', request.headers.get('X-BYO-Plugin-Filename'))
    home = await app_home(ctx)
    from .plugin_upload import read_bounded_zip
    payload = await read_bounded_zip(
        request, limit=rsi_extension._MAX_UPLOAD,
        too_large='RSI 安装包不能超过 8 MB',
    )
    return ok(await asyncio.to_thread(rsi_extension.install, payload, home))


async def enable_rsi_plugin(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    from ..src.kiro_byo.governance import rsi_extension
    home = await app_home(ctx)
    body = await request.json()
    if not isinstance(body, dict) or type(body.get('enabled')) is not bool:
        raise ValueError('enabled 必须为布尔值')
    return ok(await asyncio.to_thread(rsi_extension.set_enabled, body['enabled'], home))


async def uninstall_rsi_plugin(request: web.Request, ctx: Any, *, app_home, ok, err) -> web.Response:
    from ..src.kiro_byo.governance import rsi_extension
    home = await app_home(ctx)
    return ok(await asyncio.to_thread(rsi_extension.uninstall, home))


