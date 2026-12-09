# Changelog

## 0.11.1 — release audit candidate (2026-12-09)

- Retain seven form identities, existing capability drawer, user controls and provider-neutral closed-choice decision contract.
- Prevent decision requests from inheriting saved remote continuation identifiers and cached content references; request non-storage only on reviewed supporting protocols, respecting native wire requirements.
- Accept only exact offered choices (case/outer whitespace normalized); a candidate-only shorthand is accepted exclusively when one legal control pair exists. Ambiguous, duplicate-field and unoffered results remain rejected.
- Keep reported usage on incomplete Chat Completions and unexpected tool-call responses, while refusing the invalid plan. Distinguish interrupted/cancelled outcomes and keep the existing local fallback.
- Harden source/release packaging to exclude management authorization and unreviewed local configuration files. Public source contains Core/Tiga/Dyna; Gaia remains private and optional.
- Align version identity, module inventory, installation documentation and existing test contracts. No added settings, no changed form policy packs, no new network service or automatic retry.
- See `Core/docs/RELEASE_AUDIT_0111.md` for offline verification, unresolved failures and release gates. This is not a stable release claim.
