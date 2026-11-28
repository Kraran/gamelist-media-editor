"""Collection health check (Actions › Health check): one report, fixes, quarantine.

POST /api/health/scan            the report as a background job (progress, Stop:
                                 gme.jobs) → {"job": {...}}
GET  /api/health                 the same report, at once (tests, small folders)
POST /api/health/apply           {"job": id, "relink": [{"path", "tag"}],
                                  "unlink": [{"path", "tag"}], "remove": [rom paths],
                                  "orphans": [media paths], "orphan_mode":
                                  "quarantine" | "trash" | "delete", "backup": true}
POST /api/health/recheck         {"path", "job"} → that game re-evaluated,
                                 and whether the reviewed scan is still current
GET  /api/health/quarantine      batches of media set aside → {"batches": [...]}
POST /api/health/quarantine/restore  {"id": batch id} → files put back
POST /api/health/quarantine/purge    {"id": batch id} → files deleted for good

The report gathers, for the open gamelist:

* missing media: per game, the media fields with no tag (ES-DE: no file named
  after the ROM). When a tag is missing (or points to a file that is gone) but a
  file sits where EmulationStation scrapers put it (``images/<rom>-image.png``,
  ``-thumb``, ``-marquee``, ``videos/<rom>-video.mp4``…, RetroBat's
  ``downloaded_images/`` too, any case of the extension), the game can be
  relinked to it;
* broken paths: media tags pointing to a missing file (``mediacheck``), games
  whose ROM is gone (``romcheck``), and paths that work but leave the system
  folder (an absolute ``C:\\…`` or ``../`` path: another machine will not find it);
* unused media files (``mediacheck.find_orphans``);
* incomplete metadata: per game, the information fields left empty.

Nothing is read twice from other modules' rules: paths resolve with
``mediacheck._full`` / ``romcheck._entry_full``, orphans and missing ROMs come
from their scans. Every fix re-uses the reviewed scan (``jobs.reusable``): when
the gamelist changed since, the answer is 409 ``scan_stale``. The gamelist is
written once (dated backup, undo step, Batocera reload: ``save_xml``).

Unused media go to a quarantine by default: ``.gme-trash/<batch>/`` next to the
gamelist (ES-DE: in the system's media folder), same tree, with a manifest.
Moving there is a rename on the same drive — instant on a network share, where
the Recycle Bin does not exist — and every batch can be put back or emptied
from the dialog. EmulationStation skips hidden folders; on Windows the folder
gets the hidden attribute too.
"""

import copy
import json
import os
import re
import shutil
import time
import uuid

from flask import Blueprint, jsonify, request

from gme import esde, fsutil, history, jobs, mediacheck, romcheck, xml_store
from gme.http import api_err
from gme.i18n import st
from gme.log import log
from gme.media import AUDIO_EXTS, file_in_use
from gme.xml_store import MEDIA_DIRS, backup_xml, load_xml, require_gamelist, save_xml

bp = Blueprint("health", __name__)

# Information fields the check can look at (the page picks which ones count).
META_FIELDS = ("desc", "releasedate", "genre", "developer", "publisher", "players", "rating")
TRASH_DIR = ".gme-trash"
MANIFEST = "manifest.json"
_BATCH_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
VIDEO_EXTS = (".mp4", ".webm", ".mkv", ".avi", ".mov", ".m4v", ".wmv")
# Names the scrapers of EmulationStation forks give a media file, best first:
# GME's own ``<rom>-<field>``, then Batocera / RetroBat / Skraper habits.
# "" is the bare ``<rom>.<ext>`` (Skraper), only where the folder tells the type.
RELINK_SUFFIXES = {
    "image": ("-image", "-screenshot", ""),
    "thumbnail": ("-thumbnail", "-thumb"),
    "marquee": ("-marquee",),
    "wheel": ("-wheel",),
    "titleshot": ("-titleshot", "-title"),
    "boxart": ("-boxart", "-box3d", "-3dbox"),
    "boxback": ("-boxback",),
    "cartridge": ("-cartridge", "-cart"),
    "fanart": ("-fanart",),
    "mix": ("-mix",),
    "map": ("-map",),
    "bezel": ("-bezel",),
    "video": ("-video", ""),
    "manual": ("-manual", ""),
    "music": ("-music", ""),
}


