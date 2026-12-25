"""The three guided workflows.

Each has start(), which asks its first question, and answer(), which handles a
reply. A step only advances after its validator accepts the answer.
"""

from microsoft_agents.hosting.core import TurnContext, TurnState

import state as keys
from ai_client import AzureAnalyst
from turn_logging import TurnLogger
from validation import (
    TIMEFRAME_HELP,
    InvalidInput,
    parse_choice,
    parse_text,
    parse_timeframe,
)

DATA_COLLECTION = "data collection"
ANALYSIS_PARAMETERS = "analysis parameters"
REPORT_GENERATION = "report generation"

FORMATS = {"pdf": {"pdf", "1"}, "spreadsheet": {"spreadsheet", "excel", "xlsx", "csv", "2"}}
FORMAT_QUESTION = (
    "Which format do you prefer? I'll remember it for next time.\n\n"
    "1. **PDF**: headed sections of text\n"
    "2. **Spreadsheet**: findings in a table"
)


def set_step(state: TurnState, workflow: str, step: str) -> None:
    state.set_value(keys.ACTIVE, {"workflow": workflow, "step": step})


def finish(state: TurnState) -> None:
    state.delete_value(keys.ACTIVE)


class DataCollection:
    name = DATA_COLLECTION
    questions = {
        "company": "Which company should I research?",
        "topic": "What topic should I look at? For example, `pricing strategy`.",
        "timeframe": f"What timeframe should it cover? {TIMEFRAME_HELP}",
    }
    parsers = {
        "company": lambda text: parse_text(text, "company name"),
        "topic": lambda text: parse_text(text, "topic"),
        "timeframe": parse_timeframe,
    }

    def question(self, step: str) -> str:
        return self.questions[step]

    def _next_missing(self, research: dict) -> str | None:
        return next((step for step in self.questions if step not in research), None)

    async def start(self, context: TurnContext, state: TurnState) -> None:
        research = state.get_value(keys.RESEARCH) or {}
        step = self._next_missing(research)
        if step is None:  # already complete, so begin a new brief
            state.delete_value(keys.RESEARCH)
            step = "company"
        set_step(state, self.name, step)
        await context.send_activity(f"**Data Collection**\n\n{self.question(step)}")

    async def answer(self, context: TurnContext, state: TurnState, step: str) -> None:
        value = self.parsers[step](state.get_value(keys.TURN_INPUT))
        research = {**(state.get_value(keys.RESEARCH) or {}), step: value}
        state.set_value(keys.RESEARCH, research)

        if next_step := self._next_missing(research):
            set_step(state, self.name, next_step)
            await context.send_activity(self.question(next_step))
            return
        finish(state)
        await context.send_activity(
            f"Saved: **{research['topic']}** at **{research['company']}**, "
            f"{research['timeframe']['start']} to {research['timeframe']['end']}.\n\n"
            f"Next, type `{ANALYSIS_PARAMETERS}`."
        )


class AnalysisParameters:
    name = ANALYSIS_PARAMETERS
    options = {
        "trend": {"trend", "trends", "1"},
        "comparison": {"comparison", "compare", "2"},
        "summary": {"summary", "summarize", "summarise", "3"},
    }

    def question(self, step: str) -> str:
        return (
            "Which type of analysis do you want?\n\n"
            "1. **Trend**: how things changed over the timeframe\n"
            "2. **Comparison**: how the company compares with its peers\n"
            "3. **Summary**: the main points"
        )

    async def start(self, context: TurnContext, state: TurnState) -> None:
        set_step(state, self.name, "analysis_type")
        await context.send_activity(
            f"**Analysis Parameters**\n\n{self.question('analysis_type')}"
        )

    async def answer(self, context: TurnContext, state: TurnState, step: str) -> None:
        choice = parse_choice(state.get_value(keys.TURN_INPUT), self.options)
        state.set_value(keys.ANALYSIS_TYPE, choice)
        finish(state)
        await context.send_activity(
            f"Analysis type set to **{choice}**.\n\nNext, type `{REPORT_GENERATION}`."
        )


