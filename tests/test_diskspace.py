"""Disk-space cleanup: the report, oversized pictures, optimizing with a restorable batch."""
import os
import pathlib

import pytest
from lxml import etree
from PIL import Image

from gme import diskspace, health, jobs, mediacheck, overview, xml_store
from tests.conftest import LOCAL
from tests.disk_tree import photo, picture_file, save
from tests.esde_tree import make_esde

GAMELIST = """<?xml version="1.0"?>
<gameList>
  <game><path>./alpha.zip</path><name>Alpha</name><image>./images/alpha-image.png</image>
    <video>./videos/alpha.mp4</video></game>
  <game><path>./bravo.zip</path><name>Bravo</name><thumbnail>./images/bravo-thumb.jpg</thumbnail></game>
  <game><path>./charlie.zip</path><name>Charlie</name><wheel>./images/charlie-wheel.png</wheel>
    <image>.\\images\\small.png</image></game>
  <game><path>./delta.zip</path><name>Delta</name><image>./images/delta-image.jpg</image></game>
  <game><path>./echo.zip</path><name>Echo</name><image>./images/alpha-image.png</image></game>
</gameList>
"""
OPT = {"min_size_kb": 150}


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "roms" / "snes"
    (root / "images").mkdir(parents=True)
    (root / "videos").mkdir()
    (root / "gamelist.xml").write_text(GAMELIST, encoding="utf-8")
    for rom in ("alpha", "bravo", "charlie", "delta", "echo"):
        (root / f"{rom}.zip").write_bytes(b"rom")
    picture_file(root / "images" / "alpha-image.png", (1600, 1200), 1)           # big dimensions and size
    picture_file(root / "images" / "bravo-thumb.jpg", (700, 500), 2, "JPEG", quality=98)   # fits its box, heavy
    # 1200×800 noisy RGBA is ~1,045,466 bytes here, only 3 KiB under 1 MiB: a slightly
    # calmer PNG stays under the overview's 1 MB "heavy" threshold on every encoder.
    picture_file(root / "images" / "charlie-wheel.png", (1200, 800), 3, alpha=True, blend=0.03)
    save(Image.new("RGB", (64, 48), (10, 120, 40)), root / "images" / "small.png")
    picture_file(root / "images" / "delta-image.jpg", (1600, 1200), 4, "JPEG", quality=95)
    picture_file(root / "images" / "unused.png", (900, 600), 5)
    (root / "videos" / "alpha.mp4").write_bytes(b"\x00" * 250_000)
    xml_store.set_gamelist_path(str(root / "gamelist.xml"))
    yield root
    xml_store.close_gamelist()
    jobs.reset()


def scan(client, options=None):
    r = client.post("/api/disk/scan", headers=LOCAL, json={"options": dict(OPT, **(options or {}))})
    assert r.status_code == 200, r.get_json()
    job = jobs.wait(r.get_json()["job"]["id"], 60)
    assert job.state == "done", job.error
    return job.public(with_result=True)["result"], job.id


def apply(client, job_id, paths):
    r = client.post("/api/disk/apply", headers=LOCAL, json={"job": job_id, "paths": paths})
    assert r.status_code == 200, r.get_json()
    job = jobs.wait(r.get_json()["job"]["id"], 60)
    assert job.state == "done", job.error
    return job.public(with_result=True)["result"]


def rows(report):
    return {r["path"]: r for r in report["oversized"]["rows"]}


def on_disk(root):
    return {g.findtext("name"): g for g in etree.parse(str(root / "gamelist.xml")).getroot().findall("game")}


# --- options ----------------------------------------------------------------------

def test_options_are_always_valid():
    out = diskspace.clean_options({"max": {"image": [800, 600], "wheel": [10, 10], "nope": [1, 1]},
                                   "min_size_kb": "big", "quality": 5, "png": "weird", "convert": 1, "resize": False})
    assert out["max"]["image"] == [800, 600]
    assert out["max"]["wheel"] == diskspace.DEFAULT_MAX["wheel"]       # too small: default
    assert "nope" not in out["max"]
    assert (out["min_size_kb"], out["quality"], out["png"]) == (1024, 85, "lossless")
    assert out["convert"] is False and out["resize"] is False
    assert diskspace.clean_options(None) == diskspace.clean_options({})


