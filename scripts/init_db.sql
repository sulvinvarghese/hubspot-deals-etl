-- HubSpot Deals ETL — Database Initialisation
-- This script runs automatically when the PostgreSQL container first starts.

-- Create the jobs table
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

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_jobs_org_id  ON jobs (organization_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status  ON jobs (status);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs (created_at DESC);

-- Create the job_checkpoints table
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

CREATE INDEX IF NOT EXISTS idx_checkpoints_job_id ON job_checkpoints (job_id);