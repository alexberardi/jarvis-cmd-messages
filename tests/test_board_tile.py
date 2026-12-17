"""The unread board tile: the declaration passes the SDK's check, tile_data lists the viewer's
unread conversations (or a notice without a linked Mac), and nothing is marked read."""

import pytest
import jarvis_command_sdk as jcs

if "preview" not in getattr(getattr(jcs, "BoardTile", None), "__dataclass_fields__", {}):
    pytest.skip("SDK before 0.26.0 has no tile previews", allow_module_level=True)

from jarvis_command_sdk.board_tiles import tile_data_to_dict  # noqa: E402

from commands.check_texts.command import CheckTextsCommand  # noqa: E402
from tests.conftest import chat, message, request_info, unreachable  # noqa: E402


def test_the_declaration_passes_the_sdk_check():
    cmd = CheckTextsCommand()
    tiles = cmd.get_board_tiles()
    assert list(tiles) == ["unread"]
    t = tiles["unread"]
    assert (t.shape, t.scope, t.refresh_seconds) == ("list", "personal", 300)
    preview = cmd.get_tile_preview(t)
    assert preview["rows"][0] == {"title": "Sarah", "subtitle": "Running 10 min late, grab a table?",
                                  "icon": "message-text-outline"}
    assert all("buttons" not in r for r in preview["rows"])


def test_tile_data_lists_unread_conversations(speaker, osx):
    osx.unread_payload = {"total": 3, "chats": [
        chat("cS", [message("g1", "hi", sender_name="Sarah"),
                    message("g2", "a photo", sender_name="Sarah", spoken_text="sent a photo")]),
        chat("cG", [message("g3", "see you there", sender_name="Ben")], display_name="Climbing crew"),
    ]}
    cmd = CheckTextsCommand()
    data = cmd.tile_data("unread", {}, request_info())
    d = tile_data_to_dict(cmd.get_board_tiles()["unread"], data, cmd.command_name, set(cmd.get_callbacks()))
    assert [(r["title"], r["subtitle"]) for r in d["rows"]] == [
        ("Sarah", "sent a photo"), ("Climbing crew", "see you there")]
    assert all("buttons" not in r for r in d["rows"])
    assert osx.mark_read_calls == []


def test_no_unread_is_empty(speaker, osx):
    data = CheckTextsCommand().tile_data("unread", {}, request_info())
    assert data.rows == [] and data.empty == "No new texts"


def test_no_linked_mac_is_a_notice(backend):
    data = CheckTextsCommand().tile_data("unread", {}, request_info())
    assert isinstance(data, jcs.TileNotice) and "Link your Mac" in data.message


def test_unreachable_mac_is_the_tiles_error(speaker, osx):
    osx.unread_error = unreachable()
    with pytest.raises(Exception, match="connection refused"):
        CheckTextsCommand().tile_data("unread", {}, request_info())
