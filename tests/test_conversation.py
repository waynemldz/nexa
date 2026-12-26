from datetime import timedelta

import pytest

from app import flow


def test_first_message_shows_the_menu(chat):
    assert "Lia" in chat.send("oi")
    assert chat.titles == ["Serviços e preços", "Agendar horário", "Falar com atendente"]


def test_a_direct_first_message_is_answered_directly(chat):
    assert "R$ 120,00" in chat.send("quanto custa?")


def test_options_can_be_typed(chat):
    chat.send("oi")
    assert "R$ 1.400,00" in chat.send("1")


def test_booking_from_start_to_calendar(chat, client, admin):
    chat.send("quero agendar")
    # Tuesday is a holiday and Thursday is closed.
    assert chat.titles[:3] == ["segunda, 01/03", "quarta, 03/03", "sexta, 05/03"]
    chat.tap("sexta, 05/03")
    assert chat.titles[-2:] == ["Mais horários", "Outro dia"]
    chat.tap("Mais horários")
    chat.tap("16:00")
    assert "sexta, 05/03 às 16:00" in chat.send("Maria Souza")
    assert "Agendado" in chat.tap("Confirmar")

    overview = admin.get("overview").json()
    assert overview["appointments"][0]["name"] == "Maria Souza"
    assert overview["appointments"][0]["at"] == "2027-03-05T19:00:00+00:00"
    feed = client.get(overview["calendar_path"]).text
    assert "DTSTART:20270305T190000Z" in feed and "SUMMARY:Maria Souza" in feed
    assert client.get("/calendar/wrong.ics").status_code == 404


def test_asking_to_book_again_starts_over(chat):
    first = chat.send("quero agendar")
    assert chat.send("quero agendar") == first
    chat.tap("sexta, 05/03")
    assert chat.send("quero agendar") == first


def test_a_booking_can_be_written_in_one_sentence(chat):
    assert "nome" in chat.send("quero agendar sexta às 14h")
    assert "sexta, 05/03 às 14:00" in chat.send("Ana")
    assert "Agendado" in chat.tap("Confirmar")


@pytest.mark.parametrize(
    "when", ["amanhã às 10h", "quinta 10h", "sexta às 12h", "sexta às 14h30", "hoje às 10h", "01/12 às 10h"]
)
def test_closed_or_invalid_times_are_refused(chat, when):
    chat.send("agendar")
    chat.send(when)
    assert "Confirmar" not in chat.titles and len(chat.titles) > 1


def book(chat, when="sexta às 14h", name="Ana"):
    chat.send("agendar")
    text = chat.send(when)
    if "nome" in text:
        chat.send(name)
    return chat


def test_two_customers_cannot_take_the_same_time(chat, other_chat):
    book(chat)
    book(other_chat, name="Bia")
    assert "Agendado" in chat.tap("Confirmar")
    assert "não está disponível" in other_chat.tap("Confirmar")
    assert "14:00" not in other_chat.titles


def test_the_database_blocks_a_race(chat, other_chat, env):
    from app import booking

    book(chat)
    book(other_chat, name="Bia")
    chat.tap("Confirmar")
    real = booking.free_slots
    calls = []

    def stale(db, business, day):
        calls.append(day)
        slots = real(db, business, day)
        # The first check still sees the slot as free, as it would in a real race.
        extra = [business.now().replace(day=5, hour=14)] if len(calls) == 1 else []
        return sorted(slots + extra)

    env.setattr(booking, "free_slots", stale)
    assert "não está disponível" in other_chat.tap("Confirmar")


def test_reschedule_releases_the_old_time_only_at_the_end(chat, other_chat, admin):
    book(chat).tap("Confirmar")
    chat.send("remarcar")
    chat.tap("05/03 14:00")
    chat.tap("Remarcar")
    assert len(admin.get("overview").json()["appointments"]) == 1
    chat.send("quarta às 9h")
    assert "Agendado" in chat.tap("Confirmar")
    appointments = admin.get("overview").json()["appointments"]
    assert [item["at"] for item in appointments] == ["2027-03-03T12:00:00+00:00"]
    book(other_chat, name="Bia")
    assert "Agendado" in other_chat.tap("Confirmar")


def test_cancel_and_other_peoples_bookings(chat, other_chat, admin):
    book(chat).tap("Confirmar")
    other_chat.send("oi")
    assert "não tem agendamentos" in other_chat.send("x", "cancel_booking:1")
    assert len(admin.get("overview").json()["appointments"]) == 1
    chat.send("cancelar meu agendamento")
    chat.tap("05/03 14:00")
    assert "cancelado" in chat.tap("Cancelar horário")
    assert admin.get("overview").json()["appointments"] == []


