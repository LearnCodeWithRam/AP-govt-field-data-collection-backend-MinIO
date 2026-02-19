# Poshan Drishti - Child Nutrition Record Management API

## Overview

Poshan Drishti is a Flask-based REST API for managing child nutrition records with a two-phase image upload system. Designed for offline-first mobile applications, it supports collecting nutritional data along with two images per child (without ruler and with ruler) for height estimation and malnutrition detection.

## Key Features

### Core Functionality
- **Two-Phase Image Upload**: Separate endpoints for uploading images without ruler (Image1) and with ruler (Image2)
- **Offline Sync Support**: Designed to work with mobile apps that collect data offline and sync later
- **Intelligent Duplicate Detection**: Hash-based detection that warns about duplicate nutritional data without blocking submissions
- **Comprehensive Validation**: Validates nutritional metadata, image format, size, and content
- **Status Tracking**: Track upload status (WAITING_IMAGE_2, COMPLETE) for each record
- **Bulk Download**: Download all nutrition records with metadata in CSV/JSON format along with images in a single ZIP file
- **Record Management**: Create, retrieve, and delete nutrition records

### Data Collection
- **Nutritional Metadata**: Timestamp, age, gender, height, weight, MUAC, oedema status, nutrition status
- **Image Storage**: Stores two images per child with organized folder structure
- **Unique Record IDs**: 6-character unique identifiers for each nutrition record
- **Timestamps**: Automatic creation and update timestamps for audit trails

### Security & Validation
- **API Key Authentication**: All endpoints protected with `poshan-drishti-API-Key` header
- **Image Validation**: 
  - File type validation (JPEG/PNG)
  - Size limit (16MB max)
  - Content verification using PIL
  - Empty file detection
- **Metadata Validation**: 
  - Required field checks
  - Data type validation
  - Range validation (positive values for measurements)
  - Gender validation (Male/Female)
- **Duplicate Image Prevention**: Prevents uploading Image2 twice to the same record

### Duplicate Detection System
- **Hash-based Detection**: Uses SHA-256 hash of nutritional metadata (not images) to detect duplicates
- **Warning System**: Returns `SUCCESS_WITH_WARNING` status when duplicate data is detected
- **Non-blocking**: Always creates the record, even if duplicate data exists
- **Detailed Information**: Shows which existing records have similar data
- **Performance Optimized**: Only hashes metadata, not images

### Database
- **MySQL Backend**: Robust relational database with SQLAlchemy ORM
- **File System Storage**: Images stored in organized folder structure
- **Transaction Safety**: Database transactions with rollback on errors
- **Indexing**: Optimized queries with indexes on upload_status and metadata_fingerprint

## Architecture

```
poshan_drishti_app/
├── app.py                          # Main Flask application
├── requirements.txt                # Python dependencies
├── .env                           # Environment configuration
├── create_nutrition_table.sql     # Database schema
├── add_metadata_fingerprint_column.sql  # Migration script
├── migrate_database.py            # Python migration script
├── test_nutrition_api.py          # Comprehensive API test suite
├── test_duplicate_warning.py      # Duplicate detection test
├── image/
│   └── real.jpg                   # Sample real image for testing
├── uploads/
│   └── nutrition_records/
│       └── {record_id}/
│           ├── image1.jpg         # Photo without ruler
│           └── image2.jpg         # Photo with ruler
└── docs/
    ├── README.md                  # This file
    ├── SETUP_GUIDE.md            # Installation guide
    ├── NUTRITION_API_GUIDE.md    # API documentation
    └── API_KEY_SETUP.md          # Security setup
```

## Quick Start

### Prerequisites
- Python 3.8+
- MySQL 5.7+ or MariaDB 10.3+
- pip (Python package manager)

### Installation

1. **Clone or download the project**
```bash
cd poshan_drishti_app
```

2. **Create virtual environment**
```bash
python -m venv .myenv
# On Windows:
.myenv\Scripts\activate
# On Linux/Mac:
source .myenv/bin/activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Configure environment variables**

Create a `.env` file:
```env
MYSQL_HOST=localhost:3306
MYSQL_USER=poshan_user
MYSQL_PASSWORD=your_secure_password
MYSQL_DATABASE=poshan_drishti_db
SECRET_KEY=generate-a-strong-secret-key-here
API_KEY=your-api-key-here
FLASK_DEBUG=False
PORT=5000
UPLOAD_FOLDER=uploads
```

5. **Create MySQL database**
```sql
CREATE DATABASE poshan_drishti_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'poshan_user'@'localhost' IDENTIFIED BY 'your_secure_password';
GRANT ALL PRIVILEGES ON poshan_drishti_db.* TO 'poshan_user'@'localhost';
FLUSH PRIVILEGES;
```

6. **Initialize database tables**
```bash
python app.py
```
The application will automatically create tables on first run.

7. **Run the application**
```bash
python app.py
```

The API will be available at `http://localhost:5000`

