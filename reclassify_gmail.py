
import asyncio
import logging

from backend.database import mongodb
from backend.services.extraction_service import extract_information


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MAX_CONCURRENT = 3


async def reclassify_gmail_records():

    await mongodb.connect_to_mongodb()

    db = mongodb.db

    sources_collection = db["sources"]
    records_collection = db["records"]

    sources = await sources_collection.find({
        "gmail_message_id": {"$exists": True}
    }).to_list(length=None)

    print(f"\nFound {len(sources)} Gmail sources.\n")

    semaphore = asyncio.Semaphore(MAX_CONCURRENT)

    results = {
        "updated": 0,
        "skipped": 0,
        "failed": 0
    }

    async def process_source(source):

        async with semaphore:

            source_id = source["_id"]
            content = source.get("content", "")

            if not content or not content.strip():

                logger.warning(
                    "Skipping source %s: no content.",
                    source_id
                )

                results["skipped"] += 1
                return

            try:

                # Support both historical string IDs
                # and MongoDB ObjectId references.
                record = await records_collection.find_one({
                    "source_id": {
                        "$in": [
                            source_id,
                            str(source_id)
                        ]
                    }
                })

                if not record:

                    logger.warning(
                        "No record found for Gmail source %s.",
                        source_id
                    )

                    results["skipped"] += 1
                    return

                extracted = await extract_information(content)

                update_data = {
                    "type": extracted["type"],
                    "title": extracted["title"],
                    "status": extracted["status"],
                    "attributes": extracted["attributes"],
                    "uncertain_fields": extracted["uncertain_fields"]
                }

                await records_collection.update_one(
                    {"_id": record["_id"]},
                    {"$set": update_data}
                )

                results["updated"] += 1

                logger.info(
                    "Updated: %s | Category: %s | Importance: %s",
                    extracted["title"],
                    extracted["attributes"].get("event_category"),
                    extracted["attributes"].get("importance")
                )

            except Exception:

                results["failed"] += 1

                logger.exception(
                    "Failed to reclassify source %s",
                    source_id
                )

    try:

        await asyncio.gather(
            *(process_source(source) for source in sources)
        )

        print("\n========== RECLASSIFICATION SUMMARY ==========")
        print(f"Total Gmail sources: {len(sources)}")
        print(f"Updated: {results['updated']}")
        print(f"Skipped: {results['skipped']}")
        print(f"Failed: {results['failed']}")
        print("===============================================\n")

    finally:
        await mongodb.close_mongodb_connection()


if __name__ == "__main__":
    asyncio.run(reclassify_gmail_records())
