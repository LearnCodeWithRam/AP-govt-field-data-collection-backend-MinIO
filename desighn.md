# Poshan Drishti - System Design Document

## 1. System Overview

### 1.1 Purpose
Poshan Drishti is a cloud-based nutrition record management system designed to support offline-first mobile applications for child malnutrition screening. The system provides RESTful APIs for uploading nutritional data with images, detecting duplicates, and managing records with AWS S3 cloud storage.

### 1.2 Architecture Style
- **Pattern**: Service-Oriented Architecture (SOA)
- **API Style**: RESTful
- **Storage**: Hybrid (MySQL for metadata, AWS S3 for images)
- **Deployment**: Cloud-native with EC2 and S3

### 1.3 Key Design Principles
- Separation of concerns (validation, storage, business logic)
- Stateless API design
- Idempotent operations where possible
- Fail-fast validation
- Graceful error handling
- Cloud-first storage strategy

## 2. System Architecture

### 2.1 High-Level Architecture

```
┌─────────────────┐
│  Mobile Apps    │
│  (Offline-First)│
└────────┬────────┘
         │ HTTPS/REST
         ▼
┌─────────────────────────────────────┐
│     Flask Application (EC2)         │
│  ┌───────────────────────────────┐  │
│  │   API Layer (Routes)          │  │
│  └───────────┬───────────────────┘  │
│              ▼                       │
│  ┌───────────────────────────────┐  │
│  │   Service Layer               │  │
│  │  - ValidationService          │  │
│  │  - IdempotencyService         │  │
│  │  - StorageService (S3)        │  │
│  │  - RecordService              │  │
│  └───────────┬───────────────────┘  │
│              ▼                       │
│  ┌───────────────────────────────┐  │
│  │   Data Layer                  │  │
│  │  - SQLAlchemy ORM             │  │
│  │  - Database Models            │  │
│  └───────────┬───────────────────┘  │
└──────────────┼───────────────────────┘
               │
       ┌───────┴────────┐
       ▼                ▼
┌─────────────┐  ┌─────────────┐
│   MySQL     │  │   AWS S3    │
│   (RDS)     │  │   Bucket    │
│  Metadata   │  │   Images    │
└─────────────┘  └─────────────┘
```

### 2.2 Component Diagram

```
┌──────────────────────────────────────────────────────────┐
│                    Flask Application                      │
├──────────────────────────────────────────────────────────┤
│                                                           │
│  ┌────────────────────────────────────────────────────┐  │
│  │              API Routes Layer                      │  │
│  │  - /health, /                                      │  │
│  │  - /api/v1/records/create-complete                 │  │
│  │  - /api/v1/records/sync-complete                   │  │
│  │  - /api/v1/records/status/{id}                     │  │
│  │  - /api/v1/records/download/all                    │  │
│  │  - /api/v1/records/delete/{id}                     │  │
│  └────────────────────────────────────────────────────┘  │
│                          │                                │
│  ┌────────────────────────────────────────────────────┐  │
│  │           Authentication Middleware                │  │
│  │  - require_api_key decorator                       │  │
│  │  - Header validation                               │  │
│  └────────────────────────────────────────────────────┘  │
│                          │                                │
│  ┌────────────────────────────────────────────────────┐  │
│  │              Service Layer                         │  │
│  │                                                     │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  ValidationService                           │  │  │
│  │  │  - validate_metadata()                       │  │  │
│  │  │  - validate_image()                          │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  │                                                     │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  IdempotencyService                          │  │  │
│  │  │  - compute_metadata_fingerprint()            │  │  │
│  │  │  - find_duplicate_records()                  │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  │                                                     │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  StorageService                              │  │  │
│  │  │  - upload_to_s3()                            │  │  │
│  │  │  - store_image1()                            │  │  │
│  │  │  - store_image2()                            │  │  │
│  │  │  - delete_from_s3()                          │  │  │
│  │  │  - extract_key_from_url()                    │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  │                                                     │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  RecordService                               │  │  │
│  │  │  - create_complete_record()                  │  │  │
│  │  │  - get_record_status()                       │  │  │
│  │  │  - delete_record()                           │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────┘  │
│                          │                                │
│  ┌────────────────────────────────────────────────────┐  │
│  │              Data Access Layer                     │  │
│  │  - SQLAlchemy ORM                                  │  │
│  │  - NutritionRecord Model                           │  │
│  │  - Database Session Management                     │  │
│  └────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────┘
```

