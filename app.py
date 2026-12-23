from flask import Flask, request, jsonify, send_file, Response, stream_with_context
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_cors import CORS
import os
import logging
from PIL import Image
import io
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from functools import wraps
import hashlib
import uuid
import json
import zipfile
try:
    import zipstream
    ZIPSTREAM_COMPRESSION = zipstream.ZIP_DEFLATED
except ImportError:
    zipstream = None
    ZIPSTREAM_COMPRESSION = None
from datetime import datetime
import tempfile
import shutil
import boto3

from dotenv import load_dotenv
from urllib.parse import quote_plus, urlparse
from botocore.config import Config as BotoConfig
from werkzeug.middleware.proxy_fix import ProxyFix
load_dotenv()


# Initialize Flask app
app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

# Configuration
class Config:
    DB_USER = os.getenv("DB_USER")
    DB_PASS = quote_plus(os.getenv("DB_PASS", ""))
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME")

    SQLALCHEMY_DATABASE_URI = f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 1800,
    }

    MAX_IMAGE_SIZE = int(os.getenv("MAX_IMAGE_SIZE_MB", "16")) * 1024 * 1024
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "35")) * 1024 * 1024

    API_KEY = os.getenv("AP_GOVT_DATA_COLLECTION_API_KEY")

    S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL") or None
    S3_REGION = os.getenv("S3_REGION") or os.getenv("AWS_REGION", "ap-south-1")
    S3_BUCKET = os.getenv("S3_BUCKET")
    S3_ACCESS_KEY_ID = os.getenv("S3_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY_ID")
    S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY") or os.getenv("AWS_SECRET_ACCESS_KEY")
    S3_ADDRESSING_STYLE = os.getenv(
        "S3_ADDRESSING_STYLE",
        "path" if S3_ENDPOINT_URL else "auto"
    )
    # Keep legacy alias for compatibility
    AWS_REGION = S3_REGION

app.config.from_object(Config)

# S3 / MinIO client (supports MinIO endpoint, static keys, or EC2 IAM role)
_s3_client_kwargs = {
    "region_name": app.config["S3_REGION"],
    "config": BotoConfig(
        signature_version="s3v4",
        s3={"addressing_style": app.config["S3_ADDRESSING_STYLE"]},
    ),
}
if app.config["S3_ENDPOINT_URL"]:
    _s3_client_kwargs["endpoint_url"] = app.config["S3_ENDPOINT_URL"]
if app.config["S3_ACCESS_KEY_ID"] and app.config["S3_SECRET_ACCESS_KEY"]:
    _s3_client_kwargs["aws_access_key_id"] = app.config["S3_ACCESS_KEY_ID"]
    _s3_client_kwargs["aws_secret_access_key"] = app.config["S3_SECRET_ACCESS_KEY"]

app.config["s3"] = boto3.client("s3", **_s3_client_kwargs)



# Initialize extensions
db = SQLAlchemy(app)
migrate = Migrate(app, db)
CORS(app)

# Configure logging (stdout always; file optional for local non-Docker runs)
_log_handlers = [logging.StreamHandler()]
if os.getenv("LOG_TO_FILE", "true").lower() == "true":
    _log_handlers.insert(0, logging.FileHandler("app.log"))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s %(message)s',
    handlers=_log_handlers
)
logger = logging.getLogger(__name__)


# ============================================================================
# DATABASE MODEL
# ============================================================================

class NutritionRecord(db.Model):
    __tablename__ = 'nutrition_records'

    record_id = db.Column(db.String(36), primary_key=True)
    metadata_fingerprint = db.Column(db.String(64), nullable=False, index=True)
    
    # Duplicate tracking
    is_duplicate = db.Column(db.Boolean, nullable=False, default=False)
    duplicate_of_ids = db.Column(db.Text, nullable=True)  # Comma-separated list of duplicate record IDs

    # Metadata fields
    timestamp = db.Column(db.String(50), nullable=False)
    age_month = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(10), nullable=False)
    height_cm = db.Column(db.Float, nullable=False)
    weight_kg = db.Column(db.Float, nullable=False)
    muac_mm = db.Column(db.Integer, nullable=False)
    oedema_checked_binary = db.Column(db.Boolean, nullable=False)
    nutrition_status = db.Column(db.String(50), nullable=False)

    # Upload status
    upload_status = db.Column(db.String(20), nullable=False, default='WAITING_IMAGE_2', index=True)
    image1_uploaded = db.Column(db.Boolean, nullable=False, default=True)
    image2_uploaded = db.Column(db.Boolean, nullable=False, default=False)

    # Image paths
    image1_path = db.Column(db.String(500), nullable=False)
    image2_path = db.Column(db.String(500), nullable=True)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            'record_id': self.record_id,
            'upload_status': self.upload_status,
            'image1_uploaded': self.image1_uploaded,
            'image2_uploaded': self.image2_uploaded
        }



