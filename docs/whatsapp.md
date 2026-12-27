# Ligar o Nexa ao WhatsApp

## API oficial da Meta (recomendada)

1. Em [developers.facebook.com/apps](https://developers.facebook.com/apps), crie um aplicativo e adicione o WhatsApp. A Meta oferece um número de teste.
2. Preencha no `.env`:

   | Variável | Onde encontrar |
   | --- | --- |
   | `WHATSAPP_PHONE_NUMBER_ID` | Configuração da API do WhatsApp. É o ID do número, não o telefone. |
   | `WHATSAPP_ACCESS_TOKEN` | Mesma página. O token temporário serve para o teste; em produção, use o de um usuário do sistema. |
   | `WHATSAPP_APP_SECRET` | Configurações básicas do aplicativo, em Chave Secreta. |
   | `WHATSAPP_VERIFY_TOKEN` | Você inventa. Use um texto longo e aleatório. |

   Defina também quem recebe os clientes que pedem uma pessoa: `PANEL_ENABLED=true` ou a [sua plataforma](integracao.md). Sem isso, o Nexa não inicia.

3. O Nexa precisa de um endereço HTTPS público. Para testar no seu computador, use um túnel, por exemplo `cloudflared tunnel --url http://localhost:8000`.
4. Reinicie o Nexa. No webhook do WhatsApp, informe `https://SEU-ENDERECO/webhook` e o mesmo `WHATSAPP_VERIFY_TOKEN`. Depois, assine o campo `messages`.
5. Assine também a conta do WhatsApp, senão as mensagens podem não chegar mesmo com o webhook verificado. Troque `WABA_ID` pelo ID da conta do WhatsApp Business, que aparece perto do ID do número, e rode na pasta do Nexa, com o ambiente Python ativado:

   ```bash
   python -c "import httpx; from app.settings import get_settings; s = get_settings(); print(httpx.post(f'https://graph.facebook.com/{s.graph_api_version}/WABA_ID/subscribed_apps', headers={'Authorization': 'Bearer ' + s.whatsapp_access_token.get_secret_value()}).text)"
   ```

   A resposta certa é `{"success":true}`.
6. Com o número de teste, cadastre o seu telefone como destinatário e mande "oi".

Se a resposta não chega ao celular, procure o código no registro do Nexa. A Meta pode aceitar a mensagem e recusar a entrega logo depois:

- **131030:** o telefone não está na lista de destinatários do número de teste.
- **131031:** a Meta restringiu ou bloqueou a conta do WhatsApp. Isso pode acontecer com uma conta nova, inclusive a de teste, até a empresa ser verificada. O motivo aparece no Gerenciador do WhatsApp, e só o dono da conta pode resolver.

Regras da Meta que o Nexa segue:

- Só é possível responder livremente até 24 horas depois da última mensagem do cliente. O painel avisa quando o prazo acabou.
- O aviso em `NOTIFY_WHATSAPP` segue a mesma regra: esse número precisa ter escrito para a empresa nas últimas 24 horas. Para um aviso garantido, use `NOTIFY_WEBHOOK_URL`, que envia `{"text": "..."}` para Slack, n8n, Make e similares.

## Conector por QR code (só para testes)

O conector usa o `whatsapp-web.js`, que não é oficial. **O WhatsApp não permite esse tipo de cliente e pode bloquear o número. Use um número reserva.** Algumas dependências dele também têm alertas de segurança ainda sem correção, então não o deixe em um servidor.

1. Preencha `CONNECTOR_TOKEN` no `.env` com 16 caracteres ou mais, escolha quem responde como acima e reinicie o Nexa.
2. Com Node.js 20.12 ou mais novo:

   ```bash
   cd connector
   npm install
   npm start
   ```

3. Leia o QR code com o número reserva e mande "oi" de outro telefone. Nesse modo as opções aparecem numeradas.