## 3. Data Design

### 3.1 Database Schema

```sql
CREATE TABLE nutrition_records (
    -- Primary Key
    record_id VARCHAR(36) PRIMARY KEY,
    
    -- Duplicate Detection
    metadata_fingerprint VARCHAR(64) NOT NULL,
    is_duplicate BOOLEAN NOT NULL DEFAULT FALSE,
    duplicate_of_ids TEXT NULL,
    
    -- Nutritional Metadata
    timestamp VARCHAR(50) NOT NULL,
    age_month INT NOT NULL,
    gender VARCHAR(10) NOT NULL,
    height_cm FLOAT NOT NULL,
    weight_kg FLOAT NOT NULL,
    muac_mm INT NOT NULL,
    oedema_checked_binary BOOLEAN NOT NULL,
    nutrition_status VARCHAR(50) NOT NULL,
    
    -- Upload Status
    upload_status VARCHAR(20) NOT NULL DEFAULT 'WAITING_IMAGE_2',
    image1_uploaded BOOLEAN NOT NULL DEFAULT TRUE,
    image2_uploaded BOOLEAN NOT NULL DEFAULT FALSE,
    
    -- S3 Image URLs
    image1_path VARCHAR(500) NOT NULL,
    image2_path VARCHAR(500) NULL,
    
    -- Audit Timestamps
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    -- Performance Indexes
    INDEX idx_metadata_fingerprint (metadata_fingerprint),
    INDEX idx_upload_status (upload_status)
);
```

### 3.2 Data Model

```
NutritionRecord
├── Identifiers
│   ├── record_id (PK, 6-char UUID)
│   └── metadata_fingerprint (SHA-256 hash)
├── Duplicate Tracking
│   ├── is_duplicate (boolean)
│   └── duplicate_of_ids (comma-separated)
├── Nutritional Data
│   ├── timestamp (ISO 8601)
│   ├── age_month (integer)
│   ├── gender (Male/Female)
│   ├── height_cm (float)
│   ├── weight_kg (float)
│   ├── muac_mm (integer)
│   ├── oedema_checked_binary (boolean)
│   └── nutrition_status (string)
├── Upload State
│   ├── upload_status (WAITING_IMAGE_2/COMPLETE)
│   ├── image1_uploaded (boolean)
│   └── image2_uploaded (boolean)
├── Storage References
│   ├── image1_path (S3 URL)
│   └── image2_path (S3 URL)
└── Audit Trail
    ├── created_at (datetime)
    └── updated_at (datetime)
```

### 3.3 S3 Storage Structure

```
s3://bucket-name/
└── nutrition_records/
    ├── {record_id_1}/
    │   ├── image1.jpg  (without ruler)
    │   └── image2.jpg  (with ruler)
    ├── {record_id_2}/
    │   ├── image1.jpg
    │   └── image2.jpg
    └── ...
```

## 4. API Design

### 4.1 Endpoint Design Patterns

#### Pattern 1: Resource-Based URLs
- `/api/v1/records/` - Base resource path
- `/api/v1/records/{id}` - Specific resource
- `/api/v1/records/download/all` - Collection operation

#### Pattern 2: Action-Based Suffixes
- `/create-complete` - Create with all data
- `/sync-complete` - Sync-specific variant

#### Pattern 3: RESTful Verbs
- POST - Create resources
- GET - Retrieve resources
- DELETE - Remove resources

### 4.2 Request/Response Flow

```
Client Request
    │
    ▼
┌─────────────────────┐
│ API Key Validation  │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Parse Request Data  │
│ - JSON metadata     │
│ - Image files       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Validate Metadata   │
│ - Required fields   │
│ - Data types        │
│ - Value ranges      │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Validate Images     │
│ - Format check      │
│ - Size check        │
│ - Content verify    │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Compute Fingerprint │
│ - SHA-256 hash      │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Check Duplicates    │
│ - Query by hash     │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Generate Record ID  │
│ - 6-char UUID       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Upload to S3        │
│ - Image1            │
│ - Image2            │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Save to Database    │
│ - Transaction       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Build Response      │
│ - Status            │
│ - Record ID         │
│ - Duplicate info    │
└──────────┬──────────┘
           │
           ▼
    JSON Response
```

