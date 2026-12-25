import { element, formatted } from './common.js';

const TEXT = {
  pt: {
    token: 'Senha do painel', tokenHelp: 'É o ADMIN_TOKEN do arquivo .env ou, se ele estiver vazio, a senha em data/admin_token.txt.',
    enter: 'Entrar', wrong: 'Senha incorreta.', many: 'Muitas tentativas. Espere um minuto.', logout: 'Sair',
    conversations: 'Conversas', tickets: 'Chamados', appointments: 'Agenda', pick: 'Escolha uma conversa.', back: 'Voltar',
    finish: 'Devolver ao assistente', send: 'Enviar', replyLabel: 'Resposta ao cliente',
    waiting: 'Aguardando a equipe', human: 'Com a equipe', stopped: 'Pediu para parar', noName: 'Sem nome',
    noContacts: 'Nenhuma conversa ainda.', noTickets: 'Nenhum chamado.', noAppointments: 'Nenhum horário marcado.',
    close: 'Encerrar', reopen: 'Reabrir', open: 'Abrir conversa', cancel: 'Cancelar horário', sureCancel: 'Confirmar cancelamento',
    copyCalendar: 'Copiar link da agenda', copied: 'Link copiado', calendarHelp: 'Assine no Google Agenda ou Outlook. Quem tiver o link vê os nomes e horários.',
    customer: 'Cliente', bot: 'Assistente', agent: 'Equipe', failed: 'não entregue', offline: 'Sem conexão com o Nexa. Tentando de novo.',
    window_closed: 'O WhatsApp só permite responder até 24 horas depois da última mensagem do cliente.',
    send_failed: 'O WhatsApp não aceitou a mensagem.', stopped_error: 'O cliente pediu para não receber mensagens.', failedAction: 'Não foi possível concluir.',
  },
  en: {
    token: 'Panel password', tokenHelp: 'It is ADMIN_TOKEN in the .env file or, if that is empty, the password in data/admin_token.txt.',
    enter: 'Sign in', wrong: 'Wrong password.', many: 'Too many attempts. Wait a minute.', logout: 'Sign out',
    conversations: 'Conversations', tickets: 'Tickets', appointments: 'Bookings', pick: 'Pick a conversation.', back: 'Back',
    finish: 'Return to assistant', send: 'Send', replyLabel: 'Reply to the customer',
    waiting: 'Waiting for the team', human: 'With the team', stopped: 'Asked to stop', noName: 'No name',
    noContacts: 'No conversations yet.', noTickets: 'No tickets.', noAppointments: 'Nothing booked.',
    close: 'Close', reopen: 'Reopen', open: 'Open conversation', cancel: 'Cancel booking', sureCancel: 'Confirm cancellation',
    copyCalendar: 'Copy calendar link', copied: 'Link copied', calendarHelp: 'Subscribe in Google Calendar or Outlook. Anyone with the link sees names and times.',
    customer: 'Customer', bot: 'Assistant', agent: 'Team', failed: 'not delivered', offline: 'No connection to Nexa. Trying again.',
    window_closed: 'WhatsApp only allows replies within 24 hours of the customer\'s last message.',
    send_failed: 'WhatsApp did not accept the message.', stopped_error: 'The customer asked not to receive messages.', failedAction: 'That did not work.',
  },
};
const $ = (id) => document.getElementById(id);
const TABS = ['conversations', 'tickets', 'appointments'];
let text;
let token = sessionStorage.getItem('nexa-token') || '';
let data = null;
let selected = null;
let shown = '';
let armedCancel = null;

function setLanguage(language) {
  text = TEXT[language];
  document.documentElement.lang = language;
  for (const node of document.querySelectorAll('[data-text]')) node.textContent = text[node.dataset.text];
  $('reply-text').setAttribute('aria-label', text.replyLabel);
}

async function api(path, body) {
  const response = await fetch(`/api/${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.ok) return response.json();
  const detail = (await response.json().catch(() => ({}))).detail;
  throw Object.assign(new Error(String(detail)), { status: response.status });
}

function notice(message) {
  $('notice').textContent = message || '';
  $('notice').hidden = !message;
}

function logout(message) {
  sessionStorage.removeItem('nexa-token');
  token = '';
  data = null;
  $('app').hidden = true;
  $('login').hidden = false;
  $('login-error').textContent = message || '';
  $('login-error').hidden = !message;
}

const time = (value) => new Date(value).toLocaleString(document.documentElement.lang, {
  timeZone: data.timezone, weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
});

function button(label, action) {
  const node = element('button', { type: 'button', textContent: label });
  node.addEventListener('click', action);
  return node;
}

function renderContacts() {
  const items = data.contacts.map((contact) => {
    const status = contact.waiting ? 'waiting' : ['human', 'stopped'].includes(contact.state) ? contact.state : null;
    const node = button('', () => openContact(contact.id));
    node.setAttribute('aria-current', String(contact.id === selected));
    node.append(
      element('strong', { textContent: contact.name || contact.address || text.noName }),
      element('span', { className: 'preview', textContent: contact.preview }),
    );
    if (status) node.append(element('span', { className: `tag ${status}`, textContent: text[status] }));
    return element('li', {}, node);
  });
  $('contacts').replaceChildren(...(items.length ? items : [element('li', { className: 'empty muted', textContent: text.noContacts })]));
}

function renderTickets() {
  const items = data.tickets.map((ticket) => element('li', { className: ticket.status },
    element('strong', { textContent: `#${ticket.id} ${ticket.name || text.noName}` }),
    element('span', { className: 'muted', textContent: ` · ${time(ticket.at)}` }),
    element('p', { textContent: ticket.description }),
    element('div', { className: 'actions' },
      button(text.open, () => openContact(ticket.contact_id)),
      button(ticket.status === 'open' ? text.close : text.reopen, () => act(`tickets/${ticket.id}`, { status: ticket.status === 'open' ? 'closed' : 'open' })),
    )));
  $('ticket-list').replaceChildren(...(items.length ? items : [element('li', { className: 'muted', textContent: text.noTickets })]));
}

