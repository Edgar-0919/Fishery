/**
 * 趋势图数据整理工具
 *
 * 约定：
 * 1. 所有趋势一律固定输出 TREND_POINT_COUNT 个采样点，避免数据量多寡导致曲线忽密忽疏
 * 2. 时间轴标签精确到秒（HH:mm:ss），tooltip 展示完整日期时间
 * 3. 数据不足时在左侧补齐空位（值为 null），不伪造数值
 */

export const TREND_POINT_COUNT = 20

const DEFAULT_INTERVAL = 5000

/** 把后端返回的 ts（字符串 / 秒 / 毫秒）统一转成毫秒时间戳 */
export function normalizeTimestamp(value) {
    if (value === null || value === undefined || value === '') return NaN
    if (typeof value === 'number') return value < 1e12 ? value * 1000 : value
    if (value instanceof Date) return value.getTime()

    const text = String(value).trim()
    // 兼容 "2026-11-21 10:23:45" 与 "2026-11-21T10:23:45"
    const normalized = text.replace(' ', 'T')
    const ms = new Date(normalized).getTime()
    return Number.isFinite(ms) ? ms : NaN
}

function pad(value) {
    return String(value).padStart(2, '0')
}

/** 只保留时分秒，精确到秒 */
export function formatClock(value) {
    const ms = typeof value === 'number' ? value : normalizeTimestamp(value)
    if (!Number.isFinite(ms)) return '--:--:--'
    const date = new Date(ms)
    return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

/** 完整时间，用于 tooltip */
export function formatFullTime(value) {
    const ms = typeof value === 'number' ? value : normalizeTimestamp(value)
    if (!Number.isFinite(ms)) return '--'
    const date = new Date(ms)
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ` +
        `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

function toValue(value) {
    if (value === null || value === undefined || value === '') return null
    const num = Number(value)
    return Number.isFinite(num) ? num : null
}

/** 推断采样间隔：取所有正间隔的中位数，异常数据回退到 5 秒 */
function inferInterval(timestamps) {
    const diffs = []
    for (let i = 1; i < timestamps.length; i += 1) {
        const diff = timestamps[i] - timestamps[i - 1]
        if (diff > 0) diffs.push(diff)
    }
    if (!diffs.length) return DEFAULT_INTERVAL
    diffs.sort((a, b) => a - b)
    return diffs[Math.floor(diffs.length / 2)] || DEFAULT_INTERVAL
}

function emptyTrend() {
    return { labels: [], fullTimes: [], values: [], points: [] }
}

/** 把 { points } / { xAxis, values } / [{ ts, value }] 统一成升序点集 */
function normalizePoints(raw) {
    let list = []
    if (Array.isArray(raw)) {
        list = raw
    } else if (raw && Array.isArray(raw.points)) {
        list = raw.points
    } else if (raw && Array.isArray(raw.xAxis) && Array.isArray(raw.values)) {
        list = raw.xAxis.map((ts, index) => ({ ts, value: raw.values[index] }))
    }

    return list
        .map(item => ({
            ts: normalizeTimestamp(item?.ts),
            value: toValue(item?.value)
        }))
        .filter(item => Number.isFinite(item.ts))
        .sort((a, b) => a.ts - b.ts)
}

/** 左侧补空位，保证点数固定；缺失值保持 null，不编造数据 */
function padLeft(points, count) {
    if (points.length === 0) return []
    if (points.length >= count) return points.slice(-count)

    const interval = inferInterval(points.map(item => item.ts))
    const missing = count - points.length
    const firstTs = points[0].ts
    const padding = []
    for (let i = missing; i > 0; i -= 1) {
        padding.push({ ts: firstTs - interval * i, value: null })
    }
    return [...padding, ...points]
}

/** 等距抽取 count 个点，保留首尾 */
function pickEvenly(items, count) {
    if (items.length <= count) return items.slice()
    const result = []
    for (let i = 0; i < count; i += 1) {
        result.push(items[Math.round((i * (items.length - 1)) / (count - 1))])
    }
    return result
}

/**
 * 实时趋势：取最近 count 个采样点
 * @param {object|Array} raw - fetchPredictData 返回的 data（含 points 或 xAxis/values）
 * @param {number} count
 * @returns {{labels: string[], fullTimes: string[], values: (number|null)[], points: object[]}}
 */
export function buildLatestTrend(raw, count = TREND_POINT_COUNT) {
    const points = normalizePoints(raw)
    if (points.length === 0) return emptyTrend()

    const padded = padLeft(
        points.filter(point => point.value !== null).length > 0
            ? points.filter(point => point.value !== null)
            : points,
        count
    )
    const picked = padded.slice(-count)

    return {
        labels: picked.map(point => formatClock(point.ts)),
        fullTimes: picked.map(point => formatFullTime(point.ts)),
        values: picked.map(point => point.value),
        points: picked
    }
}

/**
 * 历史多指标趋势：在时间窗口内等距取 count 个采样点
 * @param {Array<object>} rows - 后端历史数据（含 ts 与各指标字段）
 * @param {number} count
 * @returns {{labels: string[], fullTimes: string[], rows: object[]}}
 */
export function buildHistoryTrend(rows, count = TREND_POINT_COUNT) {
    const validRows = (Array.isArray(rows) ? rows : [])
        .map(row => ({ ...row, __ts: normalizeTimestamp(row?.ts) }))
        .filter(row => Number.isFinite(row.__ts))
        .sort((a, b) => a.__ts - b.__ts)

    if (validRows.length === 0) {
        return { labels: [], fullTimes: [], rows: [] }
    }

    let padded = validRows
    if (validRows.length < count) {
        const interval = inferInterval(validRows.map(row => row.__ts))
        const missing = count - validRows.length
        const firstTs = validRows[0].__ts
        const padding = []
        for (let i = missing; i > 0; i -= 1) {
            padding.push({ ts: formatFullTime(firstTs - interval * i), __ts: firstTs - interval * i, __pad: true })
        }
        padded = [...padding, ...validRows]
    }

    const picked = pickEvenly(padded, count)

    return {
        labels: picked.map(row => formatClock(row.__ts)),
        fullTimes: picked.map(row => formatFullTime(row.__ts)),
        rows: picked
    }
}

/** 统一图表配色 */
export const CHART_PALETTE = [
    '#0f8a7c',
    '#c8841c',
    '#2f7fbf',
    '#c24b42',
    '#7a5cc4',
    '#1496a4',
    '#6b8e23'
]

/** 统一的 tooltip / 坐标轴样式 */
export function baseChartOption() {
    return {
        color: CHART_PALETTE,
        textStyle: {
            fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif'
        },
        tooltip: {
            trigger: 'axis',
            backgroundColor: 'rgba(255, 255, 255, 0.97)',
            borderColor: '#e2e9e6',
            borderWidth: 1,
            padding: [10, 14],
            textStyle: { color: '#14231f', fontSize: 12 },
            extraCssText: 'border-radius: 12px; box-shadow: 0 16px 40px -18px rgba(8, 36, 32, 0.45);'
        },
        grid: {
            left: 8,
            right: 16,
            top: 20,
            bottom: 8,
            containLabel: true
        },
        xAxis: {
            type: 'category',
            axisLine: { lineStyle: { color: '#e2e9e6' } },
            axisTick: { show: false },
            axisLabel: {
                color: '#64756f',
                fontSize: 11,
                rotate: 30,
                margin: 12,
                hideOverlap: true
            }
        },
        yAxis: {
            type: 'value',
            axisLine: { show: false },
            axisTick: { show: false },
            axisLabel: { color: '#64756f', fontSize: 11 },
            splitLine: { lineStyle: { color: '#eef3f1', type: 'dashed' } }
        }
    }
}
