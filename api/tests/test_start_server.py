"""The launcher's check that the settings the API needs are there."""

import start_server


def test_the_launcher_accepts_a_complete_environment(capsys):
    # conftest.py sets a placeholder for every setting the launcher asks for.
    assert start_server.check_environment() is True
    assert capsys.readouterr().out == ""


def test_the_launcher_names_each_setting_that_is_missing_or_empty(monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_URL")
    monkeypatch.setenv("MODEL", "")

    assert start_server.check_environment() is False
    assert capsys.readouterr().out.splitlines() == [
        "Error: Missing required environment variables:",
        "- SUPABASE_URL",
        "- MODEL",
    ]
