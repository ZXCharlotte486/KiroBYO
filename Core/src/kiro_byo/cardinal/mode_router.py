"""Per-turn model routing for Kiro BYO modes.

Kiro BYO exposes a backend-owned virtual mode selection, separate from concrete
provider models. This module keeps the decision deterministic and inspectable:
hard capability gates
run first, then a policy-specific score ranks the remaining configured models.
No provider is hard-coded; optional model routing hints can override the neutral
heuristics used when a provider does not publish price/performance metadata.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, replace
from typing import Callable, Sequence

from ..config import KiroByoConfig, ModelSpec, ProviderSpec
from .system import apply_gaia_routing_overlay
from .cardinal_context import effective_context_window
from .context_budget import _token_estimate, context_input_budget
from ..host.crew_context_probe import _routing_user_text
from ..models.connection_health import connection_health
from ..runtime.agent_runtime import AgentSpec, ExecutionPlan, TaskProfile
from ..adaptive_routing import AdaptiveRoutingSnapshot, current_snapshot, blend_speed, reliability_adjustment, invocation_latency_key
from .cardinal_reasoning import preview_invocation
from ..models.deployment_binding import execution_binding
from .execution_intent import ExecutionIntent, compile_execution_intent
from ..policy_packs import (
    ExecutionPolicy, PolicyDefinition, PolicyPackError, RoutingProfile, ScoreWeights,
    default_pack, get_policy_pack,
)
from .reasoning_control import ReasoningInvocation, resolve_thinking_mode, thinking_auto_suggestion, effort_is_active
from .cardinal_capability import chat_admission
from ..models.model_route_evidence import profile_route_evidence, task_transport_evidence
from ..providers.wire_contracts import reasoning_off_contract

_CODE = re.compile(r"```|\b(?:code|coding|debug|refactor|compile|compiler|test|pytest|typescript|javascript|python|rust|java|c\+\+|sql|git)\b|代码|编程|调试|重构|编译|测试|程式碼|原始碼|程式|測試|編譯|重構|コード|プログラム|テスト|リファクタ|코드|프로그래밍|테스트|디버깅|리팩터링", re.I)
_COMPLEX = re.compile(r"\b(?:analy[sz]e|reason|prove|derive|architecture|design|investigate|compare|audit|research|multi[- ]?step)\b|分析|推理|证明|推导|架构|设计|调研|审计|比较|多步", re.I)
_SIMPLE = re.compile(r"\b(?:translate|rewrite|summari[sz]e|format|rename|spell|define|what is|who is)\b|翻译|改写|总结|格式化|改名|是什么|叫什么", re.I)
# Complexity must not hinge on an ever-growing vocabulary of task nouns.  The
# following grammar/shape markers are deliberately *not* semantic difficulty
# keywords: they identify that a request contains multiple clauses/constraints
# in several common writing systems, while the fallback structural signals
# (sentences, lists, code, quoted/structured data and information density) work
# for languages not named here as well.
_CLAUSE_JOIN = re.compile(
    r"\b(?:and|then|while|whereas|plus|also|after|before|und|dann|sowie|"
    r"et|puis|ainsi\s+que|y|luego|adem[aá]s|e|depois|и|затем)\b"
    r"|(?:并且|并|以及|同时|然后|而且|且|随后|並且|並|以及|同時|然後|隨後)"
    r"|(?:そして|それから|かつ|また|さらに|したうえで|した上で)"
    r"|(?:그리고|또한|및|하고|하며|한\s*뒤|이후)",
    re.I,
)
_SENTENCE_BREAK = re.compile(r"[.!?。！？；;]+|\n+")
_LIST_ITEM = re.compile(r"(?m)^\s*(?:[-*+•]|\d+[.)、]|[A-Za-z][.)])\s+")
_STRUCTURED_MARK = re.compile(r"(?:->|=>|==|!=|<=|>=|::|\|\||&&)|[：:]|[()（）\[\]【】{}<>《》“”\"']")
_DENSE_SCRIPT = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


# Tool intent is deliberately separate from tool *availability*. Merely exposing
# tools to an agent must not force every turn onto a tool-capable model. These
# patterns only detect explicit external actions; general task complexity is
# handled independently below.
_TOOL_INTRINSIC = re.compile(
    r"\b(?:browse|look\s+up|web\s+search|search\s+(?:the\s+)?web|google|fetch\s+(?:the\s+)?url|download|upload|run\s+(?:the\s+)?command|execute\s+(?:the\s+)?command)\b"
    r"|(?:请|帮我|麻烦|去|需要你)?(?:联网|上网|浏览网页|搜索网页|检索网页|网上查|搜索一下|查一下)"
    r"|(?:ウェブ|Web|ネット)(?:で)?(?:検索|調べ)|検索して|調べて(?:ください|ほしい)|ブラウズして",
    re.I,
)
_TOOL_ACTION = re.compile(
    r"\b(?:open|read|inspect|check|review|audit|examine|look\s+at|take\s+a\s+look|find|locate|edit|modify|write|create|delete|remove|rename|list|scan|clean|cleanup|run|execute|query|send|schedule)\b"
    r"|(?:打开|读取|查看|看看|看一下|检查|审查|审计|查找|找出|找一下|编辑|修改|写入|创建|删除|移除|重命名|列出|扫描|清理|运行|执行|查询|发送|安排|審查|檢查|查閱|讀取|修改|寫入|新增|刪除)"
    r"|(?:開いて|読む|読んで|見て|見てください|確認して|調査して|監査して|探して|編集して|修正して|書き込|作成して|削除して|名前を変|一覧|スキャン|クリーンアップ|実行して|問い合わせ|送信して|予定)"
    r"|(?:검토|확인|수정|추가|삭제|실행|검색|조사|작성)(?:하|해|할)|(?:읽어|열어|고쳐)",
    re.I,
)
_TOOL_TARGET = re.compile(
    r"\b(?:file|folder|directory|path|repository|repo|codebase|workspace|drive|disk|storage|desktop|downloads?|appdata|terminal|shell|command|database|email|calendar|webpage|website|url|link|browser)\b"
    r"|(?:文件|文件夹|目录|路径|仓库|代码库|工作区|磁盘|硬盘|系统盘|盘符|存储|桌面|下载|终端|命令|数据库|邮件|邮箱|日历|网页|网站|链接|浏览器|檔案|資料夾|目錄|儲存庫|專案|資料庫)"
    r"|(?:ファイル|フォルダ|ディレクトリ|パス|リポジトリ|コードベース|ワークスペース|ドライブ|ディスク|ストレージ|デスクトップ|ダウンロード|ターミナル|シェル|コマンド|データベース|メール|カレンダー|ウェブページ|サイト|URL|リンク|ブラウザ)"
    r"|(?:파일|폴더|디렉터리|저장소|리포지토리|코드|프로젝트|작업\s*공간|데이터베이스|터미널|명령|웹사이트|브라우저)",
    re.I,
)
_TOOL_EXPLICIT = re.compile(r"\btool\b|工具|ツール", re.I)
_CONTINUE_CUE = re.compile(r"\b(?:continue|carry\s+on|keep\s+going|resume)\b|继续|接着|往下|続けて|再開して", re.I)
_PATH_OR_URL = re.compile(r"(?:https?://|file://|(?:^|\s)(?:[A-Za-z]:[\\/]|/)\S+|[A-Za-z]\s*(?:盘|ドライブ))", re.I)
_WRITE_ACTION = re.compile(
    r"\b(?:edit|modify|write|create|delete|remove|rename|refactor|fix|implement|commit|merge|deploy|install|uninstall|send|schedule)\b"
    r"|(?:编辑|修改|写入|创建|删除|移除|重命名|重构|修复|提交|合并|部署|安装|卸载|发送|安排|实现(?:一下|这个|功能|代码|方案|方法|接口|类|函数)|編輯|寫入|建立|刪除|修復|新增|部署|安裝)"
    r"|(?:編集|修正|書き込|作成|削除|名前を変|リファクタ|修復|コミット|マージ|デプロイ|インストール|送信|実装(?:して|を|する))"
    r"|(?:수정|추가|삭제|작성|구현|배포|설치|제거|리팩터링)(?:하|해|할)|고쳐",
    re.I,
)
_RISK_ACTION = re.compile(
    r"\b(?:production|prod|security|credential|secret|permission|delete|remove|deploy|payment|billing|database|migration|root|admin)\b"
    r"|(?:生产环境|线上|安全|凭据|密钥|权限|删除|部署|支付|账单|数据库|迁移|管理员|系统文件)"
    r"|(?:本番|セキュリティ|資格情報|秘密|権限|削除|デプロイ|支払|請求|データベース|移行|管理者)",
    re.I,
)
_LATENCY_CUE = re.compile(r"\b(?:quick|quickly|fast|brief|short|simple|just)\b|(?:快速|尽快|简单|简短|直接)|(?:早く|速く|簡単|短く)", re.I)
_BREADTH_CUE = re.compile(
    r"\b(?:all|every|whole|entire|across|compare|multiple|several|repository|codebase|global|comprehensive|audit)\b"
    r"|(?:全部|所有|全局|整个|多个|多份|比较|全面|仓库|代码库|审计|排查|全域|整個|多個|多份|比較|全面|儲存庫|審查)"
    r"|(?:全部|すべて|全体|複数|比較|包括的|リポジトリ|コードベース|監査)"
    r"|(?:전체|모든|여러|저장소|리포지토리|여러\s*모듈)",
    re.I,
)


@dataclass(frozen=True)
class RoutingSignals:
    prompt_chars: int
    history_chars: int
    history_messages: int
    has_image: bool
    tools_available: bool
    tools_required: bool
    reasoning_effort: str
    code_task: bool
    complexity: float
    estimated_input_tokens: int
    task_profile: str = "casual"
    breadth: float = 0.0
    parallelizability: float = 0.0
    risk: float = 0.0
    tool_intensity: float = 0.0
    write_intensity: float = 0.0
    context_demand: float = 0.0
    verification_value: float = 0.0
    latency_sensitivity: float = 0.0
    # Describes user intent, NOT native media attachments the ACP adapter can
    # handle. Output-generation intent never certifies a media-generation API.
    task_intents: tuple[str, ...] = ()
    # Current prompt and pinned system rows, plus known tool overhead.
    # None keeps legacy caller estimates usable without pretending to know the split.
    estimated_active_tokens: int | None = None

    @property
    def tools_expected(self) -> bool:
        """Compatibility alias for older policy/test callers.

        Historically this field meant "the agent has tools". It now means
        "this turn actually requires tool use". New code should use
        ``tools_required`` and ``tools_available`` explicitly.
        """
        return self.tools_required


def task_profile_for_signals(signals: "RoutingSignals") -> str:
    """Return one stable primary task class for a RoutingSignals value.

    This is a pure classification of RoutingSignals, so it lives next to the
    type it classifies rather than in adaptive_routing (which consumes a task
    profile but does not define what one is). Fields are read directly off the
    frozen dataclass -- no getattr indirection -- because the shape is known.
    """
    if signals.has_image:
        return "vision"
    if signals.code_task:
        return "code"
    if signals.tools_required:
        return "tool"
    if signals.estimated_input_tokens >= 64_000 or signals.history_chars >= 80_000:
        return "long_context"
    if signals.complexity >= 0.68:
        return "research"
    return "casual"


@dataclass(frozen=True)
class CandidateScore:
    provider: ProviderSpec
    model: ModelSpec
    score: float
    quality: float
    speed: float
    economy: float
    reasons: tuple[str, ...]
    reliability: float = 0.94
    runtime_samples: int = 0
    runtime_confidence: str = "none"
    static_speed: float = 0.0
    runtime_speed: float | None = None
    planned_thinking: str = ""
    planned_effort: str = ""
    matched_usage: tuple[float, float, float] | None = None
    tier_match: bool | None = None


@dataclass(frozen=True)
class RouteDecision:
    pack: str
    pack_label: str
    policy: str
    policy_label: str
    policy_definition: ExecutionPolicy
    execution_intent: ExecutionIntent
    provider: ProviderSpec
    model: ModelSpec
    signals: RoutingSignals
    candidates: tuple[CandidateScore, ...]
    reason: tuple[str, ...]
    # Executable provider-error fallbacks, after current capability/tier gates.
    execution_fallbacks: tuple[CandidateScore, ...] = ()
    # Content-free exclusions help explain why another configured model was not eligible.
    exclusions: tuple[tuple[str, str, str], ...] = ()
    selection_source: str = "policy_ranked"
    overlay_sha256: str = ""
    use_runtime_evidence: bool = True
    # Validated, optional first lead invocation only; never reused for a fallback model.
    decision_controls: tuple[str, str] | None = None
    form_decision_audit: dict | None = None


@dataclass(frozen=True)
class ReviewTarget:
    provider: ProviderSpec
    model: ModelSpec
    reason: str
    role: str = "review"
    reasoning_intent: str = "inherit"
    pack: str = ""
    pack_label: str = ""
    policy: str = ""
    policy_label: str = ""
    requires_substantive_work: bool = False


def _resolved_policy(pack_id: str, policy_id: str) -> tuple[str, str, PolicyDefinition]:
    """Resolve a pack/policy without teaching the router any pack-specific names."""
    pack_key = str(pack_id or "").strip().lower()
    policy_key = str(policy_id or "").strip().lower()
    if pack_key:
        pack = get_policy_pack(pack_key)
        if pack is None:
            raise PolicyPackError(f"policy pack {pack_key!r} is not installed")
    else:
        pack = default_pack()
    if not pack.enabled:
        raise PolicyPackError(f"policy pack {pack.id!r} is not available yet")
    policy = pack.policy(policy_key) if policy_key else pack.policy(pack.default_policy)
    if policy is None:
        policy = pack.policy(pack.default_policy)
    if policy is None:
        raise PolicyPackError(f"policy pack {pack.id!r} has no usable default policy")
    return pack.id, pack.display_name, policy


def normalize_policy(value: str, pack_id: str = "") -> str:
    return _resolved_policy(pack_id, value)[2].id


def policy_label(value: str, pack_id: str = "") -> str:
    return _resolved_policy(pack_id, value)[2].display_name


def pack_label(pack_id: str) -> str:
    return _resolved_policy(pack_id, "")[1]


def pack_short_label(pack_id: str) -> str:
    key = str(pack_id or "").strip().lower()
    if key:
        pack = get_policy_pack(key)
        if pack is None:
            raise PolicyPackError(f"policy pack {key!r} is not installed")
    else:
        pack = default_pack()
    if not pack.enabled:
        raise PolicyPackError(f"policy pack {pack.id!r} is not available yet")
    return pack.short_name


def _message_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text") or "")
            for part in content
            if isinstance(part, dict) and part.get("type") in {None, "text"}
        )
    return ""


def _information_units(text: str) -> float:
    """Approximate request information density without assuming whitespace.

    Space-delimited languages contribute word-like units. CJK/Kana/Hangul
    scripts are dense and commonly omit spaces, so roughly two visible script
    characters count as one unit. This is intentionally a *shape* estimate,
    not language detection and not a semantic classifier.
    """
    value = str(text or "")
    dense = len(_DENSE_SCRIPT.findall(value))
    sparse = _DENSE_SCRIPT.sub(" ", value)
    words = len(_WORD.findall(sparse))
    return float(words) + dense / 2.0


def _request_shape_bonus(text: str) -> float:
    """Return a language-resilient difficulty bonus from request structure.

    Task-specific words are intentionally not the primary signal. The same
    multi-clause/structured request should therefore land in roughly the same
    band when written in Chinese, Japanese, English or an unrecognised
    language. Lexical semantic hints remain a small secondary signal below.
    """
    value = str(text or "").strip()
    if not value:
        return 0.0

    units = _information_units(value)
    bonus = 0.0
    if units >= 7:
        bonus += 0.12
    if units >= 18:
        bonus += 0.08
    if units >= 48:
        bonus += 0.08
    if units >= 140:
        bonus += 0.08

    sentence_parts = [part for part in _SENTENCE_BREAK.split(value) if part.strip()]
    if len(sentence_parts) >= 2:
        bonus += 0.08
    if len(sentence_parts) >= 4:
        bonus += 0.06

    joins = len(_CLAUSE_JOIN.findall(value))
    # Japanese polite requests commonly end in ``してください``; counting that
    # single ``して`` as a second clause would inflate simple one-action turns.
    # Two or more occurrences, however, usually include a connective form such
    # as ``レビューして…修正してください``. Keep only the excess occurrence(s).
    joins += max(0, value.count("して") - 1)
    if joins >= 1 and units >= 6:
        bonus += 0.20
    if joins >= 2:
        bonus += 0.06

    list_items = len(_LIST_ITEM.findall(value))
    if list_items >= 2:
        bonus += 0.10
    if list_items >= 5:
        bonus += 0.06

    # Multiple quoted/typed/relational fragments usually mean constraints or
    # structured inputs. One colon alone is too weak to matter.
    marks = len(_STRUCTURED_MARK.findall(value))
    if marks >= 2:
        bonus += 0.05
    if marks >= 6:
        bonus += 0.05
    return min(0.48, bonus)


def _execution_dimensions(
    text: str,
    *,
    complexity: float,
    history_chars: int,
    history_messages: int,
    tools_required: bool,
    code_task: bool,
    estimated_input_tokens: int,
) -> dict[str, float]:
    """Derive orchestration dimensions without a router LLM.

    These values intentionally describe execution shape rather than subject
    matter. They are bounded hints used by policy packs; hard capability gates
    remain elsewhere.
    """
    value = str(text or "")
    units = _information_units(value)
    sentence_count = len([part for part in _SENTENCE_BREAK.split(value) if part.strip()])
    list_items = len(_LIST_ITEM.findall(value))
    joins = len(_CLAUSE_JOIN.findall(value)) + max(0, value.count("して") - 1)

    breadth = 0.08
    if units >= 18:
        breadth += 0.10
    if units >= 48:
        breadth += 0.12
    if sentence_count >= 3:
        breadth += 0.10
    if list_items >= 2:
        breadth += 0.18
    if list_items >= 5:
        breadth += 0.12
    if joins >= 2:
        breadth += 0.10
    breadth_hits = len(_BREADTH_CUE.findall(value))
    if breadth_hits >= 1:
        breadth += 0.22
    if breadth_hits >= 2:
        breadth += 0.12
    if breadth_hits >= 3:
        breadth += 0.08
    inline_separators = value.count("、") + value.count(",") + value.count("，")
    if inline_separators >= 2:
        breadth += 0.14
    if inline_separators >= 5:
        breadth += 0.08
    if history_messages >= 12:
        breadth += 0.06
    breadth = max(0.0, min(1.0, breadth))

    write_intensity = 0.0
    if _WRITE_ACTION.search(value):
        write_intensity += 0.48
    if code_task and tools_required:
        write_intensity += 0.18
    if re.search(r"\b(?:delete|remove|deploy|commit|merge)\b|(?:删除|部署|提交|合并)|(?:削除|デプロイ|コミット|マージ)", value, re.I):
        write_intensity += 0.24
    write_intensity = max(0.0, min(1.0, write_intensity))

    tool_intensity = 0.0
    if tools_required:
        tool_intensity = 0.62
        if _TOOL_ACTION.search(value) and (_TOOL_TARGET.search(value) or _PATH_OR_URL.search(value)):
            tool_intensity += 0.18
        if list_items >= 3 or breadth >= 0.6:
            tool_intensity += 0.10
    tool_intensity = max(0.0, min(1.0, tool_intensity))

    risk = 0.10 + complexity * 0.18 + write_intensity * 0.34
    if _RISK_ACTION.search(value):
        risk += 0.28
    if code_task and complexity >= 0.7:
        risk += 0.08
    risk = max(0.0, min(1.0, risk))

    parallelizability = breadth * 0.70 + tool_intensity * 0.20 - write_intensity * 0.45
    if list_items >= 3:
        parallelizability += 0.12
    parallelizability = max(0.0, min(1.0, parallelizability))

    context_demand = min(1.0, max(estimated_input_tokens / 120000.0, history_chars / 180000.0))
    verification_value = (complexity * 0.42 + risk * 0.34 + write_intensity * 0.18 + (0.06 if code_task else 0.0))
    verification_value = max(0.0, min(1.0, verification_value))

    latency_sensitivity = max(0.0, 0.62 - complexity * 0.38 - risk * 0.12)
    if _LATENCY_CUE.search(value):
        latency_sensitivity += 0.28
    latency_sensitivity = max(0.0, min(1.0, latency_sensitivity))
    return {
        "breadth": breadth,
        "parallelizability": parallelizability,
        "risk": risk,
        "tool_intensity": tool_intensity,
        "write_intensity": write_intensity,
        "context_demand": context_demand,
        "verification_value": verification_value,
        "latency_sensitivity": latency_sensitivity,
    }


def _tool_schema_name(tool: object) -> str:
    if not isinstance(tool, dict):
        return ""
    function = tool.get("function")
    if isinstance(function, dict):
        return str(function.get("name") or "").strip()
    return str(tool.get("name") or "").strip()


# A media-output request is a *tool requirement*, not a request to make a
# text-chat model impersonate an image/video/audio generator. The tool must be
# visible for this exact Crew turn; these names mirror existing native specs.
# These are conservative, bounded action cues, not vendor/model classifications.
_MEDIA_INFORMATION_ONLY = re.compile(
    r"^\s*(?:如何|怎么|怎样|为什么|为何|什么是|介绍|解释|讲解|比较|对比|原理|请介绍|请解释|请比较|"
    r"how\s+(?:do|can|to|does)|why\b|what\b|explain\b|describe\b|compare\b|tutorial\b|"
    r"教えて|方法は|なぜ|どうやって|어떻게|왜\b)", re.I,
)
# A broad request for audio output is not specifically music, speech or ASR.
# Offer configured output candidates; let the model clarify the intended content.
# These cues prime visibility only. The canonical discovery directory remains
# usable in languages or phrasings not covered here.
_BROAD_AUDIO_OUTPUT = re.compile(
    r"(?:生成|制作|製作|创作|創作).{0,12}(?:音频|音訊|音頻)"
    r"|(?:音声|オーディオ).{0,12}(?:生成|作成|作って)"
    r"|(?:오디오|음성).{0,12}(?:생성|만들)"
    r"|\b(?:generate|create|make)\b.{0,40}\baudio\b"
    r"|\baudio\s+(?:generieren|erstellen|erzeugen)\b"
    r"|\b(?:générer|créer)\s+(?:(?:un|du|de l['’])\s*)?audio\b"
    r"|\b(?:generar|crear|gerar|criar|generare|creare)\s+(?:(?:un|um|una)\s+)?[aá]udio\b"
    r"|(?:создать|сгенерировать)\s+аудио"
    r"|ऑडियो.{0,12}(?:बनाएं|बनाओ|तैयार)"
    r"|অডিও.{0,12}(?:তৈরি|বানাও)", re.I,
)


def broad_audio_output_request(prompt: str) -> bool:
    text, _ = _routing_user_text(str(prompt or ""))
    return bool(text.strip() and not _MEDIA_INFORMATION_ONLY.search(text) and _BROAD_AUDIO_OUTPUT.search(text))


_SPECIALIST_ACTION_TO_TOOL = (
    ("shared_media", "media_specialist", re.compile(
        r"(?:生成|创作|制作|生成|創作|製作).{0,24}(?:音乐|音樂|音效|三维场景|3D场景|世界模型)"
        r"|(?:编辑|修改|編輯|修改|剪辑).{0,24}(?:图像|图片|照片|影像|视频|影片)"
        r"|\b(?:generate|create|compose|make)\b.{0,40}\b(?:music|sound effects?|3d scene|world scene)\b"
        r"|\b(?:edit|modify)\b.{0,40}\b(?:image|picture|video)\b"
        r"|(?:音楽|音響|画像|動画).{0,16}(?:生成して|編集して)|(?:음악|이미지|비디오).{0,16}(?:생성|편집)", re.I)),
    ("image_generation", "generate_image", re.compile(
        r"(?:画画|画(?:一|几)?(?:只|张|幅|个)(?:.{1,24})|(?:画|绘制|绘画|生成|制作|创作)(?:.{0,32}?)(?:插画|图片|图像|海报|封面图|壁纸|照片|图|画))"
        r"|\b(?:draw|paint|illustrate)\b|\b(?:generate|create|make|render)\b.{0,48}\b(?:image|picture|illustration|poster|artwork)\b"
        r"|(?:絵|イラスト).{0,16}描いて|(?:画像|イラスト|絵).{0,14}(?:作って|生成して)|그림.{0,16}(?:그려|만들어)", re.I,
    )),
    ("video_generation", "video_task", re.compile(
        r"(?:生成|制作|创作|做|剪辑)(?:.{0,32}?)(?:短视频|视频|影片|短片|动画)"
        r"|\b(?:generate|create|make|render|produce)\b.{0,48}\b(?:video|clip|film|animation)\b"
        r"|(?:動画|ビデオ).{0,14}(?:生成して|作って)|동영상.{0,14}(?:만들어|생성해)", re.I,
    )),
    ("speech_synthesis", "synthesize_speech", re.compile(
        r"(?:朗读|念出|读出来|配音|合成语音|文字.{0,12}转.{0,6}语音|转成语音|生成语音)"
        r"|\b(?:text.to.speech|read.{0,16}aloud|synthesize.{0,16}speech|narrate)\b"
        r"|(?:読み上げ|音声合成|음성 합성|읽어\s*줘)", re.I,
    )),
    ("ocr_document_understanding", "analyze_image", re.compile(
        r"(?=.*(?:图片|图像|截图|照片|文件|工作区|刚才生成|image|screenshot|workspace|saved|画像|写真|스크린샷))"
        r"(?=.*(?:识别|读取|分析|文字|识字|OCR|ocr|read|analy[sz]e|describe|文字認識|解析|인식|분석)).+", re.I,
    )),
    ("transcription", "transcribe_audio", re.compile(
        r"(?:转写|转录|聽寫|听写|音频.{0,20}(?:转|转录|轉錄).{0,12}文字|语音.{0,12}转文字)"
        r"|\b(?:transcribe|speech.to.text)\b|(?:文字起こし|음성.{0,12}텍스트)", re.I,
    )),    ("information_extraction", "extract_structured", re.compile(
        r"(?:提取|抽取|解析|整理|转成|轉成).{0,48}(?:JSON|Json|json|结构化|結構化|字段|欄位)"
        r"|(?:按|按照).{0,24}(?:JSON|json|schema|字段|欄位).{0,48}(?:提取|抽取|输出|整理|格式)"
        r"|\b(?:extract|parse|convert|structure)\b.{0,60}\b(?:json|schema|fields?)\b"
        r"|(?:JSON|json|スキーマ).{0,20}(?:抽出|変換)|(?:JSON|json).{0,20}(?:추출|변환)", re.I,
    )),
)


def requested_specialist_tools(prompt: str, *, tools: Sequence[dict] = ()) -> tuple[str, ...]:
    """Identify explicit specialist operations only when tools are visible.

    Shared by seven-Type tool routing. No discovery, probes, or permissions.
    An informational request never starts a paid extraction or media tool.
    """
    text, _ = _routing_user_text(str(prompt or ""))
    text = text.strip()
    if not text or _MEDIA_INFORMATION_ONLY.search(text):
        return ()
    visible = {_tool_schema_name(tool) for tool in tools}
    matched = {tool for _task, tool, pattern in _SPECIALIST_ACTION_TO_TOOL
               if tool in visible and pattern.search(text)}
    if broad_audio_output_request(text):
        audio_candidates = visible & {"synthesize_speech", "media_specialist"}
        # A shared media tool that can only edit images/videos is not an audio
        # output candidate. Preserve independently matched non-audio actions.
        for tool in tools:
            if _tool_schema_name(tool) != "media_specialist":
                continue
            function = tool.get("function", tool)
            params = function.get("parameters")
            props = params.get("properties") if isinstance(params, dict) else None
            task = props.get("task") if isinstance(props, dict) else None
            tasks = task.get("enum") if isinstance(task, dict) else None
            if isinstance(tasks, list) and not {"audio_generation", "music_generation"}.intersection(tasks):
                audio_candidates.discard("media_specialist")
        matched.update(audio_candidates)
    return tuple(dict.fromkeys(tool for _task, tool, _pattern in _SPECIALIST_ACTION_TO_TOOL
                               if tool in matched))


def requested_media_tools(prompt: str, *, tools: Sequence[dict] = ()) -> tuple[str, ...]:
    """Compatibility spelling for the four media task contracts."""
    return tuple(name for name in requested_specialist_tools(prompt, tools=tools)
                 if name not in {"extract_structured", "analyze_image"})


def infer_tools_required(
    prompt: str,
    *,
    tools: Sequence[dict] = (),
    history: Sequence[dict] = (),
) -> bool:
    """Infer whether the *current turn* needs an external tool.

    This intentionally does not answer whether tools are installed. It only
    recognizes explicit external actions (web/files/shell/etc.), direct tool
    references, or a short "continue" after an immediately preceding tool
    interaction. Ambiguous analytical requests remain tool-free for routing.
    """
    text, _ = _routing_user_text(str(prompt or ""))
    if not text.strip():
        return False

    folded = text.casefold()
    for tool in tools:
        name = _tool_schema_name(tool)
        if not name:
            continue
        # Exact function-name mentions are a strong structured signal and work
        # regardless of the surrounding natural language.
        token = re.escape(name.casefold())
        if re.search(rf"(?<![a-z0-9_.:-]){token}(?![a-z0-9_.:-])", folded):
            return True

    if requested_specialist_tools(text, tools=tools):
        return True
    if _TOOL_INTRINSIC.search(text):
        return True
    if _TOOL_EXPLICIT.search(text) and _TOOL_ACTION.search(text):
        return True
    if _TOOL_ACTION.search(text) and (_TOOL_TARGET.search(text) or _PATH_OR_URL.search(text)):
        return True

    if _CONTINUE_CUE.search(text):
        # Preserve tool continuity only when the recent transcript actually
        # contains tool traffic. A generic "continue" in a prose discussion
        # must not become a tool requirement.
        for message in list(history)[-6:]:
            if not isinstance(message, dict):
                continue
            if str(message.get("role") or "") == "tool" or message.get("tool_calls"):
                return True
    return False


# Semantic hints are deliberately small and language-aware. They may improve
# declared task-type fit but NEVER bypass adapter/protocol/capability gates.
_TASK_INTENT_RULES = (
    ("translation_summarization", re.compile(r"\b(?:translate|translation|summari[sz]e|summary)\b|翻译|翻譯|摘要|总结|總結|翻訳|要約|번역|요약", re.I)),
    ("information_extraction", re.compile(r"\b(?:extract|extraction|parse|classify)\b|抽取|提取|分类|分類|抽出|分類|추출|분류", re.I)),
    ("workflow", re.compile(r"\b(?:workflow|automate|automation)\b|工作流|自动化|自動化|ワークフロー|자동화", re.I)),
    ("ocr_document_understanding", re.compile(r"\b(?:ocr|read.*(?:image|scan|document))\b|识别文字|识别图片文字|图片文字|文字识別|画像の文字|문자인식", re.I)),
    ("video_understanding", re.compile(r"\b(?:analy[sz]e|summari[sz]e|understand|describe).{0,24}\bvideo\b|(?:分析|理解|总结|描述).{0,12}视频|视频.{0,8}(?:分析|理解|总结|描述)|影片.{0,8}(?:分析|理解|摘要)|動画.{0,8}(?:解析|要約)|동영상.{0,8}(?:분석|요약)", re.I)),
    ("transcription", re.compile(r"\b(?:transcribe|speech.to.text)\b|语音转写|转录音频|轉錄語音|音声文字起こし|음성 전사", re.I)),
    ("image_generation", re.compile(r"\b(?:generate|create|draw).{0,20}\b(?:image|picture|illustration)\b|(?:生成|制作|画|绘制)(?:一张|一幅|这张)?(?:图片|图像|插画)|画像生成|이미지 생성", re.I)),
    ("video_generation", re.compile(r"\b(?:generate|create).{0,20}\bvideo\b|(?:生成|制作)视频|動画生成|동영상 생성", re.I)),
    ("audio_generation", re.compile(r"\b(?:generate|create).{0,20}\b(?:audio|speech|music)\b|(?:生成|制作)(?:音频|语音)|音声生成|오디오 생성", re.I)),
)


def _task_intents(text: str, *, code_task: bool, has_image: bool) -> tuple[str, ...]:
    intents = [name for name, pattern in _TASK_INTENT_RULES if pattern.search(text)]
    if code_task:
        intents.append("code_generation")
    # Keep task-fit hint aligned with the same action grammar used for
    # per-turn tool routing; these hints are not execution authorization.
    if not _MEDIA_INFORMATION_ONLY.search(text.strip()):
        intents.extend(task for task, _tool, pattern in _SPECIALIST_ACTION_TO_TOOL
                       if pattern.search(text))
    if has_image:
        intents.append("multimodal_understanding")
    return tuple(dict.fromkeys(intents))


def build_signals(
    prompt: str,
    history: Sequence[dict],
    *,
    has_image: bool,
    tools_required: bool | None = None,
    tools_available: bool | None = None,
    tools_expected: bool | None = None,
    reasoning_effort: str = "",
    tool_schemas: Sequence[dict] = (),
) -> RoutingSignals:
    raw_prompt = str(prompt or "")
    text, _wrapped = _routing_user_text(raw_prompt)
    # ``tools_expected`` remains accepted for source compatibility, but its old
    # "tools are installed" meaning is retired. Production callers pass the
    # two explicit dimensions below.
    if tools_required is None:
        tools_required = bool(tools_expected)
    if tools_available is None:
        # Legacy ``tools_expected=True`` implied both dimensions. Keep that
        # behavior only for external/old callers; production code passes the
        # explicit availability bit.
        tools_available = bool(tools_expected)
    history_chars = 0
    history_tokens = 0
    pinned_tokens = 0
    history_messages = 0
    for msg in history:
        if not isinstance(msg, dict):
            continue
        content = _message_text(msg.get("content"))
        cost = 8 + _token_estimate(msg)
        history_tokens += cost
        if msg.get("role") == "system":
            pinned_tokens += cost
        # Provider-private/tool/system traffic is not user-visible task history
        # and should not influence task-complexity routing.
        if str(msg.get("role") or "") not in {"user", "assistant"}:
            continue
        if not content:
            continue
        clean, _ = _routing_user_text(content) if msg.get("role") == "user" else (content, False)
        history_chars += len(clean)
        history_messages += 1
    chars = len(text)
    effort = str(reasoning_effort or "").lower()
    complexity = 0.18
    # Language-resilient request shape is the main short-request signal.  This
    # prevents a substantial Chinese/Japanese/etc. request from being scored as
    # trivial merely because its exact verbs are absent from an English-centric
    # keyword table.
    complexity += _request_shape_bonus(text)
    if chars > 1200:
        complexity += 0.12
    if chars > 5000:
        complexity += 0.12
    if history_chars > 12000:
        complexity += 0.10
    if history_chars > 60000:
        complexity += 0.10
    # Long-running work: many turns already spent on the same task.
    if history_messages > 30:
        complexity += 0.06
    if _COMPLEX.search(text):
        # Semantic vocabulary is only a weak hint now; it must never be the
        # sole reason a task is considered difficult.
        complexity += 0.08
    code_match = bool(_CODE.search(text))
    complex_match = bool(_COMPLEX.search(text))
    if code_match:
        complexity += 0.12
    # A request that is both explicitly analytical/multi-step and code-oriented
    # is materially harder even when no tools are available. This replaces the
    # old false signal where merely *having* tools inflated every request.
    if code_match and complex_match:
        complexity += 0.06
    # Tool *availability* is not evidence that this request is difficult.
    # Only a required tool that is actually available becomes a capability gate;
    # neither dimension inflates task complexity by itself.
    if has_image:
        complexity += 0.08
    if effort in {"high", "xhigh", "max"}:
        complexity += 0.22
    elif effort in {"medium"}:
        complexity += 0.10
    if _SIMPLE.search(text) and chars < 1000:
        complexity -= 0.14
    complexity = max(0.0, min(1.0, complexity))
    # Capability/context gating must still reflect the bytes actually sent to
    # the provider. Only *difficulty heuristics* use the cleaned user view.
    prompt_cost = 8 + _token_estimate({"role": "user", "content": raw_prompt})
    # ACP supplies a current-image presence bit, not the full attachment count.
    # Charge one allowance here; the actual wire projection checks every image.
    prompt_cost += 1024 if has_image else 0
    overhead = 16 + _token_estimate(tool_schemas)
    estimated = overhead + prompt_cost + history_tokens
    active_estimate = overhead + prompt_cost + pinned_tokens
    dimensions = _execution_dimensions(
        text, complexity=complexity, history_chars=history_chars, history_messages=history_messages,
        tools_required=bool(tools_required), code_task=code_match, estimated_input_tokens=estimated,
    )
    base = RoutingSignals(
        prompt_chars=chars,
        history_chars=history_chars,
        history_messages=history_messages,
        has_image=bool(has_image),
        tools_available=bool(tools_available),
        tools_required=bool(tools_required),
        reasoning_effort=effort,
        code_task=code_match,
        complexity=complexity,
        estimated_input_tokens=estimated,
        estimated_active_tokens=active_estimate,
        task_intents=_task_intents(text, code_task=code_match, has_image=bool(has_image)),
        **dimensions,
    )
    # Task classes are intentionally coarse and deterministic. They are used
    # only to compare this model with its own recent outcomes on similar work;
    # no Router LLM is introduced.
    return RoutingSignals(**{**base.__dict__, "task_profile": task_profile_for_signals(base)})


def _routing_fact_meta(model: ModelSpec, field: str) -> tuple[str, str]:
    for name, source, confidence in getattr(model, "routing_provenance", ()) or ():
        if str(name) == field:
            return str(source or "unknown"), str(confidence or "unknown")
    return (
        str(getattr(model, "routing_source", "unknown") or "unknown"),
        str(getattr(model, "routing_confidence", "unknown") or "unknown"),
    )


def _finite_hint(value: object) -> bool:
    """Exclude invalid legacy scores before either ranking or tier curation."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _hint(model: ModelSpec, name: str, default: float) -> float:
    value = getattr(model, name, None)
    if _finite_hint(value):
        bounded = max(0.0, min(1.0, float(value)))
        field = name.removeprefix("routing_")
        _source, confidence = _routing_fact_meta(model, field)
        # Static catalogue grades are estimates, NOT task outcome measurements.
        # Damp ALL low/medium metadata consistently across provider instances;
        # otherwise an official endpoint's guesses can dominate a relay model
        # that has the same valid capability declarations but no curated grade.
        if confidence in {"low", "medium"}:
            weight = 0.25 if confidence == "low" else 0.35
            return default + (bounded - default) * weight
        return bounded
    return default


