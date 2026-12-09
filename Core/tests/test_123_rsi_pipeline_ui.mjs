import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const ui = readFileSync(new URL('../ui/index.mjs', import.meta.url), 'utf8');
const routes = readFileSync(new URL('../backend/routes.py', import.meta.url), 'utf8');
const endpoints = readFileSync(new URL('../backend/rsi_endpoints.py', import.meta.url), 'utf8');

test('RSI UI is lazy, no background polling or model auto-work', () => {
  const start = ui.indexOf('function RsiWorkspace(){');
  const end = ui.indexOf('function SettingsPage(',start);
  assert.ok(start>=0 && end>start);
  const workspace=ui.slice(start,end);
  assert.match(workspace, /snapshot\?\.plugin\?\.enabled/);
  assert.match(workspace, /\/rsi\/pipeline\/dashboard/);
  assert.match(workspace, /\/rsi\/ssv/);
  assert.match(workspace, /\/rsi\/candidates\/import/);
  assert.match(workspace, /\/rsi\/candidates\/observe/);
  assert.doesNotMatch(workspace, /setInterval\s*\(/);
});

test('RSI route requires detached signature and cannot self-attest a local operator',()=>{
  assert.match(routes,/async def post_rsi_candidate_decision\(/);
  assert.match(routes,/_rsi_endpoint\("post_rsi_candidate_decision", request, ctx\)/);
  assert.match(endpoints,/rsi_governance\.signed_action/);
  assert.match(endpoints,/return err\(PermissionError\([^\n]+\),403\)/);
  assert.match(routes,/AppRoute\("POST", "\/rsi\/candidates\/decision", post_rsi_candidate_decision\)/);
  assert.match(routes,/AppRoute\("GET", "\/rsi\/ssv", get_rsi_ssv\)/);
});

test('SSV UI distinguishes the public challenge from an externally signed authorization',()=>{
  const start=ui.indexOf('function RsiWorkspace(){');
  const end=ui.indexOf('function SettingsPage(',start);
  const workspace=ui.slice(start,end);
  assert.match(workspace,/requestSSVChallenge/);
  assert.match(workspace,/submitSSVSigned/);
  assert.match(workspace,/ssvSignedJSON/);
  assert.match(workspace,/tr\('rsi.ssv.boundary'\)/);
  assert.match(workspace,/tr\('rsi.ssv.frozen_snapshots'\)/);
});
