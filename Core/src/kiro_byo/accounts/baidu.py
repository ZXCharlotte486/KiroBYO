"""Baidu BCE finance reads, using a separate, explicitly bound AK/SK."""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timezone
from urllib.parse import quote

from .cloud_auth import bound_entry, cloud_secret
from .queries import amount, balance, host_of

HOSTS = {'qianfan.baidubce.com'}
BILL_HOST = 'billing.baidubce.com'
BALANCE_PATH = '/v1/finance/cash/balance'


def authorization(method, path, query, headers, sid, sk, date, expiry=1800):
    """BCE v1 canonical signing; header names and encoded pairs sorted."""
    enc = lambda v: quote(str(v), safe='~-._')
    canonical_query = '&'.join(sorted(f'{enc(k)}={enc(v)}' for k,v in query.items()))
    pairs = sorted((k.lower(), str(v).strip()) for k,v in headers.items())
    canonical_headers = '\n'.join(f'{enc(k)}:{enc(v)}' for k,v in pairs)
    canonical = '\n'.join((method, quote(path, safe='/~-._'), canonical_query, canonical_headers))
    prefix = f'bce-auth-v1/{sid}/{date}/{expiry}'
    signing_key = hmac.new(sk.encode(), prefix.encode(), hashlib.sha256).hexdigest()
    signature = hmac.new(signing_key.encode(), canonical.encode(), hashlib.sha256).hexdigest()
    return f'{prefix}/{";".join(k for k,_ in pairs)}/{signature}'


def query(provider, entry, store, request_json, timeout_seconds):
    if provider.get('preset_id') != 'qianfan' or not isinstance(entry, dict) or entry.get('mode') != 'payg' or entry.get('currency') != 'CNY':
        return None
    ref = bound_entry(provider, entry, 'baidu', HOSTS)
    secret = cloud_secret(store, ref) if ref else None
    if not secret:
        return None
    sid, sk, token = secret
    # Finance STS acceptance is not established by the reviewed contract.
    if token or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', sid):
        return None
    date = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    headers = {'host': BILL_HOST, 'x-bce-date': date, 'content-type': 'application/json'}
    headers['Authorization'] = authorization('POST', BALANCE_PATH, {}, headers, sid, sk, date)
    body, _ = request_json('https://' + BILL_HOST + BALANCE_PATH, headers=headers, data=b'', timeout_seconds=timeout_seconds)
    total = amount(body.get('cashBalance')) if isinstance(body, dict) and not body.get('code') else None
    if total is None:
        return None
    row = balance('CNY', total)
    row.update(scope='cloud_account', total_label_id='cash', total_label='Cash balance')
    return {'balances':[row], 'billing_type':'pay_as_you_go'}
