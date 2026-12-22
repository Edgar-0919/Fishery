<template>
    <div class="page-shell">
        <header class="page-head">
            <h1 class="page-title">数据分析</h1>
            <div class="page-head-side">
                <el-button :loading="historyLoading" :icon="Refresh" @click="loadHistory">刷新数据</el-button>
            </div>
        </header>

        <!-- 概览三栏 -->
        <div class="analysis-top">
            <section class="card-wrapper env-card">
                <div class="card-header-row">
                    <h2 class="card-title">当前环境</h2>
                </div>

                <div class="env-list">
                    <div v-for="item in envItems" :key="item.label" class="env-row">
                        <span class="env-label">{{ item.label }}</span>
                        <span class="env-value">
                            {{ item.display }}<em>{{ item.unit }}</em>
                        </span>
                    </div>
                </div>
            </section>

            <section class="card-wrapper device-card">
                <div class="card-header-row">
                    <h2 class="card-title">设备状态</h2>
                </div>

                <div class="status-row">
                    <div class="status-chip is-running">
                        <span class="chip-value">{{ statusCount.running }}</span>
                        <span class="chip-label">运行中</span>
                    </div>
                    <div class="status-chip is-online">
                        <span class="chip-value">{{ statusCount.online }}</span>
                        <span class="chip-label">在线</span>
                    </div>
                    <div class="status-chip is-offline">
                        <span class="chip-value">{{ statusCount.offline }}</span>
                        <span class="chip-label">离线</span>
                    </div>
                </div>

                <el-table :data="devices" size="small" max-height="212" empty-text="暂无设备">
                    <el-table-column label="设备" min-width="120">
                        <template #default="{ row }">
                            {{ row.device_name || row.device_identifier }}
                        </template>
                    </el-table-column>
                    <el-table-column label="养殖池" width="86">
                        <template #default="{ row }">{{ row.pond_id || '--' }}</template>
                    </el-table-column>
                    <el-table-column label="类型" width="80">
                        <template #default="{ row }">{{ deviceTypeLabel(row.device_type) }}</template>
                    </el-table-column>
                    <el-table-column label="状态" width="86">
                        <template #default="{ row }">
                            <el-tag :type="deviceStatusType(row.status)" size="small">
                                {{ deviceStatusLabel(row.status) }}
                            </el-tag>
                        </template>
                    </el-table-column>
                </el-table>
            </section>

            <section class="card-wrapper monitor-card">
                <div class="card-header-row">
                    <h2 class="card-title">实时画面</h2>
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
                        <el-icon size="28"><VideoCamera /></el-icon>
                        <span class="gray-tip">监控画面未接入</span>
                    </div>
                    <div class="monitor-shade"></div>
                    <div class="monitor-live"><i class="live-dot"></i>LIVE</div>
                </div>
            </section>
        </div>

        <!-- 趋势与统计 -->
        <div class="analysis-bottom">
            <section class="card-wrapper trend-card">
                <div class="card-header-row">
                    <h2 class="card-title">历史趋势对比</h2>

                    <div class="analysis-controls">
                        <div class="range-switch">
                            <button
                                v-for="option in RANGE_OPTIONS"
                                :key="option.value"
                                type="button"
                                :class="['range-btn', { active: rangeHours === option.value }]"
                                @click="setRange(option.value)"
                            >
                                {{ option.label }}
                            </button>
                        </div>
                        <el-select
                            v-model="selectedMetrics"
                            multiple
                            collapse-tags
                            size="small"
                            style="width: 210px;"
                            placeholder="选择指标"
                            @change="loadHistory"
                        >
                            <el-option
                                v-for="metric in METRIC_OPTIONS"
                                :key="metric.field"
                                :label="metric.label"
                                :value="metric.field"
                            />
                        </el-select>
                        <el-button size="small" :loading="historyLoading" @click="loadHistory">刷新</el-button>
                    </div>
                </div>

                <p v-if="historyError" class="chart-hint">{{ historyError }}</p>

                <div class="chart-wrap">
                    <div ref="historyChartRef" class="chart-box-history"></div>
                    <div v-if="!historyLoading && historyRows.length === 0" class="chart-empty">
                        <el-icon size="26"><DataLine /></el-icon>
                        <span>所选时间范围内没有数据</span>
                    </div>
                </div>
            </section>

            <section class="card-wrapper stats-card">
                <div class="card-header-row">
                    <h2 class="card-title">指标统计</h2>
                </div>

                <el-table
                    :data="statsRows"
                    v-loading="historyLoading"
                    size="small"
                    empty-text="暂无历史数据"
                    max-height="420"
                >
                    <el-table-column label="指标" min-width="110">
                        <template #default="{ row }">
                            <span class="metric-name">{{ row.label }}</span>
                        </template>
                    </el-table-column>
                    <el-table-column label="均值" width="86">
                        <template #default="{ row }">
                            <span class="mono">{{ formatNumber(row.avg, { fixed: true }) }}</span>
                        </template>
                    </el-table-column>
                    <el-table-column label="最小" width="86">
                        <template #default="{ row }">
                            <span class="mono">{{ formatNumber(row.min, { fixed: true }) }}</span>
                        </template>
                    </el-table-column>
                    <el-table-column label="最大" width="86">
                        <template #default="{ row }">
                            <span class="mono">{{ formatNumber(row.max, { fixed: true }) }}</span>
                        </template>
                    </el-table-column>
                    <el-table-column label="单位" width="70">
                        <template #default="{ row }">{{ row.unit || '--' }}</template>
                    </el-table-column>
                </el-table>
            </section>
        </div>
    </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { DataLine, Refresh, VideoCamera } from '@element-plus/icons-vue'
