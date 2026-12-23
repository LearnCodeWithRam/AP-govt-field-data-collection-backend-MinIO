# AP Govt Field Data Collection Backend (Poshan Drishti API)

## Overview

Poshan Drishti is a Flask-based REST API for managing child nutrition records with S3-compatible object storage integration (self-hosted **MinIO + MySQL** on Docker/Hostinger VPS, or **AWS S3**). Designed for offline-first mobile applications, it supports collecting nutritional data along with two images per child (without ruler and with ruler) for height estimation and malnutrition detection.

> **Production Hostinger VPS Deployment (MySQL + MinIO + Shared NGINX):**  
> See the full step-by-step guide in [docs/HOSTINGER_VPS_DEPLOYMENT.md](docs/HOSTINGER_VPS_DEPLOYMENT.md).

## Key Features

### Core Functionality
- **Single Request Multi-Image Upload**: Unified endpoint for uploading metadata and **1–5 images** in one API call (`photo_without_ruler_image1..3`, `photo_with_ruler_image1..3`, configurable via `MAX_IMAGES_PER_RECORD`)
- **Sync Endpoint**: Dedicated `/sync-complete` endpoint for mobile offline sync with `is_synced` flag
- **AWS S3 Storage**: Cloud-based image storage with automatic IAM role support for EC2
- **Intelligent Duplicate Detection**: Hash-based detection with `is_duplicate` flag and duplicate tracking
- **Comprehensive Validation**: Validates nutritional metadata, image format, size, and content
- **Status Tracking**: Track upload status (WAITING_IMAGE_2, COMPLETE) for each record
- **Bulk Download**: Download all nutrition records with metadata in CSV/JSON format along with images from S3 in a single ZIP file
- **Record Management**: Create, retrieve, and delete nutrition records with automatic S3 cleanup

### Data Collection
- **Nutritional Metadata**: Timestamp, age, gender, height, weight, MUAC, oedema status, nutrition status
- **Cloud Image Storage**: Stores two images per child in AWS S3 with organized folder structure
- **Unique Record IDs**: 6-character UUID-based identifiers for each nutrition record
- **Timestamps**: Automatic creation and update timestamps for audit trails
- **Duplicate Tracking**: Records store `is_duplicate` flag and `duplicate_of_ids` for data quality monitoring

### Security & Validation
- **API Key Authentication**: All endpoints protected with `ap-govt-data-collection-API-Key` header (env var: `AP_GOVT_DATA_COLLECTION_API_KEY`)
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
- **Detailed Information**: Shows which existing records have similar data via `duplicate_record_ids`
- **Database Tracking**: Stores `is_duplicate` boolean and `duplicate_of_ids` in database for reporting
- **Performance Optimized**: Only hashes metadata, not images

### Cloud Infrastructure
- **MySQL Backend**: Robust relational database with SQLAlchemy ORM
- **AWS S3 Storage**: Scalable cloud storage for images with automatic IAM role support
- **IAM Role Support**: Automatic credential detection for EC2 instances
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
# Database Configuration
DB_HOST=localhost
DB_USER=poshan_user
DB_PASS=your_secure_password
DB_NAME=poshan_drishti_db

# API Configuration
POSHAN_DRISHTI_API_KEY=your-api-key-here
FLASK_DEBUG=False
PORT=5000

# AWS S3 Configuration
AWS_REGION=ap-south-1
S3_BUCKET=your-bucket-name

# AWS Credentials (Optional - use IAM role on EC2)
AWS_ACCESS_KEY_ID=your-access-key-id
AWS_SECRET_ACCESS_KEY=your-secret-access-key
```

**Note**: On EC2 instances with IAM roles, you can omit `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.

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
All endpoints (except `/health` and `/`) require the `poshan-drishti-API-Key` header.

### 1. Health Check
```bash
GET /health
GET /
```

