"""Actions › Health check: the report, its filters, confirmed fixes, the quarantine,
and the way in from the multi-system overview."""
import os

import pytest
from lxml import etree
from PIL import Image

from gme import overview, thumbs

pytestmark = pytest.mark.e2e
SHOTS = os.environ.get("GME_SHOTS")


@pytest.fixture
def sick(gamelist, monkeypatch, tmp_path):
    """alpha: linked image; bravo: link to a missing file; charlie: a thumbnail to
    relink; ghost: ROM gone; images/old.png and videos/old.mp4: unused."""
    monkeypatch.setattr(thumbs, "CACHE_DIR", str(tmp_path / "thumb-cache"))
    folder = gamelist.parent
    (folder / "images").mkdir()
    (folder / "videos").mkdir()
    Image.new("RGB", (64, 48), (200, 60, 60)).save(folder / "images" / "alpha-image.png")
    Image.new("RGB", (64, 48), (60, 160, 60)).save(folder / "images" / "charlie-thumb.PNG")
    Image.new("RGB", (64, 48), (60, 60, 200)).save(folder / "images" / "old.png")
    (folder / "videos" / "old.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 500)
    xml = gamelist.read_text(encoding="utf-8").replace(
        "<name>Alpha</name>", "<name>Alpha</name><image>./images/alpha-image.png</image>", 1).replace(
        "<name>Bravo</name>", "<name>Bravo</name><image>./images/gone.png</image>", 1).replace(
        "</gameList>", "<game><path>./ghost.zip</path><name>Ghost</name><desc>Gone</desc></game></gameList>")
    gamelist.write_text(xml, encoding="utf-8")
    return folder


def open_health(page):
    page.click("#btn-actions")
    page.click("#btn-health")
    page.wait_for_selector("#health-stats .health-card")


def card(page, cat):
    return page.inner_text(f"[data-health-cat='{cat}'] .rc-stat-n")


def confirm(page):
    page.wait_for_selector("#confirm-modal.open")
    page.click("#confirm-ok")
    page.wait_for_function("!document.getElementById('confirm-modal').classList.contains('open')")


def rescanned(page, kind, n):
    """Wait for the report scanned again after a fix: section ``kind`` has ``n`` rows."""
    page.wait_for_function(
        "([k, n]) => !document.querySelector('#health-intro .busy-line') && "
        "document.querySelectorAll(`[data-health-row='${k}']`).length === n", arg=[kind, n])


def games_on_disk(folder):
    return {g.findtext("name"): g for g in etree.parse(str(folder / "gamelist.xml")).getroot().findall("game")}


def test_report_fixes_and_quarantine(page, sick):
    page.reload()                                          # the media were added after the page loaded
    page.wait_for_selector("#game-list .game-item")
    open_health(page)
    assert card(page, "orphans") == "2" and card(page, "paths") == "2"     # bravo's link, ghost's ROM
    assert page.locator("[data-health-row='relink']").count() == 1
    assert "charlie-thumb.PNG" in page.inner_text(".health-section[data-kind='relink']")
    assert page.is_checked("input[name='health-mode'][value='quarantine']")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "health-e2e-report.png"))

    # Relink: confirmed, one save
    page.click(".health-section[data-kind='relink'] [data-health-act='relink']")
    assert "Relier 1 média" in page.inner_text("#confirm-title")
    confirm(page)
    rescanned(page, "relink", 0)
    assert games_on_disk(sick)["Charlie"].findtext("thumbnail") == "./images/charlie-thumb.PNG"

    # Broken link: the tag goes, no file is touched
    page.click(".health-section[data-kind='broken'] [data-health-act]")
    confirm(page)
    rescanned(page, "broken", 0)
    assert games_on_disk(sick)["Bravo"].find("image") is None

    # Unused media: quarantine by default, then restore
    page.uncheck("[data-health-row='orphans'][value='./videos/old.mp4']")
    page.click(".health-section[data-kind='orphans'] [data-health-act='orphans']")
    assert "./images/old.png" in page.inner_text("#confirm-body")
    assert ".gme-trash" in page.inner_text("#confirm-body")
    confirm(page)
    rescanned(page, "orphans", 1)
    assert not (sick / "images" / "old.png").exists() and (sick / "videos" / "old.mp4").exists()
    assert list((sick / ".gme-trash").glob("*/images/old.png"))
    page.wait_for_selector("#health-quarantine:not([hidden])")
    assert "Quarantaine (1)" in page.inner_text("#health-quarantine")
    page.click("#health-quarantine")
    page.wait_for_selector(".health-batch [data-health-restore]")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "health-e2e-quarantine.png"))
    page.click(".health-batch [data-health-restore]")
    page.wait_for_function("document.getElementById('health-quarantine').hidden")
    assert (sick / "images" / "old.png").exists()

    # Missing ROM: removed from the gamelist after a confirmation
    page.click("[data-health-cat='paths']")
    page.click(".health-section[data-kind='roms'] [data-health-act='remove']")
    assert "Ghost" in page.inner_text("#confirm-body")
    confirm(page)
    rescanned(page, "roms", 0)
    assert "Ghost" not in games_on_disk(sick)
    page.wait_for_function("![...document.querySelectorAll('#game-list .game-item')].some(e => e.textContent.includes('Ghost'))")


