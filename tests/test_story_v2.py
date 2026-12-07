"""Squad Story v2: seeded meters, squad anthem, the HTML story, the Squad Card PNG and share links."""
import html
import io
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

import squad_story as story
from tests import _env  # noqa: F401  (temp database, quiet logs)
from tests._env import CUSTOMER, PHONE

RESORT = {a["id"]: a["price_per_person_inr"] for a in story.resort()["activities"]}
SONGS = story.songs()["buckets"]
ALL_SONGS = {(s["title"], s["artist"]) for bucket in SONGS.values() for s in bucket}
EVIL = '<script>alert("x")</script> Rock\'n "Roll"'


def plan(ids=("rafting",), people=4, date="2026-12-12", time="11:00", held=4, budget=None):
    return story.build_plan(list(ids), people, date, time, held, budget)


def digits_only(s):
    return re.sub(r"\D", "", s)


def pages_of(doc):
    return re.findall(r'<section class="page.*?</section>', doc, re.S)


class Meters(unittest.TestCase):
    def test_same_inputs_same_values(self):
        self.assertEqual(story.hype_meters(plan(), "Raft Rats"), story.hype_meters(plan(), "Raft Rats"))
        self.assertEqual(story.hype_meters(plan(), "  Raft Rats "), story.hype_meters(plan(), "Raft Rats"))

    def test_inputs_change_values(self):
        variants = {tuple(story.hype_meters(plan(people=n), "Raft Rats").values()) for n in range(1, 9)}
        self.assertGreater(len(variants), 1)

    def test_range_and_names(self):
        seen = []
        for n in range(1, 40):
            for name in ("A", "Raft Rats", "Squad 7"):
                m = story.hype_meters(plan(people=n), name)
                self.assertEqual(tuple(m), story.METER_NAMES)
                seen += m.values()
        self.assertTrue(all(58 <= v <= 97 for v in seen))
        self.assertGreater(sum(seen) / len(seen), (58 + 97) / 2)  # skewed high

    def test_label_says_for_fun(self):
        self.assertIn("for fun", story.METER_LABEL)
        doc = story.story_html(plan(), "Raft Rats")
        self.assertIn(html.escape(story.METER_LABEL), doc)
        card = story.build_card(plan(), "Raft Rats")
        self.assertIn(story.METER_LABEL, card.texts)


class Songs(unittest.TestCase):
    def test_file_shape(self):
        self.assertEqual(set(SONGS), {"water", "thrill", "calm", "mixed", "broke_budget"})
        for bucket, entries in SONGS.items():
            self.assertEqual(len(entries), 6, bucket)
            for e in entries:
                self.assertEqual(set(e), {"title", "artist"})
                self.assertTrue(e["title"].strip() and e["artist"].strip())

    def test_choice_comes_from_file_and_bucket(self):
        cases = [(("rafting",), None, False, "water"), (("zipline",), None, False, "thrill"),
                 (("camping",), None, False, "calm"), (("rafting", "camping"), None, False, "mixed"),
                 (("kayaking",), None, True, "broke_budget"), (("kayaking",), 2100, False, "broke_budget")]
        for ids, budget, broke, bucket in cases:
            for n in range(12):
                song = story.pick_anthem(plan(ids, budget=budget), "Squad", shuffle=n, broke=broke)
                self.assertEqual(song["bucket"], bucket)
                self.assertIn((song["title"], song["artist"]), ALL_SONGS)
                self.assertIn({"title": song["title"], "artist": song["artist"]}, SONGS[bucket])

    def test_stable_anthem(self):
        self.assertEqual(story.pick_anthem(plan(), "Raft Rats"), story.pick_anthem(plan(), "Raft Rats"))

    def test_shuffle_never_repeats(self):
        for name in ("A", "Raft Rats", "Squad 7", "Your squad"):
            for ids in (("rafting",), ("zipline",), ("camping",), ("rafting", "zipline")):
                songs = [story.pick_anthem(plan(ids), name, shuffle=n) for n in range(15)]
                for a, b in zip(songs, songs[1:], strict=False):
                    self.assertNotEqual(a, b)
                self.assertEqual(len({(s["title"], s["artist"]) for s in songs[:6]}), 6)  # all 6 before a repeat

    def test_search_links(self):
        song = {"title": "Don't Stop Me Now", "artist": "Queen"}
        self.assertEqual(story.spotify_search(song), "https://open.spotify.com/search/Don%27t%20Stop%20Me%20Now%20Queen")
        self.assertEqual(story.ytmusic_search(song),
                         "https://music.youtube.com/search?q=Don%27t%20Stop%20Me%20Now%20Queen")
        song = {"title": "Money, Money, Money", "artist": "ABBA"}
        self.assertEqual(unquote(story.spotify_search(song).rsplit("/", 1)[1]), "Money, Money, Money ABBA")


