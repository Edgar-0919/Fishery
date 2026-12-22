/**
 * 后端枚举值 → 中文字面量
 *
 * 后端 alert_type / command_type 都是英文标识，只在这里维护一份映射，
 * 避免各页面各自翻译造成遗漏（如 manual_command 曾以英文原样显示在页面上）。
 */

import { SENSOR_LABELS } from './metrics'

export { SENSOR_LABELS }

/** 非传感器类告警类型 */
export const ALERT_LABELS = {
    effect_check_failed: '指令效果未达标',
    manual_command: '人工下发指令'
}

const DEVICE_LABELS = {
    aerator: '增氧机',
    pump: '水泵',
    feeder: '投饵机'
}

/** 设备指令动作 */
export const COMMAND_LABELS = {
    start_aerator: '启动增氧机',
    stop_aerator: '停止增氧机',
    start_pump: '启动水泵',
    stop_pump: '停止水泵',
    start_feeder: '启动投饵机',
    stop_feeder: '停止投饵机',
    alert_human: '转人工处理',
    no_action: '无动作'
}

/**
 * 告警类型转中文
 * 支持 {sensor}_low / _high / _low_warning / _high_warning / _trend_rising / _trend_falling
 * 以及紧急规则生成的 {action}_emergency（如 alert_human_emergency）
 */
export function formatAlertType(type) {
    if (!type) return '--'
    if (ALERT_LABELS[type]) return ALERT_LABELS[type]

    let m = type.match(/^(.+)_emergency$/)
    if (m) {
        return `紧急规则：${formatCommandType(m[1])}`
    }
    m = type.match(/^(.+?)_(low|high)_warning$/)
    if (m) {
        return `${SENSOR_LABELS[m[1]] || m[1]}${m[2] === 'low' ? '偏低' : '偏高'}（预警）`
    }
    m = type.match(/^(.+?)_trend_(rising|falling)$/)
    if (m) {
        return `${SENSOR_LABELS[m[1]] || m[1]}持续${m[2] === 'rising' ? '上升' : '下降'}（趋势）`
    }
    m = type.match(/^(.+?)_(low|high)$/)
    if (m) {
        return `${SENSOR_LABELS[m[1]] || m[1]}${m[2] === 'low' ? '过低' : '过高'}`
    }
    return type
}

/**
 * 设备指令转中文
 * 未收录的动作按 start_xxx / stop_xxx 规则兜底，避免英文原样展示
 */
export function formatCommandType(type) {
    if (!type) return '--'
    if (COMMAND_LABELS[type]) return COMMAND_LABELS[type]

    const m = String(type).match(/^(start|stop)_(.+)$/)
    if (m) {
        return `${m[1] === 'start' ? '启动' : '停止'}${DEVICE_LABELS[m[2]] || m[2]}`
    }
    return type
}