def test_options_are_saved_by_a_scan(folder, client):
    client.post("/api/disk/scan", headers=LOCAL, json={"options": {"quality": 70}})
    jobs.wait(next(iter(jobs._jobs)), 60)
    got = client.get("/api/disk/options", headers=LOCAL).get_json()
    assert got["options"]["quality"] == 70 and got["defaults"]["quality"] == 85
    assert "wheel" in got["fields"]


# --- the report -------------------------------------------------------------------

def test_sizes_by_type_biggest_and_unused(folder, client):
    rep, _ = scan(client)
    by = {f["field"]: f for f in rep["by_field"]}
    assert by["image"]["files"] == 3 and by["video"]["bytes"] == 250_000      # alpha-image counted once
    assert by["wheel"]["files"] == 1 and by["thumbnail"]["files"] == 1
    assert rep["by_kind"]["video"] == 250_000
    assert rep["unused"]["files"] == 1 and rep["unused"]["rows"][0]["path"] == "./images/unused.png"
    assert rep["unused"]["bytes"] == os.path.getsize(folder / "images" / "unused.png")
    assert rep["total_bytes"] == rep["used_bytes"] + rep["unused"]["bytes"]
    big = rep["biggest"]
    assert [f["size"] for f in big] == sorted((f["size"] for f in big), reverse=True)
    assert big[0]["path"] == "./images/alpha-image.png" and big[0]["width"] == 1600
    assert any(f["unused"] for f in big)
    assert rep["potential"] == rep["oversized"]["saved"] + rep["unused"]["bytes"]
    # the unused rule is the health check's
    assert rep["unused"]["bytes"] == health.scan(with_roms=False)["orphan_bytes"]


def test_thresholds_dimensions_and_size(folder, client):
    rep, _ = scan(client)
    found = rows(rep)
    assert found["./images/alpha-image.png"]["reasons"] == ["dimensions", "size"]
    assert found["./images/alpha-image.png"]["new_width"] == 1280          # shared with Echo: the image box
    assert found["./images/bravo-thumb.jpg"]["reasons"] == ["size"]        # 700x500 fits 800x800
    assert found["./images/bravo-thumb.jpg"]["new_width"] == 700           # not resized, recompressed
    assert ".\\images\\small.png" not in found and "./images/small.png" not in found
    assert "./videos/alpha.mp4" not in found                               # videos are only reported
    for r in found.values():
        assert r["new_size"] < r["size"] * 0.9 and r["size"] - r["new_size"] >= 10 * 1024
    assert rep["oversized"]["saved"] == sum(r["size"] - r["new_size"] for r in found.values())
    # a generous box and a high size threshold: nothing is oversized
    rep, _ = scan(client, {"max": {k: [4000, 4000] for k in diskspace.DEFAULT_MAX}, "min_size_kb": 100_000})
    assert rep["oversized"]["total"] == 0


def test_per_type_box_and_shared_file_takes_the_biggest(folder, client):
    # Alpha's picture is also Echo's image: box = image box. Thumbnail box 600 resizes Bravo's.
    rep, _ = scan(client, {"max": {"thumbnail": [600, 600], "image": [1000, 1000]}})
    found = rows(rep)
    assert found["./images/bravo-thumb.jpg"]["new_width"] == 600
    assert found["./images/alpha-image.png"]["new_width"] == 1000
    assert diskspace.box_for(["image", "thumbnail"], rep["options"]) == (1000, 1000)


def test_resize_off_keeps_dimensions(folder, client):
    rep, _ = scan(client, {"resize": False})
    r = rows(rep)["./images/delta-image.jpg"]
    assert r["reasons"] == ["size"] and (r["new_width"], r["new_height"]) == (1600, 1200)
    assert "./images/alpha-image.png" not in rows(rep)          # a noisy PNG cannot shrink without resizing


def test_small_saving_is_not_worth_it(folder, client):
    # a JPEG already saved at quality 85 does not shrink by 10 %: not listed
    save(photo((1600, 1200), 4), folder / "images" / "delta-image.jpg", quality=85, optimize=True)
    rep, _ = scan(client, {"resize": False})
    assert "./images/delta-image.jpg" not in rows(rep)


def test_stopped_scan_changes_nothing(folder, client):
    before = sorted(p.name for p in (folder / "images").iterdir())
    r = client.post("/api/disk/scan", headers=LOCAL, json={"options": OPT})
    job = jobs.get(r.get_json()["job"]["id"])
    job.stop_event.set()
    jobs.wait(job.id, 30)
    assert job.state in ("stopped", "done")
    assert sorted(p.name for p in (folder / "images").iterdir()) == before


