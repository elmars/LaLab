import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_secrets", ROOT / "tools/check_secrets.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

# Assembled at run time so that this file itself stays clean.
RANDOM = "9f3a" + "71c0b2" + "e84d56" + "a1f7039c" + "5be2d8"


@pytest.mark.parametrize(
    "line",
    [
        "AZURE_SPEECH_KEY=" + RANDOM,
        f'  "api_token": "{RANDOM}"',
        "AGE-SECRET-" + "KEY-1" + "Q" * 40,
        "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
        "ghp_" + "a1B2" * 9,
        "postgresql://app:" + "hunter2x" + "@db/app",
    ],
)
def test_finds_secrets_and_never_prints_them(line):
    hits = list(check.scan_line(line))
    assert hits
    assert all(RANDOM not in excerpt for _, excerpt in hits)


@pytest.mark.parametrize(
    "line",
    [
        "AZURE_SPEECH_KEY=",
        "password: ${DB_PASSWORD}",
        "postgresql://test:test@localhost/test",
        "key = lambda item: item.due_at_timestamp",
        "token_count = calculate_tokens(answer)",
    ],
)
def test_ignores_harmless_lines(line):
    assert not list(check.scan_line(line))


def test_denylist_is_case_insensitive_and_redacted():
    hits = list(check.scan_line("Host(`app.My-Home.example`)", ["my-home.example"]))
    assert hits == [("private term", "my-… (15 chars)")]


@pytest.mark.parametrize("name", [".env", "x/stack.env", "a/.env.local", "tls.pem", ".privacy-denylist"])
def test_forbidden_file_names(name):
    assert list(check.check_name(name))


def test_example_env_is_allowed():
    assert not list(check.check_name(".env.example"))


def test_history_finds_secret_removed_later(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.invalid",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    target = tmp_path / "config.txt"
    target.write_text("SECRET_KEY=" + RANDOM + "\n")
    git("add", "."), git("commit", "-qm", "a")
    target.write_text("clean\n")
    git("commit", "-qam", "b")
    monkeypatch.chdir(tmp_path)
    assert check.main(["--tracked"]) == 0
    assert check.main(["--history"]) == 1
