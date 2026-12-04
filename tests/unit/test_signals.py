"""The signal classifier's mechanics, with a fake model: parsing, caching, and never waiting past the deadline."""

import asyncio

from voicebot.signals import Classifier, Signal, parse_answers

SIGNALS = (Signal("closing", "?"), Signal("advice", "?"))


class FakeClassifier(Classifier):
    """Answers after `delay` seconds; counts the model calls."""

    def __init__(self, answers, delay: float = 0.0) -> None:
        super().__init__("a test", SIGNALS, model="fake")
        self.answers, self.delay, self.calls = answers, delay, 0

    async def _classify(self, text: str, context: str):
        self.calls += 1
        await asyncio.sleep(self.delay)
        return self.answers


class TestParseAnswers:
    def test_json_in_the_reply(self):
        reply = 'Sure: {"closing": true, "advice": false}'
        assert parse_answers(reply, SIGNALS) == {"closing": True, "advice": False}

    def test_missing_or_not_bool_is_no_answer(self):
        assert parse_answers('{"closing": true}', SIGNALS) is None
        assert parse_answers('{"closing": "yes", "advice": false}', SIGNALS) is None
        assert parse_answers("no json here", SIGNALS) is None


async def test_one_model_call_per_text():
    fake = FakeClassifier({"closing": True, "advice": False})
    assert await fake.get("Doei.", "Nog iets?") == {"closing": True, "advice": False}
    assert await fake.get("Doei.", "Nog iets?") == {"closing": True, "advice": False}
    assert fake.calls == 1


async def test_peek_does_not_wait():
    fake = FakeClassifier({"closing": True, "advice": False}, delay=0.05)
    fake.start("Doei.")
    assert fake.peek("Doei.") is None
    await asyncio.sleep(0.1)
    assert fake.peek("Doei.") == {"closing": True, "advice": False}


async def test_slow_model_gives_no_answer_in_time_but_keeps_going():
    fake = FakeClassifier({"closing": True, "advice": False}, delay=0.1)
    assert await fake.get("Doei.", within=0.01) is None
    await asyncio.sleep(0.15)
    assert fake.peek("Doei.") == {"closing": True, "advice": False}


def test_no_model_configured(monkeypatch):
    monkeypatch.delenv("SIGNAL_MODEL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    assert Classifier.from_env("a test", SIGNALS) is None
