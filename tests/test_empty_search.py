"""0 结果搜索：空滚提前退出 + 原因诊断单测（不启动真实浏览器）。"""

from types import SimpleNamespace

from boss_firefox import BossScraper


def _no_wait(monkeypatch):
    monkeypatch.setattr("boss_firefox.time", SimpleNamespace(sleep=lambda *a, **k: None))
    monkeypatch.setattr("boss_firefox.random", SimpleNamespace(uniform=lambda a, b: 0))


class FakeLoc:
    def __init__(self, count=0):
        self._count = count

    def count(self):
        return self._count


class FakePage:
    def __init__(self, card_count=0, body="", url="https://www.zhipin.com/web/geek/job"):
        self.card_count = card_count
        self.body = body
        self.url = url
        self.eval_calls = 0

    def evaluate(self, script):
        self.eval_calls += 1
        return None

    def locator(self, selector):
        return FakeLoc(self.card_count)

    def inner_text(self, selector):
        return self.body


def test_scroll_all_exits_early_when_no_cards(monkeypatch):
    page = FakePage(card_count=0)
    scraper = BossScraper()
    scraper.page = page
    _no_wait(monkeypatch)

    scraper._scroll_all(max_scrolls=80)

    # 3 轮空滚 + 1 次滚回顶部，不应滚满 80 次
    assert page.eval_calls == 4


def test_diagnose_empty_search_distinguishes_login_block_and_no_match(monkeypatch):
    scraper = BossScraper()
    monkeypatch.setattr(BossScraper, "_login_prompt_visible", lambda self: True)
    scraper.page = FakePage(body="请登录")
    assert "登录" in scraper._diagnose_empty_search()

    monkeypatch.setattr(BossScraper, "_login_prompt_visible", lambda self: False)
    scraper.page = FakePage(body="安全验证，请完成验证")
    assert "安全验证" in scraper._diagnose_empty_search()

    scraper.page = FakePage(body="没有找到相关岗位")
    assert "无匹配岗位" in scraper._diagnose_empty_search()


def test_scroll_all_still_stops_on_stable_nonzero_cards(monkeypatch):
    page = FakePage(card_count=30)
    scraper = BossScraper()
    scraper.page = page
    _no_wait(monkeypatch)

    scraper._scroll_all(max_scrolls=80, stable_rounds=4)

    # 首次 30 != 0，随后 4 轮稳定 + 1 次滚回顶部
    assert page.eval_calls == 6
