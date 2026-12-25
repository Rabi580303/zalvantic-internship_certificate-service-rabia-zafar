
from rq import SimpleWorker
from queue_config import redis_connection, certificate_queue


if __name__ == "__main__":
    print("Certificate worker is starting...", flush=True)

    worker = SimpleWorker(
        [certificate_queue],
        connection=redis_connection
    )

    worker.work()
