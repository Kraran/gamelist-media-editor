"""Actions › Disk-space cleanup: the report, the settings, a preview, the optimization
(progress, Stop, restore), the unused media, and the way in from the overview."""
import os
import threading

import pytest
from lxml import etree
from PIL import Image

from gme import diskspace, overview, thumbs
from tests.disk_tree import picture_file

pytestmark = pytest.mark.e2e
SHOTS = os.environ.get("GME_SHOTS")


@pytest.fixture
def heavy(gamelist, monkeypatch, tmp_path):
    """alpha: 1600×1200 PNG photo, bravo: transparent 1200×800 wheel, charlie: a light
    thumbnail, plus an unused picture and a video."""
    monkeypatch.setattr(thumbs, "CACHE_DIR", str(tmp_path / "thumb-cache"))
    monkeypatch.setattr(diskspace, "WORKERS", 1)
    folder = gamelist.parent
    (folder / "images").mkdir()
    (folder / "videos").mkdir()
    picture_file(folder / "images" / "alpha-image.png", (1600, 1200), 11)
    picture_file(folder / "images" / "bravo-wheel.png", (1200, 800), 12, alpha=True)
    Image.new("RGB", (64, 48), (60, 160, 60)).save(folder / "images" / "charlie-thumb.png")
    Image.new("RGB", (64, 48), (60, 60, 200)).save(folder / "images" / "old.png")
    (folder / "videos" / "alpha.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 4000)
    xml = gamelist.read_text(encoding="utf-8").replace(
        "<name>Alpha</name>", "<name>Alpha</name><image>./images/alpha-image.png</image>"
        "<video>./videos/alpha.mp4</video>", 1).replace(
        "<name>Bravo</name>", "<name>Bravo</name><wheel>./images/bravo-wheel.png</wheel>", 1).replace(
        "<name>Charlie</name>", "<name>Charlie</name><thumbnail>./images/charlie-thumb.png</thumbnail>", 1)
    gamelist.write_text(xml, encoding="utf-8")
    opt = diskspace.load_options()
    opt["min_size_kb"] = 150
    diskspace.save_options(opt)
    return folder


def open_disk(page):
    page.click("#btn-actions")
    page.click("#btn-disk")
    page.wait_for_selector("#disk-stats .stat-card")
    page.wait_for_function("!document.querySelector('#disk-intro .busy-line')")


def confirm(page):
    page.wait_for_selector("#confirm-modal.open")
    page.click("#confirm-ok")
    page.wait_for_function("!document.getElementById('confirm-modal').classList.contains('open')")


def big_rows(page):
    return page.locator("[data-disk-row]").evaluate_all("els => els.map(e => e.value)")


def games_on_disk(folder):
    return {g.findtext("name"): g for g in etree.parse(str(folder / "gamelist.xml")).getroot().findall("game")}


def test_report_preview_optimize_and_restore(page, heavy):
    page.reload()                                          # the media were added after the page loaded
    page.wait_for_selector("#game-list .game-item")
    before = {p.name: p.stat().st_size for p in (heavy / "images").iterdir()}
    open_disk(page)
    assert "Nettoyage de l'espace disque" in page.inner_text("#disk-title")
    assert sorted(big_rows(page)) == ["./images/alpha-image.png", "./images/bravo-wheel.png"]
    usage = page.inner_text(".disk-usage")
    assert "Vidéo" in usage and "Inutilisés" in usage
    assert page.is_checked("input[name='disk-mode'][value='quarantine']")
    assert "−" in page.inner_text("#disk-total")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "disk-e2e-report.png"))

    # Settings: no resizing and a high size threshold leave the two files out, the defaults bring them back
    page.click("#disk-settings summary")
    page.fill("#disk-opt-size", "4096")
    page.uncheck("#disk-opt-resize")
    page.click("[data-disk-act='settings-apply']")
    page.wait_for_selector("#disk-body .bulk-empty")
    assert big_rows(page) == []
    page.click("[data-disk-act='settings-reset']")
    page.wait_for_function("document.querySelectorAll('[data-disk-row]').length === 2")

    # Preview: before/after, the file is untouched
    page.click("[data-disk-act='preview'][data-disk-path='./images/alpha-image.png']")
    page.wait_for_selector(".disk-compare img[alt='Après']")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "disk-e2e-preview.png"))
    assert (heavy / "images" / "alpha-image.png").stat().st_size == before["alpha-image.png"]
    page.click("[data-disk-act='back']")
    page.wait_for_selector("[data-disk-row]")

    # Optimize only alpha: confirmation, progress, summary, original in the quarantine
    page.uncheck("[data-disk-row][value='./images/bravo-wheel.png']")
    page.click("[data-disk-act='optimize']")
    assert "./images/alpha-image.png" in page.inner_text("#confirm-body")
    assert ".gme-trash" in page.inner_text("#confirm-body")
    confirm(page)
    page.wait_for_selector("#disk-run")
    assert "1 image(s) allégée(s)" in page.inner_text("#disk-run")
    after = (heavy / "images" / "alpha-image.png").stat().st_size
    assert after < before["alpha-image.png"]
    with Image.open(heavy / "images" / "alpha-image.png") as im:
        assert im.size[0] <= 1280 and im.size[0] / im.size[1] == pytest.approx(4 / 3, abs=0.01)
    assert list((heavy / ".gme-trash").glob("*/images/alpha-image.png"))
    assert (heavy / "images" / "bravo-wheel.png").stat().st_size == before["bravo-wheel.png"]
    page.wait_for_selector("#disk-quarantine:not([hidden])")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "disk-e2e-done.png"))

    # Restore the original from the summary
    page.click("#disk-run [data-disk-act='restore']")
    page.wait_for_function("document.querySelector('#disk-quarantine').hidden")
    assert (heavy / "images" / "alpha-image.png").stat().st_size == before["alpha-image.png"]
    page.wait_for_function("document.querySelectorAll('[data-disk-row]').length === 2")


