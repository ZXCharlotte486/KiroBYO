# BYOM unified provider routing — 0.10.2 candidate

One public vendor entry; independent saved connections. Billing/product, regional endpoint and wire protocol are independent. The existing picker and frontend assets are unchanged. The six protocol families and shared request/stream/usage/error engines remain unchanged; no new vendor engine.

Changes:
- Route credential prefixes by longest match inside selected platform. For uniquely identified MiMo personal/team subscriptions, use the current CN default or preserve explicitly supplied official SG/EU region. Record a non-secret credential-kind hint (not proof of entitlement).
- MiniMax sk-cp retains selected CN/global profile even where billing products share inference URLs. Qwen token-plan folded endpoint uses its original Qwen adapter and survives runtime reload.
- Qwen Token Plan and Coding Plan both use sk-sp-. For default PAYG URL, refuse ambiguous routing before discovery; use existing Base URL field with exact subscription endpoint. Coding Plan's explicit OpenAI compatible URL is treated as generic compatibility, not verified native product; no new protocol or entitlement claim. Unsupported/unknown key types do not receive a guessed plan. Explicit non-catalogue URLs are not redirected. Legacy aliases remain readable.
- Do not replace saved credential if recognized new key would require changing billing endpoint. Never reuse discovery cache across new instance, changed key, endpoint or transport. Same-connection fallback retained.
- This is a local routing candidate, not verification of provider terms, live plan entitlement or actual billing. No automatic request to test multiple paid endpoints. Existing manual model IDs may still be needed when a provider has no compatible catalogue.

Official references reviewed 2026-12-05:
- https://mimo.mi.com/docs/zh-CN/quick-start/summary/first-api-call
- https://mimo.mi.com/docs/tokenplan/integration
- https://help.aliyun.com/zh/model-studio/use-chat-client-or-development-tool/
- https://help.aliyun.com/zh/model-studio/coding-plan
- https://platform.minimax.io/subscribe/token-plan
- https://docs.volcengine.com/docs/ark/iam-api-key-best-practices?lang=zh

Remaining: exact account/region entitlement checks where provider offers them; native Coding Plan, GLM/Ark and additional products only after endpoint/auth/transport verification; Anthropic new-version migration and other pending protocol features remain as documented by Refresh 2. No Windows/Crew/live commercial API or billing acceptance in this build.
