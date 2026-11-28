"""Collection health check: detection (classic and ES-DE layouts), fixes, quarantine."""
import json
import os

import pytest
from lxml import etree

from gme import health, history, jobs, mediacheck, xml_store
from tests.conftest import LOCAL
from tests.esde_tree import make_esde, picture

GAMELIST = """<?xml version="1.0"?>
<gameList>
  <game><path>./alpha.zip</path><name>Alpha</name><desc>Alpha desc</desc><releasedate>19910101T000000</releasedate>
    <genre>Action</genre><image>.\\images\\alpha-image.png</image></game>
  <game><path>./bravo.zip</path><name>Bravo</name><desc>Bravo desc</desc>
    <image>./images/bravo-gone.png</image><marquee>./images/bravo-marquee.png</marquee></game>
  <game><path>./charlie.zip</path><name>Charlie</name></game>
  <game><path>./ghost.zip</path><name>Ghost</name><desc>ROM gone</desc><releasedate>2000</releasedate></game>
  <game><path>./delta.zip</path><name>Delta</name><desc>d</desc><releasedate>2001</releasedate>
    <thumbnail>../shared/delta-box.png</thumbnail></game>
</gameList>
"""


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "roms" / "snes"
    (root / "images").mkdir(parents=True)
    (root / "videos").mkdir()
    (tmp_path / "roms" / "shared").mkdir()
    (root / "gamelist.xml").write_text(GAMELIST, encoding="utf-8")
    for rom in ("alpha", "bravo", "charlie", "delta"):
        (root / f"{rom}.zip").write_bytes(b"rom")
    files = {
        "images/alpha-image.png": b"a" * 10,        # linked with Windows separators
        "images/bravo-marquee.png": b"m",
        "images/Bravo-Image.PNG": b"B" * 20,        # the broken <image> has a file to relink to
        "images/charlie-thumb.JPG": b"c" * 30,      # Batocera-style name, upper-case extension
        "videos/charlie-video.mp4": b"v",
        "images/old-screen.png": b"o" * 100,        # unused
        "videos/old.mp4": b"o" * 1000,              # unused
        "images/notes.txt": b"not media",
    }
    for rel, data in files.items():
        (root / rel).write_bytes(data)
    (tmp_path / "roms" / "shared" / "delta-box.png").write_bytes(b"d")
    xml_store.set_gamelist_path(str(root / "gamelist.xml"))
    yield root
    xml_store.close_gamelist()
    jobs.reset()


def report(client):
    r = client.get("/api/health", headers=LOCAL)
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def on_disk(root):
    return {g.findtext("name"): g for g in etree.parse(str(root / "gamelist.xml")).getroot().findall("game")}


# --- detection ---------------------------------------------------------------------

def test_report_classic_layout(folder, client):
    data = report(client)
    assert data["games"] == 5 and data["profile"] is None
    relink = sorted((r["name"], r["tag"], r["value"], r["old"]) for r in data["relink"])
    assert relink == [
        ("Bravo", "image", "./images/Bravo-Image.PNG", "./images/bravo-gone.png"),
        ("Charlie", "thumbnail", "./images/charlie-thumb.JPG", ""),
        ("Charlie", "video", "./videos/charlie-video.mp4", ""),
    ]
    assert data["broken"] == []                       # Bravo's broken image is relinkable instead
    assert [m["name"] for m in data["roms_missing"]] == ["Ghost"]
    assert [(o["name"], o["tag"]) for o in data["outside"]] == [("Delta", "thumbnail")]
    assert sorted(o["path"] for o in data["orphans"]) == ["./images/old-screen.png", "./videos/old.mp4"]
    assert data["orphan_bytes"] == 1100
    entries = {e["name"]: e for e in data["entries"]}
    assert "image" not in entries["Alpha"]["missing_media"]          # .\images\… resolves
    assert entries["Alpha"]["missing_meta"] == ["developer", "publisher", "players", "rating"]
    assert entries["Charlie"]["missing_meta"][:3] == ["desc", "releasedate", "genre"]
    assert "thumbnail" not in entries["Charlie"]["missing_media"] and "image" in entries["Charlie"]["missing_media"]
    counts = data["media_counts"]
    assert counts["image"] == {"present": 1, "broken": 0, "missing": 3, "relink": 1}
    assert counts["thumbnail"]["present"] == 1 and counts["thumbnail"]["relink"] == 1
    assert data["quarantine"]["batches"] == 0


