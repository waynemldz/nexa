import httpx
import pytest

from app import ai
from app.business import get_business
from app.settings import get_settings


@pytest.fixture
def model(env):
    env.setenv("AI_PROVIDER", "gemini")
    env.setenv("AI_API_KEY", "secret-key")
    calls = []

    def fake(settings, system, turns):
        calls.append((system, turns))
        if isinstance(fake.answer, Exception):
            raise fake.answer
        return fake.answer

    fake.calls, fake.answer = calls, "Sim, temos Pilates."
    env.setattr(ai, "call_model", fake)
    return fake


QUESTION = "vocês têm aulas para quem nunca praticou nada?"


def test_answer_uses_business_information_and_history(model, chat):
    chat.send("oi")
    assert chat.send(QUESTION) == "Sim, temos Pilates."
    system, turns = model.calls[0]
    assert "Clínica Sol" in system and "R$ 120,00" in system
    assert turns[0][0] == "user" and turns[-1] == ("user", QUESTION)


@pytest.mark.parametrize(
    "answer",
    [
        "A sessão sai por R$ 90,00.",
        "Fazemos por 100 reais.",
        "Damos 20% de desconto!",
        "Pague em https://golpe.example/pix",
        "Ligue para (11) 98888-7777",
        "Escreva para vendas@outra.com",
        "[[HUMAN]]",
        "",
        httpx.ReadTimeout("slow"),
    ],
)
def test_invented_facts_and_failures_become_a_human_offer(model, chat, answer):
    chat.send("oi")
    model.answer = answer
    assert "Não tenho essa informação" in chat.send(QUESTION)
    assert chat.titles[0] == "Falar com atendente"


@pytest.mark.parametrize(
    "answer",
    ["Custa R$120.", "O mensal é R$ 1400,00", "São 3 vezes no cartão, das 8 às 12.", "Fechamos em 2027-03-02."],
)
def test_true_facts_pass(model, chat, answer):
    chat.send("oi")
    model.answer = answer
    assert chat.send(QUESTION) == answer


def test_specific_price_question_goes_to_the_ai(model, chat):
    chat.send("oi")
    model.answer = "A taxa de visita está inclusa no plano Mensal."
    assert chat.send("qual o valor da taxa de visita?") == model.answer
    assert "R$ 120,00" in chat.send("quanto custa o plano mensal?")
    assert len(model.calls) == 1


def test_daily_limit(model, chat):
    get_settings().ai_daily_limit_per_user = 1
    chat.send("oi")
    chat.send(QUESTION)
    assert "Não tenho essa informação" in chat.send(QUESTION)
    assert len(model.calls) == 1


def test_knowledge_folder(env, tmp_path):
    folder = tmp_path / "knowledge"
    folder.mkdir()
    (folder / "big.txt").write_text("\n\n".join(["encher linguiça " * 50] * 100), encoding="utf-8")
    (folder / "z.md").write_text("Estacionamento gratuito na rua lateral.", encoding="utf-8")
    knowledge = ai.build_knowledge(get_business(), get_settings(), "tem estacionamento?")
    assert "rua lateral" in knowledge and len(knowledge) < 30_000


def respond(env, payload):
    sent = {}

    def post(url, **kwargs):
        sent.update(url=url, **kwargs)
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    env.setattr(httpx, "post", post)
    return sent


def test_gemini_request(env):
    env.setenv("AI_PROVIDER", "gemini")
    env.setenv("AI_API_KEY", "secret-key")
    parts = [{"text": "thinking", "thought": True}, {"text": "Olá"}]
    sent = respond(env, {"candidates": [{"content": {"parts": parts}}]})
    assert ai.call_model(get_settings(), "rules", [("user", "oi"), ("assistant", "olá")]) == "Olá"
    assert "secret-key" not in sent["url"]
    assert [turn["role"] for turn in sent["json"]["contents"]] == ["user", "model"]


def test_openai_compatible_request(env):
    env.setenv("AI_PROVIDER", "openai")
    env.setenv("AI_BASE_URL", "http://localhost:11434/v1/")
    env.setenv("AI_MODEL", "local")
    sent = respond(env, {"choices": [{"message": {"content": "Olá"}}]})
    assert ai.call_model(get_settings(), "rules", [("user", "oi")]) == "Olá"
    assert sent["url"] == "http://localhost:11434/v1/chat/completions" and sent["headers"] == {}
