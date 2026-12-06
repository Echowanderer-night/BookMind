"""Two real browser contexts with isolated cookies. Run on a disposable reader database."""

import os
from uuid import uuid4
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

base = os.getenv("BM_READER", "http://127.0.0.1:8623")
out = Path("docs/screens")
out.mkdir(exist_ok=True, parents=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    a, b = [
        browser.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
        for w, h in [(1440, 960), (390, 844)]
    ]
    errors = []
    user = "知阅读者" + uuid4().hex[:5]
    password = uuid4().hex

    def click(p, label):
        p.get_by_role("button", name=label, exact=True).first.click()

    def photo(p, label):
        p.wait_for_timeout(300)
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert p.evaluate(
            "Array.from(document.querySelectorAll('dialog[open]')).every(x=>x.scrollWidth<=x.clientWidth+1)"
        )
        p.screenshot(path=out / (label + ".png"))

    for p in (a, b):
        p.set_default_timeout(10000)
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(base)
        p.locator(".hero").wait_for()
        expect(p.locator(".book .cover")).to_have_count(6)
    a.locator(".book").first.click()
    click(a, "想读")
    a.locator(".toast").wait_for()
    click(a, "登录与书架设置")
    click(a, "没有账号？免费注册")
    photo(a, "24-register")
    a.get_by_label("用户名", exact=True).fill(user)
    a.get_by_label("密码", exact=True).fill(password)
    a.get_by_label("确认密码", exact=True).fill("not-matching")
    click(a, "注册并登录")
    expect(a.locator(".account [role=alert]")).to_contain_text("不一致")
    a.get_by_label("确认密码", exact=True).fill(password)
    click(a, "注册并登录")
    expect(a.locator(".accountEntry")).to_have_text(user)
    expect(a.locator(".status-line")).to_have_text("想读")
    click(b, "登录与书架设置")
    photo(b, "25-mobile-login")
    b.get_by_label("用户名", exact=True).fill(user)
    b.get_by_label("密码", exact=True).fill("wrong-password")
    click(b, "登录")
    expect(b.locator(".account [role=alert]")).to_contain_text("不正确")
    b.get_by_label("密码", exact=True).fill(password)
    click(b, "登录")
    expect(b.locator(".status-line")).to_have_text("想读")
    b.locator(".book").first.click()
    b.locator("dialog").get_by_role("button", name="已读", exact=True).click()
    expect(b.locator(".status-line")).to_have_text("已读")
    expect(a.locator(".status-line")).to_have_text("已读", timeout=12500)
    a.locator(".book").first.click()
    click(a, "5 星")
    expect(b.locator(".status-line")).to_contain_text("5 星", timeout=12500)
    b.reload()
    expect(b.locator(".status-line")).to_have_text("已读 · 喜欢 · 5 星")
    photo(b, "26-sync")
    click(b, "账户与书架设置")
    click(b, "退出登录")
    b.locator(".hero").wait_for()
    click(b, "我的书架")
    expect(b.locator(".book")).to_have_count(0)
    a.reload()
    expect(a.locator(".status-line")).to_have_text("已读 · 喜欢 · 5 星")
    a.goto(base + "/#home?book=178")
    a.locator(".synopsis").wait_for()
    expect(a.locator(".detail .cover").first).to_be_visible()
    photo(a, "27-book")
    click(a, "展开简介")
    expect(a.locator(".synopsis p")).not_to_have_class("collapsed")
    click(a, "关闭")
    a.goto(base + "/#home?book=464")
    expect(a.locator(".synopsis")).to_contain_text("新约")
    assert not errors, errors
    browser.close()
    print(
        "PASS register, wrong password, guest import, two-way live sync, reload, logout isolation, catalog, cover layout"
    )
