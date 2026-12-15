-- ================================================================
-- 迁移：记录动作有效性（效果核对结论回写）
-- 适用：已存在的数据库（新建库直接执行 fishery_mysql.sql 即可）
-- 内容：device_commands 增加 effect_ok 列
-- 说明：effect_checked 只表示「检查做过」，effect_ok 才表示「效果好不好」。
--       Agent 需要后者才能避免重复上一个无效动作。
-- 执行：mysql -uroot -p fishery < sql/migrate_20261205_effect_ok.sql
-- ================================================================

SET @col_exists := (
    SELECT COUNT(*)
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'device_commands'
      AND COLUMN_NAME = 'effect_ok'
);

SET @ddl := IF(
    @col_exists = 0,
    'ALTER TABLE device_commands ADD COLUMN effect_ok TINYINT(1) NULL '
    'COMMENT ''效果核对结果：1达标/0未达标/NULL未核对'' AFTER effect_checked',
    'SELECT ''effect_ok 已存在，跳过'' AS msg'
);

PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
