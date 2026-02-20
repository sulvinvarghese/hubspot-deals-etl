# Service API Documentation — HubSpot Deals ETL

## Overview

- **Base URL (dev):** `http://localhost:5200`
- **API Prefix:** `/api/v1/`
- **Swagger UI:** `http://localhost:5200/docs/`
- **Content-Type:** `application/json`

---

## Authentication

Pass the HubSpot token inside the request body:
```json
{
  "config": {
    "auth": {
      "accessToken": "pat-eu1-YOUR-TOKEN-HERE"
    }
  }
}
```

---

## Endpoints Summary

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Service health check |
| POST | `/api/v1/scan/start` | Start extraction scan |
| GET | `/api/v1/scan/{id}/status` | Get scan status |
| GET | `/api/v1/scan/{id}/result` | Get extracted deals |
| POST | `/api/v1/scan/{id}/cancel` | Cancel a scan |
| DELETE | `/api/v1/scan/{id}/remove` | Delete a scan |
| GET | `/api/v1/jobs/jobs` | List all jobs |
| GET | `/api/v1/jobs/statistics` | Job statistics |
| GET | `/api/v1/pipeline/info` | Pipeline info |

---

## 1. Health Check
```
GET /health
```

**Response 200**
```json
{
  "status": "healthy",
  "timestamp": "2025-02-20T10:30:00.000Z",
  "service": "hubspot-deals-etl",
  "version": "1.0.0",
  "pipeline": {
    "pipeline_name": "hubspot_deals_etl",
    "destination_type": "postgres",
    "is_active": true
  }
}
```

---

## 2. Start Extraction Scan
```
POST /api/v1/scan/start
```

**Request Body**
```json
{
  "config": {
    "scanId": "my-scan-001",
    "organizationId": "12345678",
    "auth": {
      "accessToken": "pat-eu1-YOUR-TOKEN-HERE"
    },
    "filters": {
      "include_archived": false,
      "checkpoint_every_pages": 10
    }
  }
}
```

| Field | Required | Description |
|-------|----------|-------------|
| `scanId` | No | Custom ID — auto UUID if omitted |
| `organizationId` | **Yes** | HubSpot Portal ID |
| `auth.accessToken` | **Yes** | HubSpot Private App token |
| `filters.include_archived` | No | Default: false |

**Response 202**
```json
{
  "success": true,
  "scanId": "my-scan-001",
  "status": "running",
  "startTime": "2025-02-20T10:30:00.000Z",
  "message": "HubSpot deals extraction scan initiated successfully"
}
```

**Response 401**
```json
{
  "success": false,
  "error": "Invalid HubSpot access credentials",
  "message": "Credential validation failed. Check your accessToken."
}
```

---

## 3. Get Scan Status
```
GET /api/v1/scan/{scanId}/status
```

**Response 200**
```json
{
  "scanId": "my-scan-001",
  "status": "completed",
  "recordsExtracted": 5,
  "startTime": "2025-02-20T10:30:00.000Z",
  "completedAt": "2025-02-20T10:32:00.000Z",
  "errorMessage": null,
  "checkpointInfo": {
    "phase": "deals_completed",
    "records_processed": 5,
    "cursor": null,
    "page_number": 1
  }
}
```

**Status values:** `pending` | `running` | `completed` | `failed` | `cancelled`

---

## 4. Get Extraction Results
```
GET /api/v1/scan/{scanId}/result?page=1&per_page=100
```

**Response 200**
```json
{
  "success": true,
  "scanId": "my-scan-001",
  "recordsExtracted": 5,
  "data": {
    "records": [
      {
        "id": "12345678",
        "dealname": "Test Deal Alpha",
        "amount": "5000",
        "dealstage": "appointmentscheduled",
        "closedate": "2025-03-31T00:00:00.000Z",
        "_extracted_at": "2025-02-20T10:31:00.000Z",
        "_tenant_id": "12345678"
      }
    ],
    "total": 5,
    "page": 1,
    "per_page": 100
  }
}
```

---

## 5. Cancel Scan
```
POST /api/v1/scan/{scanId}/cancel
```

**Response 200**
```json
{
  "success": true,
  "scanId": "my-scan-001",
  "status": "cancelled",
  "message": "Scan cancelled successfully"
}
```

---

## 6. Remove Scan
```
DELETE /api/v1/scan/{scanId}/remove
```

**Response 200**
```json
{
  "success": true,
  "message": "Scan 'my-scan-001' removed"
}
```

---

## 7. List Jobs
```
GET /api/v1/jobs/jobs?organizationId=12345678&status=completed
```

**Response 200**
```json
{
  "jobs": [...],
  "total": 1,
  "page": 1,
  "per_page": 20,
  "pages": 1
}
```

---

## 8. Job Statistics
```
GET /api/v1/jobs/statistics
```

**Response 200**
```json
{
  "total_jobs": 5,
  "completed": 4,
  "failed": 0,
  "running": 1,
  "cancelled": 0,
  "success_rate": 80.0
}
```

---

## Error Format
```json
{
  "error": "Error Type",
  "message": "Human-readable description"
}
```

| Status | When |
|--------|------|
| 400 | Invalid request body |
| 401 | Invalid HubSpot token |
| 404 | Scan ID not found |
| 409 | Duplicate scan or wrong state |
| 500 | Unexpected server error |

---

## Complete Workflow Example
```bash
# 1. Start
curl -X POST http://localhost:5200/api/v1/scan/start \
  -H "Content-Type: application/json" \
  -d '{"config": {"scanId": "test-001", "organizationId": "12345678",
       "auth": {"accessToken": "pat-eu1-YOUR-TOKEN-HERE"}}}'

# 2. Poll status
curl http://localhost:5200/api/v1/scan/test-001/status

# 3. Get results
curl "http://localhost:5200/api/v1/scan/test-001/result"

# 4. Clean up
curl -X DELETE http://localhost:5200/api/v1/scan/test-001/remove
```