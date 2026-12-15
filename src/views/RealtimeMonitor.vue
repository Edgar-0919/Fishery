<template>
    <div class="page-shell">
        <header class="page-head">
            <h1 class="page-title">养殖环境总览</h1>
            <div class="page-head-side">
                <span class="sample-time">最近采样 {{ dataStore.currentTime }}</span>
            </div>
        </header>

        <div class="overview-grid">
            <!-- 当前环境数据 -->
            <section class="card-wrapper env-card">
                <div class="card-header-row">
                    <h2 class="card-title">
                        <el-icon size="17"><Odometer /></el-icon>
                        当前养殖环境
                    </h2>
                </div>

                <div class="reading-grid">
                    <div
                        v-for="(item, index) in envItems"
                        :key="item.label"
                        class="reading-tile"
                        :class="{ 'span-all': index === envItems.length - 1 }"
                    >
                        <span class="reading-label">{{ item.label }}</span>
                        <div class="reading-value">
                            <strong>{{ item.display }}</strong>
                            <em>{{ item.unit }}</em>
                        </div>
                    </div>
                </div>

                <div class="linkage-tip">
                    <el-icon size="15"><Connection /></el-icon>
                    <span>设备联动 · {{ dataStore.deviceTip }}</span>
                    <span v-if="syncError" class="error-inline">（{{ syncError }}）</span>
                </div>
            </section>

            <!-- 实时画面 -->
            <section class="card-wrapper monitor-card">
                <div class="card-header-row">
                    <h2 class="card-title">
                        <el-icon size="17"><VideoCamera /></el-icon>
                        实时画面
                    </h2>
                </div>

                <div class="monitor-frame">
                    <img
                        v-if="!monitorError"
                        class="monitor-img"
                        src="../static/ai俯拍鱼.png"
                        alt="养殖池实时画面"
                        @error="monitorError = true"
                    />
                    <div v-else class="monitor-empty">
                        <el-icon size="36"><VideoCamera /></el-icon>
                        <span class="gray-tip">监控画面未接入</span>
                    </div>

                    <div class="monitor-shade"></div>
                    <div class="monitor-live"><i class="live-dot"></i>LIVE</div>
                    <div class="monitor-caption">
                        <span>{{ dataStore.currentTime }}</span>
                    </div>
                </div>
            </section>

            <!-- 活跃告警 -->
            <section class="card-wrapper alert-card">
                <div class="card-header-row">
                    <h2 class="card-title">
                        <el-icon size="17"><Bell /></el-icon>
                        活跃告警
                    </h2>
                    <span class="count-pill" :class="{ 'is-empty': dataStore.activeAlerts.length === 0 }">
                        {{ dataStore.activeAlerts.length }}
                    </span>
                </div>

                <div v-if="dataStore.activeAlerts.length === 0" class="alert-empty">
                    <span class="alert-empty-icon">
                        <el-icon size="22"><CircleCheck /></el-icon>
                    </span>
                    <p>暂无活跃告警</p>
                </div>

                <ul v-else class="alert-list">
                    <li v-for="alert in dataStore.activeAlerts" :key="alert.id" class="alert-row">
                        <span class="severity-dot" :class="alert.status === 'escalated' ? 'is-danger' : 'is-warning'"></span>
                        <div class="alert-body">
                            <div class="alert-head">
                                <span class="alert-type">{{ formatAlertType(alert.alert_type) }}</span>
                                <el-tag :type="alert.status === 'escalated' ? 'danger' : 'warning'" size="small">
                                    {{ alert.status === 'escalated' ? '已升级' : '持续中' }}
                                </el-tag>
                            </div>
                            <p class="alert-desc">{{ alertMessage(alert) }}</p>
                        </div>
                    </li>
                </ul>

                <router-link class="more-link" to="/alerts">
                    查看全部告警
                    <el-icon size="13"><ArrowRight /></el-icon>
                </router-link>
            </section>
        </div>

        <!-- 实时趋势 -->
        <section class="card-wrapper trend-card">
            <div class="card-header-row">
                <h2 class="card-title">
                    <el-icon size="17"><TrendCharts /></el-icon>
                    实时趋势
                </h2>
                <div class="trend-status">
                    <span v-if="activeError" class="trend-error">{{ activeError }}</span>
                    <span v-else-if="activeFromCache" class="soft-pill">缓存数据</span>
                </div>
            </div>

            <div class="trend-tabs">
                <button
                    v-for="tab in dataStore.predictTabs"
                    :key="tab"
                    type="button"
                    class="trend-tab"
                    :class="{ active: dataStore.activePredictTab === tab }"
                    @click="switchTab(tab)"
                >
                    {{ tab }}
                </button>
            </div>

            <div ref="predictChartRef" class="chart-box"></div>
        </section>
    </div>
