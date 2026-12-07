# Audit

A snapshot taken on 7 December 2026 at the start of the `polish` branch (from `bfa0c8f`, tagged `hackathon-final`). It lists what was found then; file names, line numbers and the test count below are from that snapshot. Since then the large files were split into packages (`enquiry/`, `db/`, `ui/`, `squad/`) and the suite has grown to 229 tests.

Baseline: **143 tests, all passing** (`venv/bin/python -m unittest discover -s tests -t .`, mocked model).

## 1. Secrets and keys in git history

Searched all 43 commits on all branches (`git log --all -p`).

- **No API keys or passwords found.** No Google key patterns (`AIza…`), no `sk-…` keys, and no `KEY = "…"` or `PASSWORD = "…"` values except the README placeholders `your_key_here` and `choose_a_strong_password`.
- **`.streamlit/secrets.toml`, `.env` and `*.db` were never committed.** All are in `.gitignore`.
- **`.DS_Store` and `assets/.DS_Store` were committed** in `702adaf` and `3958599`, and removed in `0cdbf86`. They are still in history. They hold folder metadata, not secrets. Low risk.
- **Keys are read only on the server**, through `st.secrets["GEMINI_API_KEY"]` in `chat_logic.py` and `voice.py`. Nothing in `voice_call/` (the browser component) or in the Squad Story HTML refers to a key.
- **Minor:** `.gitignore` lists `.env` and `.streamlit/secrets.toml` three times each (lines 153, 223–229). Harmless duplication.
- **Local only:** `enquiries.db` and `enquiries.old.db` exist in the working folder. Both are ignored and not tracked.

## 2. Dead code

Functions with no use outside the tests:

| Code | Where | Note |
|---|---|---|
| Squad Story v1 slides: `build_slides`, `render_story`, `zip_slides`, `_slide_intro`, `_slide_pick`, `_slide_numbers`, `_slide_vibe`, `_slide_ready` | `squad_story.py` lines ~393–533 | Replaced by the v2 HTML story. Only `tests/test_squad_story.py` still calls them. |
| `clean_photo`, `photo_path`, `backdrop` (photo branch) | `squad_story.py` lines ~359–380 | Only used by the v1 slides. `assets/photos/` holds only a README. |
| `photo_signature` | `squad_story.py` line 382 | Not used anywhere, including tests. |
| `PREFS` | `tone.py` line 13 | Never used; `db.TONE_PREFS` is the one that is checked. |
| `SUGGESTIONS` | `pages/chat.py` line 103 | Only shown when `TONE_MODE` is off. Kept on purpose so behaviour with the flags off stays the same. |

## 3. TODOs

None. No `TODO`, `FIXME`, `XXX` or `HACK` in tracked code.

## 4. Duplicated code

- **Three tool wrappers with the same pattern** in `chat_logic.py`: `bind_tools_to_customer`, `track_enquiry_tools` and `bind_stated_group_size`. Each copies the tool with `functools.wraps` and maps positional arguments to keyword arguments.
- **`data/resort.json` is loaded in three places:** `chat_logic.py` (line 66), `pages/owner.py` (line 89) and `squad_story.py` (`resort()`, through `_load`).
- **Tone preference values are defined twice:** `tone.PREFS` and `db.TONE_PREFS`.
- **Test setup is repeated:** the AppTest login block (role, phone, name, returning) and the fake `get_reply_details` patch appear in `test_squad_story`, `test_story_access`, `test_story_v2`, `test_merge_voice`, `test_fun_layer`, `test_group_size_fix` and `test_flags_off`.

## 5. Files over 400 lines

| File | Lines |
|---|---|
| `chat_logic.py` | 1,335 |
| `squad_story.py` | 1,229 |
| `voice_call/call.js` | 489 |
| `db.py` | 468 |

`chat_logic.py` holds the prompt, tools, rules, verdicts, reply guard, retries, plan detection and Squad Story requests. `squad_story.py` holds v1 slides, meme cards, the v2 card PNG and the HTML, CSS and JS of the story. Test files over 400 lines were not counted.

## 6. Missing error handling

The chat reply path is well covered: model errors, retries and a last-resort `try` in `pages/chat.py` all lead to a friendly message. Gaps:

- **Owner screen actions have no `try`.** `pages/owner.py` lines 243–273 call `db.assign_enquiry`, `approve_cancellation`, `keep_booking`, `confirm_by_owner`, `release` and `mark_done` directly. A locked or broken database would show a raw Streamlit error to the owner.
- **Squad Story rendering has no `try`.** `pages/chat.py` `story_assets` → `story.render_card` (Pillow), and `meme_png` → `story.render_meme_card`. A Pillow or font failure would show a traceback under the reply. Missing font files are handled; other failures are not.
- **Data files are loaded at import with no handling:** `chat_logic.py` (resort.json), `pages/owner.py`, `squad_story._load` (resort, vibes, songs) and `tone.load_jokes`. A missing or broken JSON file stops the app with a traceback. This is acceptable for bundled files, but there is no clear message.
- **`_store_bot_reply`** writes the reply to the database after the model call, with no `try` around it (not checked in depth).

## 7. Hard to read on a phone

From reading the code and from earlier viewport checks. Not re-checked in a browser for this audit.

- **Squad Story at 360×640:** the card is taller than the space above the chat input (measured earlier).
- **Chat bubble styling drops** while a story is open in it (known from the layout work).
- **Owner screen:**
  - The enquiry tables (`st.dataframe`, many columns) scroll sideways on a phone.
  - The action rows (`st.columns([5, 1.2, 1.2, 1])` and `[1.3, 3, 0.8]`) stack on narrow screens, so buttons lose their row context.
  - The four filter columns also stack.
- **Small text:**
  - `ui.py` slot board: `.72rem` and `.8rem`.
  - `voice_call/call.css`: consent line `.76rem`, hint `.78rem`.
  - That is about 11.5–12.5 px.
- **Quick-reply chips and quiz** use default Streamlit buttons with no phone styling. Five chips plus the quiz options wrap onto several lines and push the chat input down.
- **Top bar:** "Replies" caption, three-way selector, Squad Story button and its hint all share one row and wrap on narrow screens.

## 8. Recent fixes present on this branch

All found in the code on `polish` (from `main` at `bfa0c8f`), each with tests:

| Feature | In the code | Tests |
|---|---|---|
| Quick-reply chips | `tone.CHIPS`, `FUN_CHIPS` (tone.py ~283); chip row in `pages/chat.py` | `tests/test_fun_layer.py` |
| "Which squad are you?" quiz | `tone.QUIZ`, `quiz_result`, `quiz_plan_message` (tone.py ~291–330); quiz panel in `pages/chat.py` | `tests/test_fun_layer.py` |
| Hinglish replies | `tone.HINGLISH_PROMPT` (tone.py ~267); `hinglish` flag set in `pages/chat.py` | `tests/test_fun_layer.py` |
| Hinglish approval words in the guard | `APPROVAL_START_RE` and `HINGLISH_CLAIM_RE` (chat_logic.py ~878–887) | `tests/test_fun_layer.py` |
| Payment topic in the humour gate | `GATE_RES["payment"]` (tone.py ~183) | `tests/test_fun_layer.py` |
| Group-size fix (age not taken as group size) | `bind_stated_group_size` (chat_logic.py ~1060) | `tests/test_group_size_fix.py` |
| No repeated jokes or meme cards | `pick_punchline(..., used=)`, `decorations(..., used_memes=)`; history passed in `pages/chat.py` | `tests/test_group_size_fix.py` |

Not yet confirmed on the live app: the group-size fix and the no-repeat jokes (only mocked tests so far).
