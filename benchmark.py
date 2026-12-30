"""measures how quickly the queue processes a thousand tiny jobs"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import queue_ops
from db import connect, init_db
from worker import run_one

def drain(_):
    with connect() as conn:
        while run_one(conn):
            pass

init_db()
workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
with connect() as conn:
    conn.execute("TRUNCATE jobs")  #only use development database
    for _ in range(1000):
        queue_ops.enqueue(conn, "add", {"numbers": [1, 2]})

#only time the processing (not the setup above)
start = time.perf_counter()
with ThreadPoolExecutor(workers) as pool:
    list(pool.map(drain, range(workers)))
print(f"{workers} workers: {1000 / (time.perf_counter() - start):.0f} jobs/sec")