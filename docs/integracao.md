# Usar o Nexa dentro da sua plataforma

O Nexa funciona sem o painel. Ele conversa com o cliente e avisa a sua plataforma quando alguém precisa responder:

1. O cliente pede uma pessoa. O Nexa pergunta o que ele precisa, gera um protocolo e envia o evento `handoff.started`.
2. Sua equipe responde na sua plataforma, que repassa o texto para a API do Nexa. Até essa primeira resposta, o Nexa continua ajudando o cliente. Depois dela, fica em silêncio.
3. As próximas mensagens do cliente chegam como `message.received`.
4. Quando a equipe terminar, sua plataforma devolve a conversa ao assistente.

## Ligar

No `.env`:

```env
INTEGRATION_WEBHOOK_URL=https://sua-plataforma.com/nexa
INTEGRATION_SECRET=um-texto-aleatorio-com-16-caracteres-ou-mais
ADMIN_TOKEN=outro-texto-aleatorio-com-16-caracteres-ou-mais
```

Se nem a sua plataforma nem o painel (`PANEL_ENABLED=true`) estiverem ligados, o Nexa não inicia com o WhatsApp ativo. Assim, nenhum cliente fica esperando uma pessoa que nunca vai receber o pedido.

## Eventos que o Nexa envia

Cada evento é um `POST` com este formato:

```json
{
  "id": 12,
  "type": "message.received",
  "created_at": "2027-03-01T12:00:00+00:00",
  "data": {
    "contact": {"id": 3, "name": "Ana", "address": "5511999999999", "channel": "whatsapp"},
    "text": "Oi, tem alguém aí?",
    "bot_replied": true
  }
}
```

| Tipo | Quando | Além de `contact` |
| --- | --- | --- |
| `handoff.started` | O cliente pediu uma pessoa e contou o motivo | `ticket`, com o protocolo e a descrição, e `history`, com as últimas 20 mensagens |
| `message.received` | O cliente escreveu enquanto espera ou fala com a equipe | `text` e `bot_replied`, que diz se o Nexa já respondeu |
| `handoff.ended` | O cliente saiu da conversa com a equipe ou pediu para parar | `stopped` |
| `message.failed` | O WhatsApp não entregou uma resposta da equipe | `message_id`, `text` |
| `ticket.updated` | O cliente acrescentou detalhes ao protocolo | `ticket` |
| `appointment.booked`, `appointment.canceled` | O cliente marcou ou cancelou. Remarcar envia os dois | `appointment` |
| `contact.deleted` | O cliente apagou os dados. Apague também na sua plataforma | |

Os eventos contam o que o cliente fez. O que a sua plataforma faz pela API não volta como evento.

Responda com qualquer status 2xx em até 10 segundos. Se a sua plataforma estiver fora do ar, o Nexa tenta de novo por 24 horas, na mesma ordem. Um evento pode chegar mais de uma vez: use o `id` para ignorar repetidos.

### Conferir a assinatura

Recuse eventos sem assinatura válida ou com mais de 5 minutos:

```python
import hashlib, hmac, time


def is_from_nexa(secret: str, headers, raw_body: bytes) -> bool:
    timestamp = headers["X-Nexa-Timestamp"]
    signed = timestamp.encode() + b"." + raw_body
    expected = "sha256=" + hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    recent = abs(time.time() - int(timestamp)) < 300
    return recent and hmac.compare_digest(expected, headers["X-Nexa-Signature"])
```

## O que a sua plataforma pode pedir

Todas as chamadas usam o cabeçalho `Authorization: Bearer ADMIN_TOKEN`. Faça-as sempre do servidor, nunca do navegador.

| Chamada | O que faz |
| --- | --- |
| `POST /api/contacts/{id}/messages` com `{"text": "..."}` | Responde ao cliente. Também coloca a conversa com a equipe, se ainda não estava |
| `POST /api/contacts/{id}/return-to-bot` com `{}` | Devolve a conversa ao assistente |
| `GET /api/contacts/{id}` | Conversa com as últimas 200 mensagens |
| `GET /api/overview` | Conversas, chamados e agenda |
| `POST /api/tickets/{id}` com `{"status": "closed"}` | Encerra ou reabre (`open`) um chamado, que é o pedido com protocolo |
| `POST /api/appointments/{id}/cancel` com `{}` | Cancela um horário. O cliente não é avisado automaticamente |

Erros ao responder um cliente, no campo `detail`:

- `window_closed` (409): passaram 24 horas da última mensagem do cliente, e o WhatsApp não permite mais responder.
- `stopped` (409): o cliente pediu para não receber mensagens.
- `send_failed` (502): o WhatsApp recusou a mensagem.
