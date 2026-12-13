import io

from PIL import Image

from modules.m02_photo_hazards.imaging import downscale


def _png(size):
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 100, 50)).save(buf, "PNG")
    return buf.getvalue()


def test_downscale_limits_longest_side_and_outputs_jpeg():
    out = downscale(_png((3000, 1500)), max_side=1024)
    img = Image.open(io.BytesIO(out))
    assert img.format == "JPEG"
    assert img.size == (1024, 512)  # aspect ratio kept


def test_downscale_portrait_and_small_image_not_enlarged():
    assert Image.open(io.BytesIO(downscale(_png((500, 2000)), max_side=1000))).size == (250, 1000)
    assert Image.open(io.BytesIO(downscale(_png((300, 200)), max_side=1024))).size == (300, 200)


def test_downscale_handles_alpha_and_rejects_garbage():
    import pytest
    buf = io.BytesIO()
    Image.new("RGBA", (50, 50), (1, 2, 3, 0)).save(buf, "PNG")
    assert Image.open(io.BytesIO(downscale(buf.getvalue()))).format == "JPEG"
    with pytest.raises(ValueError):
        downscale(b"not an image")
