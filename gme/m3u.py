"""Multi-disc games: create the .m3u playlists (Actions › Create the .m3u playlists).

POST /api/m3u/scan    {"paths": [gamelist paths]} the report as a background job
                      (progress, Stop: gme.jobs) → {"job": {...}}; no ``paths``:
                      the whole system, else only the games of the selection
GET  /api/m3u         the same report, at once (tests, small folders)
POST /api/m3u/apply   {"job", "create": [m3u paths], "overwrite": [m3u paths],
                       "hide": true, "backup": true}

How RetroBat (and Batocera, ES) want a multi-disc game (wiki.retrobat.org,
« Adding a game » and the system pages; wiki.batocera.org/cd_image_formats):

* a text file ``<Game>.m3u`` lists the discs, one per line, in play order;
* it sits in the same folder as the discs and lists their bare file names
  (``Game (Disc 1).chd``). Then EmulationStation hides the listed discs and
  shows the .m3u alone; a ``./sub/file`` line works for the emulator but the
  disc is not hidden any more, so this tool never writes one;
* a .cue / .gdi disc is listed by its .cue / .gdi, never by its track files.

So the tool:

* finds the ROM files of the folder like the ROM check (``romcheck.find_roms``:
  media folders, tracks of a .cue/.gdi/.m3u and the CHD folders of arcade
  romsets are skipped), plus the discs an existing .m3u already lists;
* groups the files whose name carries a disc tag — ``(Disc 1)``, ``(Disk 2 of 3)``,
  ``(Disc A)``, ``(Disc II)``, ``(Disc One)``, ``(Disk 1 Side B)``, ``(CD2)``, or a
  plain `` - Disc 1`` at the end of the name — when the rest of the name, the
  folder and the extension are the same;
* names the playlist like the discs without that tag (``Final Fantasy VII (USA)
  (Disc 1).chd`` → ``Final Fantasy VII (USA).m3u``) and writes it UTF-8, without
  BOM, LF line ends, one bare file name per line and a final line end;
* adds the .m3u to the gamelist with the name and the information / media of the
  most complete disc entry (``Disc 1`` first), fills an existing .m3u entry
  without replacing what it has, and hides the disc entries (``<hidden>true``):
  kept, with their media, and shown again by unticking « hidden ».

What is never written: a single disc, a set with a missing number (``Disc 1`` and
``Disc 3``), two files for the same disc, a set mixing formats (``.chd`` and
``.cue``), discs spread over several folders, and an existing .m3u that lists
something else (unless "overwrite" is asked for that one). ROM files are never
moved, renamed or deleted. Every write re-uses the reviewed scan
(``jobs.reusable``): when the gamelist changed since, the answer is 409
``scan_stale``. The gamelist is written once (dated backup, undo step, Batocera
reload: ``save_xml``).
"""

import copy
import os
import re

from flask import Blueprint, jsonify, request
from lxml import etree

from gme import history, jobs, romcheck, xml_store
from gme.fsutil import atomic_write
from gme.http import api_err
from gme.i18n import st
from gme.log import log
from gme.systems import detect_system_id
from gme.xml_store import load_xml, require_gamelist, save_xml

bp = Blueprint("m3u", __name__)

# --- disc tags ---------------------------------------------------------------------

_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
_SIDES = {"a": 1, "1": 1, "b": 2, "2": 2}
# "Disc" / "Disk" take a number, a letter A-H, a Roman or English number; "CD" only
# a digit: "(CD32)" (Amiga CD32) and "(CD-i)" are platforms, not discs.
_DISC_ID = r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|viii|vii|iii|ix|iv|vi|ii|x|v|i|[a-h])"
_TAG = re.compile(
    r"[(\[]\s*(?:(?:dis[ck])\s*[-_#.]?\s*(?P<id>" + _DISC_ID + r")|cd\s*[-_#]?\s*(?P<cd>[1-9]))(?![a-z0-9])"
    r"(?:\s*(?:of|/)\s*(?P<total>\d{1,2}))?"
    r"(?:\s*[-,]?\s*side\s*(?P<side>[ab12]))?\s*[)\]]", re.I)
