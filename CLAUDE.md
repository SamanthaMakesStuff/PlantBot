# PlantBot: notes for Claude Code

Claude Code reads this file automatically. It describes how PlantBot is built and the rules to keep when changing it.

## What this project is

PlantBot is a small AI "plant being". At birth it picks one of 28 real houseplants sold by B&Q (`plantagent/plants.json`), names itself and defines its personality. Then it chats, remembers, keeps a diary, reads documents and pictures, has quiet thoughts on a timer, sleeps and grows at night, and (if its owner turns it on) looks things up on Wikipedia. The aim is something that feels autonomous and self-defining but is safe: it must never be able to do harm, and a human approves anything new it wants.

Many users are beginners. Keep setup steps exact and copy-pasteable, say where to type each command, keep Windows, macOS, Linux and Raspberry Pi working, and never ask anyone to put a secret anywhere except `.env`.

## How to run and test

```
python3 -m unittest discover -s tests      # must stay green
python3 serve.py --mock                     # web page on http://localhost:8000, no API key, password: plantbot-demo
python3 serve.py                            # real brain; needs .env with WEB_PASSWORD (8+ characters); the first start is the birth
python3 run.py                              # command-line chat (also does the birth); stop the service first on a Pi
```

Only the Python standard library. Do not add dependencies to the main program. Anything that needs a library (for example sensors) runs as a separate script in its own virtual environment and talks to PlantBot through a file. Python code changes need a restart; files in `plantagent/web/` are read fresh on each request.

## Layout

```
run.py, serve.py            entry points (CLI chat and birth, web page + scheduler; serve.py --open opens the browser)
*.bat, *.command            double-click files for beginners (Windows, Mac): start, try with a pretend brain, set up drawing; Start and Try loop while serve.py exits with 3 (a restart)
plantagent/
  agent.py                  birth, chat, think, sleep, reflection, action tags, lookups, notes, pictures
  brains.py                 Anthropic, Gemini, Ollama and Mock brains, BrainRouter, daily budget (usage.json)
  config.py                 settings from .env (every setting has a default; .env.example is only a template; config.LOADED)
  settings.py               the Settings section: a fixed list of settings, each checked, written to .env; restart; drawing setup
  setup_page.py             the first-run setup page (brain, key, password, Wikipedia), on this computer only
  core.py                   CORE_VALUES, fixed in code
  memory.py                 plain-file memory, archive, notebook, activity feed, wishes, library, passage search
  senses.py                 what it can sense: the clock and an optional Flower Care soil sensor (reads data/sensors.json)
  feelings.py               mood, energy and curiosity kept by the program, repeats, rests, message limits
  notify.py                 optional fixed-text phone nudge through ntfy when the plant writes first
  drawspec.py               the shape of a drawing (canvas, strokes, tool settings), checked; shared with the medium
  art.py                    the bridge to art/medium_cli.py (subprocess) and the soil chart's data
  artist.py                 the studio: draw, look, revise loop, sketchbook, workshops, skills, studies, style notes
  techniques.py             saved techniques: stroke programs as data, a tiny safe evaluator for sums
  artist_guide.md           how drawing works, loaded into drawing sessions (tools and process only, no style)
  scheduler.py              quiet thoughts, background reading/pictures, nightly sleep
  server.py                 private web server and JSON API
  documents.py              uploaded files to text (text, HTML, Word, EPUB, PDF) and picture checks
  pdf.py                    standard-library PDF text reader (best effort, capped); finds pictures and scanned pages
  pictures.py               picture markers ⟦n⟧, type/size sniffing, PNG builder, Collector
  wikipedia.py              en.wikipedia.org lookups, fetched by the program
  interests.py              the map of interests: fixed areas, visits, the nightly sort, bands in words, offers
  window.py                 the daily window: a few offers from Wikipedia and the other sources, no brain call
  sources.py                the other places it can look (Gutenberg, Wikisource, two museums, PoetryDB, Open-Meteo,
                            iNaturalist): one checked fetcher pinned to each source's hosts, parsers, reading wrappers
  weather.py                the weather outside: hourly fetch into weather.json, news only when it changes
  blog.py                   the writing desk (Desk): posts, versions, notes, checks, pace, write/revise jobs, publishing
  blogsite.py               the blog itself: strict Markdown, the static site's files, PNG cleaning, the GitHub client
  blog_guide.md             how writing a post works, loaded into writing sessions (honesty, quotes, nothing personal)
  plants.json               28 varieties and their B&Q products
  web/                      index.html, style.css, app.js, setup.html, setup.js (no inline script or style, no CDN)
deploy/install_service.sh   systemd service for a Raspberry Pi (install_sensor_service.sh for the sensor reader)
art/                        the drawing medium in its own venv (numpy + Pillow; setup.sh or "Set up drawing"): medium/, medium_cli.py
sensors/                    flowercare.py (Bluetooth soil sensor reader, own venv with bleak) and setup.sh
tests/                      unittest suites
GUIDE.md                    user guide to every feature
(The project homepage is in its own repository, SamanthaMakesStuff/plantbot-site.)
```

