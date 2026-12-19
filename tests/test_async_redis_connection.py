import asyncio

from app.integrations.async_redis_client import (
    create_async_redis_client,
)


async def main():

    client = create_async_redis_client()

    if client is None:
        print("Redis is disabled")
        return

    try:
        result = await client.ping()

        print("Async Redis connected:", result)

        await client.set(
            "flowpilot:async_test",
            "Async Redis is working",
        )

        value = await client.get("flowpilot:async_test")

        print("Stored value:", value)

        await client.delete("flowpilot:async_test")

    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