# Folders searched for a file to relink, per kind of media (first match wins)
RELINK_FOLDERS = {
    "image": ("images", "downloaded_images"),
    "video": ("videos", "downloaded_videos", "downloaded_images"),
    "manual": ("manuals", "downloaded_manuals"),
    "music": ("music",),
}


def _folders_for(field):
    kind = field if field in ("video", "manual", "music") else "image"
    return RELINK_FOLDERS[kind]


def _exts(field):
    if field == "video":
        return VIDEO_EXTS
    if field == "manual":
        return (".pdf",)
    if field == "music":
        return tuple(sorted(AUDIO_EXTS))
    return IMAGE_EXTS


class _Folder:
    """Top-level media files of the folders of ``base``, by lower-case stem (listed once)."""

    def __init__(self, base):
        self.base = base
        self._stems = {}

    def names(self, folder, stem):
        stems = self._stems.get(folder)
        if stems is None:
            stems = {}
            try:
                for entry in os.scandir(os.path.join(self.base, folder)):
                    if not entry.name.startswith(".") and entry.is_file():
                        s, ext = os.path.splitext(entry.name)
                        stems.setdefault(s.lower(), []).append(entry.name)
            except OSError:
                pass
            self._stems[folder] = stems
        return stems.get(stem.lower(), ())


def relink_candidate(game, field, listing, used):
    """``("./images/<rom>-image.png", full path)`` of a free file for ``field`` in the
    folders of ``listing`` (a ``_Folder``), or None. Shared with the overview."""
    if field not in MEDIA_DIRS:
        return None
    base = xml_store.get_base_name(game)
    exts = _exts(field)
    for folder in _folders_for(field):
        for suffix in RELINK_SUFFIXES.get(field, ("-" + field,)):
            if suffix == "" and folder.startswith("downloaded_"):
                continue                       # a bare name there could be any type
            names = [n for n in listing.names(folder, base + suffix) if os.path.splitext(n)[1].lower() in exts]
            for real in sorted(names, key=lambda n: exts.index(os.path.splitext(n)[1].lower())):
                full = os.path.join(listing.base, folder, real)
                if mediacheck._key(full) in used:
                    continue                   # another tag uses it: not this game's
                return f"./{folder}/{real}", full
    return None


def _outside(value, full, top):
    """True for a path that works here but leaves ``top`` (absolute, ``../``)."""
    v = (value or "").strip().replace("\\", "/")
    if os.path.isabs(value or "") or _DRIVE.match(v) or v.startswith("//"):
        return True
    if ".." in v.split("/"):
        return True
    try:
        return os.path.commonpath([os.path.normpath(top), full]) != os.path.normpath(top)
    except ValueError:                          # another drive (Windows)
        return True


def _name(game):
    return game.findtext("name", "") or os.path.basename(game.findtext("path", "") or "")