def test_old_confirm_button_does_not_book_twice(chat, admin):
    book(chat).tap("Confirmar")
    chat.send("Confirmar", "confirm")
    assert len(admin.get("overview").json()["appointments"]) == 1


@pytest.mark.parametrize(
    "option",
    ["slot:x", "slot:2027-03-05T14:00:00", "day:9999-99-99", "day:2027-03-05|x", "booking:x", "%", "delete_confirm"],
)
def test_forged_buttons_are_harmless(chat, option):
    chat.send("oi")
    assert "Como posso ajudar" in chat.send("x", option)


def test_stop_and_come_back(chat, admin):
    chat.send("oi")
    chat.send("parar")
    assert chat.send("quanto custa?") == ""
    contact = admin.get("overview").json()["contacts"][0]
    assert admin.post(f"contacts/{contact['id']}/messages", {"text": "oi"}).status_code == 409
    assert "Como posso ajudar" in chat.send("menu")


def test_delete_my_data(chat, admin, client, clock):
    from app import service

    book(chat).tap("Confirmar")
    chat.send("tenho um problema com a minha última sessão de pilates")
    chat.send("apagar meus dados")
    assert "foram apagados" in chat.tap("Apagar tudo")
    overview = admin.get("overview").json()
    assert (overview["contacts"], overview["tickets"], overview["appointments"]) == ([], [], [])
    clock.now += timedelta(hours=1)
    service.cleanup()
    assert admin.get("contacts/1").status_code == 404


def test_faq_without_ai(chat):
    chat.send("oi")
    assert "3 vezes" in chat.send("aceitam cartão?")
    assert "Não tenho essa informação" in chat.send("vocês atendem convênio internacional?")
    assert chat.titles[0] == "Falar com atendente"


def test_an_internal_error_still_answers_the_customer(chat, env):
    chat.send("oi")
    env.setattr(flow.Flow, "prices", lambda self: 1 / 0)
    assert "Tive um problema" in chat.send("preços")
    assert "Falar com atendente" in chat.titles


def test_flood_gets_one_warning_and_then_silence(chat, env):
    from app.settings import get_settings

    get_settings().messages_per_minute = 3
    replies = [chat.send("oi") for _ in range(6)]
    assert "muitas mensagens" in replies[3]
    assert replies[4:] == ["", ""]


def test_old_data_is_removed(chat, clock, admin):
    from app import service

    chat.send("oi")
    clock.now += timedelta(days=181)
    service.cleanup()
    assert admin.get("overview").json()["contacts"] == []


def test_yes_confirms_and_no_gives_up(chat, admin):
    assert "deixei para lá" in book(chat).send("não")
    assert "Agendado" in book(chat).send("sim, pode confirmar")
    assert len(admin.get("overview").json()["appointments"]) == 1


def test_a_booking_made_only_by_typing(chat):
    chat.send("oii")
    chat.send("tem vaga?")
    assert "sexta, 05/03" in chat.send("5")
    # Nobody books at 3 in the morning here.
    chat.send("às 3")
    assert "sexta, 05/03 às 15:00" in chat.send("Ana")
    assert "Agendado" in chat.send("pode sim")


def test_a_guess_is_confirmed_before_acting(chat):
    chat.send("oi")
    assert "Você quis dizer *Serviços e preços*" in chat.send("tem desconto?")
    assert "R$ 120,00" in chat.send("sim")
    chat.send("tem desconto?")
    assert "Como posso ajudar" in chat.send("não")
    chat.send("tem desconto?")
    assert "quarta, 03/03" in str(chat.send("quero agendar") and chat.titles)


def test_not_understood_shows_the_options(chat):
    chat.send("oi")
    assert "Não entendi bem" in chat.send("asdfgh")
    assert len(chat.titles) == 3


MORNING = ["08:00", "09:00", "10:00", "11:00", "Todos de sexta", "Outro dia"]


@pytest.mark.parametrize("period", ["de manha~", "de manhã", "pode ser de manhã?", "antes do meio-dia, de manhã"])
def test_a_period_keeps_the_chosen_day(chat, period):
    chat.send("agendar")
    chat.send("sexta")
    assert "sexta de manhã, 05/03" in chat.send(period)
    assert chat.titles == MORNING


