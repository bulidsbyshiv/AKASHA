"""
AKASHA test suite — runs WITHOUT Ollama (a scripted fake LLM stands in), on Windows or Linux.

    python -m unittest tests.test_akasha -v
"""

import json
import os
import shutil
import sys
import tempfile
import time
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


class TestImages(unittest.TestCase):
    """7 Dec: AKASHA claimed qwen2.5vl could generate images, then 'had an issue generating' without a tool."""

    def test_vision_capability_question_is_honest_and_offline(self):
        p = make("guest", ["qwen2.5vl can do image generation and style transfer!"])   # must NOT be used
        r = p.chat("what else the vision model qwen2.5vl:3b can do")
        self.assertIn("only *look*", r["response"])
        self.assertEqual(r["tier"], "fast")
        self.assertEqual(p.llm.calls, [])

    def test_fake_image_attempt_is_challenged_then_replaced(self):
        p = make("guest", ["It seems there was an issue generating the image. Let's try again.",
                           "There was an issue generating the image."])
        r = p.chat("tell me something about pictures of dogs")
        self.assertNotIn("issue generating", r["response"])
        self.assertTrue(any("SYSTEM CHECK" in m["content"] for m in p.llm.calls[-1]["messages"]
                            if m["role"] == "user"))

    def test_insisted_fake_picture_is_made_for_real(self):
        """Live 7 Dec: even after the challenge qwen kept writing '![Happy Birthday Card](path_to_image)'."""
        from unittest import mock
        import tools as tools_pkg
        from tools.base import ToolResult
        seen = {}

        def fake_generate(args, ctx):
            seen.update(args)
            return ToolResult(True, "Here's your picture of “birthday card with balloons” 🎨", {"image": ""})
        p = make("guest", ["Here's your card! ![Happy Birthday Card](path_to_image)",
                           "![Happy Birthday Card](path_to_image)",
                           "birthday card with colourful balloons"])          # the prompt AKASHA asks for
        with mock.patch.object(tools_pkg.REGISTRY["generate_image"], "handler", fake_generate):
            r = p.chat("could you whip up a little card picture with balloons for my friend")
        self.assertEqual(seen.get("prompt"), "birthday card with colourful balloons")
        self.assertIn("Here's your picture", r["response"])
        self.assertNotIn("![", r["response"])

    def test_talk_about_pictures_is_never_turned_into_a_picture(self):
        p = make("guest", ["Here's a picture of a dog: ![dog](dog.png)", "![dog](dog.png)"])
        r = p.chat("tell me something interesting about dogs")
        self.assertNotIn("![", r["response"])
        self.assertFalse(any(a["tool"] == "generate_image" for a in r.get("actions", [])))

    def test_empty_reply_is_retried_once(self):
        p = make("guest", ["", "The capital of France is Paris."])
        r = p.chat("what is the capital of france")
        self.assertIn("Paris", r["response"])

    def test_image_intents(self):
        from core import intents

        class P:
            last_files, last_image, last_image_turn, conversation_history, last_lang = [], "", -99, [], "english"

        class PImg(P):
            last_image, last_image_turn, conversation_history = os.path.join(TMP, "dog.png"), 1, [1, 2]

        cases = [("Create a portrait of a dog.", P, "generate_image", {"prompt": "portrait of a dog"}),
                 ("draw a cat wearing sunglasses", P, "generate_image", {"prompt": "cat wearing sunglasses"}),
                 ("make it look like a watercolour painting", PImg, "edit_image",
                  {"instruction": "a watercolour painting"}),
                 ("how many people are in this picture", PImg, "detect_objects", {"objects": "people"}),
                 ("describe this image", PImg, "describe_image", {})]
        for msg, pcls, tool, args in cases:
            it = intents.match(msg, pcls())
            self.assertIsNotNone(it, msg)
            self.assertEqual(it.tool, tool, msg)
            for k, v in args.items():
                self.assertEqual(it.args.get(k), v, msg)
        self.assertIsNone(intents.match("make it look professional", P()))       # no image → not an edit
        self.assertNotEqual(getattr(intents.match("open paint", P()), "tool", ""), "generate_image")

    def test_box_parsing_and_resize_rule(self):
        from tools.images import parse_boxes, smart_size
        b = parse_boxes('```json\n[{"bbox_2d": [10, 20, 110, 220], "label": "Dog"}]\n```')
        self.assertEqual(b, [{"label": "dog", "box": [10.0, 20.0, 110.0, 220.0]}])
        for w, h in ((512, 512), (1920, 1080), (300, 900)):
            sw, sh = smart_size(w, h)
            self.assertEqual((sw % 28, sh % 28), (0, 0))
            self.assertTrue(28 * 28 * 1040 <= sw * sh <= 28 * 28 * 1240, (w, h, sw, sh))

    def test_generated_images_go_to_test_dir_and_endpoint_serves_only_image_folders(self):
        from tools.images import images_dir
        self.assertTrue(images_dir().startswith(TMP))
        from fastapi.testclient import TestClient
        from api.main import app
        c = TestClient(app)
        img = os.path.join(images_dir(), "t.png")
        from PIL import Image
        Image.new("RGB", (8, 8), "red").save(img)
        self.assertEqual(c.get("/image", params={"path": img}).status_code, 200)
        self.assertEqual(c.get("/image", params={"path": config.ADMIN_FILE}).status_code, 404)
        outside = os.path.join(TMP, "outside.png")
        Image.new("RGB", (8, 8), "blue").save(outside)
        self.assertEqual(c.get("/image", params={"path": outside}).status_code, 404)
        self.assertEqual(c.get("/image", params={"path": os.path.join(images_dir(), "..", "outside.png")}).status_code,
                         404)


class TestLiveFixes7Dec(unittest.TestCase):
    """From the real-PC run on 7 Dec (screen description, typos, fake 'Done', voice follow-ups)."""

    def test_vision_switches_to_safe_mode_after_gpu_garbage(self):
        from unittest import mock
        from core import llm as llm_mod
        llm_mod.set_vision_safe_mode(False)
        calls = []

        def fake_call(self, prompt, images, model, temperature, options):
            calls.append(dict(options or {}))
            if len(calls) == 1:
                raise llm_mod.LLMError('Ollama error 500: {"error":"prediction aborted, token repeat limit reached"}')
            return "A desktop with a mountain wallpaper."
        L = llm_mod.LLM()
        with mock.patch.object(llm_mod.LLM, "_vision_call", fake_call), \
                mock.patch.object(llm_mod.LLM, "has_model", lambda self, n: True):
            self.assertIn("mountain", L.vision("what is on screen", [b"x"]))
            self.assertTrue(llm_mod.vision_safe_mode())
            self.assertEqual(calls[1]["num_gpu"], config.VISION_SAFE_GPU_LAYERS)
            L.vision("again", [b"x"])                        # remembered: no failing GPU attempt first
            self.assertEqual(len(calls), 3)
            self.assertIn("num_gpu", calls[2])
        llm_mod.set_vision_safe_mode(False)
        self.assertTrue(llm_mod.looks_garbled("@@@@@@@@@@@@@@@@@@@@"))
        self.assertFalse(llm_mod.looks_garbled("The screen shows VS Code."))

    def test_placeholder_result_is_never_passed_off_as_real(self):
        p = make("guest", ["Done, the active window title is: [Title of the active window will be displayed here].",
                           "Done, the title is: [Title of the active window will be displayed here]."])
        r = p.chat("tell me the title of the active window")
        self.assertNotIn("will be displayed here", r["response"])

    def test_unrequested_code_is_redirected_to_a_tool(self):
        p = make("guest", ["```python\nimport pygetwindow as gw\nprint(gw.getActiveWindow())\n```\nWhat do you think?",
                           "I can't check that right now."])
        p.chat("hmm what am i even looking at right now")
        self.assertTrue(any("did not ask for code" in m["content"] for m in p.llm.calls[-1]["messages"]
                            if m["role"] == "user"))

    def test_follow_up_answers_and_corrections(self):
        from main import clean_slot_answer
        from core import intents
        self.assertEqual(clean_slot_answer("In YouTube, search BBS.", "query"), "BBS")
        self.assertEqual(clean_slot_answer("bbs gta6", "query"), "bbs gta6")
        p = make("guest")
        it = intents.match("Sorry, I said search BBS in YouTube.", p)
        self.assertEqual((it.tool, it.args.get("query")), ("search_in_browser", "bbs"))
        self.assertEqual(intents.match("what's on my screeen", p).tool, "describe_screen")
        self.assertIsNone(intents.match("sorry, I was rude", p))


