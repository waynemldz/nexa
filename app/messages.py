"""Every sentence the assistant says, in each supported language."""

from datetime import date, datetime, time

TEXTS = {
    "pt": {
        "welcome": "👋 Olá{name}! Aqui é *{assistant}*, assistente virtual da {company}.\n\nComo posso ajudar?",
        "menu": "Como posso ajudar?",
        "opt_prices": "Serviços e preços",
        "opt_support": "Abrir chamado",
        "opt_schedule": "Agendar horário",
        "opt_human": "Falar com atendente",
        "opt_menu": "Menu",
        "opt_my_bookings": "Meus agendamentos",
        # The menu explains each option, because a ticket and a conversation are easy to confuse.
        "about_prices": "O que fazemos e quanto custa",
        "about_support": "Relatar um problema e receber um protocolo",
        "about_schedule": "Marcar um dia e uma hora",
        "about_my_bookings": "Ver, remarcar ou cancelar",
        "about_human": "Conversar por aqui com alguém da equipe",
        "opt_all_times": "Todos de {weekday}",
        "opt_confirm": "Confirmar",
        "opt_other_time": "Outro horário",
        "opt_other_day": "Outro dia",
        "opt_more": "Mais horários",
        "opt_add_details": "Adicionar detalhes",
        "opt_delete": "Apagar tudo",
        "opt_keep": "Manter",
        "list_button": "Ver opções",
        "prices": "💎 *Serviços e preços*",
        "services": "*O que fazemos*",
        "plans": "*Planos*",
        "no_prices": "Nossos valores são sob consulta. Quer falar com alguém da equipe?",
        "prices_end": "Ficou com alguma dúvida? É só perguntar.",
        "hours": "🕐 *Horário de atendimento*",
        "closed": "fechado",
        "support_ask": "Certo, vou abrir um chamado para a equipe resolver. Descreva o que está acontecendo em uma mensagem, com o máximo de detalhes que puder.",
        "support_short": "Pode contar um pouco mais? Assim a equipe já chega sabendo o que aconteceu.",
        "ticket_created": "✅ Solicitação registrada.\n\n*Protocolo #{id}*\n_{description}_\n\nNossa equipe já foi avisada.",
        "details_ask": "Pode escrever. Vou incluir no protocolo #{id}.",
        "details_added": "Pronto, incluí essa informação no protocolo #{id}.",
        "schedule_off": "No momento não fazemos agendamentos por aqui. Quer falar com alguém da equipe?",
        "schedule_full": "Não encontrei horários livres nos próximos dias. Quer falar com alguém da equipe?",
        "schedule_day": "📅 Qual dia fica melhor? Escolha abaixo ou escreva, por exemplo: _sexta às 14h_.",
        "schedule_not_understood": "Não entendi a data. Escolha uma opção ou escreva, por exemplo: _15/07 às 14h_.",
        "schedule_day_full": "Não há horário livre em {day}. Veja os próximos dias disponíveis:",
        "schedule_day_period": "📅 Certo, *{period}*. Qual dia fica melhor?",
        "schedule_time": "Horários livres em *{day}*:",
        "schedule_taken": "Esse horário não está disponível. Estes estão livres em *{day}*:",
        "schedule_period_full": "Não há horário livre em {period_day}. Estes são todos os horários livres do dia:",
        "schedule_period_none": "Não encontrei horário livre nesse período. Veja os dias disponíveis:",
        "schedule_time_not_understood": "Não entendi o horário. Em *{day}* estão livres:",
        "schedule_confirm_help": "Toque em uma opção ou escreva *sim*, outro dia, outro horário ou *voltar*.",
        "schedule_name": "Em nome de quem fica o agendamento?",
        "schedule_confirm": "Posso confirmar?\n\n📅 *{when}*\n👤 {name}",
        "schedule_booked": "✅ Agendado!\n\n📅 *{when}*\n👤 {name}\n\nPara mudar ou cancelar, escreva *meus agendamentos*.",
        "bookings_none": "Você não tem agendamentos futuros.",
        "bookings": "Seus próximos agendamentos. Escolha um para mudar ou cancelar:",
        "booking_actions": "Agendamento de *{when}*. O que você quer fazer?",
        "opt_reschedule": "Remarcar",
        "opt_cancel_booking": "Cancelar horário",
        "booking_canceled": "Agendamento de *{when}* cancelado.",
        "human_open": "Certo! Já avisei a equipe e alguém vai responder por aqui. Se quiser voltar ao assistente, escreva *menu*.",
        "human_closed": "Certo! Já avisei a equipe. Estamos fora do horário de atendimento{opens}. Pode deixar sua mensagem aqui. "
        "Se quiser voltar ao assistente, escreva *menu*.",
        "human_opens": " e voltamos {when}",
        "human_timeout": "Desculpe a demora da equipe. Sua conversa continua registrada. Posso ajudar enquanto isso?",
        "human_ended": "O atendimento com a equipe foi encerrado e o assistente virtual voltou. Posso ajudar em algo mais?",
        "thanks": "Por nada! 😊 Posso ajudar em algo mais?",
        "bye": "Tudo certo! Quando precisar, é só mandar uma mensagem. 😊",
        "canceled": "Tudo bem, deixei para lá. Posso ajudar em algo mais?",
        "unknown": "Não tenho essa informação com segurança. Posso chamar alguém da equipe ou ajudar com uma destas opções:",
        "not_understood": "Não entendi bem. 😅 Escolha uma opção ou escreva de outro jeito:",
        "guess": "Você quis dizer *{option}*?",
        "opt_hours": "Horário da empresa",
        "error": "Tive um problema para responder agora. Tente de novo em instantes ou fale com a equipe.",
        "media": "Por enquanto eu só entendo mensagens de texto. Pode escrever ou, se preferir, falar com a equipe.",
        "stopped": "Pronto, não vou mais responder automaticamente. Para voltar, escreva *menu*.",
        "delete_ask": "Isso apaga suas mensagens, protocolos e agendamentos, inclusive os futuros. Não dá para desfazer. Confirma?",
        "deleted": "Seus dados foram apagados. Se escrever de novo, começaremos do zero.",
        "slow_down": "Recebi muitas mensagens em sequência. Aguarde um minuto, por favor.",
        "at": "às",
    },
    "en": {
        "welcome": "👋 Hi{name}! I'm *{assistant}*, the virtual assistant at {company}.\n\nHow can I help?",
        "menu": "How can I help?",
        "opt_prices": "Services and prices",
        "opt_support": "Open a ticket",
        "opt_schedule": "Book a time",
        "opt_human": "Talk to a person",
        "opt_menu": "Menu",
        "opt_my_bookings": "My bookings",
        "about_prices": "What we do and how much it costs",
        "about_support": "Report a problem and get a ticket number",
        "about_schedule": "Pick a day and a time",
        "about_my_bookings": "See, change or cancel",
        "about_human": "Chat here with someone on the team",
        "opt_all_times": "All of {weekday}",
        "opt_confirm": "Confirm",
        "opt_other_time": "Another time",
        "opt_other_day": "Another day",
        "opt_more": "More times",
        "opt_add_details": "Add details",
        "opt_delete": "Delete everything",
        "opt_keep": "Keep it",
        "list_button": "See options",
        "prices": "💎 *Services and prices*",
        "services": "*What we do*",
        "plans": "*Plans*",
        "no_prices": "Our prices are on request. Would you like to talk to someone on the team?",
        "prices_end": "Any questions? Just ask.",
        "hours": "🕐 *Opening hours*",
        "closed": "closed",
        "support_ask": "Sure, I will open a ticket for the team to solve. Describe what is happening in one message, with as much detail as you can.",
        "support_short": "Could you tell me a little more? That way the team already knows what happened.",
        "ticket_created": "✅ Request registered.\n\n*Ticket #{id}*\n_{description}_\n\nThe team has been notified.",
        "details_ask": "Go ahead. I will add it to ticket #{id}.",
        "details_added": "Done, I added that to ticket #{id}.",
        "schedule_off": "We don't take bookings here at the moment. Would you like to talk to someone on the team?",
        "schedule_full": "I found no free times in the coming days. Would you like to talk to someone on the team?",
        "schedule_day": "📅 Which day works best? Pick one below or write it, for example: _Friday at 2pm_.",
        "schedule_not_understood": "I didn't get the date. Pick an option or write it, for example: _July 15 at 2pm_.",
        "schedule_day_full": "There is no free time on {day}. These are the next available days:",
        "schedule_day_period": "📅 OK, *{period}*. Which day works best?",
        "schedule_time": "Free times on *{day}*:",
        "schedule_taken": "That time is not available. These are free on *{day}*:",
        "schedule_period_full": "There is no free time on {period_day}. These are all the free times that day:",
        "schedule_period_none": "I found no free time in that part of the day. These are the available days:",
        "schedule_time_not_understood": "I didn't get the time. Free on *{day}*:",
        "schedule_confirm_help": "Tap an option or write *yes*, another day, another time or *back*.",
        "schedule_name": "What name should the booking be under?",
        "schedule_confirm": "Shall I confirm?\n\n📅 *{when}*\n👤 {name}",
        "schedule_booked": "✅ Booked!\n\n📅 *{when}*\n👤 {name}\n\nTo change or cancel, write *my bookings*.",
        "bookings_none": "You have no upcoming bookings.",
        "bookings": "Your upcoming bookings. Pick one to change or cancel:",
        "booking_actions": "Booking for *{when}*. What would you like to do?",
        "opt_reschedule": "Reschedule",
        "opt_cancel_booking": "Cancel booking",
        "booking_canceled": "Booking for *{when}* canceled.",
        "human_open": "Sure! I notified the team and someone will reply here. To return to the assistant, write *menu*.",
        "human_closed": "Sure! I notified the team. We are closed right now{opens}. You can leave your message here. "
        "To return to the assistant, write *menu*.",
        "human_opens": " and will be back {when}",
        "human_timeout": "Sorry the team is taking a while. Your conversation is still on record. Can I help in the meantime?",
        "human_ended": "The conversation with the team has ended and the virtual assistant is back. Anything else I can help with?",
        "thanks": "You're welcome! 😊 Anything else I can help with?",
        "bye": "All good! Just send a message whenever you need. 😊",
        "canceled": "No problem, never mind that. Anything else I can help with?",
        "unknown": "I don't have that information for certain. I can call someone on the team or help with one of these:",
        "not_understood": "I didn't quite get that. 😅 Pick an option or say it another way:",
        "guess": "Did you mean *{option}*?",
        "opt_hours": "Opening hours",
        "error": "I had a problem replying just now. Please try again shortly or talk to the team.",
        "media": "I only understand text messages for now. You can write it or, if you prefer, talk to the team.",
        "stopped": "Done, I won't reply automatically anymore. To come back, write *menu*.",
        "delete_ask": "This deletes your messages, tickets and bookings, including upcoming ones. It can't be undone. Confirm?",
        "deleted": "Your data has been deleted. If you write again, we start from scratch.",
        "slow_down": "I received many messages in a row. Please wait a minute.",
        "at": "at",
    },
}

