"""Python-only local control panel and whisper-reply Minecraft bot."""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
MAX_CHAT = 180


def load_dotenv() -> None:
    """Load simple KEY=VALUE settings from .env without an extra dependency."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def clean_text(value: Any, limit: int = MAX_CHAT) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(value or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]


def component_text(value: Any) -> str:
    """Flatten common Minecraft text-component JSON into searchable text."""
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value
        return component_text(parsed)
    if isinstance(value, list):
        return "".join(component_text(item) for item in value)
    if isinstance(value, dict):
        pieces = []
        if isinstance(value.get("text"), str):
            pieces.append(value["text"])
        if isinstance(value.get("with"), list):
            pieces.extend(component_text(item) for item in value["with"])
        if isinstance(value.get("extra"), list):
            pieces.extend(component_text(item) for item in value["extra"])
        return "".join(pieces)
    return ""


# Only system/private chat messages matching an explicit whisper format are
# considered. Ordinary player chat events are deliberately never used.
WHISPER_PATTERNS = (
    re.compile(r"^\s*([A-Za-z0-9_]{3,16}) whispers to you:\s*(.+?)\s*$", re.I),
    re.compile(r"^\s*([A-Za-z0-9_]{3,16}) whispers:\s*(.+?)\s*$", re.I),
    re.compile(r"^\s*From\s+([A-Za-z0-9_]{3,16}):\s*(.+?)\s*$", re.I),
    re.compile(r"^\s*\[([A-Za-z0-9_]{3,16})\s*->\s*(?:you|me)\]\s*(.+?)\s*$", re.I),
)


def parse_whisper(content: Any) -> tuple[str, str] | None:
    text = clean_text(component_text(content), 1000)
    for pattern in WHISPER_PATTERNS:
        match = pattern.match(text)
        if match:
            sender, message = match.groups()
            message = clean_text(message)
            if message:
                return sender, message
    return None


class BotManager:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.status: dict[str, Any] = {
            "state": "stopped", "username": "", "server": "", "version": "", "error": ""
        }
        self.logs: list[dict[str, str]] = []
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run_loop, daemon=True, name="minecraft-bot-loop")
        self.thread.start()
        self.client: Any = None
        self.bot_task: asyncio.Task[Any] | None = None
        self.last_reply_at = 0.0
        self.player_reply_times: dict[str, float] = {}
        self.pending: set[str] = set()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def log(self, message: str) -> None:
        entry = {"time": datetime.now(timezone.utc).isoformat(), "message": clean_text(message, 500)}
        with self.lock:
            self.logs.append(entry)
            self.logs = self.logs[-100:]
        print(f"[{entry['time']}] {entry['message']}", flush=True)

    def update_status(self, **changes: Any) -> None:
        with self.lock:
            self.status.update(changes)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {"status": dict(self.status), "logs": list(self.logs)}

    def start(self, options: dict[str, Any]) -> None:
        with self.lock:
            if self.status["state"] != "stopped":
                raise ValueError("The bot is already running or connecting.")
        host = str(options.get("host", "")).strip()
        username = str(options.get("username", "")).strip()
        try:
            port = int(options.get("port", 25565))
        except (TypeError, ValueError) as exc:
            raise ValueError("Port must be a number between 1 and 65535.") from exc
        version = str(options.get("version", "")).strip()
        if not host or len(host) > 253 or re.search(r"[\s/]", host):
            raise ValueError("Enter a valid server hostname or IP address.")
        if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", username):
            raise ValueError("Bot name must be 3–16 letters, numbers, or underscores.")
        if not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")

        protocols = {
            "1.20.2": 764, "1.20.4": 765, "1.20.6": 766,
            "1.21": 767, "1.21.1": 767, "1.21.2": 768, "1.21.3": 768,
            "1.21.4": 769, "1.21.5": 770, "1.21.6": 771, "1.21.7": 772,
            "1.21.8": 772, "1.21.9": 773, "1.21.10": 774, "1.21.11": 775,
        }
        if version and version not in protocols:
            raise ValueError("Unsupported version by this app. Leave it blank for latest, or choose a supported 1.20.2–1.21.11 version.")
        protocol = protocols.get(version, 775)
        self.update_status(state="connecting", username=username, server=f"{host}:{port}", version=version or "latest", error="")
        self.log(f"Connecting to {host}:{port} as {username} using offline-mode authentication.")
        future = asyncio.run_coroutine_threadsafe(self._connect(host, port, username, protocol), self.loop)
        try:
            future.result(timeout=3)
        except TimeoutError:
            pass
        except Exception as exc:
            self.update_status(state="stopped", error=str(exc))
            raise ValueError(str(exc)) from exc

    async def _connect(self, host: str, port: int, username: str, protocol: int) -> None:
        from mcpycore import MinecraftClient

        client = MinecraftClient(host=host, port=port, username=username, protocol_version=protocol)
        self.client = client
        self.pending.clear()

        @client.event
        async def on_connect(_client: Any) -> None:
            self.update_status(state="online", error="")
            self.log(f"Connected as {username}. Only explicit private-whisper formats trigger replies.")

        @client.event
        async def on_system_chat(content: Any, _overlay: bool) -> None:
            parsed = parse_whisper(content)
            if parsed:
                await self._handle_whisper(client, *parsed)

        @client.event
        async def on_error(exc: Exception) -> None:
            self.update_status(error=str(exc))
            self.log(f"Bot error: {exc}")

        @client.event
        async def on_disconnect(reason: str) -> None:
            self.log(f"Connection ended: {clean_text(reason)}")

        async def run() -> None:
            try:
                await client.start()
            finally:
                if self.client is client:
                    self.client = None
                    self.pending.clear()
                    self.update_status(state="stopped")

        self.bot_task = asyncio.create_task(run())

    async def _handle_whisper(self, client: Any, sender: str, message: str) -> None:
        if client is not self.client or self.status["state"] != "online" or sender.casefold() == self.status["username"].casefold():
            return
        now = time.monotonic()
        if sender.casefold() in self.pending or now - self.last_reply_at < 2.5 or now - self.player_reply_times.get(sender.casefold(), 0) < 10:
            return
        self.pending.add(sender.casefold())
        self.last_reply_at = now
        self.player_reply_times[sender.casefold()] = now
        self.log(f"Private whisper from {sender}: {message}")
        try:
            reply = await self.generate_reply(sender, message)
            if client is self.client and self.status["state"] == "online" and reply:
                await client.send_chat(f"/tell {sender} {reply}")
                self.log(f"Replied privately to {sender}.")
        except Exception as exc:
            self.log(f"Could not create a reply: {exc}")
        finally:
            self.pending.discard(sender.casefold())

    async def generate_reply(self, sender: str, message: str) -> str:
        api_key = os.environ.get("BOT_AI_API_KEY", "").strip()
        if not api_key:
            return f"Hi {sender}! I'm the server bot. AI replies aren't configured yet."
        base_url = os.environ.get("BOT_AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        payload = {
            "model": os.environ.get("BOT_AI_MODEL", "gpt-4o-mini"),
            "messages": [
                {"role": "system", "content": os.environ.get("BOT_AI_SYSTEM_PROMPT", "You are a friendly Minecraft bot. Reply briefly and respectfully. Do not claim to be human.")},
                {"role": "user", "content": f"{sender} whispered: {message}"},
            ],
            "max_tokens": 100,
            "temperature": 0.7,
        }
        request = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )

        def fetch() -> str:
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    data = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                raise RuntimeError(f"AI service returned HTTP {exc.code}.") from exc
            return clean_text(data.get("choices", [{}])[0].get("message", {}).get("content", ""))

        return await asyncio.to_thread(fetch)

    def stop(self) -> None:
        client = self.client
        if client is None:
            self.update_status(state="stopped")
            return
        self.update_status(state="stopping")
        self.log("Disconnect requested from local control panel.")
        asyncio.run_coroutine_threadsafe(client.stop(), self.loop)

    def send_message(self, message: Any) -> None:
        text = clean_text(message)
        if not text:
            raise ValueError("Enter a message first.")
        client = self.client
        if client is None or self.status["state"] != "online":
            raise ValueError("Connect the bot before sending a message.")
        future = asyncio.run_coroutine_threadsafe(client.send_chat(text), self.loop)
        try:
            future.result(timeout=5)
        except TimeoutError as exc:
            raise ValueError("Sending timed out.") from exc
        self.log("Sent a message from the local control panel (public chat).")


load_dotenv()
manager = BotManager()


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalWhisperBot/1.0"

    def log_message(self, _format: str, *_args: Any) -> None:
        return

    def _json(self, code: int, data: dict[str, Any]) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 4096:
            raise ValueError("Request is too large.")
        value = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object.")
        return value

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/status":
            self._json(200, manager.snapshot())
            return
        relative = "index.html" if path == "/" else unquote(path.lstrip("/"))
        target = (PUBLIC / relative).resolve()
        if not target.is_relative_to(PUBLIC.resolve()) or not target.is_file():
            self.send_error(404)
            return
        content_type = {
            ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
        }.get(target.suffix, "application/octet-stream")
        raw = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        try:
            data = self._body()
            path = urlsplit(self.path).path
            if path == "/api/start":
                manager.start(data)
                self._json(200, {"ok": True, "status": manager.snapshot()["status"]})
            elif path == "/api/stop":
                manager.stop()
                self._json(200, {"ok": True})
            elif path == "/api/message":
                manager.send_message(data.get("message"))
                self._json(200, {"ok": True})
            else:
                self._json(404, {"ok": False, "error": "Not found."})
        except (ValueError, json.JSONDecodeError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            manager.log(f"App request error: {exc}")
            self._json(500, {"ok": False, "error": "The request could not be completed."})


def main() -> None:
    host = os.environ.get("APP_HOST", "127.0.0.1")
    port = int(os.environ.get("APP_PORT", "3000"))
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("For safety, APP_HOST must remain localhost (127.0.0.1).")
    server = ThreadingHTTPServer((host, port), Handler)
    manager.log(f"Control panel ready at http://{host}:{port} (localhost only).")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        manager.stop()
        server.server_close()
        manager.loop.call_soon_threadsafe(manager.loop.stop)


if __name__ == "__main__":
    main()
