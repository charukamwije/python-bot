"""Terminal test client. Start main.py first, then run this in a second terminal."""

import argparse
import asyncio
import uuid

import aiohttp


async def send(session, url: str, text: str, user: str, conversation: str) -> list[str]:
    activity = {
        "type": "message",
        "id": str(uuid.uuid4()),
        "text": text,
        "channelId": "test",
        "serviceUrl": "http://localhost",
        "from": {"id": user},
        "recipient": {"id": "research-bot"},
        "conversation": {"id": conversation},
        "deliveryMode": "expectReplies",  # return replies in the HTTP response
    }
    async with session.post(url, json=activity) as response:
        response.raise_for_status()
        body = await response.json()
    return [item["text"] for item in body["activities"] if item["type"] == "message"]


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:3978/api/messages")
    parser.add_argument("--user", default="analyst-1")
    args = parser.parse_args()
    conversation = str(uuid.uuid4())  # each run is a new conversation

    print("Say 'hello' to begin. Type 'exit' to quit.")
    timeout = aiohttp.ClientTimeout(total=90)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        while True:
            try:
                text = input("\nYou: ").strip()
            except EOFError:
                break
            if text.lower() == "exit":
                break
            try:
                for reply in await send(session, args.url, text, args.user, conversation):
                    print(f"\nBot: {reply}")
            except (aiohttp.ClientError, TimeoutError) as error:
                print(f"Couldn't reach the bot ({type(error).__name__}). Is main.py running?")


if __name__ == "__main__":
    asyncio.run(main())
