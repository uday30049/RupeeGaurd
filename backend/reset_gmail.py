
import asyncio

from backend.database import mongodb


async def reset_gmail_sync():
    await mongodb.connect_to_mongodb()

    try:
        db = mongodb.db

        print("\nStarting Gmail data cleanup...\n")

        # 1. Find all Gmail-imported sources.
        gmail_sources = await db["sources"].find(
            {
                "gmail_message_id": {
                    "$exists": True,
                    "$ne": None
                }
            },
            {"_id": 1}
        ).to_list(length=None)

        source_ids = [
            source["_id"]
            for source in gmail_sources
        ]

        print(f"Gmail sources found: {len(source_ids)}")

        if not source_ids:
            print("No Gmail imports found. Nothing to delete.")
            return

        # 2. Find records linked to those Gmail sources.
        # Handle both ObjectId and string source IDs because
        # older imports may have stored IDs as strings.
        source_id_values = []

        for source_id in source_ids:
            source_id_values.append(source_id)
            source_id_values.append(str(source_id))

        gmail_records = await db["records"].find(
            {
                "source_id": {
                    "$in": source_id_values
                }
            },
            {"_id": 1}
        ).to_list(length=None)

        record_ids = [
            record["_id"]
            for record in gmail_records
        ]

        record_id_values = []

        for record_id in record_ids:
            record_id_values.append(record_id)
            record_id_values.append(str(record_id))

        print(f"Linked records found: {len(record_ids)}")

        # 3. Delete actions linked to those records.
        actions_deleted = 0

        if record_ids:
            actions_result = await db["actions"].delete_many(
                {
                    "$or": [
                        {
                            "source_record_id": {
                                "$in": record_id_values
                            }
                        },
                        {
                            "record_id": {
                                "$in": record_id_values
                            }
                        }
                    ]
                }
            )

            actions_deleted = actions_result.deleted_count

        print(f"Actions deleted: {actions_deleted}")

        # 4. Delete relationships linked to those records.
        relationships_deleted = 0

        if record_ids:
            relationships_result = await db["relationships"].delete_many(
                {
                    "$or": [
                        {
                            "record_a_id": {
                                "$in": record_id_values
                            }
                        },
                        {
                            "record_b_id": {
                                "$in": record_id_values
                            }
                        }
                    ]
                }
            )

            relationships_deleted = relationships_result.deleted_count

        print(f"Relationships deleted: {relationships_deleted}")

        # 5. Delete the linked records.
        records_result = await db["records"].delete_many(
            {
                "_id": {
                    "$in": record_ids
                }
            }
        )

        print(f"Records deleted: {records_result.deleted_count}")

        # 6. Delete the Gmail source documents.
        sources_result = await db["sources"].delete_many(
            {
                "_id": {
                    "$in": source_ids
                }
            }
        )

        print(f"Gmail sources deleted: {sources_result.deleted_count}")

        print("\nGmail cleanup completed successfully.")

        print("\nPreserved:")
        print("- Manually created notes and their records")
        print("- Non-Gmail uploaded sources")
        print("- Gmail OAuth connection")
        print("- Actual emails in your Gmail account")

    finally:
        await mongodb.close_mongodb_connection()


if __name__ == "__main__":
    asyncio.run(reset_gmail_sync())
