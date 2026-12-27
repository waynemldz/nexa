"""Text normalisation, intent detection and date parsing. No AI and no network."""

import re
import unicodedata
from datetime import date, time, timedelta
from difflib import get_close_matches


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value.lower())
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    return " ".join(re.sub(r"[^\w\s:/]", " ", value.replace("'", "")).split())


SHORTHAND = {
    "vc": "voce", "vcs": "voces", "ce": "voce", "q": "que", "oq": "o que", "qto": "quanto", "qnto": "quanto",
    "qt": "quanto", "pra": "para", "pro": "para o", "p": "para", "tou": "estou", "ta": "esta",
    "tao": "estao", "tava": "estava", "nao": "nao", "naum": "nao", "n": "nao", "hj": "hoje", "amn": "amanha",
    "pfv": "", "pf": "", "pfvr": "", "obgd": "obrigado", "brigado": "obrigado", "brigada": "obrigada",
    "msm": "mesmo", "blz": "beleza", "vlw": "valeu", "obg": "obrigado", "tb": "tambem", "im": "i am",
    "its": "it is", 
}  # fmt: skip


def expand(message: str) -> str:
    """Normalise and undo chat habits: "oiii", "qnto", "vcs"."""
    clean = re.sub(r"([a-z])\1{2,}", r"\1", normalize(message))
    clean = re.sub(r"\bto(?= (com|conseguindo|sem|querendo|precisando|tendo|tentando)\b)", "estou", clean)
    clean = re.sub(r"\b(oi|dia|tarde|noite|ok|ola)\w\b", lambda m: m[1] if m[0][-1] == m[1][-1] else m[0], clean)
    return " ".join(" ".join(SHORTHAND.get(word, word) for word in clean.split()).split())


# Whole messages with a fixed meaning. These also work in the middle of a step.
EXACT = {
    "menu": "menu|menuu|inicio|voltar|oi|ola|oie|opa|hi|hello|hey|start|iniciar|comecar|bom dia|boa tarde|boa noite|"
    "voltar ao menu|menu principal|main menu|good morning|good afternoon",
    "cancel_flow": "cancelar|cancela|cancele|sair|cancel|exit|deixa|deixa para la|esquece|esquece isso|deixa quieto|nao quero mais|desisto|never mind",
    "thanks": "ok|okay|certo|entendi|beleza|valeu|obrigado|obrigada|thanks|esta bom|tudo bem|got it",
    "bye": "nao|no|tchau|bye|falou|nada mais|nao precisa|ate amanha|tchau tchau|nao valeu|so isso mesmo|por enquanto nao|por hoje e so|nao era so isso|so isso|era so isso|por enquanto e so|ate mais|ate logo|nao obrigado|nao obrigada|"
    "no thanks|thats all",
    "stop": "parar|pare|stop|descadastrar|unsubscribe",
    "delete_data": "apagar meus dados|excluir meus dados|deletar meus dados|delete my data|erase my data",
}
EXACT_LOOKUP = {phrase: intent for intent, value in EXACT.items() for phrase in value.split("|")}

GREETING_WORDS = set(
    "oi ola oie opa e ai eai eae ei alo salve fala bom boa dia tarde noite tudo bem beleza "
    "certo "
    "hi hello hey there good morning afternoon evening".split()
)
THANKS_WORDS = set(
    "ok okay certo entendi beleza valeu obrigado obrigada muito mesmo show perfeito otimo top legal maravilha bola de bom massa joia esta viu mano pela pelo ajuda atendimento "
    "thanks thank you for help so much great perfect".split()
)

