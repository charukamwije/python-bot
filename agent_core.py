from openai import AsyncAzureOpenAI
from config import (
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_API_VERSION,
    AZURE_OPENAI_DEPLOYMENT,
)
from state import BotState

class PythonBot:
    def __init__(self):
        self.client = AsyncAzureOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            api_version=AZURE_OPENAI_API_VERSION,
        )
        self.deployment = AZURE_OPENAI_DEPLOYMENT
        self.state = BotState()

    async def process_message(self, message, user_id="local"):
        self.state.add_user_message(user_id, message)
        response = await self.client.chat.completions.create(
            model=self.deployment,
            messages=[
                {"role": "system", "content": "You are a helpful Python assistant."},
                *self.state.get_history(user_id),
            ],
        )
        reply = response.choices[0].message.content or ""
        self.state.add_assistant_message(user_id, reply)
        return reply
