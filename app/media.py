import io
import shutil
import subprocess
import tempfile
import textwrap
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

STATIC_STICKER_LIMIT = 100_000
ANIMATED_STICKER_LIMIT = 500_000
MAX_INPUT_BYTES = 20_000_000
MAX_IMAGE_PIXELS = 40_000_000
MAX_ANIMATION_SECONDS = 10
FRAME_RATE = 10
CANVAS_SIZE = 512


class MediaProcessingError(ValueError):
    pass


@lru_cache(maxsize=1)
def _rembg_session():
    from rembg import new_session

    return new_session()


def _load_image(data: bytes) -> Image.Image:
    if not data:
        raise MediaProcessingError("O arquivo recebido está vazio.")
    if len(data) > MAX_INPUT_BYTES:
        raise MediaProcessingError("A imagem ultrapassa o limite de 20 MB.")
    try:
        with Image.open(io.BytesIO(data)) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise MediaProcessingError("A imagem tem resolução acima do limite.")
            if getattr(source, "is_animated", False):
                raise MediaProcessingError("Use o processamento animado para GIFs.")
            source.load()
            return ImageOps.exif_transpose(source).convert("RGBA")
    except MediaProcessingError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise MediaProcessingError("Não foi possível abrir a imagem.") from exc


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _draw_caption(image: Image.Image, text: str | None) -> Image.Image:
    if not text:
        return image
    text = text.strip()
    if not text:
        return image
    if len(text) > 200:
        raise MediaProcessingError("O texto pode ter no máximo 200 caracteres.")

    lines = []
    for paragraph in text.splitlines():
        lines.extend(textwrap.wrap(paragraph, width=24) or [""])
    caption = "\n".join(lines)
    draw = ImageDraw.Draw(image)
    font = _font(40)
    while font.size > 16:
        bounds = draw.multiline_textbbox((0, 0), caption, font=font, stroke_width=3, spacing=4)
        if bounds[2] - bounds[0] <= 472 and bounds[3] - bounds[1] <= 180:
            break
        font = _font(font.size - 2)
    bounds = draw.multiline_textbbox((0, 0), caption, font=font, stroke_width=3, spacing=4)
    x = (CANVAS_SIZE - (bounds[2] - bounds[0])) / 2 - bounds[0]
    y = CANVAS_SIZE - (bounds[3] - bounds[1]) - 24 - bounds[1]
    draw.multiline_text(
        (x, y),
        caption,
        font=font,
        fill="white",
        stroke_width=3,
        stroke_fill="black",
        spacing=4,
        align="center",
    )
    return image


def _fit_canvas(image: Image.Image, size: int = CANVAS_SIZE) -> Image.Image:
    image.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(image, ((size - image.width) // 2, (size - image.height) // 2))
    return canvas


def process_static_image(data: bytes, caption: str | None = None) -> bytes:
    image = _load_image(data)
    try:
        from rembg import remove

        image = remove(image, session=_rembg_session())
    except ImportError as exc:
        raise MediaProcessingError("A dependência rembg não está instalada.") from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise MediaProcessingError("Não foi possível remover o fundo da imagem.") from exc

    if not isinstance(image, Image.Image):
        raise MediaProcessingError("O removedor de fundo retornou um formato inválido.")
    output = _draw_caption(_fit_canvas(image.convert("RGBA")), caption)
    for quality in (90, 80, 70, 60, 50, 40, 30):
        buffer = io.BytesIO()
        output.save(buffer, format="WEBP", quality=quality, method=6)
        encoded = buffer.getvalue()
        if len(encoded) <= STATIC_STICKER_LIMIT:
            return encoded
    raise MediaProcessingError("A figurinha estática não coube no limite de 100 KB.")


def _find_executable(configured_path: str, executable: str) -> str | None:
    configured = Path(configured_path)
    if configured.is_file():
        candidate = configured.with_name(executable + configured.suffix)
        return str(candidate) if candidate.is_file() else None
    return shutil.which(executable)


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError as exc:
        raise MediaProcessingError("FFmpeg/FFprobe não foi encontrado.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaProcessingError("O processamento do vídeo excedeu o tempo limite.") from exc
    except subprocess.CalledProcessError as exc:
        raise MediaProcessingError("Não foi possível converter o GIF ou vídeo.") from exc


def _probe_duration(ffprobe: str, source: Path) -> float:
    result = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(source),
        ],
        timeout=15,
    )
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise MediaProcessingError("Não foi possível identificar a duração da animação.") from exc
    if duration <= 0 or duration > MAX_ANIMATION_SECONDS:
        raise MediaProcessingError("A animação deve ter duração entre 0 e 10 segundos.")
    return duration


def _extract_frames(ffmpeg: str, source: Path, frame_dir: Path) -> None:
    _run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-t",
            str(MAX_ANIMATION_SECONDS),
            "-vf",
            (
                f"fps={FRAME_RATE},"
                "scale=512:512:force_original_aspect_ratio=decrease:flags=lanczos,"
                "pad=512:512:(ow-iw)/2:(oh-ih)/2:color=black@0.0,"
                "format=rgba"
            ),
            "-fps_mode",
            "passthrough",
            str(frame_dir / "frame-%04d.png"),
        ],
        timeout=30,
    )


