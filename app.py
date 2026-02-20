from flask import Flask, request, jsonify, send_file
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
from datetime import datetime
import tempfile
import shutil

from dotenv import load_dotenv
from urllib.parse import quote_plus
load_dotenv()


# Initialize Flask app
app = Flask(__name__)

# Configuration
class Config:
    # Database configuration
    MYSQL_HOST = os.getenv('MYSQL_HOST', 'localhost')
    MYSQL_USER = os.getenv('MYSQL_USER', 'root')
    MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', 'root')
    MYSQL_PASSWORD = quote_plus(MYSQL_PASSWORD)
    MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', 'poshan_dristi_app_db')

    SQLALCHEMY_DATABASE_URI = f'mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}/{MYSQL_DATABASE}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # File upload configuration
    UPLOAD_FOLDER = os.getenv('UPLOAD_FOLDER', 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    
    # Security
    API_KEY = os.getenv('poshan-drishti-API-Key', '12345')

app.config.from_object(Config)

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize extensions
db = SQLAlchemy(app)
migrate = Migrate(app, db)
CORS(app)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s %(message)s',
    handlers=[
        logging.FileHandler('app.log'),
        logging.StreamHandler()
    ]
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
        api_key = request.headers.get('poshan-drishti-API-Key')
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
        
        if len(file_data) > app.config['MAX_CONTENT_LENGTH']:
            return False, 'Image file too large (max 16MB)'
        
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
    """Service for validating nutrition record metadata and images"""
    
    @staticmethod
    def validate_metadata(metadata):
        """Validate all metadata fields according to spec requirements"""
        errors = {}
        
        # Check all required fields are present
        required_fields = ['timestamp', 'age_month', 'gender', 'height_cm', 
                          'weight_kg', 'muac_mm', 'oedema_checked_binary', 'nutrition_status']
        
        for field in required_fields:
            if field not in metadata:
                errors[field] = f'{field} is required'
        
        if errors:
            return False, errors
        
        # Validate timestamp (ISO 8601 format)
        try:
            datetime.fromisoformat(metadata['timestamp'].replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            errors['timestamp'] = 'Must be in ISO 8601 format'
        
        # Validate age_month (positive integer)
        try:
            age = int(metadata['age_month'])
            if age <= 0:
                errors['age_month'] = 'Must be a positive integer'
        except (ValueError, TypeError):
            errors['age_month'] = 'Must be a positive integer'
        
        # Validate gender (Male or Female)
        if metadata['gender'] not in ['Male', 'Female']:
            errors['gender'] = "Must be 'Male' or 'Female'"
        
        # Validate height_cm (positive decimal)
        try:
            height = float(metadata['height_cm'])
            if height <= 0:
                errors['height_cm'] = 'Must be a positive number'
        except (ValueError, TypeError):
            errors['height_cm'] = 'Must be a positive number'
        
        # Validate weight_kg (positive decimal)
        try:
            weight = float(metadata['weight_kg'])
            if weight <= 0:
                errors['weight_kg'] = 'Must be a positive number'
        except (ValueError, TypeError):
            errors['weight_kg'] = 'Must be a positive number'
        
        # Validate muac_mm (positive integer)
        try:
            muac = int(metadata['muac_mm'])
            if muac <= 0:
                errors['muac_mm'] = 'Must be a positive integer'
        except (ValueError, TypeError):
            errors['muac_mm'] = 'Must be a positive integer'
        
        # Validate oedema_checked_binary (boolean)
        if not isinstance(metadata['oedema_checked_binary'], bool):
            errors['oedema_checked_binary'] = 'Must be a boolean value'
        
        # Validate nutrition_status (non-empty string)
        if not isinstance(metadata['nutrition_status'], str) or not metadata['nutrition_status'].strip():
            errors['nutrition_status'] = 'Must be a non-empty string'
        
        if errors:
            return False, errors
        
        return True, None
    
    @staticmethod
    def validate_image(file_data):
        """Validate image file data"""
        if not file_data or len(file_data) == 0:
            return False, 'Image file is empty'
        
        if len(file_data) > app.config['MAX_CONTENT_LENGTH']:
            return False, 'Image file too large (max 16MB)'
        
        try:
            image = Image.open(io.BytesIO(file_data))
            image.verify()
            return True, None
        except Exception as e:
            return False, f'Invalid image data: {str(e)}'




class StorageService:
    """Service for storing nutrition record images"""
    
    @staticmethod
    def store_image1(record_id, image_data):
        """Store Image1 (without ruler) for a record"""
        try:
            record_dir = os.path.join(app.config['UPLOAD_FOLDER'], 'nutrition_records', record_id)
            os.makedirs(record_dir, exist_ok=True)
            
            image_path = os.path.join(record_dir, 'image1.jpg')
            with open(image_path, 'wb') as f:
                f.write(image_data)
            
            return True, image_path
        except Exception as e:
            logger.error(f"Failed to store image1: {e}")
            return False, str(e)
    
    @staticmethod
    def store_image2(record_id, image_data):
        """Store Image2 (with ruler) for a record"""
        try:
            record_dir = os.path.join(app.config['UPLOAD_FOLDER'], 'nutrition_records', record_id)
            os.makedirs(record_dir, exist_ok=True)
            
            image_path = os.path.join(record_dir, 'image2.jpg')
            with open(image_path, 'wb') as f:
                f.write(image_data)
            
            return True, image_path
        except Exception as e:
            logger.error(f"Failed to store image2: {e}")
            return False, str(e)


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
        """Delete a nutrition record and its associated images"""
        try:
            record = NutritionRecord.query.filter_by(record_id=record_id).first()
            
            if not record:
                return False, {'error': 'NOT_FOUND', 'message': 'Record not found', 'record_id': record_id}, 404
            
            # Delete image files from file system
            deleted_images = []
            
            if record.image1_path and os.path.exists(record.image1_path):
                try:
                    os.remove(record.image1_path)
                    deleted_images.append('image1')
                except Exception as e:
                    logger.warning(f"Failed to delete image1 file: {e}")
            
            if record.image2_path and os.path.exists(record.image2_path):
                try:
                    os.remove(record.image2_path)
                    deleted_images.append('image2')
                except Exception as e:
                    logger.warning(f"Failed to delete image2 file: {e}")
            
            # Delete record folder if empty
            if record.image1_path:
                record_folder = os.path.dirname(record.image1_path)
                try:
                    if os.path.exists(record_folder) and not os.listdir(record_folder):
                        os.rmdir(record_folder)
                except Exception as e:
                    logger.warning(f"Failed to delete record folder: {e}")
            
            # Delete database record
            db.session.delete(record)
            db.session.commit()
            
            logger.info(f"Nutrition record deleted: {record_id}")
            
            return True, {
                'status': 'SUCCESS',
                'message': 'Record deleted successfully',
                'record_id': record_id,
                'deleted_images': deleted_images
            }, 200
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to delete record: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}, 500

            if not record:
                return False, {'error': 'NOT_FOUND', 'message': 'Record not found', 'record_id': record_id}, 404

            # Delete image files from file system
            deleted_images = []

            if record.image1_path and os.path.exists(record.image1_path):
                try:
                    os.remove(record.image1_path)
                    deleted_images.append('image1')
                except Exception as e:
                    logger.warning(f"Failed to delete image1 file: {e}")

            if record.image2_path and os.path.exists(record.image2_path):
                try:
                    os.remove(record.image2_path)
                    deleted_images.append('image2')
                except Exception as e:
                    logger.warning(f"Failed to delete image2 file: {e}")

            # Delete record folder if empty
            if record.image1_path:
                record_folder = os.path.dirname(record.image1_path)
                try:
                    if os.path.exists(record_folder) and not os.listdir(record_folder):
                        os.rmdir(record_folder)
                except Exception as e:
                    logger.warning(f"Failed to delete record folder: {e}")

            # Delete database record
            db.session.delete(record)
            db.session.commit()

            logger.info(f"Nutrition record deleted: {record_id}")

            return True, {
                'status': 'SUCCESS',
                'message': 'Record deleted successfully',
                'record_id': record_id,
                'deleted_images': deleted_images
            }, 200

        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to delete record: {e}")
            return False, {'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}, 500



# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(413)
def file_too_large(error):
    return jsonify({'error': 'File too large. Maximum size is 16MB'}), 413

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
    """Health check endpoint"""
    try:
        db.session.execute(db.text('SELECT 1'))
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.utcnow().isoformat(),
            'database': 'connected'
        }), 200
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({
            'status': 'unhealthy',
            'timestamp': datetime.utcnow().isoformat(),
            'database': 'disconnected'
        }), 503


