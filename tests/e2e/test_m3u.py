"""Actions › Create the .m3u playlists: whole system, selection bar, confirmation,
existing playlist with other content."""
import os

import pytest
from lxml import etree

pytestmark = pytest.mark.e2e
SHOTS = os.environ.get("GME_SHOTS")


@pytest.fixture
def discs(gamelist):
    """Saga: 3 discs (two in the gamelist, the first one scraped), Echo: 2 floppies,
    Conf: a playlist with other content, Lone: one disc only."""
    folder = gamelist.parent
    for n in (1, 2, 3):
        (folder / f"Saga (USA) (Disc {n}).chd").write_bytes(b"disc")
    for n in (1, 2):
        (folder / f"Echo (Disk {n} of 2).zip").write_bytes(b"disk")
        (folder / f"Conf (Disc {n}).chd").write_bytes(b"disc")
    (folder / "Conf.m3u").write_bytes(b"Conf (Disc 1).chd\n")
    (folder / "Lone (Disc 1).chd").write_bytes(b"disc")
    xml = gamelist.read_text(encoding="utf-8").replace("</gameList>",
        "<game><path>./Saga (USA) (Disc 1).chd</path><name>Saga (Disc 1)</name><desc>Saga desc</desc>"
        "<genre>RPG</genre></game>"
        "<game><path>./Saga (USA) (Disc 2).chd</path><name>Saga (Disc 2)</name></game>"
        "<game><path>./Echo (Disk 1 of 2).zip</path><name>Echo</name></game>"
        "</gameList>")
    gamelist.write_text(xml, encoding="utf-8")
    return folder


def open_m3u(page):
    page.click("#btn-actions")
    page.click("#btn-m3u")
    page.wait_for_selector("#m3u-stats .stat-card")
    page.wait_for_function("!document.querySelector('#m3u-intro .busy-line')")


def confirm(page):
    page.wait_for_selector("#confirm-modal.open")
    page.click("#confirm-ok")
    page.wait_for_function("!document.getElementById('confirm-modal').classList.contains('open')")


def games_on_disk(folder):
    return {g.findtext("path"): g for g in etree.parse(str(folder / "gamelist.xml")).getroot().findall("game")}


def ticked(page):
    return page.locator("[data-m3u-row]:checked").evaluate_all("els => els.map(e => e.value)")


def test_whole_system_preview_and_create(page, discs):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    open_m3u(page)
    assert "Créer les .m3u" in page.inner_text("#m3u-title")
    assert "tout le système" in page.inner_text("#m3u-intro")
    assert sorted(ticked(page)) == ["./Echo.m3u", "./Saga (USA).m3u"]          # the conflict waits for "Replace"
    saga = page.locator("[data-m3u-group='./Saga (USA).m3u']")
    assert saga.locator(".m3u-discs li").count() == 3
    assert "pas dans le gamelist" in saga.locator(".m3u-discs li >> nth=2").inner_text()
    assert "nouvelle entrée « Saga »" in saga.inner_text()
    assert "2 entrée(s) de disque masquée(s)" in saga.inner_text()
    assert "Un seul disque" in page.inner_text("[data-m3u-problem='single']")
    conf = page.locator("[data-m3u-group='./Conf.m3u']")
    assert "Conf (Disc 1).chd" in conf.locator("pre").inner_text()
    assert page.inner_text("#m3u-apply-label") == "Créer les .m3u (2)"
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "m3u-e2e-preview.png"))

    page.uncheck("[data-m3u-row][value='./Echo.m3u']")
    page.wait_for_function("document.getElementById('m3u-apply-label').textContent === 'Créer les .m3u (1)'")
    page.click("#m3u-apply")
    page.wait_for_selector("#confirm-modal.open")
    body = page.inner_text("#confirm-body")
    assert "./Saga (USA).m3u" in body and "Saga (USA) (Disc 3).chd" in body
    assert "Masquées : ./Saga (USA) (Disc 1).chd, ./Saga (USA) (Disc 2).chd" in body
    assert "Echo" not in body
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "m3u-e2e-confirm.png"))
    confirm(page)
    page.wait_for_selector("[data-m3u-group='./Saga (USA).m3u'].is-done")
    assert (discs / "Saga (USA).m3u").read_bytes() == \
        b"Saga (USA) (Disc 1).chd\nSaga (USA) (Disc 2).chd\nSaga (USA) (Disc 3).chd\n"
    assert not (discs / "Echo.m3u").exists()
    games = games_on_disk(discs)
    new = games["./Saga (USA).m3u"]
    assert (new.findtext("name"), new.findtext("desc"), new.findtext("genre")) == ("Saga", "Saga desc", "RPG")
    assert games["./Saga (USA) (Disc 1).chd"].findtext("hidden") == "true"
    assert games["./Saga (USA) (Disc 2).chd"].findtext("hidden") == "true"
    assert (discs / "Conf.m3u").read_bytes() == b"Conf (Disc 1).chd\n"
    page.click("#m3u-cancel")
    page.wait_for_function("!document.getElementById('m3u-modal').classList.contains('open')")
    page.wait_for_selector("#game-list .game-item:has-text('Saga')")


def test_replace_needs_its_own_tick(page, discs):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    open_m3u(page)
    assert page.is_disabled("[data-m3u-row][value='./Conf.m3u']")
    page.uncheck("[data-m3u-all]")
    page.wait_for_function("document.getElementById('m3u-apply').disabled")
    page.check("[data-m3u-overwrite][value='./Conf.m3u']")
    page.wait_for_function("document.getElementById('m3u-apply-label').textContent === 'Créer les .m3u (1)'")
    page.uncheck("#m3u-hide")
    page.click("#m3u-apply")
    page.wait_for_selector("#confirm-modal.open")
    assert "remplace le fichier existant" in page.inner_text("#confirm-body")
    assert "Masquées" not in page.inner_text("#confirm-body")
    confirm(page)
    page.wait_for_selector("[data-m3u-group='./Conf.m3u'].is-done")
    assert (discs / "Conf.m3u").read_bytes() == b"Conf (Disc 1).chd\nConf (Disc 2).chd\n"


def test_selection_bar(page, discs):
    page.reload()
    page.wait_for_selector("#game-list .game-item")
    page.click("#game-list .game-item:has-text('Saga (Disc 2)')", modifiers=["Control"])
    page.wait_for_selector("#list-selection:not([hidden])")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, "m3u-e2e-selection-bar.png"))
    page.click("#btn-m3u-selection")
    page.wait_for_selector("#m3u-stats .stat-card")
    page.wait_for_function("!document.querySelector('#m3u-intro .busy-line')")
    assert "1 jeu(x) coché(s)" in page.inner_text("#m3u-intro")
    assert page.locator("[data-m3u-group]").count() == 1
    saga = page.locator("[data-m3u-group='./Saga (USA).m3u']")
    assert saga.locator(".m3u-discs li:has-text('non coché')").count() == 2      # the whole game comes along
    assert page.locator("[data-m3u-problem]").count() == 0
    page.click("#m3u-apply")
    confirm(page)
    page.wait_for_selector("[data-m3u-group='./Saga (USA).m3u'].is-done")
    assert (discs / "Saga (USA).m3u").exists() and not (discs / "Echo.m3u").exists()