def test_filters_select_and_open(page, sick):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    open_health(page)
    page.click("[data-health-cat='meta']")
    page.wait_for_selector(".health-section[data-kind='meta']")
    assert page.locator(".health-section").count() == 1
    meta = page.inner_text(".health-section[data-kind='meta']")
    assert "Charlie" in meta and "Alpha" in meta                 # Alpha has no date
    # Only the description: Alpha and Bravo have one
    page.click("#health-pick-meta summary")
    page.uncheck("[data-health-meta='releasedate']")
    page.wait_for_function("!document.querySelector(\".health-section[data-kind='meta']\").textContent.includes('Alpha')")
    page.fill("#health-search", "char")
    page.wait_for_function("document.querySelectorAll(\"[data-health-row='meta']\").length === 1")
    page.click(".health-section[data-kind='meta'] [data-health-act='select']")
    page.wait_for_function("!document.getElementById('health-modal').classList.contains('open')")
    assert page.inner_text("#list-selection-count") == "1 coché(s)"
    # Open a game from the report (the last report is kept, with its search)
    open_health(page)
    page.wait_for_function("document.getElementById('health-search').value === 'char'")
    page.fill("#health-search", "")
    page.click("[data-health-cat='paths']")
    page.wait_for_selector(".health-section[data-kind='roms'] [data-health-open='./ghost.zip']")
    page.click(".health-section[data-kind='roms'] [data-health-open='./ghost.zip']")
    page.wait_for_function("!document.getElementById('health-modal').classList.contains('open')")
    page.wait_for_function("document.getElementById('game-path').textContent === './ghost.zip'")


def test_all_good_and_escape(page, gamelist):
    open_health(page)
    page.click("[data-health-cat='orphans']")
    page.wait_for_selector(".rc-all-good")
    page.keyboard.press("Escape")
    page.wait_for_function("!document.getElementById('health-modal').classList.contains('open')")


def test_from_the_overview(page, gamelist):
    root = gamelist.parent.parent
    nes = root / "nes"
    (nes / "images").mkdir(parents=True)
    (nes / "gamelist.xml").write_text(
        "<gameList><game><path>./zelda.nes</path><name>Zelda</name></game></gameList>", encoding="utf-8")
    (nes / "zelda.nes").write_bytes(b"rom")
    (nes / "images" / "unused.png").write_bytes(b"x" * 10)
    overview.reset()
    page.click("#btn-open-gamelist")
    page.wait_for_selector("#open-gl-root:not([hidden])")
    page.click("#open-gl-root")
    page.wait_for_selector("#overview-modal.open #overview-table")
    page.wait_for_function("document.getElementById('overview-progress').hidden")
    row = "#overview-table tbody tr:has(.ov-name:text-is('Nintendo (NES)'))"
    assert page.inner_text(f"{row} td:nth-last-child(2)").strip() == "1"            # one unused media
    page.click(f"{row} [data-ov-health]")
    page.wait_for_selector("#health-modal.open #health-stats .health-card")
    page.wait_for_function("/nes[\\\\/]gamelist\\.xml$/.test(window.__gmeXmlPath)")
    assert card(page, "orphans") == "1"
    overview.reset()