class TestRealVoiceRun7Dec(unittest.TestCase):
    """From the user's real Akashvani session on 7 Dec night."""

    def test_spoken_commands_reach_the_right_tool(self):
        from core import intents
        p = make("guest")
        cases = [("My documents folder.", "open_folder", {"folder": "my documents"}),
                 ("Open akasha underscore test underscore slides dot pptx file.", "open_file",
                  {"filepath": "akasha_test_slides.pptx"}),
                 ("Let the timer for one minute.", "set_reminder", {"minutes": 1.0, "kind": "timer"}),
                 ("set a timer for five minutes", "set_reminder", {"minutes": 5.0}),
                 ("half an hour baad yaad dilana chai peena", "set_reminder", {"minutes": 30.0})]
        for msg, tool, args in cases:
            it = intents.match(msg, p)
            self.assertIsNotNone(it, msg)
            self.assertEqual(it.tool, tool, msg)
            for k, v in args.items():
                self.assertEqual(it.args.get(k), v, msg)
        both = intents.match("what time is it and the date", p)
        self.assertEqual(both.name, "time_date")
        self.assertIn(time.strftime("%Y"), both.text)

    def test_several_commands_in_one_message_all_run(self):
        p = make("guest")
        ran = []
        p._run_tool = lambda name, args: (ran.append((name, args)) or f"did {name}", [{"tool": name, "ok": True}])
        r = p.chat("Chrome kholo, notepad open karo, volume badhao, mujhe batao aaj kya karna hai")
        self.assertEqual([n for n, _ in ran], ["open_app", "open_app", "set_volume"])
        self.assertIn("mujhe batao aaj kya karna hai", r["response"])        # named, not silently dropped
        r = p.chat("what time is it · aaj ki date kya hai")
        self.assertIn("It's", r["response"])
        self.assertIn(time.strftime("%Y"), r["response"])
        self.assertIsNone(p._multi_commands("open notepad and write a poem about rain"))   # one command stays one

    def test_wake_word_keeps_the_commas(self):
        from voice.assistant import split_wake
        self.assertEqual(split_wake("Akasha, aaj kya haal hai? Chrome kholo, volume badhao."),
                         (True, "aaj kya haal hai? Chrome kholo, volume badhao."))
        self.assertEqual(split_wake("Hey Akasha."), (True, ""))
        self.assertEqual(split_wake("A kasha, open notepad"), (True, "open notepad"))
        self.assertEqual(split_wake("Hello, hello.")[0], False)

    def test_written_text_follows_the_language_of_the_request(self):
        p = make("guest", ["I am AKASHA."])
        p.last_lang = "english"
        p._compose("about yourself")
        self.assertIn("Write it in English", p.llm.calls[-1]["messages"][-1]["content"])
        p.last_lang = "hindi"
        p._compose("apne baare mein")
        self.assertIn("Hinglish", p.llm.calls[-1]["messages"][-1]["content"])

    def test_offline_voice_is_split_into_sentences(self):
        from voice import tts
        long = " ".join(f"This is sentence number {i} of a long answer." for i in range(12))
        pieces = tts._chunks_for_speech(long)
        self.assertLessEqual(len(pieces), 6)
        self.assertEqual(" ".join(pieces), long)


class TestTestPack7Dec(unittest.TestCase):
    """From the dry run of test_pack (7 Dec evening): file questions, CSV sums, remember, detection, weather."""

    def _csv(self):
        path = os.path.join(TMP, "budget_test.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write("date,item,category,amount_rupees\n2026-12-01,Bus pass,Travel,450\n2026-12-03,Lunch,Food,120\n"
                    "2026-12-04,Arduino sensor kit,Study,1250\n2026-12-06,Lunch,Food,140\n")
        return path

    def test_csv_totals_are_computed_by_python(self):
        from tools.files import table_facts
        facts = table_facts(self._csv())                 # the 7B model added 8 numbers up to 4,564 (real: 2,784)
        self.assertIn("total 1,960", facts)
        self.assertIn("highest 1,250 (Arduino sensor kit)", facts)
        self.assertIn("Food 260", facts)
        self.assertNotIn("by date", facts)

    def test_question_about_a_file_is_answered_from_the_file(self):
        p = make("guest", ["The most expensive item is the Arduino sensor kit (1,250)."])
        text, _ = p._run_tool("summarize_file", {"filepath": self._csv(), "focus": "which item was the most expensive?"})
        self.assertIn("Arduino", text)
        prompt = p.llm.calls[-1]["messages"][0]["content"]
        self.assertIn("EXACT FIGURES", prompt)
        self.assertIn("Question: which item", prompt)
        self.assertEqual(p.last_doc, self._csv())
        p.conversation_history.append({"user": "x", "akasha": text})
        it = __import__("core.intents", fromlist=["match"]).match("what did he spend the most on?", p)
        self.assertEqual((it.tool, it.args["filepath"]), ("summarize_file", self._csv()))

    def test_file_question_routes(self):
        from core import intents
        p = make("guest")
        it = intents.match("when is my MCAD exam according to akasha test notes?", p)
        self.assertEqual((it.tool, it.args["filepath"]), ("summarize_file", "akasha test notes"))
        it = intents.match("summarize akasha test notes focusing on IoT", p)
        self.assertEqual((it.args["filepath"], it.args["focus"]), ("akasha test notes", "IoT"))
        self.assertEqual(intents.match("which item in AKASHA_Test_Budget.csv was the most expensive?", p).args["filepath"],
                         "akasha_test_budget.csv")
        self.assertEqual(intents.match("where is AKASHA_Test_Resume.pdf", p).tool, "find_file")
        self.assertEqual(intents.match("open AKASHA_Test_Slides.pptx", p).tool, "open_file")
        self.assertEqual(intents.match("5 minute baad yaad dilana paani peena", p).args,
                         {"message": "paani peena", "minutes": 5.0})

    def test_remember_is_really_saved(self):
        p = make("guest")
        r = p.chat("remember that my favourite subject is IoT")
        self.assertTrue(any(a["tool"] == "remember_fact" and a["ok"] for a in r["actions"]))
        # A model that only *says* "Remembered" is challenged and then has to call the tool.
        p2 = make("guest", ["Remembered: you like cricket.", ("tool", "remember_fact", {"fact": "Likes cricket"}),
                            "Got it."])
        r2 = p2.chat("btw I really like cricket, keep that in mind")
        self.assertTrue(any(a["tool"] == "remember_fact" for a in r2["actions"]))

    def test_detection_prompt_and_labels(self):
        from tools.images import _short_label, _singular
        self.assertEqual(_short_label("every distinct object (people, animals, …)"), "object")
        self.assertEqual(_short_label("Laptop"), "laptop")
        self.assertEqual([_singular(w) for w in ("circles", "people", "boxes", "glasses", "potted plants", "bus")],
                         ["circle", "person", "box", "glass", "potted plant", "bus"])

    def test_question_about_a_shared_photo_goes_to_the_vision_model(self):
        from core import intents
        p = make("guest")
        img = os.path.join(TMP, "desk.png")
        __import__("PIL.Image", fromlist=["Image"]).new("RGB", (64, 64), "white").save(img)
        p.set_last_image(img)
        it = intents.match("is there a coffee mug in this photo?", p)
        self.assertEqual(it.tool, "describe_image")
        self.assertIn("coffee mug", it.args["question"])

    def test_weather_never_returns_a_web_page(self):
        from unittest import mock
        from tools import web

        class R:
            def __init__(self, body): self.body = body
            def read(self): return self.body
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(req, timeout=8):
            url = req.full_url
            if "wttr.in" in url:                                   # wttr.in sends HTML to browser User-Agents
                return R(b"<!DOCTYPE html><html><body>weather</body></html>")
            if "geocoding" in url:
                return R(json.dumps({"results": [{"name": "Ahmedabad", "latitude": 23.0, "longitude": 72.6}]}).encode())
            return R(json.dumps({"current": {"temperature_2m": 29.4, "apparent_temperature": 30.2, "weather_code": 0,
                                             "relative_humidity_2m": 40, "wind_speed_10m": 4}}).encode())
        with mock.patch.object(web.urllib.request, "urlopen", fake_urlopen):
            res = web.get_weather({"city": "Ahmedabad"}, None)
        self.assertTrue(res.ok)
        self.assertEqual(res.output, "Ahmedabad: Clear sky, +29°C (feels +30°C), humidity 40%, wind 4 km/h")


