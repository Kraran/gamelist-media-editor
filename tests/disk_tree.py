"""Pictures that are heavy on disk, for the disk-space cleanup tests (generated, a few seconds)."""
import io
import random


def photo(size=(1600, 1200), seed=1, alpha=False):
    """A photograph-like picture: smooth colour fields plus a little noise (many colours,
    a big PNG, a small JPEG). ``alpha``: RGBA with a transparent corner."""
    from PIL import Image
    rng = random.Random(seed)
    w, h = size
    coarse = Image.frombytes("RGB", (24, 18), bytes(rng.randrange(256) for _ in range(24 * 18 * 3)))
    im = coarse.resize(size, Image.Resampling.BICUBIC)
    noise = Image.frombytes("RGB", (w // 4, h // 4), bytes(rng.randrange(256) for _ in range((w // 4) * (h // 4) * 3)))
    im = Image.blend(im, noise.resize(size, Image.Resampling.NEAREST), 0.12)
    if alpha:
        im = im.convert("RGBA")
        im.paste((0, 0, 0, 0), (0, 0, w // 2, h // 3))
    return im


def save(im, path, fmt=None, **kw):
    path = str(path)
    im.save(path, fmt, **kw) if fmt else im.save(path, **kw)
    return path


def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


_cache = {}


def picture_file(path, size, seed, fmt="PNG", alpha=False, **kw):
    """Write ``photo(...)`` to ``path``; the encoded bytes are made once per test run."""
    key = (size, seed, fmt, alpha, tuple(sorted(kw.items())))
    if key not in _cache:
        buf = io.BytesIO()
        photo(size, seed, alpha).save(buf, fmt, **kw)
        _cache[key] = buf.getvalue()
    with open(str(path), "wb") as f:
        f.write(_cache[key])
    return str(path)
