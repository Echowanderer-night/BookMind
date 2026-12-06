"""End-to-end review of blocking, explanations, saved results and all six audit cases."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

base = os.getenv("BM_BASE", "http://127.0.0.1:8619")
out = Path("docs/screens")
out.mkdir(exist_ok=True)
with sync_playwright() as runtime:
    browser = runtime.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(
        viewport={"width": 1440, "height": 960}, reduced_motion="reduce"
    )
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7000)

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def width():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    page.goto(base)
    book = page.locator(".book").first
    title = book.get_attribute("title")
    book.click()
    click("不感兴趣")
    expect(page.locator(".book")).to_have_count(6)
    expect(page.locator(".book").filter(has_text=title)).to_have_count(0)
    click("撤销")
    expect(book).to_have_attribute("title", title)
    hot = page.locator(".ranked button").first
    name = hot.locator("strong").inner_text()
    hot.click()
    click("不感兴趣")
    expect(page.locator(".ranked button")).to_have_count(6)
    expect(page.locator(".ranked strong").filter(has_text=name)).to_have_count(0)
    page.reload()
    page.locator(".ranked").wait_for()
    expect(page.locator(".ranked strong").filter(has_text=name)).to_have_count(0)
    click("选书开启推荐")
    page.locator(".pick button").first.click()
    click("生成推荐")
    page.get_by_text("为你推荐", exact=True).wait_for()
    expect(page.locator(".book").first).to_have_attribute("title", "火星救援")
    click("拓宽书单")
    expect(page.locator(".book").first).to_have_attribute("title", "黑暗森林")
    click("精准推荐")
    expect(page.locator(".book").first).to_have_attribute("title", "火星救援")
    click("推荐对比")
    page.locator(".weight-info summary").click()
    page.locator(".toast").wait_for(state="hidden")
    expect(page.locator(".weight-info a")).to_be_in_viewport()
    url = page.locator(".weight-info a").get_attribute("href")
    payload = page.request.get(base + url).json()
    assert len(payload["results"]) == 3
    w = payload["results"][2]["weight"]
    assert (
        str(round(100 * w)) + "%" in page.locator(".weight-info summary").inner_text()
    )
    expect(page.locator(".compareBook")).to_have_count(30)
    width()
    page.screenshot(path=out / "12-policy.png")
    page.set_viewport_size({"width": 390, "height": 844})
    width()
    page.set_viewport_size({"width": 1440, "height": 960})
    click("实验中心")
    click("模型选型")
    expect(page.locator(".lab table").first.locator("tbody tr")).to_have_count(12)
    expect(page.locator(".lab table").first.locator("tbody tr").first).to_contain_text(
        "精准推荐"
    )
    page.locator(".lab table").first.screenshot(path=out / "15-selection.png")
    page.set_viewport_size({"width": 390, "height": 844})
    width()
    page.set_viewport_size({"width": 1440, "height": 960})
    click("命中复核")
    evidence = page.request.get(base + "/audit.json").json()
    for k in [3, 1, 10]:
        click(f"已知 {k} 本")
        for i, label in enumerate(["提升案例", "退步案例"]):
            click(label)
            item = evidence["cases"][str(k)][i]
            expect(page.locator(".meta")).to_contain_text(f"测试序号 {item['row']} ")
            for j, m in enumerate(item["methods"]):
                col = page.locator(".method").nth(j)
                expect(col.locator(".hit")).to_have_count(
                    sum(b["hit"] for b in m["items"])
                )
                expect(col.locator(".entry span")).to_have_text(
                    [b["title"] for b in m["items"]]
                )
            width()
            if k == 3:
                page.locator(".audit").screenshot(path=out / f"{13 + i}-audit.png")
            page.set_viewport_size({"width": 390, "height": 844})
            width()
            page.set_viewport_size({"width": 1440, "height": 960})
    click("新读者")
    page.locator("canvas").first.wait_for()
    assert not errors, errors
    print(
        "Passed: shelf exclusions, undo, persistence, policy, snapshot, 6 case pairs, mobile, chart remount."
    )
    browser.close()
