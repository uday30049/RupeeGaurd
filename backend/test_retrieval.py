
import asyncio
import json

from backend.database.mongodb import (
    connect_to_mongodb,
    close_mongodb_connection
)

from backend.services.retrieval_service import retrieve_records


async def main():

    await connect_to_mongodb()

    try:
        test_queries = [
            "assistant",
    "personal knowledge"
        ]

        for query in test_queries:

            print("\n" + "=" * 50)
            print(f"SEARCH QUERY: {query}")

            results = await retrieve_records(query)

            print(f"RESULTS FOUND: {len(results)}")

            print(
                json.dumps(
                    results,
                    indent=4,
                    default=str
                )
            )

    finally:
        await close_mongodb_connection()


if __name__ == "__main__":
    asyncio.run(main())
