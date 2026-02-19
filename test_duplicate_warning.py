"""
Simple test to verify duplicate warning functionality
"""

import requests
import json
import io
from PIL import Image

API_URL = "http://localhost:5000"
API_KEY = "12345"
headers = {"poshan-drishti-API-Key": API_KEY}

def create_test_image():
    """Create a simple test image"""
    img = Image.new('RGB', (800, 600), color=(255, 0, 0))
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    return img_bytes

# Same metadata for both requests
metadata = {
    "timestamp": "2026-02-19T15:00:00Z",
    "age_month": 30,
    "gender": "Female",
    "height_cm": 90.5,
    "weight_kg": 12.5,
    "muac_mm": 125,
    "oedema_checked_binary": False,
    "nutrition_status": "Normal"
}

print("="*60)
print("TEST: Duplicate Detection with Warning")
print("="*60)

# First request - should succeed without warning
print("\n1. Creating FIRST record...")
image1 = create_test_image()
files = {
    'metadata': (None, json.dumps(metadata), 'application/json'),
    'photo_without_ruler_image1': ('image1.jpg', image1, 'image/jpeg')
}

response1 = requests.post(f"{API_URL}/api/v1/records/create", headers=headers, files=files)
print(f"Status Code: {response1.status_code}")
print(f"Response: {json.dumps(response1.json(), indent=2)}")

if response1.json().get('status') == 'SUCCESS':
    print("✓ First record created successfully (no duplicates)")
elif response1.json().get('status') == 'SUCCESS_WITH_WARNING':
    print("⚠ First record created with warning (unexpected)")

# Second request - should succeed WITH warning
print("\n2. Creating SECOND record with SAME data...")
image2 = create_test_image()
files = {
    'metadata': (None, json.dumps(metadata), 'application/json'),
    'photo_without_ruler_image1': ('image1.jpg', image2, 'image/jpeg')
}

response2 = requests.post(f"{API_URL}/api/v1/records/create", headers=headers, files=files)
print(f"Status Code: {response2.status_code}")
print(f"Response: {json.dumps(response2.json(), indent=2)}")

if response2.json().get('status') == 'SUCCESS_WITH_WARNING':
    print("✓ Second record created WITH WARNING (correct behavior)")
    print(f"   Warning: {response2.json().get('warning')}")
    print(f"   Message: {response2.json().get('message')}")
    print(f"   Duplicate IDs: {response2.json().get('duplicate_record_ids')}")
elif response2.json().get('status') == 'SUCCESS':
    print("✗ Second record created WITHOUT warning (incorrect - should have warning)")

print("\n" + "="*60)
print("TEST COMPLETED")
print("="*60)