_PRIOR_BASE = 0.58
# Hard cap on how far a derived soft prior may move from the 0.58 base. Kept
# small and bounded so ANY hand-filled routing_quality/speed/economy score
# (0.0..1.0) can still dominate it: this is a tie-break hint between otherwise
# indistinguishable models, never a measured-quality claim.
_PRIOR_SPAN = 0.12


def _bounded_prior(base: float, offset: float) -> float:
    """Clamp a derived prior to base +/- _PRIOR_SPAN, then to [0,1]."""
    moved = base + max(-_PRIOR_SPAN, min(_PRIOR_SPAN, offset))
    return max(0.0, min(1.0, moved))


def _derived_priors(model: ModelSpec) -> tuple[float, float, float, list[str]]:
    """Bounded static priors from explicitly declared routing tiers only.

    Functional declarations describe eligibility and task fit, not general
    intelligence, throughput or price. The same prior is used by lead,
    worker and specialist ranking; no extra I/O or provider calls.
    """
    q_off = s_off = e_off = 0.0
    reasons: list[str] = []
    signals: list[str] = []

    # DECLARED tier is the strongest (still bounded) signal. Only manual ``tier``
    # and explicit ``routing_tiers`` count here; learned/speed tiers do not.
    declared_tiers: set[str] = set()
    manual = str(getattr(model, "tier", "") or "").strip().lower()
    if manual in {"fast", "balanced", "strong"}:
        declared_tiers.add(manual)
    for raw in getattr(model, "routing_tiers", ()) or ():
        tier = str(raw or "").strip().lower()
        if tier in {"fast", "balanced", "strong"}:
            declared_tiers.add(tier)
    if "strong" in declared_tiers:
        q_off += 0.10
        signals.append("declared strong")
    if "fast" in declared_tiers:
        s_off += 0.10
        signals.append("declared fast")
    if "balanced" in declared_tiers and not (declared_tiers & {"strong", "fast"}):
        q_off += 0.02
        s_off += 0.02
        signals.append("declared balanced")

    if signals:
        reasons.append("declared routing-tier prior (unverified): " + ", ".join(signals))
    return (
        _bounded_prior(_PRIOR_BASE, q_off),
        _bounded_prior(_PRIOR_BASE, s_off),
        _bounded_prior(_PRIOR_BASE, e_off),
        reasons,
    )


