from collections.abc import Iterator
from urllib.parse import urlparse

import httpx

from .config import Settings
from .media import MAX_INPUT_BYTES


class WhatsAppAPIError(RuntimeError):
    pass


class WhatsAppConfigurationError(RuntimeError):
    pass


class WhatsAppClient:
    def __init__(self, settings: Settings) -> None:
        if not settings.whatsapp_token:
            raise WhatsAppConfigurationError("WHATSAPP_TOKEN não foi configurado.")
        if not settings.phone_number_id or not settings.graph_api_version:
            raise WhatsAppConfigurationError(
                "PHONE_NUMBER_ID e GRAPH_API_VERSION precisam estar configurados."
            )
        self._base_url = f"https://graph.facebook.com/{settings.graph_api_version}"
        self._phone_number_id = settings.phone_number_id
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {settings.whatsapp_token}"},
            timeout=httpx.Timeout(30, connect=10),
            follow_redirects=False,
        )

    def __enter__(self) -> "WhatsAppClient":
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def _request(self, method: str, path: str, **kwargs: object) -> dict:
        try:
            response = self._client.request(method, f"{self._base_url}/{path}", **kwargs)
        except httpx.HTTPError as exc:
            raise WhatsAppAPIError("Falha de conexão com a API do WhatsApp.") from exc
        if not response.is_success:
            raise WhatsAppAPIError(f"A API do WhatsApp respondeu HTTP {response.status_code}.")
        try:
            result = response.json()
        except ValueError as exc:
            raise WhatsAppAPIError("A API do WhatsApp retornou uma resposta inválida.") from exc
        if not isinstance(result, dict):
            raise WhatsAppAPIError("A API do WhatsApp retornou uma resposta inválida.")
        return result

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        metadata = self._request("GET", media_id)
        media_url = metadata.get("url")
        mime_type = metadata.get("mime_type", "application/octet-stream")
        if not isinstance(media_url, str):
            raise WhatsAppAPIError("A API não retornou a URL da mídia.")
        parsed_url = urlparse(media_url)
        allowed_hosts = ("facebook.com", "fbcdn.net", "fbsbx.com")
        if (
            parsed_url.scheme != "https"
            or not parsed_url.hostname
            or not any(
                parsed_url.hostname == host or parsed_url.hostname.endswith(f".{host}")
                for host in allowed_hosts
            )
        ):
            raise WhatsAppAPIError("A API retornou uma URL de mídia não confiável.")
        try:
            with self._client.stream("GET", media_url) as response:
                if not response.is_success:
                    raise WhatsAppAPIError(
                        f"Não foi possível baixar a mídia (HTTP {response.status_code})."
                    )
                length = response.headers.get("Content-Length")
                if length and int(length) > MAX_INPUT_BYTES:
                    raise WhatsAppAPIError("A mídia ultrapassa o limite de 20 MB.")
                chunks: Iterator[bytes] = response.iter_bytes()
                data = bytearray()
                for chunk in chunks:
                    data.extend(chunk)
                    if len(data) > MAX_INPUT_BYTES:
                        raise WhatsAppAPIError("A mídia ultrapassa o limite de 20 MB.")
        except httpx.HTTPError as exc:
            raise WhatsAppAPIError("Falha ao baixar a mídia do WhatsApp.") from exc
        return bytes(data), str(mime_type)

    def upload_sticker(self, sticker: bytes) -> str:
        result = self._request(
            "POST",
            f"{self._phone_number_id}/media",
            data={"messaging_product": "whatsapp"},
            files={"file": ("sticker.webp", sticker, "image/webp")},
        )
        media_id = result.get("id")
        if not isinstance(media_id, str):
            raise WhatsAppAPIError("O upload não retornou o ID da figurinha.")
        return media_id

    def send_sticker(self, recipient: str, media_id: str) -> None:
        self._request(
            "POST",
            f"{self._phone_number_id}/messages",
            json={
                "messaging_product": "whatsapp",
                "to": recipient,
                "type": "sticker",
                "sticker": {"id": media_id},
            },
        )

    def send_text(self, recipient: str, text: str) -> None:
        self._request(
            "POST",
            f"{self._phone_number_id}/messages",
            json={
                "messaging_product": "whatsapp",
                "to": recipient,
                "type": "text",
                "text": {"body": text},
            },
        )
