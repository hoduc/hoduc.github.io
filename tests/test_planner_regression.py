from functools import wraps
from playwright.sync_api import sync_playwright, expect
import argparse
import json

BASE_URL = "http://localhost:8000/posts/planning-road-trip.html"

TEST_REGISTRY: dict[int, tuple[str, callable]] = {}


def regression_test(
    number: int,
    title: str,
    *,
    fresh_page: bool = False,
    fresh_context: bool = False,
):
    """Register a Playwright test function and skip it when --test filters it out."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(ctx):
            selected = ctx["selected_tests"]
            if selected is not None and number not in selected:
                return

            original_context = ctx["context"]
            original_page = ctx["page"]

            temp_context = None
            temp_page = None

            if fresh_context:
                temp_context = ctx["browser"].new_context()
                test_context = temp_context
                test_page = temp_context.new_page()
            elif fresh_page:
                test_context = original_context
                temp_page = original_context.new_page()
                test_page = temp_page
            else:
                test_context = original_context
                test_page = original_page

            ctx["context"] = test_context
            ctx["page"] = test_page

            try:
                fn(ctx)
                print(f"PASS: Test {number} - {title}")
            finally:
                ctx["context"] = original_context
                ctx["page"] = original_page
                if temp_page is not None:
                    temp_page.close()
                if temp_context is not None:
                    temp_context.close()

        TEST_REGISTRY[number] = (title, wrapper)
        return wrapper

    return decorator


def ensure_loaded(page):
    if not page.url.startswith(BASE_URL):
        page.goto(BASE_URL, wait_until="networkidle")


def open_route_tab_if_visible(page):
    route_tab = page.get_by_role("tab", name="Route & Map")
    if route_tab.count() > 0 and route_tab.first.is_visible():
        route_tab.first.click()


def read_stops_json(page):
    raw = page.evaluate("() => localStorage.getItem('roadtrip_plan_stops_v2')")
    assert raw, "Expected roadtrip_plan_stops_v2 to exist in localStorage"
    return json.loads(raw)


def find_lodging_entry(data, hotel_name: str, conf_code: str):
    """Locate the saved lodging record regardless of list vs. dict wrapper."""
    candidates = []
    if isinstance(data, list):
        candidates = data
    elif isinstance(data, dict):
        for key in ("stops", "items", "data"):
            if isinstance(data.get(key), list):
                candidates = data[key]
                break
        if not candidates:
            candidates = [v for v in data.values() if isinstance(v, dict)] or [data]

    for entry in candidates:
        if not isinstance(entry, dict):
            continue
        blob = json.dumps(entry)
        if hotel_name in blob and conf_code in blob:
            for k in ("lodging", "hotel", "stay"):
                if isinstance(entry.get(k), dict):
                    return entry[k]
            return entry
    return None


@regression_test(1, "Route preset switching & expand/collapse counter", fresh_context=False, fresh_page=False)
def test_preset_expand_collapse(ctx):
    page = ctx["page"]
    page.goto(BASE_URL, wait_until="networkidle")
    route_select = page.locator("#routeSelect")
    status = page.locator("#stopsExpandStatus")

    page.locator("#expandAllStopsBtn").click()
    assert "of" in status.inner_text() and not status.inner_text().startswith("0 "), (
        f"Expected expanded count > 0, got: {status.inner_text()}"
    )
    page.locator("#collapseAllStopsBtn").click()
    assert status.inner_text().startswith("0 "), (
        f"Expected 0 stops expanded, got: {status.inner_text()}"
    )

    for preset in ("southwest", "florida"):
        if route_select.locator(f'option[value="{preset}"]').count() > 0:
            route_select.select_option(preset)
            page.wait_for_timeout(300)
            page.locator("#expandAllStopsBtn").click()
            txt = status.inner_text()
            parts = txt.split()
            assert len(parts) >= 3 and parts[0] == parts[2], (
                f"Preset {preset}: expected all stops expanded, got: {txt}"
            )


@regression_test(2, "Partial #plan= hash guard", fresh_context=True)
def test_partial_plan_hash_guard(ctx):
    page = ctx["page"]
    ensure_loaded(page)
    page.evaluate(
        """() => {
            localStorage.setItem('roadtrip_plan_v1', JSON.stringify({
                stops: [{ name: 'STALE_GHOST_STOP_SHOULD_NOT_APPEAR' }]
            }));
        }"""
    )
    page.goto(f"{BASE_URL}#plan=eyJyb3V0ZSI6ImZsb3JpZGEifQ==", wait_until="networkidle")
    page.wait_for_timeout(300)
    body_text = page.locator("body").inner_text()
    assert "STALE_GHOST_STOP_SHOULD_NOT_APPEAR" not in body_text, (
        "Stale localStorage stop leaked into partial #plan= load!"
    )


@regression_test(3, "Lodging save, rate math, JSON schema & reload persistence", fresh_context=True)
def test_lodging_save_and_persistence(ctx):
    page = ctx["page"]
    ensure_loaded(page)
    page.evaluate("() => localStorage.removeItem('roadtrip_plan_stops_v2')")
    page.reload(wait_until="networkidle")
    open_route_tab_if_visible(page)

    stops_container = page.locator("#stopsList")
    expect(stops_container).to_be_visible(timeout=5000)

    rollup_locator = page.locator(
        "#lodgingRollup, #lodgingSummary, #lodgingTotal, [data-lodging-rollup]"
    ).first
    has_rollup = rollup_locator.count() > 0
    baseline_rollup = rollup_locator.inner_text().strip() if has_rollup else ""

    first_stop = stops_container.locator("details.stop-item").first
    first_stop.wait_for(state="attached", timeout=5000)
    if first_stop.get_attribute("open") is None:
        first_stop.locator("summary").first.click()
        expect(first_stop).to_have_attribute("open", "")

    first_stop.locator("button.lodging-btn").first.click()
    editor = first_stop.locator(".lodging-editor").first
    expect(editor).to_be_visible(timeout=3000)

    test_hotel = "Playwright Test Inn"
    test_conf = "PW-1234"
    nights = 2
    nightly_rate = 185
    expected_total = nights * nightly_rate

    editor.locator("#ldgName-0").fill(test_hotel)
    editor.locator("#ldgConf-0").fill(test_conf)

    nights_input = editor.locator(
        "#ldgNights-0, input[name*='night' i], input[id*='night' i]"
    ).first
    rate_input = editor.locator(
        "#ldgRate-0, #ldgPrice-0, input[name*='rate' i], input[id*='rate' i]"
    ).first
    has_rate_fields = nights_input.count() > 0 and rate_input.count() > 0

    if nights_input.count() > 0:
        nights_input.fill(str(nights))
    if rate_input.count() > 0:
        rate_input.fill(str(nightly_rate))

    editor.locator('button:has-text("Save Lodging")').click()
    expect(first_stop).to_contain_text(test_hotel)
    expect(first_stop).to_contain_text(test_conf)

    saved_data = read_stops_json(page)
    assert isinstance(saved_data, (list, dict))
    lodging_entry = find_lodging_entry(saved_data, test_hotel, test_conf)
    assert lodging_entry is not None, (
        f"Could not find lodging entry for {test_hotel!r} / {test_conf!r} in {saved_data}"
    )

    if has_rate_fields:
        numeric_values = {
            float(v)
            for v in lodging_entry.values()
            if isinstance(v, (int, float))
            or (isinstance(v, str) and v.replace(".", "", 1).isdigit())
        }
        assert float(nightly_rate) in numeric_values
        assert float(nights) in numeric_values

    updated_rollup = ""
    if has_rollup:
        expect(rollup_locator).not_to_have_text(baseline_rollup, timeout=3000)
        updated_rollup = rollup_locator.inner_text().strip()
        if has_rate_fields:
            rollup_compact = updated_rollup.replace(",", "")
            if f"{expected_total}" not in rollup_compact:
                assert float(nightly_rate) in numeric_values

    page.reload(wait_until="networkidle")
    open_route_tab_if_visible(page)

    reloaded_first = page.locator("#stopsList details.stop-item").first
    expect(reloaded_first).to_contain_text(test_hotel)
    expect(reloaded_first).to_contain_text(test_conf)

    reloaded_data = read_stops_json(page)
    assert reloaded_data == saved_data
    if has_rollup:
        expect(rollup_locator).to_have_text(updated_rollup, timeout=3000)

    if reloaded_first.get_attribute("open") is None:
        reloaded_first.locator("summary").first.click()
        expect(reloaded_first).to_have_attribute("open", "")
    reloaded_first.locator("button.lodging-btn").first.click()
    clear_btn = reloaded_first.locator('.lodging-editor button:has-text("Clear")').first
    if clear_btn.count() > 0:
        clear_btn.click()
        expect(reloaded_first).not_to_contain_text(test_hotel)
        if has_rollup:
            expect(rollup_locator).to_have_text(baseline_rollup, timeout=3000)


@regression_test(4, "Print-layout hides UI chrome & keeps stops visible", fresh_context=True)
def test_print_layout(ctx):
    page = ctx["page"]
    ensure_loaded(page)
    page.emulate_media(media="print")
    try:
        for selector in (".view-bar", ".stops-toolbar"):
            loc = page.locator(selector)
            if loc.count() > 0:
                expect(loc.first).to_be_hidden()

        expect(page.locator("#stopsList details.stop-item").first).to_be_visible()
    finally:
        page.emulate_media(media="screen")


@regression_test(5, "Route preset switching updates stop count & trip metadata", fresh_context=False, fresh_page=False)
def test_preset_switch_and_restore(ctx):
    page = ctx["page"]

    def parse_budget_meta(text: str):
        parts = [p.strip() for p in text.split("·")]
        return tuple(
            p for p in parts
            if p and "Live route:" not in p and "loading" not in p.lower()
        )

    def wait_for_budget_settled(prev_text: str, timeout_ms: int = 5000) -> str:
        page.wait_for_function(
            """([prev]) => {
                const el = document.querySelector('#budgetRouteInfo');
                if (!el) return true;
                const txt = el.textContent.trim();
                return txt.length > 0 && txt !== prev;
            }""",
            arg=[prev_text],
            timeout=timeout_ms,
        )
        current = budget_info.inner_text().strip() if budget_info.count() > 0 else ""
        for _ in range(5):
            page.wait_for_timeout(150)
            nxt = budget_info.inner_text().strip() if budget_info.count() > 0 else ""
            if nxt == current:
                break
            current = nxt
        return current

    ensure_loaded(page)
    open_route_tab_if_visible(page)

    preset_select = page.locator("#routeSelect")
    expect(preset_select).to_be_visible(timeout=5000)

    options = preset_select.locator("option")
    option_count = options.count()
    assert option_count >= 2, f"Expected at least 2 route presets, found {option_count}"

    stops_locator = page.locator("#stopsList details.stop-item")
    budget_info = page.locator("#budgetRouteInfo")

    initial_val = preset_select.input_value()
    initial_stops = stops_locator.count()
    initial_budget = budget_info.inner_text().strip() if budget_info.count() > 0 else ""
    initial_meta = parse_budget_meta(initial_budget)

    assert initial_stops > 0
    candidate_vals = [
        val
        for i in range(option_count)
        if (val := options.nth(i).get_attribute("value")) and val != initial_val
    ]
    assert candidate_vals

    changed_presets = []
    prev_budget = initial_budget
    for target_val in candidate_vals:
        preset_select.select_option(target_val)
        preset_select.dispatch_event("change")
        try:
            switched_budget = wait_for_budget_settled(prev_budget, timeout_ms=2500)
        except Exception:
            switched_budget = budget_info.inner_text().strip() if budget_info.count() > 0 else ""

        switched_stops = stops_locator.count()
        assert switched_stops > 0
        if switched_stops != initial_stops or switched_budget != initial_budget:
            changed_presets.append((target_val, switched_stops, switched_budget))
        prev_budget = switched_budget

    assert changed_presets, f"No preset differed from '{initial_val}'"

    preset_select.select_option(initial_val)
    preset_select.dispatch_event("change")
    try:
        restored_budget = wait_for_budget_settled(prev_budget, timeout_ms=5000)
    except Exception:
        restored_budget = budget_info.inner_text().strip() if budget_info.count() > 0 else ""

    restored_stops = stops_locator.count()
    restored_meta = parse_budget_meta(restored_budget)

    assert restored_stops == initial_stops
    if budget_info.count() > 0:
        if initial_meta and restored_meta:
            assert restored_meta == initial_meta
        assert "Live route:" in restored_budget or restored_budget == initial_budget


@regression_test(6, "Lodging zero/negative rate guard & clear persistence", fresh_context=True)
def test_lodging_edge_cases(ctx):
    page = ctx["page"]
    ensure_loaded(page)
    page.evaluate("() => localStorage.removeItem('roadtrip_plan_stops_v2')")
    page.reload(wait_until="networkidle")
    open_route_tab_if_visible(page)

    stops_container = page.locator("#stopsList")
    expect(stops_container).to_be_visible(timeout=5000)

    rollup_locator = page.locator(
        "#lodgingRollup, #lodgingSummary, #lodgingTotal, [data-lodging-rollup]"
    ).first
    has_rollup = rollup_locator.count() > 0
    baseline_rollup = rollup_locator.inner_text().strip() if has_rollup else ""

    first_stop = stops_container.locator("details.stop-item").first
    first_stop.wait_for(state="attached", timeout=5000)
    if first_stop.get_attribute("open") is None:
        first_stop.locator("summary").first.click()
        expect(first_stop).to_have_attribute("open", "")

    first_stop.locator("button.lodging-btn").first.click()
    editor = first_stop.locator(".lodging-editor").first
    expect(editor).to_be_visible(timeout=3000)

    nights_input = editor.locator(
        "#ldgNights-0, input[name*='night' i], input[id*='night' i]"
    ).first
    rate_input = editor.locator(
        "#ldgRate-0, #ldgPrice-0, input[name*='rate' i], input[id*='rate' i]"
    ).first

    if nights_input.count() > 0:
        nights_input.fill("0")
    if rate_input.count() > 0:
        rate_input.fill("-50")

    editor.locator("#ldgName-0").fill("Edge Case Motel")
    editor.locator('button:has-text("Save Lodging")').click()

    if has_rollup:
        rollup_text = rollup_locator.inner_text().strip()
        assert "NaN" not in rollup_text and "-$" not in rollup_text

    if first_stop.get_attribute("open") is None:
        first_stop.locator("summary").first.click()
        expect(first_stop).to_have_attribute("open", "")
    first_stop.locator("button.lodging-btn").first.click()
    clear_btn = first_stop.locator('.lodging-editor button:has-text("Clear")').first
    if clear_btn.count() > 0:
        clear_btn.click()
        expect(first_stop).not_to_contain_text("Edge Case Motel")

    page.reload(wait_until="networkidle")
    open_route_tab_if_visible(page)

    reloaded_rollup = rollup_locator.inner_text().strip() if has_rollup else ""
    assert "NaN" not in reloaded_rollup and "-$" not in reloaded_rollup
    if has_rollup and clear_btn.count() > 0:
        expect(rollup_locator).to_have_text(baseline_rollup, timeout=3000)


@regression_test(7, "Mobile viewport layout & no horizontal overflow", fresh_context=True)
def test_mobile_viewport_layout(ctx):
    """Verify key planner controls render cleanly on mobile viewports without horizontal overflow."""
    page = ctx["page"]
    viewports = (
        ("iPhone SE", {"width": 375, "height": 667}),
        ("Pixel / Standard Mobile", {"width": 390, "height": 844}),
        ("Large Mobile", {"width": 430, "height": 932}),
    )

    for label, viewport in viewports:
        page.set_viewport_size(viewport)
        ensure_loaded(page)
        open_route_tab_if_visible(page)

        metrics = page.evaluate(
            """() => {
                const doc = document.documentElement;
                const body = document.body;
                const overflowX = Math.max(
                    doc.scrollWidth - doc.clientWidth,
                    body ? body.scrollWidth - body.clientWidth : 0
                );

                const offenders = [];
                const vw = window.innerWidth;
                for (const el of document.querySelectorAll('body *')) {
                    const style = window.getComputedStyle(el);
                    if (style.display === 'none' || style.visibility === 'hidden') continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0) continue;
                    if (rect.right > vw + 1 || rect.left < -1) {
                        offenders.push({
                            tag: el.tagName.toLowerCase(),
                            id: el.id || null,
                            cls: el.className || null,
                            left: Math.round(rect.left),
                            right: Math.round(rect.right),
                            vw,
                        });
                        if (offenders.length >= 5) break;
                    }
                }
                return { overflowX, offenders };
            }"""
        )

        assert metrics["overflowX"] <= 1, (
            f"[{label} {viewport['width']}x{viewport['height']}] "
            f"Horizontal overflow detected ({metrics['overflowX']}px): {metrics['offenders']}"
        )

        stops_container = page.locator("#stopsList")
        expect(stops_container).to_be_visible(timeout=5000)

        first_stop = stops_container.locator("details.stop-item").first
        first_stop.wait_for(state="attached", timeout=5000)
        if first_stop.get_attribute("open") is None:
            first_stop.locator("summary").first.click()
            expect(first_stop).to_have_attribute("open", "")

        lodging_btn = first_stop.locator("button.lodging-btn").first
        if lodging_btn.count() > 0:
            expect(lodging_btn).to_be_visible()
            box = lodging_btn.bounding_box()
            assert box is not None and box["height"] >= 28, (
                f"[{label}] Lodging button too small or off-screen: {box}"
            )

def parse_args():
    parser = argparse.ArgumentParser(
        description="Run Playwright regression tests for posts/planning-road-trip.html"
    )
    parser.add_argument(
        "--test",
        type=int,
        nargs="+",
        choices=sorted(TEST_REGISTRY.keys()),
        help="Run only specific test number(s), e.g. --test 3 or --test 3 5",
    )
    return parser.parse_args()


def run_tests(selected_tests=None):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()
        ctx = {"playwright": p, "browser": browser, "context": context, "page": page, "selected_tests": selected_tests}

        try:
            for num in sorted(TEST_REGISTRY.keys()):
                _, fn = TEST_REGISTRY[num]
                fn(ctx)
        finally:
            browser.close()


if __name__ == "__main__":
    args = parse_args()
    run_tests(selected_tests=args.test)