### Testing

Run the comprehensive test suite:
```bash
python test_nutrition_api.py
```

Test duplicate detection:
```bash
python test_duplicate_warning.py
```

## API Endpoints

### Authentication
All endpoints (except `/health`) require the `poshan-drishti-API-Key` header.

### 1. Health Check
```bash
GET /health
```

**Response:**
```json
{
  "status": "healthy",
  "database": "connected",
  "timestamp": "2026-02-19T10:30:00Z"
}
```

### 2. Create Nutrition Record with Image1

Upload nutritional data and first image (without ruler).

```bash
POST /api/v1/records/create
```

**Headers:**
- `poshan-drishti-API-Key`: Your API key

**Form Data:**
- `metadata` (JSON string): Nutritional data
- `photo_without_ruler_image1` (file): Image without ruler

**Metadata Schema:**
```json
{
  "timestamp": "2026-02-17T14:32:10Z",
  "age_month": 26,
  "gender": "Male",
  "height_cm": 86.4,
  "weight_kg": 10.2,
  "muac_mm": 113,
  "oedema_checked_binary": false,
  "nutrition_status": "SAM"
}
```

**Example (cURL):**
```bash
curl -X POST http://localhost:5000/api/v1/records/create \
  -H "poshan-drishti-API-Key: your-api-key" \
  -F 'metadata={"timestamp":"2026-02-17T14:32:10Z","age_month":26,"gender":"Male","height_cm":86.4,"weight_kg":10.2,"muac_mm":113,"oedema_checked_binary":false,"nutrition_status":"SAM"}' \
  -F "photo_without_ruler_image1=@image1.jpg"
```

**Success Response (201) - Unique Data:**
```json
{
  "status": "SUCCESS",
  "status_code": "201",
  "record_id": "8fd3a2",
  "upload_status": "WAITING_IMAGE_2",
  "image1_uploaded": true,
  "image2_uploaded": false
}
```

**Success Response (201) - Duplicate Data Detected:**
```json
{
  "status": "SUCCESS_WITH_WARNING",
  "status_code": "201",
  "record_id": "9ae4b1",
  "upload_status": "WAITING_IMAGE_2",
  "image1_uploaded": true,
  "image2_uploaded": false,
  "warning": "Duplicate nutritional data detected",
  "message": "Record created successfully, but similar data already exists in records: 8fd3a2",
  "duplicate_record_ids": ["8fd3a2"]
}
```

### 3. Upload Image2 (with ruler)

Upload second image to an existing record.

```bash
POST /api/v1/records/upload-image2
```

**Headers:**
- `poshan-drishti-API-Key`: Your API key

**Form Data:**
- `metadata` (JSON string): `{"record_id": "8fd3a2"}`
- `photo_with_ruler_image2` (file): Image with ruler

**Example (cURL):**
```bash
curl -X POST http://localhost:5000/api/v1/records/upload-image2 \
  -H "poshan-drishti-API-Key: your-api-key" \
  -F 'metadata={"record_id":"8fd3a2"}' \
  -F "photo_with_ruler_image2=@image2.jpg"
```

**Success Response (200):**
```json
{
  "status": "SUCCESS",
  "status_code": "200",
  "record_id": "8fd3a2",
  "upload_status": "COMPLETE",
  "image1_uploaded": true,
  "image2_uploaded": true
}
```

**Already Uploaded Response (200):**
```json
{
  "status": "ALREADY_UPLOADED",
  "record_id": "8fd3a2",
  "upload_status": "COMPLETE"
}
```

### 4. Get Record Status

Check the upload status of a nutrition record.

```bash
GET /api/v1/records/status/{record_id}
```

**Example (cURL):**
```bash
curl -X GET http://localhost:5000/api/v1/records/status/8fd3a2 \
  -H "poshan-drishti-API-Key: your-api-key"
```

**Response (200):**
```json
{
  "record_id": "8fd3a2",
  "upload_status": "COMPLETE",
  "image1_uploaded": true,
  "image2_uploaded": true
}
```

**Not Found Response (404):**
```json
{
  "error": "NOT_FOUND",
  "message": "Record not found",
  "record_id": "invalid"
}
```

### 5. Download All Nutrition Records

Download all records with metadata and images in a single ZIP file.

```bash
GET /api/v1/records/download/all
```

