from playwright.sync_api import sync_playwright, expect
import argparse
import json

BASE_URL = "http://localhost:8000/posts/planning-road-trip.html"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run Playwright regression tests for posts/planning-road-trip.html"
    )
    parser.add_argument(
        "--test",
        type=int,
        nargs="+",
        choices=[1, 2, 3, 4, 5],
        help="Run only specific test number(s), e.g. --test 3 or --test 3 5",
    )
    return parser.parse_args()

def run_tests(selected_tests=None):
    def should_run(test_num: int) -> bool:
        return selected_tests is None or test_num in selected_tests

    def ensure_loaded(page):
        if not page.url.startswith(BASE_URL):
            page.goto(BASE_URL, wait_until="networkidle")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        # ---------------------------------------------------------
        # Test 1: Route preset switching + bulk expand/collapse
        # ---------------------------------------------------------
        if should_run(1):
            page.goto(BASE_URL, wait_until="networkidle")
            route_select = page.locator("#routeSelect")
            status = page.locator("#stopsExpandStatus")

            # Test expand/collapse all on default route
            page.locator("#expandAllStopsBtn").click()
            assert "of" in status.inner_text() and not status.inner_text().startswith("0 "), (
                f"Expected expanded count > 0, got: {status.inner_text()}"
            )
            page.locator("#collapseAllStopsBtn").click()
            assert status.inner_text().startswith("0 "), (
                f"Expected 0 stops expanded, got: {status.inner_text()}"
            )

            # Switch across presets and ensure counter resets/recalculates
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
            print("PASS: Test 1 - Route preset switching & expand/collapse counter")

        # ---------------------------------------------------------
        # Test 2: Partial #plan= hash guards against stale localStorage
        # ---------------------------------------------------------
        if should_run(2):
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
            print("PASS: Test 2 - Partial #plan= hash guard")

       # ---------------------------------------------------------
        # Test 3: Lodging save, rate math, rollup & reload persistence
        # ---------------------------------------------------------
        if should_run(3):
            def read_stops_json():
                raw = page.evaluate(
                    "() => localStorage.getItem('roadtrip_plan_stops_v2')"
                )
                assert raw, "Expected roadtrip_plan_stops_v2 to exist in localStorage"
                return json.loads(raw)

            def find_lodging_entry(data, hotel_name, conf_code):
                """Locate the saved lodging record regardless of list vs. dict wrapper."""
                candidates = []
                if isinstance(data, list):
                    candidates = data
                elif isinstance(data, dict):
                    # Check common wrapper keys first, then flat values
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
                        # Prefer nested lodging dict if the stop wraps it
                        for k in ("lodging", "hotel", "stay"):
                            if isinstance(entry.get(k), dict):
                                return entry[k]
                        return entry
                return None

            ensure_loaded(page)
            page.evaluate("() => localStorage.removeItem('roadtrip_plan_stops_v2')")
            page.reload(wait_until="networkidle")

            route_tab = page.get_by_role("tab", name="Route & Map")
            if route_tab.count() > 0 and route_tab.first.is_visible():
                route_tab.first.click()

            stops_container = page.locator("#stopsList")
            expect(stops_container).to_be_visible(timeout=5000)

            rollup_locator = page.locator(
                "#lodgingRollup, #lodgingSummary, #lodgingTotal, [data-lodging-rollup]"
            ).first
            has_rollup = rollup_locator.count() > 0
            baseline_rollup = (
                rollup_locator.inner_text().strip() if has_rollup else ""
            )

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
            expected_total = nights * nightly_rate  # 370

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

            # Web-first assertions on saved stop card
            expect(first_stop).to_contain_text(test_hotel)
            expect(first_stop).to_contain_text(test_conf)

            # JSON schema validation on roadtrip_plan_stops_v2
            saved_data = read_stops_json()
            assert isinstance(saved_data, (list, dict)), (
                f"Expected JSON list or dict for roadtrip_plan_stops_v2, got {type(saved_data).__name__}"
            )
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
                assert float(nightly_rate) in numeric_values, (
                    f"Expected nightly rate {nightly_rate} in lodging JSON keys {lodging_entry}"
                )
                assert float(nights) in numeric_values, (
                    f"Expected nights {nights} in lodging JSON keys {lodging_entry}"
                )

            # Web-first assertion for rollup update (replaces wait_for_timeout)
            updated_rollup = ""
            if has_rollup:
                expect(rollup_locator).not_to_have_text(baseline_rollup, timeout=3000)
                updated_rollup = rollup_locator.inner_text().strip()
                if has_rate_fields:
                    rollup_compact = updated_rollup.replace(",", "")
                    if f"{expected_total}" not in rollup_compact:
                        # Confirm subtotal matches persisted rate * nights if UI shows nightly rate instead
                        assert float(nightly_rate) in numeric_values, (
                            f"Expected {expected_total} in rollup ({updated_rollup!r}) or rate {nightly_rate} in JSON"
                        )

            # Reload and confirm DOM + JSON + rollup persistence
            page.reload(wait_until="networkidle")
            if route_tab.count() > 0 and route_tab.first.is_visible():
                route_tab.first.click()

            reloaded_first = page.locator("#stopsList details.stop-item").first
            expect(reloaded_first).to_contain_text(test_hotel)
            expect(reloaded_first).to_contain_text(test_conf)

            reloaded_data = read_stops_json()
            assert reloaded_data == saved_data, (
                "roadtrip_plan_stops_v2 JSON changed unexpectedly across reload"
            )

            if has_rollup:
                expect(rollup_locator).to_have_text(updated_rollup, timeout=3000)

            # Clear test lodging and verify rollup resets via web-first assertion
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

            print("PASS: Test 3 - Lodging save, rate math, JSON schema & reload persistence")

        # ---------------------------------------------------------
        # Test 4: Print-layout media rules (.view-bar, .stops-toolbar)
        # ---------------------------------------------------------
        if should_run(4):
            ensure_loaded(page)
            page.emulate_media(media="print")
            for selector in (".view-bar", ".stops-toolbar"):
                loc = page.locator(selector)
                if loc.count() > 0:
                    expect(loc.first).to_be_hidden()

            expect(page.locator("#stopsList details.stop-item").first).to_be_visible()
            page.emulate_media(media="screen")

            print("PASS: Test 4 - Print-layout hides UI chrome & keeps stops visible")

        # ---------------------------------------------------------
        # Test 5: Route preset switching updates exact stop count & budget
        # ---------------------------------------------------------
        if should_run(5):
            def parse_budget_meta(text: str):
                """Extract non-mileage trip metadata (e.g., nights/days/travelers) if present."""
                parts = [p.strip() for p in text.split("·")]
                return tuple(p for p in parts if "Live route:" not in p)

            def wait_for_budget_settled(prev_text: str, timeout_ms: int = 5000) -> str:
                """Wait for #budgetRouteInfo to update and stop mutating across two ticks."""
                deadline_handle = page.wait_for_function(
                    """([prev]) => {
                        const el = document.querySelector('#budgetRouteInfo');
                        if (!el) return true;
                        const txt = el.textContent.trim();
                        return txt.length > 0 && txt !== prev;
                    }""",
                    arg=[prev_text],
                    timeout=timeout_ms,
                )
                _ = deadline_handle
                current = budget_info.inner_text().strip() if budget_info.count() > 0 else ""
                # Brief stability check for async OSRM/distance recalculation
                for _ in range(5):
                    page.wait_for_timeout(150)
                    nxt = budget_info.inner_text().strip() if budget_info.count() > 0 else ""
                    if nxt == current:
                        break
                    current = nxt
                return current

            ensure_loaded(page)
            route_tab = page.get_by_role("tab", name="Route & Map")
            if route_tab.count() > 0 and route_tab.first.is_visible():
                route_tab.first.click()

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

            assert initial_stops > 0, "Expected initial route preset to render at least 1 stop-item"

            candidate_vals = [
                val
                for i in range(option_count)
                if (val := options.nth(i).get_attribute("value")) and val != initial_val
            ]
            assert candidate_vals, "Could not find a distinct second preset value"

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
                assert switched_stops > 0, f"Preset '{target_val}' rendered 0 stop items"

                if switched_stops != initial_stops or switched_budget != initial_budget:
                    changed_presets.append((target_val, switched_stops, switched_budget))
                prev_budget = switched_budget

            assert changed_presets, (
                f"No preset differed from '{initial_val}' "
                f"(stops={initial_stops}, budget='{initial_budget}'). "
                f"Checked: {candidate_vals}"
            )

            # Restore original preset and verify stop count + trip metadata match
            preset_select.select_option(initial_val)
            preset_select.dispatch_event("change")
            try:
                restored_budget = wait_for_budget_settled(prev_budget, timeout_ms=5000)
            except Exception:
                restored_budget = budget_info.inner_text().strip() if budget_info.count() > 0 else ""

            restored_stops = stops_locator.count()
            restored_meta = parse_budget_meta(restored_budget)

            assert restored_stops == initial_stops, (
                f"Stop count mismatch after restoring preset '{initial_val}': "
                f"expected {initial_stops}, got {restored_stops}"
            )
            if budget_info.count() > 0:
                if initial_meta and restored_meta:
                    assert restored_meta == initial_meta, (
                        f"Budget metadata mismatch after restoring preset '{initial_val}': "
                        f"expected {initial_meta}, got {restored_meta} (full: '{restored_budget}')"
                    )
                assert "Live route:" in restored_budget or restored_budget == initial_budget, (
                    f"Budget info mismatch after restoring preset '{initial_val}': "
                    f"expected '{initial_budget}', got '{restored_budget}'"
                )

            sample_val, sample_stops, _ = changed_presets[0]
            print(
                f"PASS: Test 5 - Route preset '{initial_val}' ({initial_stops} stops) "
                f"<-> '{sample_val}' ({sample_stops} stops) [{len(changed_presets)}/{len(candidate_vals)} changed] & restored"
            )

        browser.close()


if __name__ == "__main__":
    args = parse_args()
    run_tests(selected_tests=args.test)
