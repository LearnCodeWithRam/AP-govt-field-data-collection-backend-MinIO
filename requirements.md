# Poshan Drishti - System Requirements

## Functional Requirements

### 1. Nutrition Record Management

#### FR-1.1: Create Complete Nutrition Record
- System shall accept nutritional metadata and two images in a single API request
- System shall validate all metadata fields before processing
- System shall validate both images for format, size, and content
- System shall generate a unique 6-character record ID
- System shall store images in AWS S3 with organized folder structure
- System shall store metadata in MySQL database
- System shall return record ID and upload status upon success

#### FR-1.2: Mobile Offline Sync Support
- System shall provide dedicated `/sync-complete` endpoint for mobile apps
- System shall return `is_synced` flag indicating sync success/failure
- System shall support 5-minute timeout for large file uploads
- System shall handle network interruptions gracefully

#### FR-1.3: Duplicate Detection
- System shall compute SHA-256 hash of nutritional metadata
- System shall check for existing records with identical metadata
- System shall flag records as duplicates without blocking creation
- System shall store `is_duplicate` boolean in database
- System shall store comma-separated list of duplicate record IDs
- System shall return duplicate warning in API response

#### FR-1.4: Record Status Retrieval
- System shall provide endpoint to query record upload status
- System shall return current status (WAITING_IMAGE_2, COMPLETE)
- System shall return image upload flags (image1_uploaded, image2_uploaded)

#### FR-1.5: Record Deletion
- System shall delete record from database
- System shall delete associated images from S3
- System shall return list of deleted images
- System shall handle missing images gracefully

#### FR-1.6: Bulk Download
- System shall download all records with metadata and images
- System shall fetch images from S3 in real-time
- System shall create ZIP file with organized folder structure
- System shall include metadata in both CSV and JSON formats
- System shall use timestamped filename for downloads

### 2. Data Validation

#### FR-2.1: Metadata Validation
- System shall validate all required fields are present
- System shall validate data types (integer, float, boolean, string)
- System shall validate value ranges (positive numbers)
- System shall validate gender values (Male/Female only)
- System shall validate timestamp format (ISO 8601)
- System shall return detailed field-level error messages

#### FR-2.2: Image Validation
- System shall accept JPEG and PNG formats only
- System shall enforce 16MB maximum file size
- System shall verify image content using PIL library
- System shall reject empty or corrupted files
- System shall return specific error messages for validation failures

### 3. Authentication & Security

#### FR-3.1: API Key Authentication
- System shall require `poshan-drishti-API-Key` header for all protected endpoints
- System shall exempt health check endpoints from authentication
- System shall return 401 error for invalid or missing API keys

#### FR-3.2: AWS IAM Integration
- System shall support IAM role-based authentication on EC2
- System shall fall back to access key authentication for local development
- System shall automatically detect and use available credentials

### 4. Cloud Storage

#### FR-4.1: S3 Image Storage
- System shall upload images to S3 with organized key structure
- System shall use format: `nutrition_records/{record_id}/image1.jpg`
- System shall set appropriate content type (image/jpeg)
- System shall return full S3 URL for stored images

#### FR-4.2: S3 Image Retrieval
- System shall download images from S3 for bulk download
- System shall handle S3 access errors gracefully
- System shall log warnings for missing images

#### FR-4.3: S3 Image Deletion
- System shall delete images from S3 when record is deleted
- System shall extract S3 key from full URL
- System shall handle deletion errors without failing entire operation

## Non-Functional Requirements

### 1. Performance

#### NFR-1.1: Response Time
- API endpoints shall respond within 2 seconds for metadata operations
- Image upload shall complete within 30 seconds for 16MB files
- Bulk download shall support up to 1000 records efficiently
- Database queries shall use indexes for optimal performance

#### NFR-1.2: Scalability
- System shall support concurrent requests from multiple clients
- S3 storage shall scale automatically with data growth
- Database connection pooling shall optimize resource usage

#### NFR-1.3: Throughput
- System shall handle at least 100 concurrent upload requests
- System shall process at least 1000 records per hour

### 2. Reliability

#### NFR-2.1: Data Integrity
- System shall use database transactions for atomic operations
- System shall rollback database changes on errors
- System shall maintain referential integrity between records and images

#### NFR-2.2: Error Handling
- System shall log all errors with timestamps and context
- System shall return meaningful error messages to clients
- System shall handle partial failures gracefully

#### NFR-2.3: Availability
- System shall maintain 99.5% uptime in production
- System shall implement health check endpoints for monitoring
- System shall support graceful degradation on S3 failures

### 3. Security

#### NFR-3.1: Data Protection
- System shall use HTTPS for all API communications in production
- System shall store API keys in environment variables
- System shall use IAM roles instead of hardcoded credentials on EC2
- System shall enable S3 encryption at rest

#### NFR-3.2: Access Control
- System shall validate API keys on every protected request
- System shall restrict S3 bucket access using bucket policies
- System shall limit database user privileges to required operations