def _read_frames(frame_dir: Path) -> list[Image.Image]:
    frame_paths = sorted(frame_dir.glob("frame-*.png"))
    if not frame_paths or len(frame_paths) > MAX_ANIMATION_SECONDS * FRAME_RATE + 1:
        raise MediaProcessingError("A animação não contém uma quantidade válida de quadros.")
    try:
        frames = []
        for path in frame_paths:
            with Image.open(path) as frame:
                frames.append(frame.convert("RGBA"))
        return frames
    except OSError as exc:
        raise MediaProcessingError("Não foi possível ler os quadros da animação.") from exc


def _encode_candidate(
    frames: list[Image.Image],
    caption: str | None,
    stride: int,
    size: int,
    quality: int,
) -> bytes:
    output_frames = [
        _draw_caption(_fit_canvas(frame.copy(), size), caption)
        for frame in frames[::stride]
    ]
    buffer = io.BytesIO()
    output_frames[0].save(
        buffer,
        format="WEBP",
        save_all=True,
        append_images=output_frames[1:],
        duration=round(1000 * stride / FRAME_RATE),
        loop=0,
        quality=quality,
        method=6,
    )
    return buffer.getvalue()


def _encode_animation(
    frames: list[Image.Image],
    caption: str | None,
    max_bytes: int,
) -> bytes:
    for stride in (1, 2, 3, 4):
        for size in (512, 384, 320):
            for quality in (75, 60, 45, 30):
                encoded = _encode_candidate(frames, caption, stride, size, quality)
                if len(encoded) <= max_bytes:
                    return encoded
    raise MediaProcessingError("A animação não coube no limite de 500 KB.")


def process_animation(
    data: bytes,
    caption: str | None = None,
    ffmpeg_path: str = "ffmpeg",
    max_bytes: int = ANIMATED_STICKER_LIMIT,
) -> bytes:
    if not data:
        raise MediaProcessingError("O arquivo recebido está vazio.")
    if len(data) > MAX_INPUT_BYTES:
        raise MediaProcessingError("O arquivo ultrapassa o limite de 20 MB.")
    ffmpeg = _find_executable(ffmpeg_path, "ffmpeg")
    ffprobe = _find_executable(ffmpeg_path, "ffprobe")
    if not ffmpeg or not ffprobe:
        raise MediaProcessingError("Instale FFmpeg e FFprobe e adicione-os ao PATH.")

    suffix = ".gif" if data.startswith((b"GIF87a", b"GIF89a")) else ".mp4"
    with tempfile.TemporaryDirectory(prefix="sticker-bot-") as temp_dir:
        root = Path(temp_dir)
        source = root / f"input{suffix}"
        frame_dir = root / "frames"
        frame_dir.mkdir()
        source.write_bytes(data)
        _probe_duration(ffprobe, source)
        _extract_frames(ffmpeg, source, frame_dir)
        return _encode_animation(_read_frames(frame_dir), caption, max_bytes)
