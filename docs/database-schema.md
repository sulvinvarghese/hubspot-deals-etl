# Database Schema Design — HubSpot Deals ETL

## Overview

The service uses two PostgreSQL database schemas:

1. **`public` schema** — Job management tables managed by SQLAlchemy
2. **`hubspot_deals_{tenant_id}` schema** — Extracted deal data per portal

---

## Schema 1: Job Management (public schema)

### `jobs` Table
```sql
CREATE TABLE IF NOT EXISTS jobs (
    id                  VARCHAR(255) PRIMARY KEY,
    organization_id     VARCHAR(255) NOT NULL,
    job_type            VARCHAR(100) NOT NULL DEFAULT 'hubspot_deals',
    status              VARCHAR(50)  NOT NULL DEFAULT 'pending',
    records_extracted   INTEGER      DEFAULT 0,
    error_message       TEXT,
    config              JSONB,
    created_at          TIMESTAMPTZ  DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  DEFAULT NOW(),
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ
);

CREATE INDEX idx_jobs_org_id  ON jobs (organization_id);
CREATE INDEX idx_jobs_status  ON jobs (status);
CREATE INDEX idx_jobs_created ON jobs (created_at DESC);
```

### `job_checkpoints` Table
```sql
CREATE TABLE IF NOT EXISTS job_checkpoints (
    id                  VARCHAR(255) PRIMARY KEY,
    job_id              VARCHAR(255) NOT NULL,
    phase               VARCHAR(100),
    records_processed   INTEGER      DEFAULT 0,
    cursor              TEXT,
    page_number         INTEGER      DEFAULT 0,
    batch_size          INTEGER      DEFAULT 100,
    checkpoint_data     JSONB,
    created_at          TIMESTAMPTZ  DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  DEFAULT NOW()
);

CREATE INDEX idx_checkpoints_job_id ON job_checkpoints (job_id);
```

---

## Schema 2: Extracted Deals (tenant-isolated)

### Naming Convention
```
hubspot_deals_{organization_id}
```

Examples:
- Portal `12345678` → schema `hubspot_deals_12345678`
- Portal `acme-corp` → schema `hubspot_deals_acme_corp`

### `deals` Table (DLT-managed)
```sql
CREATE TABLE deals (
    id                          VARCHAR(255) PRIMARY KEY,
    created_at                  TIMESTAMPTZ,
    updated_at                  TIMESTAMPTZ,
    archived                    BOOLEAN DEFAULT FALSE,
    dealname                    TEXT,
    amount                      NUMERIC(18, 2),
    dealstage                   VARCHAR(100),
    pipeline                    VARCHAR(100),
    closedate                   TIMESTAMPTZ,
    createdate                  TIMESTAMPTZ,
    hs_lastmodifieddate         TIMESTAMPTZ,
    hubspot_owner_id            VARCHAR(100),
    dealtype                    VARCHAR(100),
    description                 TEXT,
    hs_deal_stage_probability   NUMERIC(5, 4),
    hs_is_closed                BOOLEAN,
    hs_is_closed_won            BOOLEAN,
    num_associated_contacts     INTEGER,
    _extracted_at               TIMESTAMPTZ NOT NULL,
    _scan_id                    VARCHAR(255),
    _tenant_id                  VARCHAR(255),
    _page_number                INTEGER
);
```

### `deal_properties` Table (DLT-managed)
```sql
CREATE TABLE deal_properties (
    name                VARCHAR(255) PRIMARY KEY,
    label               TEXT,
    type                VARCHAR(100),
    field_type          VARCHAR(100),
    group_name          VARCHAR(100),
    description         TEXT,
    archived            BOOLEAN DEFAULT FALSE,
    _extracted_at       TIMESTAMPTZ NOT NULL,
    _scan_id            VARCHAR(255),
    _tenant_id          VARCHAR(255)
);
```

---

## Type Mapping: HubSpot → PostgreSQL

| HubSpot Type | PostgreSQL Type | Notes |
|-------------|-----------------|-------|
| `string` | `TEXT` | General text |
| `number` | `NUMERIC(18,2)` | HubSpot sends numbers as strings |
| `datetime` | `TIMESTAMPTZ` | ISO-8601, UTC |
| `enumeration` | `VARCHAR(100)` | Internal enum value |
| `bool` | `BOOLEAN` | DLT coerces string to bool |

---

## Indexes for Performance
```sql
CREATE INDEX idx_deals_dealstage  ON deals (dealstage);
CREATE INDEX idx_deals_pipeline   ON deals (pipeline);
CREATE INDEX idx_deals_closedate  ON deals (closedate DESC NULLS LAST);
CREATE INDEX idx_deals_createdate ON deals (createdate DESC NULLS LAST);
CREATE INDEX idx_deals_tenant     ON deals (_tenant_id);
CREATE INDEX idx_deals_scan       ON deals (_scan_id);
```

---

## Multi-Tenant Isolation
```
PostgreSQL Database: hubspot_deals_data
│
├── public
│   ├── jobs
│   └── job_checkpoints
│
├── hubspot_deals_12345678 (Portal 12345678)
│   ├── deals
│   └── deal_properties
│
└── hubspot_deals_87654321 (Portal 87654321)
    ├── deals
    └── deal_properties
```

---

## ETL Metadata Fields

| Field | Type | Description |
|-------|------|-------------|
| `_extracted_at` | TIMESTAMPTZ | When the row was extracted |
| `_scan_id` | VARCHAR | The scan job that produced this row |
| `_tenant_id` | VARCHAR | HubSpot Portal ID |
| `_page_number` | INTEGER | Pagination page the record came from |