import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from groq_check import validate_reply  # noqa: E402


def resp(content, finish="stop", reasoning=None, tokens=5):
    return NS(choices=[NS(finish_reason=finish, message=NS(content=content, reasoning=reasoning))], usage=NS(completion_tokens=tokens))


def test_good_reply_passes():
    assert validate_reply(resp("groq-ok"))[0] is True


def test_empty_string_fails_and_explains_length_cutoff():
    ok, why = validate_reply(resp("", finish="length", reasoning="thinking..." * 5, tokens=10))
    assert ok is False and "EMPTY" in why and "token limit" in why


def test_none_content_fails():
    assert validate_reply(resp(None))[0] is False


def test_whitespace_only_fails():
    assert validate_reply(resp("  \n "))[0] is False


def test_truncated_nonempty_fails():
    assert validate_reply(resp("groq", finish="length"))[0] is False


def test_wrong_text_fails():
    assert validate_reply(resp("hello"))[0] is False


def test_no_choices_fails():
    assert validate_reply(NS(choices=[], usage=None))[0] is False
