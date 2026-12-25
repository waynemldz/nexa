// Unofficial connector: links a WhatsApp number by QR code, for quick tests only.
// WhatsApp does not allow unofficial clients and may block the number. Use a spare one.
const fs = require('fs');
const path = require('path');
const { Client, LocalAuth } = require('whatsapp-web.js');
const qrcode = require('qrcode-terminal');

const envFile = path.join(__dirname, '..', '.env');
if (fs.existsSync(envFile)) process.loadEnvFile(envFile);

const API = process.env.NEXA_URL || 'http://127.0.0.1:8000';
const TOKEN = process.env.CONNECTOR_TOKEN;
if (!TOKEN) {
  console.error('Preencha CONNECTOR_TOKEN no arquivo .env (16 caracteres ou mais) e reinicie o Nexa.');
  process.exit(1);
}

const client = new Client({ authStrategy: new LocalAuth({ dataPath: path.join(__dirname, '.wwebjs_auth') }) });
const startedAt = Math.floor(Date.now() / 1000);

async function api(route, body) {
  const response = await fetch(`${API}/connector/${route}`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
    signal: AbortSignal.timeout(60_000),
  });
  if (!response.ok) throw new Error(`Nexa respondeu HTTP ${response.status}`);
  return response.json();
}

client.on('qr', (qr) => {
  console.log('Abra o WhatsApp > Aparelhos conectados > Conectar aparelho e leia o código:\n');
  qrcode.generate(qr, { small: true });
});

client.on('message', async (message) => {
  const isPrivateChat = /@(c\.us|lid)$/.test(message.from);
  // Ignore groups, status updates and anything received before starting.
  if (!isPrivateChat || message.fromMe || message.timestamp < startedAt) return;
  if (['e2e_notification', 'notification_template', 'call_log', 'protocol', 'revoked'].includes(message.type)) return;
  const isMedia = message.type !== 'chat';
  try {
    await api('messages', {
      id: message.id._serialized,
      address: message.from,
      text: isMedia ? `[${message.type}] ${message.body || ''}`.slice(0, 2000) : message.body,
      name: message._data?.notifyName || '',
      is_media: isMedia,
    });
  } catch (error) {
    console.error('Mensagem não processada:', error.message);
  }
});

async function sendPending() {
  try {
    for (const item of await api('outbox')) {
      try {
        await client.sendMessage(item.address, item.text);
      } catch (error) {
        console.error('Mensagem não enviada:', error.message);
        await api(`outbox/${item.id}/failed`);
      }
    }
  } catch (error) {
    console.error('Sem conexão com o Nexa:', error.message);
  }
  setTimeout(sendPending, 1000);
}

client.once('ready', () => {
  console.log('WhatsApp conectado. Mande uma mensagem de outro número para testar.');
  sendPending();
});
client.on('disconnected', (reason) => {
  console.error('WhatsApp desconectado:', reason);
  process.exit(1);
});
client.initialize().catch((error) => {
  console.error('Não foi possível iniciar o WhatsApp Web:', error.message);
  process.exit(1);
});
