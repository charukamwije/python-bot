import asyncio
from agent_core import PythonBot

async def main():
    bot = PythonBot()
    print("PythonBot is ready. Type 'exit' to quit.")
    while True:
        user_input = input("You: ")
        if user_input.strip().lower() == "exit":
            print("Goodbye!")
            break
        response = await bot.process_message(user_input)
        print(f"Bot: {response}")

if __name__ == "__main__":
    asyncio.run(main())
