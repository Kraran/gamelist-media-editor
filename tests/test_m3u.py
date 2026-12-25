"""Create the .m3u playlists: multi-disc games found, named, written as RetroBat wants."""
import os

import pytest
from lxml import etree

from gme import history, jobs, m3u, xml_store
from tests.conftest import LOCAL

GAMELIST = """<?xml version="1.0"?>
<gameList>
  <game id="42" source="ScreenScraper.fr"><path>./Final Fantasy VII (USA) (Disc 1).chd</path><name>Final Fantasy VII (Disc 1)</name>
    <desc>Cloud</desc><image>./images/ff7-image.png</image><video>./videos/ff7.mp4</video><genre>RPG</genre><favorite>true</favorite></game>
  <game><path>.\\Final Fantasy VII (USA) (Disc 2).chd</path><name>Final Fantasy VII (Disc 2)</name></game>
  <game><path>./Delta (Disc 1).cue</path><name>Delta</name><desc>Delta desc</desc></game>
  <game><path>./Delta (Disc 1) (Track 2).bin</path><name>Delta track</name></game>
  <game><path>./Done (Disc 1).chd</path><name>Done</name><hidden>true</hidden></game>
  <game><path>./Done.m3u</path><name>Done</name><desc>kept</desc></game>
  <game><path>./QuackShot (USA).md</path><name>QuackShot</name></game>
  <game><path>./Solo (Disc 1).chd</path><name>Solo</name></game>
</gameList>
"""


