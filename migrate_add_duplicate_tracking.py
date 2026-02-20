"""
Database migration script to add duplicate tracking columns
Run this once to update your existing database
"""

from app import app, db
from sqlalchemy import text

def migrate_database():
    """Add duplicate tracking columns to nutrition_records table"""
    with app.app_context():
        try:
            # Check if columns already exist
            result = db.session.execute(text(
                "SELECT COUNT(*) as count FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'nutrition_records' "
                "AND COLUMN_NAME = 'is_duplicate'"
            ))
            
            count = result.fetchone()[0]
            
            if count > 0:
                print("✓ Columns 'is_duplicate' and 'duplicate_of_ids' already exist")
                return
            
            print("Adding duplicate tracking columns...")
            
            # Add is_duplicate column
            db.session.execute(text(
                "ALTER TABLE nutrition_records "
                "ADD COLUMN is_duplicate BOOLEAN NOT NULL DEFAULT FALSE AFTER metadata_fingerprint"
            ))
            
            # Add duplicate_of_ids column
            db.session.execute(text(
                "ALTER TABLE nutrition_records "
                "ADD COLUMN duplicate_of_ids TEXT NULL AFTER is_duplicate"
            ))
            
            # Add index
            db.session.execute(text(
                "CREATE INDEX idx_is_duplicate ON nutrition_records(is_duplicate)"
            ))
            
            db.session.commit()
            
            print("✓ Successfully added duplicate tracking columns and index")
            
            # Update existing records to mark duplicates
            print("Updating existing records to mark duplicates...")
            
            db.session.execute(text("""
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
                )
            """))
            
            db.session.commit()
            
            print("✓ Database migration completed!")
            
            # Show summary
            result = db.session.execute(text(
                "SELECT COUNT(*) as total, "
                "SUM(CASE WHEN is_duplicate = TRUE THEN 1 ELSE 0 END) as duplicates "
                "FROM nutrition_records"
            ))
            
            row = result.fetchone()
            print(f"\nSummary:")
            print(f"  Total records: {row[0]}")
            print(f"  Duplicate records: {row[1]}")
            print(f"  Unique records: {row[0] - row[1]}")
            
        except Exception as e:
            db.session.rollback()
            print(f"✗ Migration failed: {e}")
            raise

if __name__ == "__main__":
    migrate_database()