**Response:**
```json
{
  "status": "healthy",
  "database": "connected",
  "timestamp": "2026-02-19T10:30:00Z"
}
```

### 2. Create Complete Nutrition Record (Recommended)

Upload nutritional data and both images in a single API call.

```bash
POST /api/v1/records/create-complete
```

**Headers:**
- `poshan-drishti-API-Key`: Your API key

**Form Data:**
- `metadata` (JSON string): Nutritional data
- `photo_without_ruler_image1` (file): Image without ruler
- `photo_with_ruler_image2` (file): Image with ruler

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
curl -X POST http://localhost:5000/api/v1/records/create-complete \
  -H "poshan-drishti-API-Key: your-api-key" \
  -F 'metadata={"timestamp":"2026-02-17T14:32:10Z","age_month":26,"gender":"Male","height_cm":86.4,"weight_kg":10.2,"muac_mm":113,"oedema_checked_binary":false,"nutrition_status":"SAM"}' \
  -F "photo_without_ruler_image1=@image1.jpg" \
  -F "photo_with_ruler_image2=@image2.jpg"
```

**Success Response (201) - Unique Data:**
```json
{
  "status": "SUCCESS",
  "status_code": "201",
  "record_id": "8fd3a2",
  "upload_status": "COMPLETE",
  "image1_uploaded": true,
  "image2_uploaded": true,
  "is_duplicate": false
}
```

**Success Response (201) - Duplicate Data Detected:**
```json
{
  "status": "SUCCESS_WITH_WARNING",
  "status_code": "201",
  "record_id": "9ae4b1",
  "upload_status": "COMPLETE",
  "image1_uploaded": true,
  "image2_uploaded": true,
  "is_duplicate": true,
  "message": "Record created successfully, but similar data already exists in records: 8fd3a2",
  "duplicate_record_ids": ["8fd3a2"]
}
```

**Benefits:**
- ✅ Single API call for complete record creation
- ✅ Atomic operation - both images stored together in S3
- ✅ Reduced network round trips
- ✅ Simpler client code
- ✅ Same validation and duplicate detection

### 3. Sync Complete Nutrition Record (Mobile Offline Sync)

Dedicated endpoint for mobile apps with offline sync support. Returns `is_synced` flag.

```bash
POST /api/v1/records/sync-complete
```

**Headers:**
- `poshan-drishti-API-Key`: Your API key

**Form Data:**
- Same as `/create-complete` endpoint

**Success Response (201):**
```json
{
  "status": "SUCCESS",
  "status_code": "201",
  "record_id": "8fd3a2",
  "upload_status": "COMPLETE",
  "image1_uploaded": true,
  "image2_uploaded": true,
  "is_duplicate": false,
  "is_synced": true
}
```

**Error Response (400):**
```json
{
  "error": "VALIDATION_ERROR",
  "status_code": "400",
  "message": "Invalid metadata fields",
  "is_synced": false
}
```

**Key Differences from `/create-complete`:**
- ✅ Returns `is_synced: true` on success
- ✅ Returns `is_synced: false` on any error
- ✅ Designed specifically for mobile offline sync workflows
- ✅ 5-minute timeout support (configure in Gunicorn/nginx)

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

Download all records with metadata and images from S3 in a single ZIP file.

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
all_nutrition_records_20260309_143045.zip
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
record_id,timestamp,age_month,gender,height_cm,weight_kg,muac_mm,oedema_checked_binary,nutrition_status,upload_status,image1_uploaded,image2_uploaded,is_duplicate,duplicate_of_ids,created_at,updated_at
8fd3a2,2026-02-17T14:32:10Z,26,Male,86.4,10.2,113,False,SAM,COMPLETE,True,True,False,,2026-02-17 14:35:20,2026-02-17 14:40:15
```

**Note**: Images are downloaded from S3 in real-time during ZIP creation.

### 6. Delete Nutrition Record

Delete a nutrition record and its associated images from database and S3.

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

## Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `status` | string | SUCCESS or SUCCESS_WITH_WARNING |
| `status_code` | string | HTTP status code as string |
| `record_id` | string | 6-character unique identifier |
| `upload_status` | string | WAITING_IMAGE_2 or COMPLETE |
| `image1_uploaded` | boolean | Whether image1 is uploaded |
| `image2_uploaded` | boolean | Whether image2 is uploaded |
| `is_duplicate` | boolean | Whether duplicate data detected |
| `is_synced` | boolean | Sync status (sync-complete endpoint only) |
| `duplicate_record_ids` | array | List of existing record IDs with same data |
| `message` | string | Detailed message about duplicate detection |

## Error Responses

### Validation Error (400)
```json
{
  "error": "VALIDATION_ERROR",
  "status_code": "400",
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
  "status_code": "500",
  "message": "Failed to store image1: S3 upload failed"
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
- **Storage**: AWS S3 with organized folder structure
- **S3 Key Format**: 
  - Image1: `nutrition_records/{record_id}/image1.jpg`
  - Image2: `nutrition_records/{record_id}/image2.jpg`
- **Download Naming**: 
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

### Single Request Upload (Recommended)

```python
import requests
import json

API_URL = "http://localhost:5000"
API_KEY = "your-api-key"
headers = {"poshan-drishti-API-Key": API_KEY}

# Create complete record with both images in one call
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

with open('image1.jpg', 'rb') as img1, open('image2.jpg', 'rb') as img2:
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_without_ruler_image1': ('image1.jpg', img1, 'image/jpeg'),
        'photo_with_ruler_image2': ('image2.jpg', img2, 'image/jpeg')
    }
    
    # Use sync-complete endpoint for mobile apps
    response = requests.post(f"{API_URL}/api/v1/records/sync-complete",
                            headers=headers, files=files)
    result = response.json()
    
    # Check sync status
    if result.get('is_synced'):
        print(f"✅ Record synced: {result['record_id']}")
        
        # Check for duplicate
        if result.get('is_duplicate'):
            print(f"⚠ Duplicate data detected")
            print(f"Similar records: {result.get('duplicate_record_ids')}")
    else:
        print(f"❌ Sync failed: {result.get('message')}")
```

### Single Request Upload (New Method - Recommended)

```python
import requests
import json

API_URL = "http://localhost:5000"
API_KEY = "your-api-key"
headers = {"poshan-drishti-API-Key": API_KEY}

# Create complete record with both images in one call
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

with open('image1.jpg', 'rb') as img1, open('image2.jpg', 'rb') as img2:
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_without_ruler_image1': ('image1.jpg', img1, 'image/jpeg'),
        'photo_with_ruler_image2': ('image2.jpg', img2, 'image/jpeg')
    }
    response = requests.post(f"{API_URL}/api/v1/records/create-complete",
                            headers=headers, files=files)
    result = response.json()
    
    # Check for duplicate warning
    if result.get('status') == 'SUCCESS_WITH_WARNING':
        print(f"⚠ Warning: {result.get('message')}")
        print(f"Duplicate records: {result.get('duplicate_record_ids')}")
    
    record_id = result['record_id']
    print(f"✅ Complete record created: {record_id}")
    print(f"Upload status: {result['upload_status']}")  # Will be 'COMPLETE'