def test_broken_tag_without_file_is_listed(folder, client):
    (folder / "images" / "Bravo-Image.PNG").unlink()
    data = report(client)
    assert [(b["name"], b["tag"], b["value"]) for b in data["broken"]] == [("Bravo", "image", "./images/bravo-gone.png")]
    assert data["media_counts"]["image"]["broken"] == 1


def test_file_used_elsewhere_is_never_relinked(folder, client):
    xml = (folder / "gamelist.xml").read_text(encoding="utf-8").replace(
        "<name>Ghost</name>", "<name>Ghost</name><image>./images/charlie-thumb.JPG</image>")
    (folder / "gamelist.xml").write_text(xml, encoding="utf-8")
    xml_store.invalidate_cache()
    data = report(client)
    assert ("Charlie", "thumbnail") not in [(r["name"], r["tag"]) for r in data["relink"]]


def test_absolute_rom_path_outside_folder(folder, tmp_path, client):
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / "echo.zip").write_bytes(b"rom")
    xml = (folder / "gamelist.xml").read_text(encoding="utf-8").replace(
        "</gameList>", f"<game><path>{other / 'echo.zip'}</path><name>Echo</name></game></gameList>")
    (folder / "gamelist.xml").write_text(xml, encoding="utf-8")
    xml_store.invalidate_cache()
    data = report(client)
    assert ("Echo", "path") in [(o["name"], o["tag"]) for o in data["outside"]]
    assert "Echo" not in [m["name"] for m in data["roms_missing"]]


def test_scan_job_and_stop(folder, client):
    job = client.post("/api/health/scan", headers=LOCAL).get_json()["job"]
    done = jobs.wait(job["id"])
    assert done.state == "done" and done.result["games"] == 5


def test_esde_layout(tmp_path, client):
    paths = make_esde(tmp_path)
    xml_store.set_gamelist_path(paths["snes_xml"])
    try:
        data = report(client)
    finally:
        pass
    assert data["profile"] == "esde"
    assert data["relink"] == [] and data["broken"] == []
    entries = {e["name"]: e for e in data["entries"]}
    assert "thumbnail" not in entries["Alpha"]["missing_media"]        # covers/Alpha (Europe).png
    assert "thumbnail" in entries["Charlie"]["missing_media"]
    assert "video" not in entries["Bravo"]["missing_media"]            # videos/Multi/Bravo/Bravo.mp4
    orphans = [o["path"] for o in data["orphans"]]
    assert "@media/covers/Ghost.png" in orphans
    assert not any("Delta" in p for p in orphans)                     # a ROM not listed: not an orphan
    assert data["quarantine"]["root"] == os.path.join(paths["snes_media"], ".gme-trash")
    # quarantine in the media folder, then restore
    r = client.post("/api/health/apply", headers=LOCAL, json={"orphans": ["@media/covers/Ghost.png"]}).get_json()
    assert r["orphans"] == 1 and r["mode"] == "quarantine"
    assert not os.path.exists(os.path.join(paths["snes_media"], "covers", "Ghost.png"))
    assert os.path.isfile(os.path.join(paths["snes_media"], ".gme-trash", r["batch"], "covers", "Ghost.png"))
    assert "@media/covers/Ghost.png" not in [o["path"] for o in report(client)["orphans"]]
    client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": r["batch"]})
    assert os.path.isfile(os.path.join(paths["snes_media"], "covers", "Ghost.png"))
    xml_store.close_gamelist()


# --- fixes ------------------------------------------------------------------------

