"""Selenium (STEP 24): "Nenet përkatëse" on the request — the button beside the request opens the
articles the local legal search suggests (in detail); the inspector on the case team selects and
confirms; the director only reads.
"""

import uuid

from selenium.webdriver.common.by import By
from sqlalchemy import select

from app.db.models import KerkeseNen
from app.db.session import SessionLocal

PANEL = "[data-testid=nenet-perkatese]"


def login(app, user, path):
    app.login(user["email"], user["password"], expect_path=path)


def open_panel(app, kerkesa_id):
    app.open(f"/kerkesat/{kerkesa_id}/kategorizim")
    actions = app.find("[data-testid=veprimet-kerkeses]")  # the request's action area, beside its text
    assert app.find("[data-testid=teksti-origjinal]").find_elements(By.CSS_SELECTOR, "[data-testid=nenet-perkatese-btn]") == []
    actions.find_element(By.CSS_SELECTOR, "[data-testid=nenet-perkatese-btn]").click()
    app.wait(lambda d: d.find_elements(By.CSS_SELECTOR, f"{PANEL} [data-testid=nenet-sugjeruara] li[data-nr]"),
             "the suggested articles")
    return app.find(PANEL)


def close_panel(app):
    app.find(f"{PANEL} button[aria-label='Mbyll']").click()
    app.wait(lambda d: not d.find_elements(By.CSS_SELECTOR, PANEL), "the panel did not close")


def test_the_inspector_selects_and_confirms_the_articles(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Liridona")
    kerkesa_id = api.create_kerkesa(f"Ndriçimi publik në rrugë nuk punon, llambat janë djegur (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    login(app, inspector, "/inspektor")
    panel = open_panel(app, kerkesa_id)

    assert panel.find_element(By.TAG_NAME, "h2").text == "Nenet përkatëse"
    assert "teksti i qytetarit" in app.find("[data-testid=pse-sugjerohen]").text  # why suggested (no AI summary yet)
    articles = panel.find_elements(By.CSS_SELECTOR, "[data-testid=nenet-sugjeruara] li[data-nr]")
    assert len(articles) >= 2
    first = articles[0].text
    assert "Neni" in first and "përputhje" in first  # the article, its violation and the similarity
    assert "Ende nuk është konfirmuar asnjë nen." in app.find("[data-testid=nenet-konfirmuara]").text
    assert not app.find("[data-testid=konfirmo-nenet]").is_enabled()  # nothing changed yet

    chosen = [int(a.get_attribute("data-nr")) for a in articles[:2]]
    for article in articles[:2]:
        article.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-nenin]").click()
    app.find("[data-testid=konfirmo-nenet]").click()
    app.wait_text("Nenet u konfirmuan.")
    confirmed = app.find("[data-testid=nenet-konfirmuara]").text
    assert confirmed.count("konfirmuar nga Liridona Selenium") == 2
    with SessionLocal() as db:
        rows = db.scalars(select(KerkeseNen).where(KerkeseNen.kerkesa_id == kerkesa_id)).all()
    assert sorted(r.nr_katalogut for r in rows) == sorted(chosen)
    assert all(r.konfirmuar_nga == inspector["id"] and r.konfirmuar_at for r in rows)

    # reopened later: the confirmed ones are ticked; un-ticking one and confirming removes it
    app.driver.refresh()
    panel = open_panel(app, kerkesa_id)
    boxes = {int(li.get_attribute("data-nr")): li.find_element(By.CSS_SELECTOR, "[data-testid=zgjidh-nenin]")
             for li in panel.find_elements(By.CSS_SELECTOR, "[data-testid=nenet-sugjeruara] li[data-nr]")}
    assert all(boxes[nr].is_selected() for nr in chosen)
    boxes[chosen[1]].click()
    app.find("[data-testid=konfirmo-nenet]").click()
    app.wait(lambda d: d.find_element(By.CSS_SELECTOR, "[data-testid=nenet-konfirmuara]").text.count("konfirmuar nga") == 1)
    with SessionLocal() as db:
        assert db.scalars(select(KerkeseNen.nr_katalogut).where(KerkeseNen.kerkesa_id == kerkesa_id)).all() == [chosen[0]]


def test_the_director_reads_the_articles_without_confirming(app, api, seed_users):
    inspector = api.create_user("inspektor", emri="Mentor")
    kerkesa_id = api.create_kerkesa(f"Mbeturinat hidhen në lumë pranë urës (rasti {uuid.uuid4().hex[:6]}).")
    api.assign(kerkesa_id, seed_users, inspector_id=inspector["id"])
    login(app, seed_users["drejtor"], "/drejtor")
    panel = open_panel(app, kerkesa_id)
    assert "Vetëm inspektorët e ekipit të kërkesës i konfirmojnë nenet." in panel.text
    assert all(not box.is_enabled() for box in panel.find_elements(By.CSS_SELECTOR, "[data-testid=zgjidh-nenin]"))
    assert app.driver.find_elements(By.CSS_SELECTOR, "[data-testid=konfirmo-nenet]") == []