```

## Mobile App Integration Guide

### Offline-First Workflow

**Option 1: Single Request Upload (Recommended for Better Reliability)**

1. **Data Collection (Offline)**
   - Collect nutritional measurements
   - Capture Image1 (without ruler)
   - Capture Image2 (with ruler)
   - Store locally with timestamp

2. **Sync When Online**
   - Check internet connectivity
   - Upload both images with metadata in one request to `/sync-complete` → Get `record_id`
   - Check response:
     - If `is_synced: true` and `is_duplicate: true`: Log warning, show notification to user
     - If `is_synced: true` and `is_duplicate: false`: Continue normally
     - If `is_synced: false`: Retry with exponential backoff
   - Verify status is `COMPLETE` (will always be COMPLETE for this endpoint)
   - Mark as synced locally

**Benefits of Single Request Upload:**
- ✅ Fewer network requests (1 instead of 2)
- ✅ Atomic operation - no partial uploads
- ✅ Simpler error handling
- ✅ Faster sync process
- ✅ No need to track intermediate states
- ✅ Clear `is_synced` flag for mobile apps

3. **Error Handling**
   - Network timeout: Retry with exponential backoff
   - Validation error: Show error to user, fix data
   - Duplicate warning (`is_duplicate: true`): Log for review, continue sync
   - Storage error: Retry or alert user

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
    
    -- S3 Image URLs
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
| `DB_HOST` | MySQL server host | localhost | Yes |
| `DB_USER` | Database username | - | Yes |
| `DB_PASS` | Database password | - | Yes |
| `DB_NAME` | Database name | - | Yes |
| `POSHAN_DRISHTI_API_KEY` | API authentication key | - | Yes |
| `AWS_REGION` | AWS region for S3 | ap-south-1 | Yes |
| `S3_BUCKET` | S3 bucket name | - | Yes |
| `AWS_ACCESS_KEY_ID` | AWS access key (optional on EC2) | - | No |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key (optional on EC2) | - | No |
| `FLASK_DEBUG` | Debug mode | False | No |
| `PORT` | Server port | 5000 | No |

### Security Best Practices

1. **Generate Strong Keys**
```python
import secrets
print(secrets.token_urlsafe(32))  # For API_KEY
```

2. **Use HTTPS in Production**
   - Deploy behind nginx/Apache with SSL
   - Use Let's Encrypt for free SSL certificates

3. **Database Security**
   - Use strong passwords
   - Limit database user privileges
   - Enable MySQL SSL connections

4. **AWS S3 Security**
   - Use IAM roles on EC2 (recommended)
   - Restrict S3 bucket access with bucket policies
   - Enable S3 encryption at rest
   - Use VPC endpoints for private S3 access

5. **API Security**
   - Rotate API keys regularly
   - Use environment variables, never hardcode
   - Implement rate limiting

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
- [ ] Use strong `POSHAN_DRISHTI_API_KEY`
- [ ] Configure MySQL with SSL
- [ ] Set up HTTPS with SSL certificate
- [ ] Configure AWS S3 bucket with proper permissions
- [ ] Set up IAM role for EC2 (recommended) or use AWS credentials
- [ ] Configure S3 bucket encryption
- [ ] Configure firewall rules
- [ ] Set up automated database backups
- [ ] Set up S3 lifecycle policies for cost optimization
- [ ] Configure logging and monitoring
- [ ] Use production WSGI server (Gunicorn/uWSGI)
- [ ] Set up reverse proxy (nginx/Apache)
- [ ] Configure rate limiting
- [ ] Set up error tracking (Sentry)
- [ ] Configure request timeout (5 minutes for sync endpoint)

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
Solution: Check S3 bucket permissions, IAM role/credentials, and image size < 16MB
```

**3. API Key Invalid**
```
Solution: Verify header name is 'poshan-drishti-API-Key' and value matches POSHAN_DRISHTI_API_KEY in .env
```

**4. Record Not Found**
```
Solution: Verify record_id is correct (6 characters) and record exists
```

**5. Duplicate Warning Not Showing**
```
Solution: Check metadata_fingerprint, is_duplicate, and duplicate_of_ids columns exist in database. Run migration if needed.
```

