"""Where each piece of state lives, and the storage behind it.

user.*          follows the user into every conversation
conversation.*  lasts for the current conversation
temp.*          (turn state) lasts for one message and is never saved
"""

import json
import logging
import os
from pathlib import Path

from microsoft_agents.hosting.core.storage import AsyncStorageBase

USER_FORMAT = "UserState.preferred_format"

ACTIVE = "ConversationState.active"  # {"workflow": ..., "step": ...}
RESEARCH = "ConversationState.research"  # {"company", "topic", "timeframe"}
ANALYSIS_TYPE = "ConversationState.analysis_type"
REPORT = "ConversationState.report"  # {"length", "delivery"}

TURN_INPUT = "temp.user_input"

logger = logging.getLogger("research_bot.state")


class JsonFileStorage(AsyncStorageBase):
    """Keeps state in one JSON file, so preferences survive a restart.

    Suitable for one process. Use Azure Blob or Cosmos DB storage when deployed.
    """

    def __init__(self, path: str):
        self._path = Path(path)
        self._items: dict[str, dict] = {}
        if self._path.exists():
            try:
                self._items = json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                backup = self._path.with_suffix(".corrupt")
                os.replace(self._path, backup)
                logger.error("State file was unreadable; moved it to %s", backup)

    async def _read_item(self, key, *, target_cls, **kwargs):
        if key not in self._items:
            return None, None
        # Copy, so a turn that fails halfway cannot change the saved data.
        data = json.loads(json.dumps(self._items[key]))
        return key, target_cls.from_json_to_store_item(data)

    async def _write_item(self, key, value):
        self._items[key] = json.loads(json.dumps(value.store_item_to_json()))
        self._flush()

    async def _delete_item(self, key):
        if self._items.pop(key, None) is not None:
            self._flush()

    def _flush(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._items, indent=2), encoding="utf-8")
        os.replace(temporary, self._path)
