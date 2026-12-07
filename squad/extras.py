"""For-fun extras: vibe meters (seeded, not real data), the squad anthem and music search links, story sizing."""
from __future__ import annotations

import hashlib
import json
import random
from urllib.parse import quote

from squad.plan import ROOT, _load, sanitize_squad_name, vibe_for

# =====================================================================================================================
# Squad Story v2: seeded "for fun" meters, a squad anthem, one 1080x1920 Squad Card PNG and the on-screen HTML story.
# =====================================================================================================================

SONGS_PATH = ROOT / "data" / "songs.json"



METER_NAMES = ("Hype", "Chaos", "Chill", "Squad Energy")



METER_LABEL = "Vibe meter · for fun, not real data"



METER_MIN, METER_MAX = 58, 97



SHARE_URL = "https://friendlyfire.streamlit.app"  # the public demo link from the README



SHARE_HINT = "Tap Share, then choose Instagram Story or Messages."



INSTAGRAM_LINK = "instagram://story-camera"



PAGE_COUNT = 6



# Layout of the story card (sizes in CSS px). The card is 9:16; its height is min(78vh, 760px) on desktop and it
# uses the full width on screens narrower than 600px. The iframe is the card plus these margins (no inner scroll).
STORY_MAX_HEIGHT = 760



STORY_VH = 0.78



STORY_NARROW = 600



STORY_PAD_X, STORY_PAD_TOP, STORY_PAD_BOTTOM = 12, 8, 24



def story_iframe_height(card_height: float = STORY_MAX_HEIGHT) -> int:
    """Iframe height for a card of this height: the card plus its top and bottom margin (room for its shadow)."""
    return int(round(card_height)) + STORY_PAD_TOP + STORY_PAD_BOTTOM



def story_seed(plan: dict, squad_name: str) -> int:
    """A stable number from the plan values and the squad name (same squad, same numbers on every rerun)."""
    key = {k: plan.get(k) for k in ("activity_ids", "people", "date", "time", "held", "budget")}
    key["squad"] = sanitize_squad_name(squad_name)
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")



def hype_meters(plan: dict, squad_name: str) -> dict[str, int]:
    """Four playful meters, 58 to 97, skewed high. Seeded, so they never change for the same squad and plan.
    Not measured: always shown with METER_LABEL."""
    rng = random.Random(story_seed(plan, squad_name))
    meters = {}
    for name in METER_NAMES:
        value = METER_MIN + (METER_MAX - METER_MIN) * rng.betavariate(2.6, 1.3)
        meters[name] = min(max(round(value), METER_MIN), METER_MAX)
    return meters



# ---------- squad anthem ----------

def songs() -> dict:
    """The anthem list (data/songs.json)."""
    return _load(SONGS_PATH)



def anthem_bucket(plan: dict, broke: bool = False) -> str:
    """broke_budget when the chat was about a tight budget, or the plan uses 80% or more of a stated budget;
    otherwise the vibe category: water, thrill, calm or mixed."""
    budget = plan.get("budget")
    if broke or (budget and plan["total"] >= 0.8 * budget):
        return "broke_budget"
    return vibe_for(plan["activity_ids"])[1]



def anthem_order(plan: dict, squad_name: str, broke: bool = False,
                 song_data: dict | None = None) -> tuple[str, list[dict]]:
    """The bucket's songs in a seeded order: the anthem is entry 0, each Shuffle moves one step on."""
    bucket = anthem_bucket(plan, broke)
    entries = [dict(e) for e in (song_data or songs())["buckets"][bucket]]
    random.Random(story_seed(plan, squad_name) ^ 0xA17E).shuffle(entries)
    return bucket, entries



def pick_anthem(plan: dict, squad_name: str, shuffle: int = 0, broke: bool = False,
                song_data: dict | None = None) -> dict:
    """{"title", "artist", "bucket"}: always an entry of data/songs.json. shuffle=n is the n-th shuffle; two
    consecutive shuffles never give the same song when the bucket has more than one."""
    bucket, order = anthem_order(plan, squad_name, broke, song_data)
    song = order[shuffle % len(order)]
    return {"title": song["title"], "artist": song["artist"], "bucket": bucket}



def _song_query(song):
    return f"{song['title']} {song['artist']}"



def spotify_search(song: dict) -> str:
    """A Spotify search link for the song (opens the public search page)."""
    return "https://open.spotify.com/search/" + quote(_song_query(song), safe="")



def ytmusic_search(song: dict) -> str:
    """A YouTube Music search link for the song."""
    return "https://music.youtube.com/search?q=" + quote(_song_query(song), safe="")
