import { element, formatted } from './common.js';

const TEXT = {
  pt: { subtitle: 'Simulador: nada é enviado ao WhatsApp', restart: 'Nova conversa', panel: 'Painel', send: 'Enviar', placeholder: 'Escreva como um cliente', team: 'Equipe', error: 'Não consegui falar com o Nexa. Confira se ele está rodando.' },
  en: { subtitle: 'Simulator: nothing is sent to WhatsApp', restart: 'New conversation', panel: 'Panel', send: 'Send', placeholder: 'Write as a customer', team: 'Team', error: 'Could not reach Nexa. Check that it is running.' },
};
const $ = (id) => document.getElementById(id);
let text = TEXT.pt;
let user = localStorage.getItem('nexa-user') || newUser();
let after = 0;
let reading = Promise.resolve();

function newUser() {
  const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');
  localStorage.setItem('nexa-user', id);
  return id;
}

function applyLanguage(data) {
  text = TEXT[data.language];
  document.documentElement.lang = data.language;
  $('title').textContent = `${data.assistant} · ${data.company}`;
  $('subtitle').textContent = text.subtitle;
  for (const id of ['restart', 'panel', 'send']) $(id).textContent = text[id];
  $('panel').hidden = !data.panel;
  $('text').placeholder = text.placeholder;
  $('text').setAttribute('aria-label', text.placeholder);
}

function show(message) {
  const bubble = element('article', { className: `message ${message.author === 'customer' ? 'right' : ''}` }, formatted(message.text));
  if (message.author === 'agent') bubble.append(element('footer', { textContent: text.team }));
  if (message.options.length) {
    bubble.append(element('div', { className: 'options' }, ...message.options.map((option) => {
      const button = element('button', { type: 'button' }, element('span', { textContent: option.title }));
      if (option.description) button.append(element('small', { textContent: option.description }));
      button.addEventListener('click', () => send(option.title, option.id));
      return button;
    })));
  }
  $('messages').append(bubble);
}

async function readOnce() {
  const asked = user;
  const response = await fetch(`/simulator/messages?user=${asked}&after=${after}`);
  if (!response.ok) throw new Error(response.status);
  const data = await response.json();
  if (asked !== user) return;
  applyLanguage(data);
  for (const message of data.messages) {
    show(message);
    after = message.id;
  }
  if (data.messages.length) $('messages').scrollTop = $('messages').scrollHeight;
  $('error').hidden = true;
}

// One read at a time, so a message is never shown twice.
function read() {
  reading = reading.then(readOnce).catch(() => {
    $('error').textContent = text.error;
    $('error').hidden = false;
  });
  return reading;
}

async function send(content, optionId = null) {
  $('send').disabled = true;
  try {
    const response = await fetch('/simulator/messages', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user, text: content, option_id: optionId }),
    });
    if (!response.ok) throw new Error(response.status);
    await read();
    return true;
  } catch {
    $('error').textContent = text.error;
    $('error').hidden = false;
    return false;
  } finally {
    $('send').disabled = false;
    $('text').focus();
  }
}

$('form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const content = $('text').value.trim();
  if (!content || $('send').disabled) return;
  $('text').value = '';
  if (!await send(content)) $('text').value = content;
});

$('restart').addEventListener('click', () => {
  user = newUser();
  after = 0;
  $('messages').replaceChildren();
  $('text').focus();
});

read();
setInterval(() => document.hidden || read(), 2000);
