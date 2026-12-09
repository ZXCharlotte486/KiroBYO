"""Crew-owned utility purpose travels out of band, never through prompt text."""
from __future__ import annotations
import ast
from .crew_patch_common import PatchError
from . import crew_background_budget as budget

PROMPT = "src/kiro_crew/acp/session_handle_turn.py"
TITLE = "src/kiro_crew/dashboard/chat_title.py"
OWNERS = (PROMPT, TITLE)
MARK = "# kiro_byo: utility identity v1"

DECL = '@trace_surfaces.rooted(trace_surfaces.TRIGGER_BACKGROUND)\nasync def run_bg_oneliner(\n'
DECL_NEW = MARK + '\n_byo_utility_surface = ContextVar("byo_utility_surface", default="")\n\n\n' + DECL
ARG = '    sel_source: str = "bg_oneliner",\n'
ARG_NEW = ARG + '    byo_surface: str = "",\n'
RUN_CALL = 'return await _run(model)'
RUN_CALL_NEW = 'return await _run_scoped(model)'
FALLBACK = 'return await _run(fallback)'
FALLBACK_NEW = 'return await _run_scoped(fallback)'
BOUNDARY = '    # Set when this turn (or its one fallback retry) was refused as too long for\n'
WRAPPER = """    async def _run_scoped(model_to_use: str | None) -> str:
        token = _byo_utility_surface.set(
            (byo_surface or sel_source) if getattr(session, "backend", "") == "kiro-byo" else ""
        )
        try:
            return await _run(model_to_use)
        finally:
            _byo_utility_surface.reset(token)

"""
WIRE = '        return METHOD_PROMPT, params\n'
WIRE_NEW = """        # kiro_byo: utility identity v1
        if getattr(self._runtime, "acp_backend", "") == "kiro-byo":
            from kiro_crew.llm_helpers_parts.background_turns import _byo_utility_surface
            surface = _byo_utility_surface.get()
            if surface:
                params.setdefault("_meta", {}).setdefault("kiro", {})["byoUtilitySurface"] = surface
        return METHOD_PROMPT, params
"""
TITLE_ARG = '        sel_source="chat_title",\n'
TITLE_NEW = TITLE_ARG + '        byo_surface="chat_title_refresh",  # kiro_byo: utility identity v1\n'


def _one(text, old, new):
    if text.count(old) != 1:
        raise PatchError("Crew utility identity anchor moved")
    return text.replace(old, new, 1)


def _function(text, name):
    nodes = [n for n in ast.parse(text).body if isinstance(n, ast.AsyncFunctionDef) and n.name == name]
    if len(nodes) != 1:
        raise PatchError("Crew utility function moved: " + name)
    return ast.get_source_segment(text, nodes[0]) or ""


