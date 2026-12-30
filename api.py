"""the HTTP API for submitting and checking jobs"""
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import queue_ops
from db import connect, init_db

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title="Job Queue", lifespan=lifespan)

class NewJob(BaseModel):
    kind: Literal["add", "sleep"]
    payload: dict
    max_attempts: int = Field(default=3, ge=1, le=10)

@app.post("/jobs", status_code=201)
def submit(body: NewJob):
    with connect() as conn:
        return queue_ops.enqueue(conn, body.kind, body.payload, body.max_attempts)

@app.get("/jobs/{job_id}")
def get_job(job_id: int):
    with connect() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,)).fetchone()
    if job is None:
        raise HTTPException(404, "Job not found")
    return job

@app.get("/stats")
def stats():
    """number of jobs in each status"""
    with connect() as conn:
        rows = conn.execute("SELECT status, count(*) AS n FROM jobs GROUP BY status").fetchall()
    return {r["status"]: r["n"] for r in rows}