import redis
from rq import Queue

# Connect to the local Memurai server
redis_connection = redis.Redis(
    host="127.0.0.1",
    port=6379,
    db=0
)

# Create the certificate background queue
certificate_queue = Queue(
    "certificate-jobs",
    connection=redis_connection
)