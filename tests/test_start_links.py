"""The two optional link buttons appear only on the private /start reply. Fake data only."""
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

import handlers
from config import Settings, optional_link

GROUP = -1001
PROFILE = "https://profile.example.invalid/lookup"
STEPS = "https://steps.example.invalid/"
BASE_ENV = {
    "TELEGRAM_BOT_TOKEN": "1:fake",
    "TELEGRAM_WEBHOOK_SECRET": "a" * 20,
    "SHEET_ID": "fake-sheet",
    "SHEET_GID": "0",
    "ALLOWED_GROUP_IDS": str(GROUP),
}


def buttons(markup):
    return [b for row in markup.inline_keyboard for b in row]


def urls(markup):
    return [b.url for b in buttons(markup) if b.url]


def start(chat_type, bot_data_extra):
    ctx, update = Mock(), Mock()
    ctx.application.bot_data = {"allowed_groups": frozenset({GROUP}), **bot_data_extra}
    update.effective_chat.type = chat_type
    update.effective_chat.id = 1 if chat_type == "private" else GROUP
    update.effective_user.id = 42
    update.message.reply_text = AsyncMock()
    asyncio.run(handlers.welcome(update, ctx))
    return update.message.reply_text.call_args.kwargs["reply_markup"]


def test_start_keyboard_has_both_link_buttons_when_set():
    markup = handlers.start_keyboard(PROFILE, STEPS)
    assert urls(markup) == [PROFILE, STEPS]
    assert [b.callback_data for b in buttons(markup)][:2] == ["expiry", "points"]


@pytest.mark.parametrize("bad", ["", "   ", None, "http://x.example.invalid/",
                                 "https://a@x.example.invalid/", "https://x.example.invalid/a b",
                                 "https://x.example.invalid/\tb", "ftp://x.example.invalid/"])
def test_each_button_is_hidden_when_its_setting_is_empty_or_invalid(bad):
    assert urls(handlers.start_keyboard(bad, STEPS)) == [STEPS]
    assert urls(handlers.start_keyboard(PROFILE, bad)) == [PROFILE]
    assert urls(handlers.start_keyboard(bad, bad)) == []


def test_start_keyboard_without_links_is_the_plain_keyboard():
    assert handlers.start_keyboard().to_dict() == handlers.keyboard().to_dict()


def test_keyboard_is_unchanged_with_only_the_two_member_buttons():
    rows = handlers.keyboard().inline_keyboard
    assert len(rows) == 1
    assert [(b.text, b.callback_data, b.url) for b in rows[0]] == [
        ("📅 My expiry", "expiry", None),
        ("⭐ My MMDT point", "points", None),
    ]


def test_private_start_reply_has_the_link_buttons():
    markup = start("private", {"profile_lookup_url": PROFILE, "walking_steps_url": STEPS})
    assert urls(markup) == [PROFILE, STEPS]


def test_private_start_reply_without_settings_has_no_link_buttons():
    assert urls(start("private", {})) == []


def test_group_start_reply_has_no_link_buttons_but_keeps_the_member_buttons():
    markup = start("supergroup", {"profile_lookup_url": PROFILE, "walking_steps_url": STEPS})
    assert urls(markup) == []
    assert markup.to_dict() == handlers.keyboard().to_dict()


def test_group_start_still_remembers_the_requester_for_the_button_lock():
    ctx, update = Mock(), Mock()
    ctx.application.bot_data = {"allowed_groups": frozenset({GROUP}),
                                "profile_lookup_url": PROFILE}
    update.effective_chat.type, update.effective_chat.id = "supergroup", GROUP
    update.effective_user.id = 42
    update.message.from_user.id = 42
    sent = Mock(message_id=7)
    update.message.reply_text = AsyncMock(return_value=sent)
    asyncio.run(handlers.welcome(update, ctx))
    assert ctx.application.bot_data["button_requesters"][(GROUP, 7)] == 42


@pytest.mark.parametrize("name", ["PROFILE_LOOKUP_URL", "WALKING_STEPS_URL"])
def test_deploy_passes_each_url_from_an_actions_variable(name):
    deploy = (Path(__file__).resolve().parent.parent / ".github/workflows/deploy.yaml").read_text(
        encoding="utf-8")
    assert f"{name}: ${{{{ vars.{name} }}}}" in deploy
    assert f'@{name}=${{{name}}}"' in deploy


def test_settings_read_the_two_urls(monkeypatch):
    for name, value in BASE_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("PROFILE_LOOKUP_URL", f"  {PROFILE}  ")
    monkeypatch.setenv("WALKING_STEPS_URL", "http://steps.example.invalid/")
    settings = Settings.from_env()
    assert settings.profile_lookup_url == PROFILE
    assert settings.walking_steps_url == ""  # invalid: hidden, startup still works


def test_settings_default_to_hidden(monkeypatch):
    for name, value in BASE_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("PROFILE_LOOKUP_URL", raising=False)
    monkeypatch.delenv("WALKING_STEPS_URL", raising=False)
    settings = Settings.from_env()
    assert settings.profile_lookup_url == settings.walking_steps_url == ""


def test_optional_link_rules():
    assert optional_link(STEPS) == STEPS
    assert optional_link(None) == ""
    assert optional_link("https://x.example.invalid/@a") == ""