**Example (cURL):**
```bash
curl -X GET http://localhost:5000/api/v1/records/download/all \
  -H "poshan-drishti-API-Key: your-api-key" \
  --output all_nutrition_records.zip
```

**ZIP Contents:**
```
all_nutrition_records.zip
├── nutrition_records_metadata.csv
├── nutrition_records_metadata.json
├── 8fd3a2/
│   ├── image1_without_ruler.jpg
│   └── image2_with_ruler.jpg
├── 9ae4b1/
│   ├── image1_without_ruler.jpg
│   └── image2_with_ruler.jpg
└── ...
```

**CSV Format:**
```csv
record_id,timestamp,age_month,gender,height_cm,weight_kg,muac_mm,oedema_checked_binary,nutrition_status,upload_status,image1_uploaded,image2_uploaded,created_at,updated_at
8fd3a2,2026-02-17T14:32:10Z,26,Male,86.4,10.2,113,False,SAM,COMPLETE,True,True,2026-02-17 14:35:20,2026-02-17 14:40:15
```

### 6. Delete Nutrition Record

Delete a nutrition record and its associated images.

```bash
DELETE /api/v1/records/delete/{record_id}
```

**Example (cURL):**
```bash
curl -X DELETE http://localhost:5000/api/v1/records/delete/8fd3a2 \
  -H "poshan-drishti-API-Key: your-api-key"
```

**Success Response (200):**
```json
{
  "status": "SUCCESS",
  "message": "Record deleted successfully",
  "record_id": "8fd3a2",
  "deleted_images": ["image1", "image2"]
}
```

**Not Found Response (404):**
```json
{
  "error": "NOT_FOUND",
  "message": "Record not found",
  "record_id": "invalid"
}
```

## Metadata Field Specifications

| Field | Type | Required | Validation | Description |
|-------|------|----------|------------|-------------|
| `timestamp` | string | Yes | ISO 8601 format | When measurement was taken |
| `age_month` | integer | Yes | > 0 | Child's age in months |
| `gender` | string | Yes | "Male" or "Female" | Child's gender |
| `height_cm` | float | Yes | > 0 | Height in centimeters |
| `weight_kg` | float | Yes | > 0 | Weight in kilograms |
| `muac_mm` | integer | Yes | > 0 | Mid-Upper Arm Circumference in mm |
| `oedema_checked_binary` | boolean | Yes | true/false | Oedema presence |
| `nutrition_status` | string | Yes | Non-empty | e.g., "SAM", "MAM", "Normal" |

## Error Responses

### Validation Error (400)
```json
{
  "error": "VALIDATION_ERROR",
  "message": "Invalid metadata fields",
  "field_errors": {
    "age_month": "Must be a positive integer",
    "gender": "Must be 'Male' or 'Female'",
    "height_cm": "Must be a positive number"
  }
}
```

### Authentication Error (401)
```json
{
  "error": "Invalid or missing API key"
}
```

### Not Found Error (404)
```json
{
  "error": "NOT_FOUND",
  "message": "Record not found",
  "record_id": "invalid"
}
```

### Storage Error (500)
```json
{
  "error": "STORAGE_ERROR",
  "message": "Failed to store image: disk full"
}
```

### Internal Error (500)
```json
{
  "error": "INTERNAL_ERROR",
  "message": "An internal error occurred"
}
```

## Upload Status States

| Status | Description |
|--------|-------------|
| `WAITING_IMAGE_2` | Record created with Image1, waiting for Image2 |
| `COMPLETE` | Both images uploaded successfully |

## Response Status Types

| Status | Description |
|--------|-------------|
| `SUCCESS` | Operation completed successfully, no duplicates detected |
| `SUCCESS_WITH_WARNING` | Operation completed successfully, but duplicate nutritional data detected |
| `ALREADY_UPLOADED` | Image2 already uploaded for this record |
| `ALREADY_EXISTS` | (Deprecated) Record with same data already exists |

## Image Requirements

- **Formats**: JPEG, PNG
- **Max Size**: 16MB per image
- **Validation**: Must be valid image data (verified with PIL)
- **Naming**: 
  - Image1: `image1_without_ruler.jpg`
  - Image2: `image2_with_ruler.jpg`

## Duplicate Detection Logic

The system uses SHA-256 hashing of nutritional metadata to detect duplicates:

**What is hashed:**
- timestamp
- age_month
- gender
- height_cm
- weight_kg
- muac_mm
- oedema_checked_binary
- nutrition_status

**What is NOT hashed:**
- Images (to avoid memory overhead)
- Record IDs
- Upload timestamps

