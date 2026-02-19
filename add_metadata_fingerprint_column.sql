-- Migration: Add metadata_fingerprint column to existing nutrition_records table
-- Run this SQL script in your MySQL database

-- Add the metadata_fingerprint column
ALTER TABLE nutrition_records 
ADD COLUMN metadata_fingerprint VARCHAR(64) NOT NULL DEFAULT '' AFTER record_id;

-- Add index for better query performance
CREATE INDEX idx_metadata_fingerprint ON nutrition_records(metadata_fingerprint);

-- Verify the change
DESCRIBE nutrition_records;