def test_stop_keeps_what_is_done(page, heavy, monkeypatch):
    """Stop: the file in progress ends, the next ones are not touched, the summary says so."""
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    first, release = threading.Event(), threading.Event()
    real = diskspace.optimize_image

    def slow(*a, **kw):
        if not first.is_set():
            first.set()
            release.wait(10)
        return real(*a, **kw)
    open_disk(page)                                        # the scan ran with the real function
    monkeypatch.setattr(diskspace, "optimize_image", slow)
    page.click("[data-disk-act='optimize']")
    confirm(page)
    page.wait_for_selector("#disk-intro .job-stop")
    assert first.wait(10)
    page.click("#disk-intro .job-stop")
    release.set()
    page.wait_for_selector("#disk-run")
    assert "arrêté" in page.inner_text("#disk-run")
    sizes = [p.stat().st_size for p in (heavy / "images").glob("*.png") if p.name != "old.png" and p.name != "charlie-thumb.png"]
    assert len(sizes) == 2 and max(sizes) > 150 * 1024          # at least one is still the original


def test_convert_updates_the_gamelist(page, heavy):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    open_disk(page)
    page.click("#disk-settings summary")
    page.check("#disk-opt-convert")
    page.click("[data-disk-act='settings-apply']")
    page.wait_for_selector(".disk-row:has([data-disk-row][value='./images/alpha-image.png']) .ov-chip:text-is('convertie en JPEG')")
    assert page.locator(".disk-row:has([data-disk-row][value='./images/bravo-wheel.png']) .ov-chip:text-is('convertie en JPEG')").count() == 0
    page.click("[data-disk-act='optimize']")
    assert "extension" in page.inner_text("#confirm-body")
    confirm(page)
    page.wait_for_selector("#disk-run")
    games = games_on_disk(heavy)
    assert games["Alpha"].findtext("image") == "./images/alpha-image.jpg"
    assert (heavy / "images" / "alpha-image.jpg").exists() and not (heavy / "images" / "alpha-image.png").exists()
    assert games["Bravo"].findtext("wheel") == "./images/bravo-wheel.png"       # transparent: never a JPEG
    # The edited game shows the new picture
    page.click("#disk-cancel")
    page.wait_for_function("!document.getElementById('disk-modal').classList.contains('open')")
    page.click("#game-list .game-item:has-text('Alpha')")
    page.wait_for_function("document.getElementById('game-path').textContent === './alpha.zip'")


def test_unused_media_are_quarantined(page, heavy):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    open_disk(page)
    page.click("[data-disk-act='unused']")
    assert "./images/old.png" in page.inner_text("#confirm-body")
    confirm(page)
    page.wait_for_function("!document.querySelector('[data-kind=\"unused\"]')")
    assert not (heavy / "images" / "old.png").exists()
    assert list((heavy / ".gme-trash").glob("*/images/old.png"))


def test_overview_column_and_button(page, heavy):
    root = heavy.parent                                   # tmp/roms/snes ... the gamelist's folder is tmp
    overview.reset()
    page.click("#btn-open-gamelist")
    page.wait_for_selector("#open-gamelist-modal.open")
    page.wait_for_selector("#open-gl-root:not([hidden])")
    page.click("#open-gl-root")
    page.wait_for_selector("#overview-modal.open #overview-table")
    page.wait_for_function("document.getElementById('overview-progress').hidden")
    assert page.locator("#overview-table [data-ov-sort='disk_bytes']").count() == 1
    page.click("[data-ov-disk]")
    page.wait_for_selector("#disk-modal.open #disk-stats .stat-card")
    overview.reset()