WEEKDAYS = {
    "pt": ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


def say(language: str, key: str, **values) -> str:
    return TEXTS[language][key].format(**values)


def format_day(language: str, day: date) -> str:
    number = f"{day:%d/%m}" if language == "pt" else f"{day:%b} {day.day}"
    return f"{WEEKDAYS[language][day.weekday()]}, {number}"


PERIOD_NAMES = {
    (time(0), time(12)): ("de manhã", "in the morning", "morning"),
    (time(12), time(18)): ("à tarde", "in the afternoon", "afternoon"),
    (time(16), time(18)): ("no fim da tarde", "in the late afternoon", "late afternoon"),
    (time(18), time.max): ("à noite", "in the evening", "evening"),
}


def format_period(language: str, window: tuple[time, time]) -> str:
    """ "à tarde", "a partir das 15:00", "entre 14:00 e 16:00"."""
    start, end = window
    if window in PERIOD_NAMES:
        return PERIOD_NAMES[window][0 if language == "pt" else 1]
    if end == time.max:
        return f"a partir das {start:%H:%M}" if language == "pt" else f"from {start:%H:%M}"
    if start == time.min:
        return f"antes das {end:%H:%M}" if language == "pt" else f"before {end:%H:%M}"
    if language == "pt":
        return f"entre {start:%H:%M} e {end:%H:%M}"
    return f"between {start:%H:%M} and {end:%H:%M}"


def format_day_period(language: str, day: date, window: tuple[time, time] | None) -> str:
    """ "segunda à tarde, 28/12" or "Monday afternoon, Dec 28"."""
    if window is None:
        return format_day(language, day)
    weekday, number = format_day(language, day).split(", ")
    period = PERIOD_NAMES[window][2] if language == "en" and window in PERIOD_NAMES else format_period(language, window)
    return f"{weekday} {period}, {number}"


def format_when(language: str, moment: datetime) -> str:
    return f"{format_day(language, moment.date())} {say(language, 'at')} {moment:%H:%M}"
