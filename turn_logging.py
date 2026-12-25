"""Turn-lifecycle logging: one anonymized line per incoming activity."""

import hashlib
import hmac
import logging
import secrets

from microsoft_agents.hosting.core import TurnContext, TurnState


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    logging.getLogger("research_bot").setLevel(logging.INFO)
    # SDK warnings can contain raw message text and IDs, so only show errors.
    logging.getLogger("microsoft_agents").setLevel(logging.ERROR)


class TurnLogger:
    def __init__(self, hash_key: str = ""):
        # Without a configured key, pseudonyms change on every restart.
        self._key = (hash_key or secrets.token_hex(32)).encode()
        self._logger = logging.getLogger("research_bot.turns")

    def anonymize(self, identifier: str | None) -> str:
        """Keyed hash: the same ID gives the same label, but can't be reversed."""
        if not identifier:
            return "unknown"
        return hmac.new(self._key, identifier.encode(), hashlib.sha256).hexdigest()[:12]

    def user_ref(self, context: TurnContext) -> str:
        sender = context.activity.from_property
        return self.anonymize(sender.id if sender else None)

    async def before_turn(self, context: TurnContext, state: TurnState) -> bool:
        activity = context.activity
        # Log the length, not the text: messages can contain personal data.
        self._logger.info(
            "activity type=%s channel=%s user=%s conversation=%s text_length=%d",
            activity.type,
            activity.channel_id,
            self.user_ref(context),
            self.anonymize(activity.conversation.id),
            len(activity.text or ""),
        )
        return True  # False would stop the turn

    def report_choices(self, context: TurnContext, **choices: str) -> None:
        details = " ".join(f"{name}={value}" for name, value in choices.items())
        self._logger.info("report_choices user=%s %s", self.user_ref(context), details)
