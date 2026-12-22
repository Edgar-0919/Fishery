<template>
    <div class="page-shell">
        <header class="page-head">
            <h1 class="page-title">告警中心</h1>
            <div class="page-head-side">
                <el-tag v-if="loadError" type="warning" effect="plain">刷新失败</el-tag>
                <el-button :icon="Refresh" :loading="loading" @click="loadAll">刷新</el-button>
            </div>
        </header>

        <!-- 统计概览 -->
        <div class="stat-row">
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">活跃告警</span>
                    <span class="stat-icon is-warning"><el-icon size="17"><Bell /></el-icon></span>
                </div>
                <span class="stat-value warning">{{ activeAlerts.length }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">已升级</span>
                    <span class="stat-icon is-danger"><el-icon size="17"><WarningFilled /></el-icon></span>
                </div>
                <span class="stat-value danger">{{ escalatedAlerts.length }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">Agent 决策</span>
                    <span class="stat-icon"><el-icon size="17"><Cpu /></el-icon></span>
                </div>
                <span class="stat-value primary">{{ decisions.length }}</span>
            </div>
        </div>

        <!-- 明细 -->
        <div class="card-wrapper detail-card">
            <div class="card-header-row">
                <h2 class="card-title">告警明细</h2>
                <div class="header-actions">
                    <el-input
                        v-model="pondFilter"
                        placeholder="按鱼塘筛选"
                        size="small"
                        clearable
                        :prefix-icon="Search"
                        style="width: 200px;"
                        @change="loadAll"
                    />
                    <el-button size="small" :loading="loading" @click="loadAll">刷新</el-button>
                </div>
            </div>

            <el-tabs v-model="activeTab">
                <el-tab-pane :label="`活跃告警 (${activeAlerts.length})`" name="active">
                    <el-table
                        :data="activeAlerts"
                        v-loading="loading"
                        empty-text="当前没有活跃告警"
                        style="width: 100%"
                    >
                        <el-table-column type="expand">
                            <template #default="{ row }">
                                <div class="expand-block">
                                    <div class="expand-item">
                                        <span>Agent 分析</span>
                                        <p>{{ row.agent_decision || '暂无决策记录' }}</p>
                                    </div>
                                    <div class="expand-item">
                                        <span>执行动作</span>
                                        <p>{{ formatCommandType(row.agent_action) }}</p>
                                    </div>
                                    <div class="expand-item">
                                        <span>告警原始类型</span>
                                        <p class="mono">{{ row.alert_type }}</p>
                                    </div>
                                </div>
                            </template>
                        </el-table-column>
                        <el-table-column label="告警" min-width="150">
                            <template #default="{ row }">
                                <span class="alert-name">{{ formatAlertType(row.alert_type) }}</span>
                            </template>
                        </el-table-column>
                        <el-table-column label="鱼塘 / 设备" min-width="150">
                            <template #default="{ row }">
                                <div>{{ row.pond_id }}</div>
                                <div class="gray-tip">{{ row.device_id }}</div>
                            </template>
                        </el-table-column>
                        <el-table-column label="当前值 / 阈值" min-width="140">
                            <template #default="{ row }">
                                <span :class="['mono', isExceeded(row) ? 'danger-text' : '']">
                                    {{ formatNumber(row.alert_value) }} / {{ formatNumber(row.threshold_value) }}
                                </span>
                            </template>
                        </el-table-column>
                        <el-table-column label="持续时长" width="120">
                            <template #default="{ row }">
                                {{ formatDuration(row.duration_minutes) }}
                            </template>
                        </el-table-column>
                        <el-table-column label="开始时间" width="180">
                            <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
                        </el-table-column>
                        <el-table-column label="状态" width="100">
                            <template #default="{ row }">
                                <el-tag :type="statusTagType(row.status)" size="small">
                                    {{ statusLabel(row.status) }}
                                </el-tag>
                            </template>
                        </el-table-column>
                    </el-table>
                </el-tab-pane>

                <el-tab-pane :label="`已升级 (${escalatedAlerts.length})`" name="escalated">
                    <el-table
                        :data="escalatedAlerts"
                        v-loading="loading"
                        empty-text="暂无升级记录"
                        style="width: 100%"
                    >
                        <el-table-column type="expand">
                            <template #default="{ row }">
                                <div class="expand-block">
                                    <div class="expand-item">
                                        <span>Agent 分析</span>
                                        <p>{{ row.agent_decision || '暂无决策记录' }}</p>
                                    </div>
                                    <div class="expand-item">
                                        <span>执行动作</span>
                                        <p>{{ formatCommandType(row.agent_action) }}</p>
                                    </div>
                                </div>
                            </template>
                        </el-table-column>
                        <el-table-column label="告警" min-width="150">
                            <template #default="{ row }">{{ formatAlertType(row.alert_type) }}</template>
                        </el-table-column>
                        <el-table-column label="鱼塘 / 设备" min-width="150">
                            <template #default="{ row }">
                                <div>{{ row.pond_id }}</div>
                                <div class="gray-tip">{{ row.device_id }}</div>
                            </template>
                        </el-table-column>
                        <el-table-column label="峰值 / 阈值" min-width="140">
                            <template #default="{ row }">
                                <span class="mono">
                                    {{ formatNumber(row.alert_value) }} / {{ formatNumber(row.threshold_value) }}
                                </span>
                            </template>
                        </el-table-column>
                        <el-table-column label="持续时长" width="120">
                            <template #default="{ row }">{{ formatDuration(row.duration_minutes) }}</template>
                        </el-table-column>
                        <el-table-column label="开始时间" width="180">
                            <template #default="{ row }">{{ formatTime(row.started_at) }}</template>
                        </el-table-column>
                        <el-table-column label="状态" width="100">
                            <template #default="{ row }">
                                <el-tag :type="statusTagType(row.status)" size="small">
                                    {{ statusLabel(row.status) }}
                                </el-tag>
                            </template>
                        </el-table-column>
                    </el-table>
                </el-tab-pane>

                <el-tab-pane :label="`Agent 决策记录 (${decisions.length})`" name="decisions">
                    <DecisionRecordsTable
                        :decisions="decisions"
                        :loading="loading"
                        empty-text="暂无决策记录"
                        :show-result="false"
                        show-decision
                        status-title="结果"
                    />
                </el-tab-pane>
            </el-tabs>
        </div>
    </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { Bell, Cpu, Refresh, Search, WarningFilled } from '@element-plus/icons-vue'
import {
    fetchActiveAlerts,
    fetchEscalatedAlerts,
    fetchAgentDecisions
} from '@/services/api'
import { dataStore } from '@/stores/dataStore'
import DecisionRecordsTable from '@/components/DecisionRecordsTable.vue'
import { formatAlertType, formatCommandType } from '@/utils/labels'
import { formatNumber, formatTime } from '@/utils/format'

const activeTab = ref('active')
const activeAlerts = ref([])
const escalatedAlerts = ref([])
const decisions = ref([])
const loading = ref(false)
const loadError = ref('')
const pondFilter = ref('')

const decisionLimit = 20

function formatDuration(minutes) {
    const m = Number(minutes) || 0
    if (m < 60) return `${m} 分钟`
    const h = Math.floor(m / 60)
    return `${h} 小时 ${m % 60} 分`
}

function isExceeded(row) {
    const value = Number(row.alert_value)
    const threshold = Number(row.threshold_value)
    if (!Number.isFinite(value) || !Number.isFinite(threshold)) return false
    const type = row.alert_type || ''
    if (type.endsWith('_low') || type.endsWith('_low_warning')) return value < threshold
    return value > threshold
}

function statusLabel(status) {
    return { active: '活跃', escalated: '已升级', resolved: '已解决' }[status] || status || '--'
}

function statusTagType(status) {
    return { active: 'warning', escalated: 'danger', resolved: 'success' }[status] || 'info'
}

/**
 * 加载全部数据：活跃告警、已升级告警、决策记录
 */
async function loadAll() {
    loading.value = true
    loadError.value = ''
    try {
        const pondId = pondFilter.value.trim()
        const [activeRes, escalatedRes, decisionRes] = await Promise.all([
            fetchActiveAlerts(pondId),
            fetchEscalatedAlerts(pondId),
            fetchAgentDecisions({ pondId, limit: decisionLimit })
        ])

        activeAlerts.value = activeRes.success ? activeRes.data : []
        escalatedAlerts.value = escalatedRes.success ? escalatedRes.data : []
        decisions.value = decisionRes.success ? decisionRes.data : []

        // 同步首页告警侧栏
        dataStore.activeAlerts = activeAlerts.value
        dataStore.deviceTip = activeAlerts.value.length
            ? `当前 ${activeAlerts.value.length} 条活跃告警，Agent 已介入处理`
            : '暂无告警'

        if (!activeRes.success || !escalatedRes.success) {
            loadError.value = activeRes.message || escalatedRes.message || '部分数据加载失败'
        }
    } finally {
        loading.value = false
    }
}

let pollTimer = null

onMounted(() => {
    loadAll()
    pollTimer = setInterval(loadAll, 30000)
})

onUnmounted(() => {
    if (pollTimer) clearInterval(pollTimer)
    pollTimer = null
})
</script>

<style scoped>
.stat-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
}

.detail-card {
    min-height: 420px;
}

.header-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}

.expand-block {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 10px;
    padding: 14px 18px;
    background: var(--surface-2);
    border-radius: 12px;
    margin: 2px 0 6px;
}
.expand-item span {
    display: block;
    margin-bottom: 4px;
    color: var(--text-3);
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.08em;
}
.expand-item p {
    color: var(--text);
    font-size: 12.5px;
    line-height: 1.7;
    word-break: break-word;
}

.alert-name {
    font-weight: 650;
    color: var(--text);
}

.danger-text {
    color: var(--danger);
    font-weight: 600;
}

@media (max-width: 760px) {
    .header-actions {
        width: 100%;
    }
    .header-actions :deep(.el-input) {
        flex: 1;
        width: auto !important;
    }
}

@media (max-width: 640px) {
    .stat-row {
        grid-template-columns: 1fr;
    }
}
</style>
