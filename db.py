"""Database connection and schema"""
import os

import psycopg
from psycopg.rows import dict_row

URL = os.getenv("DATABASE_URL", "postgresql://jobq:jobq@localhost:5432/jobq")

#represents the job lifecycle: queued -> running -> done, or dead after too many failures
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id BIGSERIAL PRIMARY KEY,
    kind TEXT NOT NULL,
    payload JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'running', 'done', 'dead')),
    attempts INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 3,
    run_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    locked_until TIMESTAMPTZ,
    result JSONB,
    error TEXT
);
-- partial index for finished jobs don't need to be searched
CREATE INDEX IF NOT EXISTS jobs_pending ON jobs (run_at) WHERE status IN ('queued', 'running');
"""

def connect():
    #returns a database connection with autocommit enabled and dict based rows
    return psycopg.connect(URL, autocommit=True, row_factory=dict_row)

def init_db():
    #create table and index if they aren't there yet 
    with connect() as conn:
        conn.execute(SCHEMA)