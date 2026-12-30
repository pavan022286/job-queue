"""Core queue operations"""
from psycopg.types.json import Jsonb

def enqueue(conn, kind, payload, max_attempts=3):
    return conn.execute(
        "INSERT INTO jobs (kind, payload, max_attempts) VALUES (%s, %s, %s) RETURNING *",
        (kind, Jsonb(payload), max_attempts)).fetchone()

def claim(conn, lease=30):
    """take the next available job holding it for an amount of 'lease' seconds"""
    #jobs in which worker vanished on the last attempt are given up on
    conn.execute("""
        UPDATE jobs SET status = 'dead', error = 'lease expired'
        WHERE status = 'running' AND locked_until < now() AND attempts >= max_attempts""")
    #SKIP LOCKED lets many workers claim at once without taking the same row
    return conn.execute("""
        UPDATE jobs SET status = 'running', attempts = attempts + 1,
               locked_until = now() + make_interval(secs => %s)
        WHERE id = (
            SELECT id FROM jobs
            WHERE (status = 'queued' AND run_at <= now())
               OR (status = 'running' AND locked_until < now())
            ORDER BY run_at, id
            FOR UPDATE SKIP LOCKED
            LIMIT 1)
        RETURNING *""", (lease,)).fetchone()

#the attempts check stops a slow, replaced worker from overwriting newer work
OWNED = "id = %s AND attempts = %s AND status = 'running'"

def heartbeat(conn, job, lease=30):
    """this extends the lease on a job that's still being worked on"""
    return conn.execute(
        f"UPDATE jobs SET locked_until = now() + make_interval(secs => %s) WHERE {OWNED}",
        (lease, job["id"], job["attempts"])).rowcount == 1

def complete(conn, job, result):
    return conn.execute(
        f"UPDATE jobs SET status = 'done', result = %s, error = NULL WHERE {OWNED}",
        (Jsonb(result), job["id"], job["attempts"])).rowcount == 1

def fail(conn, job, error, base_delay=2):
    """schedules a retry, or gives up if there are no attempts left"""
    dead = job["attempts"] >= job["max_attempts"]
    delay = base_delay * 2 ** (job["attempts"] - 1)  #shows exponential backoff, 2s, 4s, 8s, and so forth
    return conn.execute(
        f"""UPDATE jobs SET status = %s, error = %s,
            run_at = now() + make_interval(secs => %s) WHERE {OWNED}""",
        ("dead" if dead else "queued", error, delay, job["id"], job["attempts"])).rowcount == 1