def _model_priors(model: ModelSpec) -> tuple[float, float, float, list[str]]:
    # Missing grades use neutral or explicit tier priors. Functional drawer
    # fields affect eligibility and task-specific fit, not global quality.
    derived_q, derived_s, derived_e, derived_reasons = _derived_priors(model)
    reasons: list[str] = []
    # Window length is a capacity constraint, not evidence of reasoning quality.
    # Long-context suitability is scored separately against the actual task.
    routing_source = str(getattr(model, "routing_source", "unknown") or "unknown")
    routing_confidence = str(getattr(model, "routing_confidence", "unknown") or "unknown")
    if any(_finite_hint(value) for value in (model.routing_quality, model.routing_speed, model.routing_economy)):
        # A hand-filled score is present; _hint below returns it (damped by its
        # own confidence) and overrides the derived default for that field.
        reasons.append(f"routing metadata {routing_source}/{routing_confidence}")
    else:
        reasons.extend(derived_reasons)
    return (
        _hint(model, "routing_quality", derived_q),
        _hint(model, "routing_speed", derived_s),
        _hint(model, "routing_economy", derived_e),
        reasons,
    )


def _modalities(values: Sequence[str]) -> frozenset[str]:
    """One normalization rule for eligibility, preference and cold-start."""
    return frozenset(str(value).strip().lower() for value in values)


# All 39 drawer fields have one explicit responsibility in runtime or audit.
# A field being visible in the drawer never means it is safe to rank model quality
# or to send unsupported wire parameters. Expose this taxonomy in diagnostics.
_DRAWER_GATE_FIELDS = frozenset({"task_types", "input_modalities", "output_modalities",
    "tool_use", "context_window", "max_output_tokens", "api_mode", "speech_protocol", "transcription_protocol", "video_protocol", "media_protocol", "version_status"})
_DRAWER_EXECUTION_FIELDS = frozenset({"reasoning_supported", "reasoning_can_disable",
    "effort_supported_levels", "effort_requires_thinking", "parallel_tool_calls", "structured_outputs",
    "json_mode", "streaming", "reasoning_budget_max", "temperature_adjustable",
    "top_p_adjustable", "seed_supported", "logprobs_supported", "computer_use"})
