<template>
    <div class="page-shell">
        <header class="page-head">
            <div class="page-title-row">
                <h1 class="page-title">设备控制</h1>
                <span class="soft-pill">硬件未接线</span>
            </div>
            <div class="page-head-side">
                <el-button :icon="Refresh" :loading="loading" @click="refreshAll">刷新</el-button>
            </div>
        </header>

        <!-- 统计概览 -->
        <div class="stat-row">
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">设备总数</span>
                    <span class="stat-icon"><el-icon size="17"><Cpu /></el-icon></span>
                </div>
                <span class="stat-value">{{ devices.length }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">运行中</span>
                    <span class="stat-icon is-success"><el-icon size="17"><VideoPlay /></el-icon></span>
                </div>
                <span class="stat-value success">{{ statusCount.running }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">在线</span>
                    <span class="stat-icon"><el-icon size="17"><Connection /></el-icon></span>
                </div>
                <span class="stat-value primary">{{ statusCount.online }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">离线</span>
                    <span class="stat-icon is-info"><el-icon size="17"><SwitchButton /></el-icon></span>
                </div>
                <span class="stat-value muted">{{ statusCount.offline }}</span>
            </div>
        </div>

        <!-- 设备卡片 -->
        <section class="device-section">
            <div class="section-head">
                <h2 class="card-title">设备</h2>
                <div class="header-actions">
                    <el-input
                        v-model="pondFilter"
                        placeholder="按鱼塘筛选"
                        size="small"
                        clearable
                        :prefix-icon="Search"
                        style="width: 170px;"
                        @change="loadCommands"
                    />
                </div>
            </div>

            <el-empty
                v-if="!loading && devices.length === 0"
                description="暂无设备"
            />

            <div v-for="group in groupedDevices" :key="group.pondId" class="pond-group">
                <div class="pond-group-title">
                    <div class="pond-name">
                        <span class="pond-dot"></span>
                        {{ group.pondName }}
                        <span class="soft-pill">{{ group.devices.length }} 台</span>
                    </div>
                </div>

                <div class="device-grid">
                    <article
                        v-for="device in group.devices"
                        :key="device.id"
                        :class="['device-card', `is-${device.status}`]"
                    >
                        <div class="device-head">
                            <span class="device-icon">
                                <el-icon size="18"><Cpu /></el-icon>
                            </span>
                            <div class="device-title">
                                <strong>{{ device.device_name || device.device_identifier }}</strong>
                                <span class="device-sub">
                                    {{ deviceTypeLabel(device.device_type) }} · {{ device.device_identifier }}
                                </span>
                            </div>
                            <span :class="['status-badge', `is-${device.status}`]">
                                <i class="status-dot"></i>
                                {{ deviceStatusLabel(device.status) }}
                            </span>
                        </div>

                        <div class="device-actions">
                            <el-button
                                v-if="device.status !== 'running'"
                                type="primary"
                                size="small"
                                :icon="VideoPlay"
                                :disabled="device.status === 'offline' || submittingId === device.id"
                                :loading="submittingId === device.id"
                                @click="handleCommand(device, `start_${device.device_type}`)"
                            >
                                启动设备
                            </el-button>
                            <el-button
                                v-else
                                type="warning"
                                plain
                                size="small"
                                :loading="submittingId === device.id"
                                @click="handleCommand(device, `stop_${device.device_type}`)"
                            >
                                停止设备
                            </el-button>
                            <span v-if="device.status === 'offline'" class="gray-tip">离线，不可下发</span>
                        </div>
                    </article>
                </div>
            </div>
        </section>

        <!-- 指令记录 -->
        <div class="card-wrapper command-panel">
            <div class="card-header-row">
                <h2 class="card-title">最近指令记录</h2>
            </div>
            <DecisionRecordsTable
                :decisions="commands"
                :loading="loading"
                empty-text="暂无指令记录"
                :max-height="420"
                show-device
            />
        </div>
    </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
    Connection,
    Cpu,
    Refresh,
    Search,
    SwitchButton,
    VideoPlay
} from '@element-plus/icons-vue'
import {
    fetchAgentDecisions,
    sendDeviceCommand
} from '@/services/api'
import {
    deviceStore,
    refreshDevices,
    countDeviceStatus,
    deviceTypeLabel,
    deviceStatusLabel
} from '@/stores/deviceStore'
import DecisionRecordsTable from '@/components/DecisionRecordsTable.vue'

const commands = ref([])
const loading = ref(false)
const submittingId = ref(null)
const pondFilter = ref('')

// 设备状态统一取自 deviceStore；池塘筛选只影响本页展示，不改变全局状态
const devices = computed(() => {
    const keyword = pondFilter.value.trim().toLowerCase()
    if (!keyword) return deviceStore.devices
    return deviceStore.devices.filter(device =>
        String(device.pond_id || '').toLowerCase().includes(keyword)
    )
})

const statusCount = computed(() => countDeviceStatus(devices.value))

const groupedDevices = computed(() => {
    const map = new Map()
    devices.value.forEach(device => {
        const pondId = device.pond_id || '未分组'
        if (!map.has(pondId)) {
            map.set(pondId, {
                pondId,
                pondName: `养殖池 ${pondId}`,
                devices: []
            })
        }
        map.get(pondId).devices.push(device)
    })
    return Array.from(map.values())
})

async function loadCommands() {
    const result = await fetchAgentDecisions({
        pondId: pondFilter.value.trim(),
        limit: 30
    })
    commands.value = result.success ? result.data : []
}

async function refreshAll() {
    loading.value = true
    try {
        await Promise.all([refreshDevices(), loadCommands()])
    } finally {
        loading.value = false
    }
}

/**
 * 下发控制指令
 * 停止增氧机/水泵属于高风险动作，需二次确认
 */
async function handleCommand(device, commandType) {
    const isHighRisk = commandType === 'stop_aerator' || commandType === 'stop_pump'

    try {
        if (isHighRisk) {
            await ElMessageBox.confirm(
                `确认停止 ${device.device_name || device.device_identifier}？` +
                '停止增氧机可能导致溶解氧快速下降，请确认当前水质安全。',
                '高风险操作确认',
                { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消' }
            )
        }

        submittingId.value = device.id
        const payload = {
            command_type: commandType,
            params: commandType.startsWith('start_') ? { duration: 30 } : {}
        }
        const result = await sendDeviceCommand(device.device_identifier, payload)

        if (result.success) {
            ElMessage.success(result.message || '指令已下发')
            await refreshAll()
        } else {
            ElMessage.error(result.message || '指令下发失败')
        }
    } catch (err) {
        // 用户取消确认弹窗
        if (err !== 'cancel' && err !== 'close') {
            console.error('[设备指令]', err)
        }
    } finally {
        submittingId.value = null
    }
}

let pollTimer = null

onMounted(() => {
    refreshAll()
    pollTimer = setInterval(refreshAll, 30000)
})

onUnmounted(() => {
    if (pollTimer) clearInterval(pollTimer)
    pollTimer = null
})
</script>

<style scoped>
.page-title-row {
    display: flex;
    align-items: center;
    gap: 10px;
}

.device-section {
    margin-bottom: 22px;
}

.section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 14px;
}
.section-head .card-title {
    flex-shrink: 0;
}

.header-actions {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}

.pond-group {
    margin-bottom: 22px;
}
.pond-group:last-child {
    margin-bottom: 0;
}
.pond-group-title {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 12px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--line);
}
.pond-name {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--text);
    font-size: 13.5px;
    font-weight: 650;
}
.pond-dot {
    width: 6px;
    height: 6px;
    border-radius: 2px;
    background: var(--accent);
}

