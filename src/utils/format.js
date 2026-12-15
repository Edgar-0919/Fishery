/** 统一的数字 / 时间格式化 */

export function formatNumber(value, { fixed = false } = {}) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return '--'
    const num = Number(value)
    if (fixed) return num.toFixed(2)
    return Number.isInteger(num) ? String(num) : num.toFixed(2)
}

export function formatFixed(value) {
    return formatNumber(value, { fixed: true })
}

/** 后端时间字符串 -> YYYY-MM-DD HH:mm:ss */
export function formatTime(value) {
    if (!value) return '--'
    return String(value).replace('T', ' ').slice(0, 19)
}

/** Date / 时间字符串 / 时间戳 -> YYYY-MM-DD HH:mm:ss */
export function formatDateTime(value) {
    if (!value) return '--'
    const date = value instanceof Date ? value : new Date(value)
    if (Number.isNaN(date.getTime())) return '--'
    const pad = n => String(n).padStart(2, '0')
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
        `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}
