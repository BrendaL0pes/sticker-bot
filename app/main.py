import logging
import re

from fastapi import FastAPI

from .webhook import router

VERIFY_TOKEN_QUERY = re.compile(r"([?&]hub\.verify_token=)[^&\s]*", re.IGNORECASE)


class WebhookAccessLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.name == "uvicorn.access" and isinstance(record.args, tuple) and len(record.args) > 2:
            args = list(record.args)
            if isinstance(args[2], str):
                args[2] = VERIFY_TOKEN_QUERY.sub(r"\1[REDACTED]", args[2])
                record.args = tuple(args)
        return True


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logging.getLogger("uvicorn.access").addFilter(WebhookAccessLogFilter())

app = FastAPI(title="sticker-bot")
app.include_router(router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
