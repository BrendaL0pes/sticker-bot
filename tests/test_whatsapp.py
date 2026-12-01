import httpx
import pytest

from app.config import Settings
from app.whatsapp import WhatsAppAPIError, WhatsAppClient, WhatsAppConfigurationError


def settings(**overrides) -> Settings:
    values = {
        "verify_token": "verify-test",
        "app_secret": "secret-test",
        "whatsapp_token": "access-test",
        "phone_number_id": "123456",
        "graph_api_version": "v99.0",
        "_env_file": None,
    }
    values.update(overrides)
    return Settings(**values)


def test_client_requires_whatsapp_token():
    with pytest.raises(WhatsAppConfigurationError, match="WHATSAPP_TOKEN"):
        WhatsAppClient(settings(whatsapp_token=""))


def test_download_media_uses_authenticated_api_and_checks_host():
    requests = []

    def respond(request):
        requests.append(request)
        if request.url.host == "graph.facebook.com":
            return httpx.Response(
                200,
                json={
                    "url": "https://lookaside.fbsbx.com/media",
                    "mime_type": "image/png",
                },
            )
        return httpx.Response(200, content=b"image-data")

    client = WhatsAppClient(settings())
    client._client.close()
    client._client = httpx.Client(
        headers={"Authorization": "Bearer access-test"},
        transport=httpx.MockTransport(respond),
    )
    try:
        data, mime_type = client.download_media("media-1")
    finally:
        client._client.close()

    assert data == b"image-data"
    assert mime_type == "image/png"
    assert requests[0].url.path.endswith("/media-1")
    assert requests[0].headers["authorization"] == "Bearer access-test"
    assert requests[1].url.host == "lookaside.fbsbx.com"


def test_download_media_rejects_untrusted_url():
    client = WhatsAppClient(settings())
    client._client.close()
    client._client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"url": "https://attacker.example/file"})
        )
    )
    try:
        with pytest.raises(WhatsAppAPIError, match="não confiável"):
            client.download_media("media-1")
    finally:
        client._client.close()


def test_send_sticker_uploads_webp_then_sends_media_id():
    requests = []

    def respond(request):
        requests.append(request)
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "uploaded-media"})
        return httpx.Response(200, json={"messages": [{"id": "sent-message"}]})

    client = WhatsAppClient(settings())
    client._client.close()
    client._client = httpx.Client(transport=httpx.MockTransport(respond))
    try:
        media_id = client.upload_sticker(b"webp-data")
        client.send_sticker("555500000000", media_id)
    finally:
        client._client.close()

    assert media_id == "uploaded-media"
    assert requests[0].url.path == "/v99.0/123456/media"
    assert b"image/webp" in requests[0].read()
    assert requests[1].url.path == "/v99.0/123456/messages"
    assert b'"type":"sticker"' in requests[1].read()
    assert b'"id":"uploaded-media"' in requests[1].read()
