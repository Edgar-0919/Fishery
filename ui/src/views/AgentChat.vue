<template>
    <div class="page-shell">
        <div class="chat-layout">
            <!-- 左栏：历史会话与快捷提问 -->
            <aside class="card-wrapper session-panel">
                <div class="session-head">
                    <h2 class="card-title">历史会话</h2>
                    <el-button
                        class="new-session-btn"
                        type="primary"
                        size="small"
                        :icon="Plus"
                        :disabled="sending"
                        @click="handleNewSession"
                    >
                        新建会话
                    </el-button>
                </div>

                <div v-if="sessions.length === 0" class="session-empty">
                    <el-icon size="18"><ChatDotRound /></el-icon>
                    <span>暂无历史会话</span>
                </div>
                <div v-else class="session-list">
                    <div
                        v-for="s in sessions"
                        :key="s.session_id"
                        class="session-item"
                        :class="{ 'is-active': s.session_id === currentSessionId }"
                        @click="switchSession(s.session_id)"
                    >
                        <span class="session-title" :title="s.title || '新会话'">
                            {{ s.title || '新会话' }}
                        </span>
                        <el-button
                            class="session-del"
                            text
                            size="small"
                            :icon="Delete"
                            aria-label="删除会话"
                            @click.stop="handleDeleteSession(s)"
                        />
                    </div>
                </div>

                <div class="panel-block">
                    <h3 class="panel-title">快捷提问</h3>
                    <div class="quick-list">
                        <button
                            v-for="q in quickQuestions"
                            :key="q"
                            type="button"
                            class="quick-btn"
                            :disabled="sending"
                            @click="askQuick(q)"
                        >
                            <span>{{ q }}</span>
                            <el-icon size="12"><ArrowRight /></el-icon>
                        </button>
                    </div>
                </div>
            </aside>

            <!-- 右栏：对话区 -->
            <section class="card-wrapper chat-panel">
                <div class="chat-header">
                    <div class="bot-id">
                        <span class="bot-avatar">
                            <el-icon size="18"><MagicStick /></el-icon>
                        </span>
                        <h2 class="card-title">鳜鱼养殖助手</h2>
                    </div>
                    <el-button
                        class="header-new-btn"
                        type="primary"
                        size="small"
                        :icon="Plus"
                        :disabled="sending"
                        @click="handleNewSession"
                    >
                        新建
                    </el-button>
                </div>

                <!-- 消息列表 -->
                <div ref="messageList" class="message-list">
                    <!-- 空状态 -->
                    <div v-if="messages.length === 0" class="chat-welcome">
                        <span class="welcome-mark">
                            <el-icon size="30"><ChatDotRound /></el-icon>
                        </span>
                        <h2>有什么可以帮你？</h2>
                        <div class="welcome-chips">
                            <button
                                v-for="q in quickQuestions.slice(0, 3)"
                                :key="q"
                                type="button"
                                @click="askQuick(q)"
                            >
                                {{ q }}
                            </button>
                        </div>
                    </div>

                    <!-- 消息气泡 -->
                    <div
                        v-for="(msg, index) in messages"
                        :key="index"
                        class="message-row"
                        :class="msg.role === 'user' ? 'row-user' : 'row-assistant'"
                    >
                        <span v-if="msg.role !== 'user'" class="msg-avatar assistant-avatar">
                            <el-icon size="15"><MagicStick /></el-icon>
                        </span>

                        <div class="bubble" :class="msg.role === 'user' ? 'bubble-user' : 'bubble-assistant'">
                            <!-- 用户消息 -->
                            <div v-if="msg.role === 'user'" class="msg-text">{{ msg.content }}</div>

                            <!-- AI 回复 -->
                            <template v-else>
                                <MarkdownContent
                                    class="msg-reply"
                                    :content="msg.content"
                                    :streaming="msg.streaming"
                                />

                                <!-- 回答依据 -->
                                <el-collapse v-if="msg.sources && msg.sources.length > 0" class="source-collapse">
                                    <el-collapse-item :name="index">
                                        <template #title>
                                            <span class="source-title">
                                                <el-icon size="13"><Document /></el-icon>
                                                回答依据（{{ msg.sources.length }}）
                                            </span>
                                        </template>
                                        <div v-for="(src, sIdx) in msg.sources" :key="sIdx" class="source-item">
                                            <div class="source-summary">
                                                <div class="source-path">
                                                    <span class="source-index">来源 {{ sIdx + 1 }}</span>
                                                    <el-tag size="small" type="info">{{ categoryLabel(src) }}</el-tag>
                                                    <span class="source-name">{{ knowledgeTitle(src) }}</span>
                                                </div>
                                                <el-button
                                                    v-if="src.content"
                                                    link
                                                    type="primary"
                                                    size="small"
                                                    @click="toggleSourceContent(msg, sIdx)"
                                                >
                                                    {{ src._open ? '收起原文' : '查看原文' }}
                                                </el-button>
                                            </div>

                                            <div v-if="src.content && src._open" class="source-content">
                                                <div class="source-content-title">{{ knowledgeTitle(src) }}</div>
                                                <pre class="source-content-text">{{ src.content }}</pre>
                                            </div>
                                        </div>
                                    </el-collapse-item>
                                </el-collapse>

                                <!-- 加载中提示：检索阶段显示具体进度，避免空白等待 -->
                                <div v-if="msg.loading" class="typing-tip">
                                    <el-icon class="is-loading"><Loading /></el-icon>
                                    <span>{{ msg.toolStatus || '正在生成...' }}</span>
                                </div>
                            </template>
                        </div>

                        <span v-if="msg.role === 'user'" class="msg-avatar user-avatar">
                            {{ userInitial }}
                        </span>
                    </div>
                </div>

                <!-- 输入区 -->
                <div class="composer">
                    <el-input
                        v-model="inputText"
                        class="composer-input"
                        type="textarea"
                        :rows="2"
                        resize="none"
                        placeholder="输入养殖问题…"
                        @keydown.enter.exact.prevent="handleSend"
                    />
                    <div class="composer-bar">
                        <div class="composer-actions">
                            <el-switch
                                v-model="webSearchEnabled"
                                size="small"
                                active-text="联网"
                                :disabled="sending"
                                style="margin-right: auto;"
                            />
                            <el-button v-if="sending" plain @click="stopGeneration">停止生成</el-button>
                            <el-button
                                type="primary"
                                :icon="Promotion"
                                :loading="sending"
                                :disabled="!inputText.trim()"
                                @click="handleSend"
                            >
                                发送
                            </el-button>
                        </div>
                    </div>
                </div>
            </section>
        </div>
    </div>