# TOSEC writes the side apart: "(Disk 1 of 2)(Side A)"
_SIDE_TAG = re.compile(r"\s*[(\[]\s*side\s*(?P<side>[ab12])\s*[)\]]", re.I)
# "Game - Disc 1", "Game Disc 2", "Game_Disk1": at the end of the name, or before its tags
_SUFFIX = re.compile(
    r"(?:\s+-\s*|\s+|_)(?:dis[ck])\s*[-_]?\s*(?P<id>\d{1,2}|[a-h])(?:\s*(?:of|/)\s*(?P<total>\d{1,2}))?"
    r"(?=\s*(?:[(\[]|$))", re.I)

M3U_EXT = "m3u"


def _value(token):
    t = token.lower()
    if t.isdigit():
        return int(t), "num"
    if t in _WORDS:
        return _WORDS[t], "word"
    if t in _ROMAN:
        return _ROMAN[t], "roman"
    return ord(t) - ord("a") + 1, "letter"


def _clean(text):
    text = re.sub(r"[(\[]\s*[)\]]", " ", text)           # "()" left behind
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\s+([)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    return text.strip(" -_,.")


def disc_tag(stem):
    """``(name without the disc tag, info)`` for a name with a disc tag, else None.

    ``info``: ``{"disc": n, "kind": "num"|"letter"|"roman"|"word", "side": 0|1|2,
    "total": n|None, "label": "Disc 1"}``. Only the first tag counts."""
    m = _TAG.search(stem)
    rest_start = m.end() if m else 0
    if m:
        token = m.group("id") or m.group("cd")
        side = m.group("side")
        after = _SIDE_TAG.match(stem, m.end())
        label = m.group(0).strip("()[] ")
        if not side and after:
            side, rest_start = after.group("side"), after.end()
            label += " " + after.group(0).strip("()[] ")
        base = stem[:m.start()] + " " + stem[rest_start:]
    else:
        m = _SUFFIX.search(stem)
        if not m:
            return None
        token, side = m.group("id"), None
        base = stem[:m.start()] + " " + stem[m.end():]
        label = stem[m.start():m.end()].strip(" -_")
    value, kind = _value(token)
    base = _clean(base)
    if not base:
        return None
    total = m.group("total")
    return base, {"disc": value, "kind": kind, "side": _SIDES.get((side or "").lower(), 0),
                  "total": int(total) if total else None, "label": label}


def strip_disc(name):
    """``name`` without its disc tag (the name of the .m3u, of its gamelist entry)."""
    found = disc_tag(name or "")
    return found[0] if found else (name or "").strip()


# --- the .m3u file ---------------------------------------------------------------------

def m3u_bytes(names):
    """UTF-8 without BOM, LF, one bare file name per line, a final line end, no blank line."""
    return ("\n".join(names) + "\n").encode("utf-8")


def read_lines(full):
    """The entries of an existing .m3u (lines that are not empty or ``#`` comments)."""
    try:
        with open(full, "rb") as f:
            data = f.read(256 * 1024)
    except OSError:
        return None
    text = data.decode("utf-8-sig", errors="replace")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def _line_key(folder, line):
    return romcheck._key(os.path.join(folder, line.replace("\\", os.sep).replace("/", os.sep)))


# --- scan -------------------------------------------------------------------------------

def _game_full(path):
    """The file of a ``<path>``; ``.\\Game (Disc 1).chd`` (Windows tools) too."""
    return romcheck._entry_full((path or "").strip().replace("\\", "/"))


def _filled(game):
    return sum(1 for child in game if isinstance(child.tag, str) and (child.text or "").strip())


def _is_hidden(game):
    return (game.findtext("hidden", "") or "").strip().lower() in ("true", "1", "yes")


def scan(tree=None, selection=None, progress=None):
    """The multi-disc games of the open gamelist's folder. Returns a report dict.

    ``selection``: gamelist paths; only the sets one of them belongs to (the other
    discs of a set are taken too: a playlist must hold the whole game).
    ``progress(done, total, current, phase)`` may raise ``jobs.Cancelled``."""
    tree = tree if tree is not None else load_xml()
    base = xml_store.rom_dir()
    games = tree.getroot().findall("game")
    tick = progress or (lambda *a: None)
    tick(0, len(games), "", "games")

    by_key, used_exts = {}, set()
    for i, game in enumerate(games):
        path = (game.findtext("path", "") or "").strip()
        full = _game_full(path)
        if full is None:
            continue
        if romcheck._ext(full):
            used_exts.add(romcheck._ext(full))
        by_key.setdefault(romcheck._key(full), []).append((i, game))
    tick(len(games), len(games), "", "games")

    _, folder_name = detect_system_id()
    nested = any("/" in (g.findtext("path", "") or "").strip().lstrip("./").replace("\\", "/") for g in games)
    seen = [0]

    def on_folder(folder):
        seen[0] += 1
        tick(seen[0], 0, os.path.relpath(folder, base) if folder != base else "", "folders")

    roms, arcade = romcheck.find_roms(base, set(by_key), used_exts, folder_name, nested,
                                      xml_path=xml_store.XML_PATH, on_folder=on_folder if progress else None)
    report = {"base_dir": base, "games": len(games), "arcade": arcade, "esde": xml_store.is_esde(),
              "selection": None, "groups": [], "problems": []}
    if arcade:                       # a romset's CHD disks are not discs of a game
        return report

    # Existing playlists, the discs they list (find_roms leaves those out), track files
    playlists, tracks, files = {}, set(), {}
    for full in roms:
        if not os.path.isfile(full):
            continue
        ext = romcheck._ext(full)
        if ext == M3U_EXT:
            lines = read_lines(full) or []
            folder = os.path.dirname(full)
            playlists[romcheck._key(full)] = {"full": full, "lines": lines, "folder": romcheck._key(folder),
                                              "keys": [_line_key(folder, ln) for ln in lines]}
            for ln in lines:
                disc = os.path.normpath(os.path.join(folder, ln.replace("\\", "/")))
                if romcheck._key(os.path.dirname(disc)) != romcheck._key(folder):
                    continue                    # another folder: not a disc of this one
                if os.path.isfile(disc):
                    files.setdefault(romcheck._key(disc), disc)
        else:
            files.setdefault(romcheck._key(full), full)
    for full in list(files.values()):
        if romcheck._ext(full) in ("cue", "gdi"):
            tracks.update(romcheck._key(p) for p in romcheck._tracks(full))

    # Group the files with a disc tag: same folder, same name without the tag
    groups = {}
    for key, full in files.items():
        if key in tracks:
            continue
        stem, ext = os.path.splitext(os.path.basename(full))
        found = disc_tag(stem)
        if not found:
            continue
        name, info = found
        folder = os.path.dirname(full)
        gkey = (romcheck._key(folder), name.casefold())
        groups.setdefault(gkey, {"name": name, "folder": folder, "files": []})["files"].append(
            {"full": full, "key": key, "ext": ext[1:].lower(), **info})

    selected_keys = None
    if selection is not None:
        selected_keys = set()
        for p in selection:
            full = _game_full(p)
            if full is not None:
                selected_keys.add(romcheck._key(full))
        report["selection"] = {"games": len(selection), "matched": 0}

    names_by_folder = {}
    for (fkey, nkey), g in groups.items():
        names_by_folder.setdefault(nkey, set()).add(fkey)

    tick(0, len(groups), "", "groups")
    matched_sel = set()
    for n, ((fkey, nkey), g) in enumerate(sorted(groups.items(), key=lambda kv: (kv[1]["folder"].lower(), kv[0][1]))):
        if n % 20 == 0:
            tick(n, len(groups), g["name"])
        m3u_full = os.path.join(g["folder"], g["name"] + "." + M3U_EXT)
        m3u_key = romcheck._key(m3u_full)
        if selected_keys is not None:
            mine = {f["key"] for f in g["files"]} | {m3u_key}
            hit = mine & selected_keys
            if not hit:
                continue
            matched_sel |= hit
        item = _evaluate(g, m3u_full, m3u_key, playlists, by_key, games, selected_keys,
                         split=len(names_by_folder.get(nkey, ())) > 1)
        (report["groups"] if item.get("problem") is None else report["problems"]).append(item)
    tick(len(groups), len(groups), "", "groups")
    if report["selection"] is not None:
        report["selection"]["matched"] = len(matched_sel)
    return report


def _order(files):
    """Discs in play order and the warnings: (files, warnings)."""
    kinds = {f["kind"] for f in files}
    if len(kinds) > 1:              # "Disc 1" next to "Disc B": no sure order
        return sorted(files, key=lambda f: os.path.basename(f["full"]).lower()), ["order"]
    return sorted(files, key=lambda f: (f["disc"], f["side"], os.path.basename(f["full"]).lower())), []


def _evaluate(g, m3u_full, m3u_key, playlists, by_key, games, selected_keys, split):
    rel = romcheck._rel
    item = {"name": g["name"], "m3u": rel(m3u_full), "file": os.path.basename(m3u_full),
            "folder": rel(g["folder"]) if romcheck._key(g["folder"]) != romcheck._key(xml_store.rom_dir()) else "./",
            "problem": None, "warnings": [], "discs": [], "lines": [], "ignored": []}

    def disc_row(f):
        entries = by_key.get(f["key"], [])
        return {"file": os.path.basename(f["full"]), "path": rel(f["full"]), "label": f["label"],
                "in_gamelist": bool(entries), "hidden": bool(entries) and all(_is_hidden(e) for _, e in entries),
                "selected": selected_keys is None or f["key"] in selected_keys}

    # One format per playlist: the one that holds every disc
    by_ext = {}
    for f in g["files"]:
        by_ext.setdefault(f["ext"], []).append(f)
    files = g["files"]
    if len(by_ext) > 1:
        ids = {(f["disc"], f["side"]) for f in g["files"]}
        complete = [e for e, fs in by_ext.items() if {(f["disc"], f["side"]) for f in fs} == ids and len(fs) > 1]
        if len(complete) != 1:
            item["problem"] = "formats"
            item["discs"] = [disc_row(f) for f in _order(g["files"])[0]]
            return item
        files = by_ext[complete[0]]
        item["ignored"] = [os.path.basename(f["full"]) for f in g["files"] if f["ext"] != complete[0]]
        item["warnings"].append("formats")

    files, warnings = _order(files)
    item["warnings"] += warnings
    item["discs"] = [disc_row(f) for f in files]
    item["lines"] = [os.path.basename(f["full"]) for f in files]
    ids = [(f["disc"], f["side"]) for f in files]

    if len(files) < 2:
        item["problem"] = "split" if split else "single"
        return item
    if len(set(ids)) != len(ids):
        item["problem"] = "duplicate"
        return item
    if not warnings:
        numbers = sorted({f["disc"] for f in files})
        totals = {f["total"] for f in files if f["total"]}
        first = numbers[0]
        if first not in (0, 1) or numbers != list(range(first, first + len(numbers))) or \
                (totals and max(totals) > numbers[-1]):
            item["problem"] = "incomplete"
            return item

    keys = [f["key"] for f in files]
    # The playlist: already there, or another one of the folder lists these discs
    status, existing, target = "new", None, m3u_full
    if os.path.exists(m3u_full):
        pl = playlists.get(m3u_key) or {"lines": read_lines(m3u_full) or [], "keys": None}
        if pl["keys"] is None:
            pl["keys"] = [_line_key(g["folder"], ln) for ln in pl["lines"]]
        existing = pl["lines"]
        # Same discs written "./Game (Disc 1).chd": the emulator plays them, but
        # ES no longer hides the discs; offered for replacement like other content.
        bare = [os.path.normcase(x) for x in existing] == [os.path.normcase(x) for x in item["lines"]]
        status = "exists" if pl["keys"] == keys and bare else "conflict"
    else:
        for pkey, pl in playlists.items():
            if pl["folder"] != romcheck._key(g["folder"]):
                continue
            common = set(pl["keys"]) & set(keys)
            if not common:
                continue
            if pl["keys"] == keys:
                status, target, m3u_key, existing = "covered", pl["full"], pkey, pl["lines"]
            else:
                item.update(problem="other_m3u", other=romcheck._rel(pl["full"]), existing=pl["lines"])
                return item
            break
    item["status"] = status
    item["existing"] = existing
    if target is not m3u_full:
        item["m3u"], item["file"] = romcheck._rel(target), os.path.basename(target)

    # The gamelist: the .m3u entry, the disc entries to hide, the entry the data come from
    disc_entries = [(i, e) for k in keys for i, e in by_key.get(k, [])]
    m3u_entries = by_key.get(m3u_key, [])
    source = max(disc_entries, key=lambda ie: _filled(ie[1]), default=None)   # max keeps the first (Disc 1) on a tie
    entry = "ok"
    if not m3u_entries:
        entry = "add"
    elif source is not None and _missing_fields(m3u_entries[0][1], source[1]):
        entry = "fill"
    item["entry"] = entry
    item["source"] = (source[1].findtext("path", "") or "") if source is not None else None
    item["entry_name"] = (m3u_entries[0][1].findtext("name", "") or "") if m3u_entries else \
        (strip_disc(source[1].findtext("name", "")) if source is not None and (source[1].findtext("name", "") or "").strip()
         else g["name"])
    item["hide"] = [e.findtext("path", "") or "" for _, e in disc_entries if not _is_hidden(e)]
    item["fields"] = _filled(source[1]) if source is not None else 0
    writes = status in ("new", "conflict")
    item["todo"] = writes or entry != "ok" or bool(item["hide"])
    return item


_NOT_COPIED = {"path", "name", "hidden"}


def _missing_fields(target, source):
    have = {c.tag for c in target if isinstance(c.tag, str) and (c.text or "").strip()}
    return [c.tag for c in source if isinstance(c.tag, str) and c.tag not in _NOT_COPIED
            and c.tag not in have and (c.text or "").strip()]


def _copy_fields(target, source, esde_mode):
    """Copy into ``target`` the fields it lacks (ES-DE: media are files named after the ROM)."""
    media = set(xml_store.MEDIA_DIRS) if esde_mode else set()
    added = 0
    for tag in _missing_fields(target, source):
        if tag in media:
            continue
        old = target.find(tag)
        if old is not None:
            target.remove(old)
        target.append(copy.deepcopy(source.find(tag)))
        added += 1
    return added


# --- routes -----------------------------------------------------------------------------

def _selection(body):
    paths = body.get("paths")
    if paths is None:
        return None
    return [p for p in paths if isinstance(p, str)][:20000]


@bp.route("/api/m3u")
def api_m3u():
    err = require_gamelist()
    if err:
        return err
    sel = request.args.getlist("path") or None
    return jsonify(scan(selection=sel))


@bp.route("/api/m3u/scan", methods=["POST"])
def api_m3u_scan():
    err = require_gamelist()
    if err:
        return err
    sel = _selection(request.get_json(silent=True) or {})
    tree = copy.deepcopy(load_xml())          # the editor may change the cached tree meanwhile
    return jsonify({"job": jobs.start("m3u", lambda job: scan(tree, sel, progress=job.tick),
                                      {"paths": sel}).public(with_result=True)})


@bp.route("/api/m3u/apply", methods=["POST"])
def api_m3u_apply():
    err = require_gamelist()
    if err:
        return err
    body = request.get_json(silent=True) or {}
    want = {p for p in body.get("create") or [] if isinstance(p, str)}
    overwrite = {p for p in body.get("overwrite") or [] if isinstance(p, str)}
    hide = body.get("hide", True) is not False
    if not want:
        return api_err(st("server.no_fields"), 400, code="nothing_to_do")

    with xml_store.operation_lock():
        tree = load_xml()
        job_id = body.get("job")
        if job_id:                                   # the report the user reviewed, if still true
            report = jobs.reusable(job_id, "m3u")
            if report is None:
                return api_err(st("jobs.stale"), 409, code="scan_stale")
        else:
            report = scan(tree)
        todo, skipped = [], []
        for g in report["groups"]:
            if g["m3u"] not in want or not g.get("todo"):
                continue
            full = xml_store.resolve_under_base(g["m3u"])
            discs = [xml_store.resolve_under_base(d["path"]) for d in g["discs"]]
            if not full or not all(d and os.path.isfile(d) for d in discs):
                skipped.append({"m3u": g["m3u"], "reason": "disc_missing"})
                continue
            if g["status"] == "conflict" and g["m3u"] not in overwrite:
                skipped.append({"m3u": g["m3u"], "reason": "exists"})
                continue
            now = read_lines(full) if os.path.exists(full) else None
            if (g["status"] == "new" and now is not None) or (g["status"] != "new" and now != g["existing"]):
                skipped.append({"m3u": g["m3u"], "reason": "changed"})       # changed since the scan
                continue
            todo.append((g, full))
        if not todo:
            return jsonify({"success": True, "written": 0, "overwritten": 0, "added": 0, "filled": 0,
                            "hidden": 0, "skipped": skipped, "backup": None})

        backup = None
        if body.get("backup", True):
            try:
                backup = xml_store.backup_xml()
            except Exception as e:
                log.warning("m3u: backup failed (%s)", e)
                return api_err(str(e), 500, code="backup_failed")

        root = tree.getroot()
        by_key = {}
        for game in root.findall("game"):
            gfull = _game_full(game.findtext("path", ""))
            if gfull is not None:
                by_key.setdefault(romcheck._key(gfull), []).append(game)
        esde_mode = xml_store.is_esde()
        written = overwritten = added = filled = hidden = 0
        for g, full in todo:
            if g["status"] in ("new", "conflict"):
                try:
                    atomic_write(full, m3u_bytes(g["lines"]))
                except OSError as e:
                    log.warning("m3u: could not write %s (%s)", full, e)
                    skipped.append({"m3u": g["m3u"], "reason": "write_failed", "detail": str(e)})
                    continue
                written += 1
                overwritten += g["status"] == "conflict"
            disc_games = [e for d in g["discs"] for e in by_key.get(romcheck._key(xml_store.resolve_under_base(d["path"])), [])]
            source = max(disc_games, key=_filled, default=None)
            entries = by_key.get(romcheck._key(full), [])
            if not entries:
                game = etree.Element("game")
                if source is not None:
                    for attr in ("id", "source"):
                        if source.get(attr):
                            game.set(attr, source.get(attr))
                etree.SubElement(game, "path").text = g["m3u"]
                etree.SubElement(game, "name").text = g["entry_name"] or g["name"]
                if source is not None:
                    _copy_fields(game, source, esde_mode)
                if disc_games:
                    disc_games[0].addprevious(game)
                else:
                    root.append(game)
                by_key[romcheck._key(full)] = [game]
                added += 1
            elif source is not None and _copy_fields(entries[0], source, esde_mode):
                filled += 1
            if hide:
                for e in disc_games:
                    if not _is_hidden(e):
                        el = e.find("hidden")
                        if el is None:
                            el = etree.SubElement(e, "hidden")
                        el.text = "true"
                        hidden += 1
        if added or filled or hidden:
            history.label("m3u", created=written, added=added, hidden=hidden)
            if written:
                history.note_written(written)
            save_xml(tree)
        elif written:
            history.note_written(written)
    return jsonify({"success": True, "written": written, "overwritten": overwritten, "added": added,
                    "filled": filled, "hidden": hidden, "skipped": skipped, "backup": backup})