# Order matters: "cancelar agendamento" is not a new booking.
PATTERNS = (
    (
        "menu",
        r"opcoes|(mostra|ver|abrir?|volta(r)?) (o |ao |para o )?menu|o que (voce|voces) (faz|consegue|sabe)( fazer)?|"
        r"voce e uma pessoa|^como (isso )?funciona$|tem alguem ai|quem e voce|(e|com) (um |uma )?(robo|bot|maquina|pessoa ou)|"
        r"are you (a |an )?(bot|robot|human|person)|who are you|what can you do|options",
    ),
    (
        "human",
        r"contratar|assinar|comprar|vendedora?|sign up|cancelar (o |meu |a |minha )?(plano|assinatura|contrato)|cancel my (plan|subscription)|"
        r"atendentes?|humano|^pessoa$|pessoa (real|de verdade)|human|real person|(live |human )?agent|representative|"
        r"(falar|conversar|fala|conversa) com (o |a |um |uma |algum |alguma )?"
        r"(alguem|pessoa|dono|dona|gerente|vendedora?|consultora?|equipe|responsavel|especialista|voces)|"
        r"(passa|transfere|transferir) (para|a)|(chama|chamar|quero|preciso de) (alguem|uma pessoa)|"
        r"alguem (disponivel|(para )?me (atender|ajudar))|me liga|ligar para mim|(talk|speak) (to|with) (someone|a person|somebody)|call me",
    ),
    (
        "my_bookings",
        r"(cancelar?|desmarcar?|remarcar?|reagendar?|mudar|trocar|alterar|adiar|ver|cancel|reschedule|change)( \w+)? "
        r"(agendamentos?|horario|reuniao|consulta|visita|appointments?|bookings?|meeting)|"
        r"desmarcar?|remarcar?|reagendar?|adiar|reschedule|(minha|meu) (reuniao|visita)|horario que (eu )?marquei|meus? (agendamentos?|horarios?|consultas?)|"
        r"my (appointments?|bookings?)|nao (vou|irei) (poder|conseguir) (ir|comparecer)|nao posso ir|cant (make it|come)",
    ),
    (
        "hours",
        r"horarios? (de|do) (atendimento|funcionamento|voces)|(que|ate que|quais) (horas|dias) .*\b(abrem?|fecham?|atendem?|"
        r"funcionam?)|que horas (abrem?|fecham?|comeca)|(abrem?|fecham?|atendem?|funcionam?) (ate )?que horas|(estao )?atendendo hoje|(estao|esta) abert[oa]s?|expediente|(opening|business) hours|"
        r"what time do you (open|close)|are you open|"
        r"(abrem?|atendem?|funcionam?|trabalham?|open)( (no|na|em|de|aos|on))? (hoje|amanha|segunda|terca|quarta|quinta|sexta|"
        r"sabados?|domingos?|feriados?|today|tomorrow|saturdays?|sundays?|weekends?)",
    ),
    (
        "schedule",
        r"horarios? (livres?|disponive(l|is)|vagos?)|(tem|quero|preciso de|queria|reservar) (um |algum )?horario|"
        r"(qual|quais) horarios? .*\b(tem|livre)|vagas?|quando .*\b(podem|pode) me atender|available times?|availability|"
        r"agendar|agendamento|agenda|marcar|marca para|ser atendid[oa]|reservar|quero uma reuniao|disponibilidade|book|booking|appointment|schedule",
    ),
    (
        "prices",
        r"precos?|valor|valores|planos?|servicos?|produtos?|precinho|orcamentos?|investimento|caro|tabela|"
        r"quanto (que )?(custam?|custaria|vou pagar|(esta )?custando|e|fica|sai|cobram?|(voce|voces) cobram?)|cobram? quanto|o que (a empresa|voces|voce) (faz|vendem?|oferecem?|fazem)|"
        r"voces (fazem|vendem|oferecem) o que|prices?|pricing|plans?|services|how much|quote|what do you (offer|sell|do)",
    ),
    (
        "support",
        r"suporte|assistencia( tecnica)?|socorro|ajuda|chamado|problema|reclamar|reclamacao|support|help|issue|ticket|complaint",
    ),
)
PROBLEM = re.compile(
    r"\b(problemas?|erros?|defeito|reclamacao|quebrou|caiu|parou|travando|travou|bugou|bugado|bug|dando pau|fora do ar|deu errado|"
    r"nao (esta )?(funciona|funcionando|abre|abrindo|carrega|carregando|chegou|entra)|nao (consigo|(estou )?conseguindo) "
    r"(acessar|entrar|abrir|usar|pagar|logar)|problem|issue|error|broken|not working|doesnt work|stopped working|"
    r"cant (log in|login|access|open|pay))\b"
)
YES = set("sim s confirmo confirmar confirmado pode isso ok okay certo claro yes y yep confirm sure beleza".split())
COMPILED = tuple((intent, re.compile(rf"(?:\b|^)({pattern})(?:\b|$)")) for intent, pattern in PATTERNS)
# Words worth correcting when misspelled. Short words are left out: a typo there is often another real word.
VOCABULARY = (
    "atendente agendar agendamento agendamentos horario horarios precos planos servicos suporte orcamento ajuda "
    "problema reuniao consulta remarcar desmarcar cancelar obrigado obrigada humano funcionamento atendimento "
    "appointment schedule reschedule support pricing services problem"
).split()
NEGATED = re.compile(r"\b(nao|dont|do not) (\w{1,3} )?(quero|preciso|want|need|falar|agendar|marcar)\b")
NO_ROBOT = re.compile(r"\bnao (quero )?(falar|conversar) com (um |o )?(robo|bot|maquina)\b|\bnot? (a )?(bot|robot)\b")


