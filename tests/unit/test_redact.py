from __future__ import annotations

import pytest

from devsetup_doctor.core.redact import Redactor

redactor = Redactor("/Users/ada.lovelace", "ada.lovelace", "/Users/ada.lovelace/work/secret-client")


@pytest.mark.parametrize(
    "secret",
    [
        "ghp_" + "a1" * 18,
        "github_pat_" + "a1" * 20,
        "glpat-" + "a1" * 10,
        "npm_" + "a1" * 18,
        "sk-ant-" + "a1" * 20,
        "xoxb-1234567890-abc",
        "AKIAIOSFODNN7EXAMPLE",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abc123",
    ],
)
def test_tokens(secret: str) -> None:
    assert secret not in redactor.text(f"value {secret} end")


def test_assignments_urls_headers_and_emails() -> None:
    text = (
        'password=hunter2 API_KEY: "topsecret" https://bob:hunter2@host/x '
        "Authorization: Bearer abcdef123456 mail ada@example.com "
        "-----BEGIN RSA PRIVATE KEY-----\nhunter2\n-----END RSA PRIVATE KEY-----"
    )
    clean = redactor.text(text)
    for secret in ("hunter2", "topsecret", "abcdef123456", "bob", "ada@example.com"):
        assert secret not in clean


def test_paths_and_names() -> None:
    assert redactor.text("/Users/ada.lovelace/work/secret-client/app.py") == "<project>/app.py"
    assert redactor.text("/Users/ada.lovelace/.zshrc") == "~/.zshrc"
    assert (
        redactor.text("/home/grace/x and C:\\Users\\grace\\x")
        == "/home/<user>/x and C:\\Users\\<user>\\x"
    )
    assert redactor.text("owned by ada.lovelace") == "owned by <user>"
    # A sibling folder isn't inside home.
    assert "~" not in redactor.text("/Users/ada.lovelace2/x")


def test_nested_data() -> None:
    clean = redactor.data({"a": ["/Users/ada.lovelace/x", {"/Users/ada.lovelace": 1}], "n": 3})
    assert clean == {"a": ["~/x", {"~": 1}], "n": 3}


def test_ordinary_text_is_untouched() -> None:
    text = "Python 3.12 at /usr/bin/python3 needs flask>=3 (requirements.txt)"
    assert redactor.text(text) == text
