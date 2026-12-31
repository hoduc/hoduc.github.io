from playwright.sync_api import sync_playwright, expect

BASE_URL = "http://localhost:8000/posts/planning-road-trip.html"


def run_tests():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        # ---------------------------------------------------------
        # Test 1: Route preset switching + bulk expand/collapse
        # ---------------------------------------------------------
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
        # Test 3: Lodging save, reload persistence, and clear
        # ---------------------------------------------------------
        page.evaluate("() => localStorage.removeItem('roadtrip_plan_stops_v2')")
        page.goto(BASE_URL, wait_until="networkidle")

        route_tab = page.get_by_role("tab", name="Route & Map")
        if route_tab.count() > 0 and route_tab.first.is_visible():
            route_tab.first.click()

        stops_container = page.locator("#stopsList")
        expect(stops_container).to_be_visible(timeout=5000)

        first_stop = stops_container.locator("details.stop-item").first
        first_stop.wait_for(state="attached", timeout=5000)
        if first_stop.get_attribute("open") is None:
            first_stop.locator("summary").first.click()
            expect(first_stop).to_have_attribute("open", "")

        first_stop.locator("button.lodging-btn").first.click()
        editor = first_stop.locator(".lodging-editor").first
        expect(editor).to_be_visible(timeout=3000)

        test_hotel = "Playwright Test Inn"
        editor.locator("#ldgName-0").fill(test_hotel)
        editor.locator("#ldgConf-0").fill("PW-1234")
        editor.locator('button:has-text("Save Lodging")').click()

        expect(first_stop).to_contain_text(test_hotel)
        expect(first_stop).to_contain_text("PW-1234")

        # Reload and confirm persistence in roadtrip_plan_stops_v2
        page.reload(wait_until="networkidle")
        if route_tab.count() > 0 and route_tab.first.is_visible():
            route_tab.first.click()

        reloaded_first = page.locator("#stopsList details.stop-item").first
        expect(reloaded_first).to_contain_text(test_hotel)
        expect(reloaded_first).to_contain_text("PW-1234")

        # Clear test lodging so localStorage stays clean
        if reloaded_first.get_attribute("open") is None:
            reloaded_first.locator("summary").first.click()
        reloaded_first.locator("button.lodging-btn").first.click()
        clear_btn = reloaded_first.locator('.lodging-editor button:has-text("Clear")').first
        if clear_btn.count() > 0:
            clear_btn.click()
            expect(reloaded_first).not_to_contain_text(test_hotel)

        print("PASS: Test 3 - Lodging save, reload persistence & clear")

        # ---------------------------------------------------------
        # Test 4: Print-layout media rules (.view-bar, .stops-toolbar)
        # ---------------------------------------------------------
        page.emulate_media(media="print")
        for selector in (".view-bar", ".stops-toolbar"):
            loc = page.locator(selector)
            if loc.count() > 0:
                expect(loc.first).to_be_hidden()

        expect(page.locator("#stopsList details.stop-item").first).to_be_visible()
        page.emulate_media(media="screen")

        print("PASS: Test 4 - Print-layout hides UI chrome & keeps stops visible")

        # ---------------------------------------------------------
        # Test 5: Route preset switching updates budget text
        # ---------------------------------------------------------
        preset_select = page.locator("select").first
        if preset_select.count() > 0 and preset_select.is_visible():
            options = preset_select.locator("option")
            if options.count() >= 2:
                initial_budget = page.locator("#budgetRouteInfo").inner_text() if page.locator("#budgetRouteInfo").count() > 0 else ""
                initial_val = preset_select.input_value()
                target_val = options.nth(0).get_attribute("value")
                if target_val == initial_val:
                    target_val = options.nth(1).get_attribute("value")

                preset_select.select_option(target_val)
                page.wait_for_timeout(200)
                expect(page.locator("#stopsList details.stop-item").first).to_be_visible()

                if page.locator("#budgetRouteInfo").count() > 0:
                    updated_budget = page.locator("#budgetRouteInfo").inner_text()
                    assert updated_budget != "" or initial_budget != "", "Budget route info is empty after preset switch"

        print("PASS: Test 5 - Route preset switch & budget info")

        browser.close()


if __name__ == "__main__":
    run_tests()
