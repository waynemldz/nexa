"""What customers actually type, and what the assistant should understand without AI."""

PHRASES = {
    "menu": """oi|oii|oiii|oie|olá|ola tudo bem|opa|eae|e aí|eai blz|bom diaa|boa tarde!|boa noite, tudo bem?|oi bom dia|fala|
        salve|hello|hi there|hey|menu|voltar|inicio|começar|opções|quais as opções|o que você faz?|como funciona?|
        me mostra o menu|quero ver as opções|alô|tem alguém aí?|você é um robô?|quem é você?|é uma pessoa ou robô?""",
    "prices": """preço|preços|preco|presos dos planos|qual o preço?|quais os preços|quanto custa|quanto custa?|quanto é|qnto custa|
        quanto q é|quanto fica|quanto vcs cobram|quanto vocês cobram?|qual valor|valores|valor pfv|me passa os valores|
        me manda a tabela de preços|tabela de preço|planos|quais planos vcs tem|quero saber os planos|serviços|
        quais serviços vocês oferecem?|serviços e preços|servicos e precos|servisos|quero ver os preços|orçamento|
        queria um orçamento|qual o investimento?|é caro?|vcs fazem o que?|o que vocês vendem?|how much|price list|what do you offer""",
    "support": """suporte|suport|suporte tecnico|pedir suporte|preciso de suporte|ajuda|me ajuda|preciso de ajuda|
        me ajuda por favor|quero ajuda|tô com um problema|to com problema|estou com um problema|tive um problema|deu erro|
        ta dando erro|não funciona|nao ta funcionando|não está funcionando|parou de funcionar|quero reclamar|reclamação|
        abrir chamado|abrir um chamado|quero abrir um ticket|meu sistema caiu|tá travando|não consigo acessar|
        não consigo entrar na minha conta|i need help|it's not working""",
    "schedule": """agendar|agenda|quero agendar|queria agendar|agendar horario|agendar horário|marcar|marcar horário|
        quero marcar um horário|queria marcar uma reunião|marcar reuniao|agendamento|ajendar|agendar uma visita|
        quero marcar uma consulta|tem horário?|tem horario disponivel?|tem vaga hoje?|tem vaga amanhã|qual horário vc tem|
        quais horários vocês têm?|gostaria de agendar|dá pra marcar?|pode marcar pra mim?|quero reservar um horário|
        reservar|quando vocês podem me atender?|book|i want to book|make an appointment|schedule a meeting""",
    "human": """atendente|atendende|falar com atendente|falar com um atendente|quero falar com atendente|humano|
        quero falar com um humano|falar com humano|quero falar com alguém|falar com alguem|tem alguém pra me atender?|
        falar com uma pessoa|pessoa|quero uma pessoa|falar com o dono|quero falar com o gerente|falar com vendedor|
        falar com um consultor|falar com a equipe|me passa pra alguém|não quero falar com robô|
        chama alguém|quero contratar|como faço pra contratar?|me liga|talk to someone|speak to a person|agent""",
    "hours": """horário de funcionamento|horario de atendimento|que horas abre?|que horas vcs abrem|que horas fecha|
        até que horas vocês atendem?|vocês abrem sábado?|abre domingo?|ta aberto?|estão abertos?|vcs tão abertos agora|
        funciona feriado?|que dias vocês atendem?|qual o horário de vocês?|opening hours|are you open today?""",
    "my_bookings": """meus agendamentos|meu agendamento|ver meus agendamentos|cancelar agendamento|cancelar meu horário|
        quero cancelar meu agendamento|desmarcar|preciso desmarcar|remarcar|quero remarcar|quero mudar meu horário|
        mudar o horário|trocar o horário|que horas é meu horário?|não vou poder ir|não vou conseguir ir|
        cancel my booking|reschedule""",
    "thanks": """obrigado|obrigada|obg|obgd|brigado|brigada|valeu|vlw|muito obrigado|muito obrigada mesmo|obrigado!|
        ok obrigado|ok|okk|blz|beleza|show|perfeito|entendi|entendi obrigado|certo|ótimo|top|thanks|thank you so much""",
    "bye": "não|nao|n|tchau|não obrigado|só isso|era só isso|por enquanto é só|até mais|até logo|no thanks|bye",
    "cancel_flow": "cancelar|cancela|deixa pra lá|deixa|esquece|sair|desisto|never mind",
    None: """vocês fazem integração com o sistema que eu já uso na loja?|qual a capital da França?|meu primo indicou vocês|
        vocês emitem nota fiscal?|onde fica a empresa?|aceita pix?|asdfgh|vocês atendem empresas de outro estado?|
        sou de Recife|qual o nome do responsável técnico pela obra?|tem garantia?""",
}
CASES = [
    (" ".join(phrase.split()), intent)
    for intent, phrases in PHRASES.items()
    for phrase in phrases.split("|")
    if phrase.strip()
]