def scan(tree=None, progress=None, with_roms=True):
    """The health report of the open gamelist (see the module docstring).

    ``with_roms=False`` skips the walk of the ROM folder (``roms_missing`` and
    ``roms_unlisted`` stay empty): the disk-space cleanup only needs the media."""
    tree = tree if tree is not None else load_xml()
    tick = progress or (lambda *a: None)
    esde_mode = xml_store.PROFILE is not None
    fields = list(xml_store.media_fields())

    # Missing ROMs, ROM files not listed (folder walk): romcheck's own rules.
    roms = romcheck.scan(tree, progress) if with_roms else {"missing": [], "unlisted": []}
    # Unused media and media tags to a missing file: mediacheck's own rules.
    media = mediacheck.scan(tree, progress)

    games = tree.getroot().findall("game")
    used = set()
    for game in games:
        for child in game:
            if isinstance(child.tag, str) and child.tag not in mediacheck.NOT_FILES:
                full = mediacheck._full(child.text)
                if full:
                    used.add(mediacheck._key(full))
    broken_at = {}
    for b in media["broken"]:
        broken_at.setdefault(b["index"], {})[b["tag"]] = b

    listing = _Folder(xml_store.BASE_DIR)
    counts = {f: {"present": 0, "broken": 0, "missing": 0, "relink": 0} for f in fields}
    entries, relink, broken, outside = [], [], [], []
    for i, game in enumerate(games):
        if i % 50 == 0:
            tick(i, len(games), game.findtext("path", "") or "", "games")
        one = evaluate_game(i, game, fields, esde_mode, listing, used, broken_at.get(i, {}))
        for field, delta in one["counts"].items():
            for k, n in delta.items():
                counts[field][k] += n
        relink.extend(one["relink"])
        broken.extend(one["broken"])
        outside.extend(one["outside"])
        if one["missing_media"] or one["missing_meta"]:
            entries.append({"index": i, "path": one["path"], "name": one["name"],
                            "missing_media": one["missing_media"], "missing_meta": one["missing_meta"]})
    # Tags of Batocera that are not GME fields (<boxfront>…) and point nowhere
    for b in media["broken"]:
        if b["tag"] not in counts:
            broken.append(dict(b, name=b["name"] or _name(games[b["index"]])))
    tick(len(games), len(games), "", "games")
    # A file waiting to be relinked is not unused
    linked = {mediacheck._key(mediacheck._full(r["value"])) for r in relink}
    orphans = [o for o in media["orphans"] if mediacheck._key(mediacheck._full(o["path"])) not in linked]

    return {
        "base_dir": xml_store.BASE_DIR,
        "rom_dir": xml_store.rom_dir(),
        "profile": "esde" if esde_mode else None,
        "games": len(games),
        "media_fields": fields,
        "meta_fields": list(META_FIELDS),
        "media_counts": counts,
        "entries": entries,
        "relink": relink,
        "broken": broken,
        "roms_missing": roms["missing"],
        "roms_unlisted": len(roms["unlisted"]),
        "outside": outside,
        "orphans": orphans,
        "orphan_bytes": sum(o["size"] for o in orphans),
        "media_files": media["files"],
        "media_folders": media["folders"],
        "quarantine": quarantine_summary(),
    }


# --- quarantine -------------------------------------------------------------------


def evaluate_game(i, game, fields, esde_mode, listing, used, broken_for_game=None):
    """One game's rows for the report. Relink candidates are added to ``used``.

    ``broken_for_game`` maps a media tag to the mediacheck row (full scan). When
    omitted, a missing file is detected here (recheck of a single game).
    """
    path = game.findtext("path", "") or ""
    name = _name(game)
    text = {}
    for child in reversed(game):            # first occurrence of a tag wins
        if isinstance(child.tag, str):
            text[child.tag] = (child.text or "").strip()
    missing_media, relink, broken, outside = [], [], [], []
    counts = {f: {"present": 0, "broken": 0, "missing": 0, "relink": 0} for f in fields}
    broken_for_game = broken_for_game or {}
    for field in fields:
        value = text.get(field, "")
        bad = broken_for_game.get(field)
        if bad is None and value and field not in broken_for_game:
            full = mediacheck._full(value)
            if full and not os.path.exists(full):
                bad = {"index": i, "path": path, "name": name, "tag": field, "value": value}
        if value and not bad:
            counts[field]["present"] += 1
            full = mediacheck._full(value)
            if not esde_mode and full and "://" not in value and _outside(value, full, xml_store.BASE_DIR):
                outside.append({"index": i, "path": path, "name": name, "tag": field, "value": value})
            continue
        found = None if esde_mode else relink_candidate(game, field, listing, used)
        if found:
            used.add(mediacheck._key(found[1]))  # one file, one game
            counts[field]["relink"] += 1
            relink.append({"index": i, "path": path, "name": name, "tag": field,
                           "value": found[0], "old": bad["value"] if bad else ""})
            continue
        if bad:
            counts[field]["broken"] += 1
            broken.append(dict(bad, name=bad.get("name") or name))
            continue
        counts[field]["missing"] += 1
        missing_media.append(field)
    rom_full = romcheck._entry_full(path.strip())
    if rom_full and os.path.exists(rom_full) and _outside(path.strip(), rom_full, xml_store.rom_dir()):
        outside.append({"index": i, "path": path, "name": name, "tag": "path", "value": path})
    roms_missing = None
    if rom_full is not None and not os.path.exists(rom_full):
        roms_missing = {
            "index": i, "path": path, "name": name,
            "media": sum(1 for f in MEDIA_DIRS if (text.get(f) or "")),
        }
    missing_meta = [f for f in META_FIELDS if not text.get(f)]
    return {
        "index": i, "path": path, "name": name,
        "missing_media": missing_media, "missing_meta": missing_meta,
        "relink": relink, "broken": broken, "outside": outside,
        "roms_missing": roms_missing, "counts": counts,
    }