# --- optimizing -------------------------------------------------------------------

def test_never_upscales_and_keeps_alpha(folder):
    opt = diskspace.clean_options({"convert": True})
    wheel = folder / "images" / "charlie-wheel.png"
    res = diskspace.optimize_image(str(wheel), (4000, 4000), opt, field="wheel")
    assert (res.width, res.height) == (1200, 800)                          # bigger box: stays
    res = diskspace.optimize_image(str(wheel), (1024, 512), opt, field="wheel")
    assert res.ext == ".png" and res.width <= 1024 and res.height <= 512
    assert res.width * 800 == res.height * 1200 or abs(res.width / res.height - 1.5) < 0.01   # aspect kept
    import io
    out = Image.open(io.BytesIO(res.data))
    assert out.mode == "RGBA" and out.getchannel("A").getextrema()[0] == 0   # still transparent
    # a transparent picture is never a JPEG, even as a plain "image" with convert on
    assert diskspace.optimize_image(str(wheel), (4000, 4000), opt, field="image").ext == ".png"


def test_opaque_photo_png_becomes_jpeg_only_when_asked(folder):
    path = str(folder / "images" / "alpha-image.png")
    on = diskspace.optimize_image(path, (1280, 1280), diskspace.clean_options({"convert": True}))
    off = diskspace.optimize_image(path, (1280, 1280), diskspace.clean_options({}))
    assert (on.ext, on.converted) == (".jpg", True) and (off.ext, off.converted) == (".png", False)
    for field in diskspace.NO_JPEG:                                       # made to be transparent
        assert diskspace.optimize_image(path, (1280, 1280), diskspace.clean_options({"convert": True}),
                                        field=field).ext == ".png"


def test_flat_artwork_stays_png_and_quantize_is_lossy(folder):
    flat = folder / "images" / "flat.png"
    im = Image.new("RGB", (1600, 1200), (20, 20, 20))
    for i in range(0, 1200, 60):
        im.paste((i % 255, 100, 200), (0, i, 1600, i + 30))
    save(im, flat)
    res = diskspace.optimize_image(str(flat), (800, 800), diskspace.clean_options({"convert": True}))
    assert res.ext == ".png"
    lossless = diskspace.optimize_image(str(folder / "images" / "alpha-image.png"), (800, 800), diskspace.clean_options({}))
    quant = diskspace.optimize_image(str(folder / "images" / "alpha-image.png"), (800, 800),
                                     diskspace.clean_options({"png": "quantize"}))
    assert quant.lossy and quant.size < lossless.size and not lossless.lossy


def test_bmp_becomes_png_and_animation_is_left_alone(folder):
    bmp = folder / "images" / "old.bmp"
    save(photo((900, 700), 8), bmp)
    res = diskspace.optimize_image(str(bmp), (1280, 1280), diskspace.clean_options({}))
    assert res.ext == ".png" and res.converted and res.size < os.path.getsize(bmp)
    gif = folder / "images" / "anim.png"
    frames = [Image.new("RGB", (40, 40), c) for c in ((255, 0, 0), (0, 255, 0))]
    frames[0].save(gif, "PNG", save_all=True, append_images=frames[1:])
    assert diskspace.optimize_image(str(gif), (10, 10), diskspace.clean_options({})) is None
    fake = folder / "images" / "fake.jpg"
    save(photo((300, 300), 9), fake, "PNG")                                # a PNG named .jpg
    assert diskspace.optimize_image(str(fake), (100, 100), diskspace.clean_options({})) is None