class ReportGeneration:
    name = REPORT_GENERATION
    options = {
        "length": {
            "short": {"short", "summary", "brief", "1"},
            "full": {"full", "detailed", "complete", "2"},
        },
        "delivery": {
            "display": {"display", "show", "screen", "1"},
            "email": {"email", "mail", "2"},
        },
        "format": FORMATS,
        "retry": {"retry": {"retry"}},
    }
    questions = {
        "length": (
            "Do you want a short summary or a full report?\n\n"
            "1. **Short summary**: the key points in about 120 words\n"
            "2. **Full report**: 400 to 600 words with findings, risks and next steps"
        ),
        "delivery": (
            "How should I deliver it?\n\n"
            "1. **Display**: show it here in the chat\n"
            "2. **Email**: request an email copy"
        ),
        "format": FORMAT_QUESTION,
        "retry": "Type `retry` to try again with the same choices, or `cancel` to stop.",
    }

    def __init__(
        self,
        analyst: AzureAnalyst,
        turn_logger: TurnLogger,
        prerequisites: tuple[DataCollection, AnalysisParameters],
    ):
        self._analyst = analyst
        self._turn_logger = turn_logger
        self._data_collection, self._analysis_parameters = prerequisites

    def question(self, step: str) -> str:
        return self.questions[step]

    async def start(self, context: TurnContext, state: TurnState) -> None:
        research = state.get_value(keys.RESEARCH) or {}
        if any(field not in research for field in DataCollection.questions):
            await context.send_activity("I need your research details before the report.")
            await self._data_collection.start(context, state)
            return
        if not state.get_value(keys.ANALYSIS_TYPE):
            await context.send_activity("I need an analysis type before the report.")
            await self._analysis_parameters.start(context, state)
            return
        state.delete_value(keys.REPORT)
        set_step(state, self.name, "length")
        await context.send_activity(
            f"**Report Generation**: {research['topic']} at {research['company']}\n\n"
            f"{self.question('length')}"
        )

    async def answer(self, context: TurnContext, state: TurnState, step: str) -> None:
        choice = parse_choice(state.get_value(keys.TURN_INPUT), self.options[step])
        if step == "format":
            state.set_value(keys.USER_FORMAT, choice)
        elif step != "retry":
            report = state.get_value(keys.REPORT) or {}
            state.set_value(keys.REPORT, {**report, step: choice})

        if step == "length":
            next_step = "delivery"
        elif not state.get_value(keys.USER_FORMAT):
            next_step = "format"
        else:
            await self._generate(context, state)
            return
        set_step(state, self.name, next_step)
        await context.send_activity(self.question(next_step))

    async def _generate(self, context: TurnContext, state: TurnState) -> None:
        report = state.get_value(keys.REPORT)
        analysis_type = state.get_value(keys.ANALYSIS_TYPE)
        output_format = state.get_value(keys.USER_FORMAT)
        self._turn_logger.report_choices(
            context, **report, format=output_format, analysis=analysis_type
        )
        result = await self._analyst.analyze(
            state.get_value(keys.RESEARCH), analysis_type, report["length"], output_format
        )
        if not result.ok:
            set_step(state, self.name, "retry")
            await context.send_activity(
                f"{result.text} Your answers are saved.\n\n{self.question('retry')}"
            )
            return
        finish(state)
        note = "*AI-generated, without live data. Check important facts before using it.*"
        if report["delivery"] == "email":
            note += (
                "\n\nEmail delivery isn't connected yet, so nothing was sent. "
                "I logged your choice and showed the report here instead."
            )
        await context.send_activity(f"{result.text}\n\n---\n{note}")


async def handle_answer(context: TurnContext, state: TurnState, workflow, step: str) -> None:
    """Pass a reply to its workflow. If it is invalid, explain and ask again."""
    try:
        await workflow.answer(context, state, step)
    except InvalidInput as problem:
        await context.send_activity(f"{problem}\n\n{workflow.question(step)}")
