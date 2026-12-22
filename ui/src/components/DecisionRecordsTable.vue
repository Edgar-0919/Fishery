<template>
    <el-table
        :data="decisions"
        v-loading="loading"
        :empty-text="emptyText"
        :max-height="maxHeight"
        style="width: 100%"
    >
        <el-table-column label="时间" width="180">
            <template #default="{ row }">{{ formatTime(row.ts) }}</template>
        </el-table-column>
        <el-table-column v-if="showDevice" label="设备" min-width="160">
            <template #default="{ row }">
                <div>{{ row.device_id }}</div>
                <div class="gray-tip">{{ row.pond_id }}</div>
            </template>
        </el-table-column>
        <el-table-column label="指令" :width="showDevice ? 140 : 130">
            <template #default="{ row }">
                <span class="mono">{{ formatCommandType(row.command_type) }}</span>
            </template>
        </el-table-column>
        <el-table-column label="来源" width="100">
            <template #default="{ row }">
                <el-tag size="small" :type="row.trigger_source === 'manual' ? 'info' : 'primary'">
                    {{ row.trigger_source === 'manual' ? '人工' : 'Agent' }}
                </el-tag>
            </template>
        </el-table-column>
        <el-table-column :label="statusTitle" width="110">
            <template #default="{ row }">
                <el-tag size="small" :type="commandStatusType(row.status)">
                    {{ commandStatusLabel(row.status) }}
                </el-tag>
            </template>
        </el-table-column>
        <el-table-column label="关联告警" min-width="140">
            <template #default="{ row }">
                {{ formatAlertType(row.alert_type || row.trigger_alert_id) }}
            </template>
        </el-table-column>
        <el-table-column v-if="showResult" label="执行结果" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">{{ row.result || '--' }}</template>
        </el-table-column>
        <el-table-column v-if="showDecision" label="决策分析" min-width="260" show-overflow-tooltip>
            <template #default="{ row }">{{ row.agent_decision || '--' }}</template>
        </el-table-column>
    </el-table>
</template>

<script setup>
import { formatAlertType, formatCommandType } from '@/utils/labels'
import { formatTime } from '@/utils/format'

defineProps({
    decisions: { type: Array, default: () => [] },
    loading: { type: Boolean, default: false },
    emptyText: { type: String, default: '暂无记录' },
    maxHeight: { type: [String, Number], default: undefined },
    showDevice: { type: Boolean, default: false },
    showResult: { type: Boolean, default: true },
    showDecision: { type: Boolean, default: false },
    statusTitle: { type: String, default: '状态' }
})

function commandStatusLabel(status) {
    return { executed: '已执行', pending_approval: '待确认', failed: '失败' }[status] || status || '--'
}

function commandStatusType(status) {
    return { executed: 'success', pending_approval: 'warning', failed: 'danger' }[status] || 'info'
}
</script>

<style scoped>
.mono {
    font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
}

.gray-tip {
    color: #8a9a95;
    font-size: 12px;
}
</style>