### 4.3 Error Handling Strategy

```
Error Occurs
    │
    ▼
┌─────────────────────┐
│ Catch Exception     │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Rollback DB         │
│ Transaction         │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Log Error Details   │
│ - Timestamp         │
│ - Context           │
│ - Stack trace       │
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ Build Error Response│
│ - Error code        │
│ - Message           │
│ - Status code       │
└──────────┬──────────┘
           │
           ▼
    JSON Error Response
```

## 5. Service Layer Design

### 5.1 ValidationService

**Purpose**: Centralized input validation

**Methods**:
- `validate_metadata(metadata: dict) -> (bool, dict)`
  - Validates all required fields present
  - Validates data types and ranges
  - Returns success flag and error dictionary

- `validate_image(file_data: bytes) -> (bool, str)`
  - Validates file size
  - Validates image format using PIL
  - Returns success flag and error message

**Design Rationale**:
- Single responsibility: validation only
- Reusable across endpoints
- Detailed error reporting

### 5.2 IdempotencyService

**Purpose**: Duplicate detection and prevention

**Methods**:
- `compute_metadata_fingerprint(metadata: dict) -> str`
  - Concatenates all metadata fields
  - Computes SHA-256 hash
  - Returns 64-character hex string

- `find_duplicate_records(fingerprint: str) -> List[NutritionRecord]`
  - Queries database by fingerprint
  - Returns list of matching records

**Design Rationale**:
- Fast hash-based comparison
- Non-blocking (warns but allows creation)
- Metadata-only hashing (performance)

### 5.3 StorageService

**Purpose**: AWS S3 operations

**Methods**:
- `upload_to_s3(file_bytes: bytes, key: str) -> (bool, str)`
  - Uploads file to S3
  - Returns success flag and URL/error

- `store_image1(record_id: str, image_data: bytes) -> (bool, str)`
  - Wrapper for image1 upload
  - Constructs S3 key

- `store_image2(record_id: str, image_data: bytes) -> (bool, str)`
  - Wrapper for image2 upload
  - Constructs S3 key

- `delete_from_s3(url: str) -> bool`
  - Extracts key from URL
  - Deletes object from S3

- `extract_key_from_url(url: str) -> str`
  - Parses S3 URL to extract key

**Design Rationale**:
- Abstraction over boto3
- Consistent error handling
- Automatic IAM role detection

### 5.4 RecordService

**Purpose**: Business logic orchestration

**Methods**:
- `create_complete_record(metadata, image1_data, image2_data) -> (bool, dict, int)`
  - Orchestrates complete record creation
  - Validates inputs
  - Checks duplicates
  - Stores images
  - Saves to database
  - Returns success, response, status code

- `get_record_status(record_id: str) -> (bool, dict, int)`
  - Retrieves record from database
  - Returns status information

- `delete_record(record_id: str) -> (bool, dict, int)`
  - Deletes from database
  - Deletes from S3
  - Returns deletion summary

**Design Rationale**:
- Orchestrates multiple services
- Implements business rules
- Transaction management

## 6. Security Design

### 6.1 Authentication Flow

```
Client Request
    │
    ▼
┌─────────────────────────┐
│ Extract API Key Header  │
│ "poshan-drishti-API-Key"│
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Compare with Config     │
│ POSHAN_DRISHTI_API_KEY  │
└──────────┬──────────────┘
           │
      ┌────┴────┐
      │         │
   Valid    Invalid
      │         │
      ▼         ▼
  Continue   401 Error
```

### 6.2 AWS Credential Resolution

```
Application Start
    │
    ▼
┌─────────────────────────┐
│ Check Environment Vars  │
│ AWS_ACCESS_KEY_ID?      │
└──────────┬──────────────┘
           │
      ┌────┴────┐
      │         │
   Present   Absent
      │         │
      ▼         ▼
┌─────────┐  ┌──────────┐
│ Use     │  │ Use IAM  │
│ Keys    │  │ Role     │
└─────────┘  └──────────┘
      │         │
      └────┬────┘
           │
           ▼
    Boto3 S3 Client
```