**Behavior:**
1. When creating a record, the system computes a hash of the nutritional data
2. It checks if any existing records have the same hash
3. If duplicates exist:
   - The new record is still created (non-blocking)
   - Response includes `SUCCESS_WITH_WARNING` status
   - Lists all existing records with identical data
4. If no duplicates exist:
   - Response includes `SUCCESS` status

**Benefits:**
- ✅ Never blocks data collection
- ⚠️ Alerts about potential duplicate submissions
- 📊 Helps identify data quality issues
- 🚀 Fast performance (only hashes metadata)

## Python Client Example

```python
import requests
import json

API_URL = "http://localhost:5000"
API_KEY = "your-api-key"
headers = {"poshan-drishti-API-Key": API_KEY}

# Step 1: Create record with Image1
metadata = {
    "timestamp": "2026-02-17T14:32:10Z",
    "age_month": 26,
    "gender": "Male",
    "height_cm": 86.4,
    "weight_kg": 10.2,
    "muac_mm": 113,
    "oedema_checked_binary": False,
    "nutrition_status": "SAM"
}

with open('image1.jpg', 'rb') as img1:
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_without_ruler_image1': ('image1.jpg', img1, 'image/jpeg')
    }
    response = requests.post(f"{API_URL}/api/v1/records/create", 
                            headers=headers, files=files)
    result = response.json()
    
    # Check for duplicate warning
    if result.get('status') == 'SUCCESS_WITH_WARNING':
        print(f"⚠ Warning: {result.get('message')}")
        print(f"Duplicate records: {result.get('duplicate_record_ids')}")
    
    record_id = result['record_id']
    print(f"Record created: {record_id}")

# Step 2: Upload Image2
with open('image2.jpg', 'rb') as img2:
    files = {
        'metadata': (None, json.dumps({"record_id": record_id}), 'application/json'),
        'photo_with_ruler_image2': ('image2.jpg', img2, 'image/jpeg')
    }
    response = requests.post(f"{API_URL}/api/v1/records/upload-image2",
                            headers=headers, files=files)
    print(f"Upload complete: {response.json()}")

# Step 3: Check status
response = requests.get(f"{API_URL}/api/v1/records/status/{record_id}",
                       headers=headers)
print(f"Status: {response.json()}")
```

## Mobile App Integration Guide

### Offline-First Workflow

1. **Data Collection (Offline)**
   - Collect nutritional measurements
   - Capture Image1 (without ruler)
   - Capture Image2 (with ruler)
   - Store locally with timestamp

2. **Sync When Online**
   - Check internet connectivity
   - Upload Image1 with metadata → Get `record_id`
   - Check response status:
     - If `SUCCESS_WITH_WARNING`: Log warning, show notification to user
     - If `SUCCESS`: Continue normally
   - Upload Image2 with `record_id`
   - Verify status is `COMPLETE`
   - Mark as synced locally

3. **Error Handling**
   - Network timeout: Retry with exponential backoff
   - Validation error: Show error to user, fix data
   - Already uploaded: Skip and mark as synced
   - Duplicate warning: Log for review, continue sync

### Recommended Libraries

**Android (Kotlin):**
- Retrofit for HTTP requests
- Room for local database
- WorkManager for background sync

**iOS (Swift):**
- Alamofire for HTTP requests
- Core Data for local storage
- Background Tasks for sync

**React Native:**
- Axios for HTTP requests
- AsyncStorage or SQLite for local storage
- NetInfo for connectivity detection

## Database Schema

```sql
CREATE TABLE nutrition_records (
    record_id VARCHAR(36) PRIMARY KEY,
    metadata_fingerprint VARCHAR(64) NOT NULL,
    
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
    
    -- Image paths
    image1_path VARCHAR(500) NOT NULL,
    image2_path VARCHAR(500) NULL,
    
    -- Timestamps
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    -- Indexes
    INDEX idx_metadata_fingerprint (metadata_fingerprint),
    INDEX idx_upload_status (upload_status)
);
```

## Configuration

### Environment Variables

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `MYSQL_HOST` | MySQL server host:port | localhost:3306 | Yes |
| `MYSQL_USER` | Database username | - | Yes |
| `MYSQL_PASSWORD` | Database password | - | Yes |
| `MYSQL_DATABASE` | Database name | - | Yes |
| `SECRET_KEY` | Flask secret key | - | Yes |
| `API_KEY` | API authentication key | - | Yes |
| `FLASK_DEBUG` | Debug mode | False | No |
| `PORT` | Server port | 5000 | No |
| `UPLOAD_FOLDER` | Image storage folder | uploads | No |

