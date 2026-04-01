from __future__ import annotations

from dataclasses import dataclass
from os import getenv
import random
import re
import time
from typing import Any, Callable, Iterable
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright
except ImportError:
    # 让仅做 HTML 解析和单元测试的环境不必强依赖 Playwright。
    # 真正执行抓取时，再给出清晰的缺失依赖提示。
    PlaywrightError = RuntimeError
    PlaywrightTimeoutError = TimeoutError
    sync_playwright = None


WIKI_BASE_URL = "https://w.atwiki.jp"
WIKI_INDEX_URL = "https://w.atwiki.jp/eiketsu-taisen/pages/216.html"
WIKI_DETAIL_PARSER_VERSION = "wiki_detail_v2"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)
STEALTH_INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['ja-JP', 'ja', 'en-US'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3] });
"""
DEFAULT_FETCH_ATTEMPTS = 3
DEFAULT_BACKOFF_SECONDS = 1.0
DEFAULT_BACKOFF_JITTER_SECONDS = 0.25
WIKI_SECTION_ALIASES = {
    "計略内容": ("計略内容", "計略説明", "計略"),
    "調整履歴": ("調整履歴", "修正履歴", "調整"),
    "所感": ("所感", "使用感"),
    "解説": ("解説", "説明"),
    "台詞": ("台詞", "セリフ"),
    "贈り物の特殊演出": ("贈り物の特殊演出", "贈り物", "特殊演出"),
}
WIKI_SECTION_ALIAS_TO_CANONICAL = {
    alias: canonical
    for canonical, aliases in WIKI_SECTION_ALIASES.items()
    for alias in aliases
}


@dataclass(frozen=True)
class WikiIndexEntry:
    card_code: str
    wiki_url: str
    name: str
    faction: str
    period: str
    rarity: str


@dataclass(frozen=True)
class WikiDetailRecord:
    wiki_url: str
    page_title: str
    profile_text: str
    strat_detail_text: str
    history_text: str
    impression_text: str
    description_text: str
    lines_text: str
    gift_text: str
    last_updated_text: str
    sections: dict[str, str]
    body_text: str
    parse_status: str
    parse_issue_types: tuple[str, ...]
    parser_version: str


class RetryableWikiFetchError(RuntimeError):
    """Temporary wiki fetch error that can be retried safely."""


class MissingPlaywrightDependencyError(RuntimeError):
    """Raised when wiki fetching is requested without Playwright installed."""


class WikiFetchSession:
    def __init__(
        self,
        *,
        headless: bool | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if headless is None:
            headless = getenv("EKI_WIKI_HEADLESS", "1") != "0"

        self.headless = headless
        self.sleep_fn = sleep_fn
        self.attempt_count = 0
        self.retry_count = 0
        self._playwright_cm: Any | None = None
        self._playwright: Any | None = None
        self._browser: Any | None = None
        self._context: Any | None = None
        self._page: Any | None = None

    def __enter__(self) -> "WikiFetchSession":
        self._ensure_runtime()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._reset_runtime()

    def fetch_html(
        self,
        url: str,
        *,
        timeout_ms: int = 60_000,
        max_attempts: int = DEFAULT_FETCH_ATTEMPTS,
    ) -> str:
        last_error: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            self.attempt_count += 1
            try:
                page = self._ensure_page()
                return _fetch_wiki_page_html_with_page(
                    page,
                    url,
                    timeout_ms=timeout_ms,
                )
            except Exception as exc:
                last_error = exc
                if attempt >= max_attempts or not _is_retryable_wiki_error(exc):
                    raise

                self.retry_count += 1
                self._reset_runtime()
                # 临时网络异常后直接重建 runtime，避免脏 page/context 影响后续抓取。
                self._reset_runtime()
                self.sleep_fn(_build_retry_delay(attempt))

        assert last_error is not None
        raise last_error

    def _ensure_page(self) -> Any:
        self._ensure_runtime()
        if self._page is None:
            assert self._context is not None
            self._page = self._context.new_page()
        return self._page

    def _ensure_runtime(self) -> None:
        if self._context is not None:
            return
        if sync_playwright is None:
            raise MissingPlaywrightDependencyError(
                "wiki 抓取需要额外安装 playwright；当前环境仅具备解析能力。"
            )

        self._playwright_cm = sync_playwright()
        self._playwright = self._playwright_cm.__enter__()
        self._browser = self._playwright.chromium.launch(
            headless=self.headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        self._context = self._browser.new_context(
            user_agent=DEFAULT_USER_AGENT,
            locale="ja-JP",
            viewport={"width": 1440, "height": 2000},
        )
        self._context.add_init_script(STEALTH_INIT_SCRIPT)

    def _reset_runtime(self) -> None:
        if self._page is not None:
            self._page.close()
            self._page = None
        if self._context is not None:
            self._context.close()
            self._context = None
        if self._browser is not None:
            self._browser.close()
            self._browser = None
        if self._playwright_cm is not None:
            self._playwright_cm.__exit__(None, None, None)
            self._playwright_cm = None
            self._playwright = None


def _fetch_wiki_page_html_with_page(
    page: Any,
    url: str,
    *,
    timeout_ms: int,
) -> str:
    response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
    if response is not None and response.status >= 500:
        raise RetryableWikiFetchError(f"wiki returned HTTP {response.status}")

    if _is_cloudflare_challenge(page.title(), ""):
        raise RetryableWikiFetchError("wiki page is behind Cloudflare challenge")

    page.wait_for_function(
        """
        () => {
            const title = document.title || '';
            if (title.includes('Just a moment')) {
                return false;
            }
            const wikiBody = document.querySelector('#wikibody');
            if (!wikiBody) {
                return false;
            }
            return Boolean(wikiBody.querySelector('h1, h2'));
        }
        """,
        timeout=timeout_ms,
    )
    page.wait_for_timeout(1000)
    html = page.content()
    if _is_cloudflare_challenge(page.title(), html):
        raise RetryableWikiFetchError("wiki page is behind Cloudflare challenge")
    return html


def _is_retryable_wiki_error(error: Exception) -> bool:
    if isinstance(error, RetryableWikiFetchError):
        return True
    if isinstance(error, (PlaywrightTimeoutError, TimeoutError, ConnectionError)):
        return True
    if isinstance(error, PlaywrightError):
        message = str(error).lower()
        return any(
            marker in message
            for marker in (
                "net::err",
                "timeout",
                "connection",
                "closed",
                "target page",
                "browser has been closed",
            )
        )
    return False


def _build_retry_delay(attempt: int) -> float:
    base_delay = DEFAULT_BACKOFF_SECONDS * (2 ** max(0, attempt - 1))
    jitter = random.uniform(0.0, DEFAULT_BACKOFF_JITTER_SECONDS)
    return base_delay + jitter


def _is_cloudflare_challenge(title: str, html: str) -> bool:
    title_text = title.lower()
    html_text = html.lower()
    return "just a moment" in title_text or "cf-challenge" in html_text


def fetch_wiki_page_html(
    url: str,
    *,
    timeout_ms: int = 60_000,
    headless: bool | None = None,
    session: WikiFetchSession | None = None,
) -> str:
    if session is not None:
        return session.fetch_html(url, timeout_ms=timeout_ms)

    with WikiFetchSession(headless=headless) as fetch_session:
        return fetch_session.fetch_html(url, timeout_ms=timeout_ms)

    if headless is None:
        headless = getenv("EKI_WIKI_HEADLESS", "1") != "0"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            user_agent=DEFAULT_USER_AGENT,
            locale="ja-JP",
            viewport={"width": 1440, "height": 2000},
        )
        context.add_init_script(STEALTH_INIT_SCRIPT)
        page = context.new_page()

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_function(
                """
                () => {
                    const title = document.title || '';
                    if (title.includes('Just a moment')) {
                        return false;
                    }
                    const wikiBody = document.querySelector('#wikibody');
                    if (!wikiBody) {
                        return false;
                    }
                    return Boolean(wikiBody.querySelector('h1, h2'));
                }
                """,
                timeout=timeout_ms,
            )
            page.wait_for_timeout(1000)
            html = page.content()
            if "Just a moment" in page.title():
                raise RuntimeError(
                    "wiki 页面仍停留在 Cloudflare 校验页，暂时无法抓取。"
                )
            return html
        finally:
            context.close()
            browser.close()


def parse_wiki_index_html(html: str) -> tuple[WikiIndexEntry, ...]:
    soup = BeautifulSoup(html, "lxml")
    table = _find_wiki_index_table(soup)

    items_by_code: dict[str, WikiIndexEntry] = {}
    rows = table.find_all("tr")
    for row in rows[1:]:
        cells = row.find_all(["td", "th"])
        if len(cells) < 6:
            continue

        raw_card_code = _normalize_inline_text(cells[0].get_text(" ", strip=True))
        faction = _normalize_inline_text(cells[1].get_text(" ", strip=True))
        name_cell = cells[4]
        link = name_cell.find("a")
        if not raw_card_code or link is None or not link.get("href"):
            continue

        card_code = _normalize_wiki_card_code(raw_card_code, faction)
        items_by_code[card_code] = WikiIndexEntry(
            card_code=card_code,
            wiki_url=urljoin(WIKI_BASE_URL, link["href"]),
            name=_normalize_inline_text(name_cell.get_text(" ", strip=True)),
            faction=faction,
            period=_normalize_inline_text(cells[2].get_text(" ", strip=True)),
            rarity=_normalize_inline_text(cells[3].get_text(" ", strip=True)),
        )

    return tuple(items_by_code[key] for key in sorted(items_by_code))


def parse_wiki_detail_html(
    html: str,
    *,
    wiki_url: str,
) -> WikiDetailRecord:
    soup = BeautifulSoup(html, "lxml")
    wiki_body = soup.select_one("#wikibody")
    if wiki_body is None:
        raise ValueError("wiki 详情页缺少 #wikibody，无法解析。")

    page_title = _extract_wiki_page_title(soup, wiki_body)

    preamble_parts: list[str] = []
    section_chunks: dict[str, list[str]] = {}
    current_section: str | None = None
    last_updated_text = ""

    for child in _iter_tag_children(wiki_body):
        tag_name = child.name.lower()
        text = _extract_node_text(child)

        if tag_name in {"script", "style", "hr", "br"}:
            continue
        if tag_name in {"h1", "h2"}:
            continue
        if not text:
            continue
        if text.startswith("情報提供・誤った点に気付いた"):
            break
        if text.startswith("タグ："):
            break
        if text.startswith("最終更新："):
            last_updated_text = text.removeprefix("最終更新：").strip()
            continue
        section_title = _extract_wiki_section_title(child, text)
        if section_title is not None:
            current_section = section_title
            section_chunks.setdefault(current_section, [])
            continue
        table_section_title = _extract_wiki_table_section_title(child, text)
        if table_section_title is not None:
            current_section = table_section_title
            section_chunks.setdefault(current_section, []).append(text)
            continue

        if current_section is None:
            preamble_parts.append(text)
            continue

        section_chunks.setdefault(current_section, []).append(text)

    sections = {
        title: _merge_text_chunks(chunks)
        for title, chunks in section_chunks.items()
        if _merge_text_chunks(chunks)
    }
    sections = _apply_wiki_detail_section_fallbacks(wiki_body, sections)
    profile_text = _merge_text_chunks(preamble_parts)

    body_parts = [profile_text] if profile_text else []
    for title, content in sections.items():
        body_parts.append(f"{title}\n{content}")

    body_text = _merge_text_chunks(body_parts)
    issue_types = _build_wiki_detail_parse_issue_types(
        page_title=page_title,
        profile_text=profile_text,
        sections=sections,
        body_text=body_text,
    )
    parse_status = _classify_wiki_detail_parse_status(issue_types)

    return WikiDetailRecord(
        wiki_url=wiki_url,
        page_title=page_title,
        profile_text=profile_text,
        strat_detail_text=sections.get("計略内容", ""),
        history_text=sections.get("調整履歴", ""),
        impression_text=sections.get("所感", ""),
        description_text=sections.get("解説", ""),
        lines_text=sections.get("台詞", ""),
        gift_text=sections.get("贈り物の特殊演出", ""),
        last_updated_text=last_updated_text,
        sections=sections,
        body_text=body_text,
        parse_status=parse_status,
        parse_issue_types=issue_types,
        parser_version=WIKI_DETAIL_PARSER_VERSION,
    )


def _find_wiki_index_table(soup: BeautifulSoup) -> Tag:
    for table in soup.find_all("table"):
        first_row = table.find("tr")
        if first_row is None:
            continue
        headers = [
            _normalize_inline_text(cell.get_text(" ", strip=True))
            for cell in first_row.find_all(["td", "th"])
        ]
        if "No." in headers and "武将名" in headers:
            return table
    raise ValueError("没有在 wiki 全卡页里找到卡牌索引表。")


def _iter_tag_children(node: Tag) -> Iterable[Tag]:
    for child in node.children:
        if isinstance(child, Tag):
            yield child


def _extract_node_text(node: Tag) -> str:
    if node.name.lower() == "table":
        return _merge_text_chunks(
            [
                _normalize_block_text(cell.get_text("\n", strip=True))
                for cell in node.find_all(["td", "th"])
                if cell.get_text(" ", strip=True)
            ]
        )
    return _normalize_block_text(node.get_text("\n", strip=True))


def _extract_wiki_page_title(soup: BeautifulSoup, wiki_body: Tag) -> str:
    title_node = wiki_body.find(["h1", "h2"])
    if title_node is not None:
        return _normalize_inline_text(title_node.get_text(" ", strip=True))

    html_title = soup.find("title")
    if html_title is None:
        return ""
    return _normalize_inline_text(html_title.get_text(" ", strip=True))


def _extract_wiki_section_title(node: Tag, text: str) -> str | None:
    tag_name = node.name.lower()
    if tag_name == "blockquote":
        return _canonicalize_wiki_section_title(text)
    if tag_name in {"h3", "h4"}:
        canonical = _canonicalize_wiki_section_title(text)
        if canonical != text:
            return canonical
    return None


def _extract_wiki_table_section_title(node: Tag, text: str) -> str | None:
    if node.name.lower() != "table":
        return None
    if "修正Ver." in text and "変更点" in text:
        return "調整履歴"
    if "台詞" in text:
        return "台詞"
    if "対象武将" in text:
        return "贈り物の特殊演出"
    return None


def _canonicalize_wiki_section_title(title: str) -> str:
    return WIKI_SECTION_ALIAS_TO_CANONICAL.get(title, title)


def _apply_wiki_detail_section_fallbacks(
    wiki_body: Tag,
    sections: dict[str, str],
) -> dict[str, str]:
    merged = dict(sections)

    _set_wiki_section_if_missing(
        merged,
        "調整履歴",
        _find_wiki_table_text_by_keywords(wiki_body, ("修正Ver.", "変更点")),
    )
    _set_wiki_section_if_missing(
        merged,
        "台詞",
        _find_wiki_table_text_by_keywords(wiki_body, ("台詞",)),
    )
    _set_wiki_section_if_missing(
        merged,
        "贈り物の特殊演出",
        _find_wiki_table_text_by_keywords(wiki_body, ("対象武将",)),
    )
    return merged


def _set_wiki_section_if_missing(
    sections: dict[str, str],
    title: str,
    content: str,
) -> None:
    if title in sections:
        return
    if not content:
        return
    sections[title] = content


def _find_wiki_table_text_by_keywords(
    wiki_body: Tag,
    keywords: tuple[str, ...],
) -> str:
    for table in wiki_body.find_all("table"):
        text = _extract_node_text(table)
        if all(keyword in text for keyword in keywords):
            return text
    return ""


def _build_wiki_detail_parse_issue_types(
    *,
    page_title: str,
    profile_text: str,
    sections: dict[str, str],
    body_text: str,
) -> tuple[str, ...]:
    issue_types: list[str] = []
    if not page_title:
        issue_types.append("missing_page_title")
    if not body_text:
        issue_types.append("missing_body_text")
    if not profile_text:
        issue_types.append("missing_profile_text")
    if not sections:
        issue_types.append("missing_sections")
    return tuple(issue_types)


def _classify_wiki_detail_parse_status(issue_types: tuple[str, ...]) -> str:
    if not issue_types:
        return "complete"
    severe_issue_types = {"missing_page_title", "missing_body_text"}
    if any(issue in severe_issue_types for issue in issue_types):
        return "failed"
    return "partial"


def _normalize_inline_text(text: str) -> str:
    return " ".join(part for part in text.replace("\xa0", " ").split())


def _normalize_wiki_card_code(raw_card_code: str, faction: str) -> str:
    # wiki 索引页里普通阵营卡的首字符常常会被专用字体替换成别的 Unicode 字形，
    # 但同一行的“势力”列仍然是稳定的真实值，所以这里优先用势力列回填标准卡号。
    if re.fullmatch(r"[A-Z]{2}\d{3}", raw_card_code):
        return raw_card_code
    if re.fullmatch(r".\d{3}", raw_card_code) and faction:
        return f"{faction}{raw_card_code[-3:]}"
    return raw_card_code


def _normalize_block_text(text: str) -> str:
    lines = [
        _normalize_inline_text(line)
        for line in text.splitlines()
    ]
    return "\n".join(line for line in lines if line)


def _merge_text_chunks(chunks: Iterable[str]) -> str:
    merged = "\n\n".join(chunk for chunk in chunks if chunk)
    return merged.strip()
