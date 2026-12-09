"""SSV-signed, append-only, expiring policy preference overlays.

An App request, MCP call or background schedule has no approval authority.
Only a detached Ed25519 signature from an externally protected operator key
can authorize activation/revocation. No key enrollment route exists here.
The trusted key is supplied OUTSIDE the App via the host process environment.
No key configured, disabled Gaia, corrupt ledger, or stale pack => baseline.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from ..paths import app_home, use_app_home
from ..state_io import _file_transaction_lock

DAYS = 21
DOMAIN = b'KiroBYO:RSI:SSV:ed25519:v1\0'
GENESIS = '0' * 64
_KEY_ENV = 'KIRO_BYO_RSI_APPROVER_PUBKEY_HEX'
_ID = re.compile(r'^[a-z0-9][a-z0-9._-]{2,79}$')


def _canonical(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def _sha(data: Any) -> str:
    return hashlib.sha256(_canonical(data)).hexdigest()


def _pubkey():
    raw = os.environ.get(_KEY_ENV, '').strip()
    if not raw:
        raise PermissionError('trusted SSV signing authority not configured')
    if len(raw) != 64 or not re.fullmatch('[a-fA-F0-9]{64}',raw):
        raise PermissionError('invalid SSV public-key configuration')
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(raw))
    except (ImportError, ValueError) as exc:
        raise PermissionError('SSV signature verification unavailable') from exc
    return key,hashlib.sha256(bytes.fromhex(raw)).hexdigest()


def _check_envelope(envelope: dict[str, Any], signature: str, *, action: str,
                    ident: str, binding: str, nonce: str, now: int) -> str:
    if not isinstance(envelope, dict) or set(envelope) != {'schema','action','candidate_id','binding_sha256','nonce','issued_at'}:
        raise PermissionError('invalid SSV signed envelope')
    if (type(envelope['schema']) is not int or envelope['schema'] != 1 or envelope['action'] != action
            or envelope['candidate_id'] != ident or envelope['binding_sha256'] != binding
            or envelope['nonce'] != nonce or type(envelope['issued_at']) is not int
            or not 0 <= now - envelope['issued_at'] <= 300):
        raise PermissionError('SSV signature does not bind current decision')
    try:
        raw=bytes.fromhex(signature)
        if len(raw) != 64: raise ValueError()
        pub, fingerprint = _pubkey()
        pub.verify(raw, DOMAIN + _canonical(envelope))
    except (ValueError, TypeError, ImportError) as exc:
        raise PermissionError('invalid SSV signature') from exc
    except Exception as exc:
        raise PermissionError('SSV signature rejected') from exc
    return fingerprint


def _ledger_path(home: Path) -> Path:
    p=home/'data'/'rsi'/'ssv_events_v1.json'
    for x in (home/'data',p.parent,p):
        if x.is_symlink() or (hasattr(x,'is_junction') and x.is_junction()):
            raise ValueError('redirected RSI governance path')
    return p


def _read(home: Path) -> list[dict[str, Any]]:
    path=_ledger_path(home)
    if not path.exists(): return []
    if path.stat().st_size > 2*1024*1024:
        raise ValueError('SSV ledger size limit')
    doc=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(doc,dict) or doc.get('schema') != 1 or not isinstance(doc.get('events'),list) or len(doc['events'])>1024:
        raise ValueError('invalid SSV ledger')
    prev=GENESIS
    live={}
    for i,event in enumerate(doc['events']):
        if not isinstance(event,dict) or event.get('seq')!=i+1 or event.get('prev_sha256')!=prev:
            raise ValueError('SSV event sequence corrupted')
        value={k:v for k,v in event.items() if k!='event_sha256'}
        if _sha(value)!=event.get('event_sha256'):
            raise ValueError('SSV event hash chain broken')
        # Recheck actual signatures at every read, not merely their old recorded outcome.
        envelope=event.get('authorization')
        if not isinstance(envelope,dict): raise ValueError('missing signed authorization')
        try:
            fingerprint=_check_envelope(envelope,event.get('signature',''), action=event['kind'],
                ident=event['candidate_id'],binding=event['binding_sha256'],nonce=event['nonce'],
                now=int(envelope['issued_at']))
        except (PermissionError,KeyError,TypeError) as exc:
            raise ValueError('SSV signed event failed verification') from exc
        if event.get('authority_sha256')!=fingerprint:
            raise ValueError('SSV authority changed')
        if event.get('created_at') != envelope['issued_at']:
            raise ValueError('SSV event time not signed')
        if event['kind']=='activate':
            try:
                expected=_sha({'candidate_id':event['candidate_id'],
                    'changes':event['authorized_changes'],
                    'report_sha256':event['report_sha256']})
                projected=[{k:c[k] for k in ('pack','form','weights','baseline_sha256')}
                           for c in event['authorized_changes']]
                if (expected!=event['binding_sha256'] or projected!=event['changes']
                        or event['expires_at'] != event['created_at']+DAYS*86400
                        or (event['candidate_id'] in live and
                            event['created_at'] < live[event['candidate_id']]['expires_at'])):
                    raise ValueError()
                live[event['candidate_id']]=event
            except (KeyError,TypeError,ValueError) as exc:
                raise ValueError('SSV activation binding corrupted') from exc
        elif event['kind']=='revoke':
            former=live.pop(event['candidate_id'],None)
            if (former is None or event['binding_sha256']!=former['event_sha256']
                    or event['nonce']!=former['revoke_nonce']
                    or event['expires_at']!=event['created_at']):
                raise ValueError('SSV revocation binding corrupted')
        else:
            raise ValueError('unknown SSV event kind')
        prev=event['event_sha256']
    return doc['events']


def _append(home: Path, events: list[dict[str, Any]], new: dict[str, Any]) -> dict[str, Any]:
    p=_ledger_path(home)
    p.parent.mkdir(parents=True,exist_ok=True)
    new={'seq':len(events)+1,'prev_sha256':events[-1]['event_sha256'] if events else GENESIS,**new}
    new['event_sha256']=_sha(new)
    blob=_canonical({'schema':1,'events':events+[new]})
    if len(blob)>2*1024*1024: raise ValueError('SSV ledger full')
    tmp=p.with_name('.'+p.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('xb') as f:
            f.write(blob);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally: tmp.unlink(missing_ok=True)
    return new


def _active_from(events: list[dict[str,Any]], now: int) -> list[dict[str,Any]]:
    live={}
    for event in events:
        if event['kind']=='activate':
            live[event['candidate_id']]=event
        elif event['kind']=='revoke':
            live.pop(event['candidate_id'],None)
    return [e for e in live.values() if e['expires_at']>now]


def status(home: Path) -> dict[str,Any]:
    """Read-only projection; never silently claim authority in an untrusted UI."""
    with use_app_home(home):
        try:
            key, fingerprint = _pubkey()
            from . import rsi_extension
            if not rsi_extension.status(home).get('enabled'):
                return {'state':'locked','reason':'gaia_disabled','active':[]}
            events=_read(home)
            return {'state':'external_signature_required','authority_sha256':fingerprint[:16],
                    'active':[{'candidate_id':e['candidate_id'],'expires_at':e['expires_at'],
                               'overlay_sha256':e['event_sha256']} for e in _active_from(events,int(time.time()))],
                    'approval_available_via_app':False}
        except (PermissionError,ValueError,OSError,KeyError,json.JSONDecodeError) as exc:
            return {'state':'locked','reason':type(exc).__name__,'active':[],
                    'approval_available_via_app':False}


def active_overlay(pack: str, form: str, baseline_sha: str, *, home: Path | None = None,
                   now: int | None = None) -> tuple[dict[str,float],str] | None:
    """Fail-closed runtime query, not a quality guarantee or plugin rewrite."""
    base=home or app_home()
    if not os.environ.get(_KEY_ENV): return None
    try:
        from . import rsi_extension
        if not rsi_extension.status(base).get('enabled'): return None
        active=_active_from(_read(base),int(time.time()) if now is None else now)
        applicable=[]
        for event in active:
            for ch in event['changes']:
                if (ch['pack'],ch['form'])==(pack,form) and ch['baseline_sha256']==baseline_sha:
                    applicable.append((ch['weights'],event['event_sha256']))
        # Multiple active overlays for one form are a conflict. Fail closed.
        return applicable[0] if len(applicable)==1 else None
    except (ValueError,OSError,PermissionError,KeyError,TypeError,IndexError,UnicodeError,OverflowError,json.JSONDecodeError):
        return None


def signed_action(home: Path, body: dict[str,Any]) -> dict[str,Any]:
    """Only externally signed, fresh and bound human decisions can mutate SSV."""
    from . import rsi_pipeline, rsi_extension
    with use_app_home(home):
        if not rsi_extension.status(home).get('enabled'):
            raise PermissionError('Gaia disabled')
        if not isinstance(body,dict) or set(body)!={'candidate_id','action','envelope','signature'}:
            raise ValueError('signed action fields required')
        ident,action=body['candidate_id'],body['action']
        if not isinstance(ident,str) or not _ID.fullmatch(ident) or action not in {'activate','revoke'}:
            raise ValueError('invalid signed action')
        cp=rsi_pipeline._candidate_file(home)
        ledger=_ledger_path(home)
        # Stable lock ordering across all SSV writers.
        with rsi_pipeline._LOCK, _file_transaction_lock(cp), _file_transaction_lock(ledger):
            now=int(time.time())
            events=_read(home)
            active={e['candidate_id']:e for e in _active_from(events,now)}
            candidates=rsi_pipeline._read_candidates(home)
            item=next((c for c in candidates if c.get('candidate_id')==ident),None)
            if item is None: raise ValueError('unknown candidate')
            if action=='activate':
                if ident in active: raise ValueError('candidate already active')
                report=item.get('report')
                if not isinstance(report,dict) or item.get('status')!='observed':
                    raise ValueError('candidate must be evaluated first')
                # The signed payload binds the exact evaluated candidate and result.
                if report.get('report_sha256')!=rsi_pipeline._sha({k:v for k,v in report.items() if k!='report_sha256'}):
                    raise ValueError('candidate report integrity failed')
                gates=report.get('gates',{})
                # External human signature is necessary but not sufficient:
                # no production activation with missing replay/regression gates.
                if any(gates.get(g)!='pass' for g in ('G0','G1','G2','G3','G4')):
                    raise ValueError('evaluation gates incomplete; approval locked')
                verified=rsi_pipeline._validate_candidate({'schema':1,'candidate_id':ident,
                    'reason':item['reason'],'changes':[{k:c[k] for k in ('pack','form','weights')} for c in item['changes']]})
                for ch in item['changes']:
                    if next(x for x in verified['changes'] if x['form']==ch['form'] and x['pack']==ch['pack'])['baseline_sha256']!=ch['baseline_sha256']:
                        raise ValueError('baseline changed; reimport and evaluate')
                for e in active.values():
                    if any((x['pack'],x['form']) == (y['pack'],y['form'])
                           for x in e['changes'] for y in item['changes']):
                        raise ValueError('conflicting active form overlay')
                binding=_sha({'candidate_id':ident,'changes':item['changes'], 'report_sha256':report['report_sha256']})
                nonce=item['approval_nonce']
            else:
                if ident not in active: raise ValueError('no active candidate')
                event=active[ident]
                binding=event['event_sha256']
                nonce=event['revoke_nonce']
            fingerprint=_check_envelope(body['envelope'],body['signature'],action=action,
                                         ident=ident,binding=binding,nonce=nonce,now=now)
            issued_at=body['envelope']['issued_at']
            entry={'kind':action,'candidate_id':ident,'binding_sha256':binding,
                   'nonce':nonce,'authorization':body['envelope'],'signature':body['signature'],
                   'authority_sha256':fingerprint,'created_at':issued_at}
            if action=='activate':
                entry.update({'changes':[{k:ch[k] for k in ('pack','form','weights','baseline_sha256')}
                                         for ch in item['changes']],
                              'authorized_changes':item['changes'],
                              'report_sha256':report['report_sha256'],
                              'expires_at':issued_at+DAYS*86400,
                              'revoke_nonce':uuid.uuid4().hex})
            else:
                entry['expires_at']=issued_at
            appended=_append(home,events,entry)
            return {'status':'active' if action=='activate' else 'revoked',
                    'candidate_id':ident,'expires_at':entry['expires_at'],
                    'event_sha256':appended['event_sha256']}


def approval_challenge(home: Path, ident: str, action: str) -> dict[str,Any]:
    """Public data to sign on a DIFFERENT trusted device; no signing keys here."""
    from . import rsi_pipeline
    with use_app_home(home):
        if not isinstance(ident,str) or not _ID.fullmatch(ident) or action not in {'activate','revoke'}:
            raise ValueError('invalid SSV challenge')
        item=next((c for c in rsi_pipeline._read_candidates(home) if c.get('candidate_id')==ident),None)
        if item is None: raise ValueError('unknown candidate')
        if action=='activate':
            report=item.get('report')
            if not isinstance(report,dict): raise ValueError('candidate unevaluated')
            binding=_sha({'candidate_id':ident,'changes':item['changes'],'report_sha256':report['report_sha256']})
            nonce=item['approval_nonce']
        else:
            active={e['candidate_id']:e for e in _active_from(_read(home),int(time.time()))}
            if ident not in active: raise ValueError('no active candidate')
            binding=active[ident]['event_sha256'];nonce=active[ident]['revoke_nonce']
        envelope={'schema':1,'action':action,'candidate_id':ident,
                  'binding_sha256':binding,'nonce':nonce,'issued_at':int(time.time())}
        return {'envelope':envelope,'signing_domain':'KiroBYO:RSI:SSV:ed25519:v1',
                'valid_seconds':300,'authority':'external_private_key_only'}