# ============================================================================
# AUTHENTICATION
# ============================================================================

def require_api_key(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get('ap-govt-data-collection-API-Key')
        if not api_key or api_key != app.config['API_KEY']:
            return jsonify({'error': 'Invalid or missing API key'}), 401
        return f(*args, **kwargs)
    return decorated_function


# ============================================================================
# SERVICE CLASSES
# ============================================================================

class ValidationService:
    """Service for validating input data"""
    
    @staticmethod
    def validate_metadata(metadata):
        """Validate nutrition metadata"""
        errors = {}
        
        # Required fields
        required_fields = [
            'timestamp', 'age_month', 'gender', 'height_cm', 
            'weight_kg', 'muac_mm', 'oedema_checked_binary', 'nutrition_status'
        ]
        
        for field in required_fields:
            if field not in metadata:
                errors[field] = f'{field} is required'
        
        # Type and value validations
        if 'age_month' in metadata:
            try:
                age = int(metadata['age_month'])
                if age <= 0:
                    errors['age_month'] = 'Must be a positive integer'
            except (ValueError, TypeError):
                errors['age_month'] = 'Must be a positive integer'
        
        if 'gender' in metadata:
            if metadata['gender'] not in ['Male', 'Female']:
                errors['gender'] = "Must be 'Male' or 'Female'"
        
        if 'height_cm' in metadata:
            try:
                height = float(metadata['height_cm'])
                if height <= 0:
                    errors['height_cm'] = 'Must be a positive number'
            except (ValueError, TypeError):
                errors['height_cm'] = 'Must be a positive number'
        
        if 'weight_kg' in metadata:
            try:
                weight = float(metadata['weight_kg'])
                if weight <= 0:
                    errors['weight_kg'] = 'Must be a positive number'
            except (ValueError, TypeError):
                errors['weight_kg'] = 'Must be a positive number'
        
        if 'muac_mm' in metadata:
            try:
                muac = int(metadata['muac_mm'])
                if muac <= 0:
                    errors['muac_mm'] = 'Must be a positive integer'
            except (ValueError, TypeError):
                errors['muac_mm'] = 'Must be a positive integer'
        
        if 'oedema_checked_binary' in metadata:
            if not isinstance(metadata['oedema_checked_binary'], bool):
                errors['oedema_checked_binary'] = 'Must be a boolean (true/false)'
        
        if 'nutrition_status' in metadata:
            if not metadata['nutrition_status'] or not isinstance(metadata['nutrition_status'], str):
                errors['nutrition_status'] = 'Must be a non-empty string'
        
        return len(errors) == 0, errors
    
    @staticmethod
    def validate_image(file_data):
        """Validate image file data"""
        if not file_data or len(file_data) == 0:
            return False, 'Image file is empty'
        
        if len(file_data) > app.config['MAX_IMAGE_SIZE']:
            max_mb = app.config['MAX_IMAGE_SIZE'] // (1024 * 1024)
            return False, f'Image file too large (max {max_mb}MB)'
        
        try:
            image = Image.open(io.BytesIO(file_data))
            image.verify()
            return True, None
        except Exception as e:
            return False, f'Invalid image data: {str(e)}'


class IdempotencyService:
    """Service for detecting duplicate records"""
    
    @staticmethod
    def compute_metadata_fingerprint(metadata):
        """Compute SHA-256 hash of all metadata fields for duplicate detection"""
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
        return hashlib.sha256(fingerprint_data.encode()).hexdigest()
    
    @staticmethod
    def find_duplicate_records(fingerprint):
        """Find existing records with same metadata fingerprint"""
        return NutritionRecord.query.filter_by(metadata_fingerprint=fingerprint).all()


class StorageService:
    """Handles S3-compatible object storage (MinIO / AWS S3)"""

    @staticmethod
    def upload_to_s3(file_bytes, key):
        try:
            app.config["s3"].put_object(
                Bucket=app.config["S3_BUCKET"],
                Key=key,
                Body=file_bytes,
                ContentType="image/jpeg"
            )
            return True, key

        except Exception as e:
            logger.error(f"S3/MinIO upload failed: {e}")
            return False, str(e)

    @staticmethod
    def store_image1(record_id, image_data):

        key = f"nutrition_records/{record_id}/image1.jpg"

        return StorageService.upload_to_s3(image_data, key)

    @staticmethod
    def store_image2(record_id, image_data):

        key = f"nutrition_records/{record_id}/image2.jpg"

        return StorageService.upload_to_s3(image_data, key)

    @staticmethod
    def extract_key_from_url(path_or_url):
        """Return object key from either a stored relative key or S3/MinIO URL"""
        if not path_or_url:
            return None

        if not path_or_url.startswith(("http://", "https://")):
            return path_or_url.lstrip("/")

        try:
            parsed = urlparse(path_or_url)
            key = parsed.path.lstrip("/")
            bucket = app.config.get("S3_BUCKET")
            if bucket and key.startswith(f"{bucket}/"):
                key = key[len(bucket) + 1:]
            return key or None
        except Exception:
            return None

    @staticmethod
    def delete_from_s3(url):

        try:
            key = StorageService.extract_key_from_url(url)

            if not key:
                return False

            app.config["s3"].delete_object(
                Bucket=app.config["S3_BUCKET"],
                Key=key
            )

            return True

        except Exception as e:
            logger.error(f"S3/MinIO delete failed: {e}")
            return False


class RecordService:
    """Service for nutrition record business logic"""
    
    @staticmethod
    def create_record(metadata, image1_data):
        """Create a new nutrition record with Image1"""
        try:
            # Validate metadata
            is_valid, errors = ValidationService.validate_metadata(metadata)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'message': 'Invalid metadata fields', 'field_errors': errors}, 400
            
            # Validate image
            is_valid, error_msg = ValidationService.validate_image(image1_data)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'message': error_msg}, 400
            
            # Check for duplicate using fingerprint
            fingerprint = IdempotencyService.compute_metadata_fingerprint(metadata)
            existing_records = IdempotencyService.find_duplicate_records(fingerprint)
            
            # Generate unique record_id
            record_id = str(uuid.uuid4())[:6]
            
            # Store Image1
            success, image1_path = StorageService.store_image1(record_id, image1_data)
            if not success:
                return False, {'error': 'STORAGE_ERROR', 'message': f'Failed to store image: {image1_path}'}, 500
            
            # Create database record
            new_record = NutritionRecord(
                record_id=record_id,
                metadata_fingerprint=fingerprint,
                is_duplicate=len(existing_records) > 0,
                duplicate_of_ids=','.join([r.record_id for r in existing_records]) if existing_records else None,
                timestamp=metadata['timestamp'],
                age_month=int(metadata['age_month']),
                gender=metadata['gender'],
                height_cm=float(metadata['height_cm']),
                weight_kg=float(metadata['weight_kg']),
                muac_mm=int(metadata['muac_mm']),
                oedema_checked_binary=bool(metadata['oedema_checked_binary']),
                nutrition_status=metadata['nutrition_status'],
                upload_status='WAITING_IMAGE_2',
                image1_uploaded=True,
                image2_uploaded=False,
                image1_path=image1_path
            )
            
            db.session.add(new_record)
            db.session.commit()
            
            # Determine response based on duplicates
            if existing_records:
                duplicate_ids = [record.record_id for record in existing_records]
                logger.warning(f"Duplicate nutritional data detected for new record {record_id}. Similar records: {duplicate_ids}")
                
                return True, {
                    'status': 'SUCCESS_WITH_WARNING',
                    'status_code': '201',
                    'record_id': record_id,
                    'upload_status': 'WAITING_IMAGE_2',
                    'image1_uploaded': True,
                    'image2_uploaded': False,
                    'warning': 'Duplicate nutritional data detected',
                    'message': f'Record created successfully, but similar data already exists in records: {", ".join(duplicate_ids)}',
                    'duplicate_record_ids': duplicate_ids
                }, 201
            else:
                logger.info(f"New nutrition record created: {record_id}")
                
                return True, {
                    'status': 'SUCCESS',
                    'status_code': '201',
                    'record_id': record_id,
                    'upload_status': 'WAITING_IMAGE_2',
                    'image1_uploaded': True,
                    'image2_uploaded': False
                }, 201
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to create record: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}, 500
    
    @staticmethod
    def create_complete_record(metadata, image1_data, image2_data):
        """Create a complete nutrition record with both images in one operation"""
        try:
            # Validate metadata
            is_valid, errors = ValidationService.validate_metadata(metadata)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'message': 'Invalid metadata fields', 'field_errors': errors}, 400
            
            # Validate both images
            is_valid, error_msg = ValidationService.validate_image(image1_data)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'message': error_msg}, 400
            
            is_valid, error_msg = ValidationService.validate_image(image2_data)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'message': error_msg}, 400
            
            # Check for duplicate using fingerprint
            fingerprint = IdempotencyService.compute_metadata_fingerprint(metadata)
            existing_records = IdempotencyService.find_duplicate_records(fingerprint)
            
            # Generate unique record_id
            record_id = str(uuid.uuid4())[:6]
            
            # Store both images
            success, image1_path = StorageService.store_image1(record_id, image1_data)
            if not success:
                return False, {'error': 'STORAGE_ERROR', 'message': f'Failed to store image1: {image1_path}'}, 500
            
            success, image2_path = StorageService.store_image2(record_id, image2_data)
            if not success:
                return False, {'error': 'STORAGE_ERROR', 'message': f'Failed to store image2: {image2_path}'}, 500
            
            # Create database record with COMPLETE status
            new_record = NutritionRecord(
                record_id=record_id,
                metadata_fingerprint=fingerprint,
                is_duplicate=len(existing_records) > 0,
                duplicate_of_ids=','.join([r.record_id for r in existing_records]) if existing_records else None,
                timestamp=metadata['timestamp'],
                age_month=int(metadata['age_month']),
                gender=metadata['gender'],
                height_cm=float(metadata['height_cm']),
                weight_kg=float(metadata['weight_kg']),
                muac_mm=int(metadata['muac_mm']),
                oedema_checked_binary=bool(metadata['oedema_checked_binary']),
                nutrition_status=metadata['nutrition_status'],
                upload_status='COMPLETE',
                image1_uploaded=True,
                image2_uploaded=True,
                image1_path=image1_path,
                image2_path=image2_path
            )
            
            db.session.add(new_record)
            db.session.commit()
            
            # Determine response based on duplicates
            if existing_records:
                duplicate_ids = [record.record_id for record in existing_records]
                logger.warning(f"Duplicate nutritional data detected for new record {record_id}. Similar records: {duplicate_ids}")
                
                return True, {
                    'status': 'SUCCESS_WITH_WARNING',
                    'status_code': '201',
                    'record_id': record_id,
                    'upload_status': 'COMPLETE',
                    'image1_uploaded': True,
                    'image2_uploaded': True,
                    'warning': 'Duplicate nutritional data detected',
                    'message': f'Record created successfully, but similar data already exists in records: {", ".join(duplicate_ids)}',
                    'duplicate_record_ids': duplicate_ids
                }, 201
            else:
                logger.info(f"Complete nutrition record created: {record_id}")
                
                return True, {
                    'status': 'SUCCESS',
                    'status_code': '201',
                    'record_id': record_id,
                    'upload_status': 'COMPLETE',
                    'image1_uploaded': True,
                    'image2_uploaded': True
                }, 201
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to create complete record: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}, 500
    
    @staticmethod
    def upload_image2(record_id, image2_data):
        """Upload Image2 (with ruler) to existing record"""
        try:
            # Validate image
            is_valid, error_msg = ValidationService.validate_image(image2_data)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'message': error_msg}, 400
            
            # Query record with row lock
            record = db.session.query(NutritionRecord).filter_by(record_id=record_id).with_for_update().first()
            
            if not record:
                return False, {'error': 'NOT_FOUND', 'message': 'Record not found', 'record_id': record_id}, 404
            
            # Check if Image2 already uploaded
            if record.image2_uploaded:
                logger.info(f"Image2 already uploaded for record: {record_id}")
                return True, {
                    'status': 'ALREADY_UPLOADED',
                    'record_id': record_id,
                    'upload_status': 'COMPLETE'
                }, 200
            
            # Store Image2
            success, image2_path = StorageService.store_image2(record_id, image2_data)
            if not success:
                return False, {'error': 'STORAGE_ERROR', 'message': f'Failed to store image: {image2_path}'}, 500
            
            # Update record state
            record.image2_path = image2_path
            record.image2_uploaded = True
            record.upload_status = 'COMPLETE'
            record.updated_at = datetime.utcnow()
            
            db.session.commit()
            
            logger.info(f"Image2 uploaded successfully for record: {record_id}")
            
            return True, {
                'status': 'SUCCESS',
                'status_code': '200',
                'record_id': record_id,
                'upload_status': 'COMPLETE',
                'image1_uploaded': True,
                'image2_uploaded': True
            }, 200
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to upload image2: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}, 500
    
    @staticmethod
    def get_record_status(record_id):
        """Get current upload status of a record"""
        try:
            record = NutritionRecord.query.filter_by(record_id=record_id).first()
            
            if not record:
                return False, {'error': 'NOT_FOUND', 'message': 'Record not found', 'record_id': record_id}, 404
            
            return True, {
                'record_id': record.record_id,
                'upload_status': record.upload_status,
                'image1_uploaded': record.image1_uploaded,
                'image2_uploaded': record.image2_uploaded
            }, 200
            
        except Exception as e:
            logger.error(f"Failed to get record status: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}, 500

    @staticmethod
    def delete_record(record_id):

        try:
            record = NutritionRecord.query.filter_by(record_id=record_id).first()

            if not record:
                return False, {'error': 'NOT_FOUND', 'message': 'Record not found', 'record_id': record_id}, 404

            deleted_images = []

            # Delete image1 from S3
            if record.image1_path:
                if StorageService.delete_from_s3(record.image1_path):
                    deleted_images.append("image1")

            # Delete image2 from S3
            if record.image2_path:
                if StorageService.delete_from_s3(record.image2_path):
                    deleted_images.append("image2")

            db.session.delete(record)
            db.session.commit()

            logger.info(f"Nutrition record deleted: {record_id}")

            return True, {
                "status": "SUCCESS",
                "message": "Record deleted successfully",
                "record_id": record_id,
                "deleted_images": deleted_images
            }, 200

        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to delete record: {e}")

            return False, {
                "error": "INTERNAL_ERROR",
                "message": "An internal error occurred"
            }, 500


    @staticmethod
    def create_complete_record(metadata, image1_data, image2_data):
        """Create a complete nutrition record with both images in one operation"""
        try:
            # Validate metadata
            is_valid, errors = ValidationService.validate_metadata(metadata)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR','status_code':'400', 'message': 'Invalid metadata fields', 'field_errors': errors}, 400

            # Validate both images
            is_valid, error_msg = ValidationService.validate_image(image1_data)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR','status_code':'400', 'message': error_msg}, 400

            is_valid, error_msg = ValidationService.validate_image(image2_data)
            if not is_valid:
                return False, {'error': 'VALIDATION_ERROR', 'status_code':'400','message': error_msg}, 400

            # Check for duplicate using fingerprint
            fingerprint = IdempotencyService.compute_metadata_fingerprint(metadata)
            existing_records = IdempotencyService.find_duplicate_records(fingerprint)

            # Generate unique record_id
            record_id = str(uuid.uuid4())[:6]

            # Store both images
            success, image1_path = StorageService.store_image1(record_id, image1_data)
            if not success:
                return False, {'error': 'STORAGE_ERROR', 'status_code':'500','message': f'Failed to store image1: {image1_path}'}, 500

            success, image2_path = StorageService.store_image2(record_id, image2_data)
            if not success:
                return False, {'error': 'STORAGE_ERROR', 'status_code':'500','message': f'Failed to store image2: {image2_path}'}, 500

            # Create database record with COMPLETE status
            new_record = NutritionRecord(
                record_id=record_id,
                metadata_fingerprint=fingerprint,
                is_duplicate=len(existing_records) > 0,
                duplicate_of_ids=','.join([r.record_id for r in existing_records]) if existing_records else None,
                timestamp=metadata['timestamp'],
                age_month=int(metadata['age_month']),
                gender=metadata['gender'],
                height_cm=float(metadata['height_cm']),
                weight_kg=float(metadata['weight_kg']),
                muac_mm=int(metadata['muac_mm']),
                oedema_checked_binary=bool(metadata['oedema_checked_binary']),
                nutrition_status=metadata['nutrition_status'],
                upload_status='COMPLETE',
                image1_uploaded=True,
                image2_uploaded=True,

                image1_path=image1_path,
                image2_path=image2_path
            )

            db.session.add(new_record)
            db.session.commit()

            # Determine response based on duplicates
            if existing_records:
                duplicate_ids = [record.record_id for record in existing_records]
                logger.warning(f"Duplicate nutritional data detected for new record {record_id}. Similar records: {duplicate_ids}")

                return True, {
                    'status': 'SUCCESS_WITH_WARNING',
                    'status_code': '201',
                    'record_id': record_id,
                    'upload_status': 'COMPLETE',
                    'image1_uploaded': True,
                    'image2_uploaded': True,
                    'is_duplicate':True,
                    'message': f'Record created successfully, but similar data already exists in records: {", ".join(duplicate_ids)}',
                    'duplicate_record_ids': duplicate_ids
                }, 201
            else:
                logger.info(f"Complete nutrition record created: {record_id}")

                return True, {
                    'status': 'SUCCESS',
                    'status_code': '201',
                    'record_id': record_id,
                    'upload_status': 'COMPLETE',
                    'image1_uploaded': True,
                    'image2_uploaded': True,
                    'is_duplicate':False
                }, 201

        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to create complete record: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'status_code':'500','message': 'An internal error occurred'}, 500




# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(413)
def file_too_large(error):
    max_mb = app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)
    return jsonify({'error': f'Request payload too large. Maximum size is {max_mb}MB'}), 413

@app.errorhandler(400)
def bad_request(error):
    return jsonify({'error': 'Bad request'}), 400

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    logger.error(f"Internal server error: {error}")
    return jsonify({'error': 'Internal server error'}), 500


# ============================================================================
# API ROUTES
# ============================================================================

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint (database + object storage)"""
    db_status = 'disconnected'
    storage_status = 'disconnected'
    try:
        db.session.execute(db.text('SELECT 1'))
        db_status = 'connected'
    except Exception as e:
        logger.error(f"Health check DB failed: {e}")

    try:
        app.config["s3"].head_bucket(Bucket=app.config["S3_BUCKET"])
        storage_status = 'connected'
    except Exception as e:
        logger.error(f"Health check storage failed: {e}")

    healthy = db_status == 'connected' and storage_status == 'connected'
    return jsonify({
        'status': 'healthy' if healthy else 'unhealthy',
        'timestamp': datetime.utcnow().isoformat(),
        'database': db_status,
        'storage': storage_status
    }), 200 if healthy else 503

@app.route('/', methods=['GET'])
def health_check_home():
    """Health check endpoint"""
    try:
        db.session.execute(db.text('SELECT 1'))
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.utcnow().isoformat(),
            'database': 'connected and server is running.'
        }), 200
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({
            'status': 'unhealthy',
            'timestamp': datetime.utcnow().isoformat(),
            'database': 'disconnected'
        }), 503





@app.route('/api/v1/records/create-complete', methods=['POST'])
@require_api_key
def create_complete_nutrition_record():
    """
    Create complete nutrition record with metadata and both images in one request
    Endpoint: POST /api/v1/records/create-complete
    Content-Type: multipart/form-data
    """
    try:
        # Validate presence of all required fields
        if 'metadata' not in request.form:
            return jsonify({'error': 'MISSING_FIELD','status_code':'400', 'message': 'Metadata is required'}), 400
        
        if 'photo_without_ruler_image1' not in request.files:
            return jsonify({'error': 'MISSING_FIELD', 'status_code':'400','message': 'Image1 (photo_without_ruler_image1) is required'}), 400
        
        if 'photo_with_ruler_image2' not in request.files:
            return jsonify({'error': 'MISSING_FIELD', 'status_code':'400','message': 'Image2 (photo_with_ruler_image2) is required'}), 400
        
        # Parse metadata JSON
        try:
            metadata = json.loads(request.form['metadata'])
        except json.JSONDecodeError:
            return jsonify({'error': 'INVALID_JSON', 'status_code':'400','message': 'Invalid JSON in metadata field'}), 400
        
        # Get image files
        image1_file = request.files['photo_without_ruler_image1']
        image2_file = request.files['photo_with_ruler_image2']
        
        if image1_file.filename == '':
            return jsonify({'error': 'VALIDATION_ERROR', 'status_code':'400','message': 'No image1 file selected'}), 400
        
        if image2_file.filename == '':
            return jsonify({'error': 'VALIDATION_ERROR', 'status_code':'400','message': 'No image2 file selected'}), 400
        
        # Read image data
        image1_data = image1_file.read()
        image2_data = image2_file.read()
        
        # Call service to create complete record
        success, response_data, status_code = RecordService.create_complete_record(
            metadata, image1_data, image2_data
        )
        
        return jsonify(response_data), status_code
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Create complete nutrition record error: {e}")
        return jsonify({'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}), 500


@app.route('/api/v1/records/sync-complete', methods=['POST'])
@require_api_key
def sync_complete_nutrition_record():
    """
    Create complete nutrition record with sync flag for mobile offline sync
    Endpoint: POST /api/v1/records/sync-complete
    Content-Type: multipart/form-data
    Timeout: 5 minutes (300 seconds) - configure in Gunicorn/nginx
    """
    try:
        # Validate presence of all required fields
        if 'metadata' not in request.form:
            return jsonify({
                'error': 'MISSING_FIELD',
                'status_code': '400',
                'message': 'Metadata is required',
                'is_synced': False
            }), 400
        
        if 'photo_without_ruler_image1' not in request.files:
            return jsonify({
                'error': 'MISSING_FIELD',
                'status_code': '400',
                'message': 'Image1 (photo_without_ruler_image1) is required',
                'is_synced': False
            }), 400
        
        if 'photo_with_ruler_image2' not in request.files:
            return jsonify({
                'error': 'MISSING_FIELD',
                'status_code': '400',
                'message': 'Image2 (photo_with_ruler_image2) is required',
                'is_synced': False
            }), 400
        
        # Parse metadata JSON
        try:
            metadata = json.loads(request.form['metadata'])
        except json.JSONDecodeError:
            return jsonify({
                'error': 'INVALID_JSON',
                'status_code': '400',
                'message': 'Invalid JSON in metadata field',
                'is_synced': False
            }), 400
        
        # Get image files
        image1_file = request.files['photo_without_ruler_image1']
        image2_file = request.files['photo_with_ruler_image2']
        
        if image1_file.filename == '':
            return jsonify({
                'error': 'VALIDATION_ERROR',
                'status_code': '400',
                'message': 'No image1 file selected',
                'is_synced': False
            }), 400
        
        if image2_file.filename == '':
            return jsonify({
                'error': 'VALIDATION_ERROR',
                'status_code': '400',
                'message': 'No image2 file selected',
                'is_synced': False
            }), 400
        
        # Read image data
        image1_data = image1_file.read()
        image2_data = image2_file.read()
        
        # Call service to create complete record
        success, response_data, status_code = RecordService.create_complete_record(
            metadata, image1_data, image2_data
        )
        
        # Add is_synced flag to response
        if success and status_code == 201:
            response_data['is_synced'] = True
            logger.info(f"Record {response_data.get('record_id')} synced successfully")
        else:
            response_data['is_synced'] = False
        
        return jsonify(response_data), status_code
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Sync complete nutrition record error: {e}")
        return jsonify({
            'error': 'INTERNAL_ERROR',
            'message': 'An internal error occurred',
            'is_synced': False
        }), 500


@app.route('/api/v1/records/status/<record_id>', methods=['GET'])
@require_api_key
def get_nutrition_record_status(record_id):
    """
    Get upload status of a nutrition record
    Endpoint: GET /api/v1/records/status/{record_id}
    """
    try:
        success, response_data, status_code = RecordService.get_record_status(record_id)
        return jsonify(response_data), status_code
        
    except Exception as e:
        logger.error(f"Get record status error: {e}")
        return jsonify({'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}), 500


@app.route('/api/v1/records/delete/<record_id>', methods=['DELETE'])
@require_api_key
def delete_nutrition_record(record_id):
    """Delete a nutrition record and its associated images"""
    try:
        success, response_data, status_code = RecordService.delete_record(record_id)
        return jsonify(response_data), status_code
        
    except Exception as e:
        logger.error(f"Delete nutrition record error: {e}")
        return jsonify({'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}), 500




@app.route('/api/v1/records/download/all', methods=['GET'])
@require_api_key
def download_all_nutrition_records():
    """
    Stream all nutrition records with metadata and images as a ZIP.
    Uses zipstream to avoid buffering the entire response in memory,
    which fixes the 'Maximum response size reached' error for large datasets.
    """
    records = NutritionRecord.query.all()

    if not records:
        return jsonify({'error': 'No nutrition records found'}), 404

    s3 = app.config["s3"]
    bucket = app.config["S3_BUCKET"]

    def generate_zip():
        zf = zipstream.ZipFile(mode='w', compression=ZIPSTREAM_COMPRESSION, allowZip64=True)

        # ===============================
        # BUILD METADATA (CSV + JSON)
        # ===============================
        csv_lines = ["record_id,timestamp,age_month,gender,height_cm,weight_kg,muac_mm,"
                     "oedema_checked_binary,nutrition_status,upload_status,image1_uploaded,"
                     "image2_uploaded,is_duplicate,duplicate_of_ids,created_at,updated_at\n"]
        json_data = []

        for record in records:
            csv_lines.append(
                f"{record.record_id},{record.timestamp},{record.age_month},{record.gender},"
                f"{record.height_cm},{record.weight_kg},{record.muac_mm},"
                f"{record.oedema_checked_binary},{record.nutrition_status},{record.upload_status},"
                f"{record.image1_uploaded},{record.image2_uploaded},{record.is_duplicate},"
                f"{record.duplicate_of_ids or ''},{record.created_at},{record.updated_at}\n"
            )
            json_data.append({
                'record_id': record.record_id,
                'timestamp': record.timestamp,
                'age_month': record.age_month,
                'gender': record.gender,
                'height_cm': record.height_cm,
                'weight_kg': record.weight_kg,
                'muac_mm': record.muac_mm,
                'oedema_checked_binary': record.oedema_checked_binary,
                'nutrition_status': record.nutrition_status,
                'upload_status': record.upload_status,
                'image1_uploaded': record.image1_uploaded,
                'image2_uploaded': record.image2_uploaded,
                'is_duplicate': record.is_duplicate,
                'duplicate_of_ids': record.duplicate_of_ids,
                'image1_path': f"{record.record_id}/image1_without_ruler.jpg" if record.image1_uploaded else None,
                'image2_path': f"{record.record_id}/image2_with_ruler.jpg" if record.image2_uploaded else None,
                'created_at': record.created_at.isoformat() if record.created_at else None,
                'updated_at': record.updated_at.isoformat() if record.updated_at else None,
            })

            # ===============================
            # STREAM IMAGE1 FROM S3
            # ===============================
            if record.image1_uploaded and record.image1_path:
                try:
                    key = StorageService.extract_key_from_url(record.image1_path)
                    if not key:
                        raise ValueError(f"Could not parse S3 key from: {record.image1_path}")
                    s3_response = s3.get_object(Bucket=bucket, Key=key)
                    image_bytes = s3_response["Body"].read()
                    zf.writestr(f"{record.record_id}/image1_without_ruler.jpg", image_bytes)
                except Exception as e:
                    logger.warning(f"Failed to fetch image1 for {record.record_id}: {e}")

            # ===============================
            # STREAM IMAGE2 FROM S3
            # ===============================
            if record.image2_uploaded and record.image2_path:
                try:
                    key = StorageService.extract_key_from_url(record.image2_path)
                    if not key:
                        raise ValueError(f"Could not parse S3 key from: {record.image2_path}")
                    s3_response = s3.get_object(Bucket=bucket, Key=key)
                    image_bytes = s3_response["Body"].read()
                    zf.writestr(f"{record.record_id}/image2_with_ruler.jpg", image_bytes)
                except Exception as e:
                    logger.warning(f"Failed to fetch image2 for {record.record_id}: {e}")

        # Add metadata files — encode to bytes, zipstream requires bytes not str
        zf.writestr('nutrition_records_metadata.csv', ''.join(csv_lines).encode('utf-8'))
        zf.writestr('nutrition_records_metadata.json', json.dumps(json_data, indent=2).encode('utf-8'))

        # Yield ZIP chunks to the HTTP response
        yield from zf

    filename = f"all_nutrition_records_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
    headers = {
        'Content-Disposition': f'attachment; filename={filename}',
        'Content-Type': 'application/zip',
        'X-Accel-Buffering': 'no',   # disable Nginx buffering if behind Nginx proxy
    }
    return Response(stream_with_context(generate_zip()), headers=headers, status=200)

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

def create_tables():
    """Create database tables"""
    try:
        with app.app_context():
            db.create_all()
            logger.info("Database tables created successfully")
    except Exception as e:
        logger.error(f"Failed to create database tables: {e}")


if __name__ == '__main__':
    create_tables()
    
    app.run(
        host='0.0.0.0',
        port=int(os.getenv('PORT', 5000)),
        debug=os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    )
