"""check_texts — "Hey Jarvis, do I have any new texts?"

Pull-only (PRD decision #2): answers from the speaker's osx-api unread view
(chat.db is_read + the service's read-aloud ledger). Never marks anything
read — that happens in read_thread AFTER a text is actually spoken.
"""

from __future__ import annotations

from typing import Any, List

from jarvis_command_sdk import (
    CommandExample,
    CommandResponse,
    IJarvisCommand,
    IJarvisParameter,
    IJarvisSecret,
    ReferenceableItem,
    RequestInformation,
)

# Board tiles with a store preview came with SDK 0.26.0; an older node offers no tile.
try:
    from jarvis_command_sdk import BoardTile, ListTile, TileNotice, TileRow
except ImportError:  # pragma: no cover - older SDK
    BoardTile = None

from messages_shared.guards import ThreadCallbacksMixin, bound_client_or_refusal, osx_secrets
from messages_shared.osx_client import OsxApiError
from messages_shared.phrasing import chat_label, summarize_unread
from messages_shared.speaker import service_error_response


class CheckTextsCommand(ThreadCallbacksMixin, IJarvisCommand):
    """Summarize unread iMessages, grouped by sender."""

    @property
    def command_name(self) -> str:
        return "check_texts"

    @property
    def description(self) -> str:
        return (
            "Check whether the speaker has any new (unread) text messages / "
            "iMessages, and from whom. Use for 'do I have any new texts', "
            "'any messages?', 'did anyone text me'. Does not read message "
            "bodies aloud — that's read_thread."
        )

    @property
    def keywords(self) -> List[str]:
        return ["text", "texts", "message", "messages", "imessage", "texted", "unread"]

    @property
    def parameters(self) -> List[IJarvisParameter]:
        return []

    @property
    def required_secrets(self) -> List[IJarvisSecret]:
        return osx_secrets()

    @property
    def rules(self) -> List[str]:
        return [
            "'do I have any new texts / any messages / did anyone text me' -> check_texts",
            "'read it / read the one from X' after a check -> act on the shown item or read_thread",
        ]

    def generate_prompt_examples(self) -> List[CommandExample]:
        return [
            CommandExample("Do I have any new texts?", {}, is_primary=True),
            CommandExample("Any new messages?", {}),
            CommandExample("Did anyone text me?", {}),
            CommandExample("Check my texts", {}),
        ]

    def generate_adapter_examples(self) -> List[CommandExample]:
        phrases = [
            "Do I have any new texts?",
            "Any new texts?",
            "Any new messages?",
            "Did anyone text me?",
            "Did I get any texts?",
            "Check my messages",
            "Check my texts",
            "Do I have unread messages?",
            "Has anyone texted me today?",
            "Are there any texts I haven't read?",
            "Any iMessages for me?",
            "What texts did I miss?",
        ]
        return [CommandExample(p, {}, is_primary=(i == 0)) for i, p in enumerate(phrases)]

    def run(self, request_info: RequestInformation, **kwargs: Any) -> CommandResponse:
        client, refusal = bound_client_or_refusal(request_info)
        if refusal:
            return refusal
        try:
            unread = client.unread()
        except OsxApiError as exc:
            return service_error_response(str(exc))

        chats = unread.get("chats") or []
        message = summarize_unread(chats)
        if not chats:
            return CommandResponse.success_response(
                context_data={"message": message}, wait_for_input=False
            )
        items = [
            ReferenceableItem(
                ref_id=str(chat["chat_id"]),
                label=f"texts from {chat_label(chat)}",
                attrs={"chat_id": chat["chat_id"], "label": chat_label(chat)},
                actions=["read_thread"],
            )
            for chat in chats
        ]
        return CommandResponse.with_items(message, items, context_data={"total": unread.get("total")})

    # ── Board tile (jarvis-server docs/PACKAGE-TILES.md) ──────────────────────
    # Read-only: no buttons, sending stays draft -> voice-approve -> send.

    @property
    def board_tiles(self) -> list:
        if BoardTile is None or "preview" not in getattr(BoardTile, "__dataclass_fields__", {}):
            return []
        return [BoardTile(
            id="unread",
            title="Unread texts",
            shape="list",
            description="Your unread iMessages, one row per conversation with its latest text",
            scope="personal",
            refresh_seconds=300,
            preview=ListTile(rows=[
                TileRow("Sarah", "Running 10 min late, grab a table?", "message-text-outline"),
                TileRow("Mom", "Did you get the photos from Sunday?", "message-text-outline"),
                TileRow("Soccer parents", "Practice moved to Field 3 tomorrow", "message-text-outline"),
            ], empty="No new texts"),
        )]

    def tile_data(self, tile_id: str, params: dict, request_info: RequestInformation):
        """The viewer's unread conversations from their Mac. Never marks anything read."""
        if tile_id != "unread":
            raise ValueError(f"Unknown tile {tile_id!r}")
        client, refusal = bound_client_or_refusal(request_info)
        if refusal:
            return TileNotice("Link your Mac in the Jarvis app to see your texts")
        chats = client.unread().get("chats") or []
        return ListTile(rows=[
            TileRow(chat_label(c), _latest_text(c), "message-text-outline") for c in chats
        ], empty="No new texts")


def _latest_text(chat: dict) -> str | None:
    """The newest unread text, already sanitized by the Mac (attachments and links replaced)."""
    for m in reversed(chat.get("messages") or []):
        text = str(m.get("spoken_text") or m.get("text") or "").strip()
        if text:
            return text
    return None
