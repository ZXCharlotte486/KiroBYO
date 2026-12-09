"""Provider-neutral account-status facade for the management UI.

Account-specific endpoints and projections are owned by this package,
separate from the inference protocol layer.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
import urllib.error
import urllib.request
from typing import Any

from ..credential_store import CredentialStore
from .resolver import query_account_status, _base_result
from .queries import host_of


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch_json(endpoint: str, api_key: str, *, timeout_seconds: float, raw_auth: bool = False, auth_style: str = "bearer", team_selectors: tuple[str, str] | None = None) -> tuple[dict[str, Any] | None, str]:
    headers = {"Accept": "application/json"}
    if auth_style == "anthropic_analytics":
        from urllib.parse import urlsplit
        if host_of(endpoint) != "api.anthropic.com" or urlsplit(endpoint).path not in ("/v1/organizations/analytics/usage", "/v1/organizations/analytics/cost"):
            return None, "Unsupported analytics endpoint."
        headers.update({"x-api-key": api_key, "anthropic-version": "2026-10-21", "anthropic-beta": "analytics-usage-cost-2026-08-24"})
    else:
        headers["Authorization"] = api_key if raw_auth else f"Bearer {api_key}"
    if team_selectors is not None:
        # Restrict team selectors to the exact same-origin monitoring route.
        if endpoint not in {f"https://{host}/api/monitor/usage/quota/limit?type=2" for host in ("open.bigmodel.cn", "api.z.ai")}:
            return None, "Unsupported team quota endpoint."
        headers.update({"Bigmodel-Organization": team_selectors[0], "Bigmodel-Project": team_selectors[1]})
    return _request_json(endpoint, headers=headers, timeout_seconds=timeout_seconds)


def _request_json(endpoint, *, headers, timeout_seconds, data=None):
    try:
        request = urllib.request.Request(endpoint, headers=headers, data=data, method="POST" if data is not None else "GET")
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=timeout_seconds) as response:
            payload = response.read(2_000_001)
            if len(payload) > 2_000_000:
                return None, "账户响应超出大小限制。"
    except urllib.error.HTTPError as exc:
        return None, f"账户查询失败：HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeError):
        return None, "账户查询连接失败。"
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "账户接口返回了无效 JSON。"
    if not isinstance(data, dict):
        return None, "账户接口返回了无法识别的数据结构。"
    return data, ""


def account_status_for_provider(
    provider: dict[str, Any],
    store: CredentialStore,
    *,
    timeout_seconds: float = 8.0,
) -> dict[str, Any]:
    result = query_account_status(
        provider,
        store,
        timeout_seconds=timeout_seconds,
        fetch_json=_fetch_json,
    )
    from .reports import enrich
    result = enrich(provider, store, result, _fetch_json, timeout_seconds=timeout_seconds, request_json=_request_json)
    if provider.get("preset_id") in ("hunyuan", "qwen", "qwen-tokenplan", "volcengine", "qianfan"):
        from . import alibaba, tencent, volcengine, baidu
        adapter = {"hunyuan": tencent, "volcengine": volcengine, "qianfan": baidu}.get(provider.get("preset_id"), alibaba)
        hosts = ({"tokenhub.tencentmaas.com"} if adapter is tencent else
                 adapter.HOSTS if adapter in (volcengine, baidu) else alibaba.PAYG_HOSTS | alibaba.TEAM_HOSTS)
        if host_of(provider.get("base_url", "")) not in hosts:
            return result
        from .reports import authorization_entry
        entry = authorization_entry(provider)
        facts = adapter.query(provider, entry, store, _request_json, timeout_seconds)
        if facts is not None:
            import time
            result.update(facts, state="ok", query_capability="account", source=facts.get("source", "official"), updated_at=time.time(), note="", management_status="configured")
            result["features"] = [name for name, field in (("balance", "balances"), ("quota", "quotas"), ("team_seats", "team_seat_groups"), ("billing", "official_reports")) if result.get(field)]
        elif entry is not None:
            result.update(management_status="query_failed", report_errors=["cloud-account"])
        else:
            result["management_status"] = "authorization_required"
    from . import cloud_billing
    if cloud_billing.kind_for(provider):
        from .reports import authorization_entry
        entry = authorization_entry(provider)
        facts = cloud_billing.query(provider, entry, store, _request_json, timeout_seconds)
        if facts is not None:
            result.update(facts, state="ok", query_capability="account", source="official", note="", management_status="configured")
            result["features"] = ["billing"]
        elif isinstance(entry, dict) and entry.get("allow_paid_queries") is True:
            result.update(management_status="query_failed", report_errors=["cloud-billing"])
        else:
            result["management_status"] = "authorization_required"
    return result


def account_statuses(
    providers: list[dict[str, Any]],
    store: CredentialStore,
    *,
    timeout_seconds: float = 8.0,
) -> list[dict[str, Any]]:
    # Account endpoints can each wait for network timeouts. Parallelise only
    # when the user opens Accounts; never block Gateway startup or probe from
    # the global /status route. map() preserves the provider display order.
    # Keep concurrency bounded and the existing endpoint/credential whitelist.
    if not providers:
        return []
    def inspect(provider: dict[str, Any]) -> dict[str, Any]:
        try:
            return account_status_for_provider(provider, store, timeout_seconds=timeout_seconds)
        except Exception:
            row = _base_result(provider)
            row.update(state="error", note="账户查询失败。")
            return row
    with ThreadPoolExecutor(max_workers=min(4, len(providers)), thread_name_prefix="byo-account-read") as pool:
        futures = [pool.submit(copy_context().run, inspect, provider) for provider in providers]
        return [future.result() for future in futures]


def account_status_payload(providers: list[dict[str, Any]], accounts: list[dict[str, Any]]) -> dict[str, Any]:
    """Shared legacy management response; no secrets and no account probes."""
    if accounts:
        from .usage import local_usage_snapshot
        local = local_usage_snapshot([row.get("provider_id") for row in accounts])
        usage = local["usage"]
        accounts = [{**row, "local_usage": usage.get(row.get("provider_id"), {"source": "retained_trace", "recording_enabled": False})} for row in accounts]
    return {
        "accounts": accounts,
        **({"local_usage_revision": local["revision"], "local_usage_unstable": local["unstable"]} if accounts else {}),
        "providers": [
            {
                "id": str(row.get("id") or ""),
                "name": str(row.get("name") or row.get("id") or ""),
                "base_url": str(row.get("base_url") or ""),
            }
            for row in providers
        ],
        "summary": {
            "configured_providers": len(providers),
            "capable_providers": sum(row.get("query_capability") != "unsupported" for row in accounts),
            "ok": sum(1 for row in accounts if row.get("state") == "ok"),
            "errors": sum(1 for row in accounts if row.get("state") == "error"),
        },
    }