def test_apply_replaces_in_place_and_keeps_the_originals(folder, client):
    rep, job = scan(client)
    path = "./images/bravo-thumb.jpg"
    original = (folder / "images" / "bravo-thumb.jpg").read_bytes()
    xml_before = (folder / "gamelist.xml").read_bytes()
    done = apply(client, job, [path])
    assert done["optimized"] == 1 and done["converted"] == 0 and done["retagged"] == 0
    assert done["saved"] == rows(rep)[path]["size"] - rows(rep)[path]["new_size"] > 0
    new = folder / "images" / "bravo-thumb.jpg"
    assert new.stat().st_size == rows(rep)[path]["new_size"]
    assert (folder / "gamelist.xml").read_bytes() == xml_before             # same names: no write
    batch = folder / ".gme-trash" / done["batch"]
    assert (batch / "images" / "bravo-thumb.jpg").read_bytes() == original
    assert not list((folder / "images").glob(".*.tmp"))
    # the batch is listed, with what it saved, and restores the original
    listed = client.get("/api/health/quarantine", headers=LOCAL).get_json()["batches"][0]
    assert listed["kind"] == "optimize" and listed["saved"] == done["saved"]
    r = client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": done["batch"]}).get_json()
    assert r["restored"] == 1 and not r["conflicts"] and not r["gamelist_changed"]
    assert new.read_bytes() == original and not batch.exists()


def test_extension_change_updates_every_tag_and_can_be_restored(folder, client):
    rep, job = scan(client, {"convert": True})
    path = "./images/alpha-image.png"
    assert rows(rep)[path]["new_ext"] == ".jpg" and rows(rep)[path]["games"] == 2
    original = (folder / "images" / "alpha-image.png").read_bytes()
    done = apply(client, job, [path])
    assert done["converted"] == 1 and done["retagged"] == 2
    games = on_disk(folder)
    assert games["Alpha"].findtext("image") == "./images/alpha-image.jpg"
    assert games["Echo"].findtext("image") == "./images/alpha-image.jpg"      # the shared file follows
    assert games["Alpha"].findtext("video") == "./videos/alpha.mp4"
    assert (folder / "images" / "alpha-image.jpg").is_file() and not (folder / "images" / "alpha-image.png").exists()
    assert (folder / ".gme-trash" / done["batch"] / "images" / "alpha-image.png").read_bytes() == original
    assert list((folder / ".gme-backups").rglob("*.xml")) or (folder / "gamelist.xml.bak").exists()
    # undo of the gamelist step (the files stay: they are restored from the batch)
    h = client.get("/api/history", headers=LOCAL).get_json()
    assert h["undo"]["label"]["key"] == "diskclean"
    client.post("/api/history/undo", headers=LOCAL)
    assert on_disk(folder)["Alpha"].findtext("image") == "./images/alpha-image.png"
    client.post("/api/history/redo", headers=LOCAL)
    assert on_disk(folder)["Alpha"].findtext("image") == "./images/alpha-image.jpg"
    # restoring the batch puts file and paths back
    r = client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": done["batch"]}).get_json()
    assert r["restored"] == 1 and r["gamelist_changed"] and not r["conflicts"]
    assert (folder / "images" / "alpha-image.png").read_bytes() == original
    assert not (folder / "images" / "alpha-image.jpg").exists()
    games = on_disk(folder)
    assert games["Alpha"].findtext("image") == "./images/alpha-image.png"
    assert games["Echo"].findtext("image") == "./images/alpha-image.png"


def test_a_windows_style_path_keeps_its_spelling(folder, client):
    text = (folder / "gamelist.xml").read_text(encoding="utf-8").replace(
        "<image>./images/delta-image.jpg</image>", "<image>.\\images\\alpha-image.png</image>")
    (folder / "gamelist.xml").write_text(text, encoding="utf-8")
    xml_store.invalidate_cache()
    rep, job = scan(client, {"convert": True})
    apply(client, job, ["./images/alpha-image.png"])
    values = sorted(g.findtext("image") for n, g in on_disk(folder).items() if n in ("Alpha", "Delta", "Echo"))
    assert values == ["./images/alpha-image.jpg", "./images/alpha-image.jpg", ".\\images\\alpha-image.jpg"]


def test_a_file_that_changed_since_the_scan_is_skipped(folder, client):
    rep, job = scan(client)
    path = "./images/bravo-thumb.jpg"
    save(photo((700, 500), 22), folder / "images" / "bravo-thumb.jpg", quality=98)        # edited meanwhile
    done = apply(client, job, [path])
    assert done["optimized"] == 0 and done["skipped"]["changed"] == 1 and done["batch"] is None
    assert not (folder / ".gme-trash").exists()