def test_relink_unlink_remove_in_one_save(folder, client):
    (folder / "images" / "Bravo-Image.PNG").unlink()           # Bravo's image: unlink instead
    job = client.post("/api/health/scan", headers=LOCAL).get_json()["job"]
    jobs.wait(job["id"])
    r = client.post("/api/health/apply", headers=LOCAL, json={
        "job": job["id"],
        "relink": [{"path": "./charlie.zip", "tag": "thumbnail"}, {"path": "./charlie.zip", "tag": "video"}],
        "unlink": [{"path": "./bravo.zip", "tag": "image"}, {"path": "./alpha.zip", "tag": "image"}],
        "remove": ["./ghost.zip", "./alpha.zip"],
    })
    data = r.get_json()
    assert (data["relinked"], data["unlinked"], data["removed"]) == (2, 1, 1)
    games = on_disk(folder)
    assert games["Charlie"].findtext("thumbnail") == "./images/charlie-thumb.JPG"
    assert games["Charlie"].findtext("video") == "./videos/charlie-video.mp4"
    assert games["Bravo"].find("image") is None and games["Bravo"].findtext("marquee")
    assert games["Alpha"].findtext("image") == ".\\images\\alpha-image.png"      # not broken: kept
    assert "Ghost" not in games and "Alpha" in games                              # Alpha's ROM exists
    assert (folder / "gamelist.xml.bak").exists()
    last = history.status(xml_store.XML_PATH)["undo"]
    assert last["label"]["key"] == "health"
    assert last["label"]["params"] == {"relinked": 2, "unlinked": 1, "removed": 1}


def test_relink_replaces_a_broken_value(folder, client):
    data = client.post("/api/health/apply", headers=LOCAL,
                       json={"relink": [{"path": "./bravo.zip", "tag": "image"}]}).get_json()
    assert data["relinked"] == 1
    assert on_disk(folder)["Bravo"].findtext("image") == "./images/Bravo-Image.PNG"


def test_stale_scan_is_refused(folder, client):
    job = client.post("/api/health/scan", headers=LOCAL).get_json()["job"]
    jobs.wait(job["id"])
    xml = (folder / "gamelist.xml").read_text(encoding="utf-8").replace("Charlie", "Charlie 2")
    (folder / "gamelist.xml").write_text(xml, encoding="utf-8")
    os.utime(folder / "gamelist.xml", (1, 1))
    xml_store.invalidate_cache()
    r = client.post("/api/health/apply", headers=LOCAL,
                    json={"job": job["id"], "relink": [{"path": "./charlie.zip", "tag": "video"}]})
    assert r.status_code == 409 and r.get_json()["code"] == "scan_stale"


