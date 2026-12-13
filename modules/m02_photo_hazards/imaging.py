"""Downscale a photo before it goes to any LLM (smaller upload, lower cost)."""
import io

from PIL import Image, UnidentifiedImageError

DEFAULT_MAX_SIDE = 1024


def downscale(data: bytes, max_side: int = DEFAULT_MAX_SIDE, quality: int = 85) -> bytes:
    """Return JPEG bytes whose longest side is at most max_side (never enlarges)."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError("Not a readable image file") from e
    img = img.convert("RGB")  # JPEG has no alpha
    longest = max(img.size)
    if longest > max_side:
        scale = max_side / longest
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                         Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality)
    return out.getvalue()