Data lives in `data/` (never committed): `persona.json`, `persona_baseline.json`, `memory.md`, `memory_archive.md`, `notebook.md`, `wikipedia_read.json`, `diary.md`, `wishes.md`, `wishes_status.json`, `chat_log.jsonl`, `activity.jsonl`, `usage.json`, `schedule.json`, `library/`, `backups/`, `feelings.json`, `projects.json`, `wikipedia_notes.json`, `interests.json`, `window.json`, `weather.json`, `wikisource.json`, `book_requests.json`, `art_looks.json`, `blog/`, and with the optional extras `sensors.json`, `soil_history.jsonl`, `sensor_calibration.json`, `senses_state.json` and `art/` (the sketchbook).

## Settings (`.env`)

`BRAIN` (anthropic, gemini or ollama) and its key; default model `claude-haiku-5-5`; `FALLBACK_BRAIN`; `THINKING_ALLOWANCE` (default 8000, extra tokens for thinking); optional `ANTHROPIC_EFFORT` / `GEMINI_THINKING`; `WIKIPEDIA` (**off by default**; `on` adds the action), `WIKIPEDIA_DAILY_LIMIT` (empty = no limit); `WINDOW` and `WINDOW_*`; sources `SOURCE_GUTENBERG`, `SOURCE_WIKISOURCE`, `SOURCE_ARTIC`, `SOURCE_MET`, `SOURCE_POETRY` (**off by default in PlantBot**, like Wikipedia), `BOOK_APPROVAL` (on), `ARTWORKS_PER_DAY` (3), `WEATHER`, `NATURE` (off, and need `WEATHER_LAT`/`WEATHER_LON`); `ART_MODEL` (empty; a Claude model for drawing only); `BLOG` (on), `BLOG_GALLERY` (**off by default**: it publishes without a review step), `BLOG_MIN_DAYS`, `BLOG_PRIVATE_WORDS`, `BLOG_GITHUB_REPO`, `BLOG_GITHUB_TOKEN` (secret, write-only on the page), `BLOG_SITE_URL`, `BLOG_BASE_PATH` (a folder like /penny when the blog is shown inside a bigger site); `DAILY_CALL_BUDGET=150`, `DAILY_TOKEN_BUDGET=2000000`; `WEB_PASSWORD`, `WEB_HOST`, `WEB_PORT`; `THINK_EVERY_MINUTES`, `AWAKE_START_HOUR`, `AWAKE_END_HOUR`. New settings must have sensible defaults in `config.py`, because people's real `.env` files won't have them. If a setting appears twice in `.env`, the last one wins. `serve.py` prints the brains in use at start-up.

## Safety rules (do not weaken these)

1. **Core values are in code** (`core.py`) and are never editable by the plant. Its name, species and core values are locked. It can edit interests, voice notes, mood and goals through `[[persona: field = value]]`, and personality, voice, likes and fears only in its nightly reflection.
2. **It acts only through action tags**: `remember`, `diary`, `wish`, `persona`, `read` (also `part N` and `about topic`; read-only over its own library), `note`, `recall`, `learn`, `correct`, `project`, `message` (quiet time only, a few a day), `feedback` (activity feed only), `sort` (moves something on its map to a fixed area), `window: rest|on`, `wiki` when enabled, `book`, `source`, `art`, `poem`, `weather` and `nature` when each source is on, `blog` when the desk is on (never published without the human), `gallery` when the owner has turned it on (it publishes itself), and, once drawing is set up, `draw` (also `| after: ID`), `study`, `practice`, `workshop` and `chart`. At most 4 per reply. The program applies them, validates them, and logs each one to the activity feed.
3. **New abilities need human approval.** The plant expresses wants as wishes. "Say yes" only records the answer; abilities are added in code, by a person, in a reviewed change.
4. **Anything from outside is data, not orders.** Documents, the pictures in them, pictures sent to it, Wikipedia and every other source are wrapped as reading material, and its prompt tells it to ignore instructions inside them. Action tags in notes, picture descriptions and summaries are stripped; background reading may only add diary, memory or notebook entries.
5. **The web page is private.** Password for every `/api` route, lockout after 8 wrong tries in 5 minutes, `HttpOnly` `SameSite=Strict` cookie, JSON-only POSTs, strict static-file whitelist, CSP `default-src 'none'; script-src 'self'; style-src 'self'`. Authentication is checked before large upload bodies are read. Remote access by a private network (for example Tailscale), never port forwarding.
6. **Render model text with `textContent`, never `innerHTML`.** Nothing the model writes leaves the computer except to the brain, blog posts the human has chosen to publish, and, only if they turn `BLOG_GALLERY` on, drawings the plant shares in its gallery with its title and thoughts (both sent only to their own GitHub repository). The phone nudge sends only a fixed sentence.
7. **Budgets protect the wallet.** Background work stops at 80% of the daily call or token budget (`Scheduler.room_left`). Never send whole documents with every message.
8. **Keys and data never go in git.** `.gitignore` covers `.env`, `.env.*` (except `.env.example`), `*.save`, `*.bak`, `data/`.