import { dataStore } from '@/stores/dataStore'
import {
    deviceStore,
    refreshDevices,
    countDeviceStatus,
    deviceTypeLabel,
    deviceStatusLabel,
    deviceStatusType
} from '@/stores/deviceStore'
import {
    fetchLatestEnvData,
    fetchHistoryData
} from '@/services/api'
import {
    buildHistoryTrend,
    baseChartOption,
    CHART_PALETTE,
    formatFullTime
} from '@/utils/chart'
import { ENV_METRICS, METRIC_OPTIONS } from '@/utils/metrics'
import { formatNumber, formatDateTime } from '@/utils/format'

const RANGE_OPTIONS = [
    { label: '1 小时', value: 1 },
    { label: '6 小时', value: 6 },
    { label: '24 小时', value: 24 }
]

const historyChartRef = ref(null)
let historyChart = null
const monitorError = ref(false)

// 与设备控制页共用同一份全量设备状态，避免两页统计口径不一致
const devices = computed(() => deviceStore.devices)
const statusCount = computed(() => countDeviceStatus(devices.value))

const historyRows = ref([])
const historyLoading = ref(false)
const historyError = ref('')
const rangeHours = ref(6)
const selectedMetrics = ref(['temperature', 'dissolved_oxygen', 'ph_value'])

const envItems = computed(() => ENV_METRICS.map(item => {
    const value = dataStore.envData[item.key]
    return {
        ...item,
        value,
        display: formatNumber(value, { fixed: true })
    }
}))

const statsRows = computed(() => {
    return selectedMetrics.value.map(field => {
        const meta = METRIC_OPTIONS.find(item => item.field === field) || { label: field, unit: '' }
        const values = historyRows.value
            .map(row => row[field])
            .filter(v => v !== null && v !== undefined && !Number.isNaN(Number(v)))
            .map(Number)

        if (values.length === 0) {
            return { label: meta.label, unit: meta.unit, avg: null, min: null, max: null }
        }
        const sum = values.reduce((acc, cur) => acc + cur, 0)
        return {
            label: meta.label,
            unit: meta.unit,
            avg: sum / values.length,
            min: Math.min(...values),
            max: Math.max(...values)
        }
    })
})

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
    }
}

function setRange(value) {
    if (rangeHours.value === value) return
    rangeHours.value = value
    loadHistory()
}

async function loadHistory() {
    if (selectedMetrics.value.length === 0) {
        historyRows.value = []
        historyError.value = '请至少选择一个指标'
        renderHistoryChart()
        return
    }

    historyLoading.value = true
    historyError.value = ''
    try {
        const end = new Date()
        const start = new Date(end.getTime() - rangeHours.value * 3600 * 1000)
        const result = await fetchHistoryData(
            dataStore.poolId,
            formatDateTime(start),
            formatDateTime(end),
            selectedMetrics.value
        )
        historyRows.value = result.success ? result.data : []
        if (!result.success) {
            historyError.value = result.message || '历史数据加载失败'
        } else if (result.data.length === 0) {
            historyError.value = '所选时间范围内没有数据'
        }
    } finally {
        historyLoading.value = false
        await nextTick()
        renderHistoryChart()
    }
}

