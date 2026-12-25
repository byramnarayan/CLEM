"""The agent's safety parts: key rotation, name hiding and claim checks."""
import httpx
import pytest

from app.api.v1.agent.services.answer_checker import check_claims, numbers_in, unknown_numbers
from app.api.v1.agent.services.groq_client import GroqClient, ModelUnavailable
from app.api.v1.agent.services.key_pool import KeyPool
from app.api.v1.agent.services.masking import NameMask
from app.api.v1.agent.services.replies import by_words, read_reply


def _client(answers: dict[str, int], used: list[str]) -> GroqClient:
    def reply(request: httpx.Request) -> httpx.Response:
        key = request.headers["authorization"].removeprefix("Bearer ")
        used.append(key)
        code = answers[key]
        body = {"choices": [{"message": {"content": '{"category": "sent"}'}}]} if code == 200 else {}
        return httpx.Response(code, json=body, headers={"retry-after": "60"} if code == 429 else {})

    return GroqClient(KeyPool(list(answers)), "https://model.test", httpx.MockTransport(reply))


def test_keys_take_turns():
    used: list[str] = []
    client = _client({"a": 200, "b": 200, "c": 200}, used)
    for _ in range(4):
        client.chat("m", [], 10)
    assert used == ["a", "b", "c", "a"]


def test_a_busy_or_refused_key_rests_and_the_next_one_works():
    used: list[str] = []
    client = _client({"a": 429, "b": 401, "c": 200}, used)
    client.chat("m", [], 10)
    client.chat("m", [], 10)
    assert used == ["a", "b", "c", "c"]


def test_a_busy_key_is_still_free_for_another_model():
    pool = KeyPool(["a"])
    pool.rest(0, "large", 60)
    assert pool.take("large") is None and pool.take("small") == (0, "a")


def test_all_keys_busy_gives_up_quickly():
    with pytest.raises(ModelUnavailable):
        _client({"a": 429, "b": 429}, []).chat("m", [], 5)


def test_names_are_hidden_and_come_back():
    mask = NameMask(["Oak Bank", "Oak Bank Trust", "Kestrel Bank"])
    hidden = mask.hide("Oak Bank Trust paid KESTREL BANK, not Oak Bank.")
    assert "Oak" not in hidden and "KESTREL" not in hidden
    assert mask.show(hidden) == "Oak Bank Trust paid Kestrel Bank, not Oak Bank."


def test_numbers_are_compared_by_value():
    assert numbers_in("$6M") == numbers_in("6,000,000") == numbers_in("6 million")
    assert unknown_numbers("due at 9:05", [{"due": "09:05"}]) == set()
    assert unknown_numbers("$7M is late", [{"amount": "$6M"}])


def test_claims_without_proof_are_dropped():
    seen = {"FL-1": {"id": "FL-1", "amount": "$6M", "due": "13:00"}}
    good, bad = check_claims([
        {"text": "$6M was due at 13:00.", "records": ["FL-1"]},
        {"text": "It is stuck in compliance.", "records": []},
        {"text": "$6M is late.", "records": ["FL-99"]},
        {"text": "$9M is late.", "records": ["FL-1"]},
    ], seen)
    assert len(good) == 1 and [b["problem"][:12] for b in bad] == ["It has no re", "It points to", "It has a num"]


def test_replies():
    assert by_words("Payment is under review by compliance") == "compliance_hold"
    assert by_words("We missed the cut-off") == "missed_cut_off"
    assert by_words("Hello there") == "unclear"
    assert read_reply("anything", NameMask([]), _client({"a": 200}, []))[0] == "sent"
    assert read_reply("it was not sent", NameMask([]), _client({"a": 401}, [])) == ("not_sent", "keywords")


def test_field_names_become_plain_words():
    good, _ = check_claims([{"text": "still_missing is $6M", "records": ["FL-3"]}], {"FL-3": {"still_missing": "$6M"}})
    assert good[0]["text"] == "still missing is $6M"