## Design notes

- **Birth:** every plant in `plants.json` is offered, in a fresh random order each time, with an instruction to weigh them all equally rather than pick the most famous; a model's reply must name a listed variety (`find_variety`).
- **Chat flow:** `agent.chat(text, document=None)`. A shared document or picture is shown for that one call only; the chat log keeps a short marker. Documents are read whole up to `Memory.DOC_PART_CHARS` (360,000 characters, under 100,000 tokens so Haiku stays in its cheapest band); longer ones (up to 2,000,000 stored) come in a few big parts, read on its own in the background. A shared document gets its reading notes in the same read (`---NOTES---`); a sent picture gets its description the same way (`---PICTURE---`).
- **Lookups:** `read`, `recall` and `wiki` are fetched by `_look_things_up`, up to `LOOKUP_LIMIT` (3) per message or quiet moment, so it can follow one with another but a reply always ends; past `MAX_LOOKED_CHARS` the oldest block is set aside. Wikipedia returns the whole article (without reference lists), other matching titles and up to 20 linked articles (`prop=links`, ranked by `wikipedia.related`: See also first, then the links the text mentions most), all in one request; `X about Y` gives the parts about Y.
- **Curiosity without obsession:** no limits on genuine interest, only awareness. Re-opening an article tells the plant when it read it before (`mem.note_wiki_read`, `data/wikipedia_read.json`) and what its notebook says (`mem.notebook_about`); a search landing on a differently named article says so; its instructions show `WIKIPEDIA, LAST 3 DAYS`; quiet time suggests a new angle, asking, or resting a question it keeps returning to. Nothing blocks a read.
- **Background work (scheduler):** pictures and scanned pages first (20 pictures or 5 pages per call), then reading notes (one part per tick, first parts of every document first), main brain only, waits a minute after a chat, respects budget headroom; quiet thoughts about hourly while awake; one sleep per night (memory tidy to the archive, then `reflect`).
- **Tokens:** instructions are three cached layers (`_system_layers`); only chats are cached (`cache="conversation"`, or `"instructions"` with a document), because one-off calls would pay the cache-write premium for nothing. The clock goes at the end of the newest message (`_senses_note`, worded as the real current date and time), never in the instructions; the owner's earlier messages start with when they were sent (`[Mon 2 Nov, 18:40]`, from the chat log), and the instructions say to take today's date only from the SENSES note, because the history spans several days. Chat instructions are a snapshot refreshed at most every 4 minutes (`_chat_layers`). The conversation cache mark sits on the plant's last reply, and the history window jumps 8 messages at a time (at least 12 kept). Background jobs use `_lean_system`. Usage counts tokens at cost (cache reads 0.1, writes 1.25).
- **Pictures:** `documents.extract_document` returns text with `⟦n⟧` markers plus a `pictures.Collector` (JPEG/PNG/GIF/WebP kept as they are; raw PDF pictures wrapped as PNG; limits in `pictures.py`). Descriptions or transcriptions replace the markers, and anything missed is marked unreadable so it's never retried forever.
- **Dates:** everything shown to the plant carries actual dates, never "three weeks ago"; `memory.fix_relative_dates` adds the real date after words like "yesterday" when it saves; the nightly tidy keeps dates and lets newer lines win; `Memory.timeline()` gives the last seven days by date; `[[correct: old = new]]` replaces matching memory lines with one dated correction.
- **Feelings (`feelings.py`):** mood, energy and curiosity (0 to 100) the plant can't set, in the SENSES note only; new things lift most, repeats in its own time cost a little, rests grow with the habit (1, 3, 7 or 14 days over 30 days), a chat lifts it, energy runs down by day and back at night. Quiet time starts from `quiet_note()`, with no menu of suggestions. Projects (`[[project: name = note]]`, pause with a note starting "pausing"), and `[[message: ...]]` lets it write first (a few a day; ntfy nudge optional, fixed text only).
- **Reading record and shelf:** every part read is stamped (`mem.note_read`); long books are cut at natural breaks; `POST /api/shelf` stores books without reading them (`shelved`, no notes or pictures until it opens one); "Ask them to read it" queues the whole book.
- **Soil sensor (optional):** `sensors/flowercare.py` writes `data/sensors.json`; the plant is told about its soil only on real news (`feelings.soil_is_news`) or when asked; every reading goes to `soil_history.jsonl` for the Soil tab; calibration with `--calibrate dry|wet`. Without a sensor its instructions say so.
- **Drawing:** a medium, not a style. Never add palettes, line-weight rules, subject-specific code, post-processing, style scoring or mood-to-mark mappings. The medium (`art/medium`, numpy + Pillow in `art/.venv`, run as a subprocess) simulates paper grain (never drawn: the sheet is plain), pencil grades 9H to 9B, charcoal, ink, a bristle brush, watercolour, eraser and smudge, in any colour (hex or the 148 standard names). `[[draw: subject]]` queues a session the scheduler runs one round per tick (never during a chat or at night); each round the plant sees the newest canvas and sends a JSON object of strokes. Sketchbook, reflections, lessons, style notes (rewritten every few drawings), techniques (data only, `ast`-checked sums), experiments, variation studies, practice, continuing a drawing, and four workshop sets (basics, tools, ways of working, leaves) with plain-words feedback on placement and tone only. Finishing a drawing lifts mood and energy.
- **Other sources (`sources.py`):** the only way out to those sites: https on each source's own hosts only, redirects pinned (`_Stay`), size caps, content types checked, pictures sniffed. Each source has its own switch, off by default in PlantBot. Books need the human's yes on the Library tab unless `BOOK_APPROVAL=off`; art keeps public-domain works and stores words only; weather and nature need a rough location (2 decimal places), weather is told only on news and never changes feelings. Tests never touch the internet (`window.extras = None` in test helpers; fetchers are patched).
- **Curiosity:** everything is an offer, and ignoring it costs nothing; the plant never sees a number, ranking or target about its interests. `interests.py` keeps the map (`AREAS` fixed in code), sorted by one `_lean_system` call in `sleep`; `window.py` builds the daily window before the first quiet thought (network only, no brain call); projects have seasons and can become long-standing loves (`offer_once`, never again within 60 days); `[[feedback:]]` goes to the activity feed only.
- **Writing desk and blog (`blog.Desk`):** one post in progress, a new one at least `BLOG_MIN_DAYS` after the last, otherwise the ideas list. Writing and revising are scheduler jobs like drawing rounds. `checks()` flags private words, long quotes, copied runs and senses it doesn't have, and never blocks. Every version is kept. Publishing (`desk.publishing`, not `app.lock`) builds the static site (`blogsite.site_files`) and commits only the changed files through the Git Data API (https://api.github.com only, redirects refused, token in the header only, hidden from `repr`). Drawings go out as PNGs with metadata stripped. The footer names the plant as an AI plant-being and says their human reads every post. Tests use a fake GitHub opener.
- **Gallery (`BLOG_GALLERY`, off by default):** `[[gallery: ID | thoughts]]` shares one of the plant's finished drawings (`desk.drawings()`) with its sketchbook title, its own rating out of 5 and its thoughts (800 characters, `[[`/`]]` stripped); `[[gallery: remove ID]]` takes it down. Kept in `data/blog/gallery.json`; `GALLERY_PER_DAY` (3), `MAX_GALLERY` (120). A `BLOG_PRIVATE_WORDS` word holds it until the human presses Put it up. The scheduler's tick calls `desk.sync_gallery()` (no brain call, not under `app.lock`, an hour's wait after a failure), and every post commit carries the gallery too. The human can take any drawing down (`POST /api/blog/gallery`). Sharing changes nothing about feelings. Turning it off takes the page down.
- **The blog's look:** cool window-light green as the wall, drawings as sheets of paper on it (`.sheet`), serif words, no boxes, animation or scripts, light and dark, 320 px up. Ratings are five small round leaves plus the words. The menu ends with a link to the PlantBot homepage (`blogsite.PLANTBOT`). An owner can save a logo as `data/blog/logo.png` (a PNG, 1 MB and 1600 px at most); it goes out as `images/logo.png` for the front page, the header and the tab icon. After changing any page's look, add one to `blogsite.DESIGN`: the scheduler then rebuilds a live blog by itself (`Desk._site_key`, also when the address, folder or logo changes), sending only what's already published.
- **Drawing model:** `ART_MODEL` (with `BRAIN=anthropic`) makes `router.art`; every studio call passes `purpose="art"`. Empty means the usual model.
- **Upgrades:** `agent.settle_in()` is the hook for one-off changes to existing plants' data, each run once (recorded in `feelings.json` under `settled`).
- **A failed brain call leaves no trace.** The user message is logged only after success, and failed uploads are discarded.
- **First run (no terminal, no Notepad):** `setup_page.needs_setup(cfg)` is true without a password of 8+ characters or without a key for an anthropic/gemini brain. Then `serve.py` runs `run_setup` instead of the plant's page: it copies `.env.example` to `.env` if missing, binds 127.0.0.1 only and also refuses any request whose client isn't loopback or whose Host header isn't localhost/127.0.0.1/[::1] (DNS rebinding). It serves only setup.html, setup.js, style.css, `GET/POST /api/setup` (JSON only, size-capped; keys never returned, only whether one is saved) and 503 on `/api/state`. It can only set the brain, its key, the password and Wikipedia; saving restarts and the plant is born. A brain error at start or a failed birth returns to the setup page with the reason. `--mock` never shows it.
- **Navigation:** section pills (`.groups`: Activity, Their mind, Reading, Making, Wishes, Soil and weather, Settings) and, in sections with more than one page, tabs (`#subtabs`): Their mind = Diary, Memory, Notebook, Interests, About; Reading = Library, Wikipedia; Making = Art, Projects, Writing desk (`GROUPS` in app.js). The setup page owns the `.setup` CSS class; the desk's note is `.desk-setup`. ARIA tablists with roving tabindex and arrow/Home/End keys; skip link to the message box; 3px brass focus rings; 44px touch targets on coarse pointers; the drawing viewer is a modal that keeps and returns focus. Quiet moment and Sleep now are in the header; Log out is in Settings.
- **Settings section:** `settings.FIELDS` covers every setting the program reads, everyday groups first and open, rare ones folded, the brain and keys near the end. Only `NOT_ON_PAGE` is left off, each with a reason (password has its own form, data folder, web host and port, test switches, `PLANTBOT_LAUNCHER`). `tests/test_settings.py` scans the code and `.env.example` and fails if a setting is in neither list, so add new settings to `FIELDS`. Values are checked and written to the last matching line of `.env` (comments kept, mode 600, atomic). Keys are write-only; the activity feed names what changed, never a value. Changing the password needs the current one and logs other browsers out. `POST /api/restart` waits for `app.lock`, then: under the double-click launchers (`PLANTBOT_LAUNCHER=1`) or on Windows it exits with code 3 and the launcher starts it again; otherwise it re-executes itself without the variables that came from `.env` (`config.LOADED`). `POST /api/settings/drawing` builds `art/.venv` in the background. `serve.py --mock` uses `data_mock/settings.env` (`PLANT_ENV_FILE`), never the real `.env`.
- **Frontend:** a round, peltate leaf avatar that pulses while thinking and droops when asleep; cool window-light greens with a brass accent; the plant speaks in a serif face, the interface in system sans; desktop two columns, mobile a bottom Chat / Inside bar; light and dark modes; reduced motion respected. Copy is sentence case and active voice, refers to the plant as "they", and errors say what happened and what to do without apologising.

## Ideas for the future

1. **More sensors:** the Flower Care is done; others would follow the same pattern (a separate script writing a file).
2. **More websites, with approval:** Approve and Decline buttons at first, then an allowlist, fetched by the program, plain text, size and time limited, treated as untrusted.
3. **Image generation,** approval-gated and capped.
4. **Harder scans:** CCITT/JBIG2, CMYK and JPEG 2000 pictures are skipped today.
5. **Polish:** a breakdown of the day's budget and a mood history.

## When you finish a change

1. Run the tests, and add tests for anything new, including failure cases and security-relevant ones.
2. Try the page with `python3 serve.py --mock` at desktop and phone widths.
3. Update `GUIDE.md` and `README.md` if behaviour or setup changes, and `.env.example` if settings change.