class StoryHtml(unittest.TestCase):
    def setUp(self):
        self.doc = story.story_html(plan(budget=5000), EVIL, "fun", "Budget mode: activated.",
                                    card_png=story.render_card(plan(budget=5000), EVIL))

    def test_six_pages_each_with_footer(self):
        pages = pages_of(self.doc)
        self.assertEqual(len(pages), 6)
        for page in pages:
            self.assertIn("Made by Team Friendly Fire", page)
        titles = ("Your squad", "Your #1 pick", "The numbers", "Your vibe", "Your squad anthem", "Share it")
        for page, title in zip(pages, titles, strict=False):
            self.assertIn(html.escape(title), page)

    def test_no_external_images(self):
        doc = self.doc
        self.assertNotRegex(doc, r'(?i)<img\b')
        self.assertNotRegex(doc, r'(?i)<image\b')
        self.assertNotRegex(doc, r'(?i)url\(\s*["\']?https?:')
        self.assertNotRegex(doc, r'(?i)src\s*=\s*["\']?https?:')
        self.assertNotRegex(doc, r'(?i)https?://[^"\s]+\.(png|jpe?g|gif|webp|svg)\b')
        external = set(re.findall(r'https?://[^/"\s]+', doc))
        allowed = {"https://fonts.googleapis.com", "https://fonts.gstatic.com", "https://wa.me",
                   "https://open.spotify.com", "https://music.youtube.com", story.SHARE_URL}
        self.assertLessEqual(external, allowed)
        self.assertEqual(doc.count("<svg"), 2)  # the activity art and the grain overlay, both inline

    def test_squad_name_escaped(self):
        doc = self.doc
        self.assertNotIn("<script>alert", doc)
        self.assertNotIn('alert("x")', doc)
        self.assertNotIn("Rock'n", doc)  # the apostrophe is escaped everywhere, in HTML and in the JSON data
        self.assertEqual(doc.count("<script"), 2)  # only the app's own data and code blocks
        squad = story.sanitize_squad_name(EVIL)
        self.assertEqual(squad, "alert(x) Rock'n Roll")
        self.assertIn(html.escape(squad, quote=True), doc)

    def test_escaping_does_not_trust_sanitising(self):
        self.assertEqual(story._e('<b a="1">\'&'), "&lt;b a=&quot;1&quot;&gt;&#x27;&amp;")
        self.assertNotIn("</script", story._json_for_script({"t": "</script><script>"}))

    def test_numbers_page(self):
        p3 = pages_of(self.doc)[2]
        for s in ("Rs 900", "Rs 3,600", "Rs 1,400", story.NOT_BOOKED):
            self.assertIn(html.escape(s), p3)

    def test_vibe_page(self):
        p4 = pages_of(self.doc)[3]
        for name in story.METER_NAMES:
            self.assertIn(html.escape(name), p4)
        self.assertIn("Splash Seeker", p4)
        self.assertIn("Budget mode: activated.", p4)
        plain = pages_of(story.story_html(plan(), "S", "plain", "A joke"))[3]
        self.assertIn(story.NEUTRAL_CAPTION, plain)
        self.assertNotIn("A joke", plain)

    def test_share_page(self):
        p6 = pages_of(self.doc)[5]
        for s in ('id="ss-share"', ">Download image<", 'href="instagram://story-camera"',
                  "best effort, may not open on every phone", 'href="https://wa.me/?text=', ">Copy text<",
                  "Tap Share, then choose Instagram Story or Messages.", "can't post to Instagram"):
            self.assertIn(s, p6)
        self.assertIn("nav.canShare({files: [file]})", self.doc)  # Web Share with the PNG as a file
        self.assertIn("url: data.url", self.doc)  # then text and link
        self.assertIn("download();", self.doc)  # then a download

    def test_anthem_page(self):
        p5 = pages_of(self.doc)[4]
        self.assertIn("https://open.spotify.com/search/", p5)
        self.assertIn("https://music.youtube.com/search?q=", p5)
        self.assertNotRegex(p5, r"(?i)<(audio|video|iframe)\b")

    def test_reduced_motion(self):
        self.assertIn("prefers-reduced-motion: reduce", self.doc)
        self.assertIn("aspect-ratio:9/16", self.doc)

    def test_all_four_activities_have_art(self):
        for a in ("rafting", "kayaking", "zipline", "camping"):
            svg = story.activity_svg(a)
            self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
            self.assertNotIn("http", svg.replace('xmlns="http', ""))
        self.assertNotEqual(story.activity_svg("rafting"), story.activity_svg("camping"))


