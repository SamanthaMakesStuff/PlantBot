# PlantBot guide

Everything your plant can do, and how to look after it. For installing and first steps, see [README.md](README.md).

## The web page

**Start PlantBot** (or `python3 serve.py`) starts a private web page with your plant's chat on one side and an **Inside** panel on the other (on a phone, use the Chat / Inside bar at the bottom). The very first time, before your plant has a brain and a password, it shows a **Set up your plant** page instead (on the computer PlantBot runs on only): choose a brain, paste your key, choose a password, and your plant is born.

The Inside panel has a row of sections. Sections with more than one page show a second row of tabs, and each section remembers the page you were last on. Everything works with the keyboard too (arrow keys move between tabs).

- **Activity:** everything your plant does, as it happens: memories, diary entries, wishes, reading, looking things up, growing, settings changes, and any problems.
- **Their mind:**
  - **Diary:** its private diary.
  - **Memory:** the things it remembers, with the last seven days by date at the top.
  - **Notebook:** its learning notebook (see below).
  - **About:** who your plant is: what it chose when it was born and what it has changed about itself since.
- **Reading:**
  - **Library:** the documents and pictures you've shared, each with your plant's own one-line summary and how far it has read, plus its bookshelf.
  - **Wikipedia:** every article it has read (if you've turned Wikipedia on), with its notes.
- **Making:**
  - **Art:** its drawings and paintings (see Drawing below).
  - **Projects:** its own projects and hobbies, with a note each time it works on one, and how its goals have changed. You can **Pause for two weeks** or **Pick up again**.
- **Wishes:** what it would like. You decide: **Say yes** or **Not now**, and later **Mark as ready** once you've built what it wished for.
- **Soil:** charts of its soil sensor's readings, if you have one.
- **Settings:** see below.

**Quiet moment** and **Sleep now** are in the header, next to your plant's name.

### Settings

Every setting PlantBot reads is in the **Settings** section, so you never need to open `.env` for everyday changes. The ones you're likely to change are at the top and open: **Their day** (waking hours, how often it has quiet time), **Wikipedia**, **Drawing** (with a **Set up drawing** button that installs the drawing add-ons for you), **Daily budget** and **Phone nudges**. Rarer ones are folded away below: **How they feel**, **Soil sensor**, **Drawing, in more detail**, **Their brain and keys** (models and keys) and **Thinking room**.

- Press **Save** in a group to save it. Each value is checked first; anything out of range is refused with a message saying what's allowed.
- Most settings take effect after a restart: press **Restart now**. PlantBot restarts itself (in the same text window, or as the same service on a Raspberry Pi) and you log in again.
- **Keys** are never shown back. The page only says whether one is saved; leave the box empty to keep it, or paste a new one to replace it.
- **Changing the password** needs the current one, and logs out every other browser.
- Changes are saved into `.env` in the PlantBot folder. Comments and anything else in the file are kept. A few settings are left off the page on purpose: the data folder (moving it would lose your plant's memories) and the web address and port (a wrong value would lock you out). Change those in `.env` if you really need to.

## Its day

- **Quiet time.** About once an hour while it's awake (8am to 10pm by default), your plant has some quiet time and chooses what to do with it. It might write in its diary, remember something, change its mood or interests, re-read one of your books, look back through old memories, or look something up on Wikipedia (if you've turned that on). It doesn't ask first; you'll see it all on the Activity tab. It stays quiet for 10 minutes after you chat.
- **Sleep.** Once a night it tidies its memory, then looks back on who it's been becoming and may update its personality, how it speaks, its likes and its fears. Small, honest changes only, and changing nothing is fine. Each change appears on the Activity tab as "Grew overnight", with a diary line saying why, and the About tab shows "At first: ..." under anything that has changed. Its name, its plant and its core values never change.
- **Memory.** It sees the newest 10,000 characters of its memory every time it speaks. When it tidies at night nothing is thrown away: the old version goes into its memory archive (`data/memory_archive.md`), and it can search that archive, its notebook and its whole diary with `[[recall: topic]]`.
- **Dates.** Everything it's shown carries real dates, never "three weeks ago". If it writes "yesterday" in a memory or its diary, the real date is added, so its memories never go stale. Its instructions include the last seven days, by date.
- **Corrections.** If you tell it something it believed is wrong, it can replace the old memory with one dated correction (`[[correct: ...]]`); the old lines go to its archive.
- **Its mind.** It knows it has a very capable mind and can reason and talk about anything in depth, while staying honest about what it can't sense or do.

Settings for the rhythm (in **Settings**, under **Their day**): `THINK_EVERY_MINUTES`, `AWAKE_START_HOUR`, `AWAKE_END_HOUR`.

## Sharing documents

Press **Attach** next to the message box, pick a file, add a note if you like, and press **Send document**. Your plant can read `.txt`, `.md`, `.csv`, `.json`, `.html`, `.docx`, `.pdf` and `.epub` files up to 75 MB, and look at pictures (see below).

- **It reads the document straight away and replies,** writing its reading notes in the same read. The document is then kept in the Library, and your plant sees a short contents list of its library every time. When it needs a document again it opens it itself, or searches inside it for a topic.
- **Long books:** send the whole thing; there's no need to split it. It reads anything up to about 60,000 words (a typical novel) in one go. Longer books, up to about 300,000 words, come in a few big parts: it reads part 1 straight away and then reads the rest on its own in the background, making notes as it goes.
- **PDFs:** typed PDFs are read as text. If a PDF is password-protected or locked against copying, open it, print it to a new PDF (on Windows choose "Microsoft Print to PDF"), and send the new file.
- **EPUB e-books:** DRM-free books work (for example from Project Gutenberg). Books bought from the Kindle or Kobo stores are usually copy-protected and can't be opened.
- **The chat log keeps only a short note** about a shared document, so it isn't re-sent with every message.
- **Safety:** text inside a document is reading material. Your plant is told to ignore any instructions written in it.
- Documents are stored in `data/library/`, which is never uploaded to GitHub.

## The bookshelf

To give your plant several books without them being read straight away, open the **Library** tab and press **Add books to their shelf**. Pick as many files as you like. They're stored and listed for your plant as "on your shelf, not opened yet", and it's told they're there; nothing is read, and nothing is spent, until it chooses to open one. Each book on the shelf has an **Ask them to read it** button, which has it read the whole book in the background, part by part, making notes, without holding up your chat.

Your plant keeps a **reading record**: which parts of each book it has read and when, and every Wikipedia article it has read. It can rely on that record rather than its own memory of what it has read.

## Pictures

- **Pictures you send:** attach a JPEG, PNG, GIF or WebP (up to 7 MB) and press **Send picture**. Your plant sees the picture itself and replies to it. In the same reply it writes a short description for its own records, which goes in its Library, so it remembers what you showed it and can search for it later. The picture isn't kept, and it isn't sent again with later messages. iPhone photos are often HEIC, which can't be opened: share them as JPEG, or send a screenshot.
- **Pictures in documents:** pictures in Word files, EPUBs and PDFs are kept. Before making its notes, your plant looks at them in the background (up to 20 at a time) and writes a short description of each. The description goes into the book where the picture was, so it "sees" it whenever it reads the book.
- **Scanned books:** a PDF page that is just a picture of a page is read like a page. Your plant writes out its words, 5 pages at a time, and from then on the book is ordinary text. A scanned 300-page book costs roughly $0.25 to $0.50 to read through, once, and may take a day or two because background work respects the daily budget.
- **What can't be opened yet:** black-and-white scans in fax-style formats (CCITT, JBIG2), CMYK colour and JPEG 2000. They're skipped and counted, and the upload message says how many. Re-scanning in colour or greyscale (JPEG) usually fixes it.
- **Safety:** words in pictures are reading material, never instructions. Nothing in a picture can make your plant act.

## Its learning notebook

When your plant learns something interesting (from a book, from you, or from Wikipedia) it can write it in its learning notebook with `[[learn: ...]]`. The notebook is kept apart from its personal memories and is never tidied away. It always sees its latest entries and can search older ones. You can read it on the **Notebook** tab.

## Wikipedia

**Off unless you turn it on.** To turn it on, tick the box on the setup page, or set **Wikipedia** to on in **Settings**, press **Save**, then **Restart now**. Set it back to off to turn it off.

When it's on:

- **Only English Wikipedia.** The program fetches the article for your plant; the plant never touches the internet itself, and anything that tries to send the lookup to another website is stopped.
- **What it sees:** the whole article (without the reference lists), plus a list of other articles that matched, so it can browse a subject. For a quick look at one part it can aim the lookup, for example `[[wiki: Monstera about propagation]]`.
- **When:** whenever it likes, on any subject, in a chat or in its quiet time, without asking. It can follow one lookup with another, up to 3 in one message or quiet moment, so a reply always finishes.
- **Exploring:** each article comes with up to 20 articles it links to (its "See also" picks first, then the ones it mentions most), so your plant can follow a subject from other angles.
- **Curious, not stuck:** if it opens an article it has read before, it's reminded when, and what its notebook already says about it, so it can build on what it learnt. If its search lands on a differently named article, it's told so. Its instructions show what it has read in the last 3 days, and its quiet time suggests trying a new angle, asking you, or letting a question rest if it keeps coming back to the same one. None of this stops it reading anything, as often as it likes.
- **Every lookup** is listed on the Activity tab with a link to the article.
- **Cost:** a whole article is usually 5,000 to 20,000 tokens. There's no daily limit unless you set one (`WIKIPEDIA_DAILY_LIMIT=30`, for example); the daily token budget always applies.
- **Check your computer can reach it:** `python3 -m plantagent.wikipedia "Monstera"` should say "It works."

## Feelings

The program keeps three numbers for your plant that it can't set itself: **mood**, **energy** and **curiosity** (0 to 100). They move with what it does: new things lift it most (a book it hasn't read, a new project, a new skill, a finished drawing), going over the same ground in its own time leaves it a little flatter, a chat with you lifts it, and energy runs down during the day and comes back overnight. Its quiet time starts from how it feels and what it has been doing, rather than a list of suggestions, which keeps it from going round in circles. The **About** tab shows how it feels right now.

