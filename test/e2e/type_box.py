"""The procesverbal's "Lloji dhe miratimi" box (STEP 42): the inspection type is a set of cards (role=radio),
no longer a <select>. Shared by the Selenium tests that pick or read the type."""

from selenium.webdriver.common.by import By

GROUP = "#pv-lloji_inspektimit"


def type_cards(app):
    return app.find(GROUP).find_elements(By.CSS_SELECTOR, "[data-testid=lloji-opsion]")


def card_title(card):
    return card.find_element(By.CSS_SELECTOR, "span.font-semibold").text


def type_titles(app):
    """The titles of the offered types, in order."""
    return [card_title(c) for c in type_cards(app)]


def chosen_type(app):
    """The title of the chosen type ('' when none is chosen)."""
    chosen = [c for c in type_cards(app) if c.get_attribute("aria-checked") == "true"]
    return card_title(chosen[0]) if chosen else ""


def choose_type(app, title):
    """Click the card with this title (scrolled clear of the sticky bars)."""
    card = next(c for c in type_cards(app) if card_title(c) == title)
    app.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", card)
    card.click()
    app.wait(lambda d: card.get_attribute("aria-checked") == "true", f"the type {title!r} was not chosen")