### 6.3 Data Protection Layers

1. **Transport Layer**: HTTPS encryption
2. **Authentication Layer**: API key validation
3. **Authorization Layer**: S3 bucket policies
4. **Storage Layer**: S3 encryption at rest
5. **Database Layer**: MySQL SSL connections

## 7. Duplicate Detection Design

### 7.1 Fingerprint Computation

```python
def compute_metadata_fingerprint(metadata):
    # Concatenate all metadata fields in fixed order
    fingerprint_data = (
        f"{metadata['timestamp']}"
        f"{metadata['age_month']}"
        f"{metadata['gender']}"
        f"{metadata['height_cm']}"
        f"{metadata['weight_kg']}"
        f"{metadata['muac_mm']}"
        f"{metadata['oedema_checked_binary']}"
        f"{metadata['nutrition_status']}"
    )
    # Compute SHA-256 hash
    return hashlib.sha256(fingerprint_data.encode()).hexdigest()
```

### 7.2 Duplicate Detection Flow

```
New Record Request
    │
    ▼
┌─────────────────────────┐
│ Compute Fingerprint     │
│ SHA-256(metadata)       │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Query Database          │
│ WHERE fingerprint = ?   │
└──────────┬──────────────┘
           │
      ┌────┴────┐
      │         │
   Found    Not Found
      │         │
      ▼         ▼
┌─────────┐  ┌──────────┐
│ Set     │  │ Set      │
│ is_dup  │  │ is_dup   │
│ = true  │  │ = false  │
│         │  │          │
│ Store   │  │ Store    │
│ dup_ids │  │ dup_ids  │
│         │  │ = NULL   │
└─────────┘  └──────────┘
      │         │
      └────┬────┘
           │
           ▼
┌─────────────────────────┐
│ Create Record           │
│ (Non-blocking)          │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Return Response         │
│ - SUCCESS_WITH_WARNING  │
│   or SUCCESS            │
│ - duplicate_record_ids  │
└─────────────────────────┘
```

### 7.3 Why Metadata-Only Hashing?

**Advantages**:
- Fast computation (no image processing)
- Low memory footprint
- Detects true data duplicates
- Images may differ (lighting, angle) but data is same

**Trade-offs**:
- Won't detect different data with same images
- Acceptable for use case (data is primary concern)

## 8. Cloud Storage Design

### 8.1 S3 Integration Architecture

```
Application Layer
    │
    ▼
┌─────────────────────────┐
│ StorageService          │
│ - Boto3 S3 Client       │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ IAM Role / Access Keys  │
│ - Auto-detection        │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ AWS S3 Service          │
│ - Bucket: configurable  │
│ - Region: configurable  │
└──────────┬──────────────┘
           │
           ▼
    S3 Bucket Storage
```

### 8.2 S3 Key Design

**Format**: `nutrition_records/{record_id}/image{1|2}.jpg`

**Rationale**:
- Hierarchical organization
- Easy to list by record
- Supports future expansion
- Clear naming convention

### 8.3 S3 URL Format

**Full URL**: `https://{bucket}.s3.{region}.amazonaws.com/{key}`

**Example**: 
`https://poshan-bucket.s3.ap-south-1.amazonaws.com/nutrition_records/abc123/image1.jpg`

## 9. Mobile Sync Design

### 9.1 Offline-First Workflow

```
Mobile App (Offline)
    │
    ▼
┌─────────────────────────┐
│ Collect Data            │
│ - Metadata              │
│ - Image1                │
│ - Image2                │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Store Locally           │
│ - SQLite / Realm        │
│ - Mark as pending       │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Wait for Connectivity   │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Sync to Server          │
│ POST /sync-complete     │
└──────────┬──────────────┘
           │
      ┌────┴────┐
      │         │
  Success   Failure
      │         │
      ▼         ▼
┌─────────┐  ┌──────────┐
│ Mark    │  │ Retry    │
│ Synced  │  │ Later    │
└─────────┘  └──────────┘
```

