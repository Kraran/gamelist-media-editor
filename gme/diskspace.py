"""Disk-space cleanup (Actions › Disk-space cleanup).

GET  /api/disk/options          {"options", "defaults", "fields"}: the saved settings
POST /api/disk/scan             {"options": {...}} the report as a background job
                                (progress, Stop: gme.jobs) → {"job": {...}}
POST /api/disk/preview          {"path", "options"} one file optimized in memory:
                                before / after sizes and the "after" picture
POST /api/disk/apply            {"job", "paths": [...]} optimizes the listed files of
                                the reviewed scan, as a background job → {"job": {...}}
POST /api/disk/unused           {"job", "paths", "mode"} unused media: the health
                                check's choice (quarantine / trash / delete)

The report of a system holds:

* the size of the media by type (a media tag, or "unused"), the biggest files,
  and what the unused media weigh (``health.scan``: one rule for "unused");
* the oversized images: a picture is listed when it is larger than the target
  of its media type (``max``: width × height, aspect kept), or heavier than
  ``min_size_kb``, *and* optimizing it really saves something (at least
  ``min_saving_pct`` %% and 10 KiB). The "after" size is the real one: the picture
  is optimized in memory during the scan. Videos, manuals and music are only
  counted (no transcoding).

How a picture is optimized (``optimize_image``): it is resized to fit the
target, never enlarged; then PNG is saved again with the best lossless
compression (optionally reduced to 256 colours), JPEG and WebP at the chosen
quality. With "convert", a PNG that is a photograph (many colours) and fully
opaque may become a JPEG when that is clearly smaller; a picture with
transparency, and the media made to be transparent (marquee, wheel, bezel,
cartridge, 3D box), are never converted. BMP becomes PNG (lossless). Animated
files are left alone.

Safety: the original of every changed file is copied into a batch of the
quarantine (``.gme-trash/<batch>/``, the health check's) with a manifest, and the
new file replaces it atomically (also on a network share). The gamelist is only
written when an extension changed (its paths follow, one dated backup, one undo
step); ES-DE finds media by name, nothing to write. Restoring the batch (Health
check › Quarantine, or here) puts the originals and the old paths back. Space is
really freed when the batch is emptied. The apply job can be stopped: what is
done stays done and is listed.
"""

import io
import json
import os
import shutil
import threading
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import Blueprint, jsonify, request

from gme import fsutil, health, history, jobs, mediacheck, xml_store
from gme.http import api_err
from gme.i18n import st
from gme.log import log
from gme.media import AUDIO_EXTS
from gme.paths import APP_DIR
from gme.xml_store import MEDIA_DIRS, load_xml, require_gamelist

bp = Blueprint("diskspace", __name__)

OPTIONS_FILE = os.path.join(APP_DIR, "disk_cleanup.json")
_lock = threading.Lock()

IMAGE_FIELDS = tuple(f for f in MEDIA_DIRS if f not in ("video", "manual", "music"))
# Pictures GME can rewrite; GIF (often animated) and the rest are only counted.
OPT_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
VIDEO_EXTS = (".mp4", ".webm", ".avi", ".mkv", ".mov", ".m4v", ".wmv")
# Media made to be transparent: never turned into a JPEG
NO_JPEG = ("marquee", "wheel", "bezel", "cartridge", "boxart")
MIN_SAVING_BYTES = 10 * 1024
WORKERS = 4
MAX_ROWS = 5000
MAX_UNUSED_ROWS = 20000
TOP_FILES = 20
PNG_MODES = ("lossless", "quantize")
FORMAT_OF_EXT = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP", ".bmp": "BMP"}

DEFAULT_MAX = {                      # width, height (pixels) of the box a picture must fit
    "image": [1280, 1280], "titleshot": [1280, 1280], "thumbnail": [800, 800], "boxart": [800, 800],
    "boxback": [800, 800], "cartridge": [512, 512], "marquee": [1024, 512], "wheel": [1024, 512],
    "fanart": [1920, 1080], "mix": [1024, 1024], "map": [1920, 1080], "bezel": [1920, 1080],
}
DEFAULTS = {
    "max": DEFAULT_MAX,
    "min_size_kb": 1024,             # heavier than this: looked at, whatever its dimensions
    "resize": True,
    "png": "lossless",               # "quantize": also try 256 colours (lossy)
    "quality": 85,                   # JPEG and WebP
    "convert": False,                # opaque PNG photographs → JPEG
    "min_saving_pct": 10,
}


