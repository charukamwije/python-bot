"""Settings, all read from environment variables (or a local .env file)."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv
from microsoft_agents.activity.config import Configuration, load_configuration_from_env

CONNECTION_PREFIX = "CONNECTIONS__SERVICE_CONNECTION__SETTINGS__"


@dataclass(frozen=True)
class Settings:
    azure_endpoint: str = ""
    azure_api_key: str = field(default="", repr=False)  # never shown if printed
    azure_api_version: str = ""
    azure_deployment: str = ""
    log_hash_key: str = field(default="", repr=False)
    state_file: str = ".data/state.json"
    port: int = 3978

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", ""),
            azure_api_key=os.getenv("AZURE_OPENAI_API_KEY", ""),
            azure_api_version=os.getenv("AZURE_OPENAI_API_VERSION", ""),
            azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT", ""),
            log_hash_key=os.getenv("LOG_HASH_KEY", ""),
            state_file=os.getenv("STATE_FILE", ".data/state.json"),
            port=int(os.getenv("PORT", "3978")),
        )

    def missing_azure_settings(self) -> list[str]:
        values = {
            "AZURE_OPENAI_ENDPOINT": self.azure_endpoint,
            "AZURE_OPENAI_API_KEY": self.azure_api_key,
            "AZURE_OPENAI_API_VERSION": self.azure_api_version,
            "AZURE_OPENAI_DEPLOYMENT": self.azure_deployment,
        }
        return [name for name, value in values.items() if not value]


def load_sdk_configuration(env=None) -> tuple[Configuration, bool]:
    """Return the Agents SDK configuration and whether this is a local run.

    With no bot credentials, unauthenticated requests are allowed so that a test
    client can connect. main.py then listens on localhost only.
    """
    env = dict(os.environ if env is None else env)
    is_local = not any(
        key.upper() == CONNECTION_PREFIX + "CLIENTID" and value
        for key, value in env.items()
    )
    if is_local:
        env = {
            key: value
            for key, value in env.items()
            if not key.upper().startswith("CONNECTIONS__")
        }
        env[CONNECTION_PREFIX + "ANONYMOUS_ALLOWED"] = "true"
    return load_configuration_from_env(env), is_local
