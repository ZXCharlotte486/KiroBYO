"""Idempotent, opt-in, zero-provider RSI observation tick for Crew Script Cron.

No daemon, agent, approval, policy mutation, or new proposals. Crew owns
schedule, missed ticks, actor, sandbox and notifications. This function can be
called manually; it never registers a Crew job on its own.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any
from ..paths import app_home, use_app_home
from . import rsi_pipeline, rsi_extension


def run_once(home: Path | None = None) -> dict[str, Any]:
    root=home or app_home()
    with use_app_home(root):
        if not rsi_extension.status(root).get('enabled'):
            return {'schema':1,'state':'disabled','observed':0,'provider_calls':0}
        candidates=rsi_pipeline.candidates(root)['candidates']
        rows=rsi_pipeline._rows()
        # At most one new candidate per form per tick; no busy polling when no
        # sufficient evidence. Deliberately do NOT mark pending candidates done.
        eligible={}
        for row in rows:
            if rsi_pipeline.rsi_replay_eligible(row):
                key=(row['mode_pack'],row['mode_type'])
                eligible[key]=eligible.get(key,0)+1
        seen=set();count=0;deferred=0
        for c in reversed(candidates):
            if c.get('status')!='drafted': continue
            forms={(ch['pack'],ch['form']) for ch in c.get('changes',[])}
            if seen & forms: continue
            if any(eligible.get(form,0)<8 for form in forms):
                deferred+=1;continue
            rsi_pipeline.run_observation(root,c['candidate_id'])
            seen.update(forms);count+=1
            if count>=7: break
        return {'schema':1,'state':'observed' if count else 'idle',
                'observed':count,'insufficient_data':deferred,
                'provider_calls':0,'approval_actions':0}
