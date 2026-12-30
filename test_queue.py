import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

import queue_ops
from api import app
from db import connect, init_db
from worker import run_one

@pytest.fixture
def conn():
    #can only use development database since this empties jobs table.
    init_db()
    with connect() as c:
        c.execute("TRUNCATE jobs RESTART IDENTITY")
        yield c

def get(conn, job):
    return conn.execute("SELECT * FROM jobs WHERE id = %s", (job["id"],)).fetchone()

def test_api_to_worker(conn):
    with TestClient(app) as client:
        job = client.post("/jobs", json={"kind": "add", "payload": {"numbers": [2, 3]}}).json()
        assert run_one(conn)
        assert client.get(f"/jobs/{job['id']}").json()["result"] == {"sum": 5}

def test_no_job_claimed_twice(conn):
    for _ in range(100):
        queue_ops.enqueue(conn, "add", {"numbers": []})

    def drain(_):
        ids = []
        with connect() as c:
            while job := queue_ops.claim(c):
                ids.append(job["id"])
        return ids

    #8 threads compete for the same 100 jobs
    with ThreadPoolExecutor(8) as pool:
        ids = [i for part in pool.map(drain, range(8)) for i in part]
    assert len(ids) == len(set(ids)) == 100

def test_retries_then_dead(conn):
    job = queue_ops.enqueue(conn, "add", {}, max_attempts=2)  #this is missing "numbers" so it fails
    run_one(conn)
    assert get(conn, job)["status"] == "queued"
    assert not run_one(conn)  # still backing off
    conn.execute("UPDATE jobs SET run_at = now()")  #skip the wait
    run_one(conn)
    assert get(conn, job)["status"] == "dead"

def test_crashed_worker_is_recovered(conn):
    job = queue_ops.enqueue(conn, "add", {"numbers": [1]})
    old = queue_ops.claim(conn, lease=0.1)  #this worker "crashes"
    time.sleep(0.2)
    new = queue_ops.claim(conn)
    assert new["id"] == job["id"] and new["attempts"] == 2
    assert not queue_ops.complete(conn, old, {"sum": 0})  #stale worker is rejected
    assert queue_ops.complete(conn, new, {"sum": 1})

def test_heartbeat_keeps_long_job(conn):
    #the job takes longer than its lease so only heartbeats keep it claimed
    job = queue_ops.enqueue(conn, "sleep", {"seconds": 2})
    with ThreadPoolExecutor(1) as pool, connect() as other:
        running = pool.submit(run_one, conn, 0.6)
        time.sleep(1.4)
        assert queue_ops.claim(other) is None
        running.result()
    assert get(conn, job)["status"] == "done"