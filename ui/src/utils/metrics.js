/**
 * 指标元数据的唯一来源：字段、短标签、页签标签、单位、环境卡片 key
 *
 * 旧实现把同一组信息分散在 api.js / labels.js / 两个页面里，
 * 这里统一后，页面只按需派生。
 */

export const METRICS = [
    { field: 'temperature', label: '水温', optionLabel: '水温', tabLabel: '水温', unit: '℃', envKey: 'waterTemp' },
    { field: 'dissolved_oxygen', label: '溶解氧', optionLabel: '溶解氧', tabLabel: '溶解氧（DO）', unit: 'mg/L', envKey: 'dissolvedOxygen' },
    { field: 'ph_value', label: 'pH', optionLabel: 'pH 值', tabLabel: 'pH 值', unit: '', envKey: 'ph' },
    { field: 'ammonia_nitrogen', label: '氨氮', optionLabel: '氨氮', tabLabel: '氨氮', unit: 'mg/L', envKey: 'ammoniaNitrogen' },
    { field: 'nitrite', label: '亚硝酸盐', optionLabel: '亚硝酸盐', tabLabel: '亚硝酸盐', unit: 'mg/L', envKey: 'nitrite' },
    { field: 'ts_value', label: '浊度', optionLabel: '浊度', tabLabel: '浊度', unit: 'NTU', envKey: 'turbidity' },
    { field: 'water_level', label: '水位', optionLabel: '水位', tabLabel: '水位', unit: 'm', envKey: 'waterLevel' }
]

/** 字段 -> 短标签（告警文案用） */
export const SENSOR_LABELS = Object.fromEntries(METRICS.map(item => [item.field, item.label]))

/** 趋势页签顺序 */
export const METRIC_TABS = METRICS.map(item => item.tabLabel)

/** 趋势页签显示名 -> 字段 / 单位 */
export const METRIC_FIELD_MAP = Object.fromEntries(METRICS.map(item => [item.tabLabel, item.field]))
export const METRIC_UNIT_MAP = Object.fromEntries(METRICS.map(item => [item.tabLabel, item.unit]))
export const METRIC_UNITS = METRIC_UNIT_MAP

/** 历史指标选择器 */
export const METRIC_OPTIONS = METRICS.map(item => ({
    label: item.optionLabel,
    field: item.field,
    unit: item.unit
}))

/** 实时环境卡片：dataStore.envData 的 key 与展示标签 */
export const ENV_METRICS = METRICS.map(item => ({
    key: item.envKey,
    label: item.optionLabel,
    unit: item.unit
}))
