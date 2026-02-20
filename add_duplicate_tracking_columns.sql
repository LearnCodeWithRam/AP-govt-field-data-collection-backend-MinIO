-- Migration: Add duplicate tracking columns to existing nutrition_records table
-- Run this SQL script in your MySQL database

-- Add is_duplicate column
ALTER TABLE nutrition_records 
ADD COLUMN is_duplicate BOOLEAN NOT NULL DEFAULT FALSE AFTER metadata_fingerprint;

-- Add duplicate_of_ids column
ALTER TABLE nutrition_records 
ADD COLUMN duplicate_of_ids TEXT NULL AFTER is_duplicate;

-- Add index for better query performance
CREATE INDEX idx_is_duplicate ON nutrition_records(is_duplicate);

-- Update existing records to mark duplicates
UPDATE nutrition_records r1
SET is_duplicate = TRUE,
    duplicate_of_ids = (
        SELECT GROUP_CONCAT(r2.record_id ORDER BY r2.created_at)
        FROM nutrition_records r2
        WHERE r2.metadata_fingerprint = r1.metadata_fingerprint
        AND r2.created_at < r1.created_at
    )
WHERE EXISTS (
    SELECT 1 FROM nutrition_records r3
    WHERE r3.metadata_fingerprint = r1.metadata_fingerprint
    AND r3.created_at < r1.created_at
);

-- Verify the changes
SELECT record_id, is_duplicate, duplicate_of_ids, created_at 
FROM nutrition_records 
ORDER BY metadata_fingerprint, created_at;
