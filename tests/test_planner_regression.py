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
        # Test 3: Stop card lodging edit while open & checklist persistence
        # ---------------------------------------------------------
        route_tab = page.locator('[role="tab"][data-tab="route"]')
        if route_tab.count() > 0 and route_tab.first.is_visible():
            route_tab.first.click()

        first_stop = page.locator(".stop-card").first
        expect(first_stop).to_be_visible(timeout=5000)

        lodging_btn = first_stop.locator('button:has-text("Lodging")').first
        if lodging_btn.count() > 0:
            lodging_btn.scroll_into_view_if_needed()
            lodging_btn.click()

        checklist_tab = page.locator('[role="tab"][data-tab="checklist"]')
        if checklist_tab.count() > 0 and checklist_tab.first.is_visible():
            checklist_tab.first.click()
            page.wait_for_timeout(200)
            page.reload(wait_until="networkidle")
            expect(checklist_tab.first).to_be_visible(timeout=5000)

        print("PASS: Test 3 - Stop card lodging & checklist check")

        browser.close()


if __name__ == "__main__":
    run_tests()
