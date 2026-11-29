# Minecraft-Onfline-Bot

A configurable Mineflayer bot for offline-mode Minecraft servers. It connects with an offline username, listens for private whispers, and can be controlled from a local web app.

## Requirements

- Node.js 20 or newer
- A Minecraft Java server that permits offline-mode connections, and permission to use a bot there
- Optional: an OpenAI-compatible chat-completions API key for AI-generated replies

> Offline-mode usernames are not verified by Mojang/Microsoft. Use this only on servers where you are authorized to connect; do not impersonate another player's name.

## Run

```bash
npm install
cp .env.example .env
npm start
```

Open <http://127.0.0.1:3000>. Enter the server hostname, port, bot username, and optionally the Minecraft Java version. Leave the version blank to let Mineflayer attempt auto-detection.

By default, the app binds to `127.0.0.1` so only the computer running it can access the control panel. Do not expose the app directly to the internet. To change the port, set `APP_PORT` in `.env`.

## Whisper-only replies

The bot responds through Mineflayer's private `whisper` event and sends its reply back with a private whisper. Ordinary public chat does not trigger a response. Replies are rate-limited per player and globally. With no AI API key configured, the bot sends a short setup reply to each eligible whisper. To enable AI, configure `BOT_AI_API_KEY`, `BOT_AI_BASE_URL` (defaults to OpenAI), and `BOT_AI_MODEL` in `.env`, then restart the app. Keep the API key private; it is only read by the server process.

The control panel can connect/disconnect and send a message manually. Manual messages are public in-game chat by design; automatic replies remain private.

## Notes

- Whisper detection depends on the server exposing private messages as Minecraft whispers. Some server plugins/custom chat formats may not be recognized by Mineflayer's whisper event.
- The bot only handles Minecraft Java Edition through Mineflayer.
- Choose an appropriate version if auto-detection does not work. The bot does not attempt to evade server rules, bans, or anti-cheat systems.