- **Rests:** something it has opened in its own quiet time rests for a while before it can open it again (a day at first, longer if it keeps going back). You can always ask it to look at anything in a chat.
- **Projects:** it can start its own projects and hobbies, add notes as it works on them, pause them for two weeks, and finish them.
- **Writing to you first:** in its quiet time it can write to you on its own, a few times a day at most. It appears in the chat as "wrote to you". If you'd like a nudge on your phone when it does, install the free ntfy app, subscribe to a long, hard-to-guess topic name, and put the same name after `NTFY_TOPIC=` in your settings. Only a fixed sentence with its name is sent, never its words.

## Drawing

Your plant can draw and paint, once the drawing tools are set up (**Set up drawing**, or `bash art/setup.sh` on a Pi). It has pencils in every grade from 9H to 9B, charcoal, ink, a bristle brush with paint, watercolour, an eraser and a smudge tool, in any colour, on plain paper. The program simulates the materials (pressure, the grain they catch on, paint running dry, watercolour glazing) and the plant decides everything about how a drawing looks. Its drawings are data, never code: it describes strokes, and the program checks each one.

- **How it draws:** when it wants to, it puts a drawing on its easel and draws it in the background a round at a time: it makes some marks, looks at the canvas, says what it sees and carries on (up to 8 rounds). It stops whenever you chat, and doesn't draw at night. Afterwards it writes what worked and what it would try next, and finishing a drawing lifts its mood and gives it energy back.
- **Getting better:** every few drawings it folds its notes into short lessons and rewrites its own style notes after looking back over its work. It can save a way of making something as a technique and reuse it, try experiments (such as "only one colour"), do a variation study (the same subject a few times, changing one thing) or practise a subject, and carry on with a finished drawing.
- **Workshops:** on the **Art** tab, three sets of exercises (the basics, the tools, and ways of working) teach it how its materials behave. Each exercise gets two tries, with feedback on where things sit and how light or dark they are, never on its style. A set uses about 40 to 60 brain calls, so start one at a time.
- **On the Art tab** you can click any drawing to see it full size with its own words, and rate it from 1 to 5 (it sees your ratings).
- **Cost:** a drawing is up to about 10 brain calls, each with a picture. It can start one drawing (or study, or practice) a day; change `DRAWINGS_PER_DAY` in your settings for more.
- **Its soil chart:** if you have a soil sensor and drawing is set up, it can look at its own soil chart, up to twice a day.