</template>

<script setup>
import { computed, ref, reactive, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
    ArrowRight,
    ChatDotRound,
    Delete,
    Document,
    Loading,
    MagicStick,
    Plus,
    Promotion
} from '@element-plus/icons-vue'
import MarkdownContent from '@/components/MarkdownContent.vue'
import {
    chatAgent, chatAgentStream, getAuthUser, getChatSessionId, setChatSessionId,
    createChatSession, fetchChatSessions, fetchChatMessages, deleteChatSession
} from '@/services/api'

// 知识资料中文展示名，取自 knowledge/ 下各文档的一级标题
const KNOWLEDGE_TITLES = {
    'water_quality/parameters.md': '水质参数详解',
    'water_quality/regulation.md': '水质调控方法',
    'water_quality/emergency.md': '水质突变应急处理',
    'diseases/bacterial.md': '细菌性疾病',
    'diseases/fungal_viral.md': '真菌病与病毒病',
    'diseases/parasitic.md': '寄生虫病',
    'breeding/fry.md': '苗种培育',
    'breeding/adult.md': '成鱼养殖',
    'breeding/feeding.md': '饲料与投喂',
    'breeding/daily_mgmt.md': '日常管理'
}

const CATEGORY_LABELS = {
    water_quality: '水质管理',
    diseases: '病害防治',
    breeding: '养殖技术',
    general: '综合资料'
}

// 消息列表：{ role: 'user' | 'assistant', content, sources, loading, streaming, toolStatus }
const messages = ref([])

// 是否允许本次提问联网检索（后端仍会按本地知识命中情况决定要不要真的检索）
const webSearchEnabled = ref(false)

const userInitial = computed(() => {
    const user = getAuthUser()
    const name = user?.display_name || user?.username || '我'
    return String(name).trim().slice(0, 1).toUpperCase()
})

