from datetime import date, time

import pytest

from app.text import detect_intent, guess_intent, leave_intent, match_option, parse_when, parse_window
from tests.phrases import CASES

TODAY = date(2027, 3, 1)  # Monday


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("Oi!", "menu"),
        ("bom dia", "menu"),
        ("quero falar com um atendente", "human"),
        ("Isso não resolveu, preciso muito falar com uma pessoa de verdade agora por favor", "human"),
        ("não quero falar com atendente", None),
        ("quanto custa?", "prices"),
        ("presos", "prices"),
        ("suporte técnico", "support"),
        ("agendamneto", "schedule"),
        ("quero agendar", "schedule"),
        ("cancelar meu agendamento", "my_bookings"),
        ("preciso remarcar", "my_bookings"),
        ("qual o horário de funcionamento?", "hours"),
        ("obrigada!", "thanks"),
        ("I'd like to talk to a real person", "human"),
        ("how much is it?", "prices"),
        ("book an appointment", "schedule"),
        ("apagar meus dados", "delete_data"),
        ("vocês fazem integração com o sistema que eu já uso na loja?", None),
        ("Oi, tudo bem?", "menu"),
        ("tem horário livre amanhã?", "schedule"),
        ("vocês abrem no sábado?", "hours"),
        ("quero cancelar meu plano", "human"),
        ("o boleto não chegou no meu e-mail e já venceu ontem, estou preocupado", "support"),
        ("qual é o problema mais comum de quem faz esse tipo de tratamento?", None),
        ("", None),
        ("😀", None),
    ],
)
def test_intents(message, intent):
    assert detect_intent(message) == intent


@pytest.mark.parametrize(
    ("message", "day", "moment"),
    [
        ("sexta às 14h", date(2027, 3, 5), time(14)),
        ("amanhã 10:30", date(2027, 3, 2), time(10, 30)),
        ("depois de amanhã às 9", date(2027, 3, 3), time(9)),
        ("15/07 às 14h30", date(2027, 7, 15), time(14, 30)),
        ("28/02", date(2028, 2, 28), None),
        ("5 de março às 2 da tarde", date(2027, 3, 5), time(14)),
        ("dia 10", date(2027, 3, 10), None),
        ("terça-feira 8h", date(2027, 3, 2), time(8)),
        ("hoje ao meio-dia", TODAY, time(12)),
        ("14", None, time(14)),
        ("31/02", None, None),
        ("às 25h", None, None),
        ("qualquer dia", None, None),
    ],
)
def test_dates_in_portuguese(message, day, moment):
    assert parse_when(message, TODAY, "pt") == (day, moment)


@pytest.mark.parametrize(
    ("message", "day", "moment"),
    [
        ("Friday at 2pm", date(2027, 3, 5), time(14)),
        ("July 15 at 9:30 am", date(2027, 7, 15), time(9, 30)),
        ("tomorrow at 12am", date(2027, 3, 2), time(0)),
        ("7/15", date(2027, 7, 15), None),
        ("tomorrow 3:30pm", date(2027, 3, 2), time(15, 30)),
        ("April 3rd at 11 a.m.", date(2027, 4, 3), time(11)),
    ],
)
def test_dates_in_english(message, day, moment):
    assert parse_when(message, TODAY, "en") == (day, moment)


@pytest.mark.parametrize(("phrase", "intent"), CASES)
def test_everyday_phrases(phrase, intent):
    assert detect_intent(phrase) == intent


def test_uncertain_messages_are_only_a_guess():
    assert detect_intent("tem desconto?") is None and guess_intent("tem desconto?") == "prices"
    assert guess_intent("meu cachorro é lindo") is None


@pytest.mark.parametrize(
    ("typed", "numbers", "index"),
    [
        ("2", True, 1),
        ("2", False, None),
        ("opção 2", False, 1),
        ("9", True, None),
        ("a primeira", False, 0),
        ("SERVICOS E PRECOS", False, 0),
        ("Agendar horario", False, 2),
        ("agendar orario", False, 2),
        ("chamado", False, 1),
        ("quero", False, None),
    ],
)
def test_typing_an_option(typed, numbers, index):
    titles = ["Serviços e preços", "Abrir chamado", "Agendar horário", "Falar com atendente"]
    assert match_option(typed, titles, numbers) == index


@pytest.mark.parametrize(
    ("message", "moment"), [("às duas da tarde", time(14)), ("9 e meia", time(9, 30)), ("amanhã às dez", time(10))]
)
def test_spoken_hours(message, moment):
    assert parse_when(message, TODAY)[1] == moment


@pytest.mark.parametrize(
    ("message", "window"),
    [
        ("de manha~", (time(0), time(12))),
        ("de manhã", (time(0), time(12))),
        ("pela manhaa", (time(0), time(12))),
        ("à tarde", (time(12), time(18))),
        ("trade", (time(12), time(18))),
        ("terça de noite", (time(18), time.max)),
        ("fim da tarde", (time(16), time(18))),
        ("depois das 15h", (time(15), time.max)),
        ("a partir das 2 da tarde", (time(14), time.max)),
        ("antes das 10", (time(0), time(10))),
        ("in the morning", (time(0), time(12))),
        ("after 3pm", (time(15), time.max)),
        ("amanhã", None),
        ("8 da manhã", None),
        ("às 2 da tarde", None),
        ("boa tarde", None),
        ("mais tarde", None),
    ],
)
def test_parts_of_the_day(message, window):
    assert parse_window(message) == window


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        *[
            (text, "menu")
            for text in (
                "voltar",
                "volta",
                "vltar",
                "votlar",
                "voltr",
                "volta aí",
                "quero voltar pro menu",
                "mneu",
                "menu por favor",
                "go back",
                "VOLTAR!!",
            )
        ],
        *[
            (text, "cancel_flow")
            for text in ("cancela", "cancelr", "quero sair", "cancela isso", "cancelar tudo", "sair", "quit")
        ],
        *[
            (text, None)
            for text in (
                "não quero voltar",
                "sexta",
                "meu nome é Ana",
                "o menu do site não abre",
                "volta e meia o sistema cai",
                "não",
                "quero",
                "",
            )
        ],
    ],
)
def test_wanting_to_leave(message, intent):
    assert leave_intent(message) == intent


@pytest.mark.parametrize("name", ["Saira", "Meno", "Valter", "Walter Volpi", "Ana Cancela Dias", "Sari"])
def test_names_are_not_commands(name):
    assert leave_intent(name, is_name=True) is None


@pytest.mark.parametrize(
    ("message", "day"),
    [
        ("tersa", date(2027, 3, 2)),
        ("qunita", date(2027, 3, 4)),
        ("amnh", date(2027, 3, 2)),
        ("sex", date(2027, 3, 5)),
        ("3 de março", date(2027, 3, 3)),
    ],
)
def test_misspelled_days(message, day):
    assert parse_when(message, TODAY)[0] == day


def test_periods_in_english():
    from app.messages import format_day_period, format_period

    afternoon = (time(12), time(18))
    assert format_day_period("en", TODAY, afternoon) == "Monday afternoon, Mar 1"
    assert format_day_period("en", TODAY, (time(15), time.max)) == "Monday from 15:00, Mar 1"
    assert format_period("en", afternoon) == "in the afternoon"
