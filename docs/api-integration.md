# HubSpot CRM API v3 — Deals Integration Documentation

## Overview

This service integrates with the **HubSpot CRM API v3** to extract deal 
records and their properties into a PostgreSQL data warehouse using the 
DLT (Data Load Tool) pipeline framework.

- **API Version:** CRM API v3
- **Base URL:** `https://api.hubapi.com`
- **Authentication:** Private App Access Tokens (Bearer token)
- **Data Format:** JSON
- **Rate Limit:** 150 requests per 10 seconds (standard tier)

---

## Authentication

### Private App Access Token

HubSpot Private Apps are the recommended authentication method. They 
provide scoped, revocable access tokens without requiring OAuth.

#### Setup Steps
1. Log into your HubSpot account
2. Navigate to **Settings → Integrations → Private Apps**
3. Click **Create a private app**
4. Name it: `DLT Deals Extractor`
5. Under **Scopes**, enable: `crm.objects.deals.read`
6. Click **Create app** and copy the generated **Access Token**

#### Token Format
```
pat-na1-xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

#### Usage in API Requests
```
Authorization: Bearer pat-na1-your-token-here
```

#### Security Notes
- Tokens never expire but can be manually revoked
- **Never commit tokens to version control**
- This service accepts tokens per-request to support multi-tenant use

---

## Deals Endpoint

### List Deals
```
GET https://api.hubapi.com/crm/v3/objects/deals
```

#### Query Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `limit` | integer | No | Records per page. Max: **100**. Default: 10 |
| `after` | string | No | Pagination cursor from previous response |
| `properties` | string | No | Comma-separated list of property names |
| `archived` | boolean | No | Include archived deals. Default: `false` |

#### Example Request
```bash
curl -X GET \
  "https://api.hubapi.com/crm/v3/objects/deals?limit=100&properties=dealname,amount,dealstage,closedate" \
  -H "Authorization: Bearer pat-na1-your-token" \
  -H "Content-Type: application/json"
```

---

### Get Deal Properties Schema
```
GET https://api.hubapi.com/crm/v3/properties/deals
```

Returns all available property definitions for deals.
Called at the start of extraction to discover valid field names.

---

## Response Structure

### Deals List Response
```json
{
  "results": [
    {
      "id": "12345678",
      "properties": {
        "dealname": "Acme Corp Enterprise Deal",
        "amount": "50000",
        "dealstage": "closedwon",
        "pipeline": "default",
        "closedate": "2025-03-31T00:00:00.000Z",
        "createdate": "2025-01-15T09:30:00.000Z",
        "hs_lastmodifieddate": "2025-02-01T14:22:11.000Z",
        "hubspot_owner_id": "98765",
        "dealtype": "newbusiness",
        "hs_is_closed_won": "true"
      },
      "createdAt": "2025-01-15T09:30:00.000Z",
      "updatedAt": "2025-02-01T14:22:11.000Z",
      "archived": false
    }
  ],
  "paging": {
    "next": {
      "after": "NTI1Cg%3D%3D",
      "link": "https://api.hubapi.com/crm/v3/objects/deals?after=NTI1Cg%3D%3D"
    }
  }
}
```

---

## Available Deal Properties

| Property Name | Type | Description |
|--------------|------|-------------|
| `dealname` | string | Name of the deal |
| `amount` | number | Deal value (currency) |
| `dealstage` | enumeration | Current pipeline stage |
| `pipeline` | enumeration | Pipeline the deal belongs to |
| `closedate` | datetime | Expected or actual close date |
| `createdate` | datetime | When the deal was created |
| `hs_lastmodifieddate` | datetime | Last modification timestamp |
| `hubspot_owner_id` | string | ID of the assigned owner |
| `dealtype` | enumeration | newbusiness or existingbusiness |
| `description` | string | Deal description/notes |
| `hs_is_closed` | boolean | Whether deal is closed |
| `hs_is_closed_won` | boolean | Whether deal is closed-won |
| `hs_deal_stage_probability` | number | Win probability (0-1) |
| `num_associated_contacts` | number | Number of linked contacts |

---

## Common Deal Stages

| Stage ID | Label |
|----------|-------|
| `appointmentscheduled` | Appointment Scheduled |
| `qualifiedtobuy` | Qualified to Buy |
| `presentationscheduled` | Presentation Scheduled |
| `contractsent` | Contract Sent |
| `closedwon` | Closed Won |
| `closedlost` | Closed Lost |

---

## Pagination Strategy

HubSpot uses **cursor-based pagination** via the `after` parameter:
```
Page 1: GET /crm/v3/objects/deals?limit=100
        → response includes paging.next.after = "cursor_token"

Page 2: GET /crm/v3/objects/deals?limit=100&after=cursor_token
        → response includes next cursor or no paging (last page)
```

Checkpoints save the cursor every 10 pages for resume support.

---

## Rate Limits

| Tier | Limit |
|------|-------|
| Standard (Private Apps) | 150 requests / 10 seconds |
| Daily limit | 1,000,000 requests |

### Rate Limit Response Headers
```
X-HubSpot-RateLimit-Daily: 1000000
X-HubSpot-RateLimit-Daily-Remaining: 999850
X-HubSpot-RateLimit-Max: 150
X-HubSpot-RateLimit-Remaining: 148
```

### Handling 429 Errors
This service automatically detects 429 responses, sleeps the required 
duration, then retries up to 3 times with exponential backoff.

---

## Error Handling

| HTTP Status | Meaning | Service Response |
|-------------|---------|-----------------|
| 200 OK | Success | Records yielded to DLT |
| 401 Unauthorized | Invalid token | Job fails with auth error |
| 403 Forbidden | Insufficient scopes | Job fails with permission error |
| 429 Too Many Requests | Rate limited | Auto-retry with backoff |
| 500 Server Error | HubSpot error | Retry 3x then fail |