"""Read-only management credentials, explicitly bound to a configured instance."""
from __future__ import annotations
import json
from ..credential_store import CredentialStoreError
from .queries import host_of


def bound_entry(provider, entry, kind, hosts):
    host=host_of(provider.get('base_url',''))
    if host not in hosts or not isinstance(entry,dict) or entry.get('provider')!=kind or entry.get('host')!=host:
        return None
    ref=entry.get('credential_ref')
    if not isinstance(ref,str) or not ref.startswith('env:') or not ref[4:].isidentifier() or ref==(provider.get('credential') or {}).get('ref'):
        return None
    return ref


def cloud_secret(store, ref):
    try:
        d=json.loads(store.get(ref) or '{}')
        sid,sk=d['secret_id'],d['secret_key']; token=d.get('session_token')
        if not all(isinstance(x,str) and x and not any(c in x for c in '\r\n') for x in (sid,sk)):
            return None
        if token is not None and (not isinstance(token,str) or not token or any(c in token for c in '\r\n')):
            return None
        return sid,sk,token
    except (CredentialStoreError,ValueError,TypeError,KeyError,AttributeError):
        return None
