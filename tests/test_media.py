import io
import sys
import types

import pytest
from PIL import Image

from app.media import (
    ANIMATED_STICKER_LIMIT,
    STATIC_STICKER_LIMIT,
    MediaProcessingError,
    process_animation,
    process_static_image,
)


def png_bytes() -> bytes:
    image = Image.new("RGB", (32, 24), "red")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_process_static_image_returns_webp_512_with_background_removal(monkeypatch):
    calls = []
    rembg = types.ModuleType("rembg")

    def remove(image, session=None):
        calls.append(image)
        image.putpixel((0, 0), (0, 0, 0, 0))
        return image

    rembg.new_session = lambda: object()
    rembg.remove = remove
    monkeypatch.setitem(sys.modules, "rembg", rembg)

    result = process_static_image(png_bytes(), "bom dia")

    with Image.open(io.BytesIO(result)) as output:
        assert output.format == "WEBP"
        assert output.size == (512, 512)
        assert output.mode == "RGBA"
        assert output.getpixel((0, 0))[3] == 0
    assert calls
    assert len(result) <= STATIC_STICKER_LIMIT


def test_process_static_image_rejects_non_image():
    with pytest.raises(MediaProcessingError, match="abrir a imagem"):
        process_static_image(b"conteudo invalido")


def test_process_static_image_rejects_long_caption(monkeypatch):
    rembg = types.ModuleType("rembg")
    rembg.new_session = lambda: object()
    rembg.remove = lambda image, session=None: image
    monkeypatch.setitem(sys.modules, "rembg", rembg)

    with pytest.raises(MediaProcessingError, match="200 caracteres"):
        process_static_image(png_bytes(), "a" * 201)


def test_process_animation_reports_missing_ffmpeg(monkeypatch):
    monkeypatch.setattr("app.media._find_executable", lambda *_: None)
    with pytest.raises(MediaProcessingError, match="FFmpeg e FFprobe"):
        process_animation(b"gif")


def test_animated_sticker_limit_is_500_kb():
    assert ANIMATED_STICKER_LIMIT == 500_000
