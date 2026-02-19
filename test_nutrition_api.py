"""
Test script for Child Nutrition Record Management API
Run this after starting the Flask server to test the endpoints
"""

import requests
import json
import io
import os
import zipfile
from datetime import datetime
from PIL import Image

# Configuration
API_URL = "http://localhost:5000"
API_KEY = "12345"  # Update with your actual API key
headers = {"poshan-drishti-API-Key": API_KEY}


def create_test_image(filename="test_image.jpg", size=(800, 600), color=(255, 0, 0)):
    """Create a test image in memory"""
    img = Image.new('RGB', size, color=color)
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    return img_bytes


def load_real_image(image_path="image/real.jpg"):
    """Load a real image file"""
    try:
        with open(image_path, 'rb') as f:
            return io.BytesIO(f.read())
    except FileNotFoundError:
        print(f"Warning: Real image not found at {image_path}, using generated test image")
        return create_test_image()


def test_create_record():
    """Test creating a nutrition record with Image1"""
    print("\n" + "="*60)
    print("TEST 1: Create Nutrition Record with Image1")
    print("="*60)
    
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
    
    # Use real image
    image1 = load_real_image("image/real.jpg")
    
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_without_ruler_image1': ('image1.jpg', image1, 'image/jpeg')
    }
    
    try:
        response = requests.post(f"{API_URL}/api/v1/records/create", 
                                headers=headers, files=files)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code in [200, 201]:
            record_id = response.json().get('record_id')
            print(f"\n✓ SUCCESS: Record created with ID: {record_id}")
            return record_id
        else:
            print(f"\n✗ FAILED: {response.json()}")
            return None
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")
        return None


def test_create_duplicate_record():
    """Test creating another record with same data (should create new record since duplicates are allowed)"""
    print("\n" + "="*60)
    print("TEST 2: Create Another Record with Same Data")
    print("="*60)
    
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
    
    image1 = load_real_image("image/real.jpg")
    
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_without_ruler_image1': ('image1.jpg', image1, 'image/jpeg')
    }
    
    try:
        response = requests.post(f"{API_URL}/api/v1/records/create", 
                                headers=headers, files=files)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 201:
            if response.json().get('status') == 'SUCCESS_WITH_WARNING':
                print(f"\n⚠ WARNING: {response.json().get('message')}")
                print(f"Duplicate records: {response.json().get('duplicate_record_ids')}")
            elif response.json().get('status') == 'SUCCESS':
                print(f"\n✓ SUCCESS: New unique record created")
        else:
            print(f"\n✗ FAILED: Expected new record to be created")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_upload_image2(record_id):
    """Test uploading Image2 to an existing record"""
    print("\n" + "="*60)
    print("TEST 3: Upload Image2 (with ruler)")
    print("="*60)
    
    if not record_id:
        print("✗ SKIPPED: No record_id available")
        return False
    
    metadata = {"record_id": record_id}
    
    # Use real image (same as Image1 for testing)
    image2 = load_real_image("image/real.jpg")
    
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_with_ruler_image2': ('image2.jpg', image2, 'image/jpeg')
    }
    
    try:
        response = requests.post(f"{API_URL}/api/v1/records/upload-image2",
                                headers=headers, files=files)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 200 and response.json().get('upload_status') == 'COMPLETE':
            print(f"\n✓ SUCCESS: Image2 uploaded, record is COMPLETE")
            return True
        else:
            print(f"\n✗ FAILED: {response.json()}")
            return False
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")
        return False


