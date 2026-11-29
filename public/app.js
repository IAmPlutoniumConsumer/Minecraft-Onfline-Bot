const statusEl = document.querySelector('#status');
const connectForm = document.querySelector('#connect-form');
const connectButton = document.querySelector('#connect');
const disconnectButton = document.querySelector('#disconnect');
const sendButton = document.querySelector('#send');
const errorEl = document.querySelector('#connection-error');
const logsEl = document.querySelector('#logs');
let renderedLogCount = 0;

function setStatus(status) {
  statusEl.textContent = status.state[0].toUpperCase() + status.state.slice(1);
  statusEl.dataset.state = status.state;
  const canConnect = status.state === 'stopped';
  connectButton.disabled = !canConnect;
  disconnectButton.disabled = canConnect || status.state === 'stopping';
  sendButton.disabled = status.state !== 'online';
  errorEl.textContent = status.error || '';
}

function renderLogs(logs) {
  if (logs.length < renderedLogCount) {
    logsEl.replaceChildren();
    renderedLogCount = 0;
  }
  for (const entry of logs.slice(renderedLogCount)) {
    const row = document.createElement('div');
    row.className = 'log-row';
    const time = document.createElement('time');
    time.textContent = new Date(entry.time).toLocaleTimeString();
    const message = document.createElement('span');
    message.textContent = entry.message;
    row.append(time, message);
    logsEl.append(row);
  }
  renderedLogCount = logs.length;
  logsEl.scrollTop = logsEl.scrollHeight;
}

async function refresh() {
  try {
    const response = await fetch('/api/status');
    const data = await response.json();
    setStatus(data.status);
    renderLogs(data.logs);
  } catch { /* The local server may be restarting. */ }
}

connectForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  errorEl.textContent = '';
  const values = Object.fromEntries(new FormData(connectForm));
  values.port = Number(values.port);
  try {
    const response = await fetch('/api/start', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values) });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not connect.');
    await refresh();
  } catch (error) { errorEl.textContent = error.message; }
});

disconnectButton.addEventListener('click', async () => {
  await fetch('/api/stop', { method: 'POST' });
  await refresh();
});

document.querySelector('#message-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const input = document.querySelector('#message');
  try {
    const response = await fetch('/api/message', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: input.value }) });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not send message.');
    input.value = '';
    await refresh();
  } catch (error) { errorEl.textContent = error.message; }
});

document.querySelector('#clear').addEventListener('click', () => { logsEl.replaceChildren(); renderedLogCount = 0; });
refresh();
setInterval(refresh, 1500);
