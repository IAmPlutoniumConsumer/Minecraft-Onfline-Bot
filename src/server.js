require('dotenv').config();
const express = require('express');
const path = require('path');
const { MinecraftBot } = require('./bot');

const app = express();
const host = process.env.APP_HOST || '127.0.0.1';
const port = Number(process.env.APP_PORT || 3000);
const logs = [];
let status = { state: 'stopped', username: '', server: '', version: '', error: '' };

function addLog(message) {
  const entry = { time: new Date().toISOString(), message: String(message).slice(0, 500) };
  logs.push(entry);
  if (logs.length > 100) logs.shift();
  console.log(`[${entry.time}] ${entry.message}`);
}

const bot = new MinecraftBot((next) => { status = next; }, addLog);
app.disable('x-powered-by');
app.use(express.json({ limit: '4kb' }));
app.use(express.static(path.join(__dirname, '..', 'public')));

app.get('/api/status', (_req, res) => res.json({ status, logs }));
app.post('/api/start', (req, res) => {
  try {
    bot.start(req.body || {});
    res.json({ ok: true, status });
  } catch (error) {
    res.status(400).json({ ok: false, error: error.message });
  }
});
app.post('/api/stop', (_req, res) => {
  bot.stop();
  res.json({ ok: true });
});
app.post('/api/message', (req, res) => {
  try {
    bot.sendManualMessage(req.body?.message);
    res.json({ ok: true });
  } catch (error) {
    res.status(400).json({ ok: false, error: error.message });
  }
});
app.use((error, _req, res, _next) => {
  addLog(`App request error: ${error.message}`);
  res.status(400).json({ ok: false, error: 'Invalid request.' });
});

app.listen(port, host, () => {
  console.log(`Control panel: http://${host}:${port}`);
  addLog('Control panel ready. This app binds to localhost by default.');
});
