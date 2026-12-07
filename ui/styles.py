"""The app's stylesheet, built from the theme tokens."""
from ui.theme import (
    BORDER,
    BUBBLE,
    CREAM,
    FONT,
    FONT_URL,
    GOLD,
    GREY,
    INK,
    MUTED,
    RADIUS,
    RADIUS_PILL,
    RED,
    RED_DARK,
    SHADOW,
    SHADOW_SM,
    WHITE,
    S,
)

CSS = f"""
@font-face {{ font-family: 'Poppins'; font-weight: 400 600; font-style: normal; font-display: swap;
  src: url('{FONT_URL}/Poppins-Medium.ttf') format('truetype'); }}
@font-face {{ font-family: 'Poppins'; font-weight: 700 900; font-style: normal; font-display: swap;
  src: url('{FONT_URL}/Poppins-Bold.ttf') format('truetype'); }}

/* ---------- base ---------- */
.stApp {{ background: {CREAM}; color: {INK}; }}
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp td, .stApp th, .stApp [data-testid="stMarkdownContainer"] {{ font-family: {FONT}; }}
.stApp p, .stApp li {{ line-height: 1.55; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {{ font-family: {FONT}; font-weight: 700; color: {INK};
  letter-spacing: -0.01em; }}
.stApp h1 {{ font-size: clamp(1.7rem, 6vw, 2.6rem); line-height: 1.1; }}
.stApp h3 {{ font-size: 1.2rem; }}
.stApp a {{ color: {RED_DARK}; text-decoration: underline; text-underline-offset: 2px; }}
.block-container {{ max-width: 1200px; padding-left: {S['lg']}; padding-right: {S['lg']}; }}
/* Streamlit fades captions with opacity: keep them at full strength so MUTED stays AA (8.67 on cream). */
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {{ color: {MUTED}; opacity: 1; }}
/* Tabs: the selected label in ink (the red underline is decoration only; red text would fail AA). */
.stApp [role="tab"], .stApp [role="tab"] p {{ color: {INK}; font-weight: 600; }}
.stApp [role="tab"][aria-selected="true"] p {{ font-weight: 700; }}

/* ---------- focus: always visible for keyboard users ---------- */
.stApp :is(button, a, input, textarea, [role="button"], [role="radio"], [tabindex]):focus-visible {{
  outline: 3px solid {INK}; outline-offset: 2px; box-shadow: 0 0 0 6px {GOLD}; }}

/* ---------- buttons: gold, ink border, hard shadow that moves on press ---------- */
.stApp .stButton > button, .stApp .stFormSubmitButton > button{{
  background: {GOLD}; color: {INK}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW};
  font-weight: 700; min-height: 2.6rem; padding: {S['sm']} {S['lg']}; transition: transform .08s ease, box-shadow .08s ease;
  max-width: 100%; white-space: normal; }}
.stApp .stButton > button p, .stApp .stFormSubmitButton > button p {{
  color: {INK}; font-weight: 700; }}
.stApp .stButton > button:hover, .stApp .stFormSubmitButton > button:hover {{
  transform: translate(2px, 2px); box-shadow: {SHADOW_SM}; border-color: {INK}; color: {INK}; background: {GOLD}; }}
.stApp .stButton > button:active, .stApp .stFormSubmitButton > button:active {{
  transform: translate(4px, 4px); box-shadow: 0 0 0 {INK}; }}
.stApp .stButton > button:focus:not(:active), .stApp .stFormSubmitButton > button:focus:not(:active) {{
  border-color: {INK}; color: {INK}; }}
.stApp .stButton > button[kind="primary"], .stApp .stButton > button[data-testid="stBaseButton-primary"] {{
  background: {RED_DARK}; }}
.stApp .stButton > button[kind="primary"] p, .stApp .stButton > button[data-testid="stBaseButton-primary"] p {{
  color: {WHITE}; }}
.stApp .stButton > button:disabled {{ background: {GREY}; color: {MUTED}; box-shadow: none; transform: none;
  border-color: {MUTED}; }}
.stApp .stButton > button:disabled p {{ color: {MUTED}; }}

/* chips: suggestions (flags off) and quick replies, white pills with the same border and shadow */
.stApp .st-key-suggestions .stButton > button, .stApp [class*="st-key-chip-"] button {{
  background: {WHITE}; color: {INK}; border-radius: {RADIUS_PILL}; box-shadow: {SHADOW_SM}; min-height: 2.4rem;
  padding: .35rem .9rem; }}
.stApp .st-key-suggestions .stButton > button p, .stApp [class*="st-key-chip-"] button p {{ color: {INK};
  font-weight: 600; }}
.stApp .st-key-suggestions .stButton > button:hover, .stApp [class*="st-key-chip-"] button:hover {{
  background: {BUBBLE}; color: {INK}; box-shadow: 1px 1px 0 {INK}; }}
.stApp .st-key-chip-row {{ flex-wrap: wrap; gap: {S['sm']}; }}
.stApp .st-key-quiz-panel {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW};
  padding: {S['md']} {S['lg']}; }}

/* ---------- inputs and select boxes: white, ink border ---------- */
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="textarea"],
.stApp [data-baseweb="select"] > div {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; }}
.stApp [data-baseweb="input"] input, .stApp [data-baseweb="base-input"] input, .stApp textarea {{ background: {WHITE}; color: {INK}; }}
.stApp [data-baseweb="input"] > div, .stApp [data-baseweb="base-input"] {{ border: none; background: {WHITE}; }}
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="select"] > div:focus-within {{ box-shadow: 3px 3px 0 {GOLD}; }}

/* ---------- sticky chat input ---------- */
.stApp [data-testid="stChatInput"] {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW}; }}
.stApp [data-testid="stChatInput"]:focus-within {{ box-shadow: 4px 4px 0 {GOLD}; }}
.stApp [data-testid="stChatInput"] textarea {{ background: {WHITE}; font-size: 1rem; }}
.stApp [data-testid="stChatInput"] textarea::placeholder {{ color: {MUTED}; opacity: 1; }}
.stApp [data-testid="stBottom"], .stApp [data-testid="stBottom"] > div {{ background: {CREAM}; }}
.stApp [data-testid="stBottomBlockContainer"] {{ padding-bottom: calc({S['md']} + env(safe-area-inset-bottom, 0px)); }}

/* ---------- forms, expanders ---------- */
.stApp [data-testid="stForm"] {{ border: none; padding: 0; }}  /* forms sit inside cards: no box inside a box */
.stApp [data-testid="stExpander"] details {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; }}

/* ---------- cards: any container with a key starting "card" ---------- */
.stApp [class*="st-key-card"] {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS};
  box-shadow: 6px 6px 0 {INK}; padding: {S['lg']} 1.1rem; }}

/* ---------- sidebar ---------- */
.stApp [data-testid="stSidebar"] {{ background: {WHITE}; border-right: {BORDER}; }}
.stApp [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color: {INK}; font-weight: 600; }}

/* ---------- metric tiles ---------- */
.stApp [data-testid="stMetric"] {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS};
  box-shadow: 6px 6px 0 {INK}; padding: .7rem .9rem; }}
.stApp [data-testid="stMetricValue"] {{ font-family: {FONT}; font-weight: 700; }}
.stApp [data-testid="stMetricLabel"] p {{ font-weight: 600; }}

/* ---------- tables (header colour and borders also come from config.toml) ---------- */
.stApp [data-testid="stDataFrame"] {{ border: {BORDER}; border-radius: {RADIUS}; overflow: hidden; background: {WHITE}; }}

/* ---------- chat bubbles and avatars ---------- */
.stApp [data-testid="stChatMessage"] {{ border-radius: {RADIUS}; padding: {S['md']} {S['lg']}; gap: {S['md']};
  margin-bottom: {S['sm']}; }}
.stApp [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {{
  background: {WHITE}; border: {BORDER}; box-shadow: {SHADOW}; max-width: calc(100% - 6px); }}
.stApp [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{
  background: {BUBBLE}; border: {BORDER}; max-width: 88%; margin-left: auto; }}
.stApp [data-testid="stChatMessageAvatarAssistant"], .stApp [data-testid="stChatMessageAvatarUser"] {{
  border: {BORDER}; border-radius: {RADIUS_PILL}; width: 2.1rem; height: 2.1rem; }}
.stApp [data-testid="stChatMessageAvatarAssistant"] {{ background: {RED_DARK}; color: {WHITE}; }}
.stApp [data-testid="stChatMessageAvatarAssistant"] svg {{ fill: {WHITE}; color: {WHITE}; }}
.stApp [data-testid="stChatMessageAvatarUser"] {{ background: {GOLD}; color: {INK}; }}
.stApp [data-testid="stChatMessageAvatarUser"] svg {{ fill: {INK}; color: {INK}; }}
.stApp [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {{ margin: 0 0 {S['sm']}; }}
.stApp [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p:last-child {{ margin-bottom: 0; }}
.stApp [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] :is(ul, ol) {{ margin: {S['xs']} 0 {S['sm']};
  padding-left: 1.2rem; }}
.stApp [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] strong {{ font-weight: 700; }}
.stApp [data-testid="stChatMessage"] code {{ background: {CREAM}; color: {INK}; border-radius: 6px; padding: 0 .3rem; }}

/* typing indicator while the assistant replies */
.pv-typing {{ display: inline-flex; align-items: center; gap: .55rem; color: {MUTED}; font: 600 .95rem {FONT}; }}
.pv-typing .dots {{ display: inline-flex; gap: .25rem; }}
.pv-typing .dots i {{ width: .5rem; height: .5rem; border-radius: 50%; background: {INK}; display: block;
  animation: pv-bounce 1s infinite ease-in-out; }}
.pv-typing .dots i:nth-child(2) {{ animation-delay: .15s; }}
.pv-typing .dots i:nth-child(3) {{ animation-delay: .3s; }}
@keyframes pv-bounce {{ 0%, 80%, 100% {{ transform: translateY(0); opacity: .45; }} 40% {{ transform: translateY(-5px); opacity: 1; }} }}

/* notices: busy (rate-limited) and errors, inside the reply bubble */
.pv-notice {{ display: flex; gap: .6rem; align-items: flex-start; border: {BORDER}; border-radius: {RADIUS};
  padding: {S['md']}; font: 500 .95rem/1.5 {FONT}; color: {INK}; }}
.pv-notice b {{ display: block; font-weight: 700; }}
.pv-notice-busy {{ background: {BUBBLE}; }}
.pv-notice-error {{ background: {WHITE}; border-color: {RED_DARK}; }}
.pv-notice .ico {{ font-size: 1.2rem; line-height: 1.2; }}

/* ---------- chat header and empty state ---------- */
.pv-header {{ margin: 0 0 {S['md']}; }}
.pv-header h1 {{ margin: 0; padding: 0; }}
.pv-header h1 em {{ font-style: normal; color: {RED}; }}  /* large text: 3.8 on cream passes AA large */
.pv-header .row {{ display: flex; flex-wrap: wrap; align-items: center; gap: {S['sm']}; }}
.pv-header .tagline {{ margin: {S['xs']} 0 0; color: {MUTED}; font: 500 .95rem/1.4 {FONT}; }}
.pv-badge {{ display: inline-block; font: 700 .78rem/1 {FONT}; letter-spacing: .05em; text-transform: uppercase;
  padding: .32rem .6rem; border: {BORDER}; border-radius: {RADIUS_PILL}; background: {GOLD}; color: {INK};
  box-shadow: {SHADOW_SM}; }}
.pv-empty {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW};
  padding: {S['lg']}; margin: {S['sm']} 0 {S['lg']}; }}
.pv-empty h4 {{ margin: 0 0 {S['xs']}; font: 700 1.05rem {FONT}; }}
.pv-empty p {{ margin: 0; color: {MUTED}; }}
.pv-empty ul {{ margin: {S['sm']} 0 0; padding-left: 1.1rem; }}

/* ---------- slot cards (from check_slots) and the booking card ---------- */
.pv-cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: {S['md']};
  margin: {S['md']} 0 {S['xs']}; }}
.pv-card {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW};
  padding: {S['md']}; color: {INK}; font-family: {FONT}; min-width: 0; }}
.pv-card .act {{ font: 700 .98rem/1.25 {FONT}; overflow-wrap: anywhere; }}
.pv-card .meta {{ color: {MUTED}; font: 500 .85rem/1.4 {FONT}; margin: .1rem 0 .45rem; }}
.pv-card .price {{ font: 700 .9rem {FONT}; }}
.pv-bar {{ height: .6rem; border: {BORDER}; border-radius: {RADIUS_PILL}; background: {CREAM}; overflow: hidden;
  margin: .45rem 0 .3rem; }}
.pv-bar > i {{ display: block; height: 100%; background: {RED}; }}
.pv-card .left {{ font: 600 .85rem {FONT}; }}
.pv-card.full {{ background: {GREY}; }}
.pv-card.full .left {{ color: {RED_DARK}; }}
.pv-booking {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW};
  padding: {S['md']} {S['lg']}; margin: {S['md']} 6px {S['xs']} 0; font-family: {FONT}; color: {INK}; max-width: 440px; }}
.pv-booking .top {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: {S['sm']}; align-items: center; }}
.pv-booking .act {{ font: 700 1.05rem {FONT}; }}
.pv-booking .status {{ background: {GOLD}; border: {BORDER}; border-radius: {RADIUS_PILL}; padding: .25rem .6rem;
  font: 700 .78rem {FONT}; }}
.pv-booking .status.ok {{ background: {INK}; color: {WHITE}; }}
.pv-booking dl {{ display: grid; grid-template-columns: auto 1fr; gap: .2rem .8rem; margin: {S['sm']} 0 0; padding: 0; }}
.pv-booking dt {{ color: {MUTED}; font-weight: 500; margin: 0; padding: 0; }}
.pv-booking dd {{ margin: 0; font-weight: 700; }}

/* ---------- owner dashboard ---------- */
.pv-quote {{ margin: {S['sm']} 0; padding: {S['sm']} {S['md']}; border-left: 4px solid {RED}; background: {CREAM};
  border-radius: 0 {RADIUS} {RADIUS} 0; color: {INK}; font: 500 .95rem/1.5 {FONT}; white-space: pre-wrap; }}
.pv-quote .who {{ display: block; font: 700 .78rem {FONT}; letter-spacing: .04em; text-transform: uppercase;
  color: {MUTED}; margin-bottom: .15rem; }}
.pv-facts {{ display: flex; flex-wrap: wrap; gap: .3rem .9rem; margin: .3rem 0; font: 500 .9rem {FONT}; color: {INK}; }}
.pv-facts b {{ font-weight: 700; }}
.pv-facts span {{ white-space: nowrap; }}
.pv-enq-title {{ font: 700 1.05rem/1.3 {FONT}; margin: 0; }}
.stApp .st-key-kpis {{ gap: {S['md']}; flex-wrap: wrap; }}
.stApp .st-key-kpis [data-testid="stMetric"] {{ min-width: 130px; }}
.stApp .st-key-owner-filters {{ gap: {S['md']}; flex-wrap: wrap; align-items: flex-end; }}
.stApp [class*="st-key-confirm-box-"] {{ background: {BUBBLE}; border: {BORDER}; border-radius: {RADIUS};
  padding: {S['md']}; }}
.stApp [class*="st-key-actions-"] {{ flex-wrap: wrap; gap: {S['sm']}; }}

/* ---------- pills ---------- */
.pv-pills {{ display: flex; flex-wrap: wrap; gap: .4rem; align-items: center; margin: .15rem 0 .35rem; }}
.pv-pill {{ display: inline-block; font: 700 .75rem/1 {FONT}; letter-spacing: .04em; text-transform: uppercase;
  padding: .38rem .65rem; border: {BORDER}; border-radius: {RADIUS_PILL}; white-space: nowrap; }}
.pv-pill-concept, .pv-pill-confirmed_by_data {{ background: {GOLD}; color: {INK}; }}
.pv-pill-needs_owner, .pv-pill-request {{ background: {RED_DARK}; color: {WHITE}; }}
.pv-pill-confirmed_by_owner {{ background: {INK}; color: {WHITE}; }}
.pv-pill-open {{ background: {GREY}; color: {INK}; }}
.pv-pill-released, .pv-pill-done, .pv-pill-muted {{ background: transparent; color: {MUTED}; border-color: {MUTED}; }}
.pv-pill-info {{ background: {WHITE}; color: {INK}; }}

/* ---------- slots board cards (owner screen) ---------- */
.pv-slots {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: .8rem; margin: .3rem 0 1rem; }}
.pv-slot {{ background: {WHITE}; border: {BORDER}; border-radius: {RADIUS}; box-shadow: {SHADOW};
  padding: .65rem .75rem; font-family: {FONT}; color: {INK}; min-width: 0; }}
.pv-slot .act {{ font: 700 .95rem/1.2 {FONT}; overflow-wrap: anywhere; }}
.pv-slot .when {{ font-size: .85rem; color: {MUTED}; margin: .15rem 0 .4rem; }}
.pv-slot .left {{ font: 700 1.5rem/1 {FONT}; }}
.pv-slot .left small {{ font: 600 .8rem {FONT}; }}
.pv-slot .nums {{ font-size: .8rem; color: {MUTED}; margin-top: .35rem; }}
.pv-slot.full {{ background: {RED_DARK}; color: {WHITE}; }}
.pv-slot.full .when, .pv-slot.full .nums {{ color: {WHITE}; }}

/* ---------- login ---------- */
.stApp .st-key-hero {{ text-align: center; }}
.stApp .st-key-hero h1 {{ font-size: clamp(2.2rem, 8vw, 3.4rem); text-align: center; }}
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
.stApp .st-key-account-bar [data-testid="stCaptionContainer"], .stApp .st-key-account-bar [data-testid="stCaptionContainer"] p {{
  color: {INK}; font-weight: 600; }}
.stApp .st-key-account-bar .stButton > button {{ padding: .25rem .9rem; min-height: 0; background: {WHITE};
  box-shadow: {SHADOW_SM}; }}

/* ---------- tone selector on the chat page (segmented control): same border, shadow and colours ---------- */
.stApp .st-key-tone-bar {{ margin: .1rem 0 .6rem; gap: .6rem; flex-wrap: wrap; }}
.stApp .st-key-tone-bar .st-key-story-top .stButton > button, .stApp .st-key-story-top button {{ min-height: 0;
  padding: .35rem .9rem; box-shadow: {SHADOW}; }}
.stApp .st-key-tone-bar [data-testid="stCaptionContainer"], .stApp .st-key-tone-bar [data-testid="stCaptionContainer"] p {{
  color: {INK}; font-weight: 700; }}
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] {{ border: {BORDER}; border-radius: {RADIUS};
  box-shadow: {SHADOW}; background: {WHITE}; overflow: hidden; width: fit-content; max-width: 100%; }}
/* segmented control buttons have no test id in Streamlit 1.68: style them through the group and aria-checked */
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] button {{ background: {WHITE}; color: {INK};
  border: none; border-radius: 0; font-weight: 700; min-height: 2.4rem; padding: .35rem .8rem; }}
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] button + button {{ border-left: {BORDER}; }}
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] button p {{ color: {INK}; font-weight: 700; }}
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] button[aria-checked="true"] {{ background: {INK}; }}
.stApp .st-key-tone-bar [data-testid="stButtonGroup"] button[aria-checked="true"] p {{ color: {WHITE}; }}

/* ---------- Squad Story: no panel around it; the card inside the iframe is the only visible frame ---------- */
.stApp [class*="st-key-squad-story"] {{ background: transparent; border: none; box-shadow: none; padding: 0; }}
.stApp [class*="st-key-squad-story"] iframe {{ display: block; width: 100%; max-width: 100%; border: 0;
  background: transparent; color-scheme: light; }}
/* the reply bubble that holds an open story drops its own white panel and border */
.stApp [data-testid="stChatMessage"]:has([class*="st-key-squad-story"]) {{ background: transparent;
  border-color: transparent; box-shadow: none; padding-left: 0; padding-right: 0; }}
/* controls under the story wrap on narrow screens and never overflow */
.stApp [class*="st-key-story-controls"] {{ flex-wrap: wrap; gap: .6rem; }}
.stApp [class*="st-key-story-controls"] .stButton {{ max-width: 100%; }}
/* chat page: one readable column, the same width as the chat input */
.stApp:has([data-testid="stChatInput"]) :is([data-testid="stMain"], .stMain) .block-container,
.stApp:has([data-testid="stChatInput"]) [data-testid="stBottomBlockContainer"] {{ max-width: 760px; }}
/* chat page: room under the last element so nothing hides behind the fixed chat input */
.stApp:has([data-testid="stChatInput"]) :is([data-testid="stMain"], .stMain) .block-container {{
  padding-bottom: calc(9rem + env(safe-area-inset-bottom, 0px)); }}

/* ---------- reduced motion ---------- */
@media (prefers-reduced-motion: reduce) {{
  .stApp .stButton > button {{ transition: none; }}
  .pv-typing .dots i {{ animation: none; opacity: .8; }}
}}

/* ---------- phones (mobile first: these widths are tested at 375px) ---------- */
/* clip, not hidden: hidden would turn the app into a second scroll box and break scrolling to new messages */
.block-container {{ overflow-x: clip; }}
@media (max-width: 640px) {{
  .block-container {{ padding-left: .7rem; padding-right: .7rem; padding-top: 2.5rem; }}
  .stApp [class*="st-key-card"] {{ box-shadow: {SHADOW}; padding: .8rem; }}
  .stApp [data-testid="stChatMessage"] {{ padding: .7rem .75rem; }}
  .stApp [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{ max-width: 94%; }}
  .pv-booking dl {{ grid-template-columns: auto minmax(0, 1fr); }}
  .pv-cards {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }}
  .pv-slots {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }}
  .stApp [data-testid="stMetric"] {{ box-shadow: {SHADOW}; }}
  .stApp .st-key-tone-bar [data-testid="stButtonGroup"] button {{ padding: .35rem .6rem; }}
}}
"""