class TestVoice(unittest.TestCase):
    def test_slow_online_voice_falls_back_to_offline_fast(self):
        """Live 7 Dec: one edge-tts reply took 11.6 s on slow Wi-Fi. Never wait that long to speak."""
        import asyncio
        import time
        from unittest import mock
        from voice import tts

        async def slow_edge(*a, **k):
            await asyncio.sleep(3)
            return b"mp3"
        calls = []

        def fake_sapi(text):
            calls.append(text)
            return b"RIFF" + b"\0" * 200
        with mock.patch.object(tts, "_edge", slow_edge), mock.patch.object(tts, "_sapi_wav", fake_sapi), \
                mock.patch.object(config, "TTS_EDGE_TIMEOUT", 0.2), mock.patch.object(tts, "_edge_off_until", 0.0):
            t0 = time.time()
            data, mime = tts.synthesize("It's 5:32 PM.")
            self.assertEqual(mime, "audio/wav")
            self.assertLess(time.time() - t0, 1.5)
            self.assertTrue(tts.last_engine_note())               # the online voice is paused for a while
            t0 = time.time()
            self.assertEqual(tts.synthesize("Hello.")[1], "audio/wav")
            self.assertLess(time.time() - t0, 0.5)                 # …so the next reply doesn't wait again
        self.assertEqual(len(calls), 2)


class TestLivePanel8Dec(unittest.TestCase):
    """v2.3 UI: the live panel shows each action's real risk, refusals with their reason, the memories a reply
    used, and the chat box hides the admin password."""

    def test_actions_carry_the_worked_out_risk(self):
        p = make("guest")
        with _Stub(run_command="Windows IP Configuration") as s:
            r = p.chat("run ipconfig")
        self.assertEqual(s.calls[0][0], "run_command")
        self.assertEqual(r["actions"][0]["risk"], "safe")          # read-only: ran without asking
        r = p.chat("format C: using command")
        a = r["actions"][0]
        self.assertTrue(a["denied"])
        self.assertEqual(a["risk"], "blocked")
        self.assertIn("blocked list", a["reason"])

    def test_confirmed_action_is_marked(self):
        p = make("guest", [("tool", "run_command", {"command": "mkdir ui_panel_test_dir"})])
        with _Stub(run_command="done"):
            self.assertTrue(p.chat("make a folder with the terminal")["pending"])
            r = p.chat("yes")
        self.assertTrue(r["actions"][0]["confirmed"])

    def test_reply_lists_the_memories_it_used(self):
        p = make("guest", ["Your MCAD exam is on 21 January."])
        p.memory.store("User said: my MCAD exam is on 21 January 2027", "conversation")
        r = p.chat("when is my MCAD exam?")
        self.assertTrue(any("MCAD" in m for m in r["memories"]), r["memories"])
        self.assertEqual(make("guest").chat("battery kitni hai")["memories"], [])   # fast path: no search

    def test_password_prompt_tells_the_ui_to_mask(self):
        auth.set_password("test-secret-42")
        auth._failed.update({"count": 0, "locked_until": 0})
        p = make("guest")
        self.assertTrue(p.chat("I am Shivansh")["awaiting_password"])
        self.assertFalse(p.chat("cancel")["awaiting_password"])


class TestAkashvaniFollowup8Dec(unittest.TestCase):
    """Live 8 Dec: the UI said "no wake word needed", the user spoke a 5-second sentence and AKASHA answered
    "start with Akasha…". The window was checked after the sentence ended and Whisper (CPU, ~3 s) had transcribed
    it — by then it had closed. Now it is checked against the moment the user STARTED speaking."""
    SAID = "I did not know. Just saw that he will ask about implementation questions."

    def _run(self, started, followup_until, said=None):
        from unittest import mock
        from voice import assistant, stt
        calls, hints = [], []

        class P:
            last_lang = "english"
            def emit(self, e): hints.append(e.get("text", ""))
            def chat(self, msg, source="text"):
                calls.append(msg)
                return {"response": "ok", "voice_style": "neutral"}
        va = assistant.VoiceAssistant(lambda: P())
        va.say = lambda *a, **k: None
        va.followup_until = followup_until
        with mock.patch.object(stt, "transcribe", return_value=(said or self.SAID, "en")), \
                mock.patch.object(config, "REQUIRE_WAKE_WORD", True):
            va._handle(None, started=started)
        return calls, hints, va

    def test_sentence_started_inside_the_window_is_a_command(self):
        now = time.time()
        calls, _, va = self._run(started=now - 6, followup_until=now - 2)   # window closed mid-transcription
        self.assertEqual(calls, [self.SAID])
        self.assertGreater(va.followup_until, now)                          # …and a new window opens

    def test_a_short_pause_after_the_window_is_forgiven(self):
        now = time.time()
        calls, _, _ = self._run(started=now - 1.7, followup_until=now - 2)  # 0.3 s late (grace 0.6 s)
        self.assertEqual(calls, [self.SAID])

    def test_speech_after_the_window_still_needs_the_wake_word(self):
        now = time.time()
        calls, hints, _ = self._run(started=now - 0.5, followup_until=now - 5)
        self.assertEqual(calls, [])
        self.assertTrue(any("Akasha" in h for h in hints))
        calls, _, _ = self._run(started=now - 0.5, followup_until=now - 5, said="Akasha, what's the time?")
        self.assertEqual(len(calls), 1)
        self.assertIn("time", calls[0])

    def test_status_stays_awake_while_you_finish_the_sentence(self):
        from voice import assistant
        va = assistant.VoiceAssistant(lambda: None)
        now = time.time()
        va.followup_until = now - 1
        va._phrase_start = now - 4               # still talking, started inside the window
        self.assertTrue(va.status()["awake"])
        va._phrase_start = 0.0
        self.assertFalse(va.status()["awake"])


