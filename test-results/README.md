# Test Results

## Screenshots

| # | Screenshot | Description |
|---|-----------|-------------|
| 1 | health_check.png | GET /health showing status: healthy |
| 2 | scan_start.png | POST /scan/start showing status: running |
| 3 | scan_status.png | GET /scan/status showing status: completed |
| 4 | scan_results.png | GET /scan/result showing all 5 deals |
| 5 | swagger_ui.png | Swagger UI showing all endpoints |
| 6 | docker_ps.png | Docker containers running |

## Test Deal Records

| # | Deal Name | Stage | Amount | HubSpot Deal ID |
|---|-----------|-------|--------|-----------------|
| 1 | Test Deal Alpha | appointmentscheduled | $5,000 | 475571885280 |
| 2 | Test Deal Beta | qualifiedtobuy | $25,000 | 475463296241 |
| 3 | Test Deal Gamma | presentationscheduled | $50,000 | 475471215847 |
| 4 | Test Deal Delta | closedwon | $75,000 | 475571885303 |
| 5 | Test Deal Epsilon | closedlost | $100,000 | 475571886270 |

## Portal Information
- **HubSpot Portal ID:** 147850190
- **App Name:** DLT Deals Extractor
- **Scope:** crm.objects.deals.read
- **Access Token:** pat-eu1-YOUR-TOKEN-HERE

## Docker Logs
- See `docker_logs.txt` for full service logs
```

---
