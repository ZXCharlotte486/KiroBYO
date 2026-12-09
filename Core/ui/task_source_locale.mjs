export const TASK_SOURCE_MESSAGES = Object.freeze({
  "zh-CN": {
    "task_sources.title": "来源分类",
    "task_sources.chat": "普通会话、Bot、访客、侧边会话、线程与决策。",
    "task_sources.system": "标题、状态卡、摘要、语音润色与唤醒决策等。",
    "task_sources.knowledge": "知识提取、记忆整理、冲突检查、技能发现与合并。",
    "task_sources.collaboration": "Conductor、Worker、子 Agent 等协作执行。",
    "task_sources.automation": "日程、心跳、任务运行、工作流、研究等。",
    "task_sources.unknown": "自定义 Agent 或缺少可靠来源标识的请求。"
  },
  "zh-TW": {
    "task_sources.title": "來源分類",
    "task_sources.chat": "一般會話、Bot、訪客、側邊會話、執行緒與決策。",
    "task_sources.system": "標題、狀態卡、摘要、語音潤飾與喚醒決策等。",
    "task_sources.knowledge": "知識擷取、記憶整理、衝突檢查、技能發現與合併。",
    "task_sources.collaboration": "Conductor、Worker、子 Agent 等協作執行。",
    "task_sources.automation": "排程、心跳、任務執行、工作流程、研究等。",
    "task_sources.unknown": "自訂 Agent 或缺少可靠來源識別的請求。"
  },
  "en": {
    "task_sources.title": "Source categories",
    "task_sources.chat": "Chats, bots, guests, side sessions, threads and form decisions.",
    "task_sources.system": "Titles, status cards, summaries, speech polish and wake decisions.",
    "task_sources.knowledge": "Knowledge extraction, memory consolidation, conflict checks and skills.",
    "task_sources.collaboration": "Conductor, workers and subagents collaborating on tasks.",
    "task_sources.automation": "Schedules, heartbeats, task runs, workflows and research.",
    "task_sources.unknown": "Custom agents or requests without a reliable source identity."
  },
  "ja": {
    "task_sources.title": "ソース分類",
    "task_sources.chat": "通常会話、Bot、ゲスト、サイドセッション、スレッドと形態判定。",
    "task_sources.system": "タイトル、状態カード、要約、音声整形、起動判定など。",
    "task_sources.knowledge": "知識抽出、記憶整理、競合確認、スキルの発見・統合。",
    "task_sources.collaboration": "Conductor、Worker、サブエージェントの協調実行。",
    "task_sources.automation": "スケジュール、ハートビート、タスク、ワークフロー、研究など。",
    "task_sources.unknown": "カスタムエージェント、または出所を特定できないリクエスト。"
  },
  "ko": {
    "task_sources.title": "출처 분류",
    "task_sources.chat": "일반 대화, Bot, 방문자, 사이드 세션, 스레드 및 형태 결정.",
    "task_sources.system": "제목, 상태 카드, 요약, 음성 다듬기 및 깨우기 판단 등.",
    "task_sources.knowledge": "지식 추출, 기억 정리, 충돌 검사, 스킬 발견 및 병합.",
    "task_sources.collaboration": "Conductor, Worker, 하위 에이전트의 협업 실행.",
    "task_sources.automation": "일정, 하트비트, 작업 실행, 워크플로 및 연구 등.",
    "task_sources.unknown": "사용자 지정 에이전트 또는 출처가 확인되지 않은 요청."
  }
})
// Group title and description are a bundled pair so an older cached host locale
// cannot restore the previous chat-only meaning after an upgrade.
export const CHAT_DECISION_GROUP_LABELS = Object.freeze({
  "zh-CN": "对话 / 决策",
  "zh-TW": "對話 / 決策",
  "en": "Chat / Decision",
  "ja": "会話 / 判定",
  "ko": "대화 / 결정"
})
export function taskSourceCopy(key,locale,messages={}){
  if(key==='records.group.chat') return CHAT_DECISION_GROUP_LABELS[locale]||CHAT_DECISION_GROUP_LABELS.en
  if(key==='task_sources.chat') return TASK_SOURCE_MESSAGES[locale]?.[key]||TASK_SOURCE_MESSAGES.en[key]
  const value=messages[key]
  return typeof value==='string'&&value.trim()&&value!==key?value:(TASK_SOURCE_MESSAGES[locale]?.[key]||TASK_SOURCE_MESSAGES.en[key]||key)
}
