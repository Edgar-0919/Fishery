<template>
    <div class="markdown-body" :class="{ 'is-streaming': streaming }" v-html="html" @click="handleLinkClick"></div>
</template>

<script setup>
/**
 * Agent 回复的 Markdown 渲染
 * - 先由 marked 解析，再经 DOMPurify 消毒，避免模型输出中的 HTML/脚本造成 XSS
 * - 流式输出时按帧节流重渲染，避免高频 delta 反复解析整篇文本
 */
import { ref, watch, onBeforeUnmount } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

const props = defineProps({
    content: { type: String, default: '' },
    streaming: { type: Boolean, default: false }
})

marked.setOptions({ gfm: true, breaks: true })

function render(text) {
    return DOMPurify.sanitize(marked.parse(text || ''), {
        FORBID_TAGS: ['style', 'form', 'input', 'iframe', 'object', 'embed'],
        FORBID_ATTR: ['style']
    })
}

// 外链统一新窗口打开；href 已由 DOMPurify 过滤掉 javascript: 等危险协议
function handleLinkClick(event) {
    const link = event.target?.closest?.('a')
    if (!link || !link.href) return
    event.preventDefault()
    window.open(link.href, '_blank', 'noopener,noreferrer')
}

const html = ref(render(props.content))
let frameId = 0

watch(
    () => [props.content, props.streaming],
    () => {
        // 生成结束（或降级打字结束）时立即同步渲染，保证最终内容不丢帧
        if (!props.streaming) {
            if (frameId) cancelAnimationFrame(frameId)
            frameId = 0
            html.value = render(props.content)
            return
        }
        if (frameId) return
        frameId = requestAnimationFrame(() => {
            frameId = 0
            html.value = render(props.content)
        })
    }
)

onBeforeUnmount(() => {
    if (frameId) cancelAnimationFrame(frameId)
})
</script>

<style scoped>
.markdown-body {
    font-size: 13.5px;
    line-height: 1.75;
    /* 覆盖气泡继承的 pre-wrap，换行交给 Markdown 块级标签处理 */
    white-space: normal;
    word-break: break-word;
    color: var(--text);
}

.markdown-body :deep(p),
.markdown-body :deep(ul),
.markdown-body :deep(ol),
.markdown-body :deep(blockquote),
.markdown-body :deep(pre),
.markdown-body :deep(table),
.markdown-body :deep(hr) {
    margin: 0 0 10px;
}

.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4) {
    margin: 14px 0 8px;
    font-weight: 650;
    line-height: 1.4;
    color: var(--text);
    letter-spacing: -0.01em;
}
.markdown-body :deep(h1) { font-size: 1.35em; }
.markdown-body :deep(h2) { font-size: 1.2em; }
.markdown-body :deep(h3) { font-size: 1.08em; }
.markdown-body :deep(h4) { font-size: 1em; }

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
    padding-left: 22px;
}
.markdown-body :deep(li) {
    margin: 3px 0;
}
.markdown-body :deep(strong) {
    font-weight: 650;
    color: var(--text);
}

.markdown-body :deep(a) {
    color: var(--accent-strong);
    text-decoration: none;
    border-bottom: 1px solid rgba(15, 138, 124, 0.3);
}
.markdown-body :deep(a:hover) {
    color: var(--accent);
}

.markdown-body :deep(code) {
    font-family: var(--font-mono);
    font-size: 0.9em;
    background: rgba(15, 138, 124, 0.08);
    color: var(--accent-ink);
    padding: 2px 5px;
    border-radius: 5px;
}
.markdown-body :deep(pre) {
    background: #0b2420;
    color: #dbe9e4;
    padding: 12px 14px;
    border-radius: 10px;
    overflow-x: auto;
    font-size: 12px;
    line-height: 1.65;
}
.markdown-body :deep(pre code) {
    background: transparent;
    color: inherit;
    padding: 0;
    font-size: inherit;
}

.markdown-body :deep(blockquote) {
    border-left: 3px solid var(--accent);
    background: rgba(15, 138, 124, 0.05);
    padding: 5px 12px;
    color: var(--text-2);
    border-radius: 0 6px 6px 0;
}
.markdown-body :deep(hr) {
    border: none;
    border-top: 1px solid var(--line);
}

.markdown-body :deep(table) {
    display: block;
    width: 100%;
    border-collapse: collapse;
    overflow-x: auto;
    font-size: 13px;
}
.markdown-body :deep(th),
.markdown-body :deep(td) {
    border: 1px solid var(--line);
    padding: 6px 10px;
    text-align: left;
}
.markdown-body :deep(th) {
    background: var(--surface-2);
    font-weight: 650;
    color: var(--text-2);
}

.markdown-body :deep(img) {
    max-width: 100%;
    border-radius: 8px;
}

/* 流式生成时的闪烁光标 */
.markdown-body.is-streaming::after {
    content: '';
    display: inline-block;
    width: 2px;
    height: 1em;
    margin-left: 2px;
    vertical-align: -0.15em;
    background: var(--accent);
    animation: md-cursor-blink 1s step-end infinite;
}
@keyframes md-cursor-blink {
    50% { opacity: 0; }
}
</style>