### 9.2 Sync Endpoint Design

**Endpoint**: `/api/v1/records/sync-complete`

**Key Features**:
- Returns `is_synced: true/false` flag
- 5-minute timeout support
- Same validation as create-complete
- Mobile-friendly error messages

**Response Structure**:
```json
{
  "status": "SUCCESS",
  "status_code": "201",
  "record_id": "abc123",
  "upload_status": "COMPLETE",
  "is_synced": true,
  "is_duplicate": false
}
```

## 10. Performance Optimization

### 10.1 Database Optimization

**Indexes**:
- `idx_metadata_fingerprint`: Fast duplicate lookup
- `idx_upload_status`: Filter by status

**Connection Pooling**:
- SQLAlchemy manages pool
- Reuses connections
- Configurable pool size

**Query Optimization**:
- Use indexes for WHERE clauses
- Limit result sets
- Avoid N+1 queries

### 10.2 S3 Optimization

**Upload Strategy**:
- Direct upload (no local temp files)
- Streaming for large files
- Parallel uploads for multiple images

**Download Strategy**:
- Stream from S3 to ZIP
- No intermediate storage
- Memory-efficient processing

### 10.3 Caching Strategy

**Current**: No caching (data changes frequently)

**Future Considerations**:
- Redis for session data
- CloudFront CDN for image delivery
- Database query result caching

## 11. Error Handling Design

### 11.1 Error Categories

1. **Validation Errors** (400)
   - Missing fields
   - Invalid data types
   - Out of range values

2. **Authentication Errors** (401)
   - Missing API key
   - Invalid API key

3. **Not Found Errors** (404)
   - Record doesn't exist

4. **Storage Errors** (500)
   - S3 upload failure
   - S3 delete failure

5. **Internal Errors** (500)
   - Database errors
   - Unexpected exceptions

### 11.2 Error Response Format

```json
{
  "error": "ERROR_CODE",
  "status_code": "400",
  "message": "Human-readable message",
  "field_errors": {
    "field_name": "Specific error"
  }
}
```

### 11.3 Error Logging Strategy

**Log Levels**:
- INFO: Successful operations
- WARNING: Duplicate detection, missing images
- ERROR: Failed operations, exceptions

**Log Format**:
```
%(asctime)s %(levelname)s %(name)s %(message)s
```

**Log Destinations**:
- File: `app.log`
- Console: stdout/stderr

## 12. Deployment Architecture

### 12.1 Production Deployment

```
Internet
    │
    ▼
┌─────────────────────────┐
│ Route 53 (DNS)          │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Application Load        │
│ Balancer (ALB)          │
│ - SSL Termination       │
│ - Health Checks         │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ EC2 Auto Scaling Group  │
│ - Multiple Instances    │
│ - IAM Role Attached     │
└──────────┬──────────────┘
           │
      ┌────┴────┐
      │         │
      ▼         ▼
┌─────────┐  ┌──────────┐
│ RDS     │  │ S3       │
│ MySQL   │  │ Bucket   │
└─────────┘  └──────────┘
```

### 12.2 Application Stack

```
┌─────────────────────────┐
│ Nginx (Reverse Proxy)   │
│ - SSL/TLS               │
│ - Rate Limiting         │
│ - Static Files          │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Gunicorn (WSGI Server)  │
│ - Multiple Workers      │
│ - Timeout: 300s         │
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ Flask Application       │
│ - Business Logic        │
└─────────────────────────┘
```

### 12.3 Configuration Management

**Environment Variables**:
- Stored in EC2 Parameter Store or Secrets Manager
- Injected at runtime
- Never committed to version control

**Configuration Files**:
- `.env` for local development
- Environment-specific configs for staging/production

## 13. Monitoring & Observability

### 13.1 Health Checks

**Endpoints**:
- `/health` - Database connectivity check
- `/` - Basic health check

**Monitoring**:
- ALB health checks every 30 seconds
- CloudWatch alarms on failures

### 13.2 Metrics

**Application Metrics**:
- Request count
- Response time
- Error rate
- Upload success rate

**Infrastructure Metrics**:
- CPU utilization
- Memory usage
- Network throughput
- Disk I/O

