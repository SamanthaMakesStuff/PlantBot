"""ART_MODEL: drawing on a different Claude model while everything else stays on the usual one."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plantagent import settings
from plantagent.brains import AnthropicBrain, BrainResult, BrainRouter, MockBrain, Usage, build_router


class Named(MockBrain):
    def __init__(self, label):
        super().__init__()
        self.label, self.calls = label, 0

    def complete(self, system, messages, max_tokens, cache=""):
        self.calls += 1
        return BrainResult(text=self.label, tokens_in=10, tokens_out=5, brain=self.label)


def cfg(**kw):
    base = dict(brain="anthropic", fallback_brain="", anthropic_key="test-key", anthropic_model="claude-haiku-5-5",
                anthropic_effort="", gemini_key="", gemini_model="g", gemini_thinking="", ollama_url="http://localhost:11434",
                ollama_model="gemma3:4b", daily_call_budget=150, daily_token_budget=0, thinking_allowance=8000,
                art_model="", data_dir=Path(tempfile.mkdtemp()))
    base.update(kw)
    return SimpleNamespace(**base)


class Router(unittest.TestCase):
    def setUp(self):
        self.usage = Usage(Path(tempfile.mkdtemp()) / "usage.json")
        self.main, self.art = Named("haiku"), Named("sonnet")
        self.router = BrainRouter(self.main, None, self.usage, 0, 0)
        self.router.art = self.art

    def test_drawing_uses_the_drawing_brain(self):
        self.assertEqual(self.router.complete("s", [{"role": "user", "content": "x"}], 10, purpose="art").text, "sonnet")
        self.assertEqual((self.main.calls, self.art.calls), (0, 1))

    def test_everything_else_uses_the_usual_brain(self):
        self.assertEqual(self.router.complete("s", [{"role": "user", "content": "x"}], 10).text, "haiku")
        self.assertEqual((self.main.calls, self.art.calls), (1, 0))

    def test_without_a_drawing_brain_drawing_uses_the_usual_one(self):
        self.router.art = None
        self.assertEqual(self.router.complete("s", [{"role": "user", "content": "x"}], 10, purpose="art").text, "haiku")

    def test_drawing_counts_against_the_same_budget(self):
        self.router.complete("s", [{"role": "user", "content": "x"}], 10, purpose="art")
        self.assertEqual(self.usage.snapshot()["calls"], 1)
        self.router.call_budget = 1
        with self.assertRaises(Exception):
            self.router.complete("s", [{"role": "user", "content": "x"}], 10, purpose="art", use_fallback=False)


class Build(unittest.TestCase):
    def test_sonnet_for_drawing_only(self):
        r = build_router(cfg(art_model="claude-sonnet-5-5"))
        self.assertEqual(r.primary.model, "claude-haiku-5-5")
        self.assertIsInstance(r.art, AnthropicBrain)
        self.assertEqual(r.art.model, "claude-sonnet-5-5")
        self.assertIn("drawing: anthropic (claude-sonnet-5-5)", r.describe())
        self.assertNotIn("test-key", repr(r.describe()))

    def test_empty_or_same_model_adds_nothing(self):
        self.assertIsNone(build_router(cfg()).art)
        self.assertIsNone(build_router(cfg(art_model="claude-haiku-5-5")).art)

    def test_only_with_a_claude_brain(self):
        self.assertIsNone(build_router(cfg(brain="gemini", gemini_key="g", art_model="claude-sonnet-5-5")).art)


class Studio(unittest.TestCase):
    def test_every_studio_call_asks_for_the_drawing_brain(self):
        text = (Path(__file__).resolve().parent.parent / "plantagent" / "artist.py").read_text(encoding="utf-8")
        calls = text.count("router.complete(")
        self.assertGreater(calls, 0)
        self.assertEqual(text.count('purpose="art"'), calls)


class Setting(unittest.TestCase):
    def test_choices_are_checked(self):
        f = settings.FIELDS["ART_MODEL"]
        self.assertEqual(f[2], "choice")
        self.assertIn("claude-sonnet-5-5", f[3])
        self.assertIn("", f[3])

    def test_page_labels(self):
        env = Path(tempfile.mkdtemp()) / ".env"
        env.write_text("", encoding="utf-8")
        page = settings.current(env)
        field = next(x for x in page["fields"] if x["key"] == "ART_MODEL")
        labels = {o["value"]: o["label"] for o in field["options"]}
        self.assertEqual(labels[""], "Same as everything else")
        self.assertEqual(labels["claude-sonnet-5-5"], "Sonnet 5.5")
        self.assertEqual(settings.check("ART_MODEL", "claude-sonnet-5-5"), "claude-sonnet-5-5")
        with self.assertRaises(settings.SettingsError):
            settings.check("ART_MODEL", "gpt-9")


if __name__ == "__main__":
    unittest.main()
