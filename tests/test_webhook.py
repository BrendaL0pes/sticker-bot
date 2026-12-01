import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app import webhook
from app.config import Settings, get_settings
from app.main import app

SECRET = "segredo-de-teste"
VERIFY = "meu-token"


@pytest.fixture
def client():
    app.dependency_overrides[get_settings] = lambda: Settings(
        verify_token=VERIFY, app_secret=SECRET, _env_file=None
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def signed(payload: dict) -> tuple[bytes, dict]:
    body = json.dumps(payload).encode()
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return body, {"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"}


def event(**value) -> dict:
    return {"entry": [{"changes": [{"value": value}]}]}


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_verificacao_com_token_correto_devolve_o_challenge(client):
    r = client.get(
        "/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": VERIFY, "hub.challenge": "12345"},
    )
    assert r.status_code == 200
    assert r.text == "12345"


def test_verificacao_com_token_errado_e_recusada(client):
    r = client.get(
        "/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "outro", "hub.challenge": "12345"},
    )
    assert r.status_code == 403


def test_verificacao_sem_parametros_e_recusada(client):
    assert client.get("/webhook").status_code == 403


def test_post_com_assinatura_valida_e_aceito(client):
    body, headers = signed(event(messages=[]))
    assert client.post("/webhook", content=body, headers=headers).status_code == 200


def test_post_com_assinatura_invalida_recebe_403(client):
    body, headers = signed(event(messages=[]))
    headers["X-Hub-Signature-256"] = "sha256=" + "0" * 64
    assert client.post("/webhook", content=body, headers=headers).status_code == 403


def test_post_sem_assinatura_recebe_403(client):
    body, headers = signed(event(messages=[]))
    del headers["X-Hub-Signature-256"]
    assert client.post("/webhook", content=body, headers=headers).status_code == 403


def test_post_com_json_invalido_recebe_400(client):
    body = b"nao e json"
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    r = client.post("/webhook", content=body, headers={"X-Hub-Signature-256": f"sha256={digest}"})
    assert r.status_code == 400


def test_mensagem_de_imagem_chega_ao_handler(client, monkeypatch):
    recebidas = []
    monkeypatch.setattr(webhook, "handle_message", recebidas.append)
    msg = {"from": "5555996754454", "id": "wamid.X", "type": "image", "image": {"id": "123"}}
    body, headers = signed(event(messages=[msg]))
    assert client.post("/webhook", content=body, headers=headers).status_code == 200
    assert recebidas == [msg]


def test_evento_de_status_nao_chama_o_handler(client, monkeypatch):
    recebidas = []
    monkeypatch.setattr(webhook, "handle_message", recebidas.append)
    status = {"id": "wamid.X", "status": "failed", "recipient_id": "5555996754454", "errors": [{"code": 131026}]}
    body, headers = signed(event(statuses=[status]))
    assert client.post("/webhook", content=body, headers=headers).status_code == 200
    assert recebidas == []


def test_extract_messages_ignora_payload_vazio():
    assert list(webhook.extract_messages({})) == []


def test_mask_phone_mostra_so_o_final():
    assert webhook.mask_phone("5555996754454") == "***4454"
    assert webhook.mask_phone("") == "?"