_DRAWER_COST_FIELDS = frozenset({"price_currency", "input_price_per_million",
    "output_price_per_million", "batch_api", "prompt_cache", "requests_per_minute",
    "tokens_per_minute"})
_DRAWER_AUDIT_FIELDS = frozenset({"release_date", "deprecation_date",
    "replacement_model", "open_weights", "license", "benchmark_note"})


def drawer_field_use(model: ModelSpec) -> dict[str, list[str]]:
    """Content-free audit of user statements active for this exact deployment.

    The execution list says a field is *relevant* to execution; it does not
    claim a caller supports every advertised transport parameter. Price and
    region/plan caveats cannot safely become global economy scores.
    """
    active = set(model.manual_capability_fields) | {name for name, _ in model.active_profile}
    return {
        "eligibility": sorted(active & _DRAWER_GATE_FIELDS),
        "execution_constraints": sorted(active & _DRAWER_EXECUTION_FIELDS),
        "billing_and_limits": sorted(active & _DRAWER_COST_FIELDS),
        "lifecycle_and_audit": sorted(active & _DRAWER_AUDIT_FIELDS),
    }


def _declared_task_alignment(model: ModelSpec, signals: RoutingSignals) -> set[str]:
    """Task hints usable in the current transport, not verified expertise."""
    supported = {str(value).lower() for value in model.task_types}
    # ACP currently transports text and image input, NOT native audio/video
    # payloads or image/video generation. Such requests must not receive a
    # fictitious modality bonus from mere imported model declarations.
    executable_hints = {"code_generation", "translation_summarization", "information_extraction",
                        "workflow", "ocr_document_understanding", "multimodal_understanding"}
    aligned = set(signals.task_intents) & supported & executable_hints
    if "multimodal_understanding" in aligned and not signals.has_image:
        aligned.discard("multimodal_understanding")
    if "ocr_document_understanding" in aligned and not signals.has_image:
        aligned.discard("ocr_document_understanding")
    # The input modality is a necessary but not sufficient condition.
    if signals.has_image and "image" not in _modalities(model.input_modalities):
        aligned -= {"multimodal_understanding", "ocr_document_understanding"}
    return aligned


def _declared_task_fit(model: ModelSpec, signals: RoutingSignals, fit_profile: object = None) -> tuple[float, list[str]]:
    """Small task-fit tie-break, not performance measurement or model lock-in."""
    aligned = _declared_task_alignment(model, signals)
    if not aligned:
        return 0.0, []
    # Shape the preference in the *policy pack*, not a vendor-specific lookup.
    # An imported claim is weaker than a verified outcome and cannot act as a
    # hard gate or a proxy for model intelligence.
    strength = _task_fit_bonus(model, fit_profile)
    return strength, ["declared task fit (unverified): " + ", ".join(sorted(aligned)) +
                      f" (bounded +{strength:.3f})"]


def _task_fit_bonus(model: ModelSpec, fit_profile: object = None) -> float:
    """Existing bounded declaration preference shared by all model roles."""
    strength = max(0.0, min(0.08, float(getattr(fit_profile, "task_match_bonus", 0.015))))
    return strength * (0.75 if "task_types" in model.manual_capability_fields else 1.0)


def _supplemental_fit(model: ModelSpec, signals: RoutingSignals) -> tuple[float, list[str]]:
    """Bounded preferences only when current ACP can plausibly benefit."""
    values = dict(model.active_profile)
    bonus = 0.0
    reasons: list[str] = []
    if (signals.tools_required and signals.tools_available and model.tool_use is True
            and signals.parallelizability >= 0.65 and values.get("parallel_tool_calls") is True):
        bonus += 0.004
        reasons.append("declared parallel tool preference (unverified)")
    if ("information_extraction" in signals.task_intents
            and values.get("structured_outputs") is True):
        bonus += 0.005
        reasons.append("declared structured-output preference (unverified)")
    if signals.latency_sensitivity >= 0.65 and values.get("streaming") is True:
        bonus += 0.003
        reasons.append("declared streaming preference (unverified)")
    # Do not rank on user-provided pricing without normalized product, currency,
    # pricing region and caching conditions; or assume batch/computer-use APIs
    # work in an ACP chat session simply because research says they exist.
    return bonus, reasons


def _eligible(provider: ProviderSpec, model: ModelSpec, signals: RoutingSignals, *,
              context_limit: int | None = None) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    chat_exclusion, bound_transport = chat_admission(provider, model)
    if chat_exclusion:
        return False, [chat_exclusion]
    # The shared ACP selection gate above handles task/API/output eligibility.
    # Mode routing adds live task- and policy-dependent constraints below.
    profile = dict(model.active_profile)
    status = str(profile.get("version_status") or "").strip().lower()
    if status in {"preview", "legacy", "deprecated"}:
        reasons.append(f"declared lifecycle {status} (unverified)")
    if model.manual_capability_fields:
        reasons.append("user-declared (unverified): " + ", ".join(model.manual_capability_fields))
    modalities = _modalities(model.input_modalities)
    # Non-text outputs were excluded by the shared ACP eligibility gate.
    if signals.has_image and modalities and "image" not in modalities and "unknown" not in modalities:
        return False, ["image input unsupported" +
                       (" (user-declared, unverified)" if "input_modalities" in model.manual_capability_fields else "")]
    if signals.tools_required and signals.tools_available and model.tool_use is False:
        return False, ["tool use unsupported" +
                       (" (user-declared, unverified)" if "tool_use" in model.manual_capability_fields else "")]
    window = effective_context_window(model.context_window, context_limit)
    active = (signals.estimated_active_tokens if signals.estimated_active_tokens is not None
              else signals.estimated_input_tokens)
    if window and active > context_input_budget(window, model.max_output_tokens):
        return False, ["active input exceeds context budget after output reservation"]
    # Preserve the existing preference for a model that can carry the whole
    # transcript. The common user ceiling alone must not exclude every model
    # merely because older history may need the existing wire projection.
    if model.context_window and signals.estimated_input_tokens > context_input_budget(
            model.context_window, model.max_output_tokens):
        return False, ["context window too small" +
                       (" (user-declared, unverified)" if "context_window" in model.manual_capability_fields else "")]
    if window and signals.estimated_input_tokens > context_input_budget(window, model.max_output_tokens):
        reasons.append("historical context may need wire projection under user ceiling")
    # Low-level callers may still supply an explicit effort as a hard capability
    # constraint. Since 0.1.5 the normal Tiga Type UI never does this: Types own
    # effort internally and choose it only after routing to a concrete model.
    # Keeping this gate makes the router safe for diagnostics/custom callers.
    if signals.reasoning_effort:
        requested = str(signals.reasoning_effort).lower()
        supported = {str(x).lower() for x in model.effort_supported_levels}
        fixed = str(model.reasoning_fixed_level or "").lower()
        if requested not in supported and requested != fixed:
            return False, ["requested effort unsupported"]
        if (model.thinking_preference == "off" or model.reasoning_supported is False):
            effective = resolve_thinking_mode(model, model.thinking_preference)
            if not effort_is_active(model, effective):
                return False, ["requested effort conflicts with locked or unsupported thinking"]
        reasons.append("requested effort supported")
    if signals.has_image and "image" in modalities:
        reasons.append("image capable")
    if signals.tools_required and signals.tools_available and model.tool_use is True:
        reasons.append("deployment-verified tools" if model.capability_source == "deployment-probe"
                       else "user-declared tools (unverified)" if "tool_use" in model.manual_capability_fields
                       else "tool capable")
    # Explicit Off needs a wire mapping. AUTO is negotiated after selection.
    if (model.thinking_preference == "off" and model.reasoning_can_disable is True
            and resolve_thinking_mode(model, model.thinking_preference) == "off"
            and reasoning_off_contract(bound_transport, model).state == "unmapped"):
        return False, ["thinking=off has no installed transport mapping"]
    return True, reasons


def _prefer_declared_capabilities(rows: list[CandidateScore], signals: RoutingSignals) -> list[CandidateScore]:
    """Prefer declared input/tool capabilities; only guess if none are declared."""
    if not signals.has_image and not (signals.tools_required and signals.tools_available):
        return rows
    confirmed = [r for r in rows if
        (not signals.has_image or "image" in _modalities(r.model.input_modalities))
        and (not (signals.tools_required and signals.tools_available) or r.model.tool_use is True)]
    return confirmed or rows


def _default_learned_tier(provider_id: str, model_id: str) -> str:
    """Look up a runtime-learned tier; never raise into routing."""
    try:
        from ..governance.rsi_extension import approved_quality_roles
        if approved_quality_roles().get((provider_id, model_id)) == "strong":
            return "strong"
        from ..learned_tiers import LearnedTierStore
        return LearnedTierStore().learned_tier(provider_id, model_id)
    except Exception:
        return ""


def _route_tier_snapshot() -> tuple[Callable[[str, str], str], Callable[[str, str, str], None]]:
    """Load learned roles at most once per route, including large relay catalogs.

    Curated roles never trigger a read. Keep changes learned during this route in
    the same snapshot so selection and fallback use a consistent effective tier.
    This is request-local: no stale global cache or cross-provider identity mix.
    """
    tiers: dict[tuple[str, str], str] | None = None

    def lookup(provider_id: str, model_id: str) -> str:
        nonlocal tiers
        if tiers is None:
            try:
                from ..learned_tiers import LearnedTierStore
                tiers = {key: row.tier for key, row in LearnedTierStore().all_learned().items()}
            except Exception:
                tiers = {}
            try:
                from ..governance.rsi_extension import approved_quality_roles
                tiers.update(approved_quality_roles())
            except Exception:
                pass
        return tiers.get((provider_id, model_id), "")

    def update(provider_id: str, model_id: str, tier: str) -> None:
        if tiers is not None:
            tiers[(provider_id, model_id)] = tier

    return lookup, update


def _no_learned_tier(_provider_id: str, _model_id: str) -> str:
    return ""


def _model_has_curated_tier(model: ModelSpec) -> bool:
    """True when a model's tier is an authoritative fact, not learnable.

    A manual ``tier``, explicit ``routing_tiers``, or any curated routing metric
    (quality/speed/economy) is authoritative. Such a model is never moved by the
    runtime learner. Everything else (a bare relay model id) is learnable.
    """
    if str(getattr(model, "tier", "") or "").strip().lower() in {"fast", "balanced", "strong"}:
        return True
    for raw in getattr(model, "routing_tiers", ()) or ():
        if str(raw or "").strip().lower() in {"fast", "balanced", "strong"}:
            return True
    return any(_finite_hint(value) for value in (model.routing_quality, model.routing_speed, model.routing_economy))


def _maybe_learn_tier(provider: ProviderSpec, model: ModelSpec, evidence, *,
                      learned_lookup: Callable[[str, str], str] = _default_learned_tier) -> str:
    """Hot-path-safe hook: let Dyna evidence move a learned tier one step.

    Delegates every gate (high confidence, one step, throttle, audit) to
    learned_tiers.observe_and_maybe_learn. Never raises into routing.
    """
    # The learner already rejects curated and non-high-confidence rows.
    # Reject them before touching Gaia, filesystem paths or the tier ledger.
    if _model_has_curated_tier(model) or getattr(evidence, "confidence", "none") != "high":
        return ""
    try:
        from ..governance.rsi_extension import approved_quality_roles
        if approved_quality_roles().get((provider.id, model.model_id)) == "strong":
            # An explicit audited/expiring SV-approved role is not a legacy
            # speed-derived strong row to demote through learned_tiers.
            return ""
        from ..learned_tiers import observe_and_maybe_learn
        change = observe_and_maybe_learn(
            provider_id=provider.id,
            model_id=model.model_id,
            effective_tier=model_tiers(model, learned_lookup=learned_lookup)[0],
            has_curated_tier=_model_has_curated_tier(model),
            runtime_speed=getattr(evidence, "runtime_speed", None),
            reliability=float(getattr(evidence, "reliability", 0.0) or 0.0),
            confidence=str(getattr(evidence, "confidence", "none") or "none"),
            samples=int(getattr(evidence, "samples", 0) or 0),
        )
        return str(change.get("to") or "") if change else ""
    except Exception:
        return ""


def model_tiers(model: ModelSpec, *, learned_lookup=_default_learned_tier) -> tuple[str, ...]:
    """Many-to-many roles; prefer manual/curated facts, then learned evidence.

    Never infer a model's quality tier from its ID. ``learned_lookup`` is injectable.
    """
    manual = str(getattr(model, "tier", "") or "").strip().lower()
    if manual in {"fast", "balanced", "strong"}:
        return (manual,)

    explicit: list[str] = []
    for raw in getattr(model, "routing_tiers", ()) or ():
        tier = str(raw or "").strip().lower()
        if tier in {"fast", "balanced", "strong"} and tier not in explicit:
            explicit.append(tier)
    if explicit:
        return tuple(explicit)

    q, s, e = model.routing_quality, model.routing_speed, model.routing_economy
    hints = [value for value in (q, s, e) if isinstance(value, (int, float))]
    inferred: list[str] = []
    if hints:
        quality = float(q) if isinstance(q, (int, float)) else 0.58
        speed = float(s) if isinstance(s, (int, float)) else 0.58
        economy = float(e) if isinstance(e, (int, float)) else 0.58
        fast_score = (speed + economy) / 2
        if quality >= 0.80:
            inferred.append("strong")
        if fast_score >= 0.78:
            inferred.append("fast")
        # Balanced means a useful quality/latency/cost compromise, not merely
        # "we could not classify it". A near-flagship value model may therefore
        # be both strong and balanced.
        if (quality >= 0.68 and fast_score >= 0.60) or not inferred:
            inferred.append("balanced")
        return tuple(dict.fromkeys(inferred))

    # No curated tier or metadata. Only a high-confidence speed observation
    # can infer a fast role. Speed/reliability never certifies strong quality.
    learned = ""
    try:
        learned = str(learned_lookup(model.provider_id, model.model_id) or "").strip().lower()
    except Exception:
        learned = ""
    if learned in {"fast", "balanced"}:
        return (learned,)

    # Legacy learned "strong" from speed-only evidence cannot certify quality.
    # Treat it as unclassified rather than quietly preserving a false claim.
    if learned == "strong":
        try:
            from ..governance.rsi_extension import approved_quality_roles
            if approved_quality_roles().get((model.provider_id, model.model_id)) == "strong":
                return ("strong",)
        except Exception:
            pass
        return ("balanced",)

    # Missing evidence defaults to balanced; names are not quality proofs.
    return ("balanced",)