def correct(clean: str) -> str:
    return " ".join(
        match[0]
        if len(word) >= 6
        and word not in VOCABULARY
        and word != "suporta"
        and (match := get_close_matches(word, VOCABULARY, 1, 0.83))
        else word
        for word in clean.split()
    )


QUESTION = re.compile(
    r"^(como|qual|quais|onde|quando|por ?que|o que|voces?|posso|tem|aceita|how|what|which|where|when|why|do|does|can|is|are)\b"
)


def one_typo_apart(typed: str, word: str) -> bool:
    """One letter missing, extra, wrong or swapped with its neighbour."""
    if typed == word:
        return True
    short, long = sorted((typed, word), key=len)
    if len(long) - len(short) > 1:
        return False
    start = next((i for i, (a, b) in enumerate(zip(short, long, strict=False)) if a != b), len(short))
    if len(long) > len(short):
        return short[start:] == long[start + 1 :]
    swapped = short[start : start + 2][::-1] == long[start : start + 2] and short[start + 2 :] == long[start + 2 :]
    return swapped or short[start + 1 :] == long[start + 1 :]


LEAVE_WORDS = {"voltar": "menu", "volta": "menu", "menu": "menu", "inicio": "menu", "back": "menu", "retornar": "menu", "anterior": "menu",
               "cancelar": "cancel_flow", "cancela": "cancel_flow", "cancel": "cancel_flow",
               "sair": "cancel_flow", "desistir": "cancel_flow", "exit": "cancel_flow", "quit": "cancel_flow"}  # fmt: skip
LEAVE_FILLER = set(
    "quero queria vou passo um uma etapa pode posso prefiro por favor para ao o a ai atras tudo isso agora la de no na inicio menu "
    "agendamento entao mas nao i want to go the please main this it".split()
)


def leave_intent(message: str, is_name: bool = False) -> str | None:
    """Notice someone who wants to go back or give up, typos included: "vltar", "volta aí", "quero sair"."""
    words = expand(message).split()
    if not words or len(words) > 6:
        return None
    found = None
    for word in words:
        # "Saira" and "Meno" are people, so short words need the exact spelling when asking for a name.
        shortest = 5 if is_name else 4
        match = LEAVE_WORDS.get(word) or next(
            (
                intent
                for known, intent in LEAVE_WORDS.items()
                if len(word) >= 4 and len(known) >= shortest and word[0] == known[0] and one_typo_apart(word, known)
            ),
            None,
        )
        if match and (found is None or word not in LEAVE_FILLER):
            found = found or match
        elif not match and word not in LEAVE_FILLER:
            return None
    # "Não quero voltar" is not a request to go back.
    return None if found and re.search(r"\bnao quero\b", " ".join(words)) else found


