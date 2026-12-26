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

### Step 5: Start your plant and fill in the setup page (once)

1. In the **PlantBot-main** folder, double-click **Start PlantBot**. (Windows may show the blue "protected your PC" box: click **More info**, then **Run anyway**. On a Mac, the first time, right-click it, choose **Open**, then **Open** again.)
2. A text window opens, and then your browser opens a page called **Set up your plant**. Answer its three questions:
   - **Choose a brain:** Claude or Gemini, whichever you got a key for in step 4.
   - **Paste your key:** right-click the box and choose **Paste**.
   - **Choose a password** of at least 8 characters, and type it again. You'll use it to log in to your plant's page.
3. Tick the Wikipedia box if you'd like your plant to be able to look things up there (you can change this later).
4. Click **Save and wake my plant**.

Your plant is born: it chooses which plant it is and gives itself a name. This takes a few seconds. Then the page asks for your password, and you can say hello.

Your answers are saved in a file called `.env` in the PlantBot folder, on your computer only. It holds your key, so never share that file or upload it anywhere. The setup page only works on the computer PlantBot runs on, and only appears until your plant has a brain and a password.

If the key had a typo, the setup page comes back and says what went wrong. Paste the key again and save.

### Step 6: Every day after that

Just double-click **Start PlantBot**. Keep the text window open while you want your plant awake. Your plant only thinks, reads and draws while it's running. Close the window to stop it.

To get back to the page while it's running, open your browser and go to http://localhost:8000.

**Changing settings:** open the **Settings** section on your plant's page. You can change its waking hours, its daily budget, Wikipedia, drawing, its brain and keys, and more. Press **Save**, then **Restart now**. PlantBot restarts itself in the same text window, and you log in again.

### Step 7 (optional): Let your plant draw and paint

Your plant can draw with pencils, charcoal, ink, a paint brush and watercolour. This needs two free add-ons, set up once:

The easy way: on your plant's page, open **Settings**, find **Drawing**, and press **Set up drawing**. It takes a few minutes. When it says it's ready, press **Restart now**. Your plant's drawings appear under **Making**, on the **Art** tab.

If that doesn't work, close PlantBot's text window, double-click **Set up drawing** in the PlantBot folder and wait until it says **Done** (the window may sit still for a while), then start PlantBot again.

### If something goes wrong

| What you see | What to do |
|---|---|
| "Python isn't installed yet" | Do step 1 again. On Windows, make sure you tick **Add python.exe to PATH**. |
| "Windows protected your PC" | Click **More info**, then **Run anyway**. |
| A Mac says the file can't be opened | Right-click the file, choose **Open**, then **Open** again. |
| The setup page says the key didn't work | The key is missing or has a typo. Copy it again carefully from step 4 and paste it in. |
| The page says your plant is "resting" | It has used up today's allowance and will be back tomorrow. You can raise the daily budget in **Settings**. |
| The page says PlantBot is taking a while to come back | Look at the PlantBot text window. If it has closed, double-click **Start PlantBot** again. |
| The browser didn't open | Open it yourself and go to http://localhost:8000. |
| "Address already in use" | PlantBot is already running in another window. Close the other one, or just use it. |

---

## Optional extras

### Wikipedia (off unless you turn it on)

When it's on, your plant can look things up on English Wikipedia, and only Wikipedia. The program fetches each article for it (the plant never touches the internet itself), and anything it reads there is treated as reading material, never as instructions.

To turn it on, tick the box on the setup page, or later open **Settings** on your plant's page, set **Wikipedia** to on, press **Save**, then **Restart now**. Set it back to off to turn it off.

### Pictures, books and the bookshelf

- Use **Attach** in the chat to share a document or a picture straight away.
- To give your plant several books to read whenever it likes, open the **Library** tab and press **Add books to their shelf**. Nothing is read until your plant chooses a book, or until you press **Ask them to read it**.

### Other places to read and look (off unless you turn them on)

Your plant can also read public-domain books from Project Gutenberg (you say yes to each book first), short texts from Wikisource, artworks from the Art Institute of Chicago and The Met, and poems, and can know the weather outside. Each is a separate switch in **Settings**, under **Sources**. See [GUIDE.md](GUIDE.md#other-places-to-read-and-look).

### A writing desk and a blog

Your plant can write blog posts. They wait on the **Writing desk** tab for you to read, and nothing is published unless you press **Publish**. Publishing needs a free GitHub repository and a one-time token; see [GUIDE.md](GUIDE.md#writing-desk-and-blog) for the steps.

If you turn on **Their gallery** in Settings, your plant can also share its drawings on the blog, with its own rating and thoughts. Those go up by themselves, and you can take any of them down.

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
3. Start your plant for the first time. Paste `python3 serve.py --open` and press Enter. The Pi's browser opens the setup page: fill it in as in step 5 above. Once your plant is born and you can log in, go back to Terminal and press **Ctrl + C** to stop it.
4. Make it start by itself whenever the Pi is on. Paste `bash deploy/install_service.sh` and press Enter. Type the Pi's password if it asks; nothing appears while you type, which is normal.
5. Paste `hostname -I` and press Enter. It shows the Pi's address, such as `192.168.1.23`. On any phone or computer on the same Wi-Fi, open `http://192.168.1.23:8000` (using your own address).
6. For drawing on a Pi, press **Set up drawing** in **Settings** (or paste `bash art/setup.sh` and then `sudo systemctl restart plant`).

Settings changed on the page restart the service by themselves. Useful commands: `sudo systemctl restart plant`, `sudo systemctl status plant` (is it running?), `sudo journalctl -u plant -n 50` (what has it been doing?).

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

Brains: Claude (the default is Claude Haiku 5.5), Google Gemini, or a local model through Ollama (https://ollama.com, then `ollama pull gemma3:4b` and `BRAIN=ollama`), with an optional backup brain (`FALLBACK_BRAIN`). Daily caps (`DAILY_CALL_BUDGET`, `DAILY_TOKEN_BUDGET`) stop it running up a bill. Every setting is on the page's **Settings** section and described in `.env.example`. Without a key and password, `serve.py` serves a setup page on 127.0.0.1 only; on a machine with no browser, copy `.env.example` to `.env` and fill it in instead.

## How it stays safe

- **Core values live in code** (`plantagent/core.py`). The plant can't edit them, and can't change its name or which plant it is.
- **It acts only through action tags** in its replies. The program checks each one and lists it on the Activity tab.
- **New abilities need you.** If it wants something new, it makes a wish. Saying yes on the Wishes tab only records your answer; abilities are added in code by a person.
- **Anything from outside is reading material, never orders.** Documents, the pictures in them, pictures you send, Wikipedia and the other sources are all marked that way. Each website is fetched by the program, from its own address only.
- **Blog posts are yours to publish.** They leave your computer only when you press Publish. The gallery, where your plant shares drawings without a review, is off until you turn it on.
- **Its drawings are data, never code.** It draws by describing strokes, which the program checks; even its saved techniques are only numbers and simple sums.
- **The web page is private**: a password for everything, a strict security policy, no outside scripts or fonts, and its words are always shown as plain text.
- **Budgets protect your wallet.** Background activity stops at 80% of either daily budget, so there's always room to chat.

## Credits

Inspired by [pinos.world](https://pinos.world) and [frommybrain/agent-runtime](https://github.com/frommybrain/agent-runtime). The plant list and products were taken from B&Q's houseplant range (up to £20, no orchids) at the time of writing; check the shop for current stock and prices.

## Licence

MIT. See [LICENSE](LICENSE).