def model_tier(model: ModelSpec) -> str:
    """Primary routing role for backwards-compatible labels/debug output."""
    return model_tiers(model)[0]


def model_in_tier(model: ModelSpec, pool: str) -> bool:
    pool = str(pool or "any").strip().lower()
    return pool == "any" or pool in model_tiers(model)


def _in_pool(model: ModelSpec, pool: str, *,
             learned_lookup: Callable[[str, str], str] = _default_learned_tier) -> bool:
    return pool == "any" or pool in model_tiers(model, learned_lookup=learned_lookup)


def _tier_affinity(model: ModelSpec, pool: str, fallback: str, *,
                   learned_lookup: Callable[[str, str], str] = _default_learned_tier) -> float:
    """Soft role preference, not an eligibility proof."""
    return 0.035 if fallback == "prefer" and pool != "any" and _in_pool(
        model, pool, learned_lookup=learned_lookup
    ) else 0.0


def _reasoning_alignment(
    policy: ExecutionPolicy | ExecutionIntent, model: ModelSpec, signals: RoutingSignals,
    *, role: str = "lead", stage: str = "planning", routing: RoutingProfile | None = None,
    preview: tuple[str, str] | None = None,
) -> tuple[float, list[str]]:
    """Small score adjustment for the user's per-model Thinking preference.

    The preference itself remains a hard per-model lock. This only stops a Type
    whose character clearly wants thinking ON/OFF from needlessly preferring a
    peer model that the user has locked in the opposite state. It is deliberately
    a small tie-breaker: capabilities and the Type's quality/speed/economy goal
    still dominate routing.
    """
    profile = getattr(policy, "auto_reasoning", None)
    strategy = str(getattr(profile, "thinking", "inherit") or "inherit")
    context = ReasoningInvocation(
        complexity=float(getattr(signals, "complexity", 0.0) or 0.0),
        code_task=bool(getattr(signals, "code_task", False)),
        tools_expected=bool(getattr(signals, "tools_required", False)),
        has_image=bool(getattr(signals, "has_image", False)),
        role=role,
        stage=stage,
    )
    suggested = thinking_auto_suggestion(strategy, context)
    if suggested not in {"on", "off"}:
        return 0.0, []
    effective = (preview[0] if preview is not None else resolve_thinking_mode(
        model, getattr(model, "thinking_preference", "auto"), suggested
    ))
    if not effective:
        return 0.0, []
    fit = getattr(routing or getattr(policy, "routing", None), "fit", None)
    if effective == suggested:
        bonus = (
            float(getattr(fit, "thinking_on_align_bonus", 0.035))
            if suggested == "on" else float(getattr(fit, "thinking_off_align_bonus", 0.025))
        )
        return bonus, [f"thinking preference aligns with {suggested}"]
    penalty = (
        float(getattr(fit, "thinking_on_conflict_penalty", 0.050))
        if suggested == "on" else float(getattr(fit, "thinking_off_conflict_penalty", 0.035))
    )
    return -penalty, [f"thinking preference locked {effective}"]


def _invocation_speed_fit(rows: list[CandidateScore], signals: RoutingSignals,
                          adaptive: AdaptiveRoutingSnapshot, speed_weight: float,
                          alpha_cap: float) -> list[CandidateScore]:
    """Use matched request-plan latency only when comparable peers exist.

    Preserve old scores with insufficient evidence, preserve quality/economy,
    and never interpret a relative effort name as intelligence.
    """
    if not adaptive.invocation_latency and not adaptive.invocation_usage:
        return rows
    matched = {}
    usage_rows = []
    for row in rows:
        key = invocation_latency_key(execution_binding(row.provider, row.model),
            signals.task_profile, signals.estimated_input_tokens,
            row.planned_thinking or "default", row.planned_effort or "default")
        if key in adaptive.invocation_latency:
            matched[(row.provider.id, row.model.model_id)] = adaptive.invocation_latency[key]
        usage_rows.append(replace(row, matched_usage=adaptive.invocation_usage[key])
                          if key in adaptive.invocation_usage else row)
    rows = usage_rows
    if len(matched) < 2:
        return rows
    lo = min(v[0] for v in matched.values())
    hi = max(v[0] for v in matched.values())
    # Avoid magnifying negligible measurement noise into extreme rankings.
    span = max(math.log(1.5), hi - lo)
    out = []
    for row in rows:
        sample = matched.get((row.provider.id, row.model.model_id))
        if sample is None:
            out.append(row)
            continue
        latency, n = sample
        runtime = 0.5 + 0.6 * ((lo + hi) / 2 - latency) / span
        alpha = min(adaptive.profile.speed_blend_ceiling, max(0.0, alpha_cap)) * min(1.0, n / max(1, adaptive.profile.sample_full))
        # Use the original speed prior, not a second blend of mixed-mode latency.
        speed = (1 - alpha) * row.static_speed + alpha * runtime
        out.append(replace(row, speed=speed, score=row.score + speed_weight * (speed - row.speed),
            runtime_speed=runtime, reasons=row.reasons + (f"matched invocation latency ({n:.1f} effective samples)",)))
    return out


def _weights_from_routing(routing: RoutingProfile, complexity: float, task_profile: str = "") -> tuple[float, float, float]:
    q = float(routing.quality)
    s = float(routing.speed)
    e = float(routing.economy)
    shift = routing.complexity_shift
    if shift.mode == "adaptive":
        delta = (complexity - float(getattr(shift, "center", 0.5))) * shift.strength
        q += delta
        s -= delta * float(getattr(shift, "speed_share", 0.55))
        e -= delta * float(getattr(shift, "economy_share", 0.45))
    elif shift.mode == "threshold" and complexity > shift.threshold:
        q += shift.quality_add
        # Keep the original speed/economy ratio while buying more quality.
        rest = max(1e-9, s + e)
        s -= shift.quality_add * (s / rest)
        e -= shift.quality_add * (e / rest)
    # Policy-only task preference; never a model-name qualification gate.
    offsets = next((bias for task, bias in routing.task_biases if task == task_profile), (0.0, 0.0, 0.0))
    q, s, e = q + offsets[0], s + offsets[1], e + offsets[2]
    q, s, e = max(0.0, q), max(0.0, s), max(0.0, e)
    total = q + s + e
    if total <= 0:
        return (1.0, 0.0, 0.0)
    return q / total, s / total, e / total


def _adaptive_strengths(routing: RoutingProfile, q_w: float, s_w: float) -> tuple[float, float, int]:
    profile = routing.adaptive
    if not profile.enabled:
        return 0.0, 0.0, int(profile.history_limit)
    speed_alpha = profile.speed_alpha_base + profile.speed_alpha_speed_weight * s_w
    speed_alpha = max(profile.speed_alpha_min, min(profile.speed_alpha_max, speed_alpha))
    reliability = profile.reliability_base + profile.reliability_quality_weight * q_w
    reliability = max(profile.reliability_min, min(profile.reliability_max, reliability))
    return float(speed_alpha), float(reliability), int(profile.history_limit)


def _score_with_weights(row: CandidateScore, weights: ScoreWeights) -> float:
    return (
        float(weights.quality) * row.quality
        + float(weights.speed) * row.speed
        + float(weights.economy) * row.economy
        + float(weights.reliability) * row.reliability
    )

def _cold_start_choice(
    rows: Sequence[CandidateScore], signals: RoutingSignals, *,
    policy_key: str, request: str, routing: RoutingProfile,
    fallback_weights: ScoreWeights | None = None,
) -> CandidateScore | None:
    """Bounded, deterministic cold-start among already-executable peers.

    Never replaces known-required capabilities with unknown ones.
    """
    adaptive = routing.adaptive
    if (not adaptive.enabled or adaptive.cold_start_margin <= 0
            or signals.risk > adaptive.cold_start_risk_max
            or signals.write_intensity > adaptive.cold_start_risk_max
            or len(rows) < 2):
        return None
    leader = rows[0]
    score = (lambda row: _score_with_weights(row, fallback_weights)) if fallback_weights else (lambda row: row.score)
    leader_score = score(leader)
    # A close-score exploration must not throw away a known task-specialism
    # match merely to accumulate usage for a less suitable candidate.
    lead_fit, _ = _declared_task_fit(leader.model, signals, routing.fit)
    if leader.runtime_samples >= adaptive.cold_start_samples and all(
        row.runtime_samples >= adaptive.cold_start_samples for row in rows
    ):
        return None
    peers = [row for row in rows if
             leader_score - score(row) <= adaptive.cold_start_margin
             and row.runtime_samples < adaptive.cold_start_samples
             and (lead_fit <= 0 or _declared_task_fit(row.model, signals, routing.fit)[0] > 0)
             # Never experimentally substitute an unverified capability.
             and (not signals.tools_required or not signals.tools_available or row.model.tool_use is True)
             and (not signals.has_image or "image" in _modalities(row.model.input_modalities))]
    if not peers or (len(peers) == 1 and peers[0] is leader):
        return None
    fewest = min(row.runtime_samples for row in peers)
    peers = [row for row in peers if row.runtime_samples == fewest]
    # Rendezvous hashing spreads *different* low-risk requests across tied
    # peers, without mutable state, global random numbers or extra disk I/O.
    def rank(row: CandidateScore) -> bytes:
        payload = "\0".join((policy_key, request, row.provider.id, row.model.model_id))
        return hashlib.sha256(payload.encode("utf-8", errors="replace")).digest()
    return max(peers, key=rank)



def _rare_unprofiled_probe(
    rows: Sequence[CandidateScore], signals: RoutingSignals, *,
    policy_key: str, request: str, routing: RoutingProfile,
) -> CandidateScore | None:
    """Occasionally evaluate an untested model on a safe text-only turn.

    Missing Q/S/E metadata is uncertainty, not low measured quality. Models
    with a static prior but no runtime samples may also be tried if their
    policy score is close enough; estimates are not measured outcomes.
    This path is intentionally separate from close-score cold-start, disabled
    by default and configured by each Type. Never runs on tool/media/write or
    complex turns, and never promises an unknown model will succeed.
    """
    interval = routing.adaptive.discovery_interval
    # Low-risk translation/extraction is also useful evidence for a new model.
    # Media, tool, workflow and coding intents remain outside this probe path.
    safe_intents = {"translation_summarization", "information_extraction"}
    if (not routing.adaptive.enabled or interval < 2 or len(rows) < 2
            or signals.task_profile != "casual" or signals.complexity > 0.24
            or signals.risk > min(routing.adaptive.cold_start_risk_max, 0.15)
            or signals.write_intensity > 0 or signals.tools_required
            or signals.has_image or signals.code_task or signals.reasoning_effort
            or signals.estimated_input_tokens > 32000
            or signals.history_messages > 8
            or not set(signals.task_intents) <= safe_intents):
        return None
    # Stable per request, no global sampling counter, no extra I/O.
    seed = hashlib.sha256((policy_key + "\0" + request).encode(
        "utf-8", errors="replace")).digest()
    if int.from_bytes(seed[:4], "big") % interval:
        return None
    # Cold-start's narrow margin cannot by itself give a profiled new model
    # any evidence when an older model has accumulated a small static lead.
    # Reuse the Type's existing margin/rate instead of a global model rotation:
    # only safe, explicit text-agent peers within 3x the Type's near-peer gap
    # may challenge a leader with a curated but *unmeasured* score.
    profiled_margin = min(0.10, 3.0 * routing.adaptive.cold_start_margin)
    leader_score = rows[0].score
    unprofiled = []
    profiled = []
    for row in rows:
        if row.runtime_samples != 0 or (signals.task_intents and
                _declared_task_fit(row.model, signals, routing.fit)[0] <= 0):
            continue
        has_prior = any(_finite_hint(getattr(row.model, key)) for key in
                        ("routing_quality", "routing_speed", "routing_economy"))
        if has_prior:
            # Profiled challengers must be plausibly competitive and explicitly
            # declare executable text Agent capabilities; catalog scores alone
            # cannot authorize an unknown transport.
            if (profiled_margin <= 0 or leader_score - row.score > profiled_margin
                    or not _modalities(row.model.task_types) & {"agent_chat", "text_generation"}
                    or "text" not in _modalities(row.model.output_modalities)):
                continue
        elif (row.model.task_types and not _modalities(row.model.task_types)
              & {"agent_chat", "text_generation", "unknown"}) or (
                row.model.output_modalities and "text" not in
                _modalities(row.model.output_modalities)):
            continue
        (profiled if has_prior else unprofiled).append(row)
    # An entirely unprofiled, executable model has the larger evidence gap.
    # Probe that group first; static-prior challengers are the fallback pool.
    candidates = unprofiled or profiled
    if not candidates:
        return None
    return max(candidates, key=lambda row: hashlib.sha256(
        seed + row.provider.id.encode(errors="replace") + b"\0"
        + row.model.model_id.encode(errors="replace")
    ).digest())


def _verified_tools_for_route(config: KiroByoConfig) -> frozenset[tuple[str, str]]:
    """Opt-in, read-only deployment evidence; never performs an API request."""
    if not config.verified_tool_routing:
        return frozenset()
    try:
        from ..models.model_deployment_probe import verified_tool_models
        return verified_tool_models(config)
    except (OSError, ValueError):
        # Bad/missing evidence cannot stop normal ACP routing.
        return frozenset()


def _with_verified_tools(model: ModelSpec, provider_id: str,
                         verified: frozenset[tuple[str, str]]) -> ModelSpec:
    # Only fill an unknown field. Manual declarations are not consulted and
    # explicitly unsupported capabilities retain the original safety gate.
    if model.tool_use is None and (provider_id, model.model_id) in verified:
        return replace(model, tool_use=True, capability_source="deployment-probe")
    return model