**6. S3 Access Denied**
```
Solution: 
- On EC2: Verify IAM role has s3:PutObject, s3:GetObject, s3:DeleteObject permissions
- Local: Check AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY in .env
- Verify S3_BUCKET name is correct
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
- **Cloud Storage**: Images stored in AWS S3, not in database
- **Connection Pooling**: SQLAlchemy manages database connections
- **Image Validation**: PIL validates images efficiently
- **Transaction Management**: Proper rollback on errors
- **Hash Performance**: SHA-256 hashing is fast for metadata-only hashing
- **S3 Optimization**: Direct S3 uploads with streaming for large files
- **IAM Role**: Automatic credential refresh on EC2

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
| GET | `/` | Health check (home) | No |
| POST | `/api/v1/records/create-complete` | Create complete record with both images | Yes |
| POST | `/api/v1/records/sync-complete` | Create complete record (mobile sync) | Yes |
| GET | `/api/v1/records/status/{record_id}` | Get record upload status | Yes |
| GET | `/api/v1/records/download/all` | Download all records as ZIP from S3 | Yes |
| DELETE | `/api/v1/records/delete/{record_id}` | Delete nutrition record and S3 images | Yes |

## Hostinger VPS Production Deployment (Docker + MySQL + MinIO)

The backend runs alongside an existing `pediamorph-ai.tech` (`poshan_nginx`) stack on a single Hostinger KVM 4 VPS using isolated containers, persistent host bind mounts (`/srv/ap-govt-data-collection/data/{mysql,minio}`), `pgsty/minio` + `pgsty/mc`, and zero-downtime NGINX subpath routing under `/ap-govt-data-collection/`.

### Quick Start Commands on VPS

```bash
# 1. Check headroom & existing NGINX Docker network name
free -h && df -h / && docker stats --no-stream
docker inspect poshan_nginx --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}'

# 2. Clone into isolated directory
sudo mkdir -p /opt/ap-govt-data-collection
cd /opt/ap-govt-data-collection
git clone https://github.com/LearnCodeWithRam/AP-govt-field-data-collection-backend-MinIO.git
cd AP-govt-field-data-collection-backend-MinIO

# 3. Create persistent storage folders (outside repo) & mark scripts executable
sudo mkdir -p /srv/ap-govt-data-collection/data/mysql /srv/ap-govt-data-collection/data/minio
chmod +x deploy/minio/init.sh deploy/backup/backup.sh

# 4. Generate 5 secrets, create .env (from .env.example), and lock permissions
for i in 1 2 3 4 5; do echo "SECRET_$i=$(python3 -c 'import secrets; print(secrets.token_hex(24))')"; done
cp .env.example .env && nano .env
chmod 600 .env

# 5. Build, launch & smoke test
docker compose up -d --build
docker compose ps
curl -i http://127.0.0.1:5000/health

# 6. Backup existing nginx.conf, verify diff, test syntax & gracefully reload (zero downtime)
NGINX_CONF=$(docker inspect poshan_nginx --format '{{range .Mounts}}{{if eq .Destination "/etc/nginx/nginx.conf"}}{{.Source}}{{end}}{{end}}')
cp "$NGINX_CONF" "${NGINX_CONF}.bak_$(date +%Y%m%d_%H%M%S)"
diff -u "$NGINX_CONF" deploy/nginx/nginx.conf
cp deploy/nginx/nginx.conf "$NGINX_CONF"
docker exec poshan_nginx nginx -t
docker exec poshan_nginx nginx -s reload

# 7. Verify both apps over HTTPS
curl -i https://pediamorph-ai.tech/health
curl -i https://pediamorph-ai.tech/ap-govt-data-collection/health