/** 规范化来源：兼容没有原文的旧会话，并挂上前端展开状态 */
function normalizeSources(list) {
    return (Array.isArray(list) ? list : []).map(item => ({
        ...item,
        content: typeof item.content === 'string' ? item.content : '',
        _open: false
    }))
}

function toggleSourceContent(msg, index) {
    const src = msg?.sources?.[index]
    if (src) src._open = !src._open
}

function knowledgeTitle(src) {
    return KNOWLEDGE_TITLES[src?.source] || src?.title || '养殖知识资料'
}

function categoryLabel(src) {
    return CATEGORY_LABELS[src?.category] || '养殖知识'
}

const inputText = ref('')
const sending = ref(false)
const messageList = ref(null)
const sessions = ref([])
const currentSessionId = ref('')

// 流式空闲超时：超过该时长没有新分块则自动停止，比整体超时更适合长回答
const STREAM_IDLE_TIMEOUT = 90000
// 降级到一次性接口时的打字机节奏
const TYPE_CHARS_PER_TICK = 6
const TYPE_TICK_MS = 16

let activeController = null
let idleTimer = null
let stopRequested = false

const quickQuestions = [
    '溶解氧偏低怎么办？',
    '烂鳃病怎么治疗？',
    '氨氮超标如何处理？',
    '鳜鱼适宜的水温是多少？',
    '如何预防水霉病？'
]

// ---------- 会话管理 ----------

/** 加载当前用户的会话列表 */
async function loadSessions() {
    const result = await fetchChatSessions()
    sessions.value = result.data || []
}

/** 回放会话消息：刷新页面后界面与后端上下文保持一致 */
async function restoreMessages(sessionId) {
    const result = await fetchChatMessages(sessionId)
    messages.value = (result.data || []).map(m => ({
        role: m.role === 'user' ? 'user' : 'assistant',
        content: m.content || '',
        sources: normalizeSources(m.sources),
        loading: false,
        streaming: false
    }))
    autoScroll(true)
}

/** 新建会话：ID 由服务端生成，同时切换本地当前会话 */
async function handleNewSession() {
    if (sending.value) return
    const result = await createChatSession()
    if (!result.success) {
        ElMessage.error('新建会话失败，请稍后重试')
        return
    }
    activeController?.abort()
    currentSessionId.value = result.sessionId
    messages.value = []
    inputText.value = ''
    await loadSessions()
}

/** 切换会话 */
async function switchSession(sessionId) {
    if (sending.value || !sessionId || sessionId === currentSessionId.value) return
    setChatSessionId(sessionId)
    currentSessionId.value = sessionId
    await restoreMessages(sessionId)
}

/** 删除会话；若删的是当前会话则自动开一个新会话 */
async function handleDeleteSession(item) {
    if (sending.value) return
    try {
        await ElMessageBox.confirm('删除后该会话的所有消息将无法恢复，是否继续？', '删除会话', {
            type: 'warning',
            confirmButtonText: '删除',
            cancelButtonText: '取消'
        })
    } catch {
        return
    }
    const result = await deleteChatSession(item.session_id)
    if (!result.success) {
        ElMessage.error('删除会话失败')
        return
    }
    if (item.session_id === currentSessionId.value) await handleNewSession()
    else await loadSessions()
}

function clearIdleTimer() {
    if (idleTimer) clearTimeout(idleTimer)
    idleTimer = null
}

function resetIdleTimer(controller) {
    clearIdleTimer()
    idleTimer = setTimeout(() => controller.abort(), STREAM_IDLE_TIMEOUT)
}

/** 仅在用户没有向上翻阅时自动跟随底部，避免流式输出打断阅读 */
function autoScroll(force = false) {
    nextTick(() => {
        const el = messageList.value
        if (!el) return
        const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 100
        if (force || nearBottom) el.scrollTop = el.scrollHeight
    })
}

/** 一次性接口的打字机降级：把完整回复逐段追加，保持流式观感 */
async function typewriter(msg, text, controller) {
    msg.streaming = true
    for (let i = 0; i < text.length; i += TYPE_CHARS_PER_TICK) {
        if (controller.signal.aborted) break
        msg.content += text.slice(i, i + TYPE_CHARS_PER_TICK)
        await new Promise(resolve => setTimeout(resolve, TYPE_TICK_MS))
        autoScroll()
    }
    msg.streaming = false
}