def route_model(
    config: KiroByoConfig,
    *,
    policy: str | None = None,
    pack: str | None = None,
    prompt: str,
    history: Sequence[dict],
    has_image: bool,
    tools_required: bool | None = None,
    tools_available: bool | None = None,
    tools_expected: bool | None = None,
    reasoning_effort: str = "",
    route_key: str = "",
    use_runtime_evidence: bool = True,
    tool_schemas: Sequence[dict] = (),
) -> RouteDecision | None:
    signals = build_signals(prompt, history, has_image=has_image, tools_required=tools_required,
                            tools_available=tools_available, tools_expected=tools_expected,
                            reasoning_effort=reasoning_effort, tool_schemas=tool_schemas)
    pack_id, pack_name, policy_definition = _resolved_policy(pack or config.mode_pack, policy or config.mode_type)
    policy_id = policy_definition.id
    policy_label = policy_definition.display_name
    policy_definition, overlay_sha = apply_gaia_routing_overlay(
        pack_id, policy_definition, use_runtime_evidence=use_runtime_evidence,
    )
    policy_def = policy_definition.execution
    intent = compile_execution_intent(policy_definition)
    q_w, s_w, e_w = _weights_from_routing(intent.routing, signals.complexity, signals.task_profile)
    speed_alpha_cap, reliability_strength, history_limit = _adaptive_strengths(intent.routing, q_w, s_w)
    adaptive_profile = intent.routing.adaptive
    adaptive = current_snapshot(
        task_profile=signals.task_profile,
        limit=history_limit,
        profile=adaptive_profile,
    ) if use_runtime_evidence else AdaptiveRoutingSnapshot({}, 0, signals.task_profile, 0, adaptive_profile)
    # Runtime blending intensity belongs to policy data. The Router Core only
    # applies the generic blend/clamp algorithm.
    ranked: list[CandidateScore] = []
    exclusions: list[tuple[str, str, str]] = []
    selection_pool = str(intent.routing.primary_tier_pool or intent.routing.tier_pool or "any")
    tier_fallback = str(intent.routing.tier_fallback or "capability")
    verified_tools = _verified_tools_for_route(config) if use_runtime_evidence else frozenset()
    learned_lookup, update_learned = (
        _route_tier_snapshot() if use_runtime_evidence else (_no_learned_tier, None)
    )
    # Read one route-local snapshot, not a separate disk transaction per
    # provider. Private turns never consult the shared evidence store.
    cooldowns = (connection_health.remaining_many(config.providers) if use_runtime_evidence
                 else (0.0,) * len(config.providers))
    for provider, cooling in zip(config.providers, cooldowns, strict=True):
        for model in (_with_verified_tools(m, provider.id, verified_tools) for m in provider.models):
            if cooling:
                exclusions.append((provider.id, model.model_id, f"connection cooling after transient failures ({math.ceil(cooling)}s remaining)"))
                continue
            ok, reasons = _eligible(provider, model, signals, context_limit=config.context_limit)
            if not ok:
                exclusions.append((provider.id, model.model_id, "; ".join(reasons)))
                continue
            quality, static_speed, economy, prior_reasons = _model_priors(model)
            reasons.extend(prior_reasons)
            evidence = adaptive.for_model(provider.id, model.model_id, binding=execution_binding(provider, model))
            # Dyna evidence may move a non-curated model's LEARNED tier one step
            # (throttled, high-confidence only). Curated models are skipped.
            if update_learned is not None:
                learned_change = _maybe_learn_tier(provider, model, evidence, learned_lookup=learned_lookup)
                if learned_change:
                    update_learned(provider.id, model.model_id, learned_change)
            speed = blend_speed(
                static_speed, evidence, max_alpha=speed_alpha_cap, profile=adaptive_profile
            )
            fit = reliability_adjustment(
                evidence, strength=reliability_strength, profile=adaptive_profile
            )
            if evidence.samples:
                reasons.append(f"runtime evidence {evidence.samples} turns/{evidence.confidence}")
                if evidence.runtime_speed is not None:
                    reasons.append("recent latency blended")
                if evidence.task_samples:
                    reasons.append(f"{signals.task_profile} history {evidence.task_samples}")
            fit_profile = intent.routing.fit
            if signals.reasoning_effort in {"high", "xhigh", "max"}:
                if model.reasoning_supported is True:
                    fit += fit_profile.deep_reasoning_bonus
                    reasons.append("requested deep reasoning")
                elif model.reasoning_supported is False:
                    fit -= fit_profile.reasoning_unsupported_penalty
            if signals.reasoning_effort:
                # Eligibility above already guarantees exact vocabulary support.
                fit += fit_profile.effort_match_bonus
            if signals.code_task and signals.tools_required and signals.tools_available and model.tool_use is True:
                fit += fit_profile.code_tool_bonus
            task_bonus, task_reasons = _declared_task_fit(model, signals, fit_profile)
            supplement_bonus, supplement_reasons = _supplemental_fit(model, signals)
            fit += task_bonus + supplement_bonus
            reasons.extend(task_reasons + supplement_reasons)
            # Form-specific capability preferences (data-driven, no model names).
            # Long work needs room: favour large windows in proportion to how
            # much of the conversation is already history.
            context_bias = float(getattr(intent.routing, "context_bias", 0.0) or 0.0)
            if context_bias and model.context_window:
                window = effective_context_window(model.context_window, config.context_limit)
                budget = context_input_budget(window, model.max_output_tokens)
                window_score = min(1.0, math.log10(max(budget, 1)) / 6.0)
                fit += context_bias * window_score * min(1.0, signals.context_demand * 2.0)
                if window_score >= 0.9 and signals.context_demand >= 0.25:
                    reasons.append("long-context fit")
            tool_bias = float(getattr(intent.routing, "tool_bias", 0.0) or 0.0)
            if tool_bias and signals.tools_required and signals.tools_available:
                if model.tool_use is True:
                    fit += tool_bias
                    reasons.append("reliable tool use")
                elif model.tool_use is None:
                    fit -= tool_bias * 0.5
            # Unknown capability is allowed but never preferred over a verified fit.
            if signals.has_image and not model.input_modalities:
                fit -= fit_profile.image_unknown_penalty
                reasons.append("image capability unknown")
            if signals.tools_required and signals.tools_available and model.tool_use is None:
                fit -= fit_profile.tool_unknown_penalty
                reasons.append("tool capability unknown")
            preview = preview_invocation(provider, model, intent.auto_reasoning, signals)
            alignment, alignment_reasons = _reasoning_alignment(
                intent, model, signals, role="lead", stage="planning", preview=preview
            )
            fit += alignment
            reasons.extend(alignment_reasons)
            fit += _tier_affinity(model, selection_pool, tier_fallback, learned_lookup=learned_lookup)
            score = q_w * quality + s_w * speed + e_w * economy + fit
            ranked.append(CandidateScore(
                provider, model, score, quality, speed, economy, tuple(reasons),
                reliability=evidence.reliability, runtime_samples=round(evidence.effective_samples),
                runtime_confidence=evidence.confidence, static_speed=static_speed,
                runtime_speed=evidence.runtime_speed, planned_thinking=preview[0], planned_effort=preview[1],
            ))
    if not ranked:
        return None
    preferred = _prefer_declared_capabilities(ranked, signals)
    if preferred is not ranked:
        exclusions.extend((r.provider.id, r.model.model_id, "required capability unverified")
                          for r in ranked if r not in preferred)
        ranked = preferred
    # Empty-prompt representative resolution also serves Crew compaction and
    # background selection; do not use foreground first-round timing there.
    if prompt.strip():
        ranked = _invocation_speed_fit(ranked, signals, adaptive, s_w, speed_alpha_cap)
    # Freeze actual tier membership before completion diagnostics.
    ranked = [replace(row, tier_match=selection_pool == "any" or
                      _in_pool(row.model, selection_pool, learned_lookup=learned_lookup)) for row in ranked]
    ranked.sort(key=lambda row: (-row.score, row.provider.id, row.model.model_id))
    outside_pool = False
    execution_ranked = list(ranked)
    if selection_pool != "any" and tier_fallback != "prefer":
        in_pool = [row for row in ranked if row.tier_match]
        out_pool = [row for row in ranked if not row.tier_match]
        if in_pool:
            # Keep out-of-tier rows in ``candidates`` for independent review and
            # Glitter teammate discovery, but never use them for a transient
            # ProviderError fallback.
            ranked = in_pool + out_pool
            execution_ranked = list(in_pool)
        else:
            if tier_fallback == "strict":
                return None
            outside_pool = True
            fallback_weights = intent.routing.fallback_scoring
            if fallback_weights is not None:
                ranked = sorted(
                    out_pool,
                    key=lambda r: (-_score_with_weights(r, fallback_weights), r.provider.id, r.model.model_id),
                )
            elif selection_pool == "fast":
                # Compatibility behaviour for older packs that do not declare
                # fallback scoring in data. Built-in Tiga v3 does declare it.
                ranked = sorted(out_pool, key=lambda r: (-(0.55 * r.speed + 0.45 * r.economy), r.provider.id, r.model.model_id))
            else:
                ranked = sorted(out_pool, key=lambda r: (-r.quality, -r.score, r.provider.id, r.model.model_id))
            execution_ranked = list(ranked)
    winner = ranked[0]
    sampled = _cold_start_choice(
        execution_ranked, signals, policy_key=f"{pack_id}:{policy_id}",
        request=f"{route_key}\0{prompt}" if route_key else prompt,
        routing=intent.routing,
        fallback_weights=intent.routing.fallback_scoring if outside_pool else None,
    ) if config.exploration_enabled and (not outside_pool or intent.routing.fallback_scoring) else None
    discovery = _rare_unprofiled_probe(
        execution_ranked, signals, policy_key=f"{pack_id}:{policy_id}",
        request=f"{route_key}\0{prompt}" if route_key else prompt, routing=intent.routing,
    ) if config.exploration_enabled and sampled is None and not outside_pool else None
    if discovery is not None:
        sampled = discovery
    if sampled is not None and sampled is not winner:
        winner = sampled
        # The chosen primary must lead provider-error fallbacks even when its
        # policy rank is lower. Do not change the diagnostic score order.
        execution_ranked = [winner] + [row for row in execution_ranked if row is not winner]
    reason = [
        f"{pack_name} / {policy_label} policy",
        f"task complexity {signals.complexity:.2f} ({signals.task_profile})",
        f"weights quality={q_w:.2f} speed={s_w:.2f} economy={e_w:.2f}",
        f"adaptive runtime evidence {adaptive.turns} recent observations / {adaptive.observed_models} models",
    ]
    # A relay may supply many model IDs but no useful ranking metadata.
    # The deterministic ID tie-break is safe; expose it instead of implying
    # that one of these equally scored models was measured to be better.
    if (len(execution_ranked) > 1
            and math.isclose(execution_ranked[0].score, execution_ranked[1].score, abs_tol=1e-9)):
        reason.append("equal top model scores; stable ID tie-break (check routing metadata)")
    if selection_pool != "any":
        reason.append(f"{selection_pool}-tier preference (all capable models eligible)"
                      if tier_fallback == "prefer" else
                      (f"no {selection_pool}-tier model can run this turn; outside-tier fallback"
                       if outside_pool else f"{selection_pool}-tier pool"))
    if signals.tools_required:
        reason.append(
            "external tool required and available"
            if signals.tools_available else "external tool required but unavailable"
        )
    if discovery is not None:
        had_prior = any(_finite_hint(getattr(winner.model, key)) for key in
                        ("routing_quality", "routing_speed", "routing_economy"))
        reason.append(
            "rare read-only discovery: untested near-peer static estimate; not a quality endorsement"
            if had_prior else
            "rare read-only discovery: no performance prior or runtime samples; not a quality endorsement"
        )
    elif sampled is not None:
        reason.append(
            f"bounded cold-start: {winner.runtime_samples} runtime samples; "
            f"within {intent.routing.adaptive.cold_start_margin:.3f} of best eligible score"
            + ("; outside-tier fallback, role unverified" if outside_pool else "")
        )
    reason.extend(winner.reasons[:4])
    return RouteDecision(
        pack_id, pack_name, policy_id, policy_label, policy_def, intent,
        winner.provider, winner.model, signals, tuple(ranked), tuple(reason),
        tuple(execution_ranked), tuple(exclusions),
        selection_source=("bounded_discovery" if discovery is not None else
                          "bounded_cold_start" if sampled is not None else "policy_ranked"),
        overlay_sha256=overlay_sha,
        use_runtime_evidence=use_runtime_evidence,
    )


def _score_prior_evidence(model: ModelSpec) -> dict:
    """Show when a static estimate exists; never imply it was measured."""
    return {
        "source": model.routing_source,
        "confidence": model.routing_confidence,
        "present_fields": [key for key, value in (
            ("quality", model.routing_quality), ("speed", model.routing_speed),
            ("economy", model.routing_economy)) if _finite_hint(value)],
        "note": "static prior is not measured task success",
    }


