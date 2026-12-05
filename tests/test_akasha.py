"""
AKASHA test suite — runs WITHOUT Ollama (a scripted fake LLM stands in), on Windows or Linux.

    python -m unittest tests.test_akasha -v
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="akasha_test_")
os.environ["AKASHA_DATA_DIR"] = TMP
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "akasha_core"))

import config                                  # noqa: E402
from security import auth                      # noqa: E402
from main import AKASHAPipeline                # noqa: E402
from core.emotion_detector import EmotionDetector  # noqa: E402


class FakeLLM:
    """Replays a script: each entry is either text or ("tool", name, args)."""
    model = "fake-llm"

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def available(self): return True
    def has_model(self, name): return True

    def chat(self, messages, tools=None, **kw):
        self.calls.append({"messages": messages, "tools": [t["function"]["name"] for t in (tools or [])]})
        step = self.script.pop(0) if self.script else "Okay."
        if isinstance(step, tuple):
            return {"role": "assistant", "content": "",
                    "tool_calls": [{"function": {"name": step[1], "arguments": step[2]}}]}
        return {"role": "assistant", "content": step}

    def complete(self, prompt, **kw):
        return self.chat([{"role": "user", "content": prompt}])["content"]


def make(user="guest", script=()):
    p = AKASHAPipeline(user_id=user, use_real_models=True)
    p.llm = FakeLLM(script)
    return p


class TestAdmin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        auth.set_password("test-secret-42")

    def setUp(self):
        auth._failed.update({"count": 0, "locked_until": 0})

    def test_selecting_shivansh_is_not_admin(self):
        self.assertFalse(make("shivansh").is_admin)

    def test_password_substring_does_not_unlock(self):
        p = make("guest", ["Orion is a constellation."])
        p.chat("tell me about orion and test-secret-42")
        self.assertFalse(p.is_admin)

    def test_login_flow_and_redaction(self):
        p = make("guest")
        r = p.chat("I am Shivansh")
        self.assertIn("password", r["response"].lower())
        r = p.chat("wrong")
        self.assertIn("attempt", r["response"].lower())
        self.assertFalse(p.is_admin)
        p.chat("test-secret-42")
        self.assertTrue(p.is_admin)
        dump = json.dumps(p.conversation_history)
        with open(os.path.join(TMP, "akasha_chats.json"), encoding="utf-8") as f:
            dump += f.read()
        self.assertNotIn("test-secret-42", dump)
        p.chat("admin logout")
        self.assertFalse(p.is_admin)

    def test_lockout(self):
        p = make("guest")
        for _ in range(3):
            p.chat("admin login nope")
        ok, msg = auth.verify("test-secret-42")
        self.assertFalse(ok)
        self.assertIn("locked", msg.lower())


class TestSafety(unittest.TestCase):
    def test_risky_command_needs_confirmation_then_runs(self):
        p = make("guest", [("tool", "run_command", {"command": "python --version && echo ran"}), "It ran."])
        r = p.chat("run python version check in terminal")
        self.assertTrue(r["pending"])
        self.assertIn("go ahead", r["response"].lower())
        r = p.chat("yes")
        self.assertFalse(r["pending"])
        self.assertTrue(r["actions"] and r["actions"][0]["tool"] == "run_command")

    def test_confirmation_can_be_cancelled(self):
        p = make("guest", [("tool", "run_command", {"command": "mkdir should_not_exist_dir"})])
        p.chat("make a folder with the terminal")
        r = p.chat("no")
        self.assertIn("cancel", r["response"].lower())
        self.assertFalse(os.path.exists(os.path.join(config.HOME, "should_not_exist_dir")))

    def test_blocked_command_denied(self):
        p = make("guest", [("tool", "run_command", {"command": "format C:"}),
                           "I can't do that — it's blocked."])
        r = p.chat("format my C drive using command")
        self.assertEqual(r["actions"][0].get("denied"), True)
        self.assertFalse(r["pending"])

    def test_admin_only_tool_denied_for_guest(self):
        r = make("guest").chat("wipe memory")
        self.assertIn("admin", r["response"].lower())

    def test_whatsapp_always_confirms(self):
        r = make("guest").chat("send a whatsapp message to 9876543210 saying hello")
        self.assertTrue(r["pending"])


class TestHonesty(unittest.TestCase):
    def test_claim_without_tool_is_challenged(self):
        p = make("guest", ["Done! I've opened Spotify for you 🎵",
                           ("tool", "open_app", {"app_name": "spotify"}),
                           "Spotify should be opening now."])
        r = p.chat("can you get spotify going so I can listen to music")
        second_call_msgs = p.llm.calls[1]["messages"]
        self.assertTrue(any("SYSTEM CHECK" in m.get("content", "") for m in second_call_msgs))
        self.assertEqual(r["actions"][0]["tool"], "open_app")

    def test_only_relevant_tools_sent(self):
        p = make("guest", ["Hi!"])
        p.chat("hello, how was your day?")
        self.assertLessEqual(len(p.llm.calls[0]["tools"]), 4)


class TestIntentsAndMood(unittest.TestCase):
    def test_fast_intents_skip_llm(self):
        p = make("guest")
        self.assertIn("110", p.chat("25*4+10")["response"])
        self.assertIn("It's", p.chat("what time is it")["response"])
        self.assertEqual(p.llm.calls, [])

    def test_mood_reacts_and_forgives(self):
        p = make("guest", ["ok"] * 10)
        p.mood.reset()
        for _ in range(3):
            r = p.chat("you are so useless, stupid bot")
        self.assertIn(r["mood"]["label"], ("irritated", "cold"))
        r = p.chat("sorry, I was rude")
        self.assertEqual(r["mood"]["label"], "forgiving")

    def test_krisha_never_cold(self):
        p = make("krisha", ["ok"] * 10)
        p.mood.reset()
        for _ in range(6):
            r = p.chat("you are useless and stupid")
        self.assertGreaterEqual(r["mood"]["warmth"], 0.5)

    def test_stub_mode_without_ollama(self):
        p = AKASHAPipeline(user_id="guest", use_real_models=False)
        self.assertTrue(p.chat("hello")["response"])


class TestEmotionAccuracy(unittest.TestCase):
    def test_labelled_set(self):
        with open(os.path.join(os.path.dirname(__file__), "emotion_testset.json"), encoding="utf-8") as f:
            data = json.load(f)
        det = EmotionDetector()
        correct = sum(det.detect(d["text"])["emotion"] == d["label"] for d in data)
        acc = correct / len(data)
        print(f"\n  Emotion accuracy: {correct}/{len(data)} = {acc:.0%}")
        self.assertGreaterEqual(acc, 0.85)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
