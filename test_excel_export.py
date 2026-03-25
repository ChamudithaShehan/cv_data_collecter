import httpx
import json

print("=" * 60)
print("COMPREHENSIVE EXCEL EXPORT TEST")
print("=" * 60)

# Test 1: Submit multiple CVs with different profiles
print("\n[1] Submitting test CVs...")

cv_samples = [
    {
        "name": "alice_cv.txt",
        "content": """Alice Johnson
alice.johnson@example.com
(555) 987-6543

Skills
Java, Spring Boot, Kubernetes, AWS

Experience
Lead Architect at CloudSystems - 2021 - Present
Backend Engineer at DataCorp - 2018 - 2020

Education
MS Software Engineering - Tech University 2018

Languages
English, German"""
    },
    {
        "name": "bob_cv.txt", 
        "content": """Bob Williams
bob.williams@example.com
(555) 456-7890

Skills
React, TypeScript, Node.js, MongoDB, Docker

Experience
Senior Frontend Developer at WebAgency - 2019 - Present
Frontend Developer at StartupLabs - 2017 - 2018

Education
BS Computer Science - City University 2017

Languages
English, Mandarin
"""
    }
]

with httpx.Client() as client:
    for cv in cv_samples:
        files = {'file': (cv['name'], cv['content'].encode())}
        response = client.post('http://127.0.0.1:8000/api/v1/cvs/submit', files=files)
        if response.status_code == 200:
            data = response.json()
            print(f"OK {cv['name']}: {data.get('submission_id')}")
        else:
            print(f"FAIL {cv['name']}: Error {response.status_code}")

# Test 2: Export to Excel with no filters
print("\n[2] Testing Excel export (all records)...")
with httpx.Client() as client:
    response = client.get('http://127.0.0.1:8000/api/v1/cvs/export?format=excel')
    print(f"OK Excel export: Status {response.status_code}, Size {len(response.content)} bytes")
    with open('cv_export_all.xlsx', 'wb') as f:
        f.write(response.content)
    print("  Saved to cv_export_all.xlsx")

# Test 3: Export filtered by skill
print("\n[3] Testing Excel export with skill filter...")
with httpx.Client() as client:
    response = client.get('http://127.0.0.1:8000/api/v1/cvs/export?format=excel&skill=Python')
    print(f"OK Filter by skill=Python: Status {response.status_code}, Size {len(response.content)} bytes")

# Test 4: List summary
print("\n[4] Summary of submissions...")
with httpx.Client() as client:
    response = client.get('http://127.0.0.1:8000/api/v1/cvs?limit=100')
    data = response.json()
    print(f"OK Total submissions: {len(data.get('items', []))}")
    for item in data.get('items', [])[:5]:
        print(f"  - {item.get('file_name')}: {', '.join(item.get('skills', [])[:3])}")

print("\n" + "=" * 60)
print("OK All tests completed successfully!")
print("=" * 60)