def exact_intent(message: str) -> str | None:
    return EXACT_LOOKUP.get(normalize(message)) or EXACT_LOOKUP.get(expand(message))


def detect_intent(message: str) -> str | None:
    """Return a menu intent for short, direct requests; long messages go to the AI."""
    if found := exact_intent(message):
        return found
    if (found := leave_intent(message)) == "menu":
        return found
    clean = expand(message)
    words = clean.split()
    if not words:
        return None
    if set(words) <= THANKS_WORDS and words != ["ajuda"] and words != ["help"] and words != ["atendimento"]:
        return "thanks"
    if set(words) <= GREETING_WORDS:
        return "menu"
    if NO_ROBOT.search(clean):
        return "human"
    if NEGATED.search(clean):
        return None
    if intent := _match_patterns(clean):
        return intent
    if len(words) <= 5 and (corrected := correct(clean)) != clean:
        if intent := EXACT_LOOKUP.get(corrected) or _match_patterns(corrected):
            return intent
    if PROBLEM.search(clean) and not QUESTION.search(clean):
        return "support"
    # "Bom dia, pessoal" is only a greeting; a question after the greeting is not.
    if len(words) <= 4 and words[0] in GREETING_WORDS and not is_question(message):
        return "menu"
    return None


def _match_patterns(clean: str) -> str | None:
    size = len(clean.split())
    for intent, pattern in COMPILED:
        if not pattern.search(clean):
            continue
        # Asking for a person, or about one's own booking, must never be missed.
        limit = 25 if intent in ("human", "my_bookings") else 8
        if size <= limit and not (intent == "support" and QUESTION.search(clean)):
            return intent
    return None


# Word beginnings that hint at an intent. Not enough to act on, but enough to ask "did you mean this?".
HINTS = {
    "prices": "quant prec pag cust cobr barat produt vend desconto promoc taxa mensal parcel cheap pay cost buy",
    "schedule": "marc agend visit encaix reserv vaga atendid book visit slot",
    "support": "err bug pau ajud assist resolv consert quebr trav lent sumi falh ruim fix wrong broke",
    "human": "algue humano vended gerent dono telefone ligar ligacao contrat assin someone person team call",
    "hours": "hora abr fech funcion trabalh plantao open close hours",
    "my_bookings": "marquei agendei desmarc remarc adi reagend cancel compromisso",
}


def guess_intent(message: str) -> str | None:
    """The most likely intent of a message that was not understood, to be confirmed by the customer."""
    words = expand(message).split()
    if len(words) > 12:
        return None
    scores = {
        intent: sum(any(word.startswith(hint) for hint in hints.split()) for word in words)
        for intent, hints in HINTS.items()
    }
    best = max(scores.values())
    winners = [intent for intent, score in scores.items() if score == best]
    return winners[0] if best and len(winners) == 1 else None


def describes_problem(message: str) -> bool:
    """True when the message already explains the problem, so there is no need to ask."""
    clean = expand(message)
    return len(clean.split()) >= 5 and bool(PROBLEM.search(clean))


def asks_about_waiting(message: str) -> bool:
    """ "Alguém aí?" from someone already waiting for the team."""
    clean = expand(message)
    pattern = r"\b(alguem|ninguem|demora|demorando|esperando|aguardando|anyone|anybody|nobody|waiting|hello)\b"
    return len(clean.split()) <= 7 and bool(re.search(pattern, clean))


def is_question(message: str) -> bool:
    return "?" in message or bool(QUESTION.search(expand(message)))