def route_diagnostics(decision: RouteDecision, *, served_provider: str = "", served_model: str = "") -> dict:
    """Compact, content-free explanation attached to a *completed* turn.

    Mode/Type is the user-selected strategy. Provider/model identifies the
    actual resource consumed. Retain both; never imply varied model usage is
    desirable in its own right. No prompt text, tokens or tool payloads here.
    """
    routing = decision.execution_intent.routing
    tier = str(routing.primary_tier_pool or routing.tier_pool or "any")
    def tier_matches(row):
        return row.tier_match if row.tier_match is not None else tier == "any" or _in_pool(row.model, tier, learned_lookup=_no_learned_tier)
    pool_rows = [r for r in decision.candidates if tier_matches(r)]
    selected_id = (decision.provider.id, decision.model.model_id)
    served_id = (served_provider or selected_id[0], served_model or selected_id[1])
    # Decision.candidates is ranked by policy. Session continuity may prefer a
    # lower-ranked eligible candidate; provider failover may serve another.
    source = ("provider_fallback" if served_id != selected_id else decision.selection_source)
    # Keep the explanation bounded, but always include what was actually
    # selected/served. With large relay catalogues a sticky or failover model
    # can rank below the first 24 and otherwise disappear from diagnostics.
    diagnostic_rows = list(decision.candidates[:24])
    required_keys = {selected_id, served_id}
    for model_key in (selected_id, served_id):
        if any((row.provider.id, row.model.model_id) == model_key for row in diagnostic_rows):
            continue
        match = next((row for row in decision.candidates
                      if (row.provider.id, row.model.model_id) == model_key), None)
        if match is None:
            continue
        replacement_index = next(
            (i for i in range(len(diagnostic_rows) - 1, -1, -1)
             if (diagnostic_rows[i].provider.id, diagnostic_rows[i].model.model_id) not in required_keys),
            None,
        )
        if replacement_index is not None:
            diagnostic_rows[replacement_index] = match
    # An upstream relay may report an internal model alias (or a post-stage
    # reviewer may become the last served model). Keep that truthful ID without
    # pretending it was part of the original eligible candidate pool.
    served_in_candidates = any(
        (row.provider.id, row.model.model_id) == served_id
        for row in decision.candidates
    )
    selected_row = next((row for row in decision.candidates
                         if (row.provider.id, row.model.model_id) == selected_id), None)
    leader = max(decision.candidates, key=lambda row: row.score, default=None)
    selected_rank = next((i for i, row in enumerate(decision.candidates, 1)
                          if (row.provider.id, row.model.model_id) == selected_id), None)
    # The difference describes base policy scores only: sticky pins, cold-start,
    # tier fallback and provider failover may override that ordering.
    score_gap = (round(max(0.0, leader.score - selected_row.score), 5)
                 if leader is not None and selected_row is not None else None)
    candidates = [
        {"provider_id": row.provider.id, "model": row.model.model_id,
         "name": row.model.name, "score": round(row.score, 5),
         "quality": round(row.quality, 4),
         "speed": round(row.speed, 4),
         "economy": round(row.economy, 4),
         "runtime_samples": row.runtime_samples,
         "runtime_confidence": row.runtime_confidence,
         "score_prior_evidence": _score_prior_evidence(row.model),
         "reasons": list(row.reasons[:4]),
         "drawer_field_use": drawer_field_use(row.model),
         "tier_match": tier_matches(row),
         **({"matched_usage": {"mean_input_tokens": round(row.matched_usage[0]),
                                "mean_output_tokens": round(row.matched_usage[1]),
                                "effective_samples": round(row.matched_usage[2], 2),
                                "basis": "historical_first_lead_round_not_invoice"}}
            if row.matched_usage is not None else {}),
         "selected": (row.provider.id, row.model.model_id) == selected_id,
         "served": (row.provider.id, row.model.model_id) == served_id}
        for row in diagnostic_rows
    ]
    from ..diagnostics.routing_events import selected_reasoning_plan
    return {
        "pack": decision.pack, "policy": decision.policy,
        "policy_label": decision.policy_label,
        **selected_reasoning_plan(decision, decision.provider, decision.model),
        "selection_source": source,
        **({"form_decision": decision.form_decision_audit} if decision.form_decision_audit else {}),
        "task_intents": list(decision.signals.task_intents),
        "selected_drawer_field_use": (drawer_field_use(selected_row.model) if selected_row else {}),
        "selected_profile_evidence": (profile_route_evidence(selected_row.model, decision.signals)
                                      if selected_row else {}),
        "task_transport_evidence": task_transport_evidence(decision.signals),
        "candidate_rows_reported": len(diagnostic_rows),
        "candidate_rows_omitted": max(0, len(decision.candidates) - len(diagnostic_rows)),
        "selected_rank": selected_rank,
        "score_gap_to_best": score_gap,
        "best_scored_model": ({"provider_id": leader.provider.id, "model": leader.model.model_id}
                              if leader is not None else None),
        "primary_tier": tier, "eligible_models": len(decision.candidates),
        "in_tier_models": len(pool_rows),
        "excluded_models_count": len(decision.exclusions),
        "excluded_rows_omitted": max(0, len(decision.exclusions) - 24),
        "excluded_models": [
            {"provider_id": provider_id, "model": model_id, "reason": reason}
            for provider_id, model_id, reason in decision.exclusions[:24]
        ],
        "selected_model": {"provider_id": selected_id[0], "model": selected_id[1]},
        "served_model": {"provider_id": served_id[0], "model": served_id[1]},
        "served_in_candidates": served_in_candidates,
        "reasons": list(decision.reason[:8]) + (
            ["served model outside original candidate pool (upstream alias or post-stage model)"]
            if not served_in_candidates else []
        ),
        "candidates": candidates,
    }


def _worker_discovery_choice(
    rows: Sequence[CandidateScore], signals: RoutingSignals, *,
    leader_provider: ProviderSpec, leader_model: ModelSpec,
    excluded: set[tuple[str, str]], routing: RoutingProfile | None,
) -> CandidateScore | None:
    """Bounded breadth-first *read-only worker* evaluation, never lead routing.

    A new provider/model is not assumed worse merely because its measurements
    are missing. Only policy packs that explicitly opt in can try unfamiliar
    eligible workers; safety and model/adapter gates already ran for all rows.
    """
    adaptive = routing.adaptive if routing is not None else None
    interval = adaptive.discovery_interval if adaptive is not None else 0
    if (interval < 2 or len(rows) < 2 or signals.risk > 0.45
            or signals.write_intensity > 0.1 or signals.estimated_input_tokens > 64000
            or signals.reasoning_effort in {"high", "xhigh", "max"}):
        return None
    unseen = [row for row in rows if row.runtime_samples == 0 and
              (not signals.tools_required or row.model.tool_use is True)]
    if not unseen:
        return None
    seed_text = (f"{leader_provider.id}/{leader_model.model_id}|{signals.task_profile}|"
                 f"{signals.complexity:.3f}|{signals.breadth:.3f}|"
                 f"{sorted(excluded)}|{len(rows)}")
    digest = hashlib.sha256(seed_text.encode("utf-8", errors="replace")).digest()
    if int.from_bytes(digest[:4], "big") % interval:
        return None
    # Prefer independent providers, not a particular brand. The hash breaks
    # otherwise identical zero-sample choices without static ID bias.
    return max(unseen, key=lambda row: (
        row.provider.id != leader_provider.id,
        hashlib.sha256(digest + row.provider.id.encode("utf-8")
                       + b"/" + row.model.model_id.encode("utf-8")).digest(),
    ))


def route_collaboration_group(
    config: KiroByoConfig,
    policy: ExecutionPolicy | ExecutionIntent,
    signals: RoutingSignals,
    *,
    leader_provider: ProviderSpec,
    leader_model: ModelSpec,
    count: int,
    excluded_models: set[tuple[str, str]] | None = None,
    use_runtime_evidence: bool = True,
    cooling_provider_ids: frozenset[str] = frozenset(),
    prefer_complementary: bool = False,
) -> tuple[CandidateScore, ...]:
    """Score once; optionally allocate the existing task-fit bonus to uncovered hints."""
    orchestration = getattr(policy, "orchestration", None)
    tier_pool = str(
        getattr(orchestration, "worker_tier_pool", "")
        or getattr(policy, "collaboration_tier_pool", "fast") or "fast"
    )
    complexity = max(0.0, min(1.0, float(getattr(signals, "complexity", 0.0) or 0.0)))
    worker_routing = getattr(policy, "collaboration_routing", None)
    worker_tier_fallback = str(getattr(worker_routing or policy.routing, "tier_fallback", "capability") or "capability")
    if worker_routing is not None:
        q_w, s_w, e_w = _weights_from_routing(worker_routing, complexity, signals.task_profile)
        tier_pool = str(worker_routing.primary_tier_pool or worker_routing.tier_pool or tier_pool)
        speed_alpha_cap, reliability_strength, history_limit = _adaptive_strengths(worker_routing, q_w, s_w)
        worker_fit = worker_routing.fit
    else:
        # Orchestration v4 can route workers without a second full RoutingProfile.
        # Older relay packs retain the historical fast-worker formula.
        objective = str(getattr(orchestration, "objective", "") or "").lower()
        if objective == "latency":
            q_w, s_w, e_w = 0.18, 0.52, 0.30
            speed_alpha_cap, reliability_strength = 0.72, 0.16
        elif objective == "quality":
            q_w, s_w, e_w = 0.76, 0.14, 0.10
            speed_alpha_cap, reliability_strength = 0.38, 0.30
        elif objective == "capability":
            q_w, s_w, e_w = 0.68, 0.18, 0.14
            speed_alpha_cap, reliability_strength = 0.42, 0.28
        elif objective == "value":
            q_w, s_w, e_w = 0.48, 0.28, 0.24
            speed_alpha_cap, reliability_strength = 0.54, 0.24
        else:
            q_w = 0.22 + 0.30 * complexity
            s_w = 0.46 - 0.14 * complexity
            e_w = max(0.0, 1.0 - q_w - s_w)
            speed_alpha_cap = 0.66
            reliability_strength = 0.18 + 0.14 * q_w
        history_limit = 500
        worker_fit = getattr(getattr(policy, "routing", None), "fit", None)
    worker_adaptive = worker_routing.adaptive if worker_routing is not None else policy.routing.adaptive
    adaptive = current_snapshot(
        task_profile=getattr(signals, "task_profile", "") or task_profile_for_signals(signals),
        limit=history_limit,
        profile=worker_adaptive,
    ) if use_runtime_evidence else AdaptiveRoutingSnapshot({}, 0, signals.task_profile, 0, worker_adaptive)
    ranked: list[CandidateScore] = []
    excluded = set(excluded_models or ())
    verified_tools = _verified_tools_for_route(config) if use_runtime_evidence else frozenset()
    learned_lookup = _route_tier_snapshot()[0] if use_runtime_evidence else _no_learned_tier
    for provider in config.providers:
        for model in provider.models:
            model = _with_verified_tools(model, provider.id, verified_tools)
            if (provider.id, model.model_id) == (leader_provider.id, leader_model.model_id):
                continue
            if (provider.id, model.model_id) in excluded:
                continue
            if worker_tier_fallback != "prefer" and tier_pool != "any" and not _in_pool(model, tier_pool, learned_lookup=learned_lookup):
                continue
            ok, reasons = _eligible(provider, model, signals, context_limit=config.context_limit)
            if not ok:
                continue
            quality, static_speed, economy, prior_reasons = _model_priors(model)
            reasons.extend(prior_reasons)
            evidence = adaptive.for_model(provider.id, model.model_id, binding=execution_binding(provider, model))
            speed = blend_speed(
                static_speed, evidence, max_alpha=speed_alpha_cap, profile=worker_adaptive
            )
            fit = reliability_adjustment(
                evidence, strength=reliability_strength, profile=worker_adaptive
            )
            if evidence.samples:
                reasons.append(f"worker runtime evidence {evidence.samples} turns/{evidence.confidence}")
            worker_tool_bias = float(getattr(worker_routing, "tool_bias", 0.08) if worker_routing is not None else 0.08)
            if signals.tools_required and signals.tools_available:
                if model.tool_use is True:
                    fit += worker_tool_bias
                    reasons.append("worker tool capability verified")
                elif model.tool_use is None:
                    fit -= float(getattr(worker_fit, "tool_unknown_penalty", 0.06))
                    reasons.append("worker tool capability unknown")
            if signals.code_task:
                fit += float(getattr(worker_fit, "code_quality_bonus", 0.04)) * quality
            if model.context_window:
                needed = max(1, int(getattr(signals, "estimated_input_tokens", 1) or 1))
                window = effective_context_window(model.context_window, config.context_limit)
                budget = context_input_budget(window, model.max_output_tokens)
                headroom = min(1.0, float(budget) / float(max(needed * 2, 1)))
                fit += float(getattr(worker_fit, "context_headroom_bonus", 0.025)) * headroom
            task_bonus, task_reasons = _declared_task_fit(model, signals, worker_fit)
            supplement_bonus, supplement_reasons = _supplemental_fit(model, signals)
            fit += task_bonus + supplement_bonus
            reasons.extend(task_reasons + supplement_reasons)
            if provider.id == leader_provider.id:
                # Continuity/cache/message-shape locality is useful, but a much
                # better worker from another provider is allowed to win.
                fit += float(getattr(policy, "collaboration_provider_affinity", 0.025))
                reasons.append("leader-provider affinity")
            preview = preview_invocation(provider, model, getattr(policy, "auto_reasoning", None), signals, role="worker", stage="gathering")
            alignment, alignment_reasons = _reasoning_alignment(
                policy, model, signals, role="worker", stage="gathering", routing=worker_routing, preview=preview
            )
            fit += alignment
            reasons.extend(alignment_reasons)
            fit += _tier_affinity(model, tier_pool, worker_tier_fallback, learned_lookup=learned_lookup)
            score = q_w * quality + s_w * speed + e_w * economy + fit
            ranked.append(CandidateScore(
                provider, model, score, quality, speed, economy, tuple(reasons),
                reliability=evidence.reliability, runtime_samples=round(evidence.effective_samples),
                runtime_confidence=evidence.confidence, static_speed=static_speed,
                runtime_speed=evidence.runtime_speed, planned_thinking=preview[0], planned_effort=preview[1],
            ))
    ranked.sort(key=lambda row: (-row.score, row.provider.id, row.model.model_id))

    # Only a placement preference. Declarations are not evidence of work done.
    # Do not add a new scoring weight, force diversity, or rescore runtime evidence.
    alignment = ({(row.provider.id, row.model.model_id): _declared_task_alignment(row.model, signals)
                  for row in ranked} if prefer_complementary and len(signals.task_intents) > 1 else {})
    covered = _declared_task_alignment(leader_model, signals) if alignment else set()

    def choose(exclusions: set[tuple[str, str]]) -> CandidateScore | None:
        pool = _prefer_declared_capabilities([
            row for row in ranked if (row.provider.id, row.model.model_id) not in exclusions
        ], signals)
        if not pool:
            return None
        # Reallocate only inside the existing capability-preferred pool.
        # If all preferred candidates are cooling, preserve the old route
        # (the final live Worker gate still decides whether to dispatch).
        if use_runtime_evidence and cooling_provider_ids:
            pool = [row for row in pool if row.provider.id not in cooling_provider_ids] or pool
        discovery = _worker_discovery_choice(
            pool, signals, leader_provider=leader_provider, leader_model=leader_model,
            excluded=exclusions, routing=worker_routing,
        ) if config.exploration_enabled else None
        if discovery is not None:
            if discovery is pool[0]:
                return discovery
            return replace(discovery, reasons=discovery.reasons + (
                "bounded read-only worker discovery; low runtime evidence",))
        if alignment:
            # Only redistribute the existing task-fit bonus when the current
            # eligible/available pool can cover something not yet represented.
            def uncovered(row: CandidateScore) -> set[str]:
                return alignment[(row.provider.id, row.model.model_id)] - covered

            if any(uncovered(row) for row in pool):
                def adjusted(row: CandidateScore) -> float:
                    matched = alignment[(row.provider.id, row.model.model_id)]
                    return row.score - (_task_fit_bonus(row.model, worker_fit)
                                        if matched and not uncovered(row) else 0.0)

                best = max(pool, key=adjusted)  # stable original order on ties
                missing = uncovered(best)
                if missing:
                    return replace(best, reasons=best.reasons + (
                        "uncovered declared task fit (unverified): " + ", ".join(sorted(missing)),))
                effective = adjusted(best)
                if effective != best.score:
                    return replace(best, score=effective, reasons=best.reasons + (
                        "covered task-fit bonus withheld for complementary placement",))
                return best
        return pool[0]

    selected = []
    for _ in range(count):
        row = choose(excluded)
        if row is None:
            # Capacity is a ceiling, not an instruction to duplicate calls.
            # Leave unfillable automatic worker slots unassigned.
            break
        selected.append(row)
        key = (row.provider.id, row.model.model_id)
        excluded.add(key)
        if alignment:
            covered.update(alignment[key])
    return tuple(selected)


