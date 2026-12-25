"""Sends real HTTP requests through the SDK. Azure OpenAI is replaced by a fake."""

import logging
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx2 as httpx
import openai
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai_client import AnalysisResult, AzureAnalyst
from chat import send
from config import Settings, load_sdk_configuration
from main import create_web_app
from turn_logging import configure_logging
from validation import InvalidInput, parse_choice, parse_text, parse_timeframe
from workflows import ReportGeneration

configure_logging()
TODAY = date(2025, 5, 15)
RESEARCH = {
    "company": "Contoso",
    "topic": "pricing",
    "timeframe": {"start": "2024-01-01", "end": "2024-12-31"},
}


class FakeAnalyst:
    def __init__(self):
        self.results = []
        self.calls = []

    async def analyze(self, *args):
        self.calls.append(args)
        result = self.results.pop(0) if self.results else AnalysisResult(True, "REPORT BODY")
        if isinstance(result, Exception):
            raise result
        return result

    async def close(self):
        pass


class ValidationTests(unittest.TestCase):
    def test_valid_timeframes(self):
        cases = {
            "2024": ("2024-01-01", "2024-12-31"),
            "2025": ("2025-01-01", "2025-05-15"),
            "2022 - 2024": ("2022-01-01", "2024-12-31"),
            "Q1 2024": ("2024-01-01", "2024-03-31"),
            "last 6 months": ("2024-11-15", "2025-05-15"),
            "past year": ("2024-05-15", "2025-05-15"),
            "2024-02-01 to 2024-02-29": ("2024-02-01", "2024-02-29"),
        }
        for text, (start, end) in cases.items():
            with self.subTest(text):
                self.assertEqual(parse_timeframe(text, TODAY), {"start": start, "end": end})

    def test_invalid_timeframes(self):
        for text in (
            "", "maybe", "recently", "1999", "2026", "2024-2022", "Q3 2025", "Q5 2024",
            "last 0 days", "last 999 years", "2024-02-30 to 2024-03-01", "9999",
            "2025-01-01 to 2025-12-31", "2024-06-01 to 2024-01-01",
        ):
            with self.subTest(text), self.assertRaises(InvalidInput):
                parse_timeframe(text, TODAY)

    def test_month_arithmetic_handles_short_months(self):
        result = parse_timeframe("last 1 month", date(2024, 3, 31))
        self.assertEqual(result["start"], "2024-02-29")

    def test_choices(self):
        options = ReportGeneration.options["length"]
        for text, expected in {"1": "short", "Full report please": "full"}.items():
            self.assertEqual(parse_choice(text, options), expected)
        for text in ("maybe", "", "short or full", "not full", "what is a full report?", "3"):
            with self.subTest(text), self.assertRaises(InvalidInput):
                parse_choice(text, options)

    def test_text(self):
        self.assertEqual(parse_text("  Contoso   Ltd ", "company name"), "Contoso Ltd")
        for text in ("", "???", "I don\u2019t know", "x" * 101):
            with self.subTest(text), self.assertRaises(InvalidInput):
                parse_text(text, "company name")


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(state_file=str(Path(folder.name) / "state.json"))
        self.analyst = FakeAnalyst()
        await self.start_bot()

    async def start_bot(self, env=None):
        configuration, is_local = load_sdk_configuration(env or {})
        self.client = TestClient(
            TestServer(create_web_app(self.settings, configuration, self.analyst, is_local))
        )
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def say(self, *messages, user="user-1", conversation="chat-1"):
        for text in messages:
            replies = await send(self.client, "/api/messages", text, user, conversation)
        return "\n".join(replies)

    async def collect(self):
        return await self.say("data collection", "Contoso", "pricing", "2024")

    async def test_hello(self):
        self.assertIn("Hello!", await self.say("hello"))

    async def test_chat_page_is_served_locally(self):
        response = await self.client.get("/")
        self.assertEqual(response.status, 200)
        self.assertIn("Research Bot", await response.text())

    async def test_all_workflows_end_to_end(self):
        self.assertIn("pricing", await self.collect())
        self.assertIn("trend", await self.say("analysis parameters", "trend"))
        self.assertIn("Contoso", await self.say("report generation"))
        self.assertIn("REPORT BODY", await self.say("full report", "display", "pdf"))
        self.assertEqual(self.analyst.calls, [(RESEARCH, "trend", "full", "pdf")])

    async def test_menu_numbers(self):
        self.assertIn("Data Collection", await self.say("1"))

    async def test_invalid_answers_ask_again_and_do_not_advance(self):
        self.assertIn("Which company", await self.say("data collection", "maybe"))
        self.assertIn("What timeframe", await self.say("Contoso", "pricing", "someday"))
        self.assertIn("Saved", await self.say("2024"))
        self.assertIn("Which type", await self.say("analysis parameters", "forecast"))

    async def test_maybe_explains_both_report_options(self):
        await self.collect()
        await self.say("analysis parameters", "trend", "report generation")
        reply = await self.say("maybe")
        self.assertIn("Short summary", reply)
        self.assertIn("Full report", reply)
        self.assertIn("How should I deliver", await self.say("full"))

    async def test_report_asks_for_missing_details_first(self):
        self.assertIn("Which company", await self.say("report generation"))
        await self.say("Contoso", "pricing", "2024")
        self.assertIn("Which type", await self.say("report generation"))

    async def test_switching_workflows_keeps_partial_answers(self):
        await self.say("data collection", "Contoso", "analysis parameters", "trend")
        self.assertIn("What topic", await self.say("data collection"))

    async def test_state_scopes(self):
        await self.collect()
        await self.say("set format spreadsheet")
        other_chat = await self.say("status", conversation="chat-2")
        self.assertIn("spreadsheet", other_chat)
        self.assertNotIn("Contoso", other_chat)
        self.assertIn("Preferred format: not set", await self.say("status", user="user-2"))

    async def test_state_survives_restart(self):
        await self.collect()
        await self.say("set format pdf")
        await self.start_bot()
        self.assertIn("Preferred format: pdf", await self.say("status"))

    async def test_failed_analysis_can_be_retried(self):
        self.analyst.results = [AnalysisResult(False, "The service is busy.")]
        await self.collect()
        await self.say("set format pdf", "analysis parameters", "trend")
        self.assertIn("busy", await self.say("report generation", "short", "display"))
        self.assertIn("REPORT BODY", await self.say("retry"))

    async def test_email_choice_says_nothing_was_sent(self):
        await self.collect()
        await self.say("set format pdf", "analysis parameters", "trend")
        reply = await self.say("report generation", "short", "email")
        self.assertIn("nothing was sent", reply)

    async def test_unexpected_error_gets_a_readable_reply(self):
        self.analyst.results = [RuntimeError("boom")]
        await self.collect()
        await self.say("set format pdf", "analysis parameters", "trend")
        with self.assertLogs(level=logging.ERROR):
            reply = await self.say("report generation", "short", "display")
        self.assertIn("something went wrong", reply)
        self.assertNotIn("boom", reply)
        self.assertIn("Hello!", await self.say("hello"))

    async def test_each_activity_is_logged_once_and_anonymized(self):
        await self.collect()
        await self.say("set format pdf", "analysis parameters", "trend")
        with self.assertLogs("research_bot", logging.INFO) as logs:
            await self.say("report generation", "short", "email", user="user-1")
        lines = "\n".join(logs.output)
        self.assertEqual(lines.count("activity type=message"), 3)
        self.assertIn("length=short delivery=email format=pdf analysis=trend", lines)
        for private in ("user-1", "chat-1", "Contoso", "pricing"):
            self.assertNotIn(private, lines)

    async def test_bad_requests_are_rejected(self):
        for body in ({"type": "message"}, {"type": 5}, {}):
            response = await self.client.post("/api/messages", json=body)
            self.assertEqual(response.status, 400, body)

    async def test_deployed_bot_requires_a_token(self):
        prefix = "CONNECTIONS__SERVICE_CONNECTION__SETTINGS__"
        await self.start_bot({
            prefix + "CLIENTID": "00000000-0000-0000-0000-000000000001",
            prefix + "CLIENTSECRET": "synthetic",
            prefix + "TENANTID": "00000000-0000-0000-0000-000000000002",
            prefix + "ANONYMOUS_ALLOWED": "false",
        })
        response = await self.client.post("/api/messages", json={"type": "message"})
        self.assertEqual(response.status, 401)
        self.assertNotEqual((await self.client.get("/")).status, 200)


