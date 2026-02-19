"""
Database migration script to add metadata_fingerprint column
Run this once to update your existing database
"""

from app import app, db
from sqlalchemy import text

def migrate_database():
    """Add metadata_fingerprint column to nutrition_records table"""
    with app.app_context():
        try:
            # Check if column already exists
            result = db.session.execute(text(
                "SELECT COUNT(*) as count FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'nutrition_records' "
                "AND COLUMN_NAME = 'metadata_fingerprint'"
            ))
            
            count = result.fetchone()[0]
            
            if count > 0:
                print("✓ Column 'metadata_fingerprint' already exists")
                return
            
            print("Adding 'metadata_fingerprint' column...")
            
            # Add the column
            db.session.execute(text(
                "ALTER TABLE nutrition_records "
                "ADD COLUMN metadata_fingerprint VARCHAR(64) NOT NULL DEFAULT '' AFTER record_id"
            ))
            
            # Add index
            db.session.execute(text(
                "CREATE INDEX idx_metadata_fingerprint ON nutrition_records(metadata_fingerprint)"
            ))
            
            db.session.commit()
            
            print("✓ Successfully added 'metadata_fingerprint' column and index")
            print("✓ Database migration completed!")
            
        except Exception as e:
            db.session.rollback()
            print(f"✗ Migration failed: {e}")
            raise

if __name__ == "__main__":
    migrate_database()