def test_a_name_already_taken_is_never_overwritten(folder, client):
    (folder / "images" / "alpha-image.jpg").write_bytes(b"someone else's file")
    rep, job = scan(client, {"convert": True, "png": "quantize"})
    row = rows(rep)["./images/alpha-image.png"]
    assert row["new_ext"] == ".png" and not row["converted"]               # recompressed as a PNG instead
    # the name is taken after the scan
    (folder / "images" / "alpha-image.jpg").unlink()
    rep, job = scan(client, {"convert": True})
    assert rows(rep)["./images/alpha-image.png"]["new_ext"] == ".jpg"
    (folder / "images" / "alpha-image.jpg").write_bytes(b"someone else's file")
    done = apply(client, job, ["./images/alpha-image.png"])
    assert done["optimized"] == 0 and done["skipped"]["exists"] == 1
    assert (folder / "images" / "alpha-image.jpg").read_bytes() == b"someone else's file"
    assert on_disk(folder)["Alpha"].findtext("image") == "./images/alpha-image.png"


def test_scan_goes_stale_when_the_gamelist_changes(folder, client):
    rep, job = scan(client)
    xml = folder / "gamelist.xml"
    xml.write_text(xml.read_text(encoding="utf-8").replace("Alpha", "Alpha 2"), encoding="utf-8")
    r = client.post("/api/disk/apply", headers=LOCAL, json={"job": job, "paths": ["./images/bravo-thumb.jpg"]})
    assert r.status_code == 409 and r.get_json()["code"] == "scan_stale"
    r = client.post("/api/disk/unused", headers=LOCAL, json={"job": job, "mode": "delete"})
    assert r.status_code == 409


def test_apply_needs_a_scan_and_paths(folder, client):
    assert client.post("/api/disk/apply", headers=LOCAL, json={"job": "nope", "paths": ["x"]}).status_code == 409
    rep, job = scan(client)
    assert client.post("/api/disk/apply", headers=LOCAL, json={"job": job, "paths": []}).status_code == 400
    assert client.post("/api/disk/apply", headers=LOCAL, json={"job": job, "paths": ["./images/zzz.png"]}).status_code == 400


class FakeJob:
    """A job that is stopped after ``n`` ticks."""

    def __init__(self, n):
        self.n, self.calls = n, 0
        self.stamp = (xml_store.SESSION_ID,)

    def cancelled(self):
        self.calls += 1
        return self.calls > self.n


def test_stop_keeps_what_is_done_and_tells_it(folder, client):
    rep, _ = scan(client, {"convert": True})
    todo = [r for r in rep["oversized"]["rows"]]
    assert len(todo) >= 3
    done = diskspace.apply_rows(FakeJob(1), todo, rep["options"])
    assert done["optimized"] == 1 and done["stopped"]
    batch = folder / ".gme-trash" / done["batch"]
    assert len(list(batch.rglob("*.png")) + list(batch.rglob("*.jpg"))) == 1
    # the gamelist agrees with the files, whichever one was done
    for name, game in on_disk(folder).items():
        for tag in ("image", "thumbnail", "wheel"):
            value = game.findtext(tag)
            if value:
                assert (folder / value.replace("\\", "/").lstrip("./")).is_file(), (name, tag, value)


def test_the_apply_job_reports_a_stopped_run(folder, client):
    rep, job_id = scan(client)
    r = client.post("/api/disk/apply", headers=LOCAL, json={"job": job_id, "paths": list(rows(rep))})
    job = jobs.get(r.get_json()["job"]["id"])
    job.stop_event.set()
    jobs.wait(job.id, 60)
    pub = job.public(with_result=True)
    assert pub["state"] == "stopped" and pub["result"]["stopped"] is True
    assert job.keep_result


def test_failure_to_write_leaves_the_original(folder, client, monkeypatch):
    rep, job = scan(client)
    real = diskspace.fsutil.atomic_write

    def refuse(path, data):
        if str(path).endswith("bravo-thumb.jpg"):
            raise PermissionError("read-only share")
        return real(path, data)

    monkeypatch.setattr(diskspace.fsutil, "atomic_write", refuse)
    original = (folder / "images" / "bravo-thumb.jpg").read_bytes()
    done = apply(client, job, ["./images/bravo-thumb.jpg"])
    assert done["optimized"] == 0 and done["failed"] == ["./images/bravo-thumb.jpg"]
    assert (folder / "images" / "bravo-thumb.jpg").read_bytes() == original


