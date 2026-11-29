# Minecraft-Onfline-Bot

A Python-only local control panel and Minecraft Java Edition bot. It uses an offline-mode username, replies only to messages recognized as explicit private whispers, and can be controlled from a browser on the same computer.

## Requirements

- Python 3.11 or newer
- A Minecraft Java server that permits offline-mode connections, and permission to connect
- Optional: an OpenAI-compatible chat-completions API key for AI-generated replies

> Offline-mode usernames are not verified by Mojang/Microsoft. Use only a username you are entitled to use and servers where you are authorized to connect. The bot does not attempt to evade server rules, bans, or anti-cheat systems.

## Install and run (Python only)

Open a terminal in this repository and run:

```bash
python -m pip install -r requirements.txt
python app.py
```

On Windows, if `python` is not recognized, try `py -m pip install -r requirements.txt` and `py app.py` instead. Then open <http://127.0.0.1:3000>.

Enter the server host, port, bot username, and optionally the Minecraft Java version. Leave the version blank to use the latest protocol supported by the installed Minecraft library. The control panel runs on localhost only; do not expose it directly to the internet.

## Whisper-only replies

Only server/system chat messages that match an explicit incoming-whisper format are considered (for example, `PlayerName whispers to you: hello` or `From PlayerName: hello`). Ordinary public player-chat events do not trigger a response. Supported server chat plugins may use different formats; if the server doesn't deliver a recognizable private-whisper system message, the bot intentionally won't reply. Automatic replies are sent privately using `/tell`.

Replies are rate-limited per player and globally. If no AI key is configured, the bot sends a short local fallback response. To enable AI replies, copy `.env.example` to `.env`, set `BOT_AI_API_KEY` and, if needed, `BOT_AI_BASE_URL` and `BOT_AI_MODEL`, then restart the app. The key stays in the Python server process and is never sent to the browser.

The control panel can connect/disconnect and send a message manually. Manual messages are public in-game chat by design; automatic replies remain private.

## Minecraft protocol support

The Python client dependency supports Minecraft Java 1.20.2–1.21.11. Choose the matching version in the panel, or leave it blank to use the latest supported protocol. Newer Minecraft versions outside that library range are not supported yet.

## Project files

- `app.py` — Python web app, local API, offline client, whisper handling, optional AI replies
- `public/` — browser control panel
- `requirements.txt` — Python dependency list
- `src/` and `package.json` — legacy Node/Mineflayer files retained in repository history; they are not used by the Python instructions above. Node.js/npm are not required to run this Python app.