class SquadCard(unittest.TestCase):
    def test_size_and_totals(self):
        for ids, people in ((("rafting",), 4), (("camping",), 3), (("kayaking", "zipline"), 6)):
            p = plan(ids, people=people)
            per = sum(RESORT[i] for i in ids)
            self.assertEqual((p["per_person"], p["total"]), (per, per * people))
            card = story.build_card(p, "Raft Rats")
            self.assertIn(story.money(per), card.texts)
            self.assertTrue(any(story.money(per * people) in t for t in card.texts))
            png = card.png()
            self.assertEqual(Image.open(io.BytesIO(png)).size, (1080, 1920))

    def test_card_content(self):
        p = plan()
        anthem = story.pick_anthem(p, "Raft Rats")
        texts = story.build_card(p, "Raft Rats").texts
        for s in ("YOUR #1 PICK", "River Rafting", "HYPE", "SQUAD ANTHEM", f"{anthem['title']} · {anthem['artist']}",
                  "Made by Team Friendly Fire"):
            self.assertIn(s, texts)

    def test_missing_fonts_fall_back_and_log_filename(self):
        empty = Path(tempfile.mkdtemp(prefix="nofonts-"))
        story._FONTS_LOGGED.clear()
        with self.assertLogs("pawna.story", level="WARNING") as logged:  # the structured log (logs.py)
            png = story.render_card(plan(), "Raft Rats", font_dir=empty)
        self.assertEqual(Image.open(io.BytesIO(png)).size, (1080, 1920))
        self.assertIn("Poppins-Bold.ttf", "\n".join(logged.output))
        self.assertIn("Poppins-Medium.ttf", "\n".join(logged.output))


class Privacy(unittest.TestCase):
    def test_no_phone_or_name_anywhere(self):
        squad = story.sanitize_squad_name(f"{CUSTOMER['name']} {PHONE} crew", CUSTOMER["name"].split())
        p = plan()
        anthem = story.pick_anthem(p, squad)
        card = story.build_card(p, squad)
        doc = story.story_html(p, squad, card_png=card.png())
        text = story.share_text(p, squad, anthem)
        links = [story.whatsapp_link(text), story.spotify_search(anthem), story.ytmusic_search(anthem)]
        # The embedded PNG is base64 (random letters and digits); its own content is checked through card.texts.
        doc = re.sub(r'"png": "[A-Za-z0-9+/=]*"', '"png": ""', doc)
        for blob in [doc, " ".join(card.texts), text, *map(unquote, links), unquote(doc)]:
            self.assertNotIn(PHONE, digits_only(blob))
            self.assertNotIn("98765", blob)
            for word in CUSTOMER["name"].split():
                self.assertNotIn(word.lower(), blob.lower())


class ShareLinks(unittest.TestCase):
    def test_whatsapp_encoding(self):
        p = plan()
        anthem = {"title": "Don't Stop Me Now", "artist": "Queen"}
        text = story.share_text(p, "Raft & Roll!", anthem)
        link = story.whatsapp_link(text)
        body = link[len("https://wa.me/?text="):]
        self.assertTrue(link.startswith("https://wa.me/?text="))
        self.assertNotRegex(body, r"[ \n&#?+'\"]")
        self.assertEqual(unquote(body), text)
        self.assertIn("Squad anthem: Don't Stop Me Now by Queen", text)

    def test_links_in_html_are_attribute_escaped(self):
        doc = story.story_html(plan(), "Raft & Roll!")
        hrefs = re.findall(r'href="([^"]*)"', doc)
        self.assertTrue(any(h.startswith("https://wa.me/?text=") for h in hrefs))
        for h in hrefs:
            self.assertNotIn("<", h)
            self.assertNotRegex(h.replace("&amp;", ""), r"&(?!#)")