/**
 * 发送消息：优先走 SSE 流式接口，逐块渲染 Markdown 正文
 * 流式不可用时（旧版后端 / 网络异常）降级为一次性接口 + 打字机效果
 */
async function handleSend() {
    const text = inputText.value.trim()
    if (!text || sending.value) return

    messages.value.push({
        role: 'user', content: text, sources: [], loading: false, streaming: false
    })
    inputText.value = ''

    // reactive 包装：流式过程中直接修改该对象即可触发视图更新
    const assistantMsg = reactive({
        role: 'assistant', content: '', sources: [],
        loading: true, streaming: false, toolStatus: ''
    })
    messages.value.push(assistantMsg)
    sending.value = true
    stopRequested = false
    autoScroll(true)

    const controller = new AbortController()
    activeController = controller
    resetIdleTimer(controller)

    let receivedAny = false
    let streamError = ''
    let streamFailure = null
    let streamResult = null

    function appendDelta(chunk) {
        receivedAny = true
        assistantMsg.loading = false
        assistantMsg.streaming = true
        assistantMsg.content += chunk
        resetIdleTimer(controller)
        autoScroll()
    }

    try {
        streamResult = await chatAgentStream(text, getChatSessionId(), {
            signal: controller.signal,
            enableWeb: webSearchEnabled.value,
            onMeta: sources => {
                assistantMsg.sources = normalizeSources(sources)
                resetIdleTimer(controller)
            },
            // 工具通道会先推检索进度，再一次性给正文
            onTool: data => {
                if (data?.phase === 'start') {
                    assistantMsg.toolStatus = data.name === 'web_search'
                        ? '正在检索网络资料...'
                        : '正在检索知识库...'
                } else {
                    assistantMsg.toolStatus = ''
                }
                resetIdleTimer(controller)
            },
            onDelta: appendDelta,
            onError: message => { streamError = message },
            onDone: data => {
                // 工具通道的参考来源随 done 一起下发
                if (Array.isArray(data?.sources) && data.sources.length) {
                    assistantMsg.sources = normalizeSources(data.sources)
                }
                assistantMsg.toolStatus = ''
                clearIdleTimer()
            }
        })
    } catch (err) {
        streamFailure = err
        console.warn('[流式问答不可用]:', err.message)
    }

    const streamDone = Boolean(streamResult?.success)
    const authFailed = Boolean(streamFailure?.message?.includes('登录'))
    // 流已正常结束、已收到正文或已被中止时都不再重发请求，避免重复回答
    const canFallback = !streamDone && !controller.signal.aborted &&
        !receivedAny && !streamError && !authFailed

    if (canFallback) {
        const result = await chatAgent(text, getChatSessionId())
        assistantMsg.sources = normalizeSources(result.sources)
        assistantMsg.loading = false
        await typewriter(assistantMsg, result.reply || '', controller)
    } else if (streamError) {
        assistantMsg.content += `\n\n> ${streamError}`
    } else if (authFailed) {
        assistantMsg.content = '登录已过期，请重新登录。'
    } else if (streamDone && !assistantMsg.content) {
        assistantMsg.content = '本次未生成内容，请重新提问。'
    } else if (controller.signal.aborted && !stopRequested) {
        assistantMsg.content += '\n\n> 生成超时，已停止。'
    } else if (streamFailure && receivedAny && !controller.signal.aborted) {
        assistantMsg.content += '\n\n> 连接中断，以上为已生成的内容。'
    }

    assistantMsg.loading = false
    assistantMsg.streaming = false
    assistantMsg.toolStatus = ''
    sending.value = false
    activeController = null
    clearIdleTimer()
    autoScroll(true)
    // 新会话首次回答后才会落库，刷新列表以显示标题与消息数
    loadSessions()
}

/** 用户主动停止生成：保留已有内容 */
function stopGeneration() {
    stopRequested = true
    activeController?.abort()
}

/** 快捷问题直接发送 */
function askQuick(question) {
    inputText.value = question
    handleSend()
}

onMounted(async () => {
    currentSessionId.value = getChatSessionId()
    // 刷新后从后端回放消息，界面不再空、上下文也不再静默续接
    await Promise.all([
        loadSessions(),
        restoreMessages(currentSessionId.value)
    ])
})

onBeforeUnmount(() => {
    clearIdleTimer()
    activeController?.abort()
})
</script>