# 8. Schedule nightly backup cron
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/ap-govt-data-collection/AP-govt-field-data-collection-backend-MinIO/deploy/backup/backup.sh >> /var/log/ap-govt-backup.log 2>&1") | crontab -
```

For full details (production `.env` template, local Windows Docker testing, dynamic disk vs. RAM limits, rollback, MinIO SSH tunnel, backups, and security checklist), see **[docs/HOSTINGER_VPS_DEPLOYMENT.md](docs/HOSTINGER_VPS_DEPLOYMENT.md)**.

## Support & Documentation

- **Hostinger VPS Deployment Guide**: [docs/HOSTINGER_VPS_DEPLOYMENT.md](docs/HOSTINGER_VPS_DEPLOYMENT.md)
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

Current Version: 3.2.0

### Changelog

**v3.2.0** (2026-12-23)
- Added multi-image upload support (**1–5 images per request**, configurable via `MAX_IMAGES_PER_RECORD`) following the `singora_app` field convention (`photo_without_ruler_image1..3`, `photo_with_ruler_image1..3`)
- Added `serial_number`, `image_count`, and `image_paths` (JSON map) to `nutrition_records`, plus idempotent migration script `add_multi_image_columns.sql`
- Accepted `oedema_checked_binary` as bool, `0`/`1` int, or `"0"`/`"1"`/`"true"`/`"false"` string and optional `serial_number` in metadata
- Added Singora-compatible route aliases: `GET /api/v1/records/<record_id>/status` and `DELETE /api/v1/records/<record_id>`
- Updated `download/all` and `delete` to handle all images per record, and added orphan-object cleanup on failed uploads
- Raised default `MAX_CONTENT_LENGTH_MB` and NGINX `client_max_body_size` from `35M` to `85M` (covers 5 × 16 MB + overhead)

**v3.1.0** (2026-12-23)
- Migrated backend to self-hosted **MySQL 8.0 + MinIO** S3-compatible storage on Hostinger KVM 4 VPS
- Updated `boto3` client in `app.py` to support `S3_ENDPOINT_URL`, `s3v4`, `path` addressing, and portable relative object keys
- Added `ProxyFix`, configurable `DB_PORT`, `SQLALCHEMY_ENGINE_OPTIONS` (`pool_pre_ping`/`pool_recycle`), `MAX_IMAGE_SIZE_MB`/`MAX_CONTENT_LENGTH_MB`, optional stdout-only logging (`LOG_TO_FILE`), and storage check in `/health`
- Added `boto3` to `requirements.txt` and removed duplicate `pymysql`
- Renamed services, routes, data dirs, API key env var (`AP_GOVT_DATA_COLLECTION_API_KEY`), and header (`ap-govt-data-collection-API-Key`) to `ap-govt-data-collection`
- Switched to `pgsty/minio:latest` and `pgsty/mc:latest` (official `minio/*` images removed from Docker Hub)
- Added persistent host bind mounts (`/srv/ap-govt-data-collection/data/{mysql,minio}`), `Dockerfile`, `docker-compose.yml`, `deploy/minio/init.sh`, `deploy/nginx/nginx.conf`, `deploy/backup/backup.sh`, and [docs/HOSTINGER_VPS_DEPLOYMENT.md](docs/HOSTINGER_VPS_DEPLOYMENT.md)

**v3.0.0** (2026-03-09)
- Migrated to AWS S3 cloud storage for images
- Added IAM role support for EC2 deployments
- Added `/api/v1/records/sync-complete` endpoint with `is_synced` flag
- Enhanced duplicate detection with `is_duplicate` and `duplicate_of_ids` database fields
- Improved error responses with `status_code` field
- Updated download endpoint to fetch images from S3
- Updated delete endpoint to remove images from S3
- Removed two-phase upload endpoints (create + upload-image2)
- Simplified to single-request upload workflow

**v2.2.0** (2026-03-04)
- Added `/api/v1/records/create-complete` endpoint for single-request complete record creation
- Improved mobile app integration with atomic upload option
- Enhanced documentation with new endpoint examples

**v2.1.0**
- Added duplicate detection system with hash-based fingerprinting
- Added bulk download functionality
- Enhanced validation and error handling

## Contributors

[Ramanuj]

## Contact

For questions or support, please contact: [rmnjsaket4664@gmail.com]
