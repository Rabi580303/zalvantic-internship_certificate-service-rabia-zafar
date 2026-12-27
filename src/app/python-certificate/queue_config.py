
import os
import redis
from rq import Queue


# Connect to Redis or local Memurai
redis_connection = redis.Redis(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    db=0
)

# Create the certificate background queue
certificate_queue = Queue(
    "certificate-jobs",
    connection=redis_connection
)