def inspect_game(path):
    """Re-evaluate one game of the open gamelist against the files on disk.

    Returns the same row shapes as ``scan`` for that path, or None if no entry
    has that ``<path>``. Does not walk the media folders (orphans stay as they
    were on the last full scan).
    """
    tree = load_xml()
    games = tree.getroot().findall("game")
    esde_mode = xml_store.PROFILE is not None
    fields = list(xml_store.media_fields())
    used = set()
    target = None
    for i, game in enumerate(games):
        if (game.findtext("path", "") or "") == path:
            target = (i, game)
        for child in game:
            if isinstance(child.tag, str) and child.tag not in mediacheck.NOT_FILES:
                full = mediacheck._full(child.text)
                if full:
                    used.add(mediacheck._key(full))
    if target is None:
        return None
    i, game = target
    # Broken tags, including Batocera tags that are not GME fields
    broken_for = {}
    for child in game:
        if not isinstance(child.tag, str) or child.tag in mediacheck.NOT_FILES:
            continue
        full = mediacheck._full(child.text)
        if full and child.tag in mediacheck.MEDIA_TAGS and not os.path.exists(full):
            broken_for[child.tag] = {
                "index": i, "path": path, "name": _name(game),
                "tag": child.tag, "value": (child.text or "").strip(),
            }
    one = evaluate_game(i, game, fields, esde_mode, _Folder(xml_store.BASE_DIR), used, broken_for)
    # Unknown media tags (not in ``fields``) still belong in ``broken``
    known = {b["tag"] for b in one["broken"]}
    for tag, row in broken_for.items():
        if tag not in fields and tag not in known:
            one["broken"].append(dict(row, name=row["name"] or one["name"]))
    return one


def media_top():
    """Folder the unused media are relative to: the gamelist's, or ES-DE's media folder."""
    return xml_store.PROFILE.media_dir if xml_store.PROFILE is not None else xml_store.BASE_DIR


def trash_root():
    return os.path.join(media_top(), TRASH_DIR)


def _hide(folder):
    if os.name != "nt":
        return
    try:                                         # pragma: no cover (Windows)
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(folder), 0x02)   # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def _inside(top, full):
    top = os.path.normpath(top)
    try:
        return os.path.commonpath([top, os.path.normpath(full)]) == top
    except ValueError:
        return False