def test_gamelist_refused_keeps_the_old_files(folder, client, monkeypatch):
    rep, job = scan(client, {"convert": True})
    original = (folder / "images" / "alpha-image.png").read_bytes()

    def refuse(changes, **kw):
        raise ValueError("gamelist locked")

    monkeypatch.setattr(health, "apply_retags", refuse)
    done = apply(client, job, ["./images/alpha-image.png"])
    assert done["optimized"] == 0 and done["failed"] == ["./images/alpha-image.png"]
    assert (folder / "images" / "alpha-image.png").read_bytes() == original
    assert not (folder / "images" / "alpha-image.jpg").exists()
    assert on_disk(folder)["Alpha"].findtext("image") == "./images/alpha-image.png"


def test_restore_leaves_a_file_edited_since(folder, client):
    rep, job = scan(client)
    done = apply(client, job, ["./images/bravo-thumb.jpg"])
    save(photo((300, 300), 31), folder / "images" / "bravo-thumb.jpg")        # edited after the cleanup
    r = client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": done["batch"]}).get_json()
    assert r["restored"] == 0 and r["conflicts"] == ["images/bravo-thumb.jpg"]
    assert (folder / ".gme-trash" / done["batch"] / "images" / "bravo-thumb.jpg").is_file()


def test_purging_the_batch_frees_the_space(folder, client):
    rep, job = scan(client)
    done = apply(client, job, ["./images/bravo-thumb.jpg"])
    assert done["quarantine"]["bytes"] == rows(rep)["./images/bravo-thumb.jpg"]["size"]
    client.post("/api/health/quarantine/purge", headers=LOCAL, json={"id": done["batch"]})
    assert not (folder / ".gme-trash" / done["batch"]).exists()
    again, _ = scan(client)
    assert "./images/bravo-thumb.jpg" not in rows(again)                       # already optimized


def test_preview_shows_before_and_after(folder, client):
    rep, job = scan(client, {"convert": True})
    d = client.post("/api/disk/preview", headers=LOCAL, json={"job": job, "path": "./images/alpha-image.png"}).get_json()
    r = rows(rep)["./images/alpha-image.png"]
    assert d["before"] == {"size": r["size"], "width": 1600, "height": 1200}
    assert d["after"]["size"] == r["new_size"] and d["after"]["ext"] == ".jpg" and d["after"]["worth"]
    assert d["after"]["image"].startswith("data:image/jpeg;base64,")
    assert client.post("/api/disk/preview", headers=LOCAL, json={"path": "../../etc/passwd"}).status_code == 404
    assert client.post("/api/disk/preview", headers=LOCAL, json={"path": "./images/none.png"}).status_code == 404


# --- unused media (the health check's choice) ---------------------------------------

@pytest.mark.parametrize("mode", ["quarantine", "trash", "delete"])
def test_unused_media_follow_the_health_modes(folder, client, monkeypatch, mode):
    rep, job = scan(client)
    trashed = []
    monkeypatch.setattr(health, "_trash", lambda full: (trashed.append(full), os.remove(full)))
    size = rep["unused"]["bytes"]
    d = client.post("/api/disk/unused", headers=LOCAL, json={"job": job, "mode": mode}).get_json()
    assert d["orphans"] == 1 and d["freed"] == size and d["mode"] == mode
    assert not (folder / "images" / "unused.png").exists()
    if mode == "quarantine":
        assert (folder / ".gme-trash" / d["batch"] / "images" / "unused.png").is_file()
        assert d["quarantine"]["files"] == 1
    assert bool(trashed) == (mode == "trash")


def test_unused_refuses_a_stale_scan_a_bad_mode_and_other_files(folder, client):
    assert client.post("/api/disk/unused", headers=LOCAL, json={"job": "x", "mode": "delete"}).status_code == 409
    rep, job = scan(client)
    assert client.post("/api/disk/unused", headers=LOCAL, json={"job": job, "mode": "burn"}).status_code == 400
    # only what the reviewed scan lists as unused can go
    r = client.post("/api/disk/unused", headers=LOCAL, json={"job": job, "mode": "delete",
                                                           "paths": ["./images/alpha-image.png"]})
    assert r.status_code == 400 and (folder / "images" / "alpha-image.png").exists()


# --- ES-DE and network --------------------------------------------------------------

