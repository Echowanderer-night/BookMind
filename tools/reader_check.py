"""Smoke-test the reader build and ensure showcase-only data stays off reader routes."""

import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

base = os.environ.get("BM_READER", "http://127.0.0.1:8618")
folder = Path("docs/screens")
folder.mkdir(parents=True, exist_ok=True)
forbidden = [
    "训练读者",
    "前十新增",
    "无收缩",
    "协同贡献",
    "算法",
    "权重",
    "实验中心",
    "关于项目",
    "推荐对比",
    "贡献分",
    "NDCG",
    "会话",
    "artifacts",
    "调参",
    "下载指标",
    "学习记录",
    "项目说明",
    "原自适应",
    "模型文件",
]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    for width, height in [(1440, 960), (390, 844)]:
        ctx = browser.new_context(
            viewport={"width": width, "height": height}, reduced_motion="reduce"
        )
        page = ctx.new_page()
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def click(label):
            page.get_by_role("button", name=label, exact=True).first.click()

        def inspect(name=None):
            page.wait_for_timeout(180)
            body = page.locator("body").inner_text()
            assert not [w for w in forbidden if w in body], body[:350]
            assert page.evaluate(
                "document.documentElement.scrollWidth<=window.innerWidth"
            )
            if name:
                page.screenshot(path=folder / (name + ".png"))

        page.goto(base + "/#lab")
        page.locator(".hero").wait_for()
        assert page.locator("nav button").all_text_contents() == [
            "发现",
            "图书馆",
            "我的书架",
        ]
        assert page.url.endswith("#home")
        inspect("16-reader" if width > 600 else "17-reader-mobile")
        for endpoint in [
            "/api/experiments",
            "/demo.mp4",
            "/audit.json",
            "/api/snapshots/123",
            "/docs",
            "/openapi.json",
            "/redoc",
            "/showcase/index.html",
        ]:
            assert page.request.get(base + endpoint).status == 404, endpoint
        assert page.request.post(base + "/api/compare").status in (404, 405)
        click("挑选喜欢的书")
        page.locator(".pick button").first.wait_for()
        inspect()
        click("科幻")
        click("生成推荐")
        page.get_by_text("为你推荐", exact=True).wait_for()
        click("调整喜好")
        page.locator(".pick button").first.click()
        expect(page.locator("dialog .tabs")).to_have_count(0)
        click("生成推荐")
        first = page.locator(".book").first
        expect(first).to_have_attribute("title", "火星救援")
        data = page.request.get(base + "/api/recommendations").json()
        assert set(data) == {"rev", "results"} and set(data["results"][0]) == {"items"}
        assert not set(data["results"][0]["items"][0]) & {
            "cf",
            "score",
            "content",
            "seed",
            "common",
            "parameters",
        }
        page.locator(".toast").wait_for(state="hidden")
        page.evaluate("window.scrollTo(0,0)")
        inspect("18-reader-list" if width > 600 else None)
        first.click()
        expect(page.locator("dialog .explain")).to_contain_text("三体")
        inspect("19-reader-detail" if width > 600 else "20-reader-mobile-detail")
        click("关闭")
        click("换个口味")
        expect(first).to_have_attribute("title", "黑暗森林")
        first.click()
        click("不感兴趣")
        expect(page.locator(".book[title='黑暗森林']")).to_have_count(0)
        click("撤销")
        expect(first).to_have_attribute("title", "黑暗森林")
        first.click()
        click("5 星")
        click("我的书架")
        click("已评分")
        expect(first).to_have_attribute("title", "黑暗森林")
        inspect()
        query = page.get_by_role("textbox", name="搜索书名或作者")
        query.fill("刘慈欣")
        query.press("Enter")
        page.locator(".book[title='三体']").first.wait_for()
        inspect()
        query.fill("none-98342424")
        query.press("Enter")
        page.get_by_text("没有找到匹配的书", exact=True).wait_for()
        inspect()
        click("关于知阅")
        expect(page.locator("dialog")).to_contain_text("Goodbooks-10k")
        inspect()
        click("关闭")
        click("登录与书架设置")
        inspect()
        click("清空书架和偏好")
        inspect()
        click("确认清空")
        page.locator(".hero").wait_for()
        click("我的书架")
        expect(page.locator(".book")).to_have_count(0)
        inspect()
        assert not errors, errors
        print("Reader checks passed", width)
        ctx.close()
    browser.close()
