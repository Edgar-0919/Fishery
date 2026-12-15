<template>
    <div class="page-shell">
        <header class="page-head">
            <h1 class="page-title">人工工单</h1>
            <div class="page-head-side">
                <el-tag v-if="loadError" type="warning" effect="plain">刷新失败</el-tag>
                <el-button :icon="Refresh" :loading="loading" @click="loadTasks">刷新</el-button>
            </div>
        </header>

        <!-- 统计概览 -->
        <div class="stat-row">
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">待处理</span>
                    <span class="stat-icon is-danger"><el-icon size="17"><Tickets /></el-icon></span>
                </div>
                <span class="stat-value danger">{{ statusCount.pending }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">处理中</span>
                    <span class="stat-icon is-warning"><el-icon size="17"><Timer /></el-icon></span>
                </div>
                <span class="stat-value warning">{{ statusCount.processing }}</span>
            </div>
            <div class="card-wrapper stat-card">
                <div class="stat-top">
                    <span class="stat-label">已解决</span>
                    <span class="stat-icon is-success"><el-icon size="17"><CircleCheck /></el-icon></span>
                </div>
                <span class="stat-value success">{{ statusCount.resolved }}</span>
            </div>
        </div>

        <div class="card-wrapper detail-card">
            <div class="card-header-row">
                <h2 class="card-title">工单列表</h2>
                <div class="header-actions">
                    <el-select
                        v-model="statusFilter"
                        placeholder="全部状态"
                        size="small"
                        clearable
                        style="width: 130px;"
                        @change="loadTasks"
                    >
                        <el-option label="待处理" value="pending" />
                        <el-option label="处理中" value="processing" />
                        <el-option label="已解决" value="resolved" />
                    </el-select>
                    <el-input
                        v-model="pondFilter"
                        placeholder="鱼塘 ID"
                        size="small"
                        clearable
                        :prefix-icon="Search"
                        style="width: 140px;"
                        @change="loadTasks"
                    />
                    <el-button size="small" :loading="loading" @click="loadTasks">刷新</el-button>
                </div>
            </div>

            <el-table
                :data="tasks"
                v-loading="loading"
                empty-text="暂无工单"
                style="width: 100%"
            >
                <el-table-column prop="id" label="工单号" width="84">
                    <template #default="{ row }">
                        <span class="mono task-id">#{{ row.id }}</span>
                    </template>
                </el-table-column>
                <el-table-column label="告警类型" min-width="130">
                    <template #default="{ row }">
                        <span class="alert-name">{{ formatAlertType(row.alert_type) }}</span>
                    </template>
                </el-table-column>
                <el-table-column label="鱼塘" width="92">
                    <template #default="{ row }">{{ row.pond_id }}</template>
                </el-table-column>
                <el-table-column label="异常值 / 阈值" width="132">
                    <template #default="{ row }">
                        <span class="mono">
                            {{ formatNumber(row.alert_value) }} / {{ formatNumber(row.threshold_value) }}
                        </span>
                    </template>
                </el-table-column>
                <el-table-column label="升级时间" width="172">
                    <template #default="{ row }">{{ formatTime(row.escalated_at) }}</template>
                </el-table-column>
                <el-table-column label="状态" width="96">
                    <template #default="{ row }">
                        <el-tag :type="statusTagType(row.status)" size="small">
                            {{ statusLabel(row.status) }}
                        </el-tag>
                    </template>
                </el-table-column>
                <el-table-column label="处理人" width="96">
                    <template #default="{ row }">{{ row.handler || '--' }}</template>
                </el-table-column>
                <el-table-column label="备注" min-width="140" show-overflow-tooltip>
                    <template #default="{ row }">{{ row.remark || '--' }}</template>
                </el-table-column>
                <el-table-column label="操作" width="166" fixed="right">
                    <template #default="{ row }">
                        <el-button
                            v-if="row.status === 'pending'"
                            size="small"
                            type="primary"
                            link
                            @click="openDialog(row, 'process')"
                        >
                            开始处理
                        </el-button>
                        <el-button
                            v-if="row.status !== 'resolved'"
                            size="small"
                            type="success"
                            link
                            @click="openDialog(row, 'resolve')"
                        >
                            标记已解决
                        </el-button>
                        <span v-if="row.status === 'resolved'" class="gray-tip">已闭环</span>
                    </template>
                </el-table-column>
            </el-table>
        </div>

        <!-- 处理弹窗 -->
        <el-dialog
            v-model="dialogVisible"
            :title="dialogMode === 'process' ? '开始处理工单' : '标记工单已解决'"
            width="460px"
        >
            <el-form :model="form" label-width="80px">
                <el-form-item label="工单号">
                    <span class="mono">#{{ currentTask?.id }}</span>
                </el-form-item>
                <el-form-item label="告警">
                    <span>{{ formatAlertType(currentTask?.alert_type) }}</span>
                </el-form-item>
                <el-form-item label="处理人">
                    <el-input v-model="form.handler" placeholder="请输入处理人" />
                </el-form-item>
                <el-form-item label="处理备注">
                    <el-input
                        v-model="form.remark"
                        type="textarea"
                        :rows="3"
                        placeholder="填写处理情况"
                    />
                </el-form-item>
            </el-form>
            <template #footer>
                <el-button @click="dialogVisible = false">取消</el-button>
                <el-button type="primary" :loading="submitting" @click="submit">
                    确认
                </el-button>
            </template>
        </el-dialog>
    </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { CircleCheck, Refresh, Search, Tickets, Timer } from '@element-plus/icons-vue'
import {
    fetchManualTasks,
    processManualTask,
    resolveManualTask
} from '@/services/api'
import { formatAlertType } from '@/utils/labels'
import { formatNumber, formatTime } from '@/utils/format'

const tasks = ref([])
const loading = ref(false)
const submitting = ref(false)
const loadError = ref('')
const statusFilter = ref('')
const pondFilter = ref('')

const dialogVisible = ref(false)
const dialogMode = ref('process')
const currentTask = ref(null)
const form = reactive({ handler: 'admin', remark: '' })

const statusCount = computed(() => {
    const result = { pending: 0, processing: 0, resolved: 0 }
    tasks.value.forEach(task => {
        if (result[task.status] !== undefined) result[task.status] += 1
    })
    return result
})

function statusLabel(status) {
    return { pending: '待处理', processing: '处理中', resolved: '已解决' }[status] || status || '--'
}

function statusTagType(status) {
    return { pending: 'danger', processing: 'warning', resolved: 'success' }[status] || 'info'
}

async function loadTasks() {
    loading.value = true
    loadError.value = ''
    try {
        const result = await fetchManualTasks({
            status: statusFilter.value || '',
            pondId: pondFilter.value.trim()
        })
        tasks.value = result.success ? result.data : []
        if (!result.success) loadError.value = result.message || '工单加载失败'
    } finally {
        loading.value = false
    }
}

function openDialog(task, mode) {
    currentTask.value = task
    dialogMode.value = mode
    form.handler = task.handler || 'admin'
    form.remark = task.remark || ''
    dialogVisible.value = true
}

async function submit() {
    if (!currentTask.value) return
    if (!form.handler.trim()) {
        ElMessage.warning('请填写处理人')
        return
    }

    submitting.value = true
    try {
        const action = dialogMode.value === 'process' ? processManualTask : resolveManualTask
        const result = await action(currentTask.value.id, {
            handler: form.handler.trim(),
            remark: form.remark.trim()
        })
        if (result.success) {
            ElMessage.success(result.message || '操作成功')
            dialogVisible.value = false
            await loadTasks()
        } else {
            ElMessage.error(result.message || '操作失败')
        }
    } finally {
        submitting.value = false
    }
}

let pollTimer = null

onMounted(() => {
    loadTasks()
    pollTimer = setInterval(loadTasks, 30000)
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

.task-id {
    color: var(--accent-strong);
    font-weight: 600;
}

.alert-name {
    font-weight: 650;
    color: var(--text);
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
