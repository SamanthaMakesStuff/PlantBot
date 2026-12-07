#!/usr/bin/env python3
"""Start the web page and timed thoughts:   python3 serve.py   (add --mock to try it with no API key)"""
from __future__ import annotations

import os
import socket
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer

from plantagent import setup_page
from plantagent.agent import BirthError, PlantAgent, find_variety, load_plants, shopping_hint
from plantagent.brains import BrainError, build_router
from plantagent.config import Config
from plantagent.memory import Memory
from plantagent.notify import make_notifier
from plantagent.scheduler import Scheduler
from plantagent.server import App, make_handler


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def run_setup(cfg, problem: str = "") -> int:
    """No key or password yet (or the brain didn't work): show the first-time setup page instead of the plant's page.
    It only listens on this computer. Saving restarts PlantBot, and the plant is born on that start."""
    from plantagent import settings, setup_page
    setup_page.start_env_file()
    server = ThreadingHTTPServer(("127.0.0.1", cfg.web_port),
                                 setup_page.make_setup_handler(problem, lambda: settings.restart(delay=0.5)))
    server.daemon_threads = True
    print("PlantBot needs setting up. On this computer, open:  http://localhost:%d" % cfg.web_port)
    if problem:
        print(problem)
    print("Keep this window open while you set it up.", flush=True)
    if "--open" in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{cfg.web_port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGoodbye.")
    finally:
        server.server_close()
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    mock = "--mock" in sys.argv
    cfg = Config()
    if mock:
        cfg.data_dir = cfg.data_dir.parent / "data_mock"
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        os.environ["PLANT_ENV_FILE"] = str(cfg.data_dir / "settings.env")  # trying it never touches the real .env
    if not mock and setup_page.needs_setup(cfg):
        return run_setup(cfg)
    mem = Memory(cfg.data_dir)
    try:
        router = build_router(cfg, mock=mock)
    except BrainError as e:
        if mock:
            print(f"Can't start: {e}")
            return 1
        return run_setup(cfg, f"PlantBot couldn't start its brain: {e}. Check the brain and key below.")
    agent = PlantAgent(router, mem, cfg.max_reply_tokens, cfg.wikipedia, cfg.wikipedia_daily_limit)
    agent.notify = None if mock else make_notifier(cfg.ntfy_topic, cfg.ntfy_server)
    if not mem.has_persona():
        if mock:
            agent.birth()
        else:  # the first start is the plant's birth, so a beginner never needs the command-line chat
            print("\nA new plant is about to wake up and choose what it is. This takes a moment...\n", flush=True)
            try:
                persona = agent.birth()
            except BirthError:
                print("Your plant couldn't decide what to be. Start PlantBot again to give it another try.")
                return 1
            except (BrainError, ValueError) as e:
                print(f"Your plant couldn't be born: {e}")
                return run_setup(cfg, f"Your plant couldn't be born: {e}. Check the key below (and that your "
                                      "account has credit), then try again.")
            print(f"It chose to be a {persona['variety']} and named itself {persona['name']}.")
            print(f"Why: {persona['why_this_plant']}\n")
            print(shopping_hint(find_variety(persona["variety"], load_plants())))
            print(f"\n{persona['name']}: {persona['first_words']}\n", flush=True)

    agent.settle_in()  # one-off changes that came with an update, told to them at their next quiet time
    password, host = cfg.web_password, cfg.web_host
    if not password:
        if mock:
            password, host = "plantbot-demo", "127.0.0.1"
        else:
            print("Set WEB_PASSWORD in your .env file (at least 8 characters). The page is private, so it needs one.")
            return 1
    if len(password) < 8:
        print("WEB_PASSWORD must be at least 8 characters.")
        return 1

    app = App(agent, mem, router, password)
    scheduler = Scheduler(app, cfg.think_every_minutes, cfg.awake_start, cfg.awake_end)
    app.scheduler = scheduler
    stop = threading.Event()
    threading.Thread(target=scheduler.run_forever, args=(stop,), daemon=True).start()

    server = ThreadingHTTPServer((host, cfg.web_port), make_handler(app))
    server.daemon_threads = True
    name = agent.persona["name"]
    print(f"{name} is awake. Open one of these in a browser:")
    print(f"  http://localhost:{cfg.web_port}")
    if host not in ("127.0.0.1", "localhost"):
        print(f"  http://{lan_ip()}:{cfg.web_port}   (from another device on your Wi-Fi)")
    if mock:
        print("Mock mode. Password: plantbot-demo")
    print(f"Brain: {router.describe()}")
    print("Phone nudges when they write to you: " + ("on" if agent.notify else "off (set NTFY_TOPIC in .env to turn on)"))
    print("Press Ctrl+C to stop.", flush=True)
    if "--open" in sys.argv:  # used by the double-click start files: opens the page in the browser
        threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{cfg.web_port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGoodbye.")
    finally:
        stop.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
