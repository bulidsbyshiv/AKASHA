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


class _Stub:
    """Temporarily replace tool handlers with recorders (no real apps/browsers opened)."""
    def __init__(self, **outputs):
        import tools
        self.tools, self.outputs, self.calls, self.saved = tools, outputs, [], {}

    def __enter__(self):
        from tools.base import ToolResult
        for name, out in self.outputs.items():
            self.saved[name] = self.tools.REGISTRY[name].handler
            def h(args, ctx, _n=name, _o=out):
                self.calls.append((_n, dict(args)))
                return _o(args) if callable(_o) else ToolResult(True, _o)
            self.tools.REGISTRY[name].handler = h
        return self

    def __exit__(self, *a):
        for name, fn in self.saved.items():
            self.tools.REGISTRY[name].handler = fn


class TestScreenshotBugs(unittest.TestCase):
    """Regressions for the bugs seen on the real PC (6 Dec)."""

    def test_whatsapp_contact_not_parsed_as_to(self):
        p = make("guest")
        r = p.chat("send a hi message on whatsapp to vedant purohit")
        self.assertTrue(r["pending"])
        self.assertEqual(p.pending.args, {"contact": "vedant purohit", "message": "hi"})

    def test_whatsapp_unknown_contact_asks_number_then_sends(self):
        from tools.base import ToolResult
        def send(args):
            from tools.communication import lookup_contact
            name, phone = lookup_contact(args["contact"])
            if not phone:
                return ToolResult(False, "no number", {"need_phone": args["contact"], "message": args["message"]})
            return ToolResult(True, f"sent to {phone}")
        p = make("guest")
        with _Stub(send_whatsapp=send) as st:
            p.chat("send hi to zorawar singh on whatsapp")
            r = p.chat("yes")
            self.assertIn("no number", r["response"])
            r = p.chat("98765 43210")
            self.assertIn("sent to 919876543210", r["response"])
            self.assertEqual(st.calls[-1][1]["message"], "hi")

    def test_open_site_in_named_browser(self):
        p = make("guest")
        with _Stub(open_app="Opened YouTube in Brave.") as st:
            p.chat("open youtube in brave")
            self.assertEqual(st.calls[0], ("open_app", {"app_name": "youtube", "browser": "brave"}))

    def test_open_brave_search_youtube_then_query(self):
        p = make("guest", ["MUST NOT BE USED"])
        with _Stub(open_app="Opened YouTube in Brave.", search_in_browser="Searching YouTube for 'bbs gta6'.") as st:
            r1 = p.chat("open brave and search youtube")
            self.assertIn("What should I search for", r1["response"])
            p.chat("bbs gta6")
            self.assertEqual(st.calls[-1], ("search_in_browser", {"site": "youtube", "browser": "brave", "query": "bbs gta6"}))
        self.assertEqual(p.llm.calls, [])            # never fell through to the LLM (no invented results)

    def test_open_my_games_folder(self):
        p = make("guest")
        with _Stub(open_folder="Opened the folder My Games.") as st:
            p.chat("open my games folder")
            self.assertEqual(st.calls[0], ("open_folder", {"folder": "my games"}))

    def test_alarm_with_typo(self):
        p = make("guest")
        with _Stub(set_reminder="Alarm set for 9:57 PM") as st:
            p.chat("set alarem of 9:57pm today")
            self.assertEqual(st.calls[0][1], {"message": "Alarm", "at_time": "9:57pm", "kind": "alarm"})

    def test_battery_only(self):
        p = make("guest")
        with _Stub(get_system_stats=lambda a: __import__("tools.base", fromlist=["x"]).ToolResult(True, a.get("focus"))) as st:
            r = p.chat("Battery kitni hai?")
            self.assertEqual(r["response"], "battery")

    def test_fake_save_claim_is_replaced(self):
        p = make("guest", ["Notepad opened. Saved to Desktop as 'notes.txt'. Done.",
                           "Saved to Desktop as 'notes.txt'. Done."])
        r = p.chat("can you put those notes somewhere safe on the computer")
        self.assertIn("didn't actually do that", r["response"])

    def test_json_tool_call_in_text_is_executed(self):
        p = make("guest", ['Here we go: ```json\n{"name": "get_system_stats", "arguments": {}}\n```', "CPU is fine."])
        with _Stub(get_system_stats="CPU 5%") as st:
            r = p.chat("how is my computer doing performance wise")
            self.assertEqual(st.calls[0][0], "get_system_stats")
            self.assertNotIn('"name"', r["response"])

    def test_save_it_saves_last_written_text(self):
        p = make("guest")
        p.last_answer = "These are my notes about AKASHA."
        p.last_topic = "notes about akasha"
        import tempfile
        from unittest import mock
        import tools.files
        with tempfile.TemporaryDirectory() as fake_desktop, \
                mock.patch.object(tools.files, "known_folder", lambda name: fake_desktop):  # never the real Desktop
            r = p.chat("now save it on desktop as about_me.txt")
            path = os.path.join(fake_desktop, "about_me.txt")
            self.assertTrue(os.path.exists(path), r["response"])
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "These are my notes about AKASHA.")
            self.assertIn("Saved", r["response"])

    def test_again_repeats_last_action(self):
        p = make("guest")
        with _Stub(open_folder="Opened the folder mygames.") as st:
            p.chat("open mygames folder")
            p.chat("again")
            self.assertEqual(len(st.calls), 2)
            self.assertEqual(st.calls[0], st.calls[1])

    def test_short_followup_gets_previous_turn_tools(self):
        from core.agent import select_tools
        names = select_tools("bbs gta6", "open brave and search youtube What should I search for?")
        self.assertIn("search_in_browser", names)
        self.assertIn("play_youtube", names)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