def test_upload_image2_duplicate(record_id):
    """Test uploading Image2 again (should return ALREADY_UPLOADED)"""
    print("\n" + "="*60)
    print("TEST 4: Upload Image2 Again (Should Return ALREADY_UPLOADED)")
    print("="*60)
    
    if not record_id:
        print("✗ SKIPPED: No record_id available")
        return
    
    metadata = {"record_id": record_id}
    image2 = load_real_image("image/real.jpg")
    
    files = {
        'metadata': (None, json.dumps(metadata), 'application/json'),
        'photo_with_ruler_image2': ('image2.jpg', image2, 'image/jpeg')
    }
    
    try:
        response = requests.post(f"{API_URL}/api/v1/records/upload-image2",
                                headers=headers, files=files)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.json().get('status') == 'ALREADY_UPLOADED':
            print(f"\n✓ SUCCESS: Duplicate Image2 upload detected")
        else:
            print(f"\n⚠ WARNING: Expected ALREADY_UPLOADED status")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_get_status(record_id):
    """Test getting record status"""
    print("\n" + "="*60)
    print("TEST 5: Get Record Status")
    print("="*60)
    
    if not record_id:
        print("✗ SKIPPED: No record_id available")
        return
    
    try:
        response = requests.get(f"{API_URL}/api/v1/records/status/{record_id}",
                               headers=headers)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 200:
            print(f"\n✓ SUCCESS: Status retrieved")
        else:
            print(f"\n✗ FAILED: {response.json()}")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_get_status_invalid():
    """Test getting status for non-existent record"""
    print("\n" + "="*60)
    print("TEST 6: Get Status for Invalid Record ID")
    print("="*60)
    
    invalid_id = "invalid123"
    
    try:
        response = requests.get(f"{API_URL}/api/v1/records/status/{invalid_id}",
                               headers=headers)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 404:
            print(f"\n✓ SUCCESS: Correctly returned 404 for invalid record")
        else:
            print(f"\n⚠ WARNING: Expected 404 status code")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_validation_errors():
    """Test metadata validation"""
    print("\n" + "="*60)
    print("TEST 7: Metadata Validation (Invalid Data)")
    print("="*60)
    
    # Invalid metadata (missing fields, wrong types)
    invalid_metadata = {
        "timestamp": "invalid-date",
        "age_month": -5,  # Should be positive
        "gender": "Unknown",  # Should be Male or Female
        "height_cm": "not-a-number",
        "weight_kg": 0,  # Should be positive
        "muac_mm": "abc",
        "oedema_checked_binary": "yes",  # Should be boolean
        "nutrition_status": ""  # Should be non-empty
    }
    
    image1 = create_test_image()
    
    files = {
        'metadata': (None, json.dumps(invalid_metadata), 'application/json'),
        'photo_without_ruler_image1': ('image1.jpg', image1, 'image/jpeg')
    }
    
    try:
        response = requests.post(f"{API_URL}/api/v1/records/create", 
                                headers=headers, files=files)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 400 and 'field_errors' in response.json():
            print(f"\n✓ SUCCESS: Validation errors correctly detected")
        else:
            print(f"\n⚠ WARNING: Expected validation errors")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_download_all_records():
    """Test downloading all nutrition records as ZIP"""
    print("\n" + "="*60)
    print("TEST 8: Download All Nutrition Records")
    print("="*60)
    
    try:
        response = requests.get(f"{API_URL}/api/v1/records/download/all",
                               headers=headers, stream=True)
        print(f"Status Code: {response.status_code}")
        
        if response.status_code == 200:
            # Save the ZIP file
            zip_filename = f"test_download_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
            with open(zip_filename, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            file_size = os.path.getsize(zip_filename)
            print(f"Downloaded: {zip_filename} ({file_size} bytes)")
            
            # Verify ZIP contents
            with zipfile.ZipFile(zip_filename, 'r') as zip_ref:
                file_list = zip_ref.namelist()
                print(f"ZIP contains {len(file_list)} files:")
                for file in file_list[:5]:  # Show first 5 files
                    print(f"  - {file}")
                if len(file_list) > 5:
                    print(f"  ... and {len(file_list) - 5} more files")
            
            # Clean up test file
            # os.remove(zip_filename)  # Commented out to keep the file
            print(f"File saved as: {zip_filename}")
            
            print(f"\n✓ SUCCESS: Downloaded and verified ZIP file")
        elif response.status_code == 404:
            print(f"Response: {response.json()}")
            print(f"\n⚠ INFO: No records found to download")
        else:
            print(f"Response: {response.json()}")
            print(f"\n✗ FAILED: Unexpected response")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_delete_record(record_id):
    """Test deleting a nutrition record"""
    print("\n" + "="*60)
    print("TEST 9: Delete Nutrition Record")
    print("="*60)
    
    if not record_id:
        print("✗ SKIPPED: No record_id available")
        return
    
    try:
        response = requests.delete(f"{API_URL}/api/v1/records/delete/{record_id}",
                                  headers=headers)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 200 and response.json().get('status') == 'SUCCESS':
            print(f"\n✓ SUCCESS: Record deleted successfully")
            
            # Verify record is deleted
            verify_response = requests.get(f"{API_URL}/api/v1/records/status/{record_id}",
                                          headers=headers)
            if verify_response.status_code == 404:
                print(f"✓ VERIFIED: Record no longer exists")
            else:
                print(f"⚠ WARNING: Record still exists after deletion")
        else:
            print(f"\n✗ FAILED: {response.json()}")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_delete_invalid_record():
    """Test deleting a non-existent record"""
    print("\n" + "="*60)
    print("TEST 10: Delete Invalid Record ID")
    print("="*60)
    
    invalid_id = "invalid123"
    
    try:
        response = requests.delete(f"{API_URL}/api/v1/records/delete/{invalid_id}",
                                  headers=headers)
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 404:
            print(f"\n✓ SUCCESS: Correctly returned 404 for invalid record")
        else:
            print(f"\n⚠ WARNING: Expected 404 status code")
            
    except Exception as e:
        print(f"\n✗ ERROR: {str(e)}")


def test_health_check():
    """Test health check endpoint"""
    print("\n" + "="*60)
    print("TEST 0: Health Check")
    print("="*60)
    
    try:
        response = requests.get(f"{API_URL}/health")
        print(f"Status Code: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        
        if response.status_code == 200 and response.json().get('status') == 'healthy':
            print(f"\n✓ SUCCESS: API is healthy")
            return True
        else:
            print(f"\n✗ FAILED: API is not healthy")
            return False
            
    except Exception as e:
        print(f"\n✗ ERROR: Cannot connect to API - {str(e)}")
        print(f"Make sure the Flask server is running at {API_URL}")
        return False


def run_all_tests():
    """Run all tests in sequence"""
    print("\n" + "="*60)
    print("CHILD NUTRITION RECORD MANAGEMENT API - TEST SUITE")
    print("="*60)
    print(f"API URL: {API_URL}")
    print(f"API Key: {API_KEY}")
    
    # Check if API is running
    if not test_health_check():
        print("\n⚠ Cannot proceed with tests - API is not accessible")
        return
    
    # Run tests
    record_id = test_create_record()
    test_create_duplicate_record()
    
    if record_id:
        test_upload_image2(record_id)
        test_upload_image2_duplicate(record_id)
        test_get_status(record_id)
    
    test_get_status_invalid()
    test_validation_errors()
    test_download_all_records()
    
    # Test delete with a new record
    delete_test_record_id = test_create_record()
    if delete_test_record_id:
        test_delete_record(delete_test_record_id)
    
    test_delete_invalid_record()
    
    print("\n" + "="*60)
    print("TEST SUITE COMPLETED")
    print("="*60)


if __name__ == "__main__":
    run_all_tests()
