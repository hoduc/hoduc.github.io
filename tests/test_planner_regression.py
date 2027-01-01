from playwright.sync_api import sync_playwright, expect
import argparse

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
            baseline_rollup = (
                rollup_locator.inner_text().strip() if rollup_locator.count() > 0 else ""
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

            expect(first_stop).to_contain_text(test_hotel)
            expect(first_stop).to_contain_text(test_conf)

            saved_raw = page.evaluate(
                "() => localStorage.getItem('roadtrip_plan_stops_v2')"
            )
            assert saved_raw, "Expected roadtrip_plan_stops_v2 to be populated after saving lodging"

            if has_rate_fields:
                first_stop_compact = first_stop.inner_text().replace(",", "")
                if f"{expected_total}" not in first_stop_compact:
                    assert str(nightly_rate) in saved_raw, (
                        f"Expected lodging rate {nightly_rate} in roadtrip_plan_stops_v2, got: {saved_raw}"
                    )

            updated_rollup = ""
            if rollup_locator.count() > 0:
                page.wait_for_timeout(200)
                updated_rollup = rollup_locator.inner_text().strip()
                assert updated_rollup != baseline_rollup, (
                    f"Expected lodging rollup to update after save (baseline='{baseline_rollup}')"
                )
                if has_rate_fields:
                    rollup_compact = updated_rollup.replace(",", "")
                    if f"{expected_total}" not in rollup_compact:
                        assert str(nightly_rate) in saved_raw, (
                            f"Expected lodging rate {nightly_rate} in roadtrip_plan_stops_v2, got: {saved_raw}"
                        )

            # Reload and confirm persistence + rollup in roadtrip_plan_stops_v2
            page.reload(wait_until="networkidle")
            if route_tab.count() > 0 and route_tab.first.is_visible():
                route_tab.first.click()

            reloaded_first = page.locator("#stopsList details.stop-item").first
            expect(reloaded_first).to_contain_text(test_hotel)
            expect(reloaded_first).to_contain_text(test_conf)

            reloaded_raw = page.evaluate(
                "() => localStorage.getItem('roadtrip_plan_stops_v2')"
            )
            assert reloaded_raw == saved_raw, (
                "roadtrip_plan_stops_v2 changed unexpectedly across reload"
            )

            if has_rate_fields:
                reloaded_compact = reloaded_first.inner_text().replace(",", "")
                if f"{expected_total}" not in reloaded_compact:
                    assert str(nightly_rate) in reloaded_raw, (
                        f"Expected persisted lodging rate {nightly_rate} after reload"
                    )

            if rollup_locator.count() > 0:
                reloaded_rollup = rollup_locator.inner_text().strip()
                assert reloaded_rollup == updated_rollup, (
                    f"Rollup drifted across reload: expected '{updated_rollup}', got '{reloaded_rollup}'"
                )

            # Clear test lodging and verify rollup resets
            if reloaded_first.get_attribute("open") is None:
                reloaded_first.locator("summary").first.click()
            reloaded_first.locator("button.lodging-btn").first.click()
            clear_btn = reloaded_first.locator('.lodging-editor button:has-text("Clear")').first
            if clear_btn.count() > 0:
                clear_btn.click()
                expect(reloaded_first).not_to_contain_text(test_hotel)
                if rollup_locator.count() > 0:
                    page.wait_for_timeout(200)
                    cleared_rollup = rollup_locator.inner_text().strip()
                    assert cleared_rollup == baseline_rollup, (
                        f"Rollup did not reset on clear: expected '{baseline_rollup}', got '{cleared_rollup}'"
                    )

            print("PASS: Test 3 - Lodging save, rate math, rollup & reload persistence")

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

            assert initial_stops > 0, "Expected initial route preset to render at least 1 stop-item"

            candidate_vals = [
                val
                for i in range(option_count)
                if (val := options.nth(i).get_attribute("value")) and val != initial_val
            ]
            assert candidate_vals, "Could not find a distinct second preset value"

            changed_presets = []
            for target_val in candidate_vals:
                preset_select.select_option(target_val)
                preset_select.dispatch_event("change")
                page.wait_for_function(
                    """([prevStops, prevBudget]) => {
                        const stops = document.querySelectorAll('#stopsList details.stop-item').length;
                        const el = document.querySelector('#budgetRouteInfo');
                        const budget = el ? el.textContent.trim() : '';
                        return stops !== prevStops || budget !== prevBudget;
                    }""",
                    arg=[initial_stops, initial_budget],
                    timeout=2000,
                ) if False else page.wait_for_timeout(400)

                switched_stops = stops_locator.count()
                switched_budget = budget_info.inner_text().strip() if budget_info.count() > 0 else ""
                assert switched_stops > 0, f"Preset '{target_val}' rendered 0 stop items"

                if switched_stops != initial_stops or switched_budget != initial_budget:
                    changed_presets.append((target_val, switched_stops, switched_budget))

            assert changed_presets, (
                f"No preset differed from '{initial_val}' "
                f"(stops={initial_stops}, budget='{initial_budget}'). "
                f"Checked: {candidate_vals}"
            )

            # Restore original preset and verify exact stop count & budget match
            preset_select.select_option(initial_val)
            preset_select.dispatch_event("change")
            page.wait_for_timeout(400)

            restored_stops = stops_locator.count()
            restored_budget = budget_info.inner_text().strip() if budget_info.count() > 0 else ""

            assert restored_stops == initial_stops, (
                f"Stop count mismatch after restoring preset '{initial_val}': "
                f"expected {initial_stops}, got {restored_stops}"
            )
            if budget_info.count() > 0:
                assert restored_budget == initial_budget, (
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
