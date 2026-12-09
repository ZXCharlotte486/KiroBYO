# 0.11.1 发布审计记录

日期：2026-12-09。基线：0.11.0 RC6 Closed Choice Decision。目标宿主：KiroCrew 0.15.0-rc.6。

## 参考与边界

- 提供的 Crew 源码：`decisions/impl_jev.py`、`impl_systemone.py`、`gate.py`、`points/model_route.py`。借鉴受限选项、类型验证、截止时间和明确的用户控制优先级；不复制 Crew 源包。
- [Kiro Models](https://kiro.dev/docs/models/) 与 [Kiro IDE](https://kiro.dev/ide/)：任务驱动模型选择、成本与质量、合规候选及可用的 effort、缓存/意图识别。
- [Grok Build Auto routing](https://docs.grok.com/build/agents-window/cursor-router)：任务类型与复杂度、Cost/Balance/Intelligence、允许模型池。
- 公开文档并不披露完整内部算法。BYO 不宣称与厂商 Auto 等效，不引入另一个偏好设置，也不重写七形态权重。Multi 动态均衡、Flash 连续性、Sky 速度成本、Power 质量、Glitter 复核、Miracle 专业探索、Strong 可靠性各自保留。能力抽屉、用户硬锁、协议及权限继续为边界。

## 实际改动

- 决策请求隔离远程会话续接/缓存引用，不污染主会话；仅在协议及已明确的状态设置允许时限制存储。
- 封闭选择解析：仅一个合法控制组合时允许候选简写；规范化编号大小写及空白，未知/歧义/非法组合仍拒绝。
- 截断、工具调用异常等不执行非法决策，保留供应商实际返回的用量；取消不应伪装为正常决策。
- 发布构建配置白名单，拒绝未审核配置、隐藏敏感文件、Windows 非法路径/大小写冲突，沿用宿主事务与回滚保护。
- 公共归档仅 Core/Tiga/Dyna；Gaia 私有实现、Crew 原包、数据目录、历史包、构建缓存、私人凭据均不分发。公开包可按文档重新构建。策略插件版本保持 0.5.0。
- 统一 Core 0.11.1 版本标识、安装文档及公开根目录说明。无新增 UI 设置。

## 测试证据

|阶段|通过|失败|跳过|备注|
|---|---:|---:|---:|---|
|旧版完整 Python (Core + 私有 Gaia)|3188|26|22|109 子测试通过|
|修改后完整 Python (Core + 私有 Gaia)|3197|29|22|109 子测试通过；之后发现 4 个新失败并修正|
|最后修正后的定向回归|71|0|0|打包安全、工具契约、决策能力|
|较早专项 Python|191|0|0|包括真实 Crew 源码的隔离安装/重装|
|前端 Node|248|0|0|旧基线 247/248；修正旧摘要断言|

注意：最后四个新失败已通过定向复测，但未重新跑完整套件；不能把推算结果写成新的全量通过统计。以下 25 项在旧基线与修改后完整测试均失败，仍需排查：

- `Core/test_vision_ocr_reuse_contract.py::test_declared_vision_is_not_remote_ocr_certification`
- `Core/tests/test_057_host_acp_confirmation_and_counts.py::test_connection_probe_reports_full_catalog_and_chat_subset`
- `Core/tests/test_068_model_runtime_evidence.py::test_http_projection_scopes_lookup_and_uses_only_existing_trace`
- `Core/tests/test_068_model_runtime_evidence.py::test_runtime_endpoint_remains_for_diagnostics_but_drawer_does_not_fetch_it`
- `Core/tests/test_069_capability_stage3.py::test_delegation_is_configuration_not_native_model_capability_or_permission`
- `Core/tests/test_070_capability_stage4.py::test_real_batch_seam_records_specialist_and_telemetry_failure_never_replays`
- `Core/tests/test_070_capability_stage4.py::test_trace_projector_filters_connection_and_keeps_model_claims_unverified`
- `Core/tests/test_081_vision_workspace_bridge.py::test_five_language_title_and_evidence_without_content`
- `Core/tests/test_090_specialist_observation_contract.py::test_real_native_batch_emits_two_retrieval_events_but_runs_tool_once`
- `Core/tests/test_094_context_sync.py::test_auto_auxiliary_capacity_guard_before_dispatch`
- `Core/tests/test_094_context_sync.py::test_auto_valid_transcript_keeps_continuation_and_no_extra_copy`
- `Core/tests/test_094_context_sync.py::test_prepared_lead_auto_does_not_rescan_history`
- `Core/tests/test_097_transcription_binding.py::test_explicit_asr_wire_execution_and_discovery`
- `Core/tests/test_098_shared_media.py::test_native_discovery_and_schema`
- `Core/tests/test_098_shared_media.py::test_route_and_execution[audio_generation]`
- `Core/tests/test_098_shared_media.py::test_route_and_execution[image_edit]`
- `Core/tests/test_098_shared_media.py::test_route_and_execution[music_generation]`
- `Core/tests/test_098_shared_media.py::test_route_and_execution[video_edit]`
- `Core/tests/test_098_shared_media.py::test_route_and_execution[world_generation]`
- `Core/tests/test_099_hybrid_harness.py::test_media_activity_description_does_not_reach_wire`
- `Core/tests/test_099_hybrid_harness.py::test_retrieval_modes_reflect_current_configuration[tasks0-expected0]`
- `Core/tests/test_099_hybrid_harness.py::test_retrieval_modes_reflect_current_configuration[tasks1-expected1]`
- `Core/tests/test_099_hybrid_harness.py::test_retrieval_modes_reflect_current_configuration[tasks2-expected2]`
- `Core/tests/test_169_crew11_js_resource_boundary.py::test_dashboard_patch_bytes_match_reviewed_092_botfix2_snapshot`
- `Core/tests/test_169_crew11_js_resource_boundary.py::test_explicit_app_resource_path_uses_same_template`

覆盖范围包含结构分层、源码/安装资源、请求决策、模型工具边界、账户及记录、国际化。历史失败涉及能力证据、媒体专家/检索工具发现、运行时 mock 契约、上下文同步外部网络以及旧宿主 JS 哈希快照；不将其一概认定为测试误报。架构规则、五语言、TS 已提交产物 stamp 检查通过（未重新调用 TS 编译器）。

## 发布门槛

`release_approved=false`。本包是可构建的发布审计候选，而非全量通过的稳定版。未验证实际 Windows 安装宿主、各厂商真实 API、端到端账单、性能/决策成功率；无完整依赖 CVE/SCA、渗透测试或安全保证。原 App 元数据声明 MIT，但没有独立可核验 LICENSE/版权归属，请所有者确认公开分发权并补充 LICENSE 后公开发布。Gaia 私有目录不得上传。未执行实际 GitHub 上传。
