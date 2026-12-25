"""Text normalisation, intent detection and date parsing. No AI and no network."""

import re
import unicodedata
from datetime import date, time, timedelta
from difflib import get_close_matches


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value.lower())
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    return " ".join(re.sub(r"[^\w\s:/]", " ", value.replace("'", "")).split())


EXACT = {
    "menu": "menu inicio voltar oi ola oie opa hi hello hey start iniciar|bom dia|boa tarde|boa noite|"
    "voltar ao menu|menu principal|main menu|good morning|good afternoon",
    "cancel_flow": "cancelar sair cancel exit|deixa pra la|never mind",
    "thanks": "ok okay certo entendi beleza blz valeu obrigado obrigada obg vlw thanks|ta bom|tudo bem|"
    "muito obrigado|muito obrigada|thank you|got it",
    "bye": "nao no tchau bye|so isso|nao obrigado|nao obrigada|no thanks|thats all",
    "stop": "parar pare stop descadastrar unsubscribe",
    "delete_data": "|apagar meus dados|excluir meus dados|deletar meus dados|delete my data|erase my data",
}
EXACT_LOOKUP = {
    phrase: intent for intent, value in EXACT.items() for phrase in value.split("|")[0].split() + value.split("|")[1:]
}

# Order matters: "cancelar agendamento" is not a new booking.
PATTERNS = (
    (
        "human",
        r"contratar|assinar|sign up|cancelar (o |meu |a |minha )?(plano|assinatura|contrato)|cancel my (plan|subscription)|"
        r"atendentes?|humano|pessoa real|pessoa de verdade|human|real person|(live |human )?agent|representative",
    ),
    (
        "my_bookings",
        r"(cancelar|desmarcar|remarcar|reagendar|mudar|alterar|ver|cancel|reschedule|change)( \w+)? "
        r"(agendamentos?|horario|reuniao|consulta|appointments?|bookings?|meeting)|"
        r"desmarcar|remarcar|reagendar|reschedule|meus? agendamentos?|my (appointments?|bookings?)",
    ),
    (
        "hours",
        r"horarios? (de|do) (atendimento|funcionamento)|que horas (voces )?(abrem?|fecham?)|"
        r"(voces )?(estao|esta) abertos?|(opening|business) hours|what time do you (open|close)|are you open|"
        r"(abrem?|atendem?|funcionam?|open)( (no|na|de|aos|on))? (hoje|amanha|segunda|terca|quarta|quinta|sexta|sabados?|"
        r"domingos?|feriados?|today|tomorrow|saturdays?|sundays?|weekends?)",
    ),
    (
        "schedule",
        r"horarios? (livres?|disponive(l|is)|vagos?)|(tem|quero|preciso de|queria) (um )?horario|available times?|"
        r"availability|agendar|agendamento|agenda|marcar|book|booking|appointment|schedule",
    ),
    ("prices", r"precos?|valor|valores|planos?|quanto custa|quanto e|prices?|pricing|plans?|how much"),
    ("support", r"suporte|ajuda|chamado|problema|support|help|issue|ticket"),
)
PROBLEM = re.compile(
    r"\b(problemas?|erros?|defeito|reclamacao|quebrou|caiu|parou|nao (esta )?(funciona|funcionando|abre|carrega|chegou)|"
    r"problem|issue|error|broken|not working|doesnt work|stopped working)\b"
)
GREETING_WORDS = set("oi ola oie opa hi hello hey bom boa dia tarde noite tudo bem good morning afternoon".split())
YES = set("sim s confirmo confirmar confirmado pode isso ok okay certo claro yes y yep confirm sure".split())
COMPILED = tuple((intent, re.compile(rf"\b({pattern})\b")) for intent, pattern in PATTERNS)
FUZZY = {
    "atendente": "human", "agendar": "schedule", "agendamento": "schedule", "appointment": "schedule",
    "schedule": "schedule", "precos": "prices", "planos": "prices", "pricing": "prices",
    "suporte": "support", "support": "support",
}  # fmt: skip
NEGATED = re.compile(r"\b(nao|dont|do not) (\w{1,3} )?(quero|preciso|want|need|falar|agendar|marcar)\b")
QUESTION = re.compile(
    r"^(como|qual|quais|onde|quando|por ?que|o que|voces?|posso|tem|aceita|how|what|which|where|when|why|do|does|can|is|are)\b"
)


def exact_intent(message: str) -> str | None:
    return EXACT_LOOKUP.get(normalize(message))


def detect_intent(message: str) -> str | None:
    """Return a menu intent for short, direct requests; long messages go to the AI."""
    clean = normalize(message)
    if found := EXACT_LOOKUP.get(clean):
        return found
    words = clean.split()
    if words and set(words) <= GREETING_WORDS:
        return "menu"
    if not words or NEGATED.search(clean):
        return None
    for intent, pattern in COMPILED:
        if not pattern.search(clean):
            continue
        # Asking for a person, or about one's own booking, must never be missed.
        limit = 25 if intent in ("human", "my_bookings") else 7
        if len(words) <= limit and not (intent == "support" and QUESTION.search(clean)):
            return intent
    if len(words) <= 4:
        for word in words:
            if len(word) >= 5 and (match := get_close_matches(word, FUZZY, 1, 0.84)):
                return FUZZY[match[0]]
    if PROBLEM.search(clean) and not QUESTION.search(clean):
        return "support"
    return None


