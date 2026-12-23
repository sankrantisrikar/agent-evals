"""The page in a real browser: the guided demo, the controls, phone width and failures to load."""

import json
import re
import sys
import threading
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from demo import make_server  # noqa: E402

READY = "main[aria-busy=false]"
TIMEOUT = 20_000


@pytest.fixture(scope="module")
def site():
    server = make_server()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/demo/"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture(params=[(1366, 850), (390, 844)], ids=["desktop", "phone"])
def page(browser, request):
    width, height = request.param
    context = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
    context.set_default_timeout(TIMEOUT)
    page = context.new_page()
    page.problems = []
    page.on("pageerror", lambda e: page.problems.append(str(e)))
    yield page
    context.close()
    assert page.problems == []


def open_page(page, url):
    page.goto(url)
    page.wait_for_selector(READY)


def fits(page):
    return page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def notice_in_view(page):
    box = page.locator(".replay-notice").bounding_box()
    return box["y"] >= -1 and box["y"] + box["height"] < 200


def test_opens_at_the_top_with_the_recorded_label(page, site):
    open_page(page, site)
    assert page.evaluate("scrollY") == 0
    assert notice_in_view(page) and "recorded on" in page.inner_text(".replay-notice")
    assert fits(page)


def test_guided_demo_to_the_end(page, site):
    open_page(page, site)
    page.get_by_role("button", name="Start the guided demo").click()
    seen = []
    while True:
        number, total = map(int, re.search(r"Step (\d+) of (\d+)", page.inner_text("#guide")).groups())
        expect(page.locator("#step-count")).to_have_text(f"Step {len(seen) + 1} of {total}")
        expect(page.locator("#next")).to_be_enabled()
        seen.append(page.inner_text("#verdict"))
        assert notice_in_view(page) and fits(page)
        page.locator("#next").click()
        if len(seen) == total:
            break
        expect(page.locator("#step-count")).to_have_text(f"Step {len(seen) + 1} of {total}")
    assert 5 <= len(seen) <= 8 and number <= total
    text = " ".join(seen)
    assert "Fail" in text and "Pass" in text and "Not enough evidence" in text
    expect(page.locator("#guide")).to_be_hidden()


def test_choices_change_the_verdict(page, site):
    open_page(page, site)
    data = json.loads((Path(__file__).parent.parent / "docs/demo/data/small-model.json").read_text())
    page.select_option("#candidate", "small-model")
    for size in ("25", "200"):
        page.select_option("#size", size)
        expected = next(v for v in data["verdicts"] if v["tasks"] == int(size) and v["allowed_drop"] == 0.05)
        expect(page.locator("#interval-text")).to_contain_text(f"from {size} tasks")
        expect(page.locator(".word")).to_have_text(re.compile(expected["verdict"], re.IGNORECASE))


def test_a_changed_task_opens_with_the_keyboard(page, site):
    open_page(page, site)
    name = page.locator("#map button[aria-pressed=false]").first.get_attribute("aria-label")
    changed = page.get_by_role("button", name=name)
    changed.focus()
    page.keyboard.press("Enter")
    expect(changed).to_have_attribute("aria-pressed", "true")
    assert page.locator("#trace article").count() == 2


def test_slow_data_and_a_failed_download(page, site):
    page.route("**/data/*.json", lambda route: (time.sleep(0.7), route.continue_()))
    page.goto(site)
    expect(page.locator("#start")).to_be_disabled()
    page.wait_for_selector(READY)
    page.unroute("**/data/*.json")
    page.route("**/data/injection.json", lambda route: route.fulfill(status=503))
    page.select_option("#candidate", "injection")
    expect(page.locator("#problem")).to_contain_text("503")
    page.unroute("**/data/injection.json")
    page.select_option("#candidate", "small-model")
    expect(page.locator("#problem")).to_be_hidden()


def test_labelling_page_saves_a_named_file(page, site, tmp_path):
    open_page(page, site + "label.html")
    assert fits(page)
    page.get_by_role("button", name="Correct", exact=True).click()
    page.get_by_role("button", name="Download labels").click()
    expect(page.locator("#saved")).to_contain_text("name first")
    page.get_by_label("Your name").fill("Browser test")
    page.reload()
    page.wait_for_selector(READY)
    expect(page.locator("#count")).to_contain_text("1 labelled")
    with page.expect_download() as download:
        page.get_by_role("button", name="Download labels").click()
    download.value.save_as(tmp_path / "labels.json")
    saved = json.loads((tmp_path / "labels.json").read_text())
    assert saved["labeler"] == "Browser test" and saved["labels"][0]["label"] == "correct"