<style scoped>
.chat-layout {
    display: grid;
    grid-template-columns: 320px minmax(0, 1fr);
    gap: 18px;
    align-items: stretch;
}

/* ---------- 左栏 ---------- */
.session-panel {
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-height: 0;
}

.session-head {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
}
.new-session-btn {
    flex-shrink: 0;
    height: 30px;
    padding: 0 12px;
    border-radius: 9px;
    font-size: 12px;
}

.session-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
    max-height: 238px;
    overflow-y: auto;
    margin: -4px -4px 0;
    padding: 4px;
}
.session-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    padding: 8px 10px;
    border-radius: 9px;
    border: 1px solid transparent;
    cursor: pointer;
    transition: background 0.18s ease, border-color 0.18s ease;
}
.session-item:hover {
    background: var(--surface-2);
    border-color: var(--line);
}
.session-item.is-active {
    background: var(--accent-soft);
    border-color: rgba(15, 138, 124, 0.18);
}
.session-title {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--text-2);
    font-size: 12.5px;
}
.session-item.is-active .session-title {
    color: var(--accent-ink);
    font-weight: 600;
}
.session-del {
    flex-shrink: 0;
    padding: 2px;
    color: var(--text-3);
    opacity: 0;
    transition: opacity 0.18s ease, color 0.18s ease;
}
.session-item:hover .session-del,
.session-item.is-active .session-del {
    opacity: 1;
}
.session-del:hover {
    color: var(--danger);
    background: transparent;
}
.session-empty {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
    padding: 28px 10px;
    color: var(--text-3);
    font-size: 12px;
    background: var(--surface-2);
    border-radius: 12px;
}