def is_yes(message: str) -> bool:
    words = expand(message).split()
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


# Corrected only while booking, where a day or a period is what we expect to read.
DAY_WORDS = "segunda terca quarta quinta sexta sabado domingo amanha manha tarde noite monday tuesday wednesday thursday friday saturday sunday tomorrow morning afternoon evening".split()
DAY_SHORTHAND = {"hj": "hoje", "amn": "amanha", "amnh": "amanha", "seg": "segunda", "qua": "quarta", "qui": "quinta",
                 "sex": "sexta", "sab": "sabado", "dom": "domingo"}  # fmt: skip


def _booking_text(message: str) -> str:
    words = []
    for word in normalize(message).split():
        word = DAY_SHORTHAND.get(word, word)
        if len(word) >= 5 and word not in DAY_WORDS and word not in MONTH_NUMBER:
            word = next((known for known in DAY_WORDS if one_typo_apart(word, known)), word)
        words.append(word)
    return " ".join(words)


Window = tuple[time, time]
PERIODS: tuple[tuple[str, Window], ...] = (
    (r"\b(fim|final) da tarde\b|\blate afternoon\b", (time(16), time(18))),
    (
        r"(?<!\d )(?<!\dh )(?<!horas )\b(manha|manhazinha|cedo|cedinho|morning|antes do almoco|before lunch)\b",
        (time(0), time(12)),
    ),
    (r"(?<!\d da )(?<!mais )\b(tarde|tardezinha|afternoon|depois do almoco|after lunch)\b", (time(12), time(18))),
    (r"\b(noite|evening|night)\b", (time(18), time.max)),
)


def parse_window(message: str) -> Window | None:
    """Read a part of the day: "de manhã", "à tarde", "depois das 15h", "before 10"."""
    clean = re.sub(r"\b(meio dia|noon)\b", "12h", _booking_text(message))
    if match := re.search(r"\b(depois|a partir|apos|after|from) (?:das?|de|do|as)?\s*(\d.*)", clean):
        if limit := _parse_time(match[2]) or _parse_time(f"as {match[2]}"):
            return (limit, time.max)
    if match := re.search(r"\b(?:entre|between) (?:as )?(\d.*?) (?:e|and) (?:as )?(\d.*)", clean):
        first, last = _parse_time(match[1]), _parse_time(match[2])
        if first and last and first < last:
            return (first, last)
    if match := re.search(r"\b(antes|ate|before|until) (?:das?|de|do|as)?\s*(\d.*)", clean):
        if limit := _parse_time(match[2]) or _parse_time(f"as {match[2]}"):
            return (time(0), limit)
    if re.search(r"\b(boa|bom|good) (tarde|noite|dia|morning|afternoon|evening)\b", clean) or _parse_time(clean):
        return None
    return next((window for pattern, window in PERIODS if re.search(pattern, clean)), None)


ANY_TIME = re.compile(
    r"\b(qualquer (um|uma|dia|hora|horario)|tanto faz|o mais cedo( possivel)?|mais cedo possivel|quanto antes|"
    r"primeiro (horario|disponivel|livre)|any ?time|any day|earliest|as soon as possible|asap)\b"
)
OTHER_DAY = re.compile(
    r"\b((outr[ao]|mudar?|trocar?|volta(r)?) ((de|o|a|para o|pro|ao) )?(dia|data)|(other|another|change the) (day|date))s?\b"
)
OTHER_TIME = re.compile(
    r"\b(mais tarde|(outr[ao]s?|mais|mudar?|trocar?) ((de|o|a) )?(horarios?|horas?|opcoes)|later|"
    r"(other|another|more|change the) (times?|options))\b"
)
ALL_DAY = re.compile(
    r"\b(tod[oa]s( (os|as))?( (horarios?|horas|opcoes))?|(o )?dia (todo|inteiro)|all (the )?(times|day)|whole day|any part)\b"
)
GIVE_UP = re.compile(r"\bnao (quero|vou) (mais )?(agendar|marcar|reservar)\b|\bdont want to (book|schedule)\b")
NEXT_WEEK = re.compile(r"\b((semana que vem)|(proxima semana)|(outra semana)|(next week))\b")


