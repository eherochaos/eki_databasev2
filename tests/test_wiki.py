from __future__ import annotations

import unittest
from unittest.mock import patch

from apps.crawler.wiki import (
    WIKI_DETAIL_PARSER_VERSION,
    WikiFetchSession,
    fetch_wiki_page_html,
    parse_wiki_detail_html,
    parse_wiki_index_html,
)


class WikiParserTestCase(unittest.TestCase):
    def test_fetch_wiki_page_html_reuses_single_browser_session(self) -> None:
        html_pages = iter(
            [
                "<html><body><div id='wikibody'><h1>first</h1></div></body></html>",
                "<html><body><div id='wikibody'><h1>second</h1></div></body></html>",
            ]
        )

        class FakeResponse:
            status = 200

        class FakePage:
            def goto(self, *_: object, **__: object) -> FakeResponse:
                return FakeResponse()

            def title(self) -> str:
                return "wiki"

            def wait_for_function(self, *_: object, **__: object) -> None:
                return None

            def wait_for_timeout(self, *_: object, **__: object) -> None:
                return None

            def content(self) -> str:
                return next(html_pages)

            def close(self) -> None:
                return None

        class FakeContext:
            def __init__(self) -> None:
                self.new_page_call_count = 0
                self.page = FakePage()

            def add_init_script(self, *_: object, **__: object) -> None:
                return None

            def new_page(self) -> FakePage:
                self.new_page_call_count += 1
                return self.page

            def close(self) -> None:
                return None

        class FakeBrowser:
            def __init__(self, context: FakeContext) -> None:
                self.context = context

            def new_context(self, *_: object, **__: object) -> FakeContext:
                return self.context

            def close(self) -> None:
                return None

        class FakePlaywright:
            def __init__(self, browser: FakeBrowser) -> None:
                self.chromium = self
                self.browser = browser
                self.launch_call_count = 0

            def launch(self, *_: object, **__: object) -> FakeBrowser:
                self.launch_call_count += 1
                return self.browser

        class FakePlaywrightManager:
            def __init__(self, playwright: FakePlaywright) -> None:
                self.playwright = playwright

            def __enter__(self) -> FakePlaywright:
                return self.playwright

            def __exit__(self, *_: object) -> None:
                return None

        fake_context = FakeContext()
        fake_browser = FakeBrowser(fake_context)
        fake_playwright = FakePlaywright(fake_browser)

        with patch(
            "apps.crawler.wiki.sync_playwright",
            return_value=FakePlaywrightManager(fake_playwright),
        ):
            with WikiFetchSession() as session:
                first_html = fetch_wiki_page_html("https://example.invalid/1", session=session)
                second_html = fetch_wiki_page_html("https://example.invalid/2", session=session)

        self.assertIn("first", first_html)
        self.assertIn("second", second_html)
        self.assertEqual(fake_playwright.launch_call_count, 1)
        self.assertEqual(fake_context.new_page_call_count, 1)

    def test_parse_wiki_index_normalizes_font_mapped_card_code(self) -> None:
        html = """
        <html>
          <body>
            <div id="wikibody">
              <table>
                <tr>
                  <th>No.</th>
                  <th>勢力</th>
                  <th>時代</th>
                  <th>レア</th>
                  <th>武将名</th>
                  <th>コスト</th>
                </tr>
                <tr>
                  <td>哱001</td>
                  <td>蒼</td>
                  <td>江戸･幕末</td>
                  <td>ノーマル</td>
                  <td><a href="/eiketsu-taisen/pages/63.html">池内蔵太</a></td>
                  <td>1.0</td>
                </tr>
              </table>
            </div>
          </body>
        </html>
        """

        entry = parse_wiki_index_html(html)[0]
        self.assertEqual(entry.card_code, "蒼001")
        self.assertEqual(
            entry.wiki_url,
            "https://w.atwiki.jp/eiketsu-taisen/pages/63.html",
        )

    def test_parse_wiki_detail_html_handles_alias_titles_and_table_fallbacks(self) -> None:
        html = """
        <html>
          <head>
            <title>カードリスト &gt; 緋 &gt; 緋021_曹操</title>
          </head>
          <body>
            <div id="wikibody">
              <h2>カードリスト &gt; 緋 &gt; 緋021_曹操</h2>
              <div>勢力 緋\n武将名 曹操\nコスト 2.5</div>
              <h3>説明</h3>
              <div>魏の主君。</div>
              <h3>使用感</h3>
              <div>扱いやすい号令役。</div>
              <table>
                <tr><th>修正Ver.</th><th>変更点</th></tr>
                <tr><td>Ver.1.0</td><td>初出</td></tr>
              </table>
              <table>
                <tr><th>＼</th><th>台詞</th></tr>
                <tr><td>開幕</td><td>進め</td></tr>
              </table>
              <table>
                <tr><th>対象武将：緋042夏侯惇</th></tr>
                <tr><td>反応する。</td></tr>
              </table>
              <div>最終更新：2026年03月29日 18:00</div>
            </div>
          </body>
        </html>
        """

        detail = parse_wiki_detail_html(
            html,
            wiki_url="https://w.atwiki.jp/eiketsu-taisen/pages/999.html",
        )

        self.assertEqual(detail.page_title, "カードリスト > 緋 > 緋021_曹操")
        self.assertIn("勢力 緋", detail.profile_text)
        self.assertEqual(detail.description_text, "魏の主君。")
        self.assertEqual(detail.impression_text, "扱いやすい号令役。")
        self.assertIn("修正Ver.", detail.history_text)
        self.assertIn("台詞", detail.lines_text)
        self.assertIn("対象武将", detail.gift_text)
        self.assertEqual(detail.parse_status, "complete")
        self.assertEqual(detail.parse_issue_types, ())
        self.assertEqual(detail.parser_version, WIKI_DETAIL_PARSER_VERSION)


if __name__ == "__main__":
    unittest.main()