</template>

<script setup>
import { computed, ref, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import {
    ArrowRight,
    Bell,
    CircleCheck,
    Connection,
    Odometer,
    TrendCharts,
    VideoCamera
} from '@element-plus/icons-vue'
import { dataStore } from '@/stores/dataStore'
import { fetchPredictData, fetchLatestEnvData, fetchActiveAlerts } from '@/services/api'
import {
    buildLatestTrend,
    baseChartOption,
    CHART_PALETTE
} from '@/utils/chart'
import { formatAlertType } from '@/utils/labels'
import { ENV_METRICS, METRIC_UNITS } from '@/utils/metrics'
import { formatNumber } from '@/utils/format'

const predictChartRef = ref(null)
let predictChart = null
const activeFromCache = ref(false)
const activeError = ref(null)
const syncError = ref('')
const monitorError = ref(false)

const envItems = computed(() => ENV_METRICS.map(item => {
    const value = dataStore.envData[item.key]
    return {
        ...item,
        value,
        display: formatNumber(value, { fixed: true })
    }
}))

function alertMessage(alert) {
    if (alert.agent_decision) return alert.agent_decision
    return `${alert.pond_id} 持续 ${alert.duration_minutes || 0} 分钟`
}

/**
 * 加载指定指标的数据（网络优先 + 缓存退化）
 */
async function loadDataForMetric(metric) {
    const res = await fetchPredictData(metric, dataStore.poolId)
    dataStore.predictChartMap[metric] = {
        points: res.data.points || [],
        xAxis: res.data.xAxis || [],
        values: res.data.values || [],
        fromCache: res.fromCache,
        error: res.error
    }
    return res
}

/**
 * 绘制/更新 ECharts 图表：固定 20 个点，横轴精确到秒
 */
function renderChart() {
    if (!predictChartRef.value) return
    if (!predictChart) predictChart = echarts.init(predictChartRef.value)

    const metric = dataStore.activePredictTab
    const chartData = dataStore.predictChartMap[metric]
    const trend = buildLatestTrend(chartData || {})

    if (trend.values.length === 0) {
        predictChart.clear()
        return
    }

    const tabIndex = Math.max(0, dataStore.predictTabs.indexOf(metric))
    const color = CHART_PALETTE[tabIndex % CHART_PALETTE.length]
    const unit = METRIC_UNITS[metric] || ''
    const base = baseChartOption()

    predictChart.setOption({
        ...base,
        tooltip: {
            ...base.tooltip,
            axisPointer: { type: 'line', lineStyle: { color: 'rgba(15, 138, 124, 0.3)' } },
            formatter: params => {
                const item = Array.isArray(params) ? params[0] : params
                if (!item) return ''
                const value = item.value === null || item.value === undefined
                    ? '--'
                    : Number(item.value).toFixed(2)
                return `<div style="font-size:11px;color:#64756f;letter-spacing:.04em;">` +
                    `${trend.fullTimes[item.dataIndex] || item.axisValue}</div>` +
                    `<div style="margin-top:6px;font-size:12px;color:#546762;">${metric}</div>` +
                    `<div style="margin-top:2px;font-size:20px;font-weight:700;color:#0b6f64;">` +
                    `${value}<span style="font-size:11px;font-weight:500;color:#64756f;margin-left:4px;">${unit}</span></div>`
            }
        },
        grid: { left: 12, right: 20, top: 24, bottom: 6, containLabel: true },
        xAxis: {
            ...base.xAxis,
            data: trend.labels,
            axisLabel: { ...base.xAxis.axisLabel, interval: 0 }
        },
        // 20 个数据点保留全部时间标签；窄屏下按容器宽度减少标签密度
        media: [{
            query: { maxWidth: 1100 },
            option: {
                xAxis: {
                    axisLabel: { interval: 1, rotate: 30, fontSize: 10, color: '#64756f' }
                }
            }
        }, {
            query: { maxWidth: 560 },
            option: {
                grid: { left: 4, right: 8, top: 20, bottom: 4, containLabel: true },
                xAxis: {
                    axisLabel: { interval: 3, rotate: 40, fontSize: 9, color: '#64756f' }
                }
            }
        }],
        yAxis: {
            ...base.yAxis,
            scale: true,
            axisLabel: { ...base.yAxis.axisLabel, formatter: value => `${value}${unit}` }
        },
        series: [{
            name: metric,
            type: 'line',
            data: trend.values,
            smooth: 0.35,
            symbol: 'circle',
            symbolSize: 7,
            showSymbol: true,
            connectNulls: false,
            lineStyle: { color, width: 2.5 },
            itemStyle: { color, borderColor: '#ffffff', borderWidth: 2 },
            emphasis: { scale: 1.4 },
            areaStyle: {
                color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                    { offset: 0, color: `${color}33` },
                    { offset: 1, color: `${color}05` }
                ])
            }
        }]
    }, { notMerge: false, lazyUpdate: true })
}