function renderHistoryChart() {
    if (!historyChartRef.value) return
    if (!historyChart) historyChart = echarts.init(historyChartRef.value)

    if (historyRows.value.length === 0) {
        historyChart.clear()
        return
    }

    // 固定 20 个时间点：窗口内等距抽样，数据不足时左侧补空位
    const trend = buildHistoryTrend(historyRows.value)
    const base = baseChartOption()

    const series = selectedMetrics.value.map((field, index) => {
        const meta = METRIC_OPTIONS.find(item => item.field === field) || { label: field }
        const color = CHART_PALETTE[index % CHART_PALETTE.length]
        return {
            name: meta.label,
            type: 'line',
            smooth: 0.35,
            symbol: 'circle',
            symbolSize: 6,
            showSymbol: true,
            connectNulls: false,
            data: trend.rows.map(row => {
                if (row.__pad) return null
                const val = row[field]
                return val === null || val === undefined ? null : Number(val)
            }),
            lineStyle: { width: 2.2, color },
            itemStyle: { color, borderColor: '#ffffff', borderWidth: 1.5 },
            emphasis: { focus: 'series', scale: 1.3 }
        }
    })

    historyChart.setOption({
        ...base,
        tooltip: {
            ...base.tooltip,
            axisPointer: { type: 'line', lineStyle: { color: 'rgba(15, 138, 124, 0.28)' } },
            formatter: params => {
                if (!params?.length) return ''
                const index = params[0].dataIndex
                const time = trend.fullTimes[index] || params[0].axisValue
                const rows = params.map(item => {
                    const value = item.value === null || item.value === undefined
                        ? '--'
                        : Number(item.value).toFixed(2)
                    return `<div style="display:flex;align-items:center;justify-content:space-between;gap:18px;margin-top:4px;">` +
                        `<span style="color:#546762;font-size:12px;">${item.marker}${item.seriesName}</span>` +
                        `<strong style="font-size:12px;color:#132521;">${value}</strong></div>`
                }).join('')
                return `<div style="font-size:11px;color:#64756f;">${time}</div>${rows}`
            }
        },
        legend: {
            type: 'scroll',
            bottom: 0,
            itemWidth: 8,
            itemHeight: 8,
            itemGap: 18,
            icon: 'circle',
            textStyle: { fontSize: 11.5, color: '#546762' }
        },
        grid: { left: 12, right: 20, top: 24, bottom: 42, containLabel: true },
        xAxis: {
            ...base.xAxis,
            data: trend.labels,
            axisLabel: { ...base.xAxis.axisLabel, interval: 1 }
        },
        series,
        // 20 个数据点下减少横轴标签密度，窄屏进一步隔点显示
        media: [{
            query: { maxWidth: 640 },
            option: {
                xAxis: {
                    axisLabel: { interval: 3, rotate: 40, fontSize: 9, color: '#64756f' }
                },
                legend: {
                    itemGap: 10,
                    textStyle: { fontSize: 10 }
                },
                grid: { left: 4, right: 8, top: 20, bottom: 38, containLabel: true }
            }
        }]
    }, true)
}

function handleResize() {
    historyChart?.resize()
}

let envTimer = null
let dataTimer = null

onMounted(async () => {
    await Promise.all([syncEnvData(), refreshDevices()])
    await loadHistory()
    window.addEventListener('resize', handleResize)

    envTimer = setInterval(() => {
        syncEnvData()
        refreshDevices()
    }, 15000)

    // 历史趋势每分钟刷新一次即可
    dataTimer = setInterval(loadHistory, 60000)
})

onUnmounted(() => {
    window.removeEventListener('resize', handleResize)
    if (envTimer) clearInterval(envTimer)
    if (dataTimer) clearInterval(dataTimer)
    envTimer = null
    dataTimer = null
    historyChart?.dispose()
    historyChart = null
})
</script>

<style scoped>
.analysis-top {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr) minmax(0, 1fr);
    gap: 18px;
    margin-bottom: 18px;
}

