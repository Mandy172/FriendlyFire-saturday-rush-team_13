"""Shared look: pitch-deck palette, neo-brutalist cards, fonts. Visual only, no app logic."""
import html
import re

import streamlit as st

CREAM, WHITE, INK, RED, YELLOW, GREY, BUBBLE = "#FEF4DB", "#FFFFFF", "#131313", "#EA4839", "#F4B300", "#ECECEB", "#FFE9A8"

CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@800&family=Inter:wght@400;500;600;700&display=swap');

/* ---------- base ---------- */
.stApp {{ background: {CREAM}; color: {INK}; }}
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp td, .stApp th, .stApp [data-testid="stMarkdownContainer"] {{ font-family: 'Inter', sans-serif; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {{ font-family: 'Poppins', sans-serif; font-weight: 800; color: {INK};
  letter-spacing: -0.01em; }}
.stApp h1 {{ font-size: clamp(1.8rem, 6vw, 2.9rem); line-height: 1.1; }}
.stApp h3 {{ font-size: 1.25rem; }}
.block-container {{ max-width: 1200px; padding-left: 1rem; padding-right: 1rem; }}
.stApp [data-testid="stCaptionContainer"] {{ color: #3d3d3d; }}

/* ---------- buttons: red, black border, hard shadow that moves on hover ---------- */
.stApp .stButton > button, .stApp .stFormSubmitButton > button {{
  background: {RED}; color: {WHITE}; border: 2px solid {INK}; border-radius: 14px;
  box-shadow: 4px 4px 0 {INK}; font-weight: 700; transition: transform .08s ease, box-shadow .08s ease;
  max-width: 100%; white-space: normal; }}
.stApp .stButton > button p, .stApp .stFormSubmitButton > button p {{ color: {WHITE}; font-weight: 700; }}
.stApp .stButton > button:hover, .stApp .stFormSubmitButton > button:hover {{
  transform: translate(2px, 2px); box-shadow: 2px 2px 0 {INK}; border-color: {INK}; color: {WHITE}; background: {RED}; }}
.stApp .stButton > button:active, .stApp .stFormSubmitButton > button:active {{
  transform: translate(4px, 4px); box-shadow: 0 0 0 {INK}; }}
.stApp .stButton > button:focus:not(:active), .stApp .stFormSubmitButton > button:focus:not(:active) {{
  border-color: {INK}; color: {WHITE}; }}
.stApp .stButton > button:disabled {{ background: {GREY}; color: #777; box-shadow: none; transform: none; }}
.stApp .stButton > button:disabled p {{ color: #777; }}

/* suggestion chips on an empty chat: white with the same border and shadow */
.stApp .st-key-suggestions .stButton > button {{ background: {WHITE}; color: {INK}; }}
.stApp .st-key-suggestions .stButton > button p {{ color: {INK}; }}
.stApp .st-key-suggestions .stButton > button:hover {{ background: {BUBBLE}; color: {INK}; }}

/* ---------- inputs and select boxes: white, 2px black border ---------- */
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="textarea"],
.stApp [data-baseweb="select"] > div {{ background: {WHITE}; border: 2px solid {INK}; border-radius: 14px; }}
.stApp [data-baseweb="input"] input, .stApp [data-baseweb="base-input"] input, .stApp textarea {{ background: {WHITE}; color: {INK}; }}
.stApp [data-baseweb="input"] > div, .stApp [data-baseweb="base-input"] {{ border: none; background: {WHITE}; }}
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="select"] > div:focus-within {{ box-shadow: 3px 3px 0 {RED}; }}
.stApp [data-testid="stChatInput"] {{ background: {WHITE}; border: 2px solid {INK}; border-radius: 14px; box-shadow: 4px 4px 0 {INK}; }}
.stApp [data-testid="stChatInput"] textarea {{ background: {WHITE}; }}
.stApp [data-testid="stBottom"] > div {{ background: {CREAM}; }}

/* ---------- forms, expanders ---------- */
.stApp [data-testid="stForm"] {{ border: none; padding: 0; }}  /* forms sit inside cards: no box inside a box */
.stApp [data-testid="stExpander"] details {{ background: {WHITE}; border: 2px solid {INK}; border-radius: 14px; }}

/* ---------- cards: any container with a key starting "card" ---------- */
.stApp [class*="st-key-card"] {{ background: {WHITE}; border: 2px solid {INK}; border-radius: 14px;
  box-shadow: 6px 6px 0 {INK}; padding: 1rem 1.1rem; }}

/* ---------- sidebar ---------- */
.stApp [data-testid="stSidebar"] {{ background: {WHITE}; border-right: 2px solid {INK}; }}
.stApp [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color: {INK}; font-weight: 600; }}

/* ---------- metric tiles ---------- */
.stApp [data-testid="stMetric"] {{ background: {WHITE}; border: 2px solid {INK}; border-radius: 14px;
  box-shadow: 6px 6px 0 {INK}; padding: .7rem .9rem; }}
.stApp [data-testid="stMetricValue"] {{ font-family: 'Poppins', sans-serif; font-weight: 800; }}
.stApp [data-testid="stMetricLabel"] p {{ font-weight: 600; }}

/* ---------- tables (header colour and borders also come from config.toml) ---------- */
.stApp [data-testid="stDataFrame"] {{ border: 2px solid {INK}; border-radius: 14px; overflow: hidden; background: {WHITE}; }}

/* ---------- chat bubbles ---------- */
.stApp [data-testid="stChatMessage"] {{ border-radius: 14px; padding: .8rem 1rem; }}
.stApp [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {{
  background: {WHITE}; border: 2px solid {RED}; }}
.stApp [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  background: {BUBBLE}; border: 2px solid {INK}; }}

/* ---------- pills ---------- */
.pv-pills {{ display: flex; flex-wrap: wrap; gap: .4rem; align-items: center; margin: .15rem 0 .35rem; }}
.pv-pill {{ display: inline-block; font: 700 .72rem/1 'Inter', sans-serif; letter-spacing: .04em; text-transform: uppercase;
  padding: .38rem .65rem; border: 2px solid {INK}; border-radius: 999px; white-space: nowrap; }}
.pv-pill-concept, .pv-pill-confirmed_by_data {{ background: {YELLOW}; color: {INK}; }}
.pv-pill-needs_owner, .pv-pill-request {{ background: {RED}; color: {WHITE}; }}
.pv-pill-confirmed_by_owner {{ background: {INK}; color: {WHITE}; }}
.pv-pill-open {{ background: {GREY}; color: {INK}; }}
.pv-pill-released, .pv-pill-done, .pv-pill-muted {{ background: transparent; color: #6b6b6b; border-color: #9a9a9a; }}
.pv-pill-info {{ background: {WHITE}; color: {INK}; }}

/* ---------- slots board cards ---------- */
.pv-slots {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: .8rem; margin: .3rem 0 1rem; }}
.pv-slot {{ background: {WHITE}; border: 2px solid {INK}; border-radius: 14px; box-shadow: 4px 4px 0 {INK};
  padding: .65rem .75rem; font-family: 'Inter', sans-serif; color: {INK}; min-width: 0; }}
.pv-slot .act {{ font: 800 .95rem/1.2 'Poppins', sans-serif; overflow-wrap: anywhere; }}
.pv-slot .when {{ font-size: .8rem; color: #3d3d3d; margin: .15rem 0 .4rem; }}
.pv-slot .left {{ font: 800 1.5rem/1 'Poppins', sans-serif; }}
.pv-slot .left small {{ font: 600 .75rem 'Inter', sans-serif; }}
.pv-slot .nums {{ font-size: .72rem; color: #3d3d3d; margin-top: .35rem; }}
.pv-slot.full {{ background: {RED}; color: {WHITE}; }}
.pv-slot.full .when, .pv-slot.full .nums {{ color: {WHITE}; }}

/* ---------- login ---------- */
.stApp .st-key-hero {{ text-align: center; }}
.stApp .st-key-hero h1 {{ font-size: clamp(2.2rem, 8vw, 3.6rem); text-align: center; }}
.stApp .st-key-hero .pv-pills {{ justify-content: center; }}
.stApp .st-key-hero [data-testid="stCaptionContainer"] {{ text-align: center; }}

/* ---------- hide Streamlit chrome that clutters the design ---------- */
/* heading link icons (also turned off with anchor=False on every heading) */
.stApp [data-testid="stHeaderActionElements"], .stApp h1 a[href^="#"], .stApp h2 a[href^="#"], .stApp h3 a[href^="#"] {{ display: none !important; }}
/* "Press Enter to submit form" and the 0/20 character counter inside inputs (limits still apply) */
.stApp [data-testid="InputInstructions"] {{ display: none !important; }}

/* Streamlit toolbar, coloured top line, "running" widget, old main menu and footer.
   Nothing that opens or closes the sidebar is hidden here. */
.stApp [data-testid="stToolbar"], .stApp [data-testid="stDecoration"], .stApp [data-testid="stStatusWidget"],
#MainMenu, footer {{ display: none !important; }}

/* Log out bar at the top of logged-in pages */
.stApp .st-key-account-bar {{ margin-bottom: .25rem; }}
.stApp .st-key-account-bar [data-testid="stCaptionContainer"] {{ color: {INK}; font-weight: 600; }}
.stApp .st-key-account-bar .stButton > button {{ padding: .25rem .9rem; min-height: 0; }}

/* ---------- tone selector on the chat page (segmented control): same border, shadow and red as our buttons ---------- */
.stApp .st-key-tone-bar {{ margin: .1rem 0 .4rem; gap: .6rem; flex-wrap: wrap; }}
.stApp .st-key-tone-bar .st-key-story-top .stButton > button, .stApp .st-key-story-top button {{ min-height: 0;
  padding: .35rem .9rem; box-shadow: 4px 4px 0 {INK}; }}
.stApp .st-key-tone-bar [data-testid="stCaptionContainer"] {{ color: {INK}; font-weight: 700; }}
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] {{ border: 2px solid {INK}; border-radius: 14px;
  box-shadow: 4px 4px 0 {INK}; background: {WHITE}; overflow: hidden; width: fit-content; max-width: 100%; }}
.stApp .st-key-tone-bar button[data-testid^="stBaseButton-segmented_control"] {{ background: {WHITE}; color: {INK};
  border: none; border-radius: 0; font-weight: 700; min-height: 0; padding: .35rem .8rem; }}
.stApp .st-key-tone-bar button[data-testid^="stBaseButton-segmented_control"] p {{ color: {INK}; font-weight: 700; }}
.stApp .st-key-tone-bar button[data-testid="stBaseButton-segmented_controlActive"] {{ background: {RED}; }}
.stApp .st-key-tone-bar button[data-testid="stBaseButton-segmented_controlActive"] p {{ color: {WHITE}; }}

/* ---------- Squad Story: no panel around it; the card inside the iframe is the only visible frame ---------- */
.stApp [class*="st-key-squad-story"] {{ background: transparent; border: none; box-shadow: none; padding: 0; }}
.stApp [class*="st-key-squad-story"] iframe {{ display: block; width: 100%; max-width: 100%; border: 0;
  background: transparent; color-scheme: light; }}
/* the reply bubble that holds an open story drops its own white panel and red border */
.stApp [data-testid="stChatMessage"]:has([class*="st-key-squad-story"]) {{ background: transparent;
  border-color: transparent; padding-left: 0; padding-right: 0; }}
/* controls under the story wrap on narrow screens and never overflow */
.stApp [class*="st-key-story-controls"] {{ flex-wrap: wrap; gap: .6rem; }}
.stApp [class*="st-key-story-controls"] .stButton {{ max-width: 100%; }}
/* chat page: room under the last element so nothing hides behind the fixed chat input */
.stApp:has([data-testid="stChatInput"]) [data-testid="stMain"] .block-container {{
  padding-bottom: calc(9rem + env(safe-area-inset-bottom, 0px)); }}

/* ---------- phones: no horizontal scrolling ---------- */
/* clip, not hidden: hidden would turn the app into a second scroll box and break scrolling to new messages */
.block-container {{ overflow-x: clip; }}
@media (max-width: 640px) {{
  .block-container {{ padding-left: .7rem; padding-right: .7rem; padding-top: 2.5rem; }}
  .stApp [class*="st-key-card"] {{ box-shadow: 4px 4px 0 {INK}; padding: .8rem; }}
  .pv-slots {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }}
  .stApp [data-testid="stMetric"] {{ box-shadow: 4px 4px 0 {INK}; }}
}}
"""

STATUS_LABELS = {"needs_owner": "Needs owner", "confirmed_by_data": "Holding", "confirmed_by_owner": "Confirmed by owner",
                 "open": "Open", "released": "Released", "done": "Done"}


def inject_css():
    """Style-only st.html goes to the event container, so it takes no space on the page."""
    st.html(f"<style>{CSS}</style>")


# Chat page: smooth auto-scroll to the newest message. Installed once per page load (guarded), it watches the page
# for new chat bubbles, the "Thinking..." spinner and reply text, and scrolls when the customer presses Enter.
AUTO_SCROLL_JS = """
<script>
(() => {
  if (window.__pawnaAutoScroll) return;
  window.__pawnaAutoScroll = true;
  const CHAT = '[data-testid="stChatMessage"], [data-testid="stSpinner"]';
  const toBottom = () => {
    const main = document.querySelector('[data-testid="stMain"]') || document.querySelector('section.main');
    if (main && main.scrollHeight > main.clientHeight + 1) {
      main.scrollTo({ top: main.scrollHeight, behavior: 'smooth' });
    }
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'smooth' });
  };
  let pending = false;
  const schedule = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; setTimeout(toBottom, 60); });
  };
  const isChat = (n) => n.nodeType === 1 && (n.matches(CHAT) || n.querySelector(CHAT) || n.closest('[data-testid="stChatMessage"]'));
  new MutationObserver((mutations) => {
    if (!document.querySelector('[data-testid="stChatInput"]')) return;  // only on the chat page
    for (const m of mutations) {
      for (const n of m.addedNodes) {
        if (isChat(n)) { schedule(); return; }
      }
    }
  }).observe(document.body, { childList: true, subtree: true });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && e.target.closest && e.target.closest('[data-testid="stChatInput"]')) {
      setTimeout(toBottom, 80);
    }
  }, true);
})();
</script>
"""


def enable_chat_autoscroll():
        try:
          st.html(AUTO_SCROLL_JS, unsafe_allow_javascript=True)
        except TypeError:
          pass


def display_name(name):
    """Operator name for headings: drops a trailing "(concept)" because the CONCEPT pill says it."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name


def accent(text, word=None):
    """Markdown with one key word in the accent red (theme redColor = #EA4839). Defaults to the last word."""
    word = word or text.split()[-1]
    return text.replace(word, f":red[{word}]", 1)


def pill(text, kind):
    return f'<span class="pv-pill pv-pill-{kind}">{html.escape(text)}</span>'


def pills(*items, container=st):
    """A row of pills. Only fixed labels go in here (never customer text)."""
    container.html('<div class="pv-pills">' + "".join(items) + "</div>")


def status_pill(status):
    return pill(STATUS_LABELS.get(status, status), status if status in STATUS_LABELS else "muted")


def concept_pill(container=st):
    pills(pill("Concept · made-up data", "concept"), container=container)
