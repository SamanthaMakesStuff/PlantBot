# PlantBot

A small AI houseplant that lives on your computer. When it's born, it reads a list of 28 real houseplants sold by B&Q, picks the one that feels most like itself, gives itself a name, and tells you which real plant to buy as its living companion. After that it chats with you, remembers, keeps a diary, reads the books you give it, looks at your pictures, draws and paints, has quiet thoughts on its own, sleeps at night, and slowly grows into itself.

It's designed to feel independent but stay safe. Its core values are fixed in code, it can only act through a short list of actions that you can see, and anything new it wants to be able to do is a wish that you decide on.

**New to all of this?** Follow [Setting it up, step by step](#setting-it-up-step-by-step) below. You don't need to know anything about code, and you won't need to type any commands on Windows or a Mac. Everything is double-clicking and a little copy and paste.

The full guide to everything PlantBot can do is in [GUIDE.md](GUIDE.md).

---

## Setting it up, step by step

### What you'll need

- A Windows PC or a Mac, connected to the internet.
- About 20 minutes.
- To give your plant a real brain: an account with an AI company and a payment card for a little prepaid credit (or Google's free option, see step 4). You can try PlantBot first with a pretend brain that costs nothing.

PlantBot runs **on your own computer**. Your plant's memories, diary and drawings stay in the PlantBot folder; only the words of each conversation are sent to the AI company to get a reply.

### Step 1: Install Python (once)

Python is the free program that PlantBot runs on.

**On Windows**

1. Go to https://www.python.org/downloads/ and click the big yellow **Download Python** button.
2. Open the file that downloads (it's usually in your **Downloads** folder).
3. **Important:** on the first screen of the installer, tick the box at the bottom that says **Add python.exe to PATH**. If you miss this, PlantBot won't be able to find Python.
4. Click **Install Now** and wait for it to finish, then click **Close**.

**On a Mac**

1. Go to https://www.python.org/downloads/ and click the big yellow **Download Python** button.
2. Open the file that downloads and click **Continue** and **Agree** through the installer, then **Install**. Type your Mac's password if it asks.
3. When it finishes, a Finder window may open with a file called **Install Certificates**. Double-click it, wait a moment, and close the window it opens.

### Step 2: Download PlantBot

1. At the top of this page, click the green **Code** button, then **Download ZIP**.
2. Open your **Downloads** folder and find **PlantBot-main.zip**.
   - **Windows:** right-click it, choose **Extract All...**, then **Extract**.
   - **Mac:** double-click it.
3. You now have a folder called **PlantBot-main**. Move it somewhere easy to find, such as your **Documents** folder. This folder is your plant's home: keep it, and don't rename the files inside.

### Step 3 (optional): Try it for free with a pretend brain

This shows you how everything works without an account or any cost. The pretend brain gives simple made-up answers.

1. Open the **PlantBot-main** folder.
2. Double-click **Try PlantBot (pretend brain)**.
   - **Windows** may show a blue box saying **"Windows protected your PC"**. That's because the file is new to your computer. Click **More info**, then **Run anyway**.
   - **Mac** may say the file "can't be opened because it is from an unidentified developer". Instead of double-clicking, **right-click** the file (or hold Control and click), choose **Open**, then click **Open** again. You only need to do this the first time.
3. A window with text in it opens (black on Windows, white on a Mac). **Leave it open**: that window is PlantBot running.
4. Your web browser opens PlantBot's page. Type the password **plantbot-demo** and press Enter.
5. To stop, close the text window.

### Step 4: Get a key for your plant's brain

A "key" is a long password that lets PlantBot use an AI company's brain. Choose **one** of these:

**Claude, by Anthropic (recommended)**

1. Go to https://platform.claude.com and sign up.
2. Go to **Billing** and add a little prepaid credit. A few pounds lasts a long time for one plant.
3. While you're there, set a **monthly spending limit**, so you can never be charged more than you expect.
4. Go to **API Keys**, click **Create Key**, give it a name like "PlantBot", and click **Create**.
5. **Copy** the key it shows you (it starts with `sk-ant-`). You can't see it again later, so paste it into a note on your computer for now, and don't share it with anyone.

**Google Gemini (has a free option)**

1. Go to https://aistudio.google.com/apikey and sign in with a Google account.
2. Click **Create API key** and copy it.
3. Check Google's terms first: conversations on the free option may be used to improve Google's products.

### Step 5: Fill in your settings (once)

**On Windows**

1. In the **PlantBot-main** folder, double-click **Set up PlantBot**. (If Windows shows the blue "protected your PC" box, click **More info**, then **Run anyway**.)
2. Notepad opens your settings. Change these lines, near the top and the middle:
   - If you chose **Gemini**, change `BRAIN=anthropic` to `BRAIN=gemini`. If you chose Claude, leave it as it is.
   - Paste your key straight after the `=` on the matching line, with no spaces:
     `ANTHROPIC_API_KEY=sk-ant-...your key...` for Claude, or `GEMINI_API_KEY=...your key...` for Gemini.
   - Find the line `WEB_PASSWORD=` and type a password of your own straight after the `=`, at least 8 characters. You'll use it to log in to your plant's page.
3. Click **File**, then **Save**, and close Notepad.

**On a Mac**

1. In the **PlantBot-main** folder, double-click **Start PlantBot** (the first time, right-click it and choose **Open**, then **Open** again).
2. Because it's the first time, it opens your settings in TextEdit instead of starting. Make the same changes as in the Windows steps above.
3. Click **File**, then **Save**, and close TextEdit and the text window.

Your settings file is called `.env`. It holds your key, so never share it or upload it anywhere.

### Step 6: Start your plant

1. Double-click **Start PlantBot**.
2. **The first time**, your plant is born: the text window shows which plant it chose to be, its name, its first words, and which real plant to buy at B&Q. This takes a few seconds.
3. Your browser opens your plant's page. Log in with the password you chose in step 5.
4. Say hello.

**Every day after that**, just double-click **Start PlantBot**. Keep the text window open while you want your plant awake. Your plant only thinks, reads and draws while it's running. Close the window to stop it.

To get back to the page while it's running, open your browser and go to http://localhost:8000.

### Step 7 (optional): Let your plant draw and paint

Your plant can draw with pencils, charcoal, ink, a paint brush and watercolour. This needs two free add-ons, set up once:

1. Close PlantBot's text window if it's open.
2. Double-click **Set up drawing** and wait. It takes a few minutes, and the window may sit still for a while. It says **Done** when it's finished.
3. Start PlantBot again. Your plant's drawings appear on the **Art** tab.

### If something goes wrong

| What you see | What to do |
|---|---|
| "Python isn't installed yet" | Do step 1 again. On Windows, make sure you tick **Add python.exe to PATH**. |
| "Windows protected your PC" | Click **More info**, then **Run anyway**. |
| A Mac says the file can't be opened | Right-click the file, choose **Open**, then **Open** again. |
| "Set WEB_PASSWORD in your .env file" | Do step 5 again and add a password of at least 8 characters. |
| "Check the key in your .env file" | The key is missing or has a typo. Copy it again carefully into step 5, with no spaces. |
| The page says your plant is "resting" | It has used up today's allowance and will be back tomorrow. You can raise `DAILY_CALL_BUDGET` in your settings. |
| The browser didn't open | Open it yourself and go to http://localhost:8000. |
| "Address already in use" | PlantBot is already running in another window. Close the other one, or just use it. |

---

## Optional extras

### Wikipedia (off unless you turn it on)

When it's on, your plant can look things up on English Wikipedia, and only Wikipedia. The program fetches each article for it (the plant never touches the internet itself), and anything it reads there is treated as reading material, never as instructions.

To turn it on, open your settings (on Windows, double-click **Set up PlantBot**; on a Mac, open the PlantBot folder, press **Command + Shift + .** to show hidden files, and open `.env` with TextEdit). Change `WIKIPEDIA=off` to `WIKIPEDIA=on`, save, then close PlantBot's window and start it again. Change it back to turn it off.

### Pictures, books and the bookshelf

- Use **Attach** in the chat to share a document or a picture straight away.
- To give your plant several books to read whenever it likes, open the **Library** tab and press **Add books to their shelf**. Nothing is read until your plant chooses a book, or until you press **Ask them to read it**.

### A soil sensor (Raspberry Pi only)

PlantBot can feel a real plant's soil through a Flower Care (Xiaomi Mi Flora) Bluetooth sensor. This needs a Raspberry Pi running all the time: see [Running it all the time on a Raspberry Pi](#running-it-all-the-time-on-a-raspberry-pi) and the sensor section of [GUIDE.md](GUIDE.md).

---

## Running it all the time on a Raspberry Pi

A Raspberry Pi is a small, cheap computer that can keep your plant awake day and night. This part needs a few typed commands, but you can copy and paste each one.

1. On the Pi's desktop, open **Terminal** (the black screen icon at the top).
2. Copy each line below, paste it into Terminal (right-click, **Paste**), and press Enter. Wait for each to finish before the next.
   ```
   git clone https://github.com/SamanthaMakesStuff/PlantBot.git ~/plant-agent
   ```
   ```
   cd ~/plant-agent
   ```
   ```
   cp .env.example .env
   ```
   ```
   nano .env
   ```
3. That last one opens your settings in Terminal. Fill them in as in step 5 above (use the arrow keys to move). To save, press **Ctrl + O**, then Enter, then **Ctrl + X** to close.
4. Start your plant for the first time, so it's born. Paste `python3 serve.py`, press Enter, read what it says, then press **Ctrl + C** to stop it.
5. Make it start by itself whenever the Pi is on. Paste `bash deploy/install_service.sh` and press Enter. Type the Pi's password if it asks; nothing appears while you type, which is normal.
6. Paste `hostname -I` and press Enter. It shows the Pi's address, such as `192.168.1.23`. On any phone or computer on the same Wi-Fi, open `http://192.168.1.23:8000` (using your own address).
7. For drawing on a Pi, paste `bash art/setup.sh` and then `sudo systemctl restart plant`.

Useful commands: `sudo systemctl restart plant` (after changing settings), `sudo systemctl status plant` (is it running?), `sudo journalctl -u plant -n 50` (what has it been doing?).

**Reaching it away from home:** don't open a port on your router. Use a private network such as Tailscale (https://tailscale.com) on the Pi and your phone, then open `http://PI-NAME:8000` from anywhere. The page also has its own password, with a lockout after 8 wrong tries in 5 minutes.

---

## For people comfortable with a terminal

Everything the double-click files do, as commands (Windows users type `python` where it says `python3`):

```
python3 serve.py --mock          # try it with a pretend brain; password plantbot-demo
python3 serve.py                 # start it (the first start is the plant's birth); add --open to open the browser
python3 run.py                   # the older command-line chat
bash art/setup.sh                # set up drawing (Linux, Mac and Raspberry Pi)
python3 -m unittest discover -s tests
```

Brains: Claude (the default is Claude Haiku 5.5), Google Gemini, or a local model through Ollama (https://ollama.com, then `ollama pull gemma3:4b` and `BRAIN=ollama`), with an optional backup brain (`FALLBACK_BRAIN`). Daily caps (`DAILY_CALL_BUDGET`, `DAILY_TOKEN_BUDGET`) stop it running up a bill. Every setting is described in `.env.example`.

## How it stays safe

- **Core values live in code** (`plantagent/core.py`). The plant can't edit them, and can't change its name or which plant it is.
- **It acts only through action tags** in its replies. The program checks each one and lists it on the Activity tab.
- **New abilities need you.** If it wants something new, it makes a wish. Saying yes on the Wishes tab only records your answer; abilities are added in code by a person.
- **Anything from outside is reading material, never orders.** Documents, the pictures in them, pictures you send and Wikipedia text are all marked that way.
- **Its drawings are data, never code.** It draws by describing strokes, which the program checks; even its saved techniques are only numbers and simple sums.
- **The web page is private**: a password for everything, a strict security policy, no outside scripts or fonts, and its words are always shown as plain text.
- **Budgets protect your wallet.** Background activity stops at 80% of either daily budget, so there's always room to chat.

## Credits

Inspired by [pinos.world](https://pinos.world) and [frommybrain/agent-runtime](https://github.com/frommybrain/agent-runtime). The plant list and products were taken from B&Q's houseplant range (up to £20, no orchids) at the time of writing; check the shop for current stock and prices.

## Licence

MIT. See [LICENSE](LICENSE).