/**
 * 切换指标并加载数据
 */
async function switchTab(tab) {
    if (dataStore.activePredictTab === tab) return
    dataStore.activePredictTab = tab
    const current = dataStore.predictChartMap[tab]
    if (!current?.points?.length && !current?.xAxis?.length) {
        await loadDataForMetric(tab)
    }
    activeFromCache.value = dataStore.predictChartMap[tab]?.fromCache || false
    activeError.value = dataStore.predictChartMap[tab]?.error || null
    renderChart()
}

/**
 * 同步环境数据（左上角卡片）
 */
async function syncEnvData() {
    const res = await fetchLatestEnvData(dataStore.poolId)
    if (res.success && res.data) {
        Object.assign(dataStore.envData, {
            waterTemp: res.data.waterTemp,
            dissolvedOxygen: res.data.dissolvedOxygen,
            ph: res.data.ph,
            ammoniaNitrogen: res.data.ammoniaNitrogen,
            nitrite: res.data.nitrite,
            turbidity: res.data.turbidity,
            waterLevel: res.data.waterLevel
        })
        dataStore.currentTime = res.data.currentTime || dataStore.currentTime
        syncError.value = ''
    } else {
        syncError.value = res.message || '数据不可用'
    }
}

/**
 * 同步活跃告警（右侧栏 + 设备联动提示）
 */
async function syncAlerts() {
    const res = await fetchActiveAlerts(dataStore.poolId)
    dataStore.activeAlerts = res.success ? res.data : []
    dataStore.deviceTip = dataStore.activeAlerts.length
        ? `当前 ${dataStore.activeAlerts.length} 条活跃告警，Agent 已介入处理`
        : '暂无告警'
}

const handleResize = () => predictChart?.resize()

let envTimer = null
let alertTimer = null

