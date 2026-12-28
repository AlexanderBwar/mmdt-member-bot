"""The deploy workflow must pass every setting the bot reads.

`gcloud run deploy --set-env-vars` replaces all variables on the service, so a setting that
is documented in .env.example but missing from the workflow silently never reaches production.
This is a text check only: it needs no network, tokens or GitHub.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Set through Secret Manager (--set-secrets), not --set-env-vars.
SECRETS = {"TELEGRAM_BOT_TOKEN", "TELEGRAM_WEBHOOK_SECRET"}


def _documented_settings() -> set[str]:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, flags=re.MULTILINE))
    return names - SECRETS


def _deploy_text() -> str:
    return (ROOT / ".github" / "workflows" / "deploy.yaml").read_text(encoding="utf-8")


def test_env_example_lists_the_settings_we_expect():
    # Guards the parser above: if .env.example changes shape, this fails loudly instead of
    # the drift check below passing on an empty set.
    assert {"SHEET_ID", "SHEET_GID", "ALLOWED_GROUP_IDS", "EVENTS_URL"} <= _documented_settings()


def test_every_documented_setting_reaches_cloud_run():
    deploy = _deploy_text()
    for name in sorted(_documented_settings()):
        assert f"{name}=" in deploy, f"{name} is in .env.example but not passed by deploy.yaml"


def test_every_documented_setting_is_read_from_a_github_variable():
    deploy = _deploy_text()
    for name in sorted(_documented_settings()):
        assert f"{name}: ${{{{ vars.{name} }}}}" in deploy, f"{name} is not read from vars in deploy.yaml"


def test_events_url_is_optional_in_the_deploy():
    # An unset variable must not add EVENTS_URL= to the service (config falls back to default).
    deploy = _deploy_text()
    assert re.search(r'if \[ -n "\$\{EVENTS_URL// \}" \]', deploy)
