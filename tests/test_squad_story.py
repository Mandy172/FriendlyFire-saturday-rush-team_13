"""Squad Story slides, plan maths, sanitising, backdrops, photos, fonts, sharing, and the chat page with flags on."""
import io
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

import squad_story as story
from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history

RESORT = story.resort()
PRICE = {a["id"]: a["price_per_person_inr"] for a in RESORT["activities"]}
EMPTY = Path(tempfile.mkdtemp(prefix="empty-"))  # no photos, no fonts


def sample_plan(**kw):
    args = dict(activity_ids=["rafting"], people=4, date="2026-12-12", time="11:00", held=4, budget=5000)
    args.update(kw)
    return story.build_plan(**args)


def digits_only(s):
    return re.sub(r"\D", "", s)


class Slides(unittest.TestCase):
    def test_five_1080x1920_pngs(self):
        pngs = story.render_story(sample_plan(), "Raft Rats", "fun", "Budget mode: activated.", photo_dir=EMPTY)
        self.assertEqual(len(pngs), 5)
        for png in pngs:
            self.assertTrue(png.startswith(b"\x89PNG"))
            self.assertEqual(Image.open(io.BytesIO(png)).size, (1080, 1920))

    def test_totals_from_resort_prices(self):
        for ids in (["rafting"], ["kayaking"], ["zipline"], ["camping"], ["rafting", "zipline"]):
            for people in (1, 3, 7):
                plan = sample_plan(activity_ids=ids, people=people, budget=None)
                per = sum(PRICE[i] for i in ids)
                self.assertEqual((plan["per_person"], plan["total"]), (per, per * people))
        plan = sample_plan(budget=5000)  # 900 x 4 = 3600
        self.assertEqual(plan["under_budget"], 1400)
        texts = " | ".join(story.build_slides(plan, photo_dir=EMPTY)[2].texts)
        for s in ("Rs 900", "Rs 3,600", "Rs 1,400 under budget", "Not booked yet"):
            self.assertIn(s, texts)

    def test_model_numbers_are_ignored(self):
        plan = story.build_plan(["rafting", "bungee"], 2)  # unknown ids dropped; no price input exists
        self.assertEqual((plan["activity_ids"], plan["total"]), (["rafting"], 1800))
        self.assertIsNone(story.build_plan(["bungee"], 2))

    def test_footer_on_every_slide(self):
        for c in story.build_slides(sample_plan(), photo_dir=EMPTY):
            self.assertIn("Made by Team Friendly Fire", c.texts)

    def test_slide_titles(self):
        slides = story.build_slides(sample_plan(), photo_dir=EMPTY)
        for c, title in zip(slides, ("Your squad's trip, in 5 slides", "Your #1 pick", "The numbers", "Your vibe",
                                     "Ready when you are"), strict=False):
            self.assertIn(title, c.texts)
        last = slides[4].texts
        for s in ("Pawna Lake Adventures (concept)", "Not booked yet. The owner confirms.", "Made-up demo data"):
            self.assertIn(s, last)

    def test_vibes(self):
        self.assertEqual(story.vibe_for(["rafting", "kayaking"])[0], "Splash Seeker")
        self.assertEqual(story.vibe_for(["zipline"])[0], "Adrenaline Chaser")
        self.assertEqual(story.vibe_for(["camping"])[0], "Lakeside Chill Master")
        self.assertEqual(story.vibe_for(["rafting", "camping"])[0], "Squad of Chaos")
        texts = story.build_slides(sample_plan(), photo_dir=EMPTY)[3].texts
        self.assertIn("Thrill meter (for fun, concept)", texts)

    def test_plain_mode_has_neutral_caption(self):
        plain = story.build_slides(sample_plan(), mode="plain", punchline="ignored joke", photo_dir=EMPTY)[3].texts
        self.assertIn(story.NEUTRAL_CAPTION, plain)
        self.assertNotIn("ignored joke", plain)
        fun = story.build_slides(sample_plan(), mode="fun", punchline="A joke.", photo_dir=EMPTY)[3].texts
        self.assertIn("A joke.", fun)

    def test_no_phone_or_name_on_slides_or_link(self):
        squad = story.sanitize_squad_name("Asha 9876543210 crew", banned_words=CUSTOMER["name"].split())
        slides = story.build_slides(sample_plan(), squad, photo_dir=EMPTY)
        link = story.whatsapp_link(story.share_text(sample_plan(), squad))
        everything = " ".join(t for c in slides for t in c.texts) + " " + unquote(link)
        self.assertNotIn(PHONE, digits_only(everything))
        self.assertNotIn("98765", everything)
        for word in CUSTOMER["name"].split():
            self.assertNotIn(word.lower(), everything.lower())

    def test_no_metadata_in_pngs(self):
        for png in story.render_story(sample_plan(), photo_dir=EMPTY):
            img = Image.open(io.BytesIO(png))
            self.assertEqual(dict(img.getexif()), {})
            self.assertNotIn("exif", img.info)

    def test_zip(self):
        pngs = story.render_story(sample_plan(), photo_dir=EMPTY)
        with zipfile.ZipFile(io.BytesIO(story.zip_slides(pngs))) as z:
            self.assertEqual(len(z.namelist()), 5)


