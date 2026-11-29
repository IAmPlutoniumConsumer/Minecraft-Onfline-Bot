const mineflayer = require('mineflayer');

const MAX_MESSAGE_LENGTH = 180;
const MIN_REPLY_INTERVAL_MS = 2500;
const PER_PLAYER_INTERVAL_MS = 10000;

function cleanMessage(text) {
  return String(text || '')
    .replace(/[\u0000-\u001f\u007f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, MAX_MESSAGE_LENGTH);
}

class MinecraftBot {
  constructor(onChange, onLog) {
    this.bot = null;
    this.options = null;
    this.onChange = onChange;
    this.onLog = onLog;
    this.lastReplyAt = 0;
    this.playerReplyTimes = new Map();
    this.pendingReplies = new Set();
    this.status = { state: 'stopped', username: '', server: '', version: '', error: '' };
  }

  getStatus() {
    return { ...this.status };
  }

  updateStatus(patch) {
    this.status = { ...this.status, ...patch };
    this.onChange(this.getStatus());
  }

  log(message) {
    this.onLog(message);
  }

  start(options) {
    if (this.bot) throw new Error('The bot is already running or connecting.');
    const host = String(options.host || '').trim();
    const username = String(options.username || '').trim();
    const port = Number(options.port || 25565);
    const version = String(options.version || '').trim() || false;

    if (!host || host.length > 253 || /[\s/]/.test(host)) throw new Error('Enter a valid server hostname or IP address.');
    if (!/^[A-Za-z0-9_]{3,16}$/.test(username)) throw new Error('Bot name must be 3–16 letters, numbers, or underscores.');
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Port must be between 1 and 65535.');

    this.options = { host, username, port, version };
    this.updateStatus({ state: 'connecting', username, server: `${host}:${port}`, version: version || 'auto', error: '' });
    this.log(`Connecting to ${host}:${port} as ${username} using offline-mode authentication.`);

    try {
      const bot = mineflayer.createBot({
        host,
        port,
        username,
        auth: 'offline',
        ...(version ? { version } : {}),
        checkTimeoutInterval: 30000
      });
      this.bot = bot;

      bot.once('login', () => {
        this.updateStatus({ state: 'online' });
        this.log(`Connected as ${bot.username}. The bot only replies to private whispers.`);
      });
      bot.on('whisper', (sender, message) => {
        void this.handleWhisper(sender, message);
      });
      bot.on('kicked', (reason) => {
        this.log(`Disconnected by server: ${cleanMessage(typeof reason === 'string' ? reason : JSON.stringify(reason))}`);
      });
      bot.on('error', (error) => {
        this.updateStatus({ error: error.message || 'Connection error' });
        this.log(`Bot error: ${error.message || error}`);
      });
      bot.on('end', (reason) => {
        this.log(`Connection ended${reason ? `: ${cleanMessage(reason)}` : '.'}`);
        this.bot = null;
        this.pendingReplies.clear();
        this.updateStatus({ state: 'stopped' });
      });
    } catch (error) {
      this.bot = null;
      this.updateStatus({ state: 'stopped', error: error.message });
      throw error;
    }
  }

  async handleWhisper(sender, message) {
    if (!this.bot || this.status.state !== 'online' || !sender || sender === this.bot.username) return;
    const text = cleanMessage(message);
    if (!text || this.pendingReplies.has(sender)) return;

    const now = Date.now();
    if (now - this.lastReplyAt < MIN_REPLY_INTERVAL_MS) return;
    if (now - (this.playerReplyTimes.get(sender) || 0) < PER_PLAYER_INTERVAL_MS) return;

    this.pendingReplies.add(sender);
    this.lastReplyAt = now;
    this.playerReplyTimes.set(sender, now);
    this.log(`Private whisper from ${sender}: ${text}`);
    try {
      const reply = await this.generateReply(sender, text);
      // Do not send if the bot disconnected while the AI request was running.
      if (this.bot && this.status.state === 'online' && reply) {
        this.bot.whisper(sender, reply);
        this.log(`Replied privately to ${sender}.`);
      }
    } catch (error) {
      this.log(`Could not create a reply: ${error.message}`);
    } finally {
      this.pendingReplies.delete(sender);
    }
  }

  async generateReply(sender, message) {
    const apiKey = process.env.BOT_AI_API_KEY;
    if (!apiKey) return `Hi ${sender}! I am an offline-mode bot. Add an AI API key in .env to enable AI replies.`;

    const baseUrl = (process.env.BOT_AI_BASE_URL || 'https://api.openai.com/v1').replace(/\/$/, '');
    const response = await fetch(`${baseUrl}/chat/completions`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
      signal: AbortSignal.timeout(20000),
      body: JSON.stringify({
        model: process.env.BOT_AI_MODEL || 'gpt-4o-mini',
        messages: [
          { role: 'system', content: process.env.BOT_AI_SYSTEM_PROMPT || 'You are a friendly Minecraft bot. Reply briefly and respectfully.' },
          { role: 'user', content: `${sender} whispered: ${message}` }
        ],
        max_tokens: 100,
        temperature: 0.7
      })
    });
    if (!response.ok) throw new Error(`AI service returned HTTP ${response.status}.`);
    const data = await response.json();
    return cleanMessage(data.choices?.[0]?.message?.content || 'Sorry, I could not think of a reply.');
  }

  sendManualMessage(message) {
    if (!this.bot || this.status.state !== 'online') throw new Error('Connect the bot before sending a message.');
    const text = cleanMessage(message);
    if (!text) throw new Error('Enter a message first.');
    this.bot.chat(text);
    this.log('Sent a message from the local control panel.');
  }

  stop() {
    if (!this.bot) {
      this.updateStatus({ state: 'stopped' });
      return;
    }
    this.updateStatus({ state: 'stopping' });
    this.bot.quit('Stopped from local control panel');
  }
}

module.exports = { MinecraftBot };