def describes_problem(message: str) -> bool:
    """True when the message already explains the problem, so there is no need to ask."""
    clean = normalize(message)
    return len(clean.split()) >= 5 and bool(PROBLEM.search(clean))


def is_yes(message: str) -> bool:
    words = normalize(message).split()
    return 0 < len(words) <= 3 and words[0] in YES


WEEKDAY_NAMES = (
    ("segunda", "monday", "mon"), ("terca", "tuesday", "tue"), ("quarta", "wednesday", "wed"),
    ("quinta", "thursday", "thu"), ("sexta", "friday", "fri"), ("sabado", "saturday", "sat"),
    ("domingo", "sunday", "sun"),
)  # fmt: skip
MONTHS = (
    ("janeiro", "jan", "january"), ("fevereiro", "fev", "february", "feb"), ("marco", "mar", "march"),
    ("abril", "abr", "april", "apr"), ("maio", "mai", "may"), ("junho", "jun", "june"),
    ("julho", "jul", "july"), ("agosto", "ago", "august", "aug"),
    ("setembro", "set", "september", "sep"), ("outubro", "out", "october", "oct"),
    ("novembro", "nov", "november"), ("dezembro", "dez", "december", "dec"),
)  # fmt: skip
MONTH_NUMBER = {name: index for index, names in enumerate(MONTHS, 1) for name in names}
MONTH_PATTERN = "|".join(sorted(MONTH_NUMBER, key=len, reverse=True))


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_when(message: str, today: date, language: str = "pt") -> tuple[date | None, time | None]:
    """Read a day and/or a time from free text, e.g. "sexta às 14h" or "tomorrow at 3pm"."""
    clean = normalize(message)
    day, rest = _parse_day(clean, today, language)
    return day, _parse_time(rest)


def _parse_day(clean: str, today: date, language: str) -> tuple[date | None, str]:
    def cut(match: re.Match) -> str:
        return clean[: match.start()] + " " + clean[match.end() :]

    def upcoming(month: int, day_number: int) -> date | None:
        found = _safe_date(today.year, month, day_number)
        if found is None or found < today:
            found = _safe_date(today.year + 1, month, day_number)
        return found

    if match := re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", clean):
        first, second = int(match[1]), int(match[2])
        day_number, month = (first, second) if language == "pt" else (second, first)
        if match[3]:
            year = int(match[3]) + (2000 if len(match[3]) == 2 else 0)
            return _safe_date(year, month, day_number), cut(match)
        return upcoming(month, day_number), cut(match)

    if match := re.search(rf"\b(\d{{1,2}}) (?:de |of )?({MONTH_PATTERN})\b", clean):
        return upcoming(MONTH_NUMBER[match[2]], int(match[1])), cut(match)
    if match := re.search(rf"\b({MONTH_PATTERN}) (\d{{1,2}})(?:st|nd|rd|th)?\b", clean):
        return upcoming(MONTH_NUMBER[match[1]], int(match[2])), cut(match)

    for pattern, days in (
        (r"depois de amanha|day after tomorrow", 2),
        (r"\bamanha\b|\btomorrow\b", 1),
        (r"\bhoje\b|\btoday\b", 0),
    ):
        if match := re.search(pattern, clean):
            return today + timedelta(days=days), cut(match)

    if match := re.search(r"\b(?:dia|on the) (\d{1,2})(?:st|nd|rd|th)?\b", clean):
        year, month = today.year, today.month
        for _ in range(12):
            found = _safe_date(year, month, int(match[1]))
            if found and found >= today:
                return found, cut(match)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)

    for index, names in enumerate(WEEKDAY_NAMES):
        if match := re.search(rf"\b({'|'.join(names)})(?: feira)?\b", clean):
            return today + timedelta(days=(index - today.weekday()) % 7), cut(match)
    return None, clean


def _parse_time(clean: str) -> time | None:
    if re.search(r"\b(meio dia|noon)\b", clean):
        return time(12)
    # "8 da manhã" and "2 da tarde" mean a half of the day.
    afternoon = re.search(r"\b(da tarde|da noite|pm|p m)\b|\dpm\b", clean)
    morning = re.search(r"\b(da manha|am|a m)\b|\dam\b", clean)
    for pattern in (
        r"\b(\d{1,2}):(\d{2})\s*(?:am|pm|h)?\b",
        r"\b(\d{1,2})\s*h(?:oras?|rs)?\s*(\d{2})?\b",
        r"\b(\d{1,2})()\s*(?:am|pm|a m|p m)\b",
        r"\b(?:as|at|a partir das|pelas|la pelas) (\d{1,2})()\b",
        r"\b(\d{1,2})() da (?:manha|tarde|noite)\b",
        r"^(\d{1,2})()$",
    ):
        if match := re.search(pattern, clean):
            hour, minute = int(match[1]), int(match[2] or 0)
            if afternoon and hour < 12:
                hour += 12
            elif morning and hour == 12:
                hour = 0
            return time(hour, minute) if hour < 24 and minute < 60 else None
    return None


STOPWORDS = set(
    "a o as os e de da do das dos em no na nos nas um uma uns umas para pra por com que se eu voce voces "
    "the an of to in on for and is are do does you your i my me it can".split()
)


def keywords(value: str) -> set[str]:
    return {word for word in re.findall(r"\w+", normalize(value)) if len(word) > 1 and word not in STOPWORDS}
