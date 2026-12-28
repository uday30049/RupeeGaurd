
import asyncio
import json

from backend.database.mongodb import (
    connect_to_mongodb,
    close_mongodb_connection
)

from backend.services.qa_service import answer_question


async def main():

    await connect_to_mongodb()

    try:
        questions = [
            "What do you know about my personal knowledge assistant?",
            "How much did I pay for my laptop?"
        ]

        for question in questions:

            print("\n" + "=" * 60)
            print("QUESTION:", question)

            result = await answer_question(question)

            print("\nANSWER:")
            print(result["answer"])

            print("\nSOURCES:")
            print(
                json.dumps(
                    result["sources"],
                    indent=4
                )
            )

    finally:
        await close_mongodb_connection()


if __name__ == "__main__":
    asyncio.run(main())
