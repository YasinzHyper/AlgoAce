"""The launcher: its check that the settings the API needs are there, and how it starts the server."""

import pytest

import start_server


@pytest.fixture(autouse=True)
def no_dotenv(monkeypatch):
    """Leave api/.env, where there is one, unread: conftest.py's placeholders are the settings."""
    monkeypatch.setattr(start_server, "load_dotenv", lambda: None)


@pytest.fixture
def uvicorn_calls(monkeypatch):
    """Record the launcher's call to uvicorn.run instead of starting a server."""
    calls = []
    monkeypatch.setattr(start_server.uvicorn, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    return calls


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


def test_the_launcher_serves_the_app_on_port_8000_by_default(monkeypatch, uvicorn_calls, capsys):
    monkeypatch.delenv("PORT", raising=False)

    start_server.main()

    assert uvicorn_calls == [
        (("main:app",), {"host": "0.0.0.0", "port": 8000, "reload": True, "log_level": "info"}),
    ]
    assert capsys.readouterr().out == "Starting server...\n"


def test_the_launcher_takes_the_port_from_the_environment(monkeypatch, uvicorn_calls):
    monkeypatch.setenv("PORT", "9123")

    start_server.main()

    [(_, kwargs)] = uvicorn_calls
    assert kwargs["port"] == 9123


def test_the_launcher_exits_with_status_1_when_a_setting_is_missing(monkeypatch, uvicorn_calls, capsys):
    monkeypatch.delenv("SUPABASE_KEY")

    with pytest.raises(SystemExit) as exit_info:
        start_server.main()

    assert exit_info.value.code == 1
    assert uvicorn_calls == []
    assert capsys.readouterr().out.splitlines() == [
        "Error: Missing required environment variables:",
        "- SUPABASE_KEY",
        "",
        "Please set the missing environment variables in your .env file.",
    ]


def test_the_launcher_exits_with_status_1_when_the_server_fails_to_start(monkeypatch, capsys):
    def fail_to_start(*args, **kwargs):
        raise RuntimeError("address already in use")

    monkeypatch.setattr(start_server.uvicorn, "run", fail_to_start)

    with pytest.raises(SystemExit) as exit_info:
        start_server.main()

    assert exit_info.value.code == 1
    assert capsys.readouterr().out.splitlines() == [
        "Starting server...",
        "Error starting server: address already in use",
    ]