def test_orphans_quarantine_by_default_and_restore(folder, client):
    data = client.post("/api/health/apply", headers=LOCAL, json={
        "orphans": ["./images/old-screen.png", "./images/alpha-image.png", "./gamelist.xml", "../x.png"],
    }).get_json()
    assert (data["orphans"], data["freed"], data["mode"]) == (1, 100, "quarantine")
    assert not (folder / "images" / "old-screen.png").exists()
    assert (folder / "images" / "alpha-image.png").exists()           # used: never touched
    batch = folder / ".gme-trash" / data["batch"]
    assert (batch / "images" / "old-screen.png").read_bytes() == b"o" * 100
    manifest = json.loads((batch / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["items"] == [{"path": "images/old-screen.png", "size": 100}]
    # the quarantine is not seen as media, nor as ROMs
    rep = report(client)
    assert [o["path"] for o in rep["orphans"]] == ["./videos/old.mp4"]
    assert rep["quarantine"]["files"] == 1 and rep["quarantine"]["bytes"] == 100
    listing = client.get("/api/health/quarantine", headers=LOCAL).get_json()["batches"]
    assert [(b["id"], b["count"], b["files"]) for b in listing] == [(data["batch"], 1, ["images/old-screen.png"])]
    r = client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": data["batch"]}).get_json()
    assert r["restored"] == 1 and r["conflicts"] == [] and r["batches"] == []
    assert (folder / "images" / "old-screen.png").read_bytes() == b"o" * 100
    assert not batch.exists()


def test_restore_keeps_a_file_that_came_back(folder, client):
    data = client.post("/api/health/apply", headers=LOCAL, json={"orphans": ["./videos/old.mp4"]}).get_json()
    (folder / "videos" / "old.mp4").write_bytes(b"new")
    r = client.post("/api/health/quarantine/restore", headers=LOCAL, json={"id": data["batch"]}).get_json()
    assert r["restored"] == 0 and r["conflicts"] == ["videos/old.mp4"]
    assert (folder / "videos" / "old.mp4").read_bytes() == b"new"
    assert (folder / ".gme-trash" / data["batch"] / "videos" / "old.mp4").exists()


def test_purge_and_bad_ids(folder, client):
    data = client.post("/api/health/apply", headers=LOCAL, json={"orphans": ["./videos/old.mp4"]}).get_json()
    for bad in ("../../etc", "", None, "20260101-000000-zzzzzz"):
        assert client.post("/api/health/quarantine/purge", headers=LOCAL, json={"id": bad}).status_code == 404
    r = client.post("/api/health/quarantine/purge", headers=LOCAL, json={"id": data["batch"]}).get_json()
    assert r["deleted"] == 1 and r["batches"] == []
    assert not (folder / ".gme-trash" / data["batch"]).exists()


def test_orphans_trash_and_delete_modes(folder, client, monkeypatch):
    trashed = []
    monkeypatch.setattr(health, "_trash", lambda full: (trashed.append(full), os.remove(full)))
    d = client.post("/api/health/apply", headers=LOCAL,
                    json={"orphans": ["./videos/old.mp4"], "orphan_mode": "trash"}).get_json()
    assert d["orphans"] == 1 and len(trashed) == 1
    d = client.post("/api/health/apply", headers=LOCAL,
                    json={"orphans": ["./images/old-screen.png"], "orphan_mode": "delete"}).get_json()
    assert d["orphans"] == 1 and not (folder / "images" / "old-screen.png").exists()
    assert not (folder / ".gme-trash").exists()
    bad = client.post("/api/health/apply", headers=LOCAL, json={"orphans": ["./videos/x"], "orphan_mode": "shred"})
    assert bad.status_code == 400


def test_trash_failure_is_reported(folder, client, monkeypatch):
    def no_bin(full):
        raise OSError("no Recycle Bin on this share")
    monkeypatch.setattr(health, "_trash", no_bin)
    d = client.post("/api/health/apply", headers=LOCAL,
                    json={"orphans": ["./videos/old.mp4"], "orphan_mode": "trash"}).get_json()
    assert d["orphans"] == 0 and d["failed"] == ["./videos/old.mp4"]
    assert (folder / "videos" / "old.mp4").exists()


def test_nothing_to_do(folder, client):
    assert client.post("/api/health/apply", headers=LOCAL, json={}).status_code == 400
    assert client.get("/api/health/quarantine", headers=LOCAL).get_json()["batches"] == []


def test_no_gamelist(client):
    xml_store.close_gamelist()
    assert client.get("/api/health", headers=LOCAL).status_code == 400


def test_find_orphans_shared_helper(tmp_path):
    (tmp_path / "images" / "sub").mkdir(parents=True)
    (tmp_path / "images" / ".gme-trash").mkdir()
    (tmp_path / "images" / "A.PNG").write_bytes(b"1")
    (tmp_path / "images" / "sub" / "b.Jpg").write_bytes(b"22")
    (tmp_path / "images" / ".gme-trash" / "c.png").write_bytes(b"3")
    (tmp_path / "images" / "readme.txt").write_bytes(b"4")
    used = {mediacheck._key(str(tmp_path / "images" / "A.PNG"))}
    files, orphans, size = mediacheck.find_orphans([("images", str(tmp_path / "images"))], used,
                                                   rel=lambda full: os.path.relpath(full, str(tmp_path)))
    assert files == 2 and size == 2
    assert [o["path"].replace(os.sep, "/") for o in orphans] == ["images/sub/b.Jpg"]


def test_network_gamelist_backup_local_reload_and_quarantine_on_share(folder, client, monkeypatch, tmp_path):
    """A gamelist on a Batocera share: the snapshot stays on this PC, one reload is
    asked after the save, unused media are set aside on the share itself (a rename)."""
    from gme import backups, network
    from tests.test_network import BATO, _hold_reload_timers
    monkeypatch.setattr(backups, "APP_DIR", str(tmp_path / "app"))
    monkeypatch.setattr(network, "location", lambda path: {"host": "BATOCERA", "share": "share", "via": "unc"})
    monkeypatch.setattr(network, "unc_path_of", lambda path: BATO)
    calls = []
    timers = _hold_reload_timers(monkeypatch)
    monkeypatch.setattr(network, "reload_games", lambda host: calls.append(host))
    network.set_reload_after_save(True)
    d = client.post("/api/health/apply", headers=LOCAL, json={
        "relink": [{"path": "./charlie.zip", "tag": "video"}], "orphans": ["./videos/old.mp4"],
    }).get_json()
    assert d["relinked"] == 1 and d["orphans"] == 1
    assert not (folder / ".gme-backups").exists()
    assert list((tmp_path / "app" / ".gme-backups" / "network").rglob("*.bak"))
    assert (folder / ".gme-trash" / d["batch"] / "videos" / "old.mp4").exists()
    assert len(timers) == 1
    timers[0].fire()
    assert calls == ["BATOCERA"]


def test_retrobat_downloaded_images_folder(folder, client):
    """RetroBat's own scraper: ./downloaded_images/<rom>-<type>.png, videos there too."""
    (folder / "downloaded_images").mkdir()
    (folder / "downloaded_images" / "charlie-marquee.png").write_bytes(b"m")
    (folder / "downloaded_images" / "charlie-video.MP4").write_bytes(b"v")
    (folder / "downloaded_images" / "gone-mix.png").write_bytes(b"x" * 7)
    (folder / "videos" / "charlie-video.mp4").unlink()
    data = report(client)
    found = {(r["name"], r["tag"]): r["value"] for r in data["relink"]}
    assert found[("Charlie", "marquee")] == "./downloaded_images/charlie-marquee.png"
    assert found[("Charlie", "video")] == "./downloaded_images/charlie-video.MP4"
    assert "./downloaded_images/gone-mix.png" in [o["path"] for o in data["orphans"]]
    assert "downloaded_images" in data["media_folders"]


def test_recheck_one_game_and_stale_job(folder, client):
    job = client.post("/api/health/scan", headers=LOCAL).get_json()["job"]
    job = jobs.wait(job["id"])
    assert job.state == "done"
    r = client.post("/api/health/recheck", headers=LOCAL,
                    json={"path": "./charlie.zip", "job": job.id}).get_json()
    assert r["stale"] is False and r["gone"] is False
    assert r["game"]["name"] == "Charlie"
    assert "desc" in r["game"]["missing_meta"]
    assert any(x["tag"] == "thumbnail" and "charlie-thumb" in x["value"].lower() for x in r["game"]["relink"])
    # Save a description: the job is stale, the game is no longer missing desc
    tree = xml_store.load_xml()
    charlie = next(g for g in tree.getroot().findall("game") if (g.findtext("path") or "") == "./charlie.zip")
    from lxml import etree as ET
    ET.SubElement(charlie, "desc").text = "Now complete"
    xml_store.save_xml(tree)
    r2 = client.post("/api/health/recheck", headers=LOCAL,
                     json={"path": "./charlie.zip", "job": job.id}).get_json()
    assert r2["stale"] is True
    assert "desc" not in r2["game"]["missing_meta"]
    assert any(x["tag"] == "thumbnail" for x in r2["game"]["relink"])
    gone = client.post("/api/health/recheck", headers=LOCAL,
                       json={"path": "./missing.zip", "job": job.id}).get_json()
    assert gone["gone"] is True and gone["game"] is None
    fresh = client.post("/api/health/recheck", headers=LOCAL, json={"job": job.id}).get_json()
    assert fresh["stale"] is True and fresh["game"] is None and "quarantine" in fresh


def test_inspect_game_matches_scan(folder):
    data = health.scan()
    one = health.inspect_game("./bravo.zip")
    assert one["name"] == "Bravo"
    assert {x["tag"] for x in one["relink"]} == {x["tag"] for x in data["relink"] if x["path"] == "./bravo.zip"}
    assert {x["tag"] for x in one["broken"]} == {x["tag"] for x in data["broken"] if x["path"] == "./bravo.zip"}
    assert one["roms_missing"] is None
    ghost = health.inspect_game("./ghost.zip")
    assert ghost["roms_missing"]["path"] == "./ghost.zip"
    assert health.inspect_game("./nope.zip") is None