onMounted(async () => {
    await syncEnvData()
    await syncAlerts()
    const defaultTab = dataStore.activePredictTab
    await loadDataForMetric(defaultTab)
    activeError.value = dataStore.predictChartMap[defaultTab]?.error || null
    activeFromCache.value = dataStore.predictChartMap[defaultTab]?.fromCache || false
    nextTick(() => renderChart())
    window.addEventListener('resize', handleResize)

    // 5 秒轮询环境数据与当前指标趋势
    envTimer = setInterval(async () => {
        await syncEnvData()
        const currentTab = dataStore.activePredictTab
        await loadDataForMetric(currentTab)
        activeError.value = dataStore.predictChartMap[currentTab]?.error || null
        activeFromCache.value = dataStore.predictChartMap[currentTab]?.fromCache || false
        renderChart()
    }, 5000)

    // 15 秒轮询告警，避免过于频繁查库
    alertTimer = setInterval(syncAlerts, 15000)
})

onUnmounted(() => {
    window.removeEventListener('resize', handleResize)
    if (envTimer) clearInterval(envTimer)
    if (alertTimer) clearInterval(alertTimer)
    envTimer = null
    alertTimer = null
    predictChart?.dispose()
    predictChart = null
})
</script>

<style scoped>
.sample-time {
    color: var(--text-3);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
}

.overview-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.08fr) minmax(0, 1.12fr) minmax(0, 0.9fr);
    gap: 18px;
    margin-bottom: 18px;
    align-items: stretch;
}

.env-card,
.monitor-card,
.alert-card {
    display: flex;
    flex-direction: column;
    min-height: 360px;
}

/* 环境数据 */
.reading-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
}
.reading-tile {
    position: relative;
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 13px 14px 12px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--surface-2);
    transition: border-color 0.2s ease, background 0.2s ease;
}
.reading-tile:hover {
    border-color: var(--line-strong);
    background: #ffffff;
}
.reading-tile.span-all {
    grid-column: 1 / -1;
}
.reading-label {
    font-size: 11.5px;
    font-weight: 600;
    color: var(--text-3);
}
.reading-value {
    display: flex;
    align-items: baseline;
    gap: 4px;
}
.reading-value strong {
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--text);
    font-variant-numeric: tabular-nums;
}
.reading-value em {
    font-style: normal;
    font-size: 10.5px;
    color: var(--text-3);
}

.linkage-tip {
    display: flex;
    align-items: flex-start;
    gap: 9px;
    margin-top: auto;
    padding: 11px 13px;
    border-radius: 11px;
    background: var(--accent-soft);
    color: var(--accent-ink);
    font-size: 12px;
    line-height: 1.55;
}
.linkage-tip .el-icon {
    margin-top: 1px;
    color: var(--accent-strong);
    flex-shrink: 0;
}

/* 实时画面 */
.monitor-frame {
    position: relative;
    flex: 1;
    min-height: 260px;
    border-radius: 14px;
    overflow: hidden;
    background: #dbe6e2;
}
.monitor-img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    transition: transform 0.6s ease;
}
.monitor-frame:hover .monitor-img {
    transform: scale(1.03);
}
.monitor-empty {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    color: var(--text-3);
    background: #eef5f2;
}
.monitor-shade {
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(6, 28, 24, 0.28) 0%, transparent 32%, transparent 62%, rgba(6, 28, 24, 0.72) 100%);
    pointer-events: none;
}
.monitor-live {
    position: absolute;
    top: 12px;
    left: 12px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 24px;
    padding: 0 9px;
    border-radius: 6px;
    background: rgba(10, 31, 27, 0.62);
    border: 1px solid rgba(255, 255, 255, 0.18);
    color: #ffffff;
    font-family: var(--font-mono);
    font-size: 9.5px;
    font-weight: 600;
    letter-spacing: 0.12em;
    backdrop-filter: blur(6px);
}
.live-dot {
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: #ff6b5e;
    box-shadow: 0 0 0 3px rgba(255, 107, 94, 0.22);
    animation: live-blink 1.8s ease-in-out infinite;
}
@keyframes live-blink {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.35; }
}
.monitor-caption {
    position: absolute;
    left: 14px;
    right: 14px;
    bottom: 12px;
    display: flex;
    justify-content: flex-end;
    color: rgba(255, 255, 255, 0.82);
    font-family: var(--font-mono);
    font-size: 11px;
    letter-spacing: 0.03em;
    font-variant-numeric: tabular-nums;
}

