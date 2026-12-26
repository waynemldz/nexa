# Nexa

Assistente de WhatsApp para pequenas empresas: mostra preços, abre chamados, marca horários de verdade e passa a conversa para uma pessoa quando precisa.

*WhatsApp assistant for small businesses, in Portuguese and English: prices, support tickets, real booking and human handoff. [English quick start](#english).*

## Testar em 2 minutos

Não precisa de WhatsApp, conta ou chave de IA.

**Com Docker**

```bash
docker compose up --build
```

A senha do painel aparece com `docker compose exec nexa cat data/admin_token.txt`.

**Com Python 3.11 ou mais novo**

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux e macOS
pip install -r requirements.txt
python run.py
```

A senha do painel fica em `data/admin_token.txt`.

Depois, abra:

- **Simulador:** <http://localhost:8000>, para conversar como se fosse um cliente.
- **Painel da equipe (opcional):** <http://localhost:8000/panel>, para responder clientes e ver chamados e agenda.

## O que ele faz

- **Preços e horários** tirados de um único arquivo, `config/business.yaml`.
- **Chamados** com protocolo e a descrição escrita pelo cliente.
- **Agenda real:** calcula os horários livres, entende "sexta às 14h", impede dois clientes no mesmo horário, remarca e cancela. A agenda pode ser assinada no Google Agenda ou Outlook.
- **Atendimento humano:** o assistente fica em silêncio enquanto a equipe responde, na sua própria plataforma ou no painel que já vem pronto, e volta a ajudar se ninguém responder.
- **Entende o jeito de digitar:** erros comuns, abreviações como "qnto custa" e opções escritas em vez de tocadas, mesmo sem IA. Na dúvida, pergunta "você quis dizer...?".
- **IA opcional:** responde perguntas abertas só com as informações da empresa. Se a resposta trouxer preço, desconto, link ou telefone que a empresa não informou, ela é bloqueada e o cliente recebe a opção de falar com a equipe.
- **Privacidade:** o cliente pode escrever `parar` ou `apagar meus dados`, e conversas antigas são apagadas sozinhas.

## Configurar

1. Edite [`config/business.yaml`](config/business.yaml) com os dados da empresa.
2. Se quiser, coloque textos de apoio em `config/knowledge/`.
3. Copie `.env.example` para `.env` e preencha só o que for usar. Para ligar a IA com o Gemini:

   ```env
   AI_PROVIDER=gemini
   AI_API_KEY=sua_chave
   ```

4. Para usar no WhatsApp, siga [docs/whatsapp.md](docs/whatsapp.md).

5. Escolha onde a equipe responde: [na sua plataforma](docs/integracao.md), pela API, ou no painel, com `PANEL_ENABLED=true`. Fora do simulador, o painel vem desligado.

Reinicie o Nexa depois de cada mudança.

## Segurança

- O webhook só aceita mensagens assinadas pela Meta, e mensagens repetidas são ignoradas.
- O painel exige senha e limita tentativas. Senhas curtas impedem a inicialização.
- Há limite de mensagens por cliente e limite diário de uso da IA.
- A IA não tem ferramentas: ela não marca, não cancela e não acessa dados de outros clientes.
- Os registros do sistema não guardam telefones completos nem o texto das mensagens.

Em produção, use HTTPS e mantenha um único processo do Nexa. O banco padrão é SQLite; faça cópia da pasta `data`.

## Como o código está organizado

| Arquivo | Responsabilidade |
| --- | --- |
| `app/flow.py` | A conversa: menu, chamados, agenda e atendimento humano |
| `app/text.py` | Entende pedidos e datas sem IA |
| `app/booking.py` | Horários livres, reservas e calendário |
| `app/ai.py` | Respostas da IA e a checagem antes do envio |
| `app/service.py` | Liga canais, conversa e banco de dados |
| `app/integration.py` | Eventos para a plataforma do cliente |
| `app/channels/whatsapp.py` | API oficial do WhatsApp |
| `app/messages.py` | Todos os textos, em português e inglês |

Para rodar os testes: `pip install -r requirements-dev.txt` e `pytest -n auto`.

## English

Run `docker compose up --build`, or `pip install -r requirements.txt` and `python run.py`. Open <http://localhost:8000> to chat as a customer and <http://localhost:8000/panel> to answer as the team. The panel password is in `data/admin_token.txt`.

Set `language: en` and your own business details in `config/business.yaml`. The guides are in [docs/whatsapp.md](docs/whatsapp.md) and, to answer customers from your own platform instead of the optional panel, [docs/integracao.md](docs/integracao.md).

## Autor

Wayne Gabriel: [GitHub](https://github.com/waynemldz) · [LinkedIn](https://www.linkedin.com/in/gabrielmldz)