function renderAppointments() {
  const items = data.appointments.map((item) => element('li', {},
    element('strong', { textContent: time(item.at) }),
    element('p', { textContent: item.name }),
    element('div', { className: 'actions' },
      button(text.open, () => openContact(item.contact_id)),
      // Two clicks, because canceling cannot be undone.
      button(armedCancel === item.id ? text.sureCancel : text.cancel, () => {
        if (armedCancel === item.id) {
          armedCancel = null;
          act(`appointments/${item.id}/cancel`, {});
        } else {
          armedCancel = item.id;
          renderAppointments();
        }
      }),
    )));
  $('appointment-list').replaceChildren(...(items.length ? items : [element('li', { className: 'muted', textContent: text.noAppointments })]));
}

function render() {
  $('company').textContent = data.company;
  const counts = {
    conversations: data.contacts.filter((contact) => contact.waiting).length,
    tickets: data.tickets.filter((ticket) => ticket.status === 'open').length,
    appointments: data.appointments.length,
  };
  for (const tab of document.querySelectorAll('[data-tab]')) {
    const name = tab.dataset.tab;
    tab.textContent = text[name] + (counts[name] ? ` (${counts[name]})` : '');
  }
  document.title = (counts.conversations ? `(${counts.conversations}) ` : '') + data.company;
  renderContacts();
  renderTickets();
  renderAppointments();
}

async function renderChat() {
  const id = selected;
  const contact = await api(`contacts/${id}`);
  if (id !== selected) return;
  $('empty').hidden = true;
  $('chat').hidden = false;
  $('chat-name').textContent = contact.name ? `${contact.name} ${contact.address}`.trim() : contact.address || text.noName;
  $('finish').hidden = contact.state !== 'human';
  const signature = JSON.stringify(contact.messages);
  if (signature === shown) return;
  shown = signature;
  $('messages').replaceChildren(...contact.messages.map((message) => {
    const footer = element('footer', { textContent: `${text[message.author]} · ${time(message.at)}` });
    if (message.status === 'failed') footer.append(' · ', element('span', { className: 'failed', textContent: text.failed }));
    return element('article', { className: `message ${message.author === 'customer' ? '' : 'right'}` }, formatted(message.text), footer);
  }));
  $('messages').scrollTop = $('messages').scrollHeight;
}

let busy = false;
async function refresh() {
  if (!token || busy) return;
  busy = true;
  try {
    const next = await api('overview');
    const changed = JSON.stringify(next) !== JSON.stringify(data);
    data = next;
    setLanguage(data.language);
    $('login').hidden = true;
    $('app').hidden = false;
    if (changed) render();
    if (selected) await renderChat();
    if ($('notice').textContent === text.offline) notice('');
  } catch (error) {
    if (error.status === 401) logout(text.wrong);
    else if (error.status === 429) logout(text.many);
    else notice(text.offline);
  } finally {
    busy = false;
  }
}

async function act(path, body) {
  try {
    await api(path, body);
    notice('');
    return true;
  } catch (error) {
    notice(text[error.message === 'stopped' ? 'stopped_error' : error.message] || text.failedAction);
    return false;
  } finally {
    await refresh();
  }
}

function openTab(name) {
  for (const id of TABS) $(id).hidden = id !== name;
  for (const tab of document.querySelectorAll('[data-tab]')) {
    if (tab.dataset.tab === name) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
}

async function openContact(id) {
  if (selected !== id) $('reply-text').value = '';
  selected = id;
  shown = '';
  openTab('conversations');
  $('conversations').classList.add('open');
  renderContacts();
  try {
    await renderChat();
    $('reply-text').focus();
  } catch {
    notice(text.failedAction);
  }
}

$('login').addEventListener('submit', async (event) => {
  event.preventDefault();
  token = $('token').value.trim();
  await refresh();
  if (data) {
    sessionStorage.setItem('nexa-token', token);
    $('token').value = '';
  }
});
$('logout').addEventListener('click', () => logout());
$('back').addEventListener('click', () => {
  selected = null;
  $('conversations').classList.remove('open');
  $('chat').hidden = true;
  $('empty').hidden = false;
  renderContacts();
});
$('finish').addEventListener('click', () => act(`contacts/${selected}/return-to-bot`, {}));
$('reply').addEventListener('submit', async (event) => {
  event.preventDefault();
  const content = $('reply-text').value.trim();
  if (!content || $('reply-send').disabled) return;
  $('reply-send').disabled = true;
  if (await act(`contacts/${selected}/messages`, { text: content })) $('reply-text').value = '';
  $('reply-send').disabled = false;
});
$('reply-text').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $('reply').requestSubmit();
  }
});
$('copy-calendar').addEventListener('click', async () => {
  await navigator.clipboard.writeText(location.origin + data.calendar_path);
  $('copy-calendar').textContent = text.copied;
});
for (const tab of document.querySelectorAll('[data-tab]')) tab.addEventListener('click', () => openTab(tab.dataset.tab));

setLanguage(navigator.language.startsWith('pt') ? 'pt' : 'en');
openTab('conversations');
if (token) refresh();
else $('login').hidden = false;
setInterval(() => document.hidden || refresh(), 3000);
