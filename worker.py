"""worker process which claims jobs and runs them"""
import threading
import time

import queue_ops
from db import connect, init_db

def add(payload):
    return {"sum": sum(payload["numbers"])}

def sleep(payload):
    #this stands in for slow work which is handy for testing crash recovery
    time.sleep(payload["seconds"])
    return {"slept": payload["seconds"]}

#to add new job type, write a function and register it here (also need to add in api.py)
HANDLERS = {"add": add, "sleep": sleep}

def keep_alive(job, stop, lease):
    #uses its own connection because it runs in a separate thread
    with connect() as conn:
        while not stop.wait(lease / 3):
            queue_ops.heartbeat(conn, job, lease)

def run_one(conn, lease=30):
    """process one job, returns False if there was nothing to do"""
    job = queue_ops.claim(conn, lease)
    if job is None:
        return False
    stop = threading.Event()
    beat = threading.Thread(target=keep_alive, args=(job, stop, lease), daemon=True)
    beat.start()
    try:
        result = HANDLERS[job["kind"]](job["payload"])
    except Exception as exc:
        #one bad job shouldn't crash the worker
        queue_ops.fail(conn, job, repr(exc))
    else:
        queue_ops.complete(conn, job, result)
    finally:
        stop.set()
        beat.join()
    return True

if __name__ == "__main__":
    init_db()
    with connect() as conn:
        print("Worker started")
        while True:
            if not run_one(conn):
                time.sleep(0.5)  #nothing queued so wait a bit