**S3 Metrics**:
- Upload count
- Download count
- Storage size
- Request latency

### 13.3 Logging

**Application Logs**:
- All API requests
- Validation errors
- Duplicate detections
- S3 operations
- Database operations

**Log Aggregation**:
- CloudWatch Logs
- Centralized log storage
- Log retention policies

## 14. Scalability Design

### 14.1 Horizontal Scaling

**Stateless Design**:
- No session state in application
- All state in database or S3
- Can add/remove instances freely

**Load Balancing**:
- ALB distributes traffic
- Health check-based routing
- Sticky sessions not required

### 14.2 Database Scaling

**Read Replicas**:
- For read-heavy workloads
- Eventual consistency acceptable

**Vertical Scaling**:
- Increase RDS instance size
- More CPU, memory, IOPS

**Connection Pooling**:
- Limit connections per instance
- Reuse connections efficiently

### 14.3 Storage Scaling

**S3 Auto-Scaling**:
- Unlimited storage capacity
- Automatic scaling
- Pay for what you use

**Performance**:
- High throughput
- Low latency
- Parallel uploads/downloads

## 15. Future Enhancements

### 15.1 Planned Features

1. **Image Processing**
   - Thumbnail generation
   - Image compression
   - Format conversion

2. **Advanced Analytics**
   - Duplicate statistics
   - Upload trends
   - Data quality reports

3. **Batch Operations**
   - Bulk upload API
   - Batch delete
   - Bulk status check

4. **Webhook Support**
   - Notify on upload complete
   - Notify on duplicate detection

5. **API Versioning**
   - v2 API with breaking changes
   - Backward compatibility

### 15.2 Technical Debt

1. **Testing**
   - Increase unit test coverage
   - Add integration tests
   - Performance testing

2. **Documentation**
   - OpenAPI/Swagger spec
   - Interactive API docs
   - Architecture diagrams

3. **Monitoring**
   - Distributed tracing
   - APM integration
   - Custom dashboards

## 16. Design Decisions & Rationale

### 16.1 Why S3 Instead of Local Storage?

**Advantages**:
- Unlimited scalability
- High durability (99.999999999%)
- No disk management
- Built-in redundancy
- Cost-effective for large files

**Trade-offs**:
- Network latency
- Dependency on AWS
- Requires internet connectivity

### 16.2 Why Single-Request Upload?

**Advantages**:
- Atomic operation
- Simpler client code
- Fewer network round trips
- Better error handling

**Trade-offs**:
- Larger request size
- Longer timeout needed
- More memory usage

### 16.3 Why Non-Blocking Duplicate Detection?

**Advantages**:
- Never blocks data collection
- Preserves all data
- Allows post-processing
- Better user experience

**Trade-offs**:
- Storage of duplicate data
- Requires cleanup process
- More complex reporting

### 16.4 Why MySQL Instead of NoSQL?

**Advantages**:
- ACID transactions
- Relational integrity
- Mature ecosystem
- SQL query capabilities

**Trade-offs**:
- Vertical scaling limits
- Schema rigidity
- Complex sharding

## 17. Security Considerations

### 17.1 Threat Model

**Threats**:
1. Unauthorized API access
2. Data tampering
3. SQL injection
4. S3 bucket exposure
5. Credential leakage

**Mitigations**:
1. API key authentication
2. Input validation
3. Parameterized queries
4. Bucket policies
5. Environment variables

### 17.2 Data Privacy

**PII Handling**:
- No PII in logs
- Secure transmission (HTTPS)
- Access control (IAM)

**Data Retention**:
- Configurable retention policies
- Soft delete option
- Audit trail

## 18. Conclusion

This design document outlines a scalable, secure, and maintainable architecture for the Poshan Drishti nutrition record management system. The system leverages cloud-native technologies (AWS S3, EC2, RDS) with a service-oriented architecture to provide reliable APIs for mobile offline-first applications.

Key design strengths:
- Separation of concerns
- Cloud-first storage strategy
- Non-blocking duplicate detection
- Mobile-friendly sync endpoint
- Comprehensive error handling
- Scalable architecture

The design supports current requirements while providing flexibility for future enhancements.