.device-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(268px, 1fr));
    gap: 12px;
}
.device-card {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 16px;
    border: 1px solid var(--line);
    border-radius: 14px;
    background: var(--surface);
    box-shadow: var(--shadow-card);
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.device-card:hover {
    border-color: var(--line-strong);
}
.device-card.is-running {
    border-color: #cfe9da;
    background: #fbfefc;
}
.device-head {
    display: flex;
    align-items: flex-start;
    gap: 10px;
}
.device-icon {
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: var(--accent-soft);
    color: var(--accent-strong);
    flex-shrink: 0;
}
.is-running .device-icon {
    background: #eaf6f0;
    color: var(--success);
}
.device-title {
    display: flex;
    flex-direction: column;
    gap: 3px;
    min-width: 0;
    flex: 1;
}
.device-title strong {
    color: var(--text);
    font-size: 13.5px;
    font-weight: 650;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.device-sub {
    color: var(--text-3);
    font-size: 11px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.status-badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    height: 24px;
    padding: 0 9px;
    border-radius: 999px;
    background: var(--surface-3);
    color: var(--text-2);
    font-size: 10.5px;
    font-weight: 600;
    white-space: nowrap;
    flex-shrink: 0;
}
.status-badge .status-dot {
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: currentColor;
}
.status-badge.is-running {
    background: #eaf6f0;
    color: var(--success);
}
.status-badge.is-running .status-dot {
    animation: pulse-dot 2.4s ease-out infinite;
}
.status-badge.is-online {
    background: var(--accent-soft);
    color: var(--accent-strong);
}
.status-badge.is-offline {
    background: var(--surface-3);
    color: var(--text-3);
}

.device-actions {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-top: auto;
}
.device-actions .el-button {
    min-width: 104px;
}

.command-panel {
    min-height: 260px;
}

@media (max-width: 760px) {
    .section-head {
        flex-direction: column;
        align-items: stretch;
        gap: 10px;
    }
    .header-actions {
        width: 100%;
    }
    .header-actions :deep(.el-input) {
        flex: 1;
        width: auto !important;
    }
    .device-grid {
        grid-template-columns: 1fr;
    }
}
</style>
