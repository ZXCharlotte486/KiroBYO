# Cardinal Decision Console · 0.11.0 RC6 compatibility candidate

## Selection contract

- Normal and Crew chat: Tiga exposes Sky/Multi/Power/Glitter; Dyna exposes Miracle/Flash/Strong; Core exposes concrete models only. No separate AI Decision or Auto option. Shared ACP discovery may retain its internal `auto` sentinel for compatibility. Legacy `byo:<pack>:auto` and `kiro-byo-type:<pack>:auto` are reconciled to the active form; stale forms migrate on a mode change or uninstall. Concrete pins remain authoritative.
- Local and AI are **decision engines**, not selectable forms. AI is opt-in and chooses the deployment and legal thinking/effort pair inside the selected form. Multi is task-adaptive; Flash favours continuity; the other forms retain their own policy constraints. No crossing packs/forms; the user-selected form owns execution, worker and reviewer policy. AI decision failure returns the original local route. Manual model/effort locks, host roles, privacy and approval gates remain authoritative. No new tool authority.
- Capability drawer and model transport facts constrain available choices; unsupported controls are never fabricated. Existing full local inventory qualification, fallback, health and affinity remain. The AI shortlist is bounded after local ranking. One logical judge call per eligible turn; requested timeout 8 seconds, foreground shared-quota admission wait up to 2 seconds (no legacy utility-slot contention), requested output cap 128 tokens for most transports; native MiMo uses max_completion_tokens with up to 256 tokens when thinking is off or 1024 otherwise, preserving smaller operator caps, payload 6000 UTF-8 bytes. Actual API billing and provider behaviour are not verified. Existing guard-driven replan cannot override preserved continuity or native Crew task graphs.
- RC6 loader repair: initialise native Agent configuration before resolving inherited Crew member backend; reuse the same object when constructing the final config. Upgrade the exact previous BYO patch; keep native pins and BYO form effort semantics. Reapply the Crew integration patch when upgrading.

## Verification scope

90 targeted Python regressions passed after corrections; 200 Node tests passed during this candidate work; locale and architecture checks passed. Earlier full-suite run: 3070 passed, 31 failed, 27 skipped, 109 subtests passed. Original archive rerun of the 31 failing cases reproduced 28 failures, including tool/transport fixtures, network and Gaia import limitations and old snapshot hashes. Remaining three selection regressions addressed in targeted rerun. Not a clean full-suite result. Windows/Crew real runtime, commercial APIs and comparison with Jev are not verified. release_approved=false.

## Request Reliability candidate

Decision calls are classified separately from system helpers and excluded from learned execution evidence. Route audit records adapter entry (not proof of HTTP delivery), local queue time, invocation elapsed time, HTTP status when observed, and bounded content-free error codes. Status card inner deadline restored to native 45s under Crew outer 60s; verified status card requests use a 5s admission budget and a maximum 35s socket idle timeout, not a hard end-to-end deadline. No strict FIFO or preemptive scheduler is claimed.

## 0.11.0 RC6: request-scoped capability alignment

The decision request remains a single foreground, tool-free preflight for the selected Type. No new preferences, controls, or shape IDs are introduced. The judge uses its own resolved ModelSpec (including saved capability overrides and model-scoped thinking preference); AUTO delegates to the selected Type's existing reasoning profile. Concrete lead-session locks are not copied to the judge. A model's fixed-on or unsupported capability takes precedence over impossible controls. The execution candidate and controls still have to match a locally admitted offer; continuity pins, policy gates and privacy admission stay unchanged.

Decision output budgets, in tokens, and network+queue time targets (seconds), before user/model ceilings:

| Type | Visible-only output range | Time target | Queue target |
|---|---:|---:|---:|
| Sky | 192–384 | 3–4 | 0.5–1 |
| Multi | 512–2048 | 5–8 | 1–2 |
| Power | 768–2048 | 6–9 | 1–2 |
| Glitter | 1024–4096 | 7–10 | 1–2 |
| Miracle | 512–2048 | 5–8 | 1–2 |
| Flash | 384–1024 | 4–6 | 0.75–1.5 |
| Strong | 768–2048 | 6–9 | 1–2 |

The budget interpolates from the task's reasoning need, risk and breadth. If thinking is ON/unknown or an independent effort axis is active, a higher completion ceiling may be necessary (at least 1536, or 2048 for Power/Glitter/Strong). All effective budgets are clamped to declared model and valid explicit provider output caps. A ceiling is not an expected or guaranteed spend. Native nested caps are respected (Gemini GenerateContent/Interactions, Bedrock); native Chat/Messages/Responses fields are normalized per installed transport. Existing smaller caps and timeout settings win; conflicting/invalid output vocabularies fall back without modifying saved settings. Manual Anthropic thinking also honors the declared reasoning-budget ceiling, reserves visible output room, and rejects impossible native minimums.

A single deadline covers admission and dispatch. Dispatch gets the remaining socket timeout; supported transport cancellation hooks also observe the deadline. Late decisions cannot supersede the local route; a deadline is not a strict OS-level wall-clock guarantee for every blocking transport. No speculative main request, additional judge, automatic retry, schema injection, or new UI is added. Plain JSON and a single complete fenced JSON object are accepted; duplicate keys, extra text, unoffered IDs and invalid control pairs remain rejected. The current form's shortlist is bounded at 2–5 eligible candidates depending on Type, still with a 6000-byte payload ceiling. Actual judge controls/budget/timeout are added to the existing raw route audit. The existing local fallback and privacy boundary are retained.

## 0.11.1 — closed choice and public-source audit

The latest strategy supersedes the old fixed 128-token description in this historical document. The current judge uses the form-specific ranges above and a closed offer ID (e.g. `c2.1`, or `{"choice":"c2.1"}`). Only an exact offered ID, harmless casing/outer whitespace, or a candidate shorthand with precisely one legal control pair is accepted. Arbitrary prose, ambiguous choices, duplicate fields, unsupported controls and unoffered models remain invalid. No additional retry or model is introduced. Prior remote conversation/cache references are stripped from ephemeral decision requests; native storage policy may still be required by some providers. Incomplete and unexpected tool responses remain invalid but preserve reported usage. See [release audit](RELEASE_AUDIT_0111.md) for evidence and known limits.
