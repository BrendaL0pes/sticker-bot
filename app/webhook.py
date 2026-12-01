import hashlib
import hmac
import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response

from .config import Settings, get_settings
from .bot import handle_message as process_message
from .utils import mask_phone

log = logging.getLogger("webhook")
router = APIRouter()


def is_valid_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """Confere o header X-Hub-Signature-256 (HMAC-SHA256 do corpo bruto)."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.removeprefix("sha256=").encode())


def _values(payload: dict) -> Iterator[dict]:
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            yield change.get("value", {})


def extract_messages(payload: dict) -> Iterator[dict]:
    """Mensagens recebidas (value.messages). Eventos de status não entram aqui."""
    for value in _values(payload):
        yield from value.get("messages", [])


def extract_statuses(payload: dict) -> Iterator[dict]:
    """Atualizações de status das mensagens que você enviou (value.statuses)."""
    for value in _values(payload):
        yield from value.get("statuses", [])


def handle_message(message: dict) -> None:
    process_message(message)


@router.get(
    "/webhook",
    responses={403: {"description": "Token de verificação inválido."}},
)
def verify(
    mode: str | None = Query(None, alias="hub.mode"),
    token: str | None = Query(None, alias="hub.verify_token"),
    challenge: str | None = Query(None, alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Verificação feita pela Meta quando você cadastra a URL de callback."""
    if (
        mode == "subscribe"
        and token is not None
        and challenge is not None
        and hmac.compare_digest(token.encode(), settings.verify_token.encode())
    ):
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="verificação recusada")


@router.post(
    "/webhook",
    responses={
        400: {"description": "O corpo da solicitação não contém JSON válido."},
        403: {"description": "Assinatura inválida."},
    },
)
async def receive(
    request: Request,
    background: BackgroundTasks,
    settings: Settings = Depends(get_settings),
) -> dict:
    body = await request.body()  # corpo bruto: a assinatura é calculada sobre ele
    if not is_valid_signature(settings.app_secret, body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=403, detail="assinatura inválida")

    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="JSON inválido")

    if settings.log_payloads:
        log.info("payload: %s", json.dumps(payload, ensure_ascii=False))

    for status in extract_statuses(payload):
        # Se uma mensagem não chegou, o motivo costuma estar em "errors" aqui.
        log.info(
            "status id=%s status=%s para=%s erros=%s",
            status.get("id"),
            status.get("status"),
            mask_phone(status.get("recipient_id", "")),
            status.get("errors"),
        )

    for message in extract_messages(payload):
        background.add_task(handle_message, message)

    return {"status": "ok"}
