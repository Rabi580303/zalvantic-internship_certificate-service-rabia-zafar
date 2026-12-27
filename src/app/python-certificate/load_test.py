import asyncio
import time
import httpx

URL = "http://localhost:8000/verify/Vq6XZVCBbiFkzJi4PNX00Q"
TOTAL_REQUESTS = 20
CONCURRENCY = 5


async def main():
    limits = httpx.Limits(
        max_connections=CONCURRENCY,
        max_keepalive_connections=CONCURRENCY
    )

    async with httpx.AsyncClient(
        limits=limits,
        timeout=30
    ) as client:

        semaphore = asyncio.Semaphore(CONCURRENCY)

        async def send_request():
            async with semaphore:
                start = time.perf_counter()
                response = await client.get(URL)
                duration = time.perf_counter() - start
                return response.status_code, duration

        start_time = time.perf_counter()
        results = await asyncio.gather(
            *(send_request() for _ in range(TOTAL_REQUESTS))
        )
        total_time = time.perf_counter() - start_time

    successful = sum(1 for status, _ in results if status == 200)
    failed = TOTAL_REQUESTS - successful
    average_time = sum(duration for _, duration in results) / TOTAL_REQUESTS

    print("LOAD TEST RESULTS")
    print("-----------------")
    print("Total requests:", TOTAL_REQUESTS)
    print("Successful:", successful)
    print("Failed:", failed)
    print("Average response time:", round(average_time, 4), "seconds")
    print("Total test time:", round(total_time, 4), "seconds")


if __name__ == "__main__":
    asyncio.run(main())
