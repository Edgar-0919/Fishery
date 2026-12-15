-- ================================================================
-- 迁移：Agent 可观测性（批次 1）
-- 适用：已存在的数据库（新建库直接执行 fishery_mysql.sql 即可，无需本脚本）
-- 内容：agent_runs 增加 termination_reason 列
-- 说明：MySQL 8 不支持 ADD COLUMN IF NOT EXISTS，这里用 INFORMATION_SCHEMA
--       判断后动态执行，脚本可重复运行。
-- 执行：mysql -uroot -p fishery < sql/migrate_20261204_observability.sql
-- ================================================================

SET @col_exists := (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'agent_runs'
      AND COLUMN_NAME = 'termination_reason'
);

SET @ddl := IF(
    @col_exists = 0,
    'ALTER TABLE agent_runs ADD COLUMN termination_reason VARCHAR(30) NULL '
    'COMMENT ''循环终止原因：proposed/no_tool_calls/steps_exhausted/timeout/token_budget'' '
    'AFTER fallback_reason',
    'SELECT ''termination_reason 已存在，跳过'' AS msg'
);

PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