class SquadName(unittest.TestCase):
    def test_sanitised(self):
        cases = {
            "  Raft Rats  ": "Raft Rats",
            "": "Your squad",
            None: "Your squad",
            "Line one\nLine two": "Line one Line two",
            "<b>Bold</b> <script>alert(1)</script>Crew": "Bold alert(1) Crew",
            "**Stars** _under_ `code`": "Stars under code",
            "A" * 40: "A" * 24,
            "Squad #1 🚣 rocks!": "Squad 1 rocks!",
            "Call 98765 43210": "Call",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                out = story.sanitize_squad_name(raw)
                self.assertEqual(out, expected)
                self.assertLessEqual(len(out), 24)
                self.assertNotIn("\n", out)
                self.assertNotIn("<", out)

    def test_customer_name_removed(self):
        self.assertEqual(story.sanitize_squad_name("Asha's Raft Crew", ["Asha", "Verma"]), "Raft Crew")
        self.assertEqual(story.sanitize_squad_name("asha verma", ["Asha", "Verma"]), "Your squad")


class Backdrops(unittest.TestCase):
    def test_illustrations_for_all_four_without_photos(self):
        for activity in ("rafting", "kayaking", "zipline", "camping"):
            with self.subTest(activity):
                img, kind = story.backdrop(activity, photo_dir=EMPTY)
                self.assertEqual(kind, "illustration")
                self.assertGreater(len(img.getcolors(maxcolors=100000) or []), 3)  # actually drawn
                slide = story.build_slides(sample_plan(activity_ids=[activity]), photo_dir=EMPTY)[1]
                self.assertEqual(slide.backdrop, "illustration")
                self.assertIn("Illustration", slide.texts)

    def test_photo_replaces_illustration_and_exif_is_stripped(self):
        photos = Path(tempfile.mkdtemp(prefix="photos-"))
        exif = Image.Exif()
        exif[0x010F] = "TestCam"  # Make
        exif[0x8825] = {1: "N", 2: (18.0, 45.0, 0.0), 3: "E", 4: (73.0, 30.0, 0.0)}  # GPS
        Image.new("RGB", (800, 1000), (0, 200, 0)).save(photos / "kayaking.jpg", exif=exif.tobytes())
        with Image.open(photos / "kayaking.jpg") as original:
            self.assertTrue(original.getexif().get_ifd(0x8825))  # the input has GPS

        cleaned = story.clean_photo(photos / "kayaking.jpg")
        self.assertEqual(dict(cleaned.getexif()), {})
        self.assertEqual(cleaned.info, {})

        slide = story.build_slides(sample_plan(activity_ids=["kayaking"]), photo_dir=photos)[1]
        self.assertEqual(slide.backdrop, "photo")
        self.assertIn("Photo: Team 13", slide.texts)
        self.assertNotIn("Illustration", slide.texts)
        png = slide.png()
        img = Image.open(io.BytesIO(png)).convert("RGB")
        r, g, b = img.getpixel((540, 600))
        self.assertTrue(g > 150 and r < 60 and b < 60)
        self.assertEqual(dict(Image.open(io.BytesIO(png)).getexif()), {})
        self.assertNotIn(b"Exif", png)
        self.assertNotIn(b"TestCam", png)

    def test_broken_photo_falls_back(self):
        photos = Path(tempfile.mkdtemp(prefix="photos-"))
        (photos / "rafting.jpg").write_bytes(b"not a jpeg")
        self.assertEqual(story.backdrop("rafting", photo_dir=photos)[1], "illustration")


class Fonts(unittest.TestCase):
    def test_missing_fonts_fall_back(self):
        self.assertEqual(story.missing_fonts(EMPTY), ["Poppins-Bold.ttf", "Poppins-Medium.ttf"])
        pngs = story.render_story(sample_plan(), font_dir=EMPTY, photo_dir=EMPTY)
        self.assertEqual(len(pngs), 5)
        self.assertIsNotNone(story.render_meme_card("broke", font_dir=EMPTY))


class Sharing(unittest.TestCase):
    def test_link_encoding(self):
        text = story.share_text(sample_plan(), "Raft & Roll!")
        link = story.whatsapp_link(text)
        self.assertTrue(link.startswith("https://wa.me/?text="))
        encoded = link[len("https://wa.me/?text="):]
        self.assertNotRegex(encoded, r"[ \n&#?+]")
        self.assertEqual(unquote(encoded), text)
        self.assertIn("Raft & Roll!", text)
        self.assertIn("Not booked yet. The owner confirms.", text)

    def test_no_phone_in_link(self):
        link = story.whatsapp_link("Call me on 98765 43210 or +91-9876543210")
        self.assertNotIn("98765", unquote(link))
        self.assertNotIn(PHONE, digits_only(unquote(link)))


class PlanDetection(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def test_priced_reply_gives_plan(self):
        d = chat.get_reply_details(history("we are 4 people, budget 5000, kayaking?"),
                                   client=_env.reply_with("Lake Kayaking is Rs 500 per person, Rs 2,000 for 4."),
                                   customer=CUSTOMER, tone=None)
        self.assertEqual(d["plan"], {"activity_ids": ["kayaking"], "people": 4, "date": None, "time": None,
                                     "held": 0, "budget": 5000, "status": None})

    def test_held_booking_gives_plan(self):
        def script(tools, **_):
            tools["save_enquiry"](customer_name="x", phone="x", activity="rafting", date="2026-12-12", time="15:00",
                                  group_size=2, summary="s", promised="p", needs_owner=False, ages=[20, 22],
                                  weights_kg=[60, 70])
            return "I've held 2 places for you at 15:00 on Saturday 2026-12-12. The owner will confirm on WhatsApp."
        d = chat.get_reply_details(history("rafting sat 15:00 for 2, ages 20 and 22, 60 and 70 kg"),
                                   client=_env.fake_client(script), customer=CUSTOMER)
        self.assertEqual(d["plan"]["held"], 2)
        self.assertEqual((d["plan"]["activity_ids"], d["plan"]["date"]), (["rafting"], "2026-12-12"))

    def test_no_plan_without_price_or_for_menu(self):
        d = chat.get_reply_details(history("hi"), client=_env.reply_with("Hello! How can I help?"), customer=CUSTOMER)
        self.assertIsNone(d["plan"])
        menu = "Rafting Rs 900, kayaking Rs 500, zipline Rs 400, camping Rs 1200 per person."
        d = chat.get_reply_details(history("prices?"), client=_env.reply_with(menu), customer=CUSTOMER)
        self.assertIsNone(d["plan"])


def story_doc(at):
    """The srcdoc of the story iframe on the page."""
    frames = [el for el in at.main if getattr(el, "type", None) == "iframe"]
    if not frames:  # nested inside chat messages and containers
        frames = [el for el in _walk(at.main) if getattr(el, "type", None) == "iframe"]
    return frames[-1].proto.srcdoc


def _walk(node):
    for child in getattr(node, "children", {}).values() if isinstance(getattr(node, "children", None), dict) else getattr(node, "children", []) or []:
        yield child
        yield from _walk(child)


class ChatPageFlagsOn(unittest.TestCase):
    def setUp(self):
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details)
        chat.TONE_MODE = chat.SQUAD_STORY = True
        self.tones = []

        def fake_details(messages, customer=None, tone=None, **_):
            self.tones.append(tone)
            return chat.get_reply_details.__wrapped_real__(
                messages, client=_env.reply_with("Lake Kayaking is Rs 500 per person."), customer=customer, tone=tone)
        fake_details.__wrapped_real__ = self.saved[2]
        chat.get_reply_details = fake_details

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details = self.saved

    def app(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
        at.session_state["role"] = "customer"
        at.session_state["phone"] = PHONE
        at.session_state["name"] = CUSTOMER["name"]
        at.session_state["returning"] = False
        at.run()
        self.assertFalse(at.exception)
        return at

    def test_selector_story_and_memory(self):
        at = self.app()
        selector = at.get("segmented_control")[0]
        self.assertEqual(selector.value, "Auto")

        at.chat_input[0].set_value("bro im broke lol, kayak price? we are 3 people").run()
        self.assertFalse(at.exception)
        self.assertEqual(self.tones[-1]["mode"], "fun")
        self.assertIsNone(db.get_tone_pref(PHONE))  # inferred fun is never saved
        reply = at.session_state["messages"][-1]
        self.assertTrue(reply["punchline"])
        self.assertEqual(reply["meme"], "broke")
        self.assertEqual(reply["plan"]["activity_ids"], ["kayaking"])

        at.button(key="story-open-1").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["story"], {"index": 1, "page": 0, "shuffle": 0})
        at.text_input(key="squad_name-1").set_value("Asha's Lake Crew").run()
        doc = story_doc(at)
        self.assertEqual(doc.count('<section class="page'), 6)
        self.assertIn("Lake Crew", doc)
        self.assertNotIn("Asha", doc)
        self.assertNotIn(PHONE, digits_only(doc))
        self.assertIn("Rs 1,500 total", unquote(doc))
        first = re.search(r'<div class="h2 cream">([^<]+)</div>', doc.split('data-page="5"')[1]).group(1)
        at.button(key="story-shuffle-1").click().run()
        self.assertEqual((at.session_state["story"]["shuffle"], at.session_state["story"]["page"]), (1, 4))
        doc = story_doc(at)
        second = re.search(r'<div class="h2 cream">([^<]+)</div>', doc.split('data-page="5"')[1]).group(1)
        self.assertNotEqual(first, second)

        at.get("segmented_control")[0].set_value("Make it fun").run()
        self.assertEqual(db.get_tone_pref(PHONE), "fun")
        at.chat_input[0].set_value("just tell me the price of rafting").run()
        self.assertFalse(at.exception)
        self.assertEqual(db.get_tone_pref(PHONE), "plain")
        self.assertEqual(self.tones[-1]["mode"], "plain")
        self.assertEqual(at.get("segmented_control")[0].value, "Straight answers")
        last = at.session_state["messages"][-1]
        self.assertNotIn("punchline", last)
        self.assertNotIn("meme", last)
        self.assertIn("plan", last)  # plain customers still get the story button

    def test_returning_customer_starts_with_saved_pref(self):
        db.set_tone_pref(PHONE, "fun")
        at = self.app()
        at.chat_input[0].set_value("hi").run()
        self.assertEqual(self.tones[-1]["mode"], "fun")
        self.assertEqual(self.tones[-1]["reason"], "saved preference: make it fun")


if __name__ == "__main__":
    unittest.main()