class AzureAnalystTests(unittest.IsolatedAsyncioTestCase):
    async def analyze(self, create):
        analyst = AzureAnalyst(Settings("https://example.invalid", "key", "2024-10-21", "model"))
        await analyst.close()
        analyst._client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )
        return await analyst.analyze(RESEARCH, "trend", "short", "pdf")

    async def test_failures_become_fallbacks(self):
        request = httpx.Request("POST", "https://example.invalid")

        def status_error(kind, status):
            return kind("secret detail", response=httpx.Response(status, request=request), body=None)

        cases = {
            "too long": openai.APITimeoutError(request=request),
            "couldn't reach": openai.APIConnectionError(request=request),
            "busy": status_error(openai.RateLimitError, 429),
            "set up correctly": status_error(openai.AuthenticationError, 401),
            "rejected": status_error(openai.BadRequestError, 400),
            "Something went wrong": RuntimeError("secret detail"),
        }
        for expected, error in cases.items():
            with self.subTest(expected), self.assertLogs("research_bot.ai") as logs:
                result = await self.analyze(AsyncMock(side_effect=error))
                self.assertFalse(result.ok)
                self.assertIn(expected, result.text)
                self.assertNotIn("secret detail", result.text + "".join(logs.output))

    async def test_empty_answer_is_a_failure(self):
        choice = SimpleNamespace(message=SimpleNamespace(content=None))
        with self.assertLogs("research_bot.ai"):
            result = await self.analyze(
                AsyncMock(return_value=SimpleNamespace(choices=[choice]))
            )
        self.assertFalse(result.ok)

    async def test_missing_settings_do_not_crash(self):
        with self.assertLogs("research_bot.ai"):
            analyst = AzureAnalyst(Settings())
        self.assertFalse((await analyst.analyze(RESEARCH, "trend", "short", "pdf")).ok)


if __name__ == "__main__":
    unittest.main()
