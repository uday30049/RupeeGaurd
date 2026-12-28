
import asyncio
import json

from backend.services.extraction_service import extract_information


TEST_CASES = [
    {
        "name": "Movie booking confirmation (already paid)",
        "content": """
        Your booking for Irandu Vaanam is confirmed.
        4 tickets booked for December 25, 2026 at 7:15 PM.
        Total amount: Rs. 876.80. Payment successful.
        """
    },
    {
        "name": "LinkedIn job opportunity",
        "content": """
        A new job opportunity matches your profile.
        Software Engineer at PayPal.
        Apply before January 15, 2027.
        """
    },
    {
        "name": "Service memory-limit alert",
        "content": """
        Your RupeeGuard web service exceeded its memory limit.
        The service was automatically restarted.
        Please investigate the issue to prevent recurrence.
        """
    },
    {
        "name": "Explicitly pending payment",
        "content": """
        Your invoice payment is still pending.
        Amount due: Rs. 5,000.
        Please complete the payment before January 5, 2027.
        """
    }
]


async def main():
    for test in TEST_CASES:
        print("\n" + "=" * 65)
        print(f"TEST: {test['name']}")
        print("=" * 65)

        try:
            result = await extract_information(test["content"])
            attributes = result.get("attributes", {})

            print(json.dumps({
                "type": result.get("type"),
                "title": result.get("title"),
                "event_category": attributes.get("event_category"),
                "importance": attributes.get("importance"),
                "requires_action": attributes.get("requires_action"),
                "action_status": attributes.get("action_status"),
                "event_date": attributes.get("event_date"),
                "deadline": attributes.get("deadline")
            }, indent=4))

        except Exception as error:
            print(f"FAILED: {error}")


if __name__ == "__main__":
    asyncio.run(main())