def test_esde_converts_by_name_without_touching_the_gamelist(tmp_path, client):
    paths = make_esde(tmp_path)
    media = pathlib.Path(paths["snes_media"])
    xml_path = pathlib.Path(paths["snes_xml"])
    picture_file(media / "screenshots" / "Charlie.png", (1600, 1200), 6)
    xml_store.set_gamelist_path(str(xml_path))
    try:
        xml_before = xml_path.read_bytes()
        rep, job = scan(client, {"convert": True})
        assert rep["profile"] == "esde"
        row = rows(rep)["@media/screenshots/Charlie.png"]
        assert row["new_ext"] == ".jpg" and row["field"] == "image"
        done = apply(client, job, [row["path"]])
        assert done["converted"] == 1 and done["retagged"] == 0
        assert (media / "screenshots" / "Charlie.jpg").is_file()
        assert not (media / "screenshots" / "Charlie.png").exists()
        assert xml_path.read_bytes() == xml_before
        # the batch sits in the system's media folder, as the health check's
        assert (media / ".gme-trash" / done["batch"] / "screenshots" / "Charlie.png").is_file()
        r = client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": done["batch"]}).get_json()
        assert r["restored"] == 1 and not r["gamelist_changed"]
        assert (media / "screenshots" / "Charlie.png").is_file()
        assert not (media / "screenshots" / "Charlie.jpg").exists()
    finally:
        xml_store.close_gamelist()


def test_network_share_writes_atomically_and_batches_on_the_share(folder, client, monkeypatch, tmp_path):
    from gme import backups, network
    from tests.test_network import BATO, _hold_reload_timers
    monkeypatch.setattr(backups, "APP_DIR", str(tmp_path / "app"))
    monkeypatch.setattr(network, "location", lambda path: {"host": "BATOCERA", "share": "share", "via": "unc"})
    monkeypatch.setattr(network, "unc_path_of", lambda path: BATO)
    calls = []
    timers = _hold_reload_timers(monkeypatch)
    monkeypatch.setattr(network, "reload_games", lambda host: calls.append(host))
    network.set_reload_after_save(True)
    written = []
    real = diskspace.fsutil.atomic_write
    monkeypatch.setattr(diskspace.fsutil, "atomic_write", lambda path, data: (written.append(str(path)), real(path, data))[1])
    rep, job = scan(client, {"convert": True})
    done = apply(client, job, ["./images/alpha-image.png", "./images/bravo-thumb.jpg"])
    assert done["optimized"] == 2 and done["converted"] == 1
    assert any(p.endswith("alpha-image.jpg") for p in written) and any(p.endswith("bravo-thumb.jpg") for p in written)
    assert (folder / ".gme-trash" / done["batch"] / "images" / "bravo-thumb.jpg").is_file()
    assert list((tmp_path / "app" / ".gme-backups" / "network").rglob("*.bak"))      # snapshot stays on this PC
    assert not (folder / ".gme-backups").exists()
    assert len(timers) == 1                                                          # one reload for the whole run
    timers[0].fire()
    assert calls == ["BATOCERA"]


# --- overview ---------------------------------------------------------------------

def test_overview_counts_disk_usage(folder, client):
    system = {"folder": "snes", "label": "SNES", "path": str(folder), "xml": str(folder / "gamelist.xml"), "known": True}
    res = overview.scan_system(system)
    assert res["disk_by_kind"]["video"] == 250_000
    assert res["disk_bytes"] == sum(res["disk_by_kind"].values()) == sum(
        p.stat().st_size for p in (folder / "images").iterdir()) + 250_000
    # the 1 MB default: only Alpha's PNG (every other fixture file stays under, including
    # Charlie's 1200×800 wheel, whose encoded size is close on some Pillow/zlib builds)
    heavy = sorted(p.name for p in (folder / "images").iterdir() if p.stat().st_size > 1024 * 1024)
    assert heavy == ["alpha-image.png"], heavy
    assert res["heavy_images"] == 1 and res["heavy_bytes"] == os.path.getsize(folder / "images" / "alpha-image.png")
    assert res["orphan_bytes"] == os.path.getsize(folder / "images" / "unused.png")


def test_usage_ignores_hidden_folders(folder):
    (folder / ".gme-trash" / "b").mkdir(parents=True)
    (folder / ".gme-trash" / "b" / "x.png").write_bytes(b"x" * 5000)
    usage = diskspace.Usage()
    mediacheck.find_orphans([("images", str(folder / "images"))], set(), usage=usage)
    assert usage.files == 6 and usage.by_kind["image"] == usage.bytes
