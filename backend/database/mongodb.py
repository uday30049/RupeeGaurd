
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import AsyncMongoClient


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE)

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "rupeeguard")

client = None
db = None


async def connect_to_mongodb():
    global client, db

    if not MONGODB_URI:
        raise ValueError(
            f"MONGODB_URI is missing. Checked: {ENV_FILE}"
        )

    client = AsyncMongoClient(MONGODB_URI)

    await client.admin.command("ping")

    db = client[MONGODB_DATABASE]

    print(f"Connected to MongoDB database: {MONGODB_DATABASE}")


async def close_mongodb_connection():
    global client, db

    if client:
        await client.close()
        client = None
        db = None
        print("MongoDB connection closed.")
