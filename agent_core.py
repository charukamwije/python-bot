"""Builds the AgentApplication and routes each activity to a handler."""

import logging
import re

from microsoft_agents.hosting.core import (
    AgentApplication,
    ApplicationOptions,
    Storage,
    TurnContext,
    TurnState,
)
from microsoft_agents.hosting.core.authorization import Connections

import state as keys
from ai_client import AzureAnalyst
from turn_logging import TurnLogger
from validation import InvalidInput, parse_choice
from workflows import (
    ANALYSIS_PARAMETERS,
    DATA_COLLECTION,
    FORMAT_QUESTION,
    FORMATS,
    REPORT_GENERATION,
    AnalysisParameters,
    DataCollection,
    ReportGeneration,
    handle_answer,
)

logger = logging.getLogger("research_bot.app")

MENU = (
    f"1. `{DATA_COLLECTION}`: company, topic and timeframe\n"
    f"2. `{ANALYSIS_PARAMETERS}`: trend, comparison or summary\n"
    f"3. `{REPORT_GENERATION}`: create the report\n\n"
    "You can also type `status`, `set format`, `cancel` or `help`."
)
MENU_CHOICES = {DATA_COLLECTION: {"1"}, ANALYSIS_PARAMETERS: {"2"}, REPORT_GENERATION: {"3"}}


def command(*phrases: str) -> re.Pattern[str]:
    """Match a whole message, ignoring case, outer spaces and end punctuation."""
    return re.compile(rf"\s*(?:{'|'.join(phrases)})\s*[.!]*\s*", re.IGNORECASE)


def create_agent(
    storage: Storage,
    connections: Connections,
    analyst: AzureAnalyst,
    turn_logger: TurnLogger,
) -> AgentApplication[TurnState]:
    app = AgentApplication[TurnState](
        ApplicationOptions(storage=storage), connection_manager=connections
    )
    data_collection = DataCollection()
    analysis_parameters = AnalysisParameters()
    report_generation = ReportGeneration(
        analyst, turn_logger, (data_collection, analysis_parameters)
    )
    workflows = {
        workflow.name: workflow
        for workflow in (data_collection, analysis_parameters, report_generation)
    }

    def current_step(state: TurnState):
        active = state.get_value(keys.ACTIVE)
        return (workflows[active["workflow"]], active["step"]) if active else (None, None)

    # --- Turn lifecycle: runs once per activity, before any handler ---

    app.before_turn(turn_logger.before_turn)

    @app.before_turn
    async def capture_input(context: TurnContext, state: TurnState) -> bool:
        state.set_value(keys.TURN_INPUT, (context.activity.text or "").strip())
        return True

    # --- The three workflows ---

    @app.message(command(DATA_COLLECTION))
    async def on_data_collection(context: TurnContext, state: TurnState):
        await data_collection.start(context, state)

    @app.message(command(ANALYSIS_PARAMETERS))
    async def on_analysis_parameters(context: TurnContext, state: TurnState):
        await analysis_parameters.start(context, state)

    @app.message(command(REPORT_GENERATION))
    async def on_report_generation(context: TurnContext, state: TurnState):
        await report_generation.start(context, state)

    # --- Commands that work at any time ---

    @app.message(command("hello", "hi", "hey"))
    async def on_hello(context: TurnContext, state: TurnState):
        workflow, step = current_step(state)
        follow_up = f"Let's carry on.\n\n{workflow.question(step)}" if workflow else MENU
        await context.send_activity(f"Hello! I'm your research assistant.\n\n{follow_up}")

    @app.message(command("help", "menu"))
    async def on_help(context: TurnContext, state: TurnState):
        await context.send_activity(f"Here's what I can do:\n\n{MENU}")

    @app.message(command("cancel", "stop"))
    async def on_cancel(context: TurnContext, state: TurnState):
        state.delete_value(keys.ACTIVE)
        await context.send_activity(f"Stopped. Your saved answers are kept.\n\n{MENU}")

    @app.message(command("status"))
    async def on_status(context: TurnContext, state: TurnState):
        research = state.get_value(keys.RESEARCH) or {}
        timeframe = research.get("timeframe")
        dates = f"{timeframe['start']} to {timeframe['end']}" if timeframe else "not set"
        await context.send_activity(
            f"- Company: {research.get('company', 'not set')}\n"
            f"- Topic: {research.get('topic', 'not set')}\n"
            f"- Timeframe: {dates}\n"
            f"- Analysis type: {state.get_value(keys.ANALYSIS_TYPE) or 'not set'}\n"
            f"- Preferred format: {state.get_value(keys.USER_FORMAT) or 'not set'}"
        )

    @app.message(command(r"set format(?:\s+.*)?"))
    async def on_set_format(context: TurnContext, state: TurnState):
        requested = state.get_value(keys.TURN_INPUT)[len("set format"):]
        try:
            choice = parse_choice(requested, FORMATS)
        except InvalidInput:
            await context.send_activity(
                f"{FORMAT_QUESTION}\n\nType `set format pdf` or `set format spreadsheet`."
            )
            return
        state.set_value(keys.USER_FORMAT, choice)
        await context.send_activity(f"I'll remember that you prefer **{choice}**.")

    # --- Everything else ---

    @app.message()  # matches any text, and always ranks last
    async def on_other_message(context: TurnContext, state: TurnState):
        workflow, step = current_step(state)
        if workflow:
            await handle_answer(context, state, workflow, step)
            return
        try:
            choice = parse_choice(state.get_value(keys.TURN_INPUT), MENU_CHOICES)
        except InvalidInput:
            await context.send_activity(f"I didn't understand that. Please pick one:\n\n{MENU}")
            return
        await workflows[choice].start(context, state)

    @app.conversation_update("membersAdded")
    async def on_members_added(context: TurnContext, state: TurnState):
        bot = context.activity.recipient
        if any(not bot or member.id != bot.id for member in context.activity.members_added):
            await context.send_activity(f"Hello! I'm your research assistant.\n\n{MENU}")

    @app.error
    async def on_error(context: TurnContext, error: Exception):
        logger.error("Turn failed: %s", type(error).__name__)
        await context.send_activity(
            "Sorry, something went wrong with that message. Please try again, "
            "or type `help` to see the menu."
        )

    return app