def test_confirm_offers_permanent_delete(page, sick):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    open_health(page)
    page.click("[data-health-cat='orphans']")
    page.uncheck("[data-health-row='orphans'][value='./videos/old.mp4']")
    page.click(".health-section[data-kind='orphans'] [data-health-act='orphans']")
    page.wait_for_selector("#confirm-modal.open")
    body = page.inner_text("#confirm-body")
    assert "Mettre en quarantaine" in body and "Supprimer définitivement" in body
    assert page.is_checked("input[name='health-confirm-mode'][value='quarantine']")
    assert page.locator("#health-confirm-delete-warn").is_hidden()
    page.check("input[name='health-confirm-mode'][value='delete']")
    page.wait_for_function("!document.getElementById('health-confirm-delete-warn').hidden")
    warn = page.inner_text("#health-confirm-delete-warn")
    assert "irréversible" in warn and "1" in warn
    assert "btn-danger" in page.get_attribute("#confirm-ok", "class")
    assert "définitivement" in page.inner_text("#confirm-ok")
    page.click("#confirm-ok")
    rescanned(page, "orphans", 1)
    assert not (sick / "images" / "old.png").exists()
    assert (sick / "videos" / "old.mp4").exists()
    assert not list((sick / ".gme-trash").glob("*/images/old.png"))


def test_return_to_health_without_rescan(page, sick):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    scans = {"n": 0}
    page.on("request", lambda r: scans.__setitem__("n", scans["n"] + 1) if "/api/health/scan" in r.url else None)
    open_health(page)
    page.wait_for_selector("#health-stats .health-card")
    assert scans["n"] == 1
    page.click("[data-health-cat='paths']")
    page.fill("#health-search", "ghost")
    page.wait_for_function("document.querySelectorAll(\"[data-health-row='roms']\").length === 1")
    page.click(".health-section[data-kind='roms'] [data-health-open='./ghost.zip']")
    page.wait_for_function("!document.getElementById('health-modal').classList.contains('open')")
    page.wait_for_function("document.getElementById('game-path').textContent === './ghost.zip'")
    page.wait_for_selector("#health-return:not([hidden])")
    assert "Retour au contrôle de santé" in page.inner_text("#health-return")
    page.click("#health-return")
    page.wait_for_selector("#health-modal.open #health-stats .health-card")
    assert scans["n"] == 1
    assert page.locator("#health-intro .busy-line").count() == 0
    assert page.input_value("#health-search") == "ghost"
    assert page.get_attribute("[data-health-cat='paths']", "aria-pressed") == "true"
    assert "Analysé à" in page.inner_text("#health-cached-at")
    page.click("#health-cancel")
    page.wait_for_function("!document.getElementById('health-modal').classList.contains('open')")
    # Reopening from the menu also uses the cache
    open_health(page)
    assert scans["n"] == 1
    assert page.input_value("#health-search") == "ghost"
    # Saving the open game marks the report as possibly stale and refreshes that game
    page.click(".health-section[data-kind='roms'] [data-health-open='./ghost.zip']")
    page.wait_for_function("!document.getElementById('health-modal').classList.contains('open')")
    page.fill("#desc-textarea", "Updated from the editor")
    page.click("#btn-save")
    page.wait_for_function("document.getElementById('status').textContent.includes('Enregistr') || document.getElementById('toast').classList.contains('show')")
    page.click("#health-return")
    page.wait_for_selector("#health-modal.open #health-stale:not([hidden])")
    assert "peut-être changé" in page.inner_text("#health-stale")
    assert scans["n"] == 1