#### NFR-3.3: Input Validation
- System shall sanitize all user inputs
- System shall prevent SQL injection through parameterized queries
- System shall validate file types before processing

### 4. Maintainability

#### NFR-4.1: Code Quality
- System shall follow service-oriented architecture
- System shall separate concerns (validation, storage, business logic)
- System shall use consistent error handling patterns
- System shall include comprehensive logging

#### NFR-4.2: Documentation
- System shall provide API documentation with examples
- System shall document all configuration parameters
- System shall include deployment guides

#### NFR-4.3: Monitoring
- System shall log all API requests and responses
- System shall log database operations
- System shall log S3 operations
- System shall support integration with monitoring tools (Sentry, CloudWatch)

### 5. Compatibility

#### NFR-5.1: Platform Support
- System shall run on Linux, Windows, and macOS
- System shall support Python 3.8+
- System shall support MySQL 5.7+ or MariaDB 10.3+

#### NFR-5.2: Client Support
- System shall provide RESTful API compatible with any HTTP client
- System shall support multipart/form-data for file uploads
- System shall return JSON responses for all endpoints

#### NFR-5.3: Cloud Provider
- System shall use AWS S3 for cloud storage
- System shall support AWS regions (configurable)
- System shall work with EC2 IAM roles

### 6. Usability

#### NFR-6.1: API Design
- System shall follow RESTful conventions
- System shall use consistent response formats
- System shall provide clear error messages with field-level details
- System shall use semantic HTTP status codes

#### NFR-6.2: Mobile Integration
- System shall support offline-first mobile workflows
- System shall provide sync-specific endpoint with clear status flags
- System shall handle large file uploads with appropriate timeouts

## Data Requirements

### DR-1: Metadata Fields

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| timestamp | String | ISO 8601 format, required | Measurement timestamp |
| age_month | Integer | > 0, required | Child's age in months |
| gender | String | "Male" or "Female", required | Child's gender |
| height_cm | Float | > 0, required | Height in centimeters |
| weight_kg | Float | > 0, required | Weight in kilograms |
| muac_mm | Integer | > 0, required | Mid-Upper Arm Circumference |
| oedema_checked_binary | Boolean | Required | Oedema presence |
| nutrition_status | String | Non-empty, required | Nutrition classification |

### DR-2: Database Schema

- Primary key: record_id (VARCHAR 36)
- Indexes: metadata_fingerprint, upload_status
- Foreign keys: None (single table design)
- Timestamps: created_at, updated_at (automatic)

### DR-3: Storage Requirements

- Image format: JPEG, PNG
- Maximum image size: 16MB per image
- S3 key structure: `nutrition_records/{record_id}/image{1|2}.jpg`
- Metadata storage: MySQL database
- Backup: Database and S3 versioning

## Integration Requirements

### IR-1: AWS S3 Integration
- Boto3 SDK for Python
- Support for IAM roles and access keys
- Configurable region and bucket name
- S3 operations: PutObject, GetObject, DeleteObject

### IR-2: MySQL Database Integration
- SQLAlchemy ORM
- Flask-SQLAlchemy extension
- Connection pooling
- Transaction management

### IR-3: Mobile App Integration
- RESTful API over HTTPS
- JSON request/response format
- Multipart form data for file uploads
- Clear sync status indicators

## Deployment Requirements

### DEP-1: Environment Configuration
- Environment variables for all configuration
- No hardcoded credentials
- Separate configurations for dev/staging/production

### DEP-2: Production Deployment
- WSGI server (Gunicorn/uWSGI)
- Reverse proxy (nginx/Apache)
- SSL/TLS certificates
- Rate limiting
- Request timeout configuration (5 minutes for sync)

### DEP-3: Infrastructure
- EC2 instance with IAM role (recommended)
- RDS MySQL instance or self-hosted MySQL
- S3 bucket with appropriate permissions
- VPC configuration for security

### DEP-4: Monitoring & Logging
- Application logs to file and stdout
- Error tracking (Sentry integration)
- Health check endpoints
- CloudWatch integration (optional)

## Testing Requirements

### TR-1: Unit Testing
- Test all validation functions
- Test duplicate detection logic
- Test S3 operations with mocking
- Test database operations

### TR-2: Integration Testing
- Test complete API workflows
- Test error handling scenarios
- Test concurrent requests
- Test large file uploads

### TR-3: Performance Testing
- Load testing with 100+ concurrent users
- Stress testing with large files
- Database query performance testing

## Compliance Requirements

### CR-1: Data Privacy
- No personally identifiable information (PII) in logs
- Secure storage of sensitive data
- Data retention policies

### CR-2: API Standards
- RESTful API design principles
- HTTP status code standards
- JSON response format standards

## Version History

- v3.0.0 (2026-03-09): AWS S3 integration, sync endpoint, enhanced duplicate tracking
- v2.2.0 (2026-03-04): Single-request upload endpoint
- v2.1.0: Duplicate detection system