### Security Best Practices

1. **Generate Strong Keys**
```python
import secrets
print(secrets.token_urlsafe(32))  # For SECRET_KEY
print(secrets.token_urlsafe(24))  # For API_KEY
```

2. **Use HTTPS in Production**
   - Deploy behind nginx/Apache with SSL
   - Use Let's Encrypt for free SSL certificates

3. **Database Security**
   - Use strong passwords
   - Limit database user privileges
   - Enable MySQL SSL connections

4. **File System**
   - Set proper folder permissions (755 for folders, 644 for files)
   - Regular backups of uploads folder

## Database Migration

If you're upgrading from a version without duplicate detection, run the migration:

**Option 1: SQL Script**
```bash
mysql -u poshan_user -p poshan_drishti_db < add_metadata_fingerprint_column.sql
```

**Option 2: Python Script**
```bash
python migrate_database.py
```

## Deployment

### Production Checklist

- [ ] Set `FLASK_DEBUG=False`
- [ ] Use strong `SECRET_KEY` and `API_KEY`
- [ ] Configure MySQL with SSL
- [ ] Set up HTTPS with SSL certificate
- [ ] Configure firewall rules
- [ ] Set up automated backups
- [ ] Configure logging and monitoring
- [ ] Use production WSGI server (Gunicorn/uWSGI)
- [ ] Set up reverse proxy (nginx/Apache)
- [ ] Configure rate limiting
- [ ] Set up error tracking (Sentry)

### Docker Deployment

See `Dockerfile` for containerized deployment.

```bash
docker build -t poshan-drishti-api .
docker run -p 5000:5000 --env-file .env poshan-drishti-api
```

## Troubleshooting

### Common Issues

**1. Database Connection Error**
```
Solution: Check MySQL is running, credentials are correct, and database exists
```

**2. Image Upload Fails**
```
Solution: Check upload folder permissions, disk space, and image size < 16MB
```

**3. API Key Invalid**
```
Solution: Verify header name is 'poshan-drishti-API-Key' and value matches .env
```

**4. Record Not Found**
```
Solution: Verify record_id is correct (6 characters) and record exists
```

**5. Duplicate Warning Not Showing**
```
Solution: Check metadata_fingerprint column exists in database. Run migration if needed.
```

**6. Column 'metadata_fingerprint' doesn't exist**
```
Solution: Run database migration:
mysql -u poshan_user -p poshan_drishti_db < add_metadata_fingerprint_column.sql
OR
python migrate_database.py
```

## Testing

### Run Test Suite
```bash
python test_nutrition_api.py
```

### Test Duplicate Detection
```bash
python test_duplicate_warning.py
```

### Test Coverage
- Health check
- Create record with Image1
- Create multiple records (duplicate detection)
- Upload Image2
- Duplicate Image2 upload prevention
- Get record status
- Invalid record ID handling
- Metadata validation
- Image validation
- Bulk download
- Delete record

## Performance Considerations

- **Database Indexing**: Indexes on `upload_status` and `metadata_fingerprint` for fast queries
- **File Storage**: Images stored on file system, not in database
- **Connection Pooling**: SQLAlchemy manages database connections
- **Image Validation**: PIL validates images efficiently
- **Transaction Management**: Proper rollback on errors
- **Hash Performance**: SHA-256 hashing is fast for metadata-only hashing

## Logging

Application logs include:
- Record creation events
- Duplicate detection warnings
- Image upload events
- Validation errors
- Storage errors
- Database errors

Logs are written to `app.log` and console.

## API Endpoints Summary

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/health` | Health check | No |
| POST | `/api/v1/records/create` | Create record with Image1 | Yes |
| POST | `/api/v1/records/upload-image2` | Upload Image2 to record | Yes |
| GET | `/api/v1/records/status/{record_id}` | Get record upload status | Yes |
| GET | `/api/v1/records/download/all` | Download all records as ZIP | Yes |
| DELETE | `/api/v1/records/delete/{record_id}` | Delete nutrition record | Yes |

## Support & Documentation

- **Setup Guide**: `SETUP_GUIDE.md`
- **API Guide**: `NUTRITION_API_GUIDE.md`
- **API Key Setup**: `API_KEY_SETUP.md`
- **Test Script**: `test_nutrition_api.py`
- **Duplicate Test**: `test_duplicate_warning.py`
- **Migration Script**: `migrate_database.py`

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

Copyright 2026 Poshan Drishti Contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

## Version

Current Version: 2.1.0

## Contributors

[Ramanuj]

## Contact

For questions or support, please contact: [rmnjsaket4664@gmail.com]