def _patch_background_v1(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if MARK not in text and (DECL not in text or BOUNDARY not in text):
        raise PatchError("Crew current utility identity contract missing")
    if MARK in text:
        if text.count(MARK) != 1 or any(text.count(x) != 1 for x in (DECL_NEW, ARG_NEW, RUN_CALL_NEW, FALLBACK_NEW, WRAPPER + BOUNDARY)):
            raise PatchError("partial utility identity patch")
        original = text.replace(DECL_NEW, DECL).replace(ARG_NEW, ARG).replace(RUN_CALL_NEW, RUN_CALL).replace(FALLBACK_NEW, FALLBACK).replace(WRAPPER + BOUNDARY, BOUNDARY)
        if _patch_background_v1(original) != text:
            raise PatchError("utility identity fixed point changed")
        return text
    text = budget.patch_owner(text)
    body = _function(text, 'run_bg_oneliner')
    if 'from contextvars import ContextVar' not in text or 'session.prompt(strip_image_refs(prompt), allow_image=False)' not in body or 'return await _run(fallback)' not in body:
        raise PatchError("Crew utility acquisition/dispatch changed")
    for old, new in ((DECL, DECL_NEW), (ARG, ARG_NEW), (RUN_CALL, RUN_CALL_NEW), (FALLBACK, FALLBACK_NEW), (BOUNDARY, WRAPPER + BOUNDARY)):
        text = _one(text, old, new)
    compile(text, budget.OWNER, 'exec')
    return text


# A separate fixed-point seam, migratable from the 0.10.3 identity-only patch.
TITLE_FAST_MARK = "# kiro_byo: local greeting title v1"
TITLE_FAST_HELPER = r'''# kiro_byo: local greeting title v1
async def _byo_local_greeting_title(state, slot, messages):
    # Only the live BYO harness, not a guessed default or another backend.
    try:
        provider = state.sessions.get_provider(effective_session_key(slot))
        if getattr(getattr(provider, "capabilities", None), "backend", None) != "kiro-byo":
            return ""
    except Exception:
        return ""
    if getattr(slot, "_app", "") or getattr(slot, "linked_session_key", None):
        return ""
    users = [m for m in messages if m.get("role") == "user"]
    if len(users) != 1 or _message_attachment_paths(users[0]):
        return ""
    content = users[0].get("content")
    if not isinstance(content, str) or not re.fullmatch(
        r"(?:hi|hello|hey|你好|您好|嗨|哈喽|哈囉|こんにちは|안녕하세요)[!！。.?？\s]*", content.strip(), re.I
    ):
        return ""
    # Do not replace an already substantial transcript with a greeting label.
    if any(m.get("role") != "user" and m.get("content") for m in messages):
        return ""
    settings = await asyncio.to_thread(_title_call_settings)
    if settings.instructions != DEFAULT_TITLE_INSTRUCTIONS:
        return ""  # Crew's explicit title naming instructions take precedence.
    lang = settings.ui_language.lower().replace("_", "-")
    if lang.startswith(("zh-hant", "zh-tw", "zh-hk", "zh-mo")):
        return "日常問候"
    if lang.startswith("zh"):
        return "日常问候"
    for prefix, title in (("en", "Greeting"), ("ja", "挨拶"), ("ko", "인사")):
        if lang == prefix or lang.startswith(prefix + "-"):
            return title
    if not lang:
        return content.strip().rstrip("!！。.?？").strip()
    return ""


'''
TITLE_FAST_HELPER_V1 = TITLE_FAST_HELPER.replace('    settings = await asyncio.to_thread(_title_call_settings)\n    if settings.instructions != DEFAULT_TITLE_INSTRUCTIONS:\n        return ""  # Crew\'s explicit title naming instructions take precedence.\n    lang = settings.ui_language.lower().replace("_", "-")', '    lang = (await asyncio.to_thread(_ui_language)).lower().replace("_", "-")')
TITLE_AUTO_OLD = '''                title = await _generate_title_via_kiro(
                    state, messages, session_key=effective_session_key(slot)
                )
'''
TITLE_AUTO_NEW = '''                title = await _byo_local_greeting_title(state, slot, messages)
                local_greeting = bool(title)
                if not title:
                    title = await _generate_title_via_kiro(
                        state, messages, session_key=effective_session_key(slot)
                    )
'''
TITLE_SIGNAL_OLD = '''            slot._title_low_signal = _is_low_signal_title(
                summary, messages, slack=is_slack_slot(slot)
            )
            await _persist_title(state, slot, still_current=still_current)
'''
TITLE_SIGNAL_NEW = TITLE_SIGNAL_OLD.replace("= _is_low_signal_title(", "= local_greeting or _is_low_signal_title(")
TITLE_INIT_OLD = "        failed = False\n        try:\n            if user_rate_limit_pauses_background(state.sessions):\n"
TITLE_INIT_NEW = TITLE_INIT_OLD.replace("        failed = False\n", "        failed = False\n        local_greeting = False\n")
# Do not change refresh scheduling: the existing low-signal early refresh can
# still inspect the actual response and update the title if needed.

def _title_fast(text):
    anchor = "async def _maybe_auto_title(state: DashboardState, slot: _ChatSlot) -> None:\n"
    pairs = ((anchor, TITLE_FAST_HELPER + anchor), (TITLE_INIT_OLD, TITLE_INIT_NEW),
             (TITLE_AUTO_OLD, TITLE_AUTO_NEW), (TITLE_SIGNAL_OLD, TITLE_SIGNAL_NEW))
    if TITLE_FAST_MARK in text:
        if TITLE_FAST_HELPER_V1 in text:
            text = _one(text, TITLE_FAST_HELPER_V1, TITLE_FAST_HELPER)
        original = text
        for old, new in pairs:
            original = _one(original, new, old)
        if _title_fast(original) != text:
            raise PatchError("local title fixed point changed")
        return text
    if not all(text.count(old) == 1 for old, _ in pairs):
        raise PatchError("Crew current auto-title contract changed")
    body = _function(text, "_maybe_auto_title")
    if not all(old.rstrip() in body for old, _ in pairs[1:]):
        raise PatchError("local title ownership changed")
    for old, new in pairs:
        text = _one(text, old, new)
    compile(text, TITLE, "exec")
    return text


def patch_owner(relative, text):
    if relative == PROMPT:
        # Migrate the exact previously owned wire block before validating v1.
        normalized = text.replace('\r\n', '\n').replace('\r', '\n')
        if WIRE_DETAIL in normalized:
            original = _one(normalized, WIRE_DETAIL, WIRE_NEW)
            if patch_owner(relative, original) != normalized:
                raise PatchError("utility detail wire fixed point changed")
            return normalized
        return _one(_patch_identity_owner(relative, normalized), WIRE_NEW, WIRE_DETAIL)
    if relative in EXTRA_OWNERS:
        return patch_extra(relative, text)
    text = _patch_identity_owner(relative, text)
    return _title_fast(text) if relative == TITLE else text


def _patch_identity_owner(relative, text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if relative == PROMPT:
        body = _function(text, 'prompt')
        if 'params: dict[str, Any] = {' not in body or '"prompt": prompt_blocks' not in body or 'ACP_BACKEND_KAS' not in body:
            raise PatchError("Crew ACP prompt boundary changed")
        old, new = WIRE, WIRE_NEW
    elif relative == TITLE:
        body = _function(text, '_generate_refreshed_title')
        if 'await run_bg_oneliner(' not in body or 'crew_log_kind="title"' not in body:
            raise PatchError("Crew title refresh boundary changed")
        old, new = TITLE_ARG, TITLE_NEW
    else:
        raise PatchError("unknown utility identity owner")
    if MARK in text:
        if text.count(MARK) != 1 or body.count(new.rstrip()) != 1:
            raise PatchError("partial utility identity wire patch")
        original = text.replace(new, old, 1)
        expected = _patch_identity_owner(relative, original)
        if expected != text:
            raise PatchError("utility identity wire fixed point changed")
        return text
    if body.count(old.rstrip()) != 1:
        raise PatchError("Crew utility owner anchor ambiguous")
    # Replace only inside the proven function, not the initial title generation.
    text = _one(text, body, body.replace(old.rstrip(), new.rstrip(), 1))
    compile(text, relative, 'exec')
    return text




# v2: scoped native task identity, without a new scheduler, prompt inspection or model call.
DETAIL_MARK = "# kiro_byo: scoped utility detail v2"
DETAIL_HELPER = """# kiro_byo: scoped utility detail v2
_byo_utility_detail = ContextVar("byo_utility_detail", default="")


async def _byo_scoped_utility(detail, call, *args, **kwargs):
    token = _byo_utility_detail.set(detail)
    try:
        return await call(*args, **kwargs)
    finally:
        _byo_utility_detail.reset(token)


"""
YIELD_OLD = "        with trace_surfaces.root(trace_surfaces.TRIGGER_BACKGROUND):\n            yield client\n"
YIELD_NEW = """        detail = _byo_utility_detail.get()
        if not detail:
            if task == "consolidation":
                detail = "memory_consolidation"
            elif task in ("skill_dedupe", "skill_merge"):
                detail = task
            elif task.endswith("_auto_title"):
                detail = "external_auto_title"
        token = _byo_utility_surface.set(detail if getattr(client, "backend", "") == "kiro-byo" else "")
        try:
            with trace_surfaces.root(trace_surfaces.TRIGGER_BACKGROUND):
                yield client
        finally:
            _byo_utility_surface.reset(token)
"""
DETAIL_SCOPE_OLD = '(byo_surface or sel_source) if getattr(session, "backend", "") == "kiro-byo" else ""'
DETAIL_SCOPE_NEW = '(byo_surface or _byo_utility_detail.get() or sel_source) if getattr(session, "backend", "") == "kiro-byo" else ""'


def patch_background(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = budget.migrate_deadline(text)
    pairs = ((DECL_NEW, DETAIL_HELPER + DECL_NEW), (YIELD_OLD, YIELD_NEW), (DETAIL_SCOPE_OLD, DETAIL_SCOPE_NEW))
    if DETAIL_MARK in text:
        original = text
        for old, new in reversed(pairs):
            original = _one(original, new, old)
        if patch_background(original) != text:
            raise PatchError("utility detail fixed point changed")
        return text
    text = _patch_background_v1(text)
    if MARK not in text or YIELD_OLD not in text:
        raise PatchError("Crew current scoped utility contract missing")
    for old, new in pairs:
        text = _one(text, old, new)
    compile(text, budget.OWNER, 'exec')
    return text


# These are exact native caller seams; labels describe actual calls, not imagined
# separate charges for each generated field in a combined JSON result.
EXTRA_PATCHES = {
    "src/kiro_crew/history_consolidation_skills.py": (
        ('        result = await self._call_llm(prompt)\n',
         '        from kiro_crew.llm_helpers_parts.background_turns import _byo_scoped_utility\n        result = await _byo_scoped_utility("skill_detection", self._call_llm, prompt)  # kiro_byo: skill detail v2\n'),),
    "src/kiro_crew/history_consolidation_pass.py": (
        ('                    return await self._call_llm(prompt, session_key=key, **label_kw)\n',
         '                    from kiro_crew.llm_helpers_parts.background_turns import _byo_scoped_utility\n                    return await _byo_scoped_utility("memory_kind_label", self._call_llm, prompt, session_key=key, **label_kw)  # kiro_byo: label detail v2\n'),
        ('            quote_run = await _tier_policy.gather_quotes(\n                tier_input,\n',
         '            from kiro_crew.llm_helpers_parts.background_turns import _byo_scoped_utility\n            quote_run = await _byo_scoped_utility("memory_lesson_quotes", _tier_policy.gather_quotes,  # kiro_byo: quote detail v2\n                tier_input,\n')),
    "src/kiro_crew/knowledge/ingestion.py": (
        ('            response = await self.extractor._pool.send(prompt, timeout=30.0)\n',
         '            from kiro_crew.llm_helpers_parts.background_turns import _byo_scoped_utility\n            response = await _byo_scoped_utility("knowledge_source_summary", self.extractor._pool.send, prompt, timeout=30.0)  # kiro_byo: knowledge detail v2\n'),),
    "src/kiro_crew/dashboard/handlers/member_export.py": (
        ('        return await stream_and_collect(\n            provider,\n            prompt,\n',
         '        from kiro_crew.llm_helpers_parts.background_turns import _byo_scoped_utility\n        return await _byo_scoped_utility("member_lessons_export", stream_and_collect,  # kiro_byo: export detail v2\n            provider,\n            prompt,\n'),),
}
EXTRA_OWNERS = tuple(EXTRA_PATCHES)


def patch_extra(relative, text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    pairs = EXTRA_PATCHES[relative]
    if any(new in text for _, new in pairs):
        original = text
        for old, new in reversed(pairs):
            original = _one(original, new, old)
        if patch_extra(relative, original) != text:
            raise PatchError("utility detail caller fixed point changed")
        return text
    for old, new in pairs:
        text = _one(text, old, new)
    compile(text, relative, 'exec')
    return text

WIRE_DETAIL = WIRE_NEW.replace("import _byo_utility_surface", "import _byo_utility_surface, _byo_utility_detail").replace("surface = _byo_utility_surface.get()", "surface = _byo_utility_surface.get() or _byo_utility_detail.get()")