def _move(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.replace(src, dst)                   # same drive / share: a rename
    except OSError:
        shutil.move(src, dst)


def new_batch():
    """A new, empty batch folder in the quarantine: ``(batch id, folder)``."""
    root = trash_root()
    batch = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    folder = os.path.join(root, batch)
    new_root = not os.path.isdir(root)
    os.makedirs(folder, exist_ok=True)
    if new_root:
        _hide(root)
    return batch, folder


def write_manifest(folder, items, kind="quarantine"):
    manifest = {"created": time.strftime("%Y-%m-%dT%H:%M:%S"), "gamelist": xml_store.XML_PATH,
                "kind": kind, "items": items}
    fsutil.atomic_write(os.path.join(folder, MANIFEST), json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8"))


def quarantine(fulls):
    """Move the files ``fulls`` (under ``media_top()``) into a new batch: (id, moved, failed)."""
    top = media_top()
    batch, folder = new_batch()
    items, failed = [], []
    for full in fulls:
        rel = os.path.relpath(full, top)
        if not _inside(top, full) or rel.startswith(".."):
            failed.append(full)
            continue
        try:
            size = os.path.getsize(full)
            _move(full, os.path.join(folder, rel))
            items.append({"path": rel.replace(os.sep, "/"), "size": size})
        except OSError as e:                   # locked, read-only share
            log.warning("Health check: could not set %s aside (%s)", full, e)
            failed.append(full)
    write_manifest(folder, items)
    if not items:
        shutil.rmtree(folder, ignore_errors=True)
        batch = None
    return batch, items, failed


def dispose(fulls, mode):
    """Get rid of unused media files the way the user chose (health check and disk cleanup).

    ``mode``: ``quarantine`` (a restorable batch), ``trash`` (Recycle Bin) or
    ``delete`` (for good). Returns ``(done, failed, freed bytes, batch id)``;
    ``failed`` are gamelist-style paths."""
    done, failed, freed, batch = 0, [], 0, None
    if fulls and mode == "quarantine":
        batch, items, bad = quarantine(fulls)
        return len(items), [xml_store.gamelist_value(f) for f in bad], sum(it["size"] for it in items), batch
    for full in fulls:
        try:
            size = os.path.getsize(full)
            if mode == "trash":
                _trash(full)
            else:
                os.remove(full)
                history.note_deleted()
            done += 1
            freed += size
        except Exception as e:  # no Recycle Bin (network share), locked file
            log.warning("Health check: could not delete %s (%s)", full, e)
            failed.append(xml_store.gamelist_value(full))
    return done, failed, freed, batch


def _batch_dir(batch_id):
    if not isinstance(batch_id, str) or not _BATCH_ID.match(batch_id):
        return None
    folder = os.path.join(trash_root(), batch_id)
    return folder if os.path.isfile(os.path.join(folder, MANIFEST)) else None


def _manifest(folder):
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data.get("items"), list) else None
    except (OSError, ValueError, AttributeError):
        return None


def batches():
    root = trash_root()
    out = []
    try:
        names = sorted(os.listdir(root), reverse=True)
    except OSError:
        return out
    for name in names:
        folder = _batch_dir(name)
        data = _manifest(folder) if folder else None
        if not data:
            continue
        items = [it for it in data["items"] if isinstance(it, dict) and os.path.isfile(os.path.join(folder, it.get("path", "")))]
        saved = sum(int(it.get("size") or 0) - int((it.get("optimized") or {}).get("size") or 0)
                    for it in items if isinstance(it.get("optimized"), dict))
        out.append({"id": name, "created": data.get("created", ""), "count": len(items),
                    "bytes": sum(int(it.get("size") or 0) for it in items),
                    "kind": data.get("kind") or "quarantine", "saved": saved,
                    "files": [it["path"] for it in items[:50]]})
    return out


def quarantine_summary():
    found = batches()
    return {"root": trash_root(), "batches": len(found), "files": sum(b["count"] for b in found),
            "bytes": sum(b["bytes"] for b in found)}


def _restore_optimized(it, src, dst, top):
    """Put back the original of a file the disk cleanup optimized. Returns True when restored.

    The optimized file is replaced (same name) or removed (its extension had
    changed), but only while it is still the one the cleanup wrote: a file
    edited since stays, and the original is left in the batch."""
    new = it["optimized"]
    rel = str(new.get("path", ""))
    parts = rel.replace("\\", "/").split("/")
    if not rel or ".." in parts or os.path.isabs(rel):
        return False
    new_full = os.path.join(top, *parts)
    if not _inside(top, new_full):
        return False
    same = os.path.normcase(os.path.normpath(new_full)) == os.path.normcase(os.path.normpath(dst))
    if os.path.exists(new_full) and os.path.getsize(new_full) != int(new.get("size") or -1):
        return False                         # changed since: not ours to overwrite
    if same:
        _move(src, dst)                      # replaces the optimized file
        return True
    if os.path.exists(dst):
        return False
    _move(src, dst)
    if os.path.exists(new_full):
        os.remove(new_full)
    return True


def restore_batch(batch_id):
    """Put a batch back where it was; a file present again there is left aside.

    A batch of the disk cleanup also puts the optimized files back, and the
    gamelist paths that followed an extension change. Returns
    ``(restored, conflicts, paths changed in the gamelist)``."""
    folder = _batch_dir(batch_id)
    data = _manifest(folder) if folder else None
    if not data:
        raise LookupError(batch_id)
    top = media_top()
    restored, conflicts, retags = 0, [], []
    for it in data["items"]:
        rel = str(it.get("path", "")) if isinstance(it, dict) else ""
        parts = rel.replace("\\", "/").split("/")
        if not rel or ".." in parts or os.path.isabs(rel):
            continue
        src, dst = os.path.join(folder, *parts), os.path.join(top, *parts)
        if not os.path.isfile(src) or not _inside(top, dst):
            continue
        try:
            if isinstance(it.get("optimized"), dict):
                if not _restore_optimized(it, src, dst, top):
                    conflicts.append(rel)
                    continue
                retags.extend(it.get("retag") or [])
            elif os.path.exists(dst):
                conflicts.append(rel)
                continue
            else:
                _move(src, dst)
            restored += 1
        except OSError as e:
            log.warning("Health check: could not restore %s (%s)", dst, e)
            conflicts.append(rel)
    changed = apply_retags(retags, back=True, label="diskclean_restore") if retags else 0
    if not conflicts:
        shutil.rmtree(folder, ignore_errors=True)
    return restored, conflicts, changed


def restore(batch_id):
    """``restore_batch`` without the gamelist count: ``(restored, conflicts)``."""
    restored, conflicts, _changed = restore_batch(batch_id)
    return restored, conflicts


def apply_retags(changes, back=False, label="diskclean"):
    """Follow an extension change in the open gamelist: each change is ``{"old", "new"}``
    (the gamelist values of the file before / after); with ``back`` the tags go from
    new to old. Every tag of every game that points to the file gets the other
    extension (its own spelling of the path stays). One dated backup, one undo step,
    one write. Returns how many tags changed. ES-DE has no media tag to change."""
    if xml_store.PROFILE is not None or not changes:
        return 0
    want = {}
    for c in changes:
        if isinstance(c, dict) and isinstance(c.get("old"), str) and isinstance(c.get("new"), str):
            src, dst = (c["new"], c["old"]) if back else (c["old"], c["new"])
            full = mediacheck._full(src)
            if full:
                want[mediacheck._key(full)] = os.path.splitext(dst.strip())[1]
    with xml_store.operation_lock():
        tree = load_xml()
        todo = []
        for game in tree.getroot().findall("game"):
            for child in game:
                if isinstance(child.tag, str) and child.tag not in mediacheck.NOT_FILES and child.text:
                    full = mediacheck._full(child.text)
                    if full and mediacheck._key(full) in want:
                        todo.append((child, want[mediacheck._key(full)]))
        if not todo:
            return 0
        try:
            backup_xml()
        except Exception as e:
            log.warning("Disk cleanup: no backup before the path change (%s)", e)
        history.label(label, n=len(todo))
        for child, ext in todo:
            child.text = os.path.splitext(child.text.rstrip())[0] + ext
        save_xml(tree)
        return len(todo)


def purge(batch_id):
    folder = _batch_dir(batch_id)
    if not folder:
        raise LookupError(batch_id)
    data = _manifest(folder) or {"items": []}
    n = sum(1 for it in data["items"] if isinstance(it, dict) and os.path.isfile(os.path.join(folder, it.get("path", ""))))
    shutil.rmtree(folder)
    if n:
        history.note_deleted(n)
    return n


# --- routes -------------------------------------------------------------------------

@bp.route("/api/health")
def api_health():
    err = require_gamelist()
    if err:
        return err
    return jsonify(scan())


@bp.route("/api/health/scan", methods=["POST"])
def api_health_scan():
    err = require_gamelist()
    if err:
        return err
    tree = copy.deepcopy(load_xml())          # the editor may change the cached tree meanwhile
    return jsonify({"job": jobs.start("health", lambda job: scan(tree, progress=job.tick)).public(with_result=True)})


def _pairs(items):
    return {(u.get("path"), u.get("tag")) for u in items or []
            if isinstance(u, dict) and isinstance(u.get("path"), str) and isinstance(u.get("tag"), str)}


def _trash(full):
    fsutil.trash(full)


@bp.route("/api/health/apply", methods=["POST"])
def api_health_apply():
    err = require_gamelist()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    want_relink, want_unlink = _pairs(body.get("relink")), _pairs(body.get("unlink"))
    want_remove = {p for p in body.get("remove") or [] if isinstance(p, str)}
    want_orphans = {p for p in body.get("orphans") or [] if isinstance(p, str)}
    mode = body.get("orphan_mode", "quarantine")
    if mode not in ("quarantine", "trash", "delete"):
        return api_err(st("server.no_fields"), 400, code="bad_mode")
    if not (want_relink or want_unlink or want_remove or want_orphans):
        return api_err(st("server.no_fields"), 400, code="nothing_to_do")

    with xml_store.operation_lock():
        tree = load_xml()
        job_id = body.get("job")
        if job_id:                                   # the report the user reviewed, if still true
            report = jobs.reusable(job_id, "health")
            if report is None:
                return api_err(st("jobs.stale"), 409, code="scan_stale")
        else:
            report = scan(tree)
        games = tree.getroot().findall("game")

        relinked = unlinked = removed = 0
        for r in report["relink"]:
            if (r["path"], r["tag"]) not in want_relink or r["index"] >= len(games):
                continue
            game = games[r["index"]]
            full = mediacheck._full(r["value"])
            if (game.findtext("path", "") or "") != r["path"] or not full or not os.path.isfile(full):
                continue
            if file_in_use(game, r["value"], skip_tag=r["tag"]):
                continue
            elem = game.find(r["tag"])
            if elem is not None and (elem.text or "").strip() != r["old"]:
                continue                             # changed meanwhile: leave it
            if elem is None:
                from lxml import etree
                elem = etree.SubElement(game, r["tag"])
            elem.text = r["value"]
            relinked += 1
        for b in report["broken"]:
            if (b["path"], b["tag"]) not in want_unlink or b["index"] >= len(games):
                continue
            game = games[b["index"]]
            if (game.findtext("path", "") or "") != b["path"]:
                continue
            for child in game.findall(b["tag"]):
                full = mediacheck._full(child.text)
                if (child.text or "").strip() == b["value"] and not (full and os.path.exists(full)):
                    game.remove(child)
                    unlinked += 1
        root = tree.getroot()
        for m in report["roms_missing"]:
            if m["path"] not in want_remove or m["index"] >= len(games):
                continue
            game = games[m["index"]]
            full = romcheck._entry_full((game.findtext("path", "") or "").strip())
            if (game.findtext("path", "") or "") != m["path"] or not full or os.path.exists(full):
                continue
            root.remove(game)
            removed += 1

        backup = None
        if relinked or unlinked or removed:
            if body.get("backup", True):
                try:
                    backup = backup_xml()
                except Exception as e:
                    return api_err(str(e), 500, code="backup_failed")
            history.label("health", relinked=relinked, unlinked=unlinked, removed=removed)
            save_xml(tree)

        # Unused media: only files the reviewed scan lists
        fulls = [mediacheck._full(o["path"]) for o in report["orphans"] if o["path"] in want_orphans]
        fulls = [f for f in fulls if f and os.path.isfile(f)]
        moved, failed, freed, batch = dispose(fulls, mode)
    return jsonify({
        "success": True, "relinked": relinked, "unlinked": unlinked, "removed": removed,
        "orphans": moved, "freed": freed, "failed": failed, "mode": mode, "batch": batch, "backup": backup,
    })



@bp.route("/api/health/recheck", methods=["POST"])
def api_health_recheck():
    """Refresh one game of a cached report; say whether the reviewed scan is still current."""
    err = require_gamelist()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    job_id = body.get("job")
    stale = True
    if job_id:
        stale = jobs.reusable(job_id, "health") is None
    path = body.get("path") if isinstance(body.get("path"), str) else ""
    game = inspect_game(path) if path else None
    return jsonify({
        "success": True,
        "stale": stale,
        "gone": bool(path) and game is None,
        "game": game,
        "quarantine": quarantine_summary(),
    })


@bp.route("/api/health/quarantine")
def api_quarantine():
    err = require_gamelist()
    if err:
        return err
    return jsonify({"root": trash_root(), "batches": batches()})


@bp.route("/api/health/quarantine/restore", methods=["POST"])
def api_quarantine_restore():
    err = require_gamelist()
    if err:
        return err
    try:
        restored, conflicts, changed = restore_batch((request.get_json(silent=True) or {}).get("id"))
    except LookupError:
        return api_err(st("health.batch_missing"), 404, code="batch_missing")
    return jsonify({"success": True, "restored": restored, "conflicts": conflicts, "batches": batches(),
                    "gamelist_changed": bool(changed)})


@bp.route("/api/health/quarantine/purge", methods=["POST"])
def api_quarantine_purge():
    err = require_gamelist()
    if err:
        return err
    try:
        n = purge((request.get_json(silent=True) or {}).get("id"))
    except LookupError:
        return api_err(st("health.batch_missing"), 404, code="batch_missing")
    except OSError as e:
        return api_err(str(e), 500, code="purge_failed")
    return jsonify({"success": True, "deleted": n, "batches": batches()})