def touch(path, data=b"disc"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "roms" / "psx"
    root.mkdir(parents=True)
    (root / "gamelist.xml").write_text(GAMELIST, encoding="utf-8")
    for n in (1, 2, 3):
        touch(root / f"Final Fantasy VII (USA) (Disc {n}).chd")
    for n in (1, 2):                                  # cue + tracks: the .cue is the disc
        touch(root / f"Delta (Disc {n}) (Track 1).bin")
        touch(root / f"Delta (Disc {n}) (Track 2).bin")
        (root / f"Delta (Disc {n}).cue").write_text(
            f'FILE "Delta (Disc {n}) (Track 1).bin" BINARY\nFILE "Delta (Disc {n}) (Track 2).bin" BINARY\n')
    for n in (1, 2):
        touch(root / f"Echo (Disk {n} of 2).adf")
        touch(root / f"Done (Disc {n}).chd")
        touch(root / f"Conf (Disc {n}).chd")
        touch(root / "Sub Game" / f"Sub Game (Europe) (Disc {n}).chd")
    (root / "Done.m3u").write_bytes(b"Done (Disc 1).chd\r\nDone (Disc 2).chd\r\n")
    (root / "Conf.m3u").write_bytes(b"Conf (Disc 1).chd\n")
    touch(root / "Solo (Disc 1).chd")
    touch(root / "Gap (Disc 1).chd")
    touch(root / "Gap (Disc 3).chd")
    touch(root / "Twin (Disc 1).chd")
    touch(root / "Twin [Disc 1].chd")
    touch(root / "Split (Disc 1).chd")
    touch(root / "elsewhere" / "Split (Disc 2).chd")
    touch(root / "QuackShot (USA).md")
    touch(root / "images" / "ff7-image.png", b"png")
    touch(root / "images" / "Media (Disc 1).chd")     # media folders are never scanned
    touch(root / "images" / "Media (Disc 2).chd")
    xml_store.set_gamelist_path(str(root / "gamelist.xml"))
    yield root
    xml_store.close_gamelist()


def report(client, *paths):
    r = client.get("/api/m3u", headers=LOCAL, query_string=[("path", p) for p in paths])
    assert r.status_code == 200
    return r.get_json()


def groups(data):
    return {g["file"]: g for g in data["groups"]}


def problems(data):
    return {g["name"]: g["problem"] for g in data["problems"]}


def on_disk(folder):
    return etree.parse(str(folder / "gamelist.xml")).getroot().findall("game")


def by_path(folder):
    return {g.findtext("path"): g for g in on_disk(folder)}


# --- names ------------------------------------------------------------------------------

@pytest.mark.parametrize("stem, name, disc", [
    ("Final Fantasy VII (Disc 1)", "Final Fantasy VII", 1),
    ("Final Fantasy VII (USA) (Disc 3)", "Final Fantasy VII (USA)", 3),
    ("Game (USA) (Disc 2) (Rev 1)", "Game (USA) (Rev 1)", 2),
    ("Game (Disk 1 of 3)", "Game", 1),
    ("Game (1987)(Ocean)(Disk 2 of 3)", "Game (1987)(Ocean)", 2),
    ("Game (Disk 1 of 2)(Side B)", "Game", 1),
    ("Game (Disc 1 Side A)", "Game", 1),
    ("Game (Disk A)", "Game", 1),
    ("Game (Disk b)", "Game", 2),
    ("Game (Disc II)", "Game", 2),
    ("Game (Disc One)", "Game", 1),
    ("Game [Disc 01]", "Game", 1),
    ("Game (CD2)", "Game", 2),
    ("Game (CD 1 of 2)", "Game", 1),
    ("Game - Disc 2", "Game", 2),
    ("Game_Disk2 (Fr)", "Game (Fr)", 2),
    ("DISC STATION (disc 2)", "DISC STATION", 2),
])
def test_disc_tags(stem, name, disc):
    found = m3u.disc_tag(stem)
    assert found is not None and found[0] == name and found[1]["disc"] == disc


@pytest.mark.parametrize("stem", ["QuackShot (USA)", "Game (CD32)", "Game (CD-i)", "Game (Disc Edition)",
                                  "Game (Disk Version)", "Disc Jockey", "Discworld (Europe)", "Game (Disk)"])
def test_no_disc_tag(stem):
    assert m3u.disc_tag(stem) is None


def test_side_order():
    files = [{"full": n, "kind": "num", **m3u.disc_tag(n)[1]} for n in
             ("G (Disk 2 of 2)(Side A)", "G (Disk 1 of 2)(Side B)", "G (Disk 1 of 2)(Side A)")]
    assert [f["full"] for f in m3u._order(files)[0]] == [
        "G (Disk 1 of 2)(Side A)", "G (Disk 1 of 2)(Side B)", "G (Disk 2 of 2)(Side A)"]


def test_file_format():
    data = m3u.m3u_bytes(["Final Fantasy VII (Disc 1).chd", "Final Fantasy VII (Disc 2).chd"])
    assert data == b"Final Fantasy VII (Disc 1).chd\nFinal Fantasy VII (Disc 2).chd\n"
    assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data and b"\n\n" not in data


# --- report -----------------------------------------------------------------------------

def test_report_whole_system(folder, client):
    data = report(client)
    g = groups(data)
    assert set(g) == {"Final Fantasy VII (USA).m3u", "Delta.m3u", "Echo.m3u", "Done.m3u", "Conf.m3u", "Sub Game (Europe).m3u"}
    ff7 = g["Final Fantasy VII (USA).m3u"]
    assert ff7["m3u"] == "./Final Fantasy VII (USA).m3u" and ff7["status"] == "new"
    assert ff7["lines"] == [f"Final Fantasy VII (USA) (Disc {n}).chd" for n in (1, 2, 3)]
    assert [d["in_gamelist"] for d in ff7["discs"]] == [True, True, False]
    assert ff7["entry"] == "add" and ff7["entry_name"] == "Final Fantasy VII"
    assert ff7["hide"] == ["./Final Fantasy VII (USA) (Disc 1).chd", ".\\Final Fantasy VII (USA) (Disc 2).chd"]
    assert g["Delta.m3u"]["lines"] == ["Delta (Disc 1).cue", "Delta (Disc 2).cue"]       # never the .bin tracks
    assert g["Echo.m3u"]["lines"] == ["Echo (Disk 1 of 2).adf", "Echo (Disk 2 of 2).adf"]
    sub = g["Sub Game (Europe).m3u"]
    assert sub["m3u"] == "./Sub Game/Sub Game (Europe).m3u"
    assert sub["lines"] == ["Sub Game (Europe) (Disc 1).chd", "Sub Game (Europe) (Disc 2).chd"]   # bare names
    done = g["Done.m3u"]
    assert done["status"] == "exists" and done["entry"] == "ok" and done["hide"] == [] and not done["todo"]
    conf = g["Conf.m3u"]
    assert conf["status"] == "conflict" and conf["existing"] == ["Conf (Disc 1).chd"]
    assert problems(data) == {"Solo": "single", "Gap": "incomplete", "Twin": "duplicate", "Split": "split"}
    assert data["selection"] is None


def test_mixed_formats(folder, client):
    (folder / "Echo (Disk 1 of 2).zip").write_bytes(b"z")
    g = groups(report(client))["Echo.m3u"]
    assert g["lines"] == ["Echo (Disk 1 of 2).adf", "Echo (Disk 2 of 2).adf"]
    assert g["ignored"] == ["Echo (Disk 1 of 2).zip"] and "formats" in g["warnings"]
    (folder / "Echo (Disk 2 of 2).zip").write_bytes(b"z")                # two full sets: no choice made
    assert problems(report(client))["Echo"] == "formats"


def test_selection_takes_the_whole_set(folder, client):
    data = report(client, ".\\Final Fantasy VII (USA) (Disc 2).chd", "./QuackShot (USA).md")
    assert list(groups(data)) == ["Final Fantasy VII (USA).m3u"]
    ff7 = data["groups"][0]
    assert [d["selected"] for d in ff7["discs"]] == [False, True, False]
    assert len(ff7["lines"]) == 3                                       # the other discs come along
    assert data["selection"] == {"games": 2, "matched": 1}
    assert data["problems"] == []


def test_arcade_chd_are_not_discs(tmp_path, client):
    root = tmp_path / "roms" / "mame"
    root.mkdir(parents=True)
    (root / "gamelist.xml").write_text("<gameList><game><path>./kinst.zip</path><name>KI</name></game></gameList>")
    touch(root / "kinst.zip")
    touch(root / "kinst" / "kinst (Disc 1).chd")
    touch(root / "kinst (Disc 1).chd")
    touch(root / "kinst (Disc 2).chd")
    xml_store.set_gamelist_path(str(root / "gamelist.xml"))
    try:
        data = report(client)
        assert data["arcade"] and data["groups"] == [] and data["problems"] == []
    finally:
        xml_store.close_gamelist()


# --- apply ------------------------------------------------------------------------------

def scan_job(client, paths=None):
    job = client.post("/api/m3u/scan", headers=LOCAL, json={"paths": paths} if paths is not None else {}).get_json()["job"]
    done = jobs.wait(job["id"])
    assert done.state == "done"
    return done


def test_apply_writes_the_playlist_and_the_gamelist(folder, client):
    roms_before = {p: p.stat().st_mtime_ns for p in folder.rglob("*") if p.is_file() and p.suffix != ".xml"}
    job = scan_job(client)
    r = client.post("/api/m3u/apply", headers=LOCAL, json={
        "job": job.id, "create": ["./Final Fantasy VII (USA).m3u", "./Sub Game/Sub Game (Europe).m3u", "./Conf.m3u"]})
    data = r.get_json()
    assert r.status_code == 200, data
    assert (data["written"], data["added"], data["hidden"]) == (2, 2, 2)
    assert data["skipped"] == [{"m3u": "./Conf.m3u", "reason": "exists"}]     # not overwritten unless asked
    raw = (folder / "Final Fantasy VII (USA).m3u").read_bytes()
    assert raw == (b"Final Fantasy VII (USA) (Disc 1).chd\nFinal Fantasy VII (USA) (Disc 2).chd\n"
                   b"Final Fantasy VII (USA) (Disc 3).chd\n")
    assert (folder / "Sub Game" / "Sub Game (Europe).m3u").read_bytes() == \
        b"Sub Game (Europe) (Disc 1).chd\nSub Game (Europe) (Disc 2).chd\n"
    assert (folder / "Conf.m3u").read_bytes() == b"Conf (Disc 1).chd\n"
    # ROMs untouched: only the two .m3u are new
    for p, mtime in roms_before.items():
        assert p.exists() and p.stat().st_mtime_ns == mtime
    games = by_path(folder)
    new = games["./Final Fantasy VII (USA).m3u"]
    assert new.findtext("name") == "Final Fantasy VII"
    assert (new.findtext("desc"), new.findtext("image"), new.findtext("video"), new.findtext("genre")) == \
        ("Cloud", "./images/ff7-image.png", "./videos/ff7.mp4", "RPG")
    assert new.get("id") == "42" and new.find("hidden") is None
    order = [g.findtext("path") for g in on_disk(folder)]
    assert order.index("./Final Fantasy VII (USA).m3u") == order.index("./Final Fantasy VII (USA) (Disc 1).chd") - 1
    assert games["./Final Fantasy VII (USA) (Disc 1).chd"].findtext("hidden") == "true"
    assert games[".\\Final Fantasy VII (USA) (Disc 2).chd"].findtext("hidden") == "true"
    assert games["./Final Fantasy VII (USA) (Disc 1).chd"].findtext("image") == "./images/ff7-image.png"  # kept
    assert games["./Sub Game/Sub Game (Europe).m3u"].findtext("name") == "Sub Game (Europe)"
    assert (folder / "gamelist.xml.bak").exists()
    last = history.status(xml_store.XML_PATH)["undo"]
    assert last["label"] == {"key": "m3u", "params": {"created": 2, "added": 2, "hidden": 2}}
    assert last["written"] == 2
    # One undo step puts the gamelist back; the playlists stay on disk
    r = client.post("/api/history/undo", headers=LOCAL, json={})
    assert r.status_code == 200
    assert "./Final Fantasy VII (USA).m3u" not in by_path(folder)
    assert (folder / "Final Fantasy VII (USA).m3u").exists()
    # Scanned again: the playlist is there, the gamelist still has to follow
    ff7 = groups(report(client))["Final Fantasy VII (USA).m3u"]
    assert ff7["status"] == "exists" and ff7["entry"] == "add" and ff7["todo"]


def test_overwrite_on_request_and_no_hiding(folder, client):
    job = scan_job(client)
    data = client.post("/api/m3u/apply", headers=LOCAL, json={
        "job": job.id, "create": ["./Conf.m3u"], "overwrite": ["./Conf.m3u"], "hide": False}).get_json()
    assert (data["written"], data["overwritten"], data["hidden"]) == (1, 1, 0)
    assert (folder / "Conf.m3u").read_bytes() == b"Conf (Disc 1).chd\nConf (Disc 2).chd\n"
    assert by_path(folder)["./Conf.m3u"].findtext("name") == "Conf"


def test_existing_entry_is_filled_not_replaced(folder, client):
    (folder / "Done (Disc 2).chd").unlink()
    (folder / "Done (Disc 2).chd").write_bytes(b"d")
    xml = (folder / "gamelist.xml").read_text(encoding="utf-8").replace(
        "<name>Done</name><hidden>true</hidden>",
        "<name>Done</name><hidden>true</hidden><desc>disc desc</desc><genre>Puzzle</genre>")
    (folder / "gamelist.xml").write_text(xml, encoding="utf-8")
    xml_store.invalidate_cache()
    g = groups(report(client))["Done.m3u"]
    assert (g["status"], g["entry"]) == ("exists", "fill")
    data = client.post("/api/m3u/apply", headers=LOCAL, json={"create": ["./Done.m3u"]}).get_json()
    assert (data["written"], data["filled"]) == (0, 1)
    done = by_path(folder)["./Done.m3u"]
    assert done.findtext("desc") == "kept" and done.findtext("genre") == "Puzzle"
    assert len([p for p in by_path(folder) if p == "./Done.m3u"]) == 1
    assert (folder / "Done.m3u").read_bytes() == b"Done (Disc 1).chd\r\nDone (Disc 2).chd\r\n"   # left as it was


def test_stale_scan_is_refused(folder, client):
    job = scan_job(client)
    xml = (folder / "gamelist.xml").read_text(encoding="utf-8").replace("QuackShot", "QuackShot 2")
    (folder / "gamelist.xml").write_text(xml, encoding="utf-8")
    os.utime(folder / "gamelist.xml", (1, 1))
    xml_store.invalidate_cache()
    r = client.post("/api/m3u/apply", headers=LOCAL, json={"job": job.id, "create": ["./Echo.m3u"]})
    assert r.status_code == 409 and r.get_json()["code"] == "scan_stale"
    assert not (folder / "Echo.m3u").exists()


def test_playlist_created_meanwhile_is_left_alone(folder, client):
    job = scan_job(client)
    (folder / "Echo.m3u").write_bytes(b"mine\n")
    data = client.post("/api/m3u/apply", headers=LOCAL, json={"job": job.id, "create": ["./Echo.m3u"]}).get_json()
    assert data["written"] == 0 and data["skipped"] == [{"m3u": "./Echo.m3u", "reason": "changed"}]
    assert (folder / "Echo.m3u").read_bytes() == b"mine\n"


def test_selection_job_only_writes_its_sets(folder, client):
    job = scan_job(client, ["./Delta (Disc 1).cue"])
    assert [g["file"] for g in job.result["groups"]] == ["Delta.m3u"]
    data = client.post("/api/m3u/apply", headers=LOCAL, json={
        "job": job.id, "create": ["./Delta.m3u", "./Echo.m3u"]}).get_json()
    assert data["written"] == 1 and not (folder / "Echo.m3u").exists()
    assert (folder / "Delta.m3u").read_bytes() == b"Delta (Disc 1).cue\nDelta (Disc 2).cue\n"
    games = by_path(folder)
    assert games["./Delta.m3u"].findtext("desc") == "Delta desc"
    assert games["./Delta (Disc 1).cue"].findtext("hidden") == "true"
    assert games["./Delta (Disc 1) (Track 2).bin"].find("hidden") is None      # a track, not a disc


def test_playlist_with_folder_prefix_is_offered_again(folder, client):
    (folder / "Done.m3u").write_bytes(b"./Done (Disc 1).chd\n./Done (Disc 2).chd\n")
    done = groups(report(client))["Done.m3u"]
    assert done["status"] == "conflict" and done["existing"] == ["./Done (Disc 1).chd", "./Done (Disc 2).chd"]


def test_nothing_to_do(folder, client):
    r = client.post("/api/m3u/apply", headers=LOCAL, json={"create": []})
    assert r.status_code == 400