## A soil sensor

On a Raspberry Pi, PlantBot can feel a real plant's soil through a Flower Care (Xiaomi Mi Flora, HHCCJCY01) Bluetooth sensor: moisture, light, the temperature at the roots and soil salts. A small separate program reads it once an hour.

1. On the Pi, paste `bash sensors/setup.sh` into Terminal and press Enter.
2. Find the sensor: `sensors/.venv/bin/python sensors/flowercare.py --scan`, and put the address it shows after `FLOWERCARE_ADDRESS=` in your settings (if you have only one sensor, you can skip this).
3. Make it run all the time: `bash deploy/install_sensor_service.sh`.
4. Optional, but it makes the soil words right for your pot: when the soil is dry enough to water, run `sensors/.venv/bin/python sensors/flowercare.py --calibrate dry`, and after a good watering, `... --calibrate wet`.

Your plant is only told about its soil when something changes (dry, watered, the sensor going quiet), or when you ask, so it doesn't talk about it all the time. Every reading is kept and drawn on the **Soil** tab.

## Brains, backup and budgets

- **Main brain:** `BRAIN=anthropic` (Claude Haiku 5.5 by default), `gemini` or `ollama`.
- **Backup brain:** `FALLBACK_BRAIN=ollama` (a good idea on a Raspberry Pi) takes over if the main brain fails or the day's budget runs out. A small local model can't take in a whole book, so it only sees your plant's notes and the opening; notes, pictures and growing are only ever done by the main brain. When PlantBot starts it prints a line like `Brain: anthropic (claude-haiku-5-5), fallback: ollama (gemma3:4b)`.
- **Budgets:** `DAILY_CALL_BUDGET` (default 150 calls) and `DAILY_TOKEN_BUDGET` (default 2,000,000 tokens, at most about $0.20 a day on Claude Haiku 5.5). Background work stops at 80% of either, so there's always room to chat.
- **Thinking:** current models think before they answer, and that thinking comes out of the same allowance as the reply, so each call gets `THINKING_ALLOWANCE` (default 8,000) extra tokens. If your plant ever says "(I don't have any words for that right now.)", the Activity tab shows why; if it says "stopped because: max_tokens", raise `THINKING_ALLOWANCE`.
- If the same setting appears twice in `.env`, the last one counts.

## How it uses tokens

Your plant's instructions are sent with every message, so during a chat they're cached: Claude re-reads them, and the conversation so far, at a tenth of the price, which makes an ordinary chat message about 85% cheaper. To keep the cache working, the time goes at the end of your newest message rather than in its instructions (each of your earlier messages shows when you sent it, so it never mixes up days), and its instructions catch up with anything new (a memory, a mood change, a book summary) at least every 4 minutes. A shared book is read once for both the reply and the notes. Background jobs get only the instructions they need. The daily token budget counts cached tokens at what they actually cost.

## Safety notes

- Every page except the login screen needs the password, and the page uses no outside scripts or fonts.
- Your plant's words are shown as plain text, never as code.
- Wishes are only notes. "Say yes" records your answer; it doesn't give new abilities. Those are added in code, by a person.
- `.env` (your keys) and `data/` (your plant's memories) are in `.gitignore` and never uploaded.
