"""Exercise automatic loading in the real homepage, without a scan or network."""
from importlib.util import find_spec
from pathlib import Path
import shutil
import tempfile
import unittest

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from checks.browse import PAGE_SIZE, browser_assets
from checks.build import stamp
from checks.catalog import ROOT, read
from checks.writing import registry

HAS_PLAYWRIGHT = find_spec("playwright") is not None
if HAS_PLAYWRIGHT:
    from playwright.sync_api import expect, sync_playwright


def render_catalog(folder):
    # Three batches, with enough alternating matches to paginate after filtering.
    base = read(ROOT/"catalog/revisions/f-2vrx49fz@1.json")
    rows = []
    for i in range(2 * PAGE_SIZE + 5):
        name = ("Odd" if i % 2 else "Even") + f" {i:03}"
        rows.append(dict(base, id=f"font-{i}", availability="offline",
                         family=dict(base["family"], name=name),
                         info=dict(base["info"], checked=0, writing={}, orthographies={})))

    assets = folder/"assets"
    assets.mkdir()
    shutil.copyfile(ROOT/"site/icon.svg", assets/"icon.svg")
    paths, _ = browser_assets(assets, ROOT/"site", rows, {}, {}, registry())
    env = Environment(loader=FileSystemLoader(ROOT/"site"), autoescape=True, undefined=StrictUndefined)
    env.filters["stamp"] = stamp
    template = env.get_template("index.html")
    groups = {name: [] for name in ("Category", "Script", "License", "Language", "Publisher", "Use", "Format")}
    pages = (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE
    for number in range(1, pages + 1):
        html = template.render(meta=dict(preview=True, expires=0), root="", title="Test", active="index",
                               repo="", fonts=rows, groups=groups, assets=paths, licenses={}, views={},
                               page_size=PAGE_SIZE, offset=(number-1)*PAGE_SIZE, number=number,
                               pages=pages, cached_specimens=set())
        (folder/("index.html" if number == 1 else f"browse-{number}.html")).write_text(html)
    return [row["id"] for row in rows]


@unittest.skipUnless(HAS_PLAYWRIGHT, "Browser tests require Playwright and Chromium (see README)")
class PaginationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        cls.keys = render_catalog(folder)
        cls.url = (folder/"index.html").as_uri()
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def open_page(self, width=1366, **options):
        page = self.browser.new_page(viewport={"width": width, "height": 800}, **options)
        self.addCleanup(page.close)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        return page

    def assert_cards(self, page, expected):
        cards = page.locator("#results > .card")
        expect(cards).to_have_count(len(expected))
        self.assertEqual(cards.evaluate_all("cards => cards.map(c => c.dataset.key)"), expected)

    def approach_end(self, page):
        # Stop short of the last card to check that the next batch loads ahead.
        return page.locator("#results > :last-child").evaluate("""card => {
            window.scrollBy(0, card.getBoundingClientRect().top - innerHeight - 300);
            return window.scrollY;
        }""")

    def test_scroll_appends_in_order_without_moving_existing_cards(self):
        for width in (1366, 390):
            with self.subTest(width=width):
                page = self.open_page(width)
                page.goto(self.url)
                expect(page.locator("#pagination")).to_be_hidden()
                expect(page.get_by_role("button", name="Show more fonts")).to_have_count(0)
                self.assert_cards(page, self.keys[:PAGE_SIZE])
                first = page.locator("#results > :first-child").element_handle()
                position = self.approach_end(page)
                self.assert_cards(page, self.keys[:2 * PAGE_SIZE])
                self.assertEqual(page.evaluate("window.scrollY"), position)
                self.assertTrue(first.evaluate("card => card === document.querySelector('#results').firstElementChild"))
                self.approach_end(page)
                self.assert_cards(page, self.keys)

    def test_filter_and_sort_restart_pagination(self):
        page = self.open_page()
        page.goto(self.url)
        self.approach_end(page)
        self.assert_cards(page, self.keys[:2 * PAGE_SIZE])
        page.locator("#query").fill("Even")
        even = self.keys[::2]
        self.assert_cards(page, even[:PAGE_SIZE])
        self.approach_end(page)
        self.assert_cards(page, even)
        page.locator("#query").fill("no-such-family")
        self.assert_cards(page, [])
        expect(page.locator("#empty")).to_be_visible()
        page.locator("#reset").click()
        self.assert_cards(page, self.keys[:PAGE_SIZE])
        page.locator("#sort").select_option("name")
        ordered = even + self.keys[1::2]
        self.assert_cards(page, ordered[:PAGE_SIZE])
        self.approach_end(page)
        self.assert_cards(page, ordered[:2 * PAGE_SIZE])

    def test_saved_view_includes_fonts_from_later_batches(self):
        page = self.open_page()
        page.goto(self.url)
        self.approach_end(page)
        self.assert_cards(page, self.keys[:2 * PAGE_SIZE])
        page.locator("#results .save").nth(PAGE_SIZE).click()
        page.locator(".saved").click()
        self.assert_cards(page, [self.keys[PAGE_SIZE]])
        page.locator("#results .save").click()
        self.assert_cards(page, [])
        expect(page.locator("#empty")).to_be_visible()

    def test_without_observer_all_matches_are_reachable(self):
        page = self.open_page()
        page.add_init_script("delete window.IntersectionObserver")
        page.goto(self.url)
        self.assert_cards(page, self.keys)

    def test_static_pagination_without_javascript_or_index(self):
        for javascript in (False, True):
            with self.subTest(javascript=javascript):
                page = self.open_page(java_script_enabled=javascript)
                if javascript:
                    page.route("**/browse.*.js", lambda route: route.abort())
                page.goto(self.url)
                page.locator("#pagination a").click()
                expect(page.locator(".grid > .card").first).to_have_attribute("data-key", self.keys[PAGE_SIZE])