class TestChatsAndSettings8Dec(unittest.TestCase):
    """v2.4 UI: previous chats you can continue, and Settings → Nickname."""

    def test_new_chat_and_resume(self):
        import chat_history
        p = make("kartik", ["Paris is the capital of France.", "About 2.1 million people live in Paris."])
        first = p.chat_id
        self.assertEqual(p.chat("battery kitni hai")["chat_id"], first)
        p.chat("what is the capital of France?")
        second = p.new_chat()
        self.assertNotEqual(second, first)
        self.assertEqual(p.conversation_history, [])
        p.chat("what time is it")
        chats = chat_history.list_chats(p.user_id)
        self.assertEqual([c["id"] for c in chats[:2]], [second, first])       # newest first
        self.assertEqual(chats[1]["turns"], 2)
        self.assertTrue(chats[1]["title"].lower().startswith("battery"))
        self.assertNotIn("[SESSION START]", [c["title"] for c in chats])

        msgs = p.resume_chat(first)
        self.assertEqual(p.chat_id, first)
        self.assertEqual([m["role"] for m in msgs], ["user", "akasha"] * 2)
        self.assertEqual(p.conversation_history[-1]["user"], "what is the capital of France?")
        r = p.chat("how many people live there?")                            # continues the old chat
        self.assertEqual(r["chat_id"], first)
        self.assertIn("capital of France", json.dumps(p.llm.calls[-1]["messages"]))
        self.assertEqual(len(chat_history.get_chat(p.user_id, first)), 6)
        self.assertEqual(p.resume_chat("no-such-chat"), [])
        self.assertEqual(p.chat_id, first)                                    # unknown id changes nothing

    def test_old_messages_without_ids_are_grouped_by_time(self):
        import chat_history
        old = [{"user_id": "yash", "role": r, "message": m, "timestamp": t, "source": "text"}
               for r, m, t in [("user", "hello", "2026-12-01 10:00:00"), ("akasha", "hi", "2026-12-01 10:00:05"),
                               ("user", "and now?", "2026-12-01 10:20:00"), ("akasha", "yes", "2026-12-01 10:20:03"),
                               ("user", "next day", "2026-12-02 09:00:00"), ("akasha", "ok", "2026-12-02 09:00:02"),
                               ("akasha", "[SESSION START]", "2026-12-02 08:59:00")]]
        hist = chat_history.load_history()
        with open(chat_history.HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(hist + old, f)
        chats = [c for c in chat_history.list_chats("yash")]
        self.assertEqual([c["title"] for c in chats], ["next day", "hello"])
        self.assertEqual(chats[1]["turns"], 2)
        p = make("yash")
        self.assertEqual(len(p.resume_chat(chats[1]["id"])), 4)

    def test_nickname_is_saved_and_given_to_the_llm(self):
        p = make("vedant", ["Hey Vamp!"])
        self.assertEqual(p.memory.set_nickname('  Vamp<script>"  '), "Vampscript")
        self.assertEqual(make("vedant").memory.get_nickname(), "Vampscript")   # stored in the profile
        self.assertEqual(p.get_greeting()["nickname"], "Vampscript")
        p.chat("tell me something nice about poetry")
        self.assertIn("Likes to be called: Vampscript", json.dumps(p.llm.calls[-1]["messages"]))
        p.memory.set_nickname("")
        self.assertNotIn("Likes to be called", p.memory.get_profile_summary())


class TestRealRunFixes8Dec(unittest.TestCase):
    """v2.4.1, from the user's 8 Dec morning session: "open it" opened the wrong file, Hinglish was male / in
    Devanagari, small talk got "I didn't actually do that", a Windows Update check read out a folder hash, and
    paths and commands were spoken word by word."""

    def _files(self):
        d = tempfile.mkdtemp(dir=TMP)
        img, txt = os.path.join(d, "akasha_20261208_064429_wallpaper_of_a_llama.png"), os.path.join(d, "llama.txt")
        for f in (img, txt):
            with open(f, "w") as fh:
                fh.write("x")
        return img, txt

    def test_open_it_opens_the_newest_file_and_kinds_are_remembered(self):
        from core.intents import match
        p = make("guest")
        img, txt = self._files()
        p._after_tool("generate_image", {"prompt": "llama"}, True, {"image": img, "path": img})
        p._after_tool("save_file", {"filepath": txt}, True, {"path": txt})
        self.assertEqual(match("open it", p).args["filepath"], txt)               # live: opened the picture
        self.assertEqual(match("open that txt file", p).args["filepath"], txt)
        self.assertEqual(match("open the picture", p).args["filepath"], img)
        self.assertEqual(match("wo txt file kholo", p).args["filepath"], txt)
        p.new_chat()
        self.assertNotEqual(getattr(match("open the picture", p), "name", ""), "open_recent")   # new chat forgets

    def test_opening_a_search_result_keeps_the_list(self):
        p = make("guest")
        img, txt = self._files()
        p.last_files = [img, txt]
        p._after_tool("open_file", {"filepath": img}, True, {"path": img})
        self.assertEqual(p.last_files, [img, txt])                               # "open 2" still works next

    def test_in_notepad_write_and_save_in_downloads_is_a_fast_command(self):
        p = make("guest")
        seen = []
        p.open_and_write = lambda *a: seen.append(a) or "ok"
        r = p.chat("hey in notepad write brife about llama and save in downloads folder")
        self.assertEqual(r["tier"], "fast")
        self.assertEqual(seen, [("notepad", "write", "brife about llama", "downloads", "")])

    def test_hinglish_detection_and_feminine_grammar(self):
        from main import is_hinglish_or_hindi
        from personality.hinglish_polisher import HinglishPolisher as H
        self.assertTrue(is_hinglish_or_hindi("tumhe hindi nahi aati"))
        self.assertFalse(is_hinglish_or_hindi("open the downloads folder"))
        self.assertEqual(H.polish("Main kar sakta hoon, kal bataunga."), "Main kar sakti hoon, kal bataungi.")
        self.assertEqual(H.polish("क्या कर सकता हूं?"), "क्या कर सकती हूं?")
        self.assertEqual(H.polish("Tu karta hai, wo karega."), "Tu karta hai, wo karega.")   # not about AKASHA
        with open(os.path.join(ROOT, "akasha_core", "personality", "hinglish_examples.json"), encoding="utf-8") as f:
            shots = json.dumps(json.load(f)["dialogue_examples"][:4], ensure_ascii=False)
        for bad in ("pre-warmed", "Done!", "°C", "karunga", "sakta hoon"):
            self.assertNotIn(bad, shots)

    def test_devanagari_reply_to_roman_input_is_rewritten(self):
        p = make("shivansh", ["Arre बहुत आती हूं! क्या कर सकता हूं?", "Arre bahut aati hai! Bol kya karna hai?"])
        r = p.chat("tumhe hindi nahi aati")
        self.assertEqual(r["response"], "Arre bahut aati hai! Bol kya karna hai?")

    def test_small_talk_claim_is_dropped_not_replaced_by_the_fallback(self):
        from core.agent import HONEST_FALLBACK
        claim = "Main abhi tera folder khol diya. Sab badhiya hai boss!"
        p = make("guest", [claim, claim])
        r = p.chat("or bata kya chal raha")
        self.assertNotEqual(r["response"], HONEST_FALLBACK)
        self.assertEqual(r["response"], "Sab badhiya hai boss!")

    def test_ability_list_is_not_a_claim(self):
        from core.agent import unbacked_claims
        self.assertEqual(unbacked_claims("Main apps open karna, files save karna aur reminders set karna jaanti hoon.",
                                         []), [])
        self.assertTrue(unbacked_claims("Reminder set kar diya!", []))

    def test_windows_update_and_status_intents(self):
        from core.intents import match
        cases = {"Check whether my windows update are ready to install or not": ("check_windows_update", "check"),
                 "install windows updates": ("check_windows_update", "open"),
                 "What's the update about my system?": ("status_report", None),
                 "status report": ("status_report", None), "system ka haal batao": ("status_report", None)}
        for text, (tool, action) in cases.items():
            i = match(text)
            self.assertEqual(i.tool, tool, text)
            if action:
                self.assertEqual(i.args["action"], action, text)
        self.assertIsNone(match("what's the update on the cricket match"))
        self.assertIsNone(match("update my profile"))

    def test_update_summary_and_status_report_wording(self):
        import tools.status as st
        d = {"ok": True, "reboot": True, "last_search": None, "updates": [
            {"title": "2026-12 Cumulative Update for Windows 11 (KB5099999)", "downloaded": True, "severity": "Critical"},
            {"title": "ASUSTeK COMPUTER INC. Firmware Driver Update (10.1.2.321)", "downloaded": False}]}
        line = st.update_summary(d)
        self.assertIn("2 updates waiting, 1 ready to install, 1 not downloaded yet", line)
        self.assertIn("ASUSTeK Firmware Driver Update", line)
        self.assertIn("restart", line)
        self.assertNotIn("KB5099999", line)
        saved = {n: getattr(st, n) for n in ("_hardware", "_notifications", "_reminders", "windows_update_status",
                                             "_weather")}
        try:
            st._hardware = lambda: {"cpu": 7, "ram": 50, "disk_free_gb": 140, "disk_pct": 60, "battery": 15,
                                    "plugged": False}
            st._notifications = lambda: {"count": 2, "apps": [("WhatsApp", 2)]}
            st._reminders = lambda: []
            st.windows_update_status = lambda: d
            st._weather = lambda ctx: "Ahmedabad: Clear, +24°C"
            text = st.status_report_text(None, name="Shivu")
        finally:
            for n, f in saved.items():
                setattr(st, n, f)
        self.assertTrue(text.startswith("Here's your system update, Shivu:"))
        self.assertIn("Battery 15%, on battery", text)
        self.assertIn("2 notifications", text)
        self.assertIn("Heads-up: battery is low", text)

    def test_commands_paths_and_ids_are_not_spoken(self):
        from voice.tts import clean_for_speech
        from security.policy import PendingAction
        p = make("guest")
        cmd = "Get-ChildItem -Path 'C:\\Windows\\SoftwareDistribution\\Download' | Where-Object { $_.Name }"
        prompt = p.confirmation_prompt(PendingAction("run_command", {"command": cmd}, "run: " + cmd))
        self.assertIn("▸ " + cmd, prompt)                                         # shown on screen …
        spoken = clean_for_speech(prompt)
        self.assertNotIn("Get-ChildItem", spoken)                                  # … but not read out
        self.assertNotIn("yes / no", spoken)
        said = clean_for_speech("Opened C:\\Users\\Admin\\Pictures\\AKASHA\\akasha_20261208_064429_wallpaper_of_a_llama.png. "
                                "The name is `3a8500f70161927e28ee6e861c0d89d5`.")
        self.assertIn("wallpaper of a llama", said)
        self.assertNotIn("Users", said)
        self.assertNotIn("3a8500f7", said)

    def test_friendly_names_in_replies(self):
        from tools.base import friendly_name, short_dir
        home = os.path.expanduser("~")
        self.assertEqual(friendly_name(os.path.join(home, "Pictures", "AKASHA", "akasha_20261208_064429_cat.png")),
                         "cat.png")
        self.assertEqual(short_dir(os.path.join(home, "Pictures", "AKASHA", "x.png")), "Pictures › AKASHA")
        self.assertEqual(short_dir(os.path.join(home, "Downloads", "x.txt")), "Downloads")


class TestAdminPasswordChange8Dec(unittest.TestCase):
    """Live 8 Dec: "i want to change the admin's password" → the LLM asked for the new one, the user typed it into the
    chat and was told "Password changed" — nothing had changed, and the password went to the model and the history."""

    def setUp(self):
        auth.set_password("test-secret-42")
        auth._failed.update({"count": 0, "locked_until": 0})

    def tearDown(self):
        auth.set_password("test-secret-42")

    def test_masked_flow_changes_it_and_nothing_is_stored(self):
        p = make("shivansh", ["should never be used"])
        r = p.chat("i want to change the admin's password")
        self.assertTrue(r["awaiting_password"])
        self.assertIn("CURRENT", r["response"])
        self.assertIn("Wrong password", p.chat("not-it")["response"])
        self.assertIn("NEW", p.chat("test-secret-42")["response"])
        self.assertIn("too short", p.chat("Shiv#12")["response"])
        self.assertIn("once more", p.chat("Brand-New#2026")["response"])
        self.assertIn("didn't match", p.chat("Brand-New#2027")["response"])
        p.chat("Brand-New#2026")
        r = p.chat("Brand-New#2026")
        self.assertIn("changed ✅", r["response"])
        self.assertFalse(r["awaiting_password"])
        self.assertTrue(auth.verify("Brand-New#2026")[0])
        self.assertFalse(auth.verify("test-secret-42")[0])
        dump = json.dumps(p.conversation_history) + json.dumps(p.llm.calls)
        for secret in ("Brand-New#2026", "test-secret-42", "Shiv#12", "not-it"):
            self.assertNotIn(secret, dump)
        self.assertEqual(p.llm.calls, [])                                       # the model never saw any of it

    def test_forgotten_password_points_to_the_reset_script(self):
        """9 Dec: the user had forgotten the admin password and was locked out twice with no way forward."""
        first = auth.verify("wrong-1")[1]
        self.assertNotIn("set_admin_password", first)                 # one typo: no lecture yet
        self.assertIn("set_admin_password.py", auth.verify("wrong-2")[1])   # last attempt left
        self.assertIn("set_admin_password.py", auth.verify("wrong-3")[1])   # locked
        self.assertIn("set_admin_password.py", auth.verify("test-secret-42")[1])   # still locked
        auth._failed.update({"count": 0, "locked_until": 0})

    def test_cancel_and_voice_are_refused(self):
        p = make("guest")
        p.chat("change password")
        self.assertIn("unchanged", p.chat("cancel")["response"])
        r = p.chat("change the admin password", source="handsfree")
        self.assertIn("by voice", r["response"])
        self.assertIsNone(p.pw_change)
        self.assertNotEqual(make("guest", ["Open your router's page."]).chat("change the wifi password")["tier"],
                            "fast")

    def test_llm_password_claim_is_caught_and_admin_status_is_honest(self):
        from core.agent import unbacked_claims
        self.assertTrue(unbacked_claims("Password changed. New password confirmed.", []))
        p = make("shivansh", ["Hey boss!"])
        p.chat("hello there, tell me a fun fact about space")
        system = p.llm.calls[-1]["messages"][0]["content"]
        self.assertIn("ADMIN STATUS: NOT verified", system)


class TestGestures8Dec(unittest.TestCase):
    """v2.5: the old gesture server fired after 5 frames and pressed keys with pyautogui straight from the camera
    callback (no policy, no audit log). Now gesture_logic decides WHEN a gesture fires and the pipeline decides
    WHAT it does, through the tools, the policy and the audit log."""
    FPS = 30

    @classmethod
    def frames(cls, label, seconds, start=0.0, score=0.9, wrist=(0.5, 0.5), move=(0.0, 0.0)):
        n = int(seconds * cls.FPS)
        return [(start + i / cls.FPS, label, score,
                 None if label is None else (wrist[0] + move[0] * i, wrist[1] + move[1] * i)) for i in range(n)]

    @staticmethod
    def acts(frames):
        from gesture.gesture_logic import replay
        return [e.action for e in replay(frames)]

    # ── when does a gesture fire? ────────────────────────────────────────────
    def test_hold_fires_once_and_flashes_do_not(self):
        from gesture.gesture_logic import replay
        evs = replay(self.frames("Thumb_Up", 3.0))
        self.assertEqual([e.action for e in evs], ["yes"])              # held 3 s → still only once
        self.assertAlmostEqual(evs[0].t, 0.5, delta=0.05)
        self.assertEqual(self.acts(self.frames("Thumb_Up", 0.3)), [])   # a 0.3 s flash is not a command
        self.assertEqual(self.acts(self.frames("Thumb_Up", 2, score=0.6)), [])            # never reached 0.70
        self.assertEqual(self.acts(self.frames("Open_Palm", 2, wrist=(0.2, 0.5), move=(0.01, 0))), [])  # waving
        self.assertEqual(self.acts(self.frames("Pointing_Up", 2)), [])  # no action for pointing
        self.assertEqual(self.acts(self.frames("Closed_Fist", 2)), [])  # a fist means nothing outside swipe mode

    def test_hysteresis_flicker_release_and_cooldown(self):
        f = self.frames("Thumb_Up", 0.2) + self.frames("Thumb_Up", 0.6, start=0.2, score=0.55)
        self.assertEqual(self.acts(f), ["yes"])                         # 0.70 to start, 0.50 is enough to keep
        f = self.frames("Thumb_Up", 1.0)
        f[8] = (f[8][0], "None", 0.8, f[8][3])                          # one frame of "no gesture"
        self.assertEqual(self.acts(f), ["yes"])
        # drop the hand and show it again → fires again (RELEASE), but not within REPEAT_S (4 s) of the last one
        f = self.frames("Thumb_Up", 1.0) + self.frames(None, 0.5, start=1.0) + self.frames("Thumb_Up", 1.0, start=1.5)
        self.assertEqual(self.acts(f), ["yes"])
        f = self.frames("Thumb_Up", 1.0) + self.frames(None, 0.5, start=1.0) + self.frames("Thumb_Up", 1.0, start=4.6)
        self.assertEqual(self.acts(f), ["yes", "yes"])
        # a different gesture straight after → waits for the 1 s cooldown, then needs its own full hold
        from gesture.gesture_logic import replay
        evs = replay(self.frames("Thumb_Up", 0.6) + self.frames("Open_Palm", 2.0, start=0.6))
        self.assertEqual([e.action for e in evs], ["yes", "stop"])
        self.assertGreaterEqual(evs[1].t - evs[0].t, 1.0 + 0.4 - 0.05)

    def test_swipes_need_arming_and_ignore_the_return_stroke(self):
        swipe_left = lambda t: self.frames("Open_Palm", 0.25, start=t, wrist=(0.75, 0.5), move=(-0.04, 0))
        swipe_right = lambda t: self.frames("Open_Palm", 0.25, start=t, wrist=(0.25, 0.5), move=(0.04, 0))
        self.assertEqual(self.acts(swipe_left(0)), [])                  # not armed: a moving hand does nothing
        arm = self.frames("Victory", 0.7)
        self.assertEqual(self.acts(arm + self.frames(None, 0.2, start=0.7) + swipe_left(1.0)), ["arm", "next"])
        # left, the hand comes back right at once (ignored), then a real right swipe later = previous
        f = arm + swipe_left(1.0) + swipe_right(1.4) + self.frames(None, 1.5, start=1.7) + swipe_right(3.5)
        self.assertEqual(self.acts(f), ["arm", "next", "previous"])
        # ✊ turns swipe mode off; 20 s without a swipe does too
        fist = self.frames("Closed_Fist", 0.6, start=2.5)
        self.assertEqual(self.acts(arm + fist + swipe_left(4.0)), ["arm", "disarm"])
        self.assertEqual(self.acts(arm + self.frames(None, 0.1, start=21.0)), ["arm", "disarm"])
        rearm = self.frames(None, 1.0, start=0.7) + self.frames("Victory", 0.7, start=15.0)
        self.assertEqual(self.acts(arm + rearm + self.frames(None, 0.1, start=21.0)), ["arm"])  # ✌ again: quiet, extends

    def test_live_run_regressions(self):
        """From the first real-webcam run (8 Dec, ~20 fps, dim room): no swipe was caught, a relaxing hand fired a
        second ✋, and only half of the 🤟 frames reached 0.70."""
        arm = self.frames("Victory", 0.7)
        # the one swipe it partly tracked: 0.20 → 0.36 in 0.4 s with a 0.1 s dropout in the middle → previous
        seen = [(1.00, 0.20), (1.05, 0.23), (1.10, 0.23), (1.15, 0.22), (1.30, 0.34), (1.35, 0.36), (1.40, 0.36)]
        f = arm + self.frames(None, 0.2, start=0.7) + [(t, "None", 0.85, (x, 0.5)) for t, x in seen]
        self.assertEqual(self.acts(f), ["arm", "previous"])
        # a hand that runs out of the picture at the left edge = a swipe left (next)
        out = [(1.0 + i * 0.05, "Open_Palm", 0.8, (0.25 - i * 0.04, 0.5)) for i in range(6)]   # 0.25 → 0.05
        f = arm + self.frames(None, 0.2, start=0.7) + out + self.frames(None, 0.5, start=1.3)
        self.assertEqual(self.acts(f), ["arm", "next"])
        # slowly moving the hand while holding ✌ (0.10 in 0.6 s) is not a swipe
        drift = self.frames("Victory", 0.6, start=2.0, wrist=(0.40, 0.5), move=(-0.10 / 18, 0))   # 18 frames
        self.assertEqual(self.acts(arm + self.frames(None, 0.5, start=0.7) + drift), ["arm"])
        # ✋, the hand relaxes for 1 s, ✋ again 3 s later → one stop (REPEAT_S)
        f = self.frames("Open_Palm", 1.0) + self.frames("None", 1.0, start=1.0) + self.frames("Open_Palm", 1.0, start=2.0)
        self.assertEqual(self.acts(f), ["stop"])
        self.assertEqual(self.acts(self.frames("ILoveYou", 1.0, score=0.67)), ["wake"])

    # ── what does it do? (pipeline + policy) ─────────────────────────────────
    def _pending(self, p, tool_name, args):
        from security import policy
        p.pending = policy.PendingAction(tool_name, args, f"{tool_name} {args}")

    def test_thumbs_up_approves_only_reversible_actions(self):
        from unittest import mock
        import tools as tools_pkg
        from tools.base import ToolResult
        from security import policy
        from security.audit import recent
        R = tools_pkg.REGISTRY
        self.assertTrue(policy.gesture_can_approve(R["delete_file"], {"filepath": "x.txt"}, False)[0])
        for name, args in (("run_command", {"command": "del x"}), ("power", {"action": "shutdown"}),
                           ("send_whatsapp", {"contact": "Mom", "message": "hi"}), ("wipe_memory", {}),
                           ("empty_recycle_bin", {})):
            self.assertFalse(policy.gesture_can_approve(R[name], args, True)[0], name)

        p = make("guest")
        r = p.gesture("yes", "Thumb_Up", 0.93)
        self.assertFalse(r["ok"])
        self.assertIn("nothing waiting", r["text"])

        self._pending(p, "run_command", {"command": "Remove-Item C:\\temp\\x.txt"})
        r = p.gesture("yes", "Thumb_Up", 0.93)
        self.assertFalse(r["ok"])
        self.assertIn("can't approve", r["text"])
        self.assertIsNotNone(p.pending)                                 # still waiting for a real "yes"
        self.assertTrue(any(e["event"] == "gesture_approval_refused" for e in recent(10)))
        r = p.gesture("no", "Thumb_Down", 0.9)                          # 👎 may cancel anything
        self.assertTrue(r["ok"])
        self.assertIn("cancelled", r["text"].lower())
        self.assertIsNone(p.pending)

        calls = []

        def fake_execute(name, args, ctx):
            calls.append(name)
            return ToolResult(True, "Moved old_notes.txt to the Recycle Bin.")
        self._pending(p, "delete_file", {"filepath": "old_notes.txt"})
        with mock.patch.object(tools_pkg, "execute", fake_execute):
            r = p.gesture("yes", "Thumb_Up", 0.95)
        self.assertTrue(r["ok"])
        self.assertEqual(calls, ["delete_file"])
        self.assertIn("Recycle Bin", r["text"])
        ev = [e for e in p.events if e.get("kind") == "gesture_reply"][-1]
        self.assertEqual(ev["user"], "👍 (gesture: yes)")
        self.assertTrue(ev["actions"][0]["confirmed"])
        log = recent(10)
        self.assertTrue(any(e["event"] == "tool_executed_after_confirm" and e.get("source") == "gesture" for e in log))
        self.assertTrue(any(e["event"] == "gesture" and e["detail"] == "yes" for e in log))

    def test_password_prompt_ignores_gestures(self):
        p = make("guest")
        self._pending(p, "delete_file", {"filepath": "x.txt"})
        p.admin.awaiting_password = True
        r = p.gesture("yes", "Thumb_Up", 0.9)
        self.assertFalse(r["ok"])
        self.assertIn("password", r["text"])
        self.assertIsNotNone(p.pending)

    def test_swipe_presses_keys_through_the_tool_and_stop_silences(self):
        from unittest import mock
        import tools.system as system_tools
        import tools.winapi as winapi
        pressed = []
        p = make("guest")
        with mock.patch.object(system_tools, "press_keys", lambda k, times=1: pressed.append(k)), \
                mock.patch.object(winapi, "active_window_title", lambda: "deck.pptx - PowerPoint Slide Show"):
            r = p.gesture("next", "swipe_left", 0.8)
            self.assertTrue(r["ok"])
            self.assertIn("Next", r["text"])
            self.assertEqual(r["actions"][0]["tool"], "press_keys")
            p.gesture("previous", "swipe_right", 0.8)
        self.assertEqual(pressed, ["right", "left"])
        with mock.patch.object(system_tools, "press_keys", lambda k, times=1: pressed.append(k)), \
                mock.patch.object(winapi, "active_window_title", lambda: "AKASHA — आकाश"):
            r = p.gesture("next", "swipe_left", 0.8)
        self.assertFalse(r["ok"])                                       # never into AKASHA's own window
        self.assertEqual(pressed, ["right", "left"])
        with mock.patch.object(system_tools, "press_keys", lambda k, times=1: pressed.append(k)),                 mock.patch.object(winapi, "active_window_title", lambda: "Recording toolbar"):
            r = p.gesture("next", "swipe_left", 0.8)
        self.assertFalse(r["ok"])                                       # nor into a screen-recording toolbar
        self.assertIn("click your slides", r["text"])
        self.assertEqual(pressed, ["right", "left"])
        self.assertFalse(winapi.is_overlay_window("Snipping Tool notes.txt - Notepad"))
        with mock.patch.object(winapi, "stop_audio", lambda: True):
            self.assertEqual(p.gesture("stop", "Open_Palm", 0.9)["text"], "Stopped speaking.")
        self.assertFalse(p.gesture("rm -rf", "?", 1.0)["ok"])          # unknown actions do nothing
        kinds = [e["kind"] for e in p.events]
        self.assertIn("gesture", kinds)

    def test_api_endpoint(self):
        from fastapi.testclient import TestClient
        from api.main import app
        c = TestClient(app)
        r = c.post("/gesture", json={"action": "no", "gesture": "Thumb_Down", "confidence": 0.9, "user_id": "guest"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["ok"])
        self.assertIn("nothing waiting", r.json()["text"])


class TestFaces8Dec(unittest.TestCase):
    """v2.6: the webcam knows faces and says hello; the owner's face also unlocks admin mode (with limits)."""

    @staticmethod
    def vec(seed):
        import numpy as np
        v = np.random.default_rng(seed).normal(size=128)
        return v / np.linalg.norm(v)

    def noisy(self, base, n=8, noise=0.25, seed=0):
        import numpy as np
        rng = np.random.default_rng(seed)
        out = []
        for _ in range(n):
            v = base + noise * rng.normal(size=128) / np.sqrt(128)
            out.append([float(x) for x in v / np.linalg.norm(v)])
        return out

    def setUp(self):
        if os.path.exists(config.FACES_FILE):
            os.remove(config.FACES_FILE)

    def test_matching_needs_a_close_and_clear_winner(self):
        sys.path.insert(0, os.path.join(ROOT, "akasha_core", "gesture"))
        from face_logic import as_matrix, best_match
        a, b = self.vec(1), self.vec(2)
        people = [{"id": "a", "emb": as_matrix(self.noisy(a, seed=1))}, {"id": "b", "emb": as_matrix(self.noisy(b, seed=2))}]
        self.assertEqual(best_match(self.noisy(a, 1, seed=9)[0], people)[0], "a")
        self.assertEqual(best_match(self.noisy(b, 1, seed=9)[0], people)[0], "b")
        self.assertIsNone(best_match(a + b, people)[0])                 # halfway between two people: no winner
        self.assertIsNone(best_match(self.vec(3), people)[0])           # a stranger
        self.assertIsNone(best_match(a, [])[0])

    def test_tracker_needs_several_checks_and_greets_after_being_away(self):
        sys.path.insert(0, os.path.join(ROOT, "akasha_core", "gesture"))
        from face_logic import FaceTracker, pick_sample
        tr = FaceTracker()
        self.assertEqual(tr.update(0.0, ["b"]) + tr.update(0.33, []), [])          # one lucky frame greets nobody
        self.assertEqual(tr.update(1.0, ["a"]) + tr.update(1.33, ["a"]), [])
        self.assertEqual(tr.update(1.66, ["a"]), [{"type": "arrived", "id": "a", "greet": True}])
        self.assertEqual(tr.update(2.0, ["a"]), [])
        self.assertEqual(tr.update(6.0, []), [{"type": "left", "id": "a"}])
        back = [e for t in (10.0, 10.33, 10.66) for e in tr.update(t, ["a"])]       # back after 8 s: no new hello
        self.assertEqual(back, [{"type": "arrived", "id": "a", "greet": False}])
        tr.update(14.0, [])
        back = [e for t in (60.0, 60.33, 60.66) for e in tr.update(t, ["a"])]       # back after 45 s: hello again
        self.assertEqual(back, [{"type": "arrived", "id": "a", "greet": True}])
        self.assertEqual(tr.leave_all(), [{"type": "left", "id": "a"}])
        f = self.vec(5)
        self.assertIn("Look", pick_sample(0, 0, 0, None, []))
        self.assertIn("one face", pick_sample(0.95, 0.3, 2, None, []))
        self.assertIn("closer", pick_sample(0.95, 0.05, 1, f, []))
        self.assertIsNone(pick_sample(0.95, 0.3, 1, f, []))
        self.assertIn("Turn your head", pick_sample(0.95, 0.3, 1, f, [list(f)]))

    def test_face_store_validates_and_refuses_someone_elses_face(self):
        from core import faces
        a, b = self.vec(1), self.vec(2)
        p = faces.add_person("Shivansh", self.noisy(a), nickname="", owner=True, user_id="shivansh")
        self.assertEqual((p["role"], p["samples"]), ("owner", 8))
        self.assertNotIn("embeddings", faces.list_people()[0])           # the UI never gets face numbers
        with open(config.FACES_FILE, encoding="utf-8") as fh:
            self.assertNotIn("jpg", fh.read().lower())
        for bad in ([[0.1] * 127] * 5, self.noisy(a, n=2), [[float("nan")] * 128] * 5, "x"):
            with self.assertRaises(ValueError):
                faces.add_person("Bad", bad)
        with self.assertRaises(ValueError) as cm:                         # Shivansh's face saved as "Aman"
            faces.add_person("Aman", self.noisy(a, seed=7))
        self.assertIn("Shivansh", str(cm.exception))
        aman = faces.add_person("Aman <b>", self.noisy(b), nickname="Amu")
        self.assertEqual((aman["name"], aman["nickname"]), ("Aman b", "Amu"))   # brackets stripped
        again = faces.add_person("aman b", self.noisy(b, seed=3))        # same name = retake, same id
        self.assertEqual(again["id"], aman["id"])
        self.assertEqual(len(faces.list_people()), 2)
        self.assertEqual(faces.remove_person(aman["id"])["name"], "aman b")
        self.assertEqual(faces.remove_person("nope"), {})

    def test_api_add_face_needs_admin_and_a_one_time_token(self):
        from fastapi.testclient import TestClient
        from api.main import app, get_session
        c = TestClient(app)
        s = get_session("guest")
        s.admin.logout()
        r = c.post("/faces/enroll/start", json={"name": "Aman", "user_id": "guest"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("admin login", r.json()["detail"])
        s.admin.login()
        try:
            r = c.post("/faces/enroll/start", json={"name": "Aman", "nickname": "Amu", "user_id": "guest"})
            self.assertEqual(r.status_code, 200)
            token = r.json()["token"]
            body = {"token": token, "embeddings": self.noisy(self.vec(4))}
            r = c.post("/faces/enroll", json=body)
            self.assertTrue(r.json()["ok"], r.json())
            self.assertEqual(c.post("/faces/enroll", json=body).status_code, 403)     # a token works once
            self.assertEqual(c.post("/faces/enroll", json={**body, "token": "made-up"}).status_code, 403)
            d = c.get("/faces?user_id=guest").json()
            self.assertEqual([(p["name"], p["display"]) for p in d["people"]], [("Aman", "Amu")])
            self.assertNotIn("embeddings", d["people"][0])
            pid = d["people"][0]["id"]
            from core import faces as face_store
            ev = {"event": "here", "ids": [], "scores": {}}
            self.assertEqual(c.post("/face/event", json=ev).status_code, 403)               # no camera key
            self.assertEqual(c.post("/face/event", json=ev, headers={"X-Akasha-Camera": "guess"}).status_code, 403)
            ok = c.post("/face/event", json=ev, headers={"X-Akasha-Camera": face_store.camera_key()})
            self.assertEqual(ok.status_code, 200)
            s.admin.logout()
            self.assertEqual(c.delete(f"/faces/{pid}?user_id=guest").status_code, 403)
            s.admin.login()
            self.assertTrue(c.delete(f"/faces/{pid}?user_id=guest").json()["ok"])
        finally:
            s.admin.logout()

    def test_greets_by_nickname_once_and_never_grants_admin(self):
        from core import faces
        p = make("shivansh")
        p.memory.set_nickname("Shivu")
        me = faces.add_person("Shivansh", self.noisy(self.vec(1)), owner=True, user_id="shivansh")
        aman = faces.add_person("Aman", self.noisy(self.vec(2)), nickname="Amu")
        self.assertIn("camera is off", p.chat("who am I?")["response"])
        r = p.face_event("arrived", [me["id"]])
        self.assertIn("Shivu", r["text"])
        self.assertEqual(p.events[-1]["kind"], "face")
        self.assertFalse(p.is_admin)                                       # no match score sent → no unlock
        self.assertEqual(p.face_event("arrived", [me["id"]])["text"], "")  # not again within FACE_GREET_GAP_S
        self.assertIn("Amu", p.face_event("arrived", [aman["id"]])["text"])
        self.assertEqual(p.face_event("arrived", ["unknown"])["text"], "")
        reply = p.chat("who am I?")["response"]
        self.assertIn("Shivu (the owner)", reply)
        self.assertIn("Amu", reply)
        self.assertIn("Admin mode is OFF", reply)
        p.face_event("off")
        self.assertIn("camera is off", p.who_is_here())
        r = p.chat("are you sure the admin is speaking?")["response"]
        self.assertIn("OFF", r)
        self.assertIn("owner's face", r)

    def test_owner_face_unlocks_admin_with_limits(self):
        from unittest import mock
        from core import faces
        auth._failed.update({"count": 0, "locked_until": 0})
        p = make("shivansh")
        p.memory.set_nickname("Shivu")
        me = faces.add_person("Shivansh", self.noisy(self.vec(1)), owner=True, user_id="shivansh")
        aman = faces.add_person("Aman", self.noisy(self.vec(2)))
        r = p.face_event("arrived", [aman["id"]], scores={aman["id"]: 0.95})
        self.assertFalse(p.is_admin)                                       # team faces only get a hello
        r = p.face_event("arrived", [me["id"]], scores={me["id"]: 0.50})
        self.assertFalse(p.is_admin)                                       # below FACE_ADMIN_MATCH (0.55)
        with mock.patch.object(auth, "is_configured", lambda: True):
            r = p.chat("admin login")
        self.assertFalse(p.is_admin)
        self.assertIn("can't see the owner's face clearly", r["response"])
        p.chat("cancel")
        p.face_event("here", [me["id"], aman["id"]], scores={me["id"]: 0.81})
        r = p.chat("admin login")                                          # owner in view, clear match
        self.assertTrue(p.is_admin)
        self.assertIn("recognised your face, Shivu", r["response"])
        self.assertIn("owner's face", p.chat("am i the admin?")["response"])
        self.assertIn("your face unlocked it", p.chat("who am I?")["response"])
        log = open(os.path.join(TMP, "security_audit.log"), encoding="utf-8").read()
        self.assertIn('"detail": "face: Shivu"', log)
        p.chat("admin logout")
        p.face_event("left", [me["id"]])
        r = p.face_event("arrived", [me["id"]], scores={me["id"]: 0.80})  # walking up to the PC unlocks it
        self.assertTrue(p.is_admin)
        self.assertIn("Admin mode ON", r["text"])
        self.assertTrue(p.events[-1]["admin"])
        with mock.patch.object(config, "FACE_ADMIN_AWAY_S", 0):            # the owner leaves → it locks
            p.face_event("left", [me["id"]])
            time.sleep(0.01)
            self.assertFalse(p.is_admin)
        self.assertEqual(p.events[-1]["action"], "admin_off")
        with mock.patch.object(auth, "is_configured", lambda: True):       # "with password" never uses the face
            p.face_event("arrived", [me["id"]], scores={me["id"]: 0.80})
            p.chat("admin logout")
            r = p.chat("admin login with password")
        self.assertFalse(p.is_admin)
        self.assertTrue(p.admin.awaiting_password)
        p.chat("cancel")
        with mock.patch.object(config, "FACE_UNLOCKS_ADMIN", False),                 mock.patch.object(auth, "is_configured", lambda: True):    # the switch turns face unlock off
            r = p.chat("admin login")
            self.assertFalse(p.is_admin)
            self.assertIn("password", r["response"])
            p.chat("cancel")
            self.assertIn("switched off", p.chat("admin login with face")["response"])
        p.chat("cancel")
        p.face_event("off")
        with mock.patch.object(auth, "is_configured", lambda: True):
            r = p.chat("admin login with face")
        self.assertIn("camera is off", r["response"])
        p.chat("cancel")
        self.assertEqual(auth._failed["count"], 0)                         # none of it counted as a wrong password

def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