def wants_any_time(message: str) -> bool:
    return bool(ANY_TIME.search(normalize(message)))


def wants_other_day(message: str) -> bool:
    return bool(OTHER_DAY.search(normalize(message)))


def wants_other_time(message: str) -> bool:
    return bool(OTHER_TIME.search(normalize(message)))


def wants_all_day(message: str) -> bool:
    return bool(ALL_DAY.search(normalize(message)))


def gives_up_booking(message: str) -> bool:
    return bool(GIVE_UP.search(normalize(message)))


def wants_next_week(message: str) -> bool:
    return bool(NEXT_WEEK.search(normalize(message)))


def parse_when(message: str, today: date, language: str = "pt") -> tuple[date | None, time | None]:
    """Read a day and/or a time from free text, e.g. "sexta às 14h" or "tomorrow at 3pm"."""
    clean = _booking_text(message)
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


HOUR_WORDS = {
    word: number
    for number, words in enumerate(
        "uma one|duas two|tres three|quatro four|cinco five|seis six|sete seven|oito eight|nove nine|dez ten|"
        "onze eleven|doze twelve".split("|"),
        1,
    )
    for word in words.split()
}


def _parse_time(clean: str) -> time | None:
    clean = " ".join(str(HOUR_WORDS.get(word, word)) for word in clean.split())
    clean = re.sub(r"\b(\d{1,2}) ?(?:h|horas)? e meia\b", r"\1:30", clean)
    if re.search(r"\b(meio dia|noon)\b", clean):
        return time(12)
    # "8 da manhã" and "2 da tarde" mean a half of the day.
    afternoon = re.search(r"\b(da tarde|da noite|pm|p m)\b|\dpm\b", clean)
    morning = re.search(r"\b(da manha|am|a m)\b|\dam\b", clean)
    for pattern in (
        r"\b(\d{1,2}):(\d{2})\s*(?:am|pm|h)?\b",
        r"\b(\d{1,2})\s*h(?:oras?|rs)?\s*(\d{2})?\b",
        r"\b(\d{1,2})()\s*(?:am|pm|a m|p m)\b",
        r"\b(?:as|at|pelas|la pelas) (\d{1,2})()\b",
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


ORDINALS = {
    "primeiro": 0,
    "primeira": 0,
    "first": 0,
    "segundo": 1,
    "second": 1,
    "terceiro": 2,
    "terceira": 2,
    "third": 2,
}


def match_option(message: str, titles: list[str], numbers: bool) -> int | None:
    """Find the option a customer typed instead of tapping: its number, position or (part of) its title."""
    clean = normalize(message)
    typed = clean.removeprefix("opcao ").removeprefix("option ").removeprefix("numero ")
    if (numbers or typed != clean) and typed.isdecimal():
        return int(typed) - 1 if 1 <= int(typed) <= len(titles) else None
    words = [word for word in clean.split() if word not in ("o", "a", "opcao", "horario", "the", "option", "one")]
    if len(words) == 1 and words[0] in ORDINALS and ORDINALS[words[0]] < len(titles):
        return ORDINALS[words[0]]
    options = [normalize(title) for title in titles]
    if clean in options:
        return options.index(clean)
    # A part only counts when it points to a single option.
    parts = [
        index for index, title in enumerate(options) if len(clean) >= 4 and set(clean.split()) <= set(title.split())
    ]
    if len(parts) == 1:
        return parts[0]
    close = get_close_matches(clean, options, 1, 0.85) if len(clean) >= 6 and not re.search(r"\d", clean) else []
    return options.index(close[0]) if close else None