.env-card,
.device-card,
.monitor-card {
    display: flex;
    flex-direction: column;
    min-height: 340px;
}

/* 环境数据 */
.env-list {
    display: flex;
    flex-direction: column;
    gap: 7px;
}
.env-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 12px;
    border-radius: 10px;
    background: var(--surface-2);
    border: 1px solid transparent;
    transition: border-color 0.2s ease;
}
.env-row:hover {
    border-color: var(--line);
}
.env-label {
    color: var(--text-2);
    font-size: 12px;
}
.env-value {
    color: var(--text);
    font-size: 15px;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
}
.env-value em {
    margin-left: 3px;
    font-style: normal;
    font-size: 10px;
    font-weight: 500;
    color: var(--text-3);
}
/* 设备状态 */
.status-row {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 12px;
}
.status-chip {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    padding: 10px 6px;
    border-radius: 11px;
}
.status-chip.is-running { background: #eaf6f0; }
.status-chip.is-online { background: var(--accent-soft); }
.status-chip.is-offline { background: var(--surface-3); }
.chip-value {
    font-size: 21px;
    font-weight: 700;
    color: var(--text);
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
}
.chip-label {
    font-size: 10.5px;
    color: var(--text-3);
}

/* 监控 */
.monitor-frame {
    position: relative;
    flex: 1;
    min-height: 210px;
    border-radius: 13px;
    overflow: hidden;
    background: #dbe6e2;
}
.monitor-img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
}
.monitor-empty {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    background: #eef5f2;
    color: var(--text-3);
}
.monitor-shade {
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, rgba(6, 28, 24, 0.24), transparent 34%, rgba(6, 28, 24, 0.62));
    pointer-events: none;
}
.monitor-live {
    position: absolute;
    top: 11px;
    left: 11px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    height: 23px;
    padding: 0 8px;
    border-radius: 6px;
    border: 1px solid rgba(255, 255, 255, 0.18);
    background: rgba(10, 31, 27, 0.6);
    color: #ffffff;
    font-family: var(--font-mono);
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 0.12em;
    backdrop-filter: blur(6px);
}
.live-dot {
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: #ff6b5e;
    box-shadow: 0 0 0 3px rgba(255, 107, 94, 0.2);
}

/* 趋势与统计 */
.analysis-bottom {
    display: grid;
    grid-template-columns: minmax(0, 1.32fr) minmax(0, 1fr);
    gap: 18px;
}
.trend-card,
.stats-card {
    min-width: 0;
}
.analysis-controls {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}
.range-switch {
    display: inline-flex;
    padding: 3px;
    border-radius: 10px;
    background: var(--surface-3);
}
.range-btn {
    height: 26px;
    padding: 0 11px;
    border: none;
    border-radius: 8px;
    background: transparent;
    color: var(--text-2);
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.18s ease;
}
.range-btn:hover {
    color: var(--accent-strong);
}
.range-btn.active {
    background: #ffffff;
    color: var(--accent-strong);
    box-shadow: 0 2px 8px -4px rgba(8, 36, 32, 0.3);
}
.chart-hint {
    margin: -6px 0 8px;
    color: var(--warning);
    font-size: 12px;
}
.chart-wrap {
    position: relative;
}
.chart-box-history {
    width: 100%;
    height: 390px;
}
.chart-empty {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 8px;
    color: var(--text-3);
    font-size: 12px;
    pointer-events: none;
}
.metric-name {
    font-weight: 650;
    color: var(--text);
}

@media (max-width: 1280px) {
    .analysis-top {
        grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
    }
    .monitor-card {
        grid-column: 1 / -1;
        min-height: 240px;
    }
    .monitor-frame {
        min-height: 230px;
        max-height: 300px;
    }
    .analysis-bottom {
        grid-template-columns: 1fr;
    }
}

@media (max-width: 900px) {
    .analysis-top {
        grid-template-columns: 1fr;
    }
    .monitor-card {
        grid-column: auto;
    }
    .chart-box-history {
        height: 320px;
    }
    .analysis-controls {
        width: 100%;
    }
}

@media (max-width: 560px) {
    .chart-box-history {
        height: 280px;
    }
    .range-switch {
        flex: 1;
        justify-content: space-between;
    }
    .range-btn {
        flex: 1;
    }
}
</style>