def route_collaboration_model(
    config: KiroByoConfig,
    policy: ExecutionPolicy | ExecutionIntent,
    signals: RoutingSignals,
    *,
    leader_provider: ProviderSpec,
    leader_model: ModelSpec,
    excluded_models: set[tuple[str, str]] | None = None,
    use_runtime_evidence: bool = True,
) -> CandidateScore | None:
    """Route one relay/worker invocation from the current subtask signals."""
    group = route_collaboration_group(
        config, policy, signals, leader_provider=leader_provider, leader_model=leader_model,
        count=1, excluded_models=excluded_models, use_runtime_evidence=use_runtime_evidence,
    )
    return group[0] if group else None


def _independent_candidate(
    decision: RouteDecision, *, objective: str, reviewer: str = "any",
    scoring: ScoreWeights | None = None, prefer_different_provider: bool = True,
) -> CandidateScore | None:
    learned_lookup = _route_tier_snapshot()[0] if decision.use_runtime_evidence else _no_learned_tier
    alternatives = [
        row for row in decision.candidates
        if row.provider.id != decision.provider.id or row.model.model_id != decision.model.model_id
    ]
    primary = next(
        (
            row for row in decision.candidates
            if row.provider.id == decision.provider.id and row.model.model_id == decision.model.model_id
        ),
        decision.candidates[0] if decision.candidates else None,
    )
    if reviewer == "not_weaker" and primary is not None:
        # A weaker model must never check (and possibly rewrite) a stronger
        # model's answer. Without a peer, the primary reviews its own draft.
        alternatives = [row for row in alternatives if row.quality >= primary.quality]
        if not alternatives:
            return primary
    pool_name = str(getattr(decision.execution_intent.routing, "tier_pool", "any") or "any")
    if pool_name != "any" and decision.execution_intent.routing.tier_fallback != "prefer":
        in_pool = [row for row in alternatives if _in_pool(row.model, pool_name, learned_lookup=learned_lookup)]
        if in_pool:
            alternatives = in_pool
        elif primary is not None:
            # Tier-locked review never borrows another out-of-tier model. If a
            # Sky/Power primary itself is a capability fallback, self-review is
            # the only allowed outside-tier verification.
            return primary
    if primary is not None and prefer_different_provider:
        # Prefer a reviewer from a different provider: independent training
        # and serving stacks catch errors a sibling model would share.
        foreign = [row for row in alternatives if row.provider.id != primary.provider.id]
        if foreign:
            alternatives = foreign
    pool = alternatives or list(decision.candidates[:1])
    if not pool:
        return None
    if scoring is not None:
        return max(pool, key=lambda x: (_score_with_weights(x, scoring), x.score, x.model.context_window or 0))
    # Compatibility presets for schema-v1/v2 custom packs. Built-in Tiga v3
    # supplies explicit scoring and therefore never relies on these constants.
    if objective == "economy":
        return max(pool, key=lambda x: (0.40*x.speed + 0.34*x.economy + 0.16*x.quality + 0.10*x.reliability, x.score))
    if objective == "value":
        return max(pool, key=lambda x: (0.47*x.quality + 0.21*x.speed + 0.20*x.economy + 0.12*x.reliability, x.score))
    return max(pool, key=lambda x: (0.82*x.quality + 0.18*x.reliability, x.score, x.model.context_window or 0))


def _secondary_candidate(decision: RouteDecision) -> CandidateScore | None:
    """Use one policy selector for the planned and the actual lead."""
    secondary = decision.execution_intent.secondary
    if secondary is None:
        return None
    return _independent_candidate(
        decision,
        objective=secondary.objective,
        reviewer=getattr(secondary, "reviewer", "any"),
        scoring=getattr(secondary, "scoring", None),
        prefer_different_provider=bool(getattr(secondary, "prefer_different_provider", True)),
    )


def rebind_review_after_fallback(
    decision: RouteDecision, target: ReviewTarget, *,
    primary_provider: ProviderSpec, primary_model: ModelSpec,
    failed_deployments: set[tuple[str, str]], failed_connections: set[tuple[str, str]],
) -> ReviewTarget | None:
    """Reapply the same secondary policy to the actual lead, not a failed plan.

    Only the already admitted candidate snapshot is used. Do not reroute the
    primary, learn new evidence, or expand the original collaboration budget.
    A successfully served connection remains eligible for bounded self-review.
    """
    primary_key = (primary_provider.id, primary_model.model_id)
    primary_connection = (primary_provider.id, primary_provider.base_url)
    def eligible(row: CandidateScore) -> bool:
        key = (row.provider.id, row.model.model_id)
        connection = (row.provider.id, row.provider.base_url)
        return key == primary_key or (key not in failed_deployments and (
            connection == primary_connection or connection not in failed_connections
        ))
    candidates = tuple(row for row in decision.candidates if eligible(row))
    if not any((row.provider.id, row.model.model_id) == primary_key for row in candidates):
        return None
    rebound = replace(decision, provider=primary_provider, model=primary_model, candidates=candidates)
    row = _secondary_candidate(rebound)
    if row is None:
        return None
    secondary = rebound.execution_intent.secondary
    same = (row.provider.id, row.model.model_id) == primary_key
    return replace(target, provider=row.provider, model=row.model,
                   reason=secondary.self_reason if same else secondary.reason)


def _secondary_triggered(
    policy: ExecutionPolicy | ExecutionIntent, signals: RoutingSignals, profile: TaskProfile | None = None
) -> bool:
    secondary = policy.secondary
    if secondary is None:
        return False
    trigger = secondary.trigger
    if trigger.always:
        return True
    profile = profile or TaskProfile.from_signals(signals)
    checks = []
    if trigger.complexity_gte is not None:
        checks.append(profile.complexity >= trigger.complexity_gte)
    if getattr(trigger, "breadth_gte", None) is not None:
        checks.append(profile.breadth >= trigger.breadth_gte)
    if getattr(trigger, "risk_gte", None) is not None:
        checks.append(profile.risk >= trigger.risk_gte)
    if getattr(trigger, "verification_value_gte", None) is not None:
        checks.append(profile.verification_value >= trigger.verification_value_gte)
    if getattr(trigger, "write_intensity_gte", None) is not None:
        checks.append(profile.write_intensity >= trigger.write_intensity_gte)
    if trigger.code:
        checks.append(signals.code_task)
    if trigger.tools:
        checks.append(signals.tools_required)
    if trigger.code_and_tools:
        checks.append(signals.code_task and signals.tools_required)
    if trigger.reasoning_any:
        checks.append(signals.reasoning_effort in set(trigger.reasoning_any))
    return any(checks) if checks else False


def _worker_enabled(policy: ExecutionIntent, profile: TaskProfile) -> bool:
    orchestration = policy.orchestration
    mode = str(orchestration.worker_mode or "none")
    if mode == "none" or orchestration.max_agents < 2:
        return False
    if mode == "always":
        return True
    # Adaptive delegation is intentionally conservative in this foundation
    # release. It only admits an isolated read-only helper when task shape says
    # there is broad gathering work and little mutation risk.
    return (
        profile.breadth >= orchestration.worker_breadth_gte
        and profile.parallelizability >= orchestration.worker_parallelizability_gte
        and profile.tool_intensity >= orchestration.worker_tool_intensity_gte
        and profile.write_intensity <= orchestration.worker_write_intensity_lte
    )


def _lightweight_single_pass(signals: RoutingSignals, profile: TaskProfile) -> bool:
    """A strictly bounded *local* cost guard for greeting-like turns.

    This is not a second model judgment and never suppresses collaboration on
    substantive, risky, tool-driven, multimodal or explicitly deep turns.
    Custom policy packs must explicitly opt in to use this guard.
    """
    return (
        profile.task_class == "casual"
        and profile.complexity <= 0.24
        and profile.breadth <= 0.20
        and profile.parallelizability <= 0.20
        and profile.risk <= 0.15
        and profile.verification_value <= 0.18
        and profile.tool_intensity <= 0.05
        and profile.write_intensity <= 0.05
        and profile.context_demand <= 0.08
        and not signals.code_task
        and not signals.has_image
        and not signals.tools_required
        and signals.reasoning_effort not in {"high", "xhigh", "max"}
        and signals.prompt_chars <= 96
        and signals.history_chars <= 1000
    )


def build_execution_plan(decision: RouteDecision) -> ExecutionPlan:
    """Compile routing evidence into a product-neutral Agent Runtime plan.

    The planner never branches on Tiga/Sky/Multi/Power/Glitter names. Policy
    data sets the objective and orchestration budget; task shape decides whether
    optional worker/reviewer roles create enough value to exist.
    """
    policy = decision.execution_intent
    profile = TaskProfile.from_signals(decision.signals)
    orchestration = policy.orchestration
    secondary = policy.secondary
    target: ReviewTarget | None = None
    rationale: list[str] = [f"{decision.pack_label} / {decision.policy_label} execution policy"]

    # Use the *same* task signals for worker/reviewer budgeting: if the Type
    # opted into the lightweight guard, neither role should spend a Provider
    # request on pure greetings. High-value collaboration is unchanged.
    lightweight = bool(orchestration.lightweight_single_pass) and _lightweight_single_pass(decision.signals, profile)
    worker = not lightweight and _worker_enabled(policy, profile)
    if lightweight:
        rationale.append("lightweight single pass: optional worker/review omitted")
    secondary_requested = not lightweight and secondary is not None and _secondary_triggered(policy, decision.signals, profile)
    if secondary_requested and orchestration.max_agents < 2:
        rationale.append("secondary omitted: agent budget exhausted by lead")
    if secondary_requested and orchestration.max_agents >= 2:
        row = _secondary_candidate(decision)
        if row is not None:
            same = row.provider.id == decision.provider.id and row.model.model_id == decision.model.model_id
            reason = secondary.self_reason if same else secondary.reason
            target = ReviewTarget(
                row.provider, row.model, reason, secondary.role, secondary.reasoning_intent,
                decision.pack, decision.pack_label, decision.policy, decision.policy_label,
                bool(getattr(secondary, "requires_substantive_work", False)),
            )
            rationale.append(secondary.rationale)

    worker_budget = max(0, int(orchestration.max_agents) - 1 - int(target is not None))
    if worker and not worker_budget:
        worker = False
        rationale.append("worker omitted: agent budget reserved for lead and secondary")
    if worker:
        rationale.append(
            f"read-only worker admitted: breadth={profile.breadth:.2f}, "
            f"parallelizability={profile.parallelizability:.2f}, tools={profile.tool_intensity:.2f}"
        )

    if secondary is None:
        mode = "single_pass"
    else:
        mode = secondary.multi_mode if target is not None else secondary.single_mode

    agents: list[AgentSpec] = [AgentSpec(
        role="lead",
        name="lead",
        objective=str(orchestration.objective or "value"),
        model_policy="primary",
        tier_pool=str(policy.routing.primary_tier_pool or policy.routing.tier_pool or "any"),
        tool_policy="full",
        authority="writer",
        reasoning_intent=policy.primary_reasoning,
        sticky_model=True,
        required=True,
        context_policy="shared_parent",
    )]
    worker_count = 0
    if worker:
        # Parallel children are only useful when the task is actually splittable.
        # A narrow task keeps one helper even when the policy's hard budget is
        # larger. Reviewer/lead slots count against max_agents so the plan can
        # never silently exceed its declared orchestration budget.
        wants_parallel = (
            profile.parallelizability >= 0.62
            and profile.breadth >= 0.58
            and profile.write_intensity <= 0.28
        )
        # Increase width only when both dimensions support additional distinct
        # objectives. The policy supplies the ceiling, not the target width.
        parallel_width = 1
        if wants_parallel:
            scope = min(profile.breadth, profile.parallelizability)
            parallel_width = 4 if scope >= 0.90 else 3 if scope >= 0.75 else 2
        worker_count = min(worker_budget, int(orchestration.max_parallel), parallel_width)
        if worker_count > 1:
            rationale.append(f"parallel read-only subagents admitted: {worker_count}")
        worker_objectives = (
            "gather primary evidence and unresolved implementation facts",
            "independently inspect alternate evidence, edge cases and contradictions",
            "inspect cross-cutting dependencies and missing evidence",
            "stress-test assumptions and look for integration or regression risks",
        )
        for index in range(worker_count):
            objective_suffix = worker_objectives[min(index, len(worker_objectives) - 1)]
            agents.append(AgentSpec(
                role="worker",
                name=f"worker-{index + 1}",
                objective=f"{str(orchestration.objective or 'value')}: {objective_suffix}",
                model_policy="collaboration",
                tier_pool=str(orchestration.worker_tier_pool or "fast"),
                tool_policy="read_only",
                authority="assist",
                reasoning_intent=str(orchestration.worker_reasoning_intent or "economy"),
                sticky_model=True,
                required=False,
                max_turns=6,
                context_policy="isolated_snapshot",
            ))
    if target is not None:
        agents.append(AgentSpec(
            role=target.role,
            name=target.role,
            objective=secondary.objective if secondary is not None else "quality",
            model_policy="secondary",
            tier_pool=str(policy.routing.tier_pool or "any"),
            tool_policy="none",
            authority="review",
            reasoning_intent=target.reasoning_intent,
            sticky_model=True,
            required=bool(target.role == "review"),
        ))

    topology = "single"
    if worker_count > 1 and target is not None:
        topology = "leader-parallel-workers-review"
    elif worker_count > 1:
        topology = "leader-parallel-workers"
    elif worker and target is not None:
        topology = "leader-worker-review"
    elif worker:
        topology = "leader-worker"
    elif target is not None:
        topology = "lead-review"
    return ExecutionPlan(
        decision=decision, mode=mode, post_stage=target, rationale=tuple(rationale),
        task_profile=profile, agents=tuple(agents), topology=topology,
        max_agents=max(1, int(orchestration.max_agents)),
        max_parallel=max(1, int(orchestration.max_parallel)),
        max_depth=max(1, int(orchestration.max_depth)),
    )


def glitter_review_target(decision: RouteDecision) -> ReviewTarget | None:
    """Legacy helper: return the secondary target only when its generic role is review."""
    target = build_execution_plan(decision).post_stage
    return target if target is not None and target.role == "review" else None