if __name__ == "__main__":
    unittest.main()


class SquadStoryOff(unittest.TestCase):
    """SQUAD_STORY off (tone dial still on): no plan, no story button, no iframe; the reply is unchanged."""

    def setUp(self):
        from tests._env import chat, db
        self.chat, self.db = chat, db
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details)
        chat.SQUAD_STORY, chat.TONE_MODE = False, True
        real = chat.get_reply_details

        def fake(messages, customer=None, tone=None, **_):
            return real(messages, client=_env.reply_with("Lake Kayaking is Rs 500 per person."), customer=customer,
                        tone=tone)
        chat.get_reply_details = fake

    def tearDown(self):
        self.chat.TONE_MODE, self.chat.SQUAD_STORY, self.chat.get_reply_details = self.saved

    def test_off(self):
        d = self.chat.get_reply_details(_env.history("we are 4, kayaking price?"), customer=CUSTOMER)
        self.assertEqual((d["reply"], d["plan"]), ("Lake Kayaking is Rs 500 per person.", None))
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
        at.session_state["role"], at.session_state["phone"] = "customer", PHONE
        at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
        at.run()
        at.chat_input[0].set_value("What is the price of kayaking for 4 people?").run()
        self.assertFalse(at.exception)
        self.assertNotIn("plan", at.session_state["messages"][-1])
        self.assertEqual([b for b in at.button if "Squad" in (b.label or "")], [])
        self.assertNotIn("<section", str(at.main))


class Layout(unittest.TestCase):
    """Layout of the story viewer: the iframe height is computed from the card, and v1 viewer styles are gone."""

    def test_iframe_height_is_card_plus_margin(self):
        margin = story.STORY_PAD_TOP + story.STORY_PAD_BOTTOM
        self.assertEqual(story.story_iframe_height(), story.STORY_MAX_HEIGHT + margin)
        self.assertEqual(story.story_iframe_height(562), 562 + margin)  # 1280x720: min(78vh, 760) = 561.6
        self.assertEqual(story.STORY_MAX_HEIGHT, 760)
        self.assertEqual((story.STORY_VH, story.STORY_NARROW), (0.78, 600))

    def test_card_sizing_rules_reach_the_page(self):
        import json
        doc = story.story_html(plan(), "Raft Rats")
        data = json.loads(re.search(r'<script type="application/json" id="ss-data">(.*?)</script>', doc).group(1))
        self.assertEqual(data["layout"], {"maxH": 760, "vh": 0.78, "narrow": 600, "padX": story.STORY_PAD_X,
                                          "padTop": story.STORY_PAD_TOP, "padBottom": story.STORY_PAD_BOTTOM})
        self.assertIn("frameElement.style.height = Math.ceil(h + L.padTop + L.padBottom)", doc)
        self.assertIn("vw < L.narrow ? avail", doc)
        self.assertIn("html,body{overflow:hidden}", doc)  # no inner scrollbar

    def test_old_viewer_styles_are_gone(self):
        import ui
        for old in ("card-story", "pv-dot", "stImage", "stDownloadButton", "stLinkButton"):
            self.assertNotIn(old, ui.CSS)
        self.assertIn('[class*="st-key-squad-story"] {{ background: transparent'.replace("{{", "{"), ui.CSS)
        self.assertIn("padding-bottom: calc(9rem", ui.CSS)
        self.assertIn('[class*="st-key-story-controls"] { flex-wrap: wrap', ui.CSS)

    def test_story_container_is_not_a_generic_card(self):
        source = (_env.ROOT / "pages" / "chat.py").read_text()
        self.assertIn('key=f"squad-story-{index}"', source)
        self.assertNotIn('key=f"card-story', source)  # "card-*" keys get the white bordered panel
        self.assertIn('st.iframe(doc, height="content")', source)
        self.assertIn("components.html(doc, height=story.story_iframe_height())", source)
