import logging

from app.main import WebhookAccessLogFilter


def test_webhook_verification_token_is_redacted_from_access_logs():
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='%s - "%s %s HTTP/%s" %d',
        args=(
            "127.0.0.1",
            "GET",
            "/webhook?hub.mode=subscribe&hub.verify_token=secret-value&hub.challenge=123",
            "1.1",
            200,
        ),
        exc_info=None,
    )

    assert WebhookAccessLogFilter().filter(record)
    assert "secret-value" not in record.getMessage()
    assert "[REDACTED]" in record.getMessage()
