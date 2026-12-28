
import os
import httpx
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = "gemini-3.8-flash"

url = (
    f"https://generativelanguage.googleapis.com/"
    f"v1beta/models/{MODEL}:generateContent"
)

headers = {
    "x-goog-api-key": API_KEY,
    "Content-Type": "application/json"
}

payload = {
    "contents": [
        {
            "parts": [
                {"text": "Reply with only: Gemini is working"}
            ]
        }
    ],
    "generationConfig": {
        "maxOutputTokens": 50
    }
}

try:
    print("Sending request to Gemini...")

    with httpx.Client(
        timeout=httpx.Timeout(120.0, connect=20.0)
    ) as client:
        response = client.post(
            url,
            headers=headers,
            json=payload
        )

    print("HTTP STATUS:", response.status_code)
    print("RESPONSE:", response.text)

except httpx.ConnectTimeout:
    print("CONNECTION TIMEOUT: Could not connect to Gemini.")

except httpx.ReadTimeout:
    print("READ TIMEOUT: Connected, but Gemini did not respond in time.")

except httpx.RequestError as error:
    print("NETWORK ERROR:", repr(error))