def clean_options(raw):
    """The options of a request or of the file, always complete and valid."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"max": {k: list(v) for k, v in DEFAULT_MAX.items()}}
    for field, box in (raw.get("max") or {}).items() if isinstance(raw.get("max"), dict) else ():
        if field in out["max"] and isinstance(box, (list, tuple)) and len(box) == 2 \
                and all(isinstance(n, int) and not isinstance(n, bool) and 64 <= n <= 16384 for n in box):
            out["max"][field] = list(box)

    def num(key, low, high):
        v = raw.get(key)
        return v if isinstance(v, int) and not isinstance(v, bool) and low <= v <= high else DEFAULTS[key]

    out["min_size_kb"] = num("min_size_kb", 16, 1024 * 1024)
    out["quality"] = num("quality", 40, 98)
    out["min_saving_pct"] = num("min_saving_pct", 1, 90)
    for key in ("resize", "convert"):
        out[key] = raw[key] if isinstance(raw.get(key), bool) else DEFAULTS[key]
    out["png"] = raw["png"] if raw.get("png") in PNG_MODES else DEFAULTS["png"]
    return out


def load_options():
    try:
        with open(OPTIONS_FILE, encoding="utf-8") as f:
            return clean_options(json.load(f))
    except (OSError, ValueError):
        return clean_options({})


def save_options(options):
    with _lock:
        try:
            fsutil.atomic_write(OPTIONS_FILE, json.dumps(options, indent=1).encode("utf-8"))
        except OSError as e:
            log.warning("Could not save the disk cleanup options (%s)", e)


# --- sizes by type (also fed to the multi-system overview) -------------------------


def kind_of(name):
    ext = os.path.splitext(name)[1].lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext == ".pdf":
        return "manual"
    if ext in AUDIO_EXTS:
        return "audio"
    return "image"


class Usage:
    """Bytes of the media files of a folder, by kind, and how many are heavy."""

    def __init__(self, heavy_kb=None):
        self.bytes = 0
        self.files = 0
        self.by_kind = {}
        self.heavy = 0
        self.heavy_bytes = 0
        self.heavy_limit = (heavy_kb or DEFAULTS["min_size_kb"]) * 1024

    def add(self, name, size):
        self.bytes += size
        self.files += 1
        kind = kind_of(name)
        self.by_kind[kind] = self.by_kind.get(kind, 0) + size
        if kind == "image" and os.path.splitext(name)[1].lower() in OPT_EXTS and size > self.heavy_limit:
            self.heavy += 1
            self.heavy_bytes += size

    def public(self):
        return {"disk_bytes": self.bytes, "disk_files": self.files, "disk_by_kind": dict(self.by_kind),
                "heavy_images": self.heavy, "heavy_bytes": self.heavy_bytes}


# --- optimizing one picture --------------------------------------------------------


class Result:
    def __init__(self, data, ext, width, height, lossy, resized, converted):
        self.data, self.ext = data, ext
        self.width, self.height = width, height
        self.lossy, self.resized, self.converted = lossy, resized, converted

    @property
    def size(self):
        return len(self.data)


def _alpha(im):
    """``"none"``, ``"opaque"`` (an alpha channel that hides nothing) or ``"alpha"``."""
    mode = im.mode
    if mode == "P" and "transparency" in im.info or mode in ("RGB", "L") and "transparency" in im.info:
        im = im.convert("RGBA")
        mode = "RGBA"
    if mode not in ("RGBA", "LA", "PA"):
        return "none"
    band = im.convert("RGBA").getchannel("A")
    return "opaque" if band.getextrema()[0] == 255 else "alpha"


def _plain(im):
    """The picture in a mode every encoder takes (None: not worth touching)."""
    if im.mode in ("RGB", "RGBA", "L", "LA"):
        return im
    if im.mode == "P":
        return im.convert("RGBA" if "transparency" in im.info else "RGB")
    if im.mode == "PA":
        return im.convert("RGBA")
    if im.mode == "1":
        return im.convert("L")
    if im.mode == "CMYK":
        return im.convert("RGB")
    return None                                  # 16-bit, float…: left alone


def _encode(im, fmt, **kw):
    buf = io.BytesIO()
    im.save(buf, fmt, **kw)
    return buf.getvalue()


def _photographic(im):
    """Many colours: a photograph or a scrape, not flat artwork (which stays PNG)."""
    small = im.convert("RGB")
    small.thumbnail((128, 128))
    return len(small.getcolors(maxcolors=128 * 128) or ()) > 1200


def optimize_image(full, box, opt, field="image", can_convert=True):
    """The optimized picture of file ``full`` as a ``Result``, or None when it cannot be
    (not a picture, animated, unreadable). ``box`` is the (width, height) it must fit.
    The result may be bigger than the file: the caller decides if it is worth it."""
    from PIL import Image, ImageOps
    ext = os.path.splitext(full)[1].lower()
    if ext not in OPT_EXTS:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(full) as im:
                if im.format != FORMAT_OF_EXT[ext] or getattr(im, "is_animated", False):
                    return None                  # a PNG named .jpg, an animation: left alone
                im.load()
                src = ImageOps.exif_transpose(im) if im.format == "JPEG" else im.copy()
    except Exception as e:                       # not a picture, corrupt, decompression bomb
        log.info("Disk cleanup: cannot read %s (%s)", full, e)
        return None
    try:
        return _optimize(src, ext, box, opt, field, can_convert)
    except Exception as e:
        log.info("Disk cleanup: cannot optimize %s (%s)", full, e)
        return None


def _optimize(src, ext, box, opt, field, can_convert):
    from PIL import Image
    work = src
    resized = False
    if opt["resize"] and (src.width > box[0] or src.height > box[1]):
        work = _plain(src)
        if work is None:
            return None
        work = work.copy()
        work.thumbnail((box[0], box[1]), Image.Resampling.LANCZOS)      # keeps the aspect, never enlarges
        resized = work.size != src.size
    quality = opt["quality"]
    if ext in (".jpg", ".jpeg"):
        rgb = _plain(work)
        if rgb is None:
            return None
        rgb = rgb if rgb.mode in ("RGB", "L") else rgb.convert("RGB")
        data = _encode(rgb, "JPEG", quality=quality, optimize=True)
        return Result(data, ext, work.width, work.height, True, resized, False)
    if ext == ".webp":
        rgb = _plain(work)
        if rgb is None:
            return None
        rgb = rgb if rgb.mode in ("RGB", "RGBA") else rgb.convert("RGBA" if "A" in rgb.mode else "RGB")
        data = _encode(rgb, "WEBP", quality=quality, method=4)
        return Result(data, ext, work.width, work.height, True, resized, False)
    # PNG, and BMP (which becomes a PNG)
    best = Result(_encode(work, "PNG", optimize=True), ".png", work.width, work.height, False, resized, ext == ".bmp")
    if ext == ".bmp":
        return best
    plain = _plain(work)
    if plain is None:
        return best
    if opt["png"] == "quantize" and plain.mode in ("RGB", "RGBA") and best.size > 20 * 1024:
        method = Image.Quantize.FASTOCTREE if plain.mode == "RGBA" else Image.Quantize.MEDIANCUT
        try:
            data = _encode(plain.quantize(colors=256, method=method, dither=Image.Dither.FLOYDSTEINBERG), "PNG", optimize=True)
            if len(data) < best.size:
                best = Result(data, ".png", work.width, work.height, True, resized, False)
        except Exception as e:                   # quantize refuses some modes: keep the lossless one
            log.info("Disk cleanup: no palette for %s (%s)", field, e)
    if opt["convert"] and can_convert and field not in NO_JPEG and _alpha(work) != "alpha" \
            and plain.mode in ("RGB", "RGBA", "L") and _photographic(plain):
        jpeg = _encode(plain.convert("RGB"), "JPEG", quality=quality, optimize=True)
        if len(jpeg) <= best.size * 0.6:
            best = Result(jpeg, ".jpg", work.width, work.height, True, resized, True)
    return best


def worth(old, new, opt):
    """The new file is small enough to be worth replacing the old one."""
    return new <= old * (1 - opt["min_saving_pct"] / 100.0) and old - new >= MIN_SAVING_BYTES


def box_for(fields, opt):
    """The box a file shared by several media types must fit: the biggest of them."""
    boxes = [opt["max"][f] for f in fields if f in opt["max"]] or [opt["max"]["image"]]
    return max(b[0] for b in boxes), max(b[1] for b in boxes)


# --- the report --------------------------------------------------------------------


def _stamp(full):
    try:
        s = os.stat(full)
        return s.st_mtime_ns, s.st_size
    except OSError:
        return None


def _header(full):
    """(width, height, animated) of a picture, reading only its header."""
    from PIL import Image
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(full) as im:
                return im.width, im.height, bool(getattr(im, "is_animated", False)), im.format
    except Exception:
        return 0, 0, False, None


def referenced(tree):
    """Every media file of the gamelist: key → {"full", "value", "fields", "games", "name"}."""
    out = {}
    media = set(mediacheck.MEDIA_TAGS) | set(xml_store.media_fields())
    for game in tree.getroot().findall("game"):
        for child in game:
            if not isinstance(child.tag, str) or child.tag not in media or not (child.text or "").strip():
                continue
            full = mediacheck._full(child.text)
            if not full or not os.path.isfile(full):
                continue
            key = mediacheck._key(full)
            row = out.get(key)
            if row is None:
                row = out[key] = {"full": full, "value": child.text.strip(), "fields": [], "games": set(),
                                  "name": game.findtext("name", "") or "", "game": game.findtext("path", "") or ""}
            if child.tag not in row["fields"]:
                row["fields"].append(child.tag)
            row["games"].add(game.findtext("path", "") or "")
    return out


def scan(tree, opt, progress=None):
    """The disk report of the open gamelist (see the module docstring)."""
    opt = clean_options(opt)
    tick = progress or (lambda *a: None)
    report = health.scan(tree, progress=tick, with_roms=False)
    esde_mode = xml_store.is_esde()
    top = health.media_top()
    refs = referenced(tree)
    keys = list(refs)

    # sizes and picture headers, a few files at a time
    tick(0, len(keys), "", "files")
    info = {}

    def look(key):
        row = refs[key]
        stamp = _stamp(row["full"])
        head = _header(row["full"]) if stamp and os.path.splitext(row["full"])[1].lower() in OPT_EXTS else (0, 0, False, None)
        return key, stamp, head

    pool = ThreadPoolExecutor(max_workers=WORKERS)
    try:
        futures = [pool.submit(look, k) for k in keys]
        for n, future in enumerate(as_completed(futures), 1):
            key, stamp, head = future.result()
            info[key] = (stamp, head)
            tick(n, len(keys), os.path.basename(refs[key]["full"]), "files")
    finally:
        pool.shutdown(wait=True, cancel_futures=True)

    by_field, by_kind, files = {}, {}, []
    candidates = []
    min_size = opt["min_size_kb"] * 1024
    for key, row in refs.items():
        stamp, (w, h, animated, fmt) = info[key]
        if not stamp:
            continue
        size = stamp[1]
        field = row["fields"][0]
        slot = by_field.setdefault(field, {"field": field, "files": 0, "bytes": 0})
        slot["files"] += 1
        slot["bytes"] += size
        kind = kind_of(row["full"])
        by_kind[kind] = by_kind.get(kind, 0) + size
        files.append({"path": row["value"], "size": size, "field": field, "width": w, "height": h, "unused": False})
        ext = os.path.splitext(row["full"])[1].lower()
        if ext not in OPT_EXTS or fmt is None or animated or (esde_mode and ext == ".bmp"):
            continue
        if not health._inside(top, row["full"]):
            continue                              # outside the media folder: counted, never rewritten
        if kind != "image":
            continue
        box = box_for(row["fields"], opt)
        reasons = []
        if opt["resize"] and (w > box[0] or h > box[1]):
            reasons.append("dimensions")
        if size > min_size:
            reasons.append("size")
        if reasons:
            candidates.append((key, row, stamp, (w, h), box, reasons))

    unused_rows = [{"path": o["path"], "size": o["size"], "folder": o["folder"]}
                   for o in report["orphans"][:MAX_UNUSED_ROWS]]
    for o in report["orphans"]:
        files.append({"path": o["path"], "size": o["size"], "field": None, "unused": True,
                      "width": 0, "height": 0})
        by_kind["unused"] = by_kind.get("unused", 0) + o["size"]
    files.sort(key=lambda f: -f["size"])

    # the real "after": each candidate optimized in memory
    tick(0, len(candidates), "", "estimate")
    rows = []

    def estimate(item):
        key, row, stamp, dims, box, reasons = item
        res = optimize_image(row["full"], box, opt, field=row["fields"][0])
        if res is not None and res.converted and res.ext != os.path.splitext(row["full"])[1].lower() \
                and os.path.exists(os.path.splitext(row["full"])[0] + res.ext):
            # that name is taken by another file: not converted, recompressed as it is
            res = optimize_image(row["full"], box, dict(opt, convert=False), field=row["fields"][0])
            if res is not None and res.converted:      # a BMP can only become a PNG
                res = None
        return item, res

    pool = ThreadPoolExecutor(max_workers=WORKERS)
    try:
        futures = [pool.submit(estimate, c) for c in candidates]
        for n, future in enumerate(as_completed(futures), 1):
            (key, row, stamp, dims, box, reasons), res = future.result()
            tick(n, len(candidates), os.path.basename(row["full"]), "estimate")
            if res is None or not worth(stamp[1], res.size, opt):
                continue
            rows.append({
                "path": row["value"], "name": row["name"], "game": row["game"], "field": row["fields"][0],
                "fields": row["fields"], "games": len(row["games"]),
                "size": stamp[1], "width": dims[0], "height": dims[1], "reasons": reasons,
                "new_size": res.size, "new_width": res.width, "new_height": res.height,
                "new_ext": res.ext, "resized": res.resized, "converted": res.converted, "lossy": res.lossy,
                "stamp": stamp[0],
            })
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    rows.sort(key=lambda r: -(r["size"] - r["new_size"]))
    saved = sum(r["size"] - r["new_size"] for r in rows)
    listed = rows[:MAX_ROWS]

    used_bytes = sum(v["bytes"] for v in by_field.values())
    unused = report["orphan_bytes"]
    return {
        "base_dir": xml_store.BASE_DIR,
        "profile": "esde" if esde_mode else None,
        "games": report["games"],
        "options": opt,
        "total_bytes": used_bytes + unused,
        "used_bytes": used_bytes,
        "files": len(files),
        "by_field": sorted(by_field.values(), key=lambda v: -v["bytes"]),
        "by_kind": by_kind,
        "biggest": files[:TOP_FILES],
        "unused": {"files": len(report["orphans"]), "bytes": unused, "rows": unused_rows,
                   "truncated": len(report["orphans"]) > MAX_UNUSED_ROWS},
        "oversized": {
            "total": len(rows), "rows": listed, "truncated": len(rows) > len(listed),
            "before": sum(r["size"] for r in rows), "after": sum(r["new_size"] for r in rows),
            "saved": saved, "converted": sum(1 for r in rows if r["converted"]),
            "checked": len(candidates),
        },
        "potential": saved + unused,
        "quarantine": health.quarantine_summary(),
    }


# --- applying ----------------------------------------------------------------------


def _progress(job, done, total, current):
    """Progress without the Stop exception: the apply job ends cleanly when asked."""
    job.done, job.total, job.current, job.phase = done, total, current, "optimize"


def _flush(folder, items):
    health.write_manifest(folder, items, kind="optimize")


def apply_rows(job, rows, opt):
    """Optimize ``rows`` (rows of a reviewed report). Returns the summary."""
    top = health.media_top()
    esde_mode = xml_store.is_esde()
    batch = folder = None
    items, retags, pending = [], [], []
    skipped = {"changed": 0, "gain": 0, "outside": 0, "exists": 0, "error": 0}
    failed = []
    done = 0
    for n, row in enumerate(rows):
        _progress(job, n, len(rows), os.path.basename(row["path"]))
        if job.cancelled() or job.stamp[0] != xml_store.SESSION_ID:     # Stop, or another gamelist was opened
            break
        full = mediacheck._full(row["path"])
        if not full or _stamp(full) != (row["stamp"], row["size"]):
            skipped["changed"] += 1
            continue
        rel = os.path.relpath(full, top)
        if rel.startswith("..") or os.path.isabs(rel) or not health._inside(top, full):
            skipped["outside"] += 1               # not in the media folder: nothing to put the original into
            continue
        res = optimize_image(full, box_for(row["fields"], opt), opt, field=row["field"])
        if res is None or not worth(row["size"], res.size, opt):
            skipped["gain"] += 1
            continue
        same_ext = res.ext == os.path.splitext(full)[1].lower()
        new_full = full if same_ext else os.path.splitext(full)[0] + res.ext
        if not same_ext and os.path.exists(new_full):
            skipped["exists"] += 1                 # a file of that name is already there
            continue
        try:
            if batch is None:
                batch, folder = health.new_batch()
            keep = os.path.join(folder, rel)
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.copy2(full, keep)
            fsutil.atomic_write(new_full, res.data)
        except OSError as e:                      # read-only share, locked file, disk full
            log.warning("Disk cleanup: could not optimize %s (%s)", full, e)
            failed.append(row["path"])
            if folder and os.path.isfile(os.path.join(folder, rel)) and not os.path.exists(new_full):
                os.remove(os.path.join(folder, rel))
            continue
        item = {"path": rel.replace(os.sep, "/"), "size": row["size"],
                "optimized": {"path": os.path.relpath(new_full, top).replace(os.sep, "/"), "size": res.size}}
        if not same_ext:
            pending.append(full)
            if not esde_mode:
                value = os.path.splitext(row["path"])[0] + res.ext
                item["retag"] = [{"old": row["path"], "new": value}]
                retags.extend(item["retag"])
        items.append(item)
        done += 1
        if len(items) % 20 == 0:
            _flush(folder, items)
    if folder:
        _flush(folder, items)
    changed = 0
    if retags:
        history.note_written(len(items))
        try:
            changed = health.apply_retags(retags)
        except Exception as e:                    # the gamelist could not be written: keep the old files
            log.exception("Disk cleanup: gamelist not saved (%s)", e)
            for it in list(items):
                if it.get("retag"):
                    new_full = os.path.join(top, *it["optimized"]["path"].split("/"))
                    try:
                        os.remove(new_full)
                        os.remove(os.path.join(folder, *it["path"].split("/")))
                    except OSError:
                        pass
                    items.remove(it)
                    failed.append(it["retag"][0]["old"])
                    done -= 1
            pending = []
            _flush(folder, items)
    for old in pending:                           # the originals are in the batch: now the old names can go
        try:
            os.remove(old)
        except OSError as e:
            log.warning("Disk cleanup: could not remove %s (%s)", old, e)
    if folder and not items:
        shutil.rmtree(folder, ignore_errors=True)
        batch = None
    before = sum(i["size"] for i in items)
    after = sum(i["optimized"]["size"] for i in items)
    return {
        "optimized": done, "before": before, "after": after, "saved": before - after,
        "converted": sum(1 for i in items if i["optimized"]["path"] != i["path"]),
        "retagged": changed, "skipped": skipped, "failed": failed, "batch": batch,
        "stopped": job.cancelled(), "quarantine": health.quarantine_summary(),
    }


# --- routes ------------------------------------------------------------------------


@bp.route("/api/disk/options")
def api_options():
    return jsonify({"options": load_options(), "defaults": clean_options({}), "fields": list(IMAGE_FIELDS)})


@bp.route("/api/disk/scan", methods=["POST"])
def api_scan():
    err = require_gamelist()
    if err:
        return err
    opt = clean_options((request.get_json(silent=True) or {}).get("options"))
    save_options(opt)
    import copy
    tree = copy.deepcopy(load_xml())           # the editor may change the cached tree meanwhile
    return jsonify({"job": jobs.start("disk", lambda job: scan(tree, opt, progress=job.tick), {"options": opt}).public(with_result=True)})


def _report(job_id):
    return jobs.reusable(job_id, "disk") if job_id else None


@bp.route("/api/disk/preview", methods=["POST"])
def api_preview():
    err = require_gamelist()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    report = _report(body.get("job"))
    opt = clean_options(body.get("options") or (report or {}).get("options"))
    path = body.get("path")
    full = mediacheck._full(path) if isinstance(path, str) else None
    if not full or not os.path.isfile(full) or not health._inside(health.media_top(), full):
        return api_err(st("server.file_not_found"), 404, code="file_not_found")
    row = next((r for r in ((report or {}).get("oversized") or {}).get("rows", []) if r["path"] == path), None)
    fields = row["fields"] if row else ["image"]
    res = optimize_image(full, box_for(fields, opt), opt, field=fields[0])
    if res is None:
        return api_err(st("disk.cannot_read"), 422, code="cannot_read")
    w, h, _anim, _fmt = _header(full)
    size = os.path.getsize(full)
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}[res.ext]
    import base64
    inline = res.size <= 8 * 1024 * 1024
    return jsonify({
        "success": True, "path": path,
        "before": {"size": size, "width": w, "height": h},
        "after": {"size": res.size, "width": res.width, "height": res.height, "ext": res.ext,
                  "lossy": res.lossy, "converted": res.converted, "worth": worth(size, res.size, opt),
                  "image": f"data:{mime};base64," + base64.b64encode(res.data).decode("ascii") if inline else None},
    })


@bp.route("/api/disk/apply", methods=["POST"])
def api_apply():
    err = require_gamelist()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    report = _report(body.get("job"))
    if report is None:
        return api_err(st("jobs.stale"), 409, code="scan_stale")
    wanted = body.get("paths")
    if not isinstance(wanted, list) or not wanted or not all(isinstance(p, str) for p in wanted):
        return api_err(st("server.no_fields"), 400, code="nothing_to_do")
    want = set(wanted)
    rows = [r for r in report["oversized"]["rows"] if r["path"] in want]
    if not rows:
        return api_err(st("server.no_fields"), 400, code="nothing_to_do")
    opt = report["options"]

    def run(job):
        job.keep_result = True
        return apply_rows(job, rows, opt)

    return jsonify({"job": jobs.start("diskapply", run, {"options": opt}).public(with_result=True)})


@bp.route("/api/disk/unused", methods=["POST"])
def api_unused():
    """Unused media, the way the health check does it: quarantine, Recycle Bin or delete."""
    err = require_gamelist()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    mode = body.get("mode", "quarantine")
    if mode not in ("quarantine", "trash", "delete"):
        return api_err(st("server.no_fields"), 400, code="bad_mode")
    report = _report(body.get("job"))
    if report is None:
        return api_err(st("jobs.stale"), 409, code="scan_stale")
    paths = body.get("paths")
    pool = report["unused"]["rows"]
    if isinstance(paths, list):
        want = {p for p in paths if isinstance(p, str)}
        pool = [r for r in pool if r["path"] in want]
    fulls = [mediacheck._full(r["path"]) for r in pool]
    fulls = [f for f in fulls if f and os.path.isfile(f)]
    if not fulls:
        return api_err(st("server.no_fields"), 400, code="nothing_to_do")
    with xml_store.operation_lock():
        moved, failed, freed, batch = health.dispose(fulls, mode)
    return jsonify({"success": True, "orphans": moved, "freed": freed, "failed": failed, "mode": mode,
                    "batch": batch, "quarantine": health.quarantine_summary()})
