# job-queue

This project acts as a background job queue built on Python and PostgreSQL. Sometimes some work is too slow to do while a user waits. We all know that a queue lets an app say "do this later" and move on, but the hard part is what happens when things go wrong, a task could fail, or a worker dies halfway through. That's what I wanted to understand and explore deeper.

## How it works

```mermaid
flowchart LR
    Client -->|submit job| API
    API --> DB[(PostgreSQL)]
    W1[Worker 1] <--> DB
    W2[Worker 2] <--> DB
```

1. You submit a job through the API
2. A free worker claims it for a limited time, called a lease
3. While working, it sends heartbeats to extend the lease
4. If the job fails, it's retried after a growing delay
5. If the worker dies, the lease expires and another worker takes over
6. After too many attempts, the job is marked 'dead'

## Running it

```bash
pip install -r requirements.txt
docker compose up -d
uvicorn api:app --reload
python worker.py        #in a second terminal
```

Then open `/docs` on port 8000.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/jobs` | Submit a job |
| GET | `/jobs/{id}` | Check its status and result |
| GET | `/stats` | Count jobs by status |

In addition, there are two demo job types:

```json
{"kind": "add", "payload": {"numbers": [2, 3]}}
{"kind": "sleep", "payload": {"seconds": 10}}
```

## Design decisions

**Used PostgreSQL as the queue.** `FOR UPDATE SKIP LOCKED` lets workers claim different jobs without waiting on each other, with no extra message broker to run.

**Leases and heartbeats.** Long jobs keep their claim whereas abandoned jobs become available again.

**Protection against stale workers.** A worker that was replaced can't overwrite the newer attempt's result.

## Tests

```bash
python -m pytest -v
```

To test stop all workers first. The tests erase the jobs table, so only a development database can be used.

## Benchmark

`python benchmark.py 4` runs 1,000 tiny jobs using 4 threads. This also erases the jobs table.

| Workers | Jobs Per Second Result |
|---|---|
| 1 | 98 |
| 4 | 114 |
| 8 | 117 |

## Current Constraints

- A job can run more than once, so real tasks must be safe to repeat
- Workers currently don't reconnect if the database restarts
- Payloads aren't validated when submitted
- No authentication at the moment
