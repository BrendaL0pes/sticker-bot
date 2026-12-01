import logging

from .config import get_settings
from .media import MediaProcessingError, process_animation, process_static_image
from .utils import mask_phone
from .whatsapp import (
    WhatsAppAPIError,
    WhatsAppClient,
    WhatsAppConfigurationError,
)

log = logging.getLogger("bot")
TEXT_COMMAND = "!texto"


def _caption_text(message: dict) -> tuple[str | None, str | None]:
    media = message.get(message.get("type"), {})
    caption = media.get("caption", "") if isinstance(media, dict) else ""
    if not caption.startswith(TEXT_COMMAND):
        return None, None
    if caption == TEXT_COMMAND:
        return None, "Use a legenda !texto seguida do texto para colocar na figurinha."
    if not caption.startswith(f"{TEXT_COMMAND} "):
        return None, "Comando inválido. Use: !texto sua frase"
    text = caption.removeprefix(f"{TEXT_COMMAND} ").strip()
    if not text:
        return None, "Escreva o texto depois de !texto."
    return text, None


def handle_message(message: dict) -> None:
    message_type = message.get("type")
    if message_type == "text":
        _handle_text_message(message)
        return
    if message_type not in ("image", "video"):
        log.info("mensagem ignorada tipo=%s de=%s", message_type, mask_phone(message.get("from", "")))
        return
    _handle_media_message(message, message_type)


def _handle_text_message(message: dict) -> None:
    recipient = message.get("from", "")
    body = message.get("text", {}).get("body", "")
    if isinstance(body, str) and body.startswith(TEXT_COMMAND):
        _send_reply(
            recipient,
            "Para criar uma figurinha com texto, envie uma imagem ou vídeo com a legenda "
            "`!texto sua frase`.",
        )
        return
    log.info("mensagem ignorada tipo=text de=%s", mask_phone(recipient))


def _handle_media_message(message: dict, message_type: str) -> None:
    recipient = message.get("from", "")
    media = message.get(message_type, {})
    media_id = media.get("id") if isinstance(media, dict) else None
    if not isinstance(media_id, str) or not media_id:
        log.warning("mídia sem ID de=%s", mask_phone(recipient))
        return

    text, command_error = _caption_text(message)
    if command_error:
        log.warning("comando inválido de=%s: %s", mask_phone(recipient), command_error)
        _send_reply(recipient, command_error)
        return

    try:
        settings = get_settings()
        with WhatsAppClient(settings) as whatsapp:
            data, mime_type = whatsapp.download_media(media_id)
            is_gif = data.startswith((b"GIF87a", b"GIF89a")) or mime_type == "image/gif"
            if message_type == "video" or is_gif:
                sticker = process_animation(
                    data,
                    text,
                    ffmpeg_path=settings.ffmpeg_path,
                )
            else:
                sticker = process_static_image(data, text)
            uploaded_id = whatsapp.upload_sticker(sticker)
            whatsapp.send_sticker(recipient, uploaded_id)
        log.info("figurinha enviada para=%s id=%s", mask_phone(recipient), message.get("id"))
    except (MediaProcessingError, WhatsAppAPIError, WhatsAppConfigurationError) as exc:
        log.error("falha ao processar mídia de=%s: %s", mask_phone(recipient), exc)
        if isinstance(exc, MediaProcessingError):
            _send_reply(recipient, str(exc))


def _send_reply(recipient: str, text: str) -> None:
    try:
        with WhatsAppClient(get_settings()) as whatsapp:
            whatsapp.send_text(recipient, text)
    except (WhatsAppAPIError, WhatsAppConfigurationError) as exc:
        log.error("não foi possível enviar resposta para=%s: %s", mask_phone(recipient), exc)
