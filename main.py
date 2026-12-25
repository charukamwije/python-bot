"""Runs the research bot as a web service at /api/messages."""

from pathlib import Path

from aiohttp import web
from microsoft_agents.authentication.msal import MsalConnectionManager
from microsoft_agents.hosting.aiohttp import (
    CloudAdapter,
    jwt_authorization_middleware,
    start_agent_process,
)
from pydantic import ValidationError

from agent_core import create_agent
from ai_client import AzureAnalyst
from config import Settings, load_sdk_configuration
from state import JsonFileStorage
from turn_logging import TurnLogger, configure_logging


CHAT_PAGE = Path(__file__).with_name("index.html")


def create_web_app(
    settings: Settings, sdk_configuration, analyst=None, serve_chat_page: bool = False
) -> web.Application:
    connections = MsalConnectionManager(config=sdk_configuration)
    adapter = CloudAdapter(connection_manager=connections)
    analyst = analyst or AzureAnalyst(settings)
    agent = create_agent(
        JsonFileStorage(settings.state_file),
        connections,
        analyst,
        TurnLogger(settings.log_hash_key),
    )

    async def messages(request: web.Request) -> web.Response:
        try:
            return await start_agent_process(request, agent, adapter)
        except ValidationError:
            return web.json_response({"error": "Invalid activity"}, status=400)

    async def chat_page(_: web.Request) -> web.FileResponse:
        return web.FileResponse(CHAT_PAGE)

    async def close_analyst(_: web.Application) -> None:
        await analyst.close()

    app = web.Application(middlewares=[jwt_authorization_middleware])
    app["agent_configuration"] = sdk_configuration
    app.router.add_post("/api/messages", messages)
    if serve_chat_page:
        app.router.add_get("/", chat_page)
    app.on_cleanup.append(close_analyst)
    return app


def main() -> None:
    settings = Settings.from_env()
    configure_logging()
    sdk_configuration, is_local = load_sdk_configuration()
    # Local mode accepts unauthenticated requests, so never expose it to the network.
    host = "127.0.0.1" if is_local else "0.0.0.0"
    if is_local:
        print(f"Chat page: http://localhost:{settings.port}")
    print(f"Bot endpoint: http://{host}:{settings.port}/api/messages (Ctrl+C to stop)")
    web.run_app(
        create_web_app(settings, sdk_configuration, serve_chat_page=is_local),
        host=host,
        port=settings.port,
        access_log=None,
        print=None,
    )


if __name__ == "__main__":
    main()
