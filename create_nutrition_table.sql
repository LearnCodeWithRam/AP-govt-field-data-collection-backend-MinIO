-- SQL script to create nutrition_records table (supports 1 to 5+ images per record)
-- Run this on a fresh database (auto-loaded by docker-entrypoint-initdb.d on first start)

CREATE TABLE IF NOT EXISTS nutrition_records (
    record_id VARCHAR(36) PRIMARY KEY,
    metadata_fingerprint VARCHAR(64) NOT NULL,
    serial_number VARCHAR(50) NULL,
    
    -- Duplicate tracking
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_of_ids TEXT NULL,
    
    -- Metadata fields
    timestamp VARCHAR(50) NOT NULL,
    age_month INT NOT NULL,
    gender VARCHAR(10) NOT NULL,
    height_cm FLOAT NOT NULL,
    weight_kg FLOAT NOT NULL,
    muac_mm INT NOT NULL,
    oedema_checked_binary BOOLEAN NOT NULL,
    nutrition_status VARCHAR(50) NOT NULL,
    
    -- Upload status
    upload_status VARCHAR(20) NOT NULL DEFAULT 'WAITING_IMAGE_2',
    image1_uploaded BOOLEAN NOT NULL DEFAULT TRUE,
    image2_uploaded BOOLEAN NOT NULL DEFAULT FALSE,
    image_count INT NOT NULL DEFAULT 0,
    
    -- Image paths (legacy columns + JSON map for multi-image uploads)
    image1_path VARCHAR(500) NULL,
    image2_path VARCHAR(500) NULL,
    image_paths TEXT NULL,
    
    -- Timestamps
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    -- Indexes
    INDEX idx_metadata_fingerprint (metadata_fingerprint),
    INDEX idx_serial_number (serial_number),
    INDEX idx_upload_status (upload_status),
    INDEX idx_is_duplicate (is_duplicate)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