/* 告警 */
.count-pill {
    display: grid;
    place-items: center;
    min-width: 34px;
    height: 28px;
    padding: 0 9px;
    border-radius: 8px;
    background: #f9eae9;
    color: var(--danger);
    font-size: 13px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
}
.count-pill.is-empty {
    background: var(--surface-3);
    color: var(--text-3);
}
.alert-empty {
    display: flex;
    flex: 1;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    padding: 26px 12px;
    text-align: center;
}
.alert-empty-icon {
    display: grid;
    place-items: center;
    width: 48px;
    height: 48px;
    margin-bottom: 8px;
    border-radius: 50%;
    background: #eaf6f0;
    color: var(--success);
}
.alert-empty p {
    color: var(--text-2);
    font-size: 13px;
    font-weight: 600;
}
.alert-list {
    display: flex;
    flex-direction: column;
    gap: 9px;
    list-style: none;
    max-height: 300px;
    overflow-y: auto;
    padding-right: 2px;
}
.alert-row {
    display: flex;
    gap: 10px;
    padding: 11px 12px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: var(--surface-2);
}
.severity-dot {
    width: 6px;
    height: 6px;
    margin-top: 5px;
    border-radius: 50%;
    flex-shrink: 0;
    background: var(--warning);
}
.severity-dot.is-danger {
    background: var(--danger);
}
.alert-body {
    min-width: 0;
    flex: 1;
}
.alert-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}
.alert-type {
    font-size: 12.5px;
    font-weight: 650;
    color: var(--text);
}
.alert-desc {
    margin-top: 4px;
    color: var(--text-2);
    font-size: 11.5px;
    line-height: 1.55;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
}
.more-link {
    display: inline-flex;
    align-items: center;
    justify-content: flex-end;
    gap: 4px;
    margin-top: 12px;
    color: var(--accent-strong);
    font-size: 12px;
    font-weight: 600;
    transition: gap 0.2s ease;
}
.more-link:hover {
    gap: 8px;
}

/* 趋势 */
.trend-card {
    margin-top: 0;
}
.trend-status {
    display: flex;
    align-items: center;
    gap: 8px;
}
.trend-error {
    color: var(--warning);
    font-size: 12px;
}
.trend-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 8px;
}
.trend-tab {
    height: 32px;
    padding: 0 14px;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: #ffffff;
    color: var(--text-2);
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.2s ease;
}
.trend-tab:hover {
    border-color: var(--accent);
    color: var(--accent-strong);
}
.trend-tab.active {
    border-color: transparent;
    background: var(--ink-2);
    color: #ffffff;
    box-shadow: 0 10px 20px -16px rgba(10, 31, 27, 0.9);
}
.chart-box {
    width: 100%;
    height: 360px;
}

@media (max-width: 1400px) {
    .overview-grid {
        grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    }
    .alert-card {
        grid-column: 1 / -1;
        min-height: 260px;
    }
    .alert-list {
        max-height: 220px;
    }
}

@media (max-width: 900px) {
    .overview-grid {
        grid-template-columns: 1fr;
    }
    .alert-card {
        grid-column: auto;
    }
    .env-card,
    .monitor-card {
        min-height: 320px;
    }
    .chart-box {
        height: 300px;
    }
}

@media (max-width: 560px) {
    .reading-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .reading-value strong {
        font-size: 18px;
    }
    .trend-tab {
        padding: 0 11px;
        font-size: 12px;
    }
    .chart-box {
        height: 260px;
    }
}
</style>