@app.route('/api/v1/records/create', methods=['POST'])
@require_api_key
def create_nutrition_record():
    """
    Create nutrition record with metadata and Image1 (without ruler)
    Endpoint: POST /api/v1/records/create
    Content-Type: multipart/form-data
    """
    try:
        if 'metadata' not in request.form:
            return jsonify({'error': 'Metadata is required'}), 400
        
        if 'photo_without_ruler_image1' not in request.files:
            return jsonify({'error': 'Image1 (photo_without_ruler_image1) is required'}), 400
        
        try:
            metadata = json.loads(request.form['metadata'])
        except json.JSONDecodeError:
            return jsonify({'error': 'Invalid JSON in metadata field'}), 400
        
        image1_file = request.files['photo_without_ruler_image1']
        if image1_file.filename == '':
            return jsonify({'error': 'No image file selected'}), 400
        
        image1_data = image1_file.read()
        
        success, response_data, status_code = RecordService.create_record(metadata, image1_data)
        return jsonify(response_data), status_code
        
    except Exception as e:
        logger.error(f"Create nutrition record error: {e}")
        return jsonify({'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}), 500


@app.route('/api/v1/records/upload-image2', methods=['POST'])
@require_api_key
def upload_image2_to_record():
    """
    Upload Image2 (with ruler) to existing nutrition record
    Endpoint: POST /api/v1/records/upload-image2
    Content-Type: multipart/form-data
    """
    try:
        if 'metadata' not in request.form:
            return jsonify({'error': 'Metadata with record_id is required'}), 400
        
        if 'photo_with_ruler_image2' not in request.files:
            return jsonify({'error': 'Image2 (photo_with_ruler_image2) is required'}), 400
        
        try:
            metadata = json.loads(request.form['metadata'])
        except json.JSONDecodeError:
            return jsonify({'error': 'Invalid JSON in metadata field'}), 400
        
        if 'record_id' not in metadata:
            return jsonify({'error': 'record_id is required in metadata'}), 400
        
        record_id = metadata['record_id']
        
        image2_file = request.files['photo_with_ruler_image2']
        if image2_file.filename == '':
            return jsonify({'error': 'No image file selected'}), 400
        
        image2_data = image2_file.read()
        
        success, response_data, status_code = RecordService.upload_image2(record_id, image2_data)
        return jsonify(response_data), status_code
        
    except Exception as e:
        logger.error(f"Upload image2 error: {e}")
        return jsonify({'error': 'INTERNAL_ERROR', 'message': 'An internal error occurred'}), 500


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
    """Download all nutrition records with metadata and images in a single ZIP"""
    try:
        temp_dir = tempfile.mkdtemp()
        main_zip_path = os.path.join(temp_dir, 'all_nutrition_records.zip')

        records = NutritionRecord.query.all()

        if not records:
            return jsonify({'error': 'No nutrition records found'}), 404

        with zipfile.ZipFile(main_zip_path, 'w', zipfile.ZIP_DEFLATED) as main_zip:
            # Create metadata CSV
            csv_content = "record_id,timestamp,age_month,gender,height_cm,weight_kg,muac_mm,oedema_checked_binary,nutrition_status,upload_status,image1_uploaded,image2_uploaded,is_duplicate,duplicate_of_ids,created_at,updated_at\n"
            
            for record in records:
                csv_content += f"{record.record_id},{record.timestamp},{record.age_month},{record.gender},{record.height_cm},{record.weight_kg},{record.muac_mm},{record.oedema_checked_binary},{record.nutrition_status},{record.upload_status},{record.image1_uploaded},{record.image2_uploaded},{record.is_duplicate},{record.duplicate_of_ids or ''},{record.created_at},{record.updated_at}\n"
                
                # Add Image1
                if record.image1_path and os.path.exists(record.image1_path):
                    with open(record.image1_path, 'rb') as img_file:
                        zip_path = f"{record.record_id}/image1_without_ruler.jpg"
                        main_zip.writestr(zip_path, img_file.read())
                
                # Add Image2
                if record.image2_path and os.path.exists(record.image2_path):
                    with open(record.image2_path, 'rb') as img_file:
                        zip_path = f"{record.record_id}/image2_with_ruler.jpg"
                        main_zip.writestr(zip_path, img_file.read())
            
            # Add metadata files
            main_zip.writestr('nutrition_records_metadata.csv', csv_content)
            
            # Add JSON format
            json_data = []
            for record in records:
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
                    'updated_at': record.updated_at.isoformat() if record.updated_at else None
                })
            
            main_zip.writestr('nutrition_records_metadata.json', json.dumps(json_data, indent=2))

        return send_file(
            main_zip_path,
            as_attachment=True,
            download_name=f"all_nutrition_records_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
            mimetype='application/zip'
        )

    except Exception as e:
        logger.error(f"Download all nutrition records error: {e}")
        if 'temp_dir' in locals() and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
        return jsonify({'error': 'Failed to create download'}), 500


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