def test_a_period_can_come_before_or_with_the_day(chat):
    chat.send("agendar")
    chat.send("de tarde")
    assert "quarta, 03/03" not in chat.titles  # Wednesday only opens in the morning.
    chat.tap("sexta, 05/03")
    assert chat.titles[0] == "13:00" and "08:00" not in chat.titles
    chat.send("menu")
    chat.send("quero agendar sexta de manhã")
    assert chat.titles == MORNING
    chat.send("depois das 16h")
    assert chat.titles == ["16:00", "17:00", "Todos de sexta", "Outro dia"]


def test_an_empty_period_says_so_and_shows_the_day(chat):
    chat.send("agendar")
    chat.send("quarta")
    assert "Não há horário livre em quarta à noite, 03/03" in chat.send("à noite")
    # Everything is already on screen, so there is no "all times" to offer.
    assert chat.titles == ["08:00", "09:00", "10:00", "11:00", "Outro dia"]


def test_not_understood_never_loses_the_choice(chat):
    chat.send("agendar")
    chat.send("sexta")
    assert "sexta, 05/03" in chat.send("asdfgh")
    chat.send("14h")
    chat.send("Ana")
    assert "sexta, 05/03 às 14:00" in chat.send("asdfgh")
    assert "Agendado" in chat.send("sim")


def test_any_time_and_next_week(chat):
    chat.send("agendar")
    chat.send("semana que vem")
    assert chat.titles[0] == "segunda, 08/03"
    chat.send("sexta")
    chat.send("de tarde")
    chat.send("tanto faz")
    assert "sexta, 05/03 às 13:00" in chat.send("Ana")


STEPS = {
    "day": ["agendar"],
    "time": ["agendar", "sexta"],
    "name": ["agendar", "sexta às 14h"],
    "confirm": ["agendar", "sexta às 14h", "Ana"],
    "describe": ["atendente"],
    "details": ["o aparelho da sala está com defeito", "Adicionar detalhes"],
    "human": ["atendente", "a esteira não liga", "RESPOSTA DA EQUIPE"],
}


@pytest.mark.parametrize("step", STEPS)
@pytest.mark.parametrize("word", ["voltar", "volta", "vltar", "menu"])
def test_going_back_works_at_every_step(chat, admin, step, word):
    chat.send("oi")
    for text in STEPS[step]:
        if text == "RESPOSTA DA EQUIPE":
            admin.post("contacts/1/messages", {"text": "Oi, sou a Paula"})
        else:
            chat.send(text)
    assert "Como posso ajudar" in chat.send(word)
    assert "Serviços e preços" in chat.titles
    assert admin.get("overview").json()["appointments"] == []


@pytest.mark.parametrize("step", [step for step in STEPS if step != "human"])
@pytest.mark.parametrize("word", ["cancela", "cancelr", "quero sair"])
def test_giving_up_works_at_every_step(chat, step, word):
    chat.send("oi")
    for text in STEPS[step]:
        chat.send(text)
    assert "deixei para lá" in chat.send(word)


def test_canceling_the_booking_in_progress(chat):
    chat.send("agendar")
    chat.send("sexta")
    assert "deixei para lá" in chat.send("cancelar agendamento")


def test_other_day_and_other_time_can_be_typed(chat):
    chat.send("agendar")
    chat.send("sexta")
    first_page = chat.titles
    chat.send("mais tarde")
    assert chat.titles == ["16:00", "17:00", "Outro dia"]
    chat.send("tem outro horário?")
    assert chat.titles == first_page
    chat.send("entre 14h e 16h")
    assert chat.titles == ["14:00", "15:00", "Todos de sexta", "Outro dia"]
    chat.send("14h")
    chat.send("Ana")
    chat.send("quero mudar o horário")
    assert chat.titles == first_page
    chat.send("quero trocar o dia")
    assert "quarta, 03/03" in chat.titles
    assert "deixei para lá" in chat.send("não quero mais agendar")


@pytest.mark.parametrize(
    ("text", "heading"),
    [
        ("de manhã", "sexta de manhã, 05/03"),
        ("a tarde", "sexta à tarde, 05/03"),
        ("depois das 15h", "sexta a partir das 15:00, 05/03"),
        ("entre 14h e 16h", "sexta entre 14:00 e 16:00, 05/03"),
    ],
)
def test_the_heading_names_the_period_and_offers_the_whole_day(chat, text, heading):
    chat.send("agendar")
    chat.send("sexta")
    whole_day = chat.titles
    assert "Todos de sexta" not in whole_day
    assert f"Horários livres em *{heading}*" in chat.send(text)
    assert "Horários livres em *sexta, 05/03*" in chat.tap("Todos de sexta")
    assert chat.titles == whole_day
    chat.send(text)
    chat.send("quero ver todos os horários da sexta")
    assert chat.titles == whole_day


