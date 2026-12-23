-- Idempotent MySQL 8.0 migration: add multi-image (up to 5 images) & serial_number support
-- Safe to run multiple times on an existing database without losing data.

SET @db := DATABASE();

-- 1. serial_number column
SET @sql := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE nutrition_records ADD COLUMN serial_number VARCHAR(50) NULL AFTER metadata_fingerprint',
        'SELECT "serial_number already exists"'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'nutrition_records' AND COLUMN_NAME = 'serial_number'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 2. serial_number index
SET @sql := (
    SELECT IF(
        COUNT(*) = 0,
        'CREATE INDEX idx_serial_number ON nutrition_records (serial_number)',
        'SELECT "idx_serial_number already exists"'
    )
    FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'nutrition_records' AND INDEX_NAME = 'idx_serial_number'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 3. image_count column
SET @sql := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE nutrition_records ADD COLUMN image_count INT NOT NULL DEFAULT 0 AFTER image2_uploaded',
        'SELECT "image_count already exists"'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'nutrition_records' AND COLUMN_NAME = 'image_count'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 4. image_paths JSON map column
SET @sql := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE nutrition_records ADD COLUMN image_paths TEXT NULL AFTER image2_path',
        'SELECT "image_paths already exists"'
    )
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'nutrition_records' AND COLUMN_NAME = 'image_paths'
);
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 5. Make image1_path nullable
ALTER TABLE nutrition_records MODIFY COLUMN image1_path VARCHAR(500) NULL;