.panel-block {
    padding-top: 16px;
    border-top: 1px solid var(--line);
}
.panel-title {
    margin-bottom: 10px;
    color: var(--text-3);
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
}
.quick-list {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.quick-btn {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    width: 100%;
    padding: 9px 11px;
    border: 1px solid var(--line);
    border-radius: 9px;
    background: #ffffff;
    color: var(--text-2);
    font-size: 12px;
    text-align: left;
    cursor: pointer;
    transition: all 0.18s ease;
}
.quick-btn:hover:not(:disabled) {
    border-color: var(--accent);
    color: var(--accent-strong);
    background: var(--accent-soft);
}
.quick-btn:disabled {
    opacity: 0.55;
    cursor: not-allowed;
}
.quick-btn .el-icon {
    flex-shrink: 0;
    color: var(--text-3);
}
.quick-btn:hover .el-icon {
    color: var(--accent-strong);
}

/* ---------- 右栏：对话 ---------- */
.chat-panel {
    display: flex;
    flex-direction: column;
    min-height: 620px;
    height: calc(100vh - 156px);
    padding: 20px 22px;
}

.chat-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--line);
}
.bot-id {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
}
.bot-avatar {
    display: grid;
    place-items: center;
    width: 38px;
    height: 38px;
    border-radius: 11px;
    background: linear-gradient(135deg, #12998b, #0a675d);
    color: #ffffff;
    flex-shrink: 0;
    box-shadow: 0 10px 20px -14px rgba(11, 114, 103, 0.9);
}
.header-new-btn {
    display: none;
}

.message-list {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 20px;
    overflow-y: auto;
    padding: 20px 4px 16px;
    min-height: 0;
}

/* 空状态 */
.chat-welcome {
    display: flex;
    flex: 1;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 30px 20px;
}
.welcome-mark {
    display: grid;
    place-items: center;
    width: 64px;
    height: 64px;
    margin-bottom: 18px;
    border-radius: 20px;
    background: var(--accent-soft);
    color: var(--accent-strong);
}
.chat-welcome h2 {
    color: var(--text);
    font-size: 19px;
    font-weight: 700;
    letter-spacing: -0.02em;
}
.welcome-chips {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 8px;
    margin-top: 22px;
}
.welcome-chips button {
    padding: 8px 13px;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: #ffffff;
    color: var(--text-2);
    font-size: 12px;
    cursor: pointer;
    transition: all 0.18s ease;
}
.welcome-chips button:hover {
    border-color: var(--accent);
    color: var(--accent-strong);
    background: var(--accent-soft);
}

/* 消息 */
.message-row {
    display: flex;
    align-items: flex-start;
    gap: 9px;
}
.row-user {
    justify-content: flex-end;
}
.row-assistant {
    justify-content: flex-start;
}
.msg-avatar {
    display: grid;
    place-items: center;
    width: 28px;
    height: 28px;
    border-radius: 9px;
    flex-shrink: 0;
    margin-top: 2px;
}
.assistant-avatar {
    background: var(--accent-soft);
    color: var(--accent-strong);
}
.user-avatar {
    background: var(--ink-2);
    color: #ffffff;
    font-size: 11px;
    font-weight: 700;
}

.bubble {
    max-width: 78%;
    padding: 12px 15px;
    border-radius: 14px;
    font-size: 13.5px;
    line-height: 1.7;
    white-space: pre-wrap;
    word-break: break-word;
}
.bubble-user {
    border-bottom-right-radius: 5px;
    background: linear-gradient(135deg, #12998b 0%, #0b7267 100%);
    color: #ffffff;
    box-shadow: 0 12px 24px -20px rgba(11, 114, 103, 0.9);
}
.bubble-assistant {
    border: 1px solid var(--line);
    border-bottom-left-radius: 5px;
    background: var(--surface-2);
    color: var(--text);
}
.msg-reply {
    white-space: normal;
}

/* 回答依据 */
.source-collapse {
    margin-top: 10px;
    border-top: 1px solid var(--line);
    border-bottom: none;
    background: transparent;
    --el-collapse-border-color: transparent;
    --el-collapse-header-bg-color: transparent;
    --el-collapse-content-bg-color: transparent;
}
.source-collapse :deep(.el-collapse-item__header) {
    height: 34px;
    line-height: 34px;
    border-bottom: none;
}
.source-collapse :deep(.el-collapse-item__wrap) {
    border-bottom: none;
}
.source-title {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    color: var(--text-3);
    font-size: 11.5px;
    font-weight: 600;
}
.source-item {
    padding: 8px 0;
    border-bottom: 1px dashed var(--line);
    font-size: 11.5px;
}
.source-item:last-child {
    border-bottom: none;
}
.source-summary {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}
.source-path {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
    flex-wrap: wrap;
}
.source-index {
    color: var(--text-3);
    flex-shrink: 0;
}
.source-name {
    color: var(--text-2);
    word-break: break-all;
}
.source-content {
    margin-top: 8px;
    padding: 9px 11px;
    border-left: 2px solid var(--accent);
    border-radius: 6px;
    background: rgba(15, 138, 124, 0.05);
}
.source-content-title {
    margin-bottom: 4px;
    color: var(--text);
    font-weight: 650;
}
.source-content-text {
    margin: 0;
    max-height: 220px;
    overflow-y: auto;
    white-space: pre-wrap;
    word-break: break-word;
    font-family: inherit;
    font-size: 11.5px;
    line-height: 1.7;
    color: var(--text-2);
}

/* 加载 */
.typing-tip {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-top: 6px;
    color: var(--text-3);
    font-size: 11.5px;
}

/* 输入区 */
.composer {
    margin-top: auto;
    padding: 12px 14px 10px;
    border: 1px solid var(--line);
    border-radius: 14px;
    background: #ffffff;
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.composer:focus-within {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(15, 138, 124, 0.1);
}
.composer-input :deep(.el-textarea__inner) {
    padding: 0;
    border: none;
    box-shadow: none !important;
    background: transparent;
    font-size: 13.5px;
    line-height: 1.7;
    color: var(--text);
}
.composer-input :deep(.el-textarea__inner)::placeholder {
    color: var(--text-3);
}
.composer-bar {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 10px;
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--line);
}
.composer-actions {
    display: flex;
    align-items: center;
    gap: 8px;
}

/* 响应式 */
@media (max-width: 1080px) {
    .chat-layout {
        grid-template-columns: 1fr;
    }
    .header-new-btn {
        display: inline-flex;
    }
    .chat-panel {
        order: 1;
        height: auto;
        min-height: 640px;
    }
    .session-panel {
        order: 2;
    }
    .session-list {
        max-height: 240px;
    }
}

@media (max-width: 640px) {
    .chat-panel {
        padding: 16px;
        min-height: 560px;
    }
    .bubble {
        max-width: 86%;
    }
    .message-list {
        padding: 16px 0 12px;
    }
}
</style>