def test_choosing_the_period_before_the_day(chat):
    chat.send("agendar")
    assert "Certo, *à tarde*. Qual dia" in chat.send("à tarde")
    assert "sexta à tarde, 05/03" in chat.tap("sexta, 05/03")


def ask_for_the_team(chat, text="A esteira da sala dois não liga"):
    assert "Conte em uma mensagem" in chat.send("quero falar com um atendente")
    return chat.send(text)


@pytest.mark.parametrize(
    "request_text", ["atendente", "suporte", "tô com um problema", "quero abrir um chamado", "ajuda"]
)
def test_every_way_of_asking_for_help_is_the_same_path(chat, admin, request_text):
    chat.send("oi")
    assert "Conte em uma mensagem" in chat.send(request_text)
    reply = chat.send("A esteira da sala dois não liga")
    assert "Protocolo #1" in reply and "Alguém vai responder por aqui" in reply
    overview = admin.get("overview").json()
    assert overview["tickets"][0]["description"] == "A esteira da sala dois não liga"
    assert overview["contacts"][0]["waiting"] is True


def test_a_long_complaint_does_not_have_to_be_repeated(chat, admin):
    chat.send("oi")
    complaint = "a máquina de cartão deu erro e eu acabei pagando duas vezes a mesma sessão"
    assert "Protocolo #1" in chat.send(complaint)
    assert admin.get("overview").json()["tickets"][0]["description"] == complaint


def test_short_or_missing_descriptions_never_block_the_customer(chat, other_chat, admin):
    chat.send("atendente")
    assert "contar um pouco mais" in chat.send("caiu")
    assert "Protocolo #1" in chat.send("caiu")
    other_chat.send("atendente")
    assert "Protocolo #2" in other_chat.send("quero falar com atendente")
    assert admin.get("overview").json()["tickets"][0]["description"] == "Quer falar com a equipe"


def test_the_assistant_helps_until_the_team_answers_and_then_is_silent(chat, admin):
    ask_for_the_team(chat)
    assert "R$ 120,00" in chat.send("quanto custa?")
    assert "protocolo #1 já está com a equipe" in chat.send("alguém aí?")
    assert "protocolo #1 já está com a equipe" in chat.send("atendente")
    assert "incluí essa informação no protocolo #1" in chat.send("a luz dela pisca em vermelho")
    overview = admin.get("overview").json()
    assert len(overview["tickets"]) == 1 and "pisca em vermelho" in overview["tickets"][0]["description"]
    contact = overview["contacts"][0]
    assert contact["waiting"] is True

    assert admin.post(f"contacts/{contact['id']}/messages", {"text": "Oi, sou a Paula"}).status_code == 200
    assert chat.read() == "Oi, sou a Paula"
    assert admin.get("overview").json()["contacts"][0]["waiting"] is False
    assert chat.send("quanto custa?") == "" and chat.send("obrigado") == ""

    assert admin.post(f"contacts/{contact['id']}/return-to-bot").status_code == 200
    assert "assistente virtual voltou" in chat.read()
    assert "R$" in chat.send("planos")
    assert admin.get("overview").json()["contacts"][0]["with_team"] is False


def test_closing_the_ticket_ends_the_wait(chat, admin):
    ask_for_the_team(chat)
    assert admin.post("tickets/1", {"status": "closed"}).status_code == 200
    overview = admin.get("overview").json()
    assert overview["tickets"][0]["status"] == "closed" and overview["contacts"][0]["waiting"] is False
    assert "Não entendi bem" in chat.send("asdfgh")
    assert "Protocolo #2" in ask_for_the_team(chat)


def test_the_assistant_returns_when_the_team_vanishes(chat, admin, clock):
    ask_for_the_team(chat)
    admin.post("contacts/1/messages", {"text": "Já volto"})
    chat.read()
    clock.now += timedelta(hours=11)
    assert chat.send("e aí?") == ""
    clock.now += timedelta(hours=2)
    assert "Desculpe a demora" in chat.send("ainda está aí?")
    assert admin.get("overview").json()["contacts"][0]["waiting"] is True


def test_outside_opening_hours_the_customer_knows_when_to_expect_an_answer(chat, clock):
    clock.now = clock.now.replace(hour=20)
    assert "voltamos quarta, 03/03 às 08:00" in ask_for_the_team(chat)
