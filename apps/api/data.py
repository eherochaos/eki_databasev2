from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass, is_dataclass, replace
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Optional, TypeVar
from uuid import uuid4

import json
import json5
import sqlite3

from apps.api.official_models import (
    build_official_detail_url,
    build_official_image_urls,
    build_official_lookup_tables,
    decode_official_general_row,
    parse_official_general_rows,
)
from apps.crawler.downloader import save_text_snapshot
from apps.crawler.official import fetch_official_base_payload


DATA_DIR = Path(__file__).resolve().parents[2] / "data"
RAW_DIR = DATA_DIR / "raw"
DB_DIR = DATA_DIR / "db"
DEFAULT_DATABASE_PATH = DB_DIR / "cards.sqlite3"
LEGACY_CARD_DOWNLOAD_ALL_INFO_PATH = DATA_DIR / "card_download_all_info.json"
LEGACY_CARD_DOWNLOAD_INFOS_PATH = DATA_DIR / "card_download_infos.json"
LEGACY_CARD_DOWNLOAD_STATE_PATH = DATA_DIR / "card_download_state.json"
VARIANT_CARD_TYPES = {"EX", "PL"}
VARIANT_BASE_CARD_TYPE_PRIORITY = {
    "通常": 0,
    "スターター": 1,
}
SQLITE_BUSY_TIMEOUT_MS = 5_000
STALE_SYNC_RUN_TIMEOUT = timedelta(hours=6)
ORPHAN_SNAPSHOT_GRACE_PERIOD = timedelta(minutes=10)
FAILED_CARD_CODES_SAMPLE_LIMIT = 20
SYNC_WORK_SAVEPOINT = "sync_work"
STRAT_EFFECT_TABLE_HEADERS = (
    "カテゴリ",
    "士気",
    "武力",
    "知力",
    "速度",
    "兵力",
    "効果時間",
    "基礎効果時間",
    "備考",
)
WEB_FACTION_ORDER = ("蒼", "玄", "碧", "緋", "紫", "琥", "黄")
WEB_UNIT_TYPE_ORDER = ("騎兵", "槍兵", "弓兵", "剣豪", "鉄砲隊")
NumberT = TypeVar("NumberT", int, float)


@lru_cache(maxsize=1)
def _get_wiki_runtime() -> dict[str, Any]:
    """
    懒加载 wiki 抓取能力，避免只读目录 API 在启动时强依赖
    `beautifulsoup4` / `playwright` 这类抓取运行时。
    """
    from apps.crawler.wiki import (
        WIKI_DETAIL_PARSER_VERSION,
        WIKI_INDEX_URL,
        WikiFetchSession,
        fetch_wiki_page_html,
        parse_wiki_detail_html,
        parse_wiki_index_html,
    )

    return {
        "WIKI_DETAIL_PARSER_VERSION": WIKI_DETAIL_PARSER_VERSION,
        "WIKI_INDEX_URL": WIKI_INDEX_URL,
        "WikiFetchSession": WikiFetchSession,
        "fetch_wiki_page_html": fetch_wiki_page_html,
        "parse_wiki_detail_html": parse_wiki_detail_html,
        "parse_wiki_index_html": parse_wiki_index_html,
    }


def _wiki_index_url() -> str:
    return _get_wiki_runtime()["WIKI_INDEX_URL"]


def _wiki_detail_parser_version() -> str:
    return _get_wiki_runtime()["WIKI_DETAIL_PARSER_VERSION"]


def _create_wiki_fetch_session() -> Any:
    return _get_wiki_runtime()["WikiFetchSession"]()


def fetch_wiki_page_html(*args: Any, **kwargs: Any) -> str:
    return _get_wiki_runtime()["fetch_wiki_page_html"](*args, **kwargs)


def parse_wiki_detail_html(*args: Any, **kwargs: Any) -> Any:
    return _get_wiki_runtime()["parse_wiki_detail_html"](*args, **kwargs)


def parse_wiki_index_html(*args: Any, **kwargs: Any) -> Any:
    return _get_wiki_runtime()["parse_wiki_index_html"](*args, **kwargs)


@dataclass(frozen=True)
class SyncResult:
    run_id: str
    source: str
    scope: str
    mode: str
    status: str
    snapshot_changed: bool
    processed_count: int
    inserted_count: int
    updated_count: int
    deleted_count: int
    skipped_count: int
    summary: str
    error_count: int = 0
    retry_count: int = 0
    failed_card_codes_sample: tuple[str, ...] = ()
    orphan_cleanup_count: int = 0


@dataclass(frozen=True)
class WikiDetailBatchResult:
    mode: str
    batch_size: int
    batch_count: int
    targeted_count: int
    processed_count: int
    inserted_count: int
    updated_count: int
    skipped_count: int
    pending_after_count: int
    run_ids: tuple[str, ...]


@dataclass(frozen=True)
class WikiDetailGapItem:
    card_code: str
    wiki_url: str
    issue_types: tuple[str, ...]
    page_title: str | None
    updated_at: str


@dataclass(frozen=True)
class WikiDetailGapReport:
    total_indexed_count: int
    completed_count: int
    pending_count: int
    missing_detail_count: int
    incomplete_detail_count: int
    missing_profile_count: int
    missing_sections_count: int
    items: tuple[WikiDetailGapItem, ...]


@dataclass(frozen=True)
class CardQuery:
    keyword: str | None = None
    faction: str | None = None
    period: str | None = None
    unit_type: str | None = None
    skill: str | None = None
    rarity: str | None = None
    card_type: str | None = None
    cost_min: float | None = None
    cost_max: float | None = None
    strat_category: str | None = None
    strat_keyword: str | None = None
    strat_time_label: str | None = None
    has_strat_detail: bool | None = None
    limit: int = 200


@dataclass(frozen=True)
class CardSummary:
    card_code: str
    name: str | None
    faction: str | None
    period: str | None
    rarity: str | None
    unit_type: str | None
    cost_label: str | None
    strat_name: str | None
    strat_mp: int | None
    strat_caption: str | None
    strat_categories: tuple[str, ...]
    strat_time_label: str | None
    wiki_url: str | None
    official_url: str | None
    updated_at: str


@dataclass(frozen=True)
class CardStratEffectRow:
    card_code: str
    row_index: int
    category: str | None
    mp_text: str | None
    strength_text: str | None
    intelligence_text: str | None
    speed_text: str | None
    hp_text: str | None
    duration_text: str | None
    base_duration_text: str | None
    notes_text: str | None
    raw_columns: dict[str, str]


@dataclass(frozen=True)
class CardRecord:
    card_code: str
    reuse_code: str | None
    gameplay_hash: str | None
    variant_base_card_code: str | None
    variant_kind: str | None
    official_url: str | None
    wiki_url: str | None
    name: str | None
    kana: str | None
    faction: str | None
    period: str | None
    appear: str | None
    card_type: str | None
    cost_label: str | None
    cost_value: float | None
    rarity: str | None
    unit_type: str | None
    strength: int | None
    intelligence: int | None
    personal_skill: str | None
    extra_skills: tuple[str, ...]
    strat_name: str | None
    strat_kana: str | None
    strat_mp: int | None
    strat_caption: str | None
    strat_categories: tuple[str, ...]
    strat_time_label: str | None
    strat_range_code: str | None
    strat_range_url: str | None
    strat_search_text: str | None
    illustrator: str | None
    cv: str | None
    appear_patterns: tuple[dict[str, Any], ...]
    image_keys: dict[str, str]
    image_urls: dict[str, str]
    page_title: str | None
    profile_text: str | None
    strat_detail_text: str | None
    history_text: str | None
    impression_text: str | None
    description_text: str | None
    lines_text: str | None
    gift_text: str | None
    wiki_sections: dict[str, str]
    strat_duration_text: str | None
    strat_range_text: str | None
    strat_notes_text: str | None
    strat_effect_rows: tuple[CardStratEffectRow, ...]
    strat_detail_parsed: dict[str, Any] | None
    canonical_hash: str
    updated_at: str


@dataclass(frozen=True)
class WebCardCatalogItem:
    card_code: str
    name: str | None
    faction: str | None
    period: str | None
    card_type: str | None
    rarity: str | None
    unit_type: str | None
    cost_value: float | None
    cost_label: str | None
    strength: int | None
    intelligence: int | None
    skill_tags: tuple[str, ...]
    strat_name: str | None
    strat_caption: str | None
    flavor_text: str
    image_url: str | None
    wiki_url: str | None
    official_url: str | None
    updated_at: str


@dataclass(frozen=True)
class WebCardCatalogFacets:
    factions: tuple[str, ...]
    unit_types: tuple[str, ...]
    cost_range: tuple[float, float]
    strength_range: tuple[int, int]
    intelligence_range: tuple[int, int]
    total: int


@dataclass(frozen=True)
class WebCardCatalogResponse:
    items: tuple[WebCardCatalogItem, ...]
    facets: WebCardCatalogFacets


@dataclass(frozen=True)
class Card_Download_Info:
    # 兼容旧接口：当前已经不再以 JSON 为事实来源，而是从统一 cards 表映射出来。
    id: str
    card_code: str
    reuse_code: Optional[str]
    wiki_url: Optional[str]
    official_url: Optional[str]
    faction: Optional[str]
    name: Optional[str]


class CardDatabase:
    def __init__(self, base_dir: Path | str = DATA_DIR) -> None:
        self.data_dir = Path(base_dir)
        self.raw_dir = self.data_dir / "raw"
        self.db_dir = self.data_dir / "db"
        self.db_path = self.db_dir / "cards.sqlite3"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self._initialize_database()

    def sync_official_base(self, mode: str = "incremental") -> SyncResult:
        self._validate_mode(mode)
        run_id = self._new_run_id("official", "base")
        started_at = _utcnow_text()
        fetch_stats: dict[str, int] = {}

        with self._connect() as connection:
            self._recover_stale_sync_runs(connection)
            self._insert_sync_run(
                connection,
                run_id=run_id,
                source="official",
                scope="base",
                mode=mode,
                started_at=started_at,
            )
            self._begin_sync_work(connection)

            try:
                body_text, base_data = fetch_official_base_payload(stats=fetch_stats)
                snapshot_path, body_hash = save_text_snapshot(
                    self.raw_dir,
                    source="official",
                    scope="base",
                    run_id=run_id,
                    content=body_text,
                    suffix=".json",
                )
                self._insert_raw_snapshot(
                    connection,
                    run_id=run_id,
                    source="official",
                    scope="base",
                    card_code=None,
                    url="https://eiketsu-taisen.net/datalist/api/base",
                    body_path=snapshot_path,
                    body_hash=body_hash,
                    semantic_hash=None,
                    content_type="application/json",
                )

                latest_snapshot = self._get_latest_snapshot(
                    connection,
                    source="official",
                    scope="base",
                    exclude_run_id=run_id,
                )
                snapshot_changed = (
                    latest_snapshot is None or latest_snapshot["body_hash"] != body_hash
                )
                official_card_count = connection.execute(
                    "SELECT COUNT(*) FROM official_cards"
                ).fetchone()[0]

                if (
                    mode == "incremental"
                    and not snapshot_changed
                    and official_card_count > 0
                ):
                    result = SyncResult(
                        run_id=run_id,
                        source="official",
                        scope="base",
                        mode=mode,
                        status="success",
                        snapshot_changed=False,
                        processed_count=0,
                        inserted_count=0,
                        updated_count=0,
                        deleted_count=0,
                        skipped_count=0,
                        retry_count=fetch_stats.get("retry_count", 0),
                        summary="官网 base 快照未变化，已跳过结构化更新。",
                    )
                    cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                    result = self._with_orphan_cleanup_count(
                        result,
                        orphan_cleanup_count=cleanup_count,
                    )
                    self._finish_sync_run(connection, result)
                    self._finish_sync_work(connection)
                    return result

                lookup = build_official_lookup_tables(base_data)
                raw_rows = parse_official_general_rows(base_data)
                existing_rows = self._fetch_table_by_card_code(connection, "official_cards")

                rows_to_upsert: list[dict[str, Any]] = []
                changes: list[dict[str, Any]] = []
                next_rows: dict[str, dict[str, Any]] = {}
                inserted_count = 0
                updated_count = 0
                skipped_count = 0

                for raw_row in raw_rows:
                    decoded_row = decode_official_general_row(raw_row, lookup)
                    card_row = self._build_official_card_row(
                        raw_row=raw_row,
                        decoded_row=decoded_row,
                        lookup=lookup,
                    )
                    next_rows[decoded_row.card_code] = card_row
                    previous_row = existing_rows.get(decoded_row.card_code)

                    if previous_row is None:
                        inserted_count += 1
                        rows_to_upsert.append(card_row)
                        changes.append(
                            self._build_change_row(
                                run_id=run_id,
                                source="official",
                                card_code=decoded_row.card_code,
                                change_type="inserted",
                                before_hash=None,
                                after_hash=card_row["content_hash"],
                                changed_fields=sorted(card_row),
                            )
                        )
                        continue

                    if previous_row["content_hash"] == card_row["content_hash"]:
                        skipped_count += 1
                        continue

                    updated_count += 1
                    rows_to_upsert.append(card_row)
                    changes.append(
                        self._build_change_row(
                            run_id=run_id,
                            source="official",
                            card_code=decoded_row.card_code,
                            change_type="updated",
                            before_hash=previous_row["content_hash"],
                            after_hash=card_row["content_hash"],
                            changed_fields=_diff_fields(previous_row, card_row),
                        )
                    )

                deleted_codes = sorted(set(existing_rows) - set(next_rows))
                for card_code in deleted_codes:
                    previous_row = existing_rows[card_code]
                    changes.append(
                        self._build_change_row(
                            run_id=run_id,
                            source="official",
                            card_code=card_code,
                            change_type="deleted",
                            before_hash=previous_row["content_hash"],
                            after_hash=None,
                            changed_fields=[],
                        )
                    )

                self._upsert_card_rows(connection, "official_cards", rows_to_upsert)
                self._delete_card_rows(connection, "official_cards", deleted_codes)
                self._insert_card_changes(connection, changes)
                affected_codes = {
                    row["card_code"]
                    for row in rows_to_upsert
                } | set(deleted_codes)
                self._rebuild_cards(connection, affected_codes=affected_codes)

                result = SyncResult(
                    run_id=run_id,
                    source="official",
                    scope="base",
                    mode=mode,
                    status="success",
                    snapshot_changed=snapshot_changed,
                    processed_count=len(next_rows),
                    inserted_count=inserted_count,
                    updated_count=updated_count,
                    deleted_count=len(deleted_codes),
                    skipped_count=skipped_count,
                    retry_count=fetch_stats.get("retry_count", 0),
                    summary=(
                        f"官网同步完成：新增 {inserted_count}，更新 {updated_count}，"
                        f"删除 {len(deleted_codes)}，跳过 {skipped_count}。"
                    ),
                )
                cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                result = self._with_orphan_cleanup_count(
                    result,
                    orphan_cleanup_count=cleanup_count,
                )
                self._finish_sync_run(connection, result)
                self._finish_sync_work(connection)
                return result
            except Exception as exc:
                self._rollback_sync_work(connection)
                cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                self._mark_sync_run_failed(
                    connection,
                    run_id=run_id,
                    error=exc,
                    retry_count=fetch_stats.get("retry_count", 0),
                    orphan_cleanup_count=cleanup_count,
                )
                connection.commit()
                raise

    def sync_wiki_index(self, mode: str = "incremental") -> SyncResult:
        self._validate_mode(mode)
        run_id = self._new_run_id("wiki", "index")
        started_at = _utcnow_text()
        retry_count = 0

        with self._connect() as connection:
            self._recover_stale_sync_runs(connection)
            self._insert_sync_run(
                connection,
                run_id=run_id,
                source="wiki",
                scope="index",
                mode=mode,
                started_at=started_at,
            )
            self._begin_sync_work(connection)

            try:
                with _create_wiki_fetch_session() as session:
                    html = fetch_wiki_page_html(
                        _wiki_index_url(),
                        session=session,
                    )
                    retry_count = session.retry_count
                snapshot_path, body_hash = save_text_snapshot(
                    self.raw_dir,
                    source="wiki",
                    scope="index",
                    run_id=run_id,
                    content=html,
                    suffix=".html",
                )
                snapshot_id = self._insert_raw_snapshot(
                    connection,
                    run_id=run_id,
                    source="wiki",
                    scope="index",
                    card_code=None,
                    url=_wiki_index_url(),
                    body_path=snapshot_path,
                    body_hash=body_hash,
                    semantic_hash=None,
                    content_type="text/html",
                )
                entries = parse_wiki_index_html(html)
                semantic_hash = _build_wiki_index_semantic_hash(entries)
                self._update_raw_snapshot_semantic_hash(
                    connection,
                    snapshot_id=snapshot_id,
                    semantic_hash=semantic_hash,
                )

                latest_snapshot = self._get_latest_snapshot(
                    connection,
                    source="wiki",
                    scope="index",
                    exclude_run_id=run_id,
                )
                snapshot_changed = (
                    latest_snapshot is None
                    or _snapshot_hash_for_compare(latest_snapshot) != semantic_hash
                )
                wiki_card_count = connection.execute(
                    "SELECT COUNT(*) FROM wiki_cards"
                ).fetchone()[0]

                if (
                    mode == "incremental"
                    and not snapshot_changed
                    and wiki_card_count > 0
                ):
                    result = SyncResult(
                        run_id=run_id,
                        source="wiki",
                        scope="index",
                        mode=mode,
                        status="success",
                        snapshot_changed=False,
                        processed_count=0,
                        inserted_count=0,
                        updated_count=0,
                        deleted_count=0,
                        skipped_count=0,
                        retry_count=retry_count,
                        summary="wiki 全卡索引未变化，已跳过映射更新。",
                    )
                    self._finish_sync_run(connection, result)
                    self._finish_sync_work(connection)
                    return result

                existing_rows = self._fetch_table_by_card_code(connection, "wiki_cards")

                rows_to_upsert: list[dict[str, Any]] = []
                changes: list[dict[str, Any]] = []
                next_codes = {entry.card_code for entry in entries}
                inserted_count = 0
                updated_count = 0
                skipped_count = 0

                for entry in entries:
                    previous_row = existing_rows.get(entry.card_code)
                    if previous_row is None:
                        inserted_count += 1
                        new_row = self._build_empty_wiki_card_row(
                            card_code=entry.card_code,
                            wiki_url=entry.wiki_url,
                        )
                        rows_to_upsert.append(new_row)
                        changes.append(
                            self._build_change_row(
                                run_id=run_id,
                                source="wiki",
                                card_code=entry.card_code,
                                change_type="inserted",
                                before_hash=None,
                                after_hash=_stable_hash({"wiki_url": entry.wiki_url}),
                                changed_fields=["wiki_url"],
                            )
                        )
                        continue

                    if previous_row["wiki_url"] == entry.wiki_url:
                        skipped_count += 1
                        continue

                    updated_count += 1
                    new_row = self._build_empty_wiki_card_row(
                        card_code=entry.card_code,
                        wiki_url=entry.wiki_url,
                    )
                    rows_to_upsert.append(new_row)
                    changes.append(
                        self._build_change_row(
                            run_id=run_id,
                            source="wiki",
                            card_code=entry.card_code,
                            change_type="updated",
                            before_hash=_stable_hash({"wiki_url": previous_row["wiki_url"]}),
                            after_hash=_stable_hash({"wiki_url": entry.wiki_url}),
                            changed_fields=_diff_fields(previous_row, new_row),
                        )
                    )

                deleted_codes = sorted(set(existing_rows) - next_codes)
                for card_code in deleted_codes:
                    previous_row = existing_rows[card_code]
                    changes.append(
                        self._build_change_row(
                            run_id=run_id,
                            source="wiki",
                            card_code=card_code,
                            change_type="deleted",
                            before_hash=_stable_hash({"wiki_url": previous_row["wiki_url"]}),
                            after_hash=None,
                            changed_fields=[],
                        )
                    )

                self._upsert_card_rows(connection, "wiki_cards", rows_to_upsert)
                self._delete_card_rows(connection, "wiki_cards", deleted_codes)
                self._insert_card_changes(connection, changes)
                affected_codes = {
                    row["card_code"]
                    for row in rows_to_upsert
                } | set(deleted_codes)
                self._rebuild_cards(connection, affected_codes=affected_codes)

                result = SyncResult(
                    run_id=run_id,
                    source="wiki",
                    scope="index",
                    mode=mode,
                    status="success",
                    snapshot_changed=snapshot_changed,
                    processed_count=len(entries),
                    inserted_count=inserted_count,
                    updated_count=updated_count,
                    deleted_count=len(deleted_codes),
                    skipped_count=skipped_count,
                    retry_count=retry_count,
                    summary=(
                        f"wiki 索引同步完成：新增 {inserted_count}，更新 {updated_count}，"
                        f"删除 {len(deleted_codes)}，跳过 {skipped_count}。"
                    ),
                )
                cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                result = self._with_orphan_cleanup_count(
                    result,
                    orphan_cleanup_count=cleanup_count,
                )
                self._finish_sync_run(connection, result)
                self._finish_sync_work(connection)
                return result
            except Exception as exc:
                self._rollback_sync_work(connection)
                cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                self._mark_sync_run_failed(
                    connection,
                    run_id=run_id,
                    error=exc,
                    retry_count=retry_count,
                    orphan_cleanup_count=cleanup_count,
                )
                connection.commit()
                raise

    def sync_wiki_details(
        self,
        card_codes: list[str] | None = None,
        mode: str = "incremental",
    ) -> SyncResult:
        self._validate_mode(mode)
        run_id = self._new_run_id("wiki", "detail")
        started_at = _utcnow_text()
        return self._sync_wiki_details_with_resilience(
            run_id=run_id,
            started_at=started_at,
            card_codes=card_codes,
            mode=mode,
        )

        with self._connect() as connection:
            self._insert_sync_run(
                connection,
                run_id=run_id,
                source="wiki",
                scope="detail",
                mode=mode,
                started_at=started_at,
            )
            self._begin_sync_work(connection)

            try:
                target_rows = self._fetch_wiki_detail_targets(connection, card_codes)
                rows_to_upsert: list[dict[str, Any]] = []
                changes: list[dict[str, Any]] = []
                inserted_count = 0
                updated_count = 0
                skipped_count = 0

                for previous_row in target_rows:
                    wiki_url = previous_row["wiki_url"]
                    card_code = previous_row["card_code"]
                    html = fetch_wiki_page_html(wiki_url)
                    snapshot_path, body_hash = save_text_snapshot(
                        self.raw_dir,
                        source="wiki",
                        scope="detail",
                        run_id=run_id,
                        content=html,
                        suffix=".html",
                        card_code=card_code,
                    )
                    snapshot_id = self._insert_raw_snapshot(
                        connection,
                        run_id=run_id,
                        source="wiki",
                        scope="detail",
                        card_code=card_code,
                        url=wiki_url,
                        body_path=snapshot_path,
                        body_hash=body_hash,
                        semantic_hash=None,
                        content_type="text/html",
                    )
                    detail = parse_wiki_detail_html(html, wiki_url=wiki_url)
                    semantic_hash = _build_wiki_detail_semantic_hash(detail)
                    self._update_raw_snapshot_semantic_hash(
                        connection,
                        snapshot_id=snapshot_id,
                        semantic_hash=semantic_hash,
                    )

                    if (
                        mode == "incremental"
                        and previous_row["semantic_hash"]
                        and previous_row["semantic_hash"] == semantic_hash
                        and previous_row["parser_version"] == detail.parser_version
                        and _is_wiki_detail_complete(previous_row)
                    ):
                        skipped_count += 1
                        continue

                    next_row = dict(previous_row)
                    next_row.update(
                        {
                            "wiki_url": detail.wiki_url,
                            "page_title": detail.page_title,
                            "profile_text": detail.profile_text,
                            "strat_detail_text": detail.strat_detail_text,
                            "history_text": detail.history_text,
                            "impression_text": detail.impression_text,
                            "description_text": detail.description_text,
                            "lines_text": detail.lines_text,
                            "gift_text": detail.gift_text,
                            "last_updated_text": detail.last_updated_text,
                            "sections_json": _json_dumps(detail.sections),
                            "body_text": detail.body_text,
                            "parse_status": detail.parse_status,
                            "parse_issue_types_json": _json_dumps(
                                detail.parse_issue_types
                            ),
                            "parser_version": detail.parser_version,
                            "content_hash": body_hash,
                            "semantic_hash": semantic_hash,
                            "updated_at": _utcnow_text(),
                        }
                    )

                    change_type = "updated"
                    if previous_row["content_hash"] is None:
                        change_type = "inserted"
                        inserted_count += 1
                    else:
                        updated_count += 1

                    rows_to_upsert.append(next_row)
                    changes.append(
                        self._build_change_row(
                            run_id=run_id,
                            source="wiki",
                            card_code=card_code,
                            change_type=change_type,
                            before_hash=_wiki_detail_change_hash(previous_row),
                            after_hash=semantic_hash,
                            changed_fields=_diff_fields(previous_row, next_row),
                        )
                    )

                self._upsert_card_rows(connection, "wiki_cards", rows_to_upsert)
                self._insert_card_changes(connection, changes)
                self._rebuild_cards(connection)

                result = SyncResult(
                    run_id=run_id,
                    source="wiki",
                    scope="detail",
                    mode=mode,
                    status="success",
                    snapshot_changed=True,
                    processed_count=len(target_rows),
                    inserted_count=inserted_count,
                    updated_count=updated_count,
                    deleted_count=0,
                    skipped_count=skipped_count,
                    summary=(
                        f"wiki 详情同步完成：新增 {inserted_count}，更新 {updated_count}，"
                        f"跳过 {skipped_count}。"
                    ),
                )
                self._finish_sync_run(connection, result)
                return result
            except Exception as exc:
                self._mark_sync_run_failed(connection, run_id=run_id, error=exc)
                connection.commit()
                raise

    def _sync_wiki_details_with_resilience(
        self,
        *,
        run_id: str,
        started_at: str,
        card_codes: list[str] | None,
        mode: str,
    ) -> SyncResult:
        with self._connect() as connection:
            self._recover_stale_sync_runs(connection)
            self._insert_sync_run(
                connection,
                run_id=run_id,
                source="wiki",
                scope="detail",
                mode=mode,
                started_at=started_at,
            )
            self._begin_sync_work(connection)

            error_count = 0
            retry_count = 0
            failed_card_codes: list[str] = []

            try:
                target_rows = self._fetch_wiki_detail_targets(connection, card_codes)
                rows_to_upsert: list[dict[str, Any]] = []
                changes: list[dict[str, Any]] = []
                affected_codes: set[str] = set()
                inserted_count = 0
                updated_count = 0
                skipped_count = 0

                with _create_wiki_fetch_session() as session:
                    for previous_row in target_rows:
                        outcome = self._process_single_wiki_detail_target(
                            connection,
                            run_id=run_id,
                            previous_row=previous_row,
                            mode=mode,
                            session=session,
                        )
                        retry_count = session.retry_count
                        error_count += outcome["error_count"]

                        failed_card_code = outcome["failed_card_code"]
                        if failed_card_code is not None:
                            failed_card_codes.append(failed_card_code)

                        row_to_upsert = outcome["row_to_upsert"]
                        if row_to_upsert is not None:
                            rows_to_upsert.append(row_to_upsert)

                        change = outcome["change"]
                        if change is not None:
                            changes.append(change)

                        change_type = outcome["change_type"]
                        if change_type == "inserted":
                            inserted_count += 1
                        elif change_type == "updated":
                            updated_count += 1
                        elif change_type == "skipped":
                            skipped_count += 1

                        affected_card_code = outcome["affected_card_code"]
                        if affected_card_code is not None:
                            affected_codes.add(affected_card_code)

                self._upsert_card_rows(connection, "wiki_cards", rows_to_upsert)
                self._insert_card_changes(connection, changes)
                self._rebuild_cards(connection, affected_codes=affected_codes)

                successful_count = inserted_count + updated_count + skipped_count
                status = "success"
                if error_count > 0:
                    status = "partial" if successful_count > 0 else "failed"

                result = SyncResult(
                    run_id=run_id,
                    source="wiki",
                    scope="detail",
                    mode=mode,
                    status=status,
                    snapshot_changed=bool(target_rows),
                    processed_count=len(target_rows),
                    inserted_count=inserted_count,
                    updated_count=updated_count,
                    deleted_count=0,
                    skipped_count=skipped_count,
                    summary=(
                        "wiki detail sync completed: "
                        f"inserted {inserted_count}, updated {updated_count}, "
                        f"skipped {skipped_count}, failed {error_count}."
                    ),
                    error_count=error_count,
                    retry_count=retry_count,
                    failed_card_codes_sample=self._sample_failed_card_codes(
                        failed_card_codes
                    ),
                )
                cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                result = self._with_orphan_cleanup_count(
                    result,
                    orphan_cleanup_count=cleanup_count,
                )
                self._finish_sync_run(connection, result)
                self._finish_sync_work(connection)
                return result
            except Exception as exc:
                self._rollback_sync_work(connection)
                cleanup_count = self._cleanup_orphan_snapshot_files(connection)
                self._mark_sync_run_failed(
                    connection,
                    run_id=run_id,
                    error=exc,
                    error_count=error_count + 1,
                    retry_count=retry_count,
                    failed_card_codes_sample=self._sample_failed_card_codes(
                        failed_card_codes
                    ),
                    orphan_cleanup_count=cleanup_count,
                )
                connection.commit()
                raise

    def _process_single_wiki_detail_target(
        self,
        connection: sqlite3.Connection,
        *,
        run_id: str,
        previous_row: dict[str, Any],
        mode: str,
        session: Any,
    ) -> dict[str, Any]:
        card_code = previous_row["card_code"]
        wiki_url = previous_row["wiki_url"]
        snapshot_saved = False

        try:
            html = fetch_wiki_page_html(wiki_url, session=session)
            snapshot_path, body_hash = save_text_snapshot(
                self.raw_dir,
                source="wiki",
                scope="detail",
                run_id=run_id,
                content=html,
                suffix=".html",
                card_code=card_code,
            )
            snapshot_id = self._insert_raw_snapshot(
                connection,
                run_id=run_id,
                source="wiki",
                scope="detail",
                card_code=card_code,
                url=wiki_url,
                body_path=snapshot_path,
                body_hash=body_hash,
                semantic_hash=None,
                content_type="text/html",
            )
            snapshot_saved = True
            detail = parse_wiki_detail_html(html, wiki_url=wiki_url)
            semantic_hash = _build_wiki_detail_semantic_hash(detail)
            self._update_raw_snapshot_semantic_hash(
                connection,
                snapshot_id=snapshot_id,
                semantic_hash=semantic_hash,
            )
        except Exception:
            failed_row = self._build_wiki_detail_failed_row(
                previous_row,
                issue_type="parse_failed" if snapshot_saved else "fetch_failed",
            )
            diff_fields = _diff_fields(previous_row, failed_row)
            change = None
            if diff_fields:
                change = self._build_change_row(
                    run_id=run_id,
                    source="wiki",
                    card_code=card_code,
                    change_type="updated",
                    before_hash=_wiki_detail_change_hash(previous_row),
                    after_hash=_wiki_detail_change_hash(failed_row),
                    changed_fields=diff_fields,
                )
            return {
                "error_count": 1,
                "failed_card_code": card_code,
                "row_to_upsert": failed_row,
                "change": change,
                "change_type": None,
                "affected_card_code": None,
            }

        if (
            mode == "incremental"
            and previous_row["semantic_hash"]
            and previous_row["semantic_hash"] == semantic_hash
            and previous_row["parser_version"] == detail.parser_version
            and _is_wiki_detail_complete(previous_row)
        ):
            return {
                "error_count": 0,
                "failed_card_code": None,
                "row_to_upsert": None,
                "change": None,
                "change_type": "skipped",
                "affected_card_code": None,
            }

        if _should_guard_wiki_detail_update(previous_row, detail):
            failed_row = self._build_wiki_detail_failed_row(
                previous_row,
                issue_type="guarded_bad_page",
                parser_version=detail.parser_version,
            )
            diff_fields = _diff_fields(previous_row, failed_row)
            change = None
            if diff_fields:
                change = self._build_change_row(
                    run_id=run_id,
                    source="wiki",
                    card_code=card_code,
                    change_type="updated",
                    before_hash=_wiki_detail_change_hash(previous_row),
                    after_hash=_wiki_detail_change_hash(failed_row),
                    changed_fields=diff_fields,
                )
            return {
                "error_count": 1,
                "failed_card_code": card_code,
                "row_to_upsert": failed_row,
                "change": change,
                "change_type": None,
                "affected_card_code": None,
            }

        next_row = self._build_wiki_detail_next_row(
            previous_row=previous_row,
            detail=detail,
            body_hash=body_hash,
            semantic_hash=semantic_hash,
        )
        diff_fields = _diff_fields(previous_row, next_row)
        if not diff_fields:
            return {
                "error_count": 0,
                "failed_card_code": None,
                "row_to_upsert": None,
                "change": None,
                "change_type": "skipped",
                "affected_card_code": None,
            }

        change_type = "updated"
        if previous_row["content_hash"] is None:
            change_type = "inserted"

        return {
            "error_count": 0,
            "failed_card_code": None,
            "row_to_upsert": next_row,
            "change": self._build_change_row(
                run_id=run_id,
                source="wiki",
                card_code=card_code,
                change_type=change_type,
                before_hash=_wiki_detail_change_hash(previous_row),
                after_hash=semantic_hash,
                changed_fields=diff_fields,
            ),
            "change_type": change_type,
            "affected_card_code": card_code,
        }

    def _build_wiki_detail_next_row(
        self,
        *,
        previous_row: Mapping[str, Any],
        detail: Any,
        body_hash: str,
        semantic_hash: str,
    ) -> dict[str, Any]:
        next_row = dict(previous_row)
        next_row.update(
            {
                "wiki_url": detail.wiki_url,
                "page_title": detail.page_title,
                "profile_text": detail.profile_text,
                "strat_detail_text": detail.strat_detail_text,
                "history_text": detail.history_text,
                "impression_text": detail.impression_text,
                "description_text": detail.description_text,
                "lines_text": detail.lines_text,
                "gift_text": detail.gift_text,
                "last_updated_text": detail.last_updated_text,
                "sections_json": _json_dumps(detail.sections),
                "body_text": detail.body_text,
                "parse_status": detail.parse_status,
                "parse_issue_types_json": _json_dumps(detail.parse_issue_types),
                "parser_version": detail.parser_version,
                "content_hash": body_hash,
                "semantic_hash": semantic_hash,
                "updated_at": _utcnow_text(),
            }
        )
        return next_row

    def _build_wiki_detail_failed_row(
        self,
        previous_row: Mapping[str, Any],
        *,
        issue_type: str,
        parser_version: str | None = None,
    ) -> dict[str, Any]:
        issue_types = list(_build_wiki_detail_issue_types(previous_row))
        if issue_type not in issue_types:
            issue_types.append(issue_type)

        next_row = dict(previous_row)
        next_row.update(
            {
                "parse_status": "failed",
                "parse_issue_types_json": _json_dumps(sorted(issue_types)),
                "parser_version": parser_version
                or previous_row.get("parser_version")
                or _wiki_detail_parser_version(),
                "updated_at": _utcnow_text(),
            }
        )
        return next_row

    def list_wiki_detail_pending_card_codes(
        self,
        *,
        limit: int | None = None,
    ) -> list[str]:
        with self._connect() as connection:
            self._recover_stale_sync_runs(connection)
            rows = self._fetch_wiki_detail_targets(connection, card_codes=None)

        pending_codes = [
            row["card_code"]
            for row in rows
            if _is_wiki_detail_pending(row)
        ]
        if limit is not None:
            return pending_codes[: max(0, limit)]
        return pending_codes

    def get_wiki_detail_gap_report(
        self,
        *,
        limit: int = 200,
    ) -> WikiDetailGapReport:
        with self._connect() as connection:
            self._recover_stale_sync_runs(connection)
            rows = self._fetch_wiki_detail_targets(connection, card_codes=None)

        items: list[WikiDetailGapItem] = []
        completed_count = 0
        pending_count = 0
        missing_detail_count = 0
        incomplete_detail_count = 0
        missing_profile_count = 0
        missing_sections_count = 0

        for row in rows:
            issue_types = _build_wiki_detail_issue_types(row)
            parse_status = _get_wiki_detail_parse_status(row)
            if parse_status == "complete":
                completed_count += 1
                continue

            if "missing_content_hash" in issue_types:
                missing_detail_count += 1
            if parse_status in {"partial", "failed"} and "missing_content_hash" not in issue_types:
                incomplete_detail_count += 1
            if "missing_profile_text" in issue_types:
                missing_profile_count += 1
            if "missing_sections" in issue_types:
                missing_sections_count += 1
            if parse_status in {"pending", "failed"}:
                pending_count += 1

            items.append(
                WikiDetailGapItem(
                    card_code=row["card_code"],
                    wiki_url=row["wiki_url"],
                    issue_types=issue_types,
                    page_title=row["page_title"],
                    updated_at=row["updated_at"],
                )
            )

        items.sort(
            key=lambda item: (
                0 if any(
                    issue in {"missing_content_hash", "missing_page_title", "missing_body_text"}
                    for issue in item.issue_types
                ) else 1,
                item.card_code,
            )
        )

        return WikiDetailGapReport(
            total_indexed_count=len(rows),
            completed_count=completed_count,
            pending_count=pending_count,
            missing_detail_count=missing_detail_count,
            incomplete_detail_count=incomplete_detail_count,
            missing_profile_count=missing_profile_count,
            missing_sections_count=missing_sections_count,
            items=tuple(items[: max(0, limit)]),
        )

    def sync_wiki_detail_batches(
        self,
        *,
        batch_size: int = 50,
        max_batches: int | None = None,
        mode: str = "incremental",
    ) -> WikiDetailBatchResult:
        self._validate_mode(mode)
        if batch_size <= 0:
            raise ValueError("batch_size 必须大于 0。")
        if max_batches is not None and max_batches <= 0:
            raise ValueError("max_batches 必须大于 0。")

        batch_count = 0
        targeted_count = 0
        processed_count = 0
        inserted_count = 0
        updated_count = 0
        skipped_count = 0
        run_ids: list[str] = []

        while True:
            if max_batches is not None and batch_count >= max_batches:
                break

            batch_codes = self.list_wiki_detail_pending_card_codes(limit=batch_size)
            if not batch_codes:
                break

            result = self.sync_wiki_details(card_codes=batch_codes, mode=mode)
            batch_count += 1
            targeted_count += len(batch_codes)
            processed_count += result.processed_count
            inserted_count += result.inserted_count
            updated_count += result.updated_count
            skipped_count += result.skipped_count
            run_ids.append(result.run_id)
            if (
                result.inserted_count == 0
                and result.updated_count == 0
                and result.skipped_count == 0
            ):
                break

        pending_after_count = len(self.list_wiki_detail_pending_card_codes())
        return WikiDetailBatchResult(
            mode=mode,
            batch_size=batch_size,
            batch_count=batch_count,
            targeted_count=targeted_count,
            processed_count=processed_count,
            inserted_count=inserted_count,
            updated_count=updated_count,
            skipped_count=skipped_count,
            pending_after_count=pending_after_count,
            run_ids=tuple(run_ids),
        )

    def get_card(self, card_code: str) -> CardRecord:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM cards WHERE card_code = ?",
                (card_code,),
            ).fetchone()
            detail_row = self._fetch_card_strat_detail_row(
                connection,
                card_code=card_code,
            )
            effect_rows = self._fetch_card_strat_effect_rows(
                connection,
                card_code=card_code,
            )
        if row is None:
            raise KeyError(f"未找到 card_code 为 {card_code} 的卡牌。")
        return self._row_to_card_record(
            row,
            detail_row=detail_row,
            effect_rows=effect_rows,
        )

    def search_cards(self, query: CardQuery) -> list[CardSummary]:
        clauses = []
        parameters: list[Any] = []

        if query.keyword:
            like_value = f"%{query.keyword}%"
            clauses.append("(card_code LIKE ? OR name LIKE ? OR kana LIKE ?)")
            parameters.extend([like_value, like_value, like_value])
        if query.faction:
            clauses.append("faction = ?")
            parameters.append(query.faction)
        if query.period:
            clauses.append("period = ?")
            parameters.append(query.period)
        if query.unit_type:
            clauses.append("unit_type = ?")
            parameters.append(query.unit_type)
        if query.skill:
            clauses.append("(personal_skill = ? OR extra_skills_json LIKE ?)")
            parameters.extend([query.skill, _json_array_like_pattern(query.skill)])
        if query.rarity:
            clauses.append("rarity = ?")
            parameters.append(query.rarity)
        if query.card_type:
            clauses.append("card_type = ?")
            parameters.append(query.card_type)
        if query.cost_min is not None:
            clauses.append("cost_value >= ?")
            parameters.append(query.cost_min)
        if query.cost_max is not None:
            clauses.append("cost_value <= ?")
            parameters.append(query.cost_max)
        if query.strat_category:
            clauses.append("strat_categories_json LIKE ?")
            parameters.append(_json_array_like_pattern(query.strat_category))
        if query.strat_keyword:
            like_value = f"%{query.strat_keyword}%"
            clauses.append(
                "(strat_name LIKE ? OR strat_caption LIKE ? OR strat_search_text LIKE ?)"
            )
            parameters.extend([like_value, like_value, like_value])
        if query.strat_time_label:
            clauses.append("strat_time_label = ?")
            parameters.append(query.strat_time_label)
        if query.has_strat_detail is True:
            clauses.append("strat_detail_text IS NOT NULL AND trim(strat_detail_text) != ''")
        if query.has_strat_detail is False:
            clauses.append("(strat_detail_text IS NULL OR trim(strat_detail_text) = '')")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit = max(1, query.limit)

        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    card_code,
                    name,
                    faction,
                    period,
                    rarity,
                    unit_type,
                    cost_label,
                    strat_name,
                    strat_mp,
                    strat_caption,
                    strat_categories_json,
                    strat_time_label,
                    wiki_url,
                    official_url,
                    updated_at
                FROM cards
                {where_sql}
                ORDER BY card_code
                LIMIT ?
                """,
                (*parameters, limit),
            ).fetchall()
        return [self._row_to_card_summary(row) for row in rows]

    def get_web_card_catalog(self) -> WebCardCatalogResponse:
        # 目录页首屏只需要最小卡片信息，这里直接从 cards 表读取，避免前端逐张请求详情。
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    card_code,
                    name,
                    faction,
                    period,
                    card_type,
                    rarity,
                    unit_type,
                    cost_value,
                    cost_label,
                    strength,
                    intelligence,
                    personal_skill,
                    extra_skills_json,
                    strat_name,
                    strat_caption,
                    impression_text,
                    image_urls_json,
                    wiki_url,
                    official_url,
                    updated_at
                FROM cards
                ORDER BY card_code
                """
            ).fetchall()

        items = tuple(self._row_to_web_card_catalog_item(row) for row in rows)
        return WebCardCatalogResponse(
            items=items,
            facets=self._build_web_card_catalog_facets(items),
        )

    def get_card_download_info(self, id: str) -> Card_Download_Info:
        card = self.get_card(id)
        return Card_Download_Info(
            id=card.card_code,
            card_code=card.card_code,
            reuse_code=card.reuse_code,
            wiki_url=card.wiki_url,
            official_url=card.official_url,
            faction=card.faction,
            name=card.name,
        )

    def _initialize_database(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS sync_runs (
                    run_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    summary_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS raw_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    card_code TEXT,
                    url TEXT NOT NULL,
                    body_path TEXT NOT NULL,
                    body_hash TEXT NOT NULL,
                    semantic_hash TEXT,
                    fetched_at TEXT NOT NULL,
                    content_type TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS official_cards (
                    card_code TEXT PRIMARY KEY,
                    reuse_code TEXT,
                    name TEXT NOT NULL,
                    kana TEXT,
                    faction TEXT,
                    period TEXT,
                    appear TEXT,
                    card_type TEXT,
                    cost_label TEXT,
                    cost_value REAL,
                    rarity TEXT,
                    unit_type TEXT,
                    strength INTEGER,
                    intelligence INTEGER,
                    personal_skill TEXT,
                    extra_skills_json TEXT NOT NULL,
                    strat_name TEXT,
                    strat_kana TEXT,
                    strat_mp INTEGER,
                    strat_caption TEXT,
                    strat_categories_json TEXT NOT NULL,
                    strat_time_label TEXT,
                    strat_range_code TEXT,
                    strat_range_url TEXT,
                    strat_search_text TEXT NOT NULL,
                    illustrator TEXT,
                    cv TEXT,
                    appear_patterns_json TEXT NOT NULL,
                    image_keys_json TEXT NOT NULL,
                    image_urls_json TEXT NOT NULL,
                    official_url TEXT,
                    content_hash TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wiki_cards (
                    card_code TEXT PRIMARY KEY,
                    wiki_url TEXT,
                    page_title TEXT,
                    profile_text TEXT,
                    strat_detail_text TEXT,
                    history_text TEXT,
                    impression_text TEXT,
                    description_text TEXT,
                    lines_text TEXT,
                    gift_text TEXT,
                    last_updated_text TEXT,
                    sections_json TEXT NOT NULL,
                    body_text TEXT,
                    parse_status TEXT NOT NULL,
                    parse_issue_types_json TEXT NOT NULL,
                    parser_version TEXT,
                    content_hash TEXT,
                    semantic_hash TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS cards (
                    card_code TEXT PRIMARY KEY,
                    reuse_code TEXT,
                    gameplay_hash TEXT,
                    variant_base_card_code TEXT,
                    variant_kind TEXT,
                    official_url TEXT,
                    wiki_url TEXT,
                    name TEXT,
                    kana TEXT,
                    faction TEXT,
                    period TEXT,
                    appear TEXT,
                    card_type TEXT,
                    cost_label TEXT,
                    cost_value REAL,
                    rarity TEXT,
                    unit_type TEXT,
                    strength INTEGER,
                    intelligence INTEGER,
                    personal_skill TEXT,
                    extra_skills_json TEXT NOT NULL,
                    strat_name TEXT,
                    strat_kana TEXT,
                    strat_mp INTEGER,
                    strat_caption TEXT,
                    strat_categories_json TEXT NOT NULL,
                    strat_time_label TEXT,
                    strat_range_code TEXT,
                    strat_range_url TEXT,
                    strat_search_text TEXT NOT NULL,
                    illustrator TEXT,
                    cv TEXT,
                    appear_patterns_json TEXT NOT NULL,
                    image_keys_json TEXT NOT NULL,
                    image_urls_json TEXT NOT NULL,
                    page_title TEXT,
                    profile_text TEXT,
                    strat_detail_text TEXT,
                    history_text TEXT,
                    impression_text TEXT,
                    description_text TEXT,
                    lines_text TEXT,
                    gift_text TEXT,
                    wiki_sections_json TEXT NOT NULL,
                    strat_detail_parsed_json TEXT NOT NULL,
                    canonical_hash TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS card_strat_details (
                    card_code TEXT PRIMARY KEY,
                    duration_text TEXT,
                    range_text TEXT,
                    notes_text TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS card_strat_effect_rows (
                    card_code TEXT NOT NULL,
                    row_index INTEGER NOT NULL,
                    category TEXT,
                    mp_text TEXT,
                    strength_text TEXT,
                    intelligence_text TEXT,
                    speed_text TEXT,
                    hp_text TEXT,
                    duration_text TEXT,
                    base_duration_text TEXT,
                    notes_text TEXT,
                    raw_columns_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (card_code, row_index)
                );

                CREATE TABLE IF NOT EXISTS card_changes (
                    change_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    card_code TEXT NOT NULL,
                    change_type TEXT NOT NULL,
                    before_hash TEXT,
                    after_hash TEXT,
                    changed_fields_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cards_name ON cards(name);
                CREATE INDEX IF NOT EXISTS idx_cards_kana ON cards(kana);
                CREATE INDEX IF NOT EXISTS idx_cards_filters
                    ON cards(faction, rarity, unit_type, cost_value);
                CREATE INDEX IF NOT EXISTS idx_card_strat_effect_rows_lookup
                    ON card_strat_effect_rows(card_code, row_index);
                CREATE INDEX IF NOT EXISTS idx_raw_snapshots_lookup
                    ON raw_snapshots(source, scope, card_code, fetched_at DESC);
                """
            )
            self._ensure_column(
                connection,
                table_name="raw_snapshots",
                column_name="semantic_hash",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="official_cards",
                column_name="reuse_code",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="official_cards",
                column_name="strat_categories_json",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="official_cards",
                column_name="strat_time_label",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="official_cards",
                column_name="strat_range_code",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="official_cards",
                column_name="strat_range_url",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="official_cards",
                column_name="strat_search_text",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="wiki_cards",
                column_name="parse_status",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="wiki_cards",
                column_name="parse_issue_types_json",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="wiki_cards",
                column_name="parser_version",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="wiki_cards",
                column_name="semantic_hash",
                column_definition="TEXT",
            )
            self._backfill_wiki_parse_metadata(connection)
            self._backfill_wiki_semantic_hashes(connection)
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="gameplay_hash",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="variant_base_card_code",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="variant_kind",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="strat_categories_json",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="strat_time_label",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="strat_range_code",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="strat_range_url",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="strat_search_text",
                column_definition="TEXT",
            )
            self._ensure_column(
                connection,
                table_name="cards",
                column_name="strat_detail_parsed_json",
                column_definition="TEXT",
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_cards_variant_lookup
                ON cards(reuse_code, gameplay_hash, card_type)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_cards_variant_base
                ON cards(variant_base_card_code)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_cards_strat_time
                ON cards(strat_time_label)
                """
            )

            needs_official_backfill = connection.execute(
                """
                SELECT 1
                FROM official_cards
                WHERE strat_categories_json IS NULL
                   OR strat_search_text IS NULL
                LIMIT 1
                """
            ).fetchone()
            if needs_official_backfill is not None:
                self._backfill_official_strat_fields(connection)

            needs_cards_rebuild = connection.execute(
                """
                SELECT 1
                FROM cards
                WHERE gameplay_hash IS NULL
                   OR strat_categories_json IS NULL
                   OR strat_search_text IS NULL
                   OR strat_detail_parsed_json IS NULL
                LIMIT 1
                """
            ).fetchone()
            if needs_cards_rebuild is not None:
                self._rebuild_cards(connection)
            elif self._needs_strat_child_tables_backfill(connection):
                self._rebuild_strat_child_tables_from_cards(connection)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(
            self.db_path,
            timeout=SQLITE_BUSY_TIMEOUT_MS / 1000,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        # 当前 SQLite 按单写者模型设计，WAL 和 busy_timeout 主要用于减轻短时锁竞争。
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _recover_stale_sync_runs(self, connection: sqlite3.Connection) -> int:
        threshold = _utcnow_datetime() - STALE_SYNC_RUN_TIMEOUT
        rows = connection.execute(
            """
            SELECT run_id
            FROM sync_runs
            WHERE status = 'running'
              AND started_at < ?
            """,
            (threshold.replace(microsecond=0).isoformat(),),
        ).fetchall()
        if not rows:
            return 0

        finished_at = _utcnow_text()
        summary_json = _json_dumps(
            {
                "error_type": "StaleSyncRun",
                "error_message": "Marked as timed_out after exceeding the stale run threshold.",
            }
        )
        connection.executemany(
            """
            UPDATE sync_runs
            SET finished_at = ?,
                status = 'timed_out',
                summary_json = ?
            WHERE run_id = ?
            """,
            [
                (finished_at, summary_json, row["run_id"])
                for row in rows
            ],
        )
        return len(rows)

    def _begin_sync_work(self, connection: sqlite3.Connection) -> None:
        connection.execute(f"SAVEPOINT {SYNC_WORK_SAVEPOINT}")

    def _finish_sync_work(self, connection: sqlite3.Connection) -> None:
        connection.execute(f"RELEASE SAVEPOINT {SYNC_WORK_SAVEPOINT}")

    def _rollback_sync_work(self, connection: sqlite3.Connection) -> None:
        # 保留 sync_runs 的 failed 记录，但撤回本次同步已经写入的业务数据。
        connection.execute(f"ROLLBACK TO SAVEPOINT {SYNC_WORK_SAVEPOINT}")
        connection.execute(f"RELEASE SAVEPOINT {SYNC_WORK_SAVEPOINT}")

    def _cleanup_orphan_snapshot_files(self, connection: sqlite3.Connection) -> int:
        known_paths = {
            row["body_path"]
            for row in connection.execute(
                """
                SELECT body_path
                FROM raw_snapshots
                """
            ).fetchall()
        }
        cutoff = _utcnow_datetime() - ORPHAN_SNAPSHOT_GRACE_PERIOD
        removed_count = 0

        for path in self.raw_dir.rglob("*"):
            if not path.is_file():
                continue

            relative_path = path.relative_to(self.raw_dir).as_posix()
            if relative_path in known_paths:
                continue

            modified_at = datetime.fromtimestamp(
                path.stat().st_mtime,
                tz=timezone.utc,
            )
            if modified_at >= cutoff:
                continue

            path.unlink(missing_ok=True)
            removed_count += 1

        return removed_count

    def _sample_failed_card_codes(
        self,
        card_codes: Iterable[str],
    ) -> tuple[str, ...]:
        sample: list[str] = []
        for card_code in card_codes:
            if card_code in sample:
                continue
            sample.append(card_code)
            if len(sample) >= FAILED_CARD_CODES_SAMPLE_LIMIT:
                break
        return tuple(sample)

    def _with_orphan_cleanup_count(
        self,
        result: SyncResult,
        *,
        orphan_cleanup_count: int,
    ) -> SyncResult:
        return replace(result, orphan_cleanup_count=orphan_cleanup_count)

    def _build_official_card_row(
        self,
        *,
        raw_row: Any,
        decoded_row: Any,
        lookup: Any,
    ) -> dict[str, Any]:
        row = {
            "card_code": decoded_row.card_code,
            "reuse_code": decoded_row.reuse_code,
            "name": decoded_row.name,
            "kana": decoded_row.kana,
            "faction": decoded_row.faction,
            "period": decoded_row.period,
            "appear": decoded_row.appear,
            "card_type": decoded_row.card_type,
            "cost_label": decoded_row.cost_label,
            "cost_value": _parse_cost_float(decoded_row.cost_label),
            "rarity": decoded_row.rarity,
            "unit_type": decoded_row.unit_type,
            "strength": decoded_row.strength,
            "intelligence": decoded_row.intelligence,
            "personal_skill": decoded_row.personal_skill or None,
            "extra_skills_json": _json_dumps(decoded_row.extra_skills),
            "strat_name": decoded_row.strat_name,
            "strat_kana": decoded_row.strat_kana,
            "strat_mp": decoded_row.strat_mp,
            "strat_caption": decoded_row.strat_caption,
            "strat_categories_json": _json_dumps(decoded_row.strat_categories),
            "strat_time_label": decoded_row.strat_time_label,
            "strat_range_code": decoded_row.strat_range_code,
            "strat_range_url": decoded_row.strat_range_url,
            "strat_search_text": _build_strat_search_text(
                decoded_row.strat_name,
                decoded_row.strat_caption,
            ),
            "illustrator": decoded_row.illustrator,
            "cv": decoded_row.cv,
            "appear_patterns_json": _json_dumps(decoded_row.appear_patterns),
            "image_keys_json": _json_dumps(decoded_row.image_keys),
            "image_urls_json": _json_dumps(build_official_image_urls(raw_row, lookup)),
            "official_url": build_official_detail_url(raw_row),
            "updated_at": _utcnow_text(),
        }
        row["content_hash"] = _stable_hash(row)
        return row

    def _ensure_column(
        self,
        connection: sqlite3.Connection,
        *,
        table_name: str,
        column_name: str,
        column_definition: str,
    ) -> None:
        existing_columns = {
            row["name"]
            for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        if column_name in existing_columns:
            return
        connection.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}"
        )

    def _backfill_official_strat_fields(self, connection: sqlite3.Connection) -> None:
        # 兼容已有数据库：优先复用最近一次官网 base 快照补齐新增的官方计略派生字段。
        latest_snapshot = self._get_latest_snapshot(
            connection,
            source="official",
            scope="base",
        )
        if latest_snapshot is None:
            return

        body_path = _nullable_text(latest_snapshot.get("body_path"))
        if body_path is None:
            return

        snapshot_path = self.raw_dir / body_path
        if not snapshot_path.exists():
            return

        base_data = json.loads(snapshot_path.read_text(encoding="utf-8"))
        lookup = build_official_lookup_tables(base_data)
        rows = [
            self._build_official_card_row(
                raw_row=raw_row,
                decoded_row=decode_official_general_row(raw_row, lookup),
                lookup=lookup,
            )
            for raw_row in parse_official_general_rows(base_data)
        ]
        self._upsert_card_rows(connection, "official_cards", rows)

    def _needs_strat_child_tables_backfill(
        self,
        connection: sqlite3.Connection,
    ) -> bool:
        missing_detail_row = connection.execute(
            """
            SELECT 1
            FROM cards
            WHERE trim(COALESCE(strat_detail_text, '')) != ''
              AND card_code NOT IN (
                  SELECT card_code
                  FROM card_strat_details
              )
            LIMIT 1
            """
        ).fetchone()
        if missing_detail_row is not None:
            return True

        missing_effect_rows = connection.execute(
            """
            SELECT 1
            FROM cards
            WHERE strat_detail_parsed_json LIKE '%"effect_rows": [{%'
              AND card_code NOT IN (
                  SELECT DISTINCT card_code
                  FROM card_strat_effect_rows
              )
            LIMIT 1
            """
        ).fetchone()
        return missing_effect_rows is not None

    def _rebuild_strat_child_tables_from_cards(
        self,
        connection: sqlite3.Connection,
    ) -> None:
        rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT *
                FROM cards
                ORDER BY card_code
                """
            ).fetchall()
        ]
        connection.execute("DELETE FROM card_strat_effect_rows")
        connection.execute("DELETE FROM card_strat_details")
        self._sync_strat_child_tables(
            connection,
            card_rows=rows,
            deleted_card_codes=[],
        )

    def _backfill_wiki_parse_metadata(self, connection: sqlite3.Connection) -> None:
        rows = [
            dict(row)
            for row in connection.execute("SELECT * FROM wiki_cards").fetchall()
        ]
        if not rows:
            return

        updates = []
        for row in rows:
            issue_types = _derive_wiki_detail_issue_types_from_columns(row)
            parse_status = _derive_wiki_detail_parse_status_from_columns(
                row,
                issue_types,
            )
            updates.append(
                (
                    parse_status,
                    _json_dumps(issue_types),
                    _wiki_detail_parser_version(),
                    row["card_code"],
                )
            )

        connection.executemany(
            """
            UPDATE wiki_cards
            SET parse_status = ?,
                parse_issue_types_json = ?,
                parser_version = ?
            WHERE card_code = ?
            """,
            updates,
        )

    def _backfill_wiki_semantic_hashes(self, connection: sqlite3.Connection) -> None:
        rows = [
            dict(row)
            for row in connection.execute(
                """
                SELECT *
                FROM wiki_cards
                WHERE semantic_hash IS NULL
                  AND content_hash IS NOT NULL
                """
            ).fetchall()
        ]
        if not rows:
            return

        updates = []
        for row in rows:
            semantic_hash = _build_wiki_detail_semantic_hash_from_row(row)
            # 语义 hash 基于已解析出的结构化字段回填，避免旧数据继续被原始 HTML 噪声影响。
            semantic_hash = _build_wiki_detail_semantic_hash_from_row(row)
            if semantic_hash is None:
                continue
            updates.append((semantic_hash, row["card_code"]))

        if not updates:
            return

        connection.executemany(
            """
            UPDATE wiki_cards
            SET semantic_hash = ?
            WHERE card_code = ?
            """,
            updates,
        )

    def _build_empty_wiki_card_row(
        self,
        *,
        card_code: str,
        wiki_url: str,
    ) -> dict[str, Any]:
        return {
            "card_code": card_code,
            "wiki_url": wiki_url,
            "page_title": None,
            "profile_text": None,
            "strat_detail_text": None,
            "history_text": None,
            "impression_text": None,
            "description_text": None,
            "lines_text": None,
            "gift_text": None,
            "last_updated_text": None,
            "sections_json": _json_dumps({}),
            "body_text": None,
            "parse_status": "pending",
            "parse_issue_types_json": _json_dumps(
                ["missing_content_hash", "missing_page_title", "missing_body_text"]
            ),
            "parser_version": _wiki_detail_parser_version(),
            "content_hash": None,
            "semantic_hash": None,
            "updated_at": _utcnow_text(),
        }

    def _fetch_table_by_card_code(
        self,
        connection: sqlite3.Connection,
        table_name: str,
    ) -> dict[str, dict[str, Any]]:
        rows = connection.execute(f"SELECT * FROM {table_name}").fetchall()
        return {
            row["card_code"]: dict(row)
            for row in rows
        }

    def _fetch_card_strat_detail_row(
        self,
        connection: sqlite3.Connection,
        *,
        card_code: str,
    ) -> sqlite3.Row | None:
        return connection.execute(
            """
            SELECT *
            FROM card_strat_details
            WHERE card_code = ?
            """,
            (card_code,),
        ).fetchone()

    def _fetch_card_strat_effect_rows(
        self,
        connection: sqlite3.Connection,
        *,
        card_code: str,
    ) -> list[sqlite3.Row]:
        return connection.execute(
            """
            SELECT *
            FROM card_strat_effect_rows
            WHERE card_code = ?
            ORDER BY row_index
            """,
            (card_code,),
        ).fetchall()

    def _fetch_wiki_detail_targets(
        self,
        connection: sqlite3.Connection,
        card_codes: list[str] | None,
    ) -> list[dict[str, Any]]:
        if card_codes:
            placeholders = ",".join("?" for _ in card_codes)
            rows = connection.execute(
                f"""
                SELECT * FROM wiki_cards
                WHERE wiki_url IS NOT NULL
                  AND card_code IN ({placeholders})
                ORDER BY card_code
                """,
                tuple(card_codes),
            ).fetchall()
            return [dict(row) for row in rows]

        rows = connection.execute(
            """
            SELECT * FROM wiki_cards
            WHERE wiki_url IS NOT NULL
            ORDER BY card_code
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def _upsert_card_rows(
        self,
        connection: sqlite3.Connection,
        table_name: str,
        rows: Iterable[dict[str, Any]],
    ) -> None:
        rows = list(rows)
        if not rows:
            return

        columns = list(rows[0].keys())
        placeholders = ", ".join("?" for _ in columns)
        updates = ", ".join(
            f"{column} = excluded.{column}"
            for column in columns
            if column != "card_code"
        )
        sql = f"""
            INSERT INTO {table_name} ({", ".join(columns)})
            VALUES ({placeholders})
            ON CONFLICT(card_code) DO UPDATE SET
                {updates}
        """
        connection.executemany(
            sql,
            [
                tuple(row[column] for column in columns)
                for row in rows
            ],
        )

    def _upsert_card_strat_effect_rows(
        self,
        connection: sqlite3.Connection,
        rows: Iterable[dict[str, Any]],
    ) -> None:
        rows = list(rows)
        if not rows:
            return

        columns = list(rows[0].keys())
        placeholders = ", ".join("?" for _ in columns)
        updates = ", ".join(
            f"{column} = excluded.{column}"
            for column in columns
            if column not in {"card_code", "row_index"}
        )
        sql = f"""
            INSERT INTO card_strat_effect_rows ({", ".join(columns)})
            VALUES ({placeholders})
            ON CONFLICT(card_code, row_index) DO UPDATE SET
                {updates}
        """
        connection.executemany(
            sql,
            [
                tuple(row[column] for column in columns)
                for row in rows
            ],
        )

    def _delete_card_rows(
        self,
        connection: sqlite3.Connection,
        table_name: str,
        card_codes: Iterable[str],
    ) -> None:
        card_codes = list(card_codes)
        if not card_codes:
            return
        placeholders = ",".join("?" for _ in card_codes)
        connection.execute(
            f"DELETE FROM {table_name} WHERE card_code IN ({placeholders})",
            tuple(card_codes),
        )

    def _rebuild_cards(
        self,
        connection: sqlite3.Connection,
        *,
        affected_codes: Iterable[str] | None = None,
    ) -> None:
        official_rows = self._fetch_table_by_card_code(connection, "official_cards")
        wiki_rows = self._fetch_table_by_card_code(connection, "wiki_cards")
        existing_cards = self._fetch_table_by_card_code(connection, "cards")
        legacy_overrides = _load_legacy_overrides()

        merged_rows: list[dict[str, Any]] = []
        if affected_codes is None:
            active_codes = sorted(
                set(official_rows) | set(wiki_rows) | set(legacy_overrides)
            )
        else:
            active_codes = self._expand_rebuild_scope(
                affected_codes=affected_codes,
                official_rows=official_rows,
                wiki_rows=wiki_rows,
                existing_cards=existing_cards,
                legacy_overrides=legacy_overrides,
            )
            if not active_codes:
                return

        for card_code in active_codes:
            official_row = official_rows.get(card_code)
            wiki_row = wiki_rows.get(card_code)
            override = legacy_overrides.get(card_code, {})
            if official_row is None and wiki_row is None and not override:
                continue

            merged_row = self._build_merged_card_row(
                card_code=card_code,
                official_row=official_row,
                wiki_row=wiki_row,
                override=override,
            )
            merged_rows.append(merged_row)

        existing_scope = {
            card_code: existing_cards[card_code]
            for card_code in active_codes
            if card_code in existing_cards
        }
        self._apply_variant_relations(merged_rows)
        self._finalize_merged_rows(merged_rows, existing_scope)
        self._upsert_card_rows(connection, "cards", merged_rows)
        deleted_card_codes = sorted(
            set(existing_scope) - {row["card_code"] for row in merged_rows}
        )
        self._delete_card_rows(
            connection,
            "cards",
            deleted_card_codes,
        )
        self._sync_strat_child_tables(
            connection,
            card_rows=merged_rows,
            deleted_card_codes=deleted_card_codes,
        )

    def _sync_strat_child_tables(
        self,
        connection: sqlite3.Connection,
        *,
        card_rows: Iterable[dict[str, Any]],
        deleted_card_codes: Iterable[str],
    ) -> None:
        card_rows = list(card_rows)
        scope_card_codes = sorted(
            {
                *(row["card_code"] for row in card_rows),
                *[
                    card_code
                    for card_code in deleted_card_codes
                    if _nullable_text(card_code) is not None
                ],
            }
        )
        if not scope_card_codes:
            return

        # 先清空本次作用域，再按最新 cards 结果回灌子表，避免旧明细残留。
        self._delete_card_rows(connection, "card_strat_effect_rows", scope_card_codes)
        self._delete_card_rows(connection, "card_strat_details", scope_card_codes)

        detail_rows: list[dict[str, Any]] = []
        effect_rows: list[dict[str, Any]] = []
        for card_row in card_rows:
            detail_row, detail_effect_rows = _build_strat_child_rows(card_row)
            if detail_row is not None:
                detail_rows.append(detail_row)
            effect_rows.extend(detail_effect_rows)

        self._upsert_card_rows(connection, "card_strat_details", detail_rows)
        self._upsert_card_strat_effect_rows(connection, effect_rows)

    def _expand_rebuild_scope(
        self,
        *,
        affected_codes: Iterable[str],
        official_rows: Mapping[str, dict[str, Any]],
        wiki_rows: Mapping[str, dict[str, Any]],
        existing_cards: Mapping[str, dict[str, Any]],
        legacy_overrides: Mapping[str, dict[str, Any]],
    ) -> list[str]:
        scope_codes = {
            card_code
            for card_code in affected_codes
            if _nullable_text(card_code) is not None
        }
        if not scope_codes:
            return []

        all_codes = (
            set(official_rows)
            | set(wiki_rows)
            | set(existing_cards)
            | set(legacy_overrides)
        )
        target_reuse_codes = {
            self._resolve_rebuild_scope_reuse_code(
                card_code=card_code,
                official_rows=official_rows,
                existing_cards=existing_cards,
                legacy_overrides=legacy_overrides,
            )
            for card_code in scope_codes
        }
        target_reuse_codes.discard(None)

        if target_reuse_codes:
            for card_code in all_codes:
                reuse_code = self._resolve_rebuild_scope_reuse_code(
                    card_code=card_code,
                    official_rows=official_rows,
                    existing_cards=existing_cards,
                    legacy_overrides=legacy_overrides,
                )
                if reuse_code in target_reuse_codes:
                    scope_codes.add(card_code)

        scope_codes.update(
            row["card_code"]
            for row in existing_cards.values()
            if _nullable_text(row.get("variant_base_card_code")) in scope_codes
        )
        return sorted(scope_codes)

    def _resolve_rebuild_scope_reuse_code(
        self,
        *,
        card_code: str,
        official_rows: Mapping[str, dict[str, Any]],
        existing_cards: Mapping[str, dict[str, Any]],
        legacy_overrides: Mapping[str, dict[str, Any]],
    ) -> str | None:
        official_row = official_rows.get(card_code)
        existing_row = existing_cards.get(card_code)
        override = legacy_overrides.get(card_code, {})
        return _coalesce(
            override.get("reuse_code"),
            official_row["reuse_code"] if official_row else None,
            existing_row["reuse_code"] if existing_row else None,
        )

    def _build_merged_card_row(
        self,
        *,
        card_code: str,
        official_row: dict[str, Any] | None,
        wiki_row: dict[str, Any] | None,
        override: dict[str, Any],
    ) -> dict[str, Any]:
        row = {
            "card_code": card_code,
            "reuse_code": _coalesce(
                override.get("reuse_code"),
                official_row["reuse_code"] if official_row else None,
            ),
            "gameplay_hash": None,
            "variant_base_card_code": None,
            "variant_kind": None,
            "official_url": _coalesce(
                _nullable_text(official_row["official_url"]) if official_row else None,
                override.get("official_url"),
            ),
            "wiki_url": _coalesce(
                _nullable_text(wiki_row["wiki_url"]) if wiki_row else None,
                override.get("wiki_url"),
            ),
            "name": _coalesce(
                official_row["name"] if official_row else None,
                override.get("name"),
                _name_from_wiki_row(wiki_row),
            ),
            "kana": official_row["kana"] if official_row else None,
            "faction": _coalesce(
                official_row["faction"] if official_row else None,
                override.get("faction"),
            ),
            "period": official_row["period"] if official_row else None,
            "appear": official_row["appear"] if official_row else None,
            "card_type": official_row["card_type"] if official_row else None,
            "cost_label": official_row["cost_label"] if official_row else None,
            "cost_value": official_row["cost_value"] if official_row else None,
            "rarity": official_row["rarity"] if official_row else None,
            "unit_type": official_row["unit_type"] if official_row else None,
            "strength": official_row["strength"] if official_row else None,
            "intelligence": official_row["intelligence"] if official_row else None,
            "personal_skill": official_row["personal_skill"] if official_row else None,
            "extra_skills_json": (
                official_row["extra_skills_json"]
                if official_row
                else _json_dumps([])
            ),
            "strat_name": official_row["strat_name"] if official_row else None,
            "strat_kana": official_row["strat_kana"] if official_row else None,
            "strat_mp": official_row["strat_mp"] if official_row else None,
            "strat_caption": official_row["strat_caption"] if official_row else None,
            "strat_categories_json": (
                official_row["strat_categories_json"]
                if official_row
                else _json_dumps([])
            ),
            "strat_time_label": official_row["strat_time_label"] if official_row else None,
            "strat_range_code": official_row["strat_range_code"] if official_row else None,
            "strat_range_url": official_row["strat_range_url"] if official_row else None,
            "strat_search_text": _build_strat_search_text(
                official_row["strat_name"] if official_row else None,
                official_row["strat_caption"] if official_row else None,
                wiki_row["strat_detail_text"] if wiki_row else None,
            ),
            "illustrator": official_row["illustrator"] if official_row else None,
            "cv": official_row["cv"] if official_row else None,
            "appear_patterns_json": (
                official_row["appear_patterns_json"]
                if official_row
                else _json_dumps([])
            ),
            "image_keys_json": (
                official_row["image_keys_json"]
                if official_row
                else _json_dumps({})
            ),
            "image_urls_json": (
                official_row["image_urls_json"]
                if official_row
                else _json_dumps({})
            ),
            "page_title": wiki_row["page_title"] if wiki_row else None,
            "profile_text": wiki_row["profile_text"] if wiki_row else None,
            "strat_detail_text": (
                wiki_row["strat_detail_text"] if wiki_row else None
            ),
            "history_text": wiki_row["history_text"] if wiki_row else None,
            "impression_text": wiki_row["impression_text"] if wiki_row else None,
            "description_text": wiki_row["description_text"] if wiki_row else None,
            "lines_text": wiki_row["lines_text"] if wiki_row else None,
            "gift_text": wiki_row["gift_text"] if wiki_row else None,
            "wiki_sections_json": (
                wiki_row["sections_json"] if wiki_row else _json_dumps({})
            ),
            "strat_detail_parsed_json": _json_dumps(
                _parse_strat_detail_parsed(
                    wiki_row["strat_detail_text"] if wiki_row else None
                )
            ),
        }
        return row

    def _apply_variant_relations(self, rows: list[dict[str, Any]]) -> None:
        # 先给每张卡生成稳定玩法指纹，再只让 EX / PL 去匹配同人物、同玩法的基卡。
        for row in rows:
            row["gameplay_hash"] = _build_gameplay_hash(row)
            row["variant_base_card_code"] = None
            row["variant_kind"] = None

        base_rows_by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        for row in rows:
            variant_key = _build_variant_match_key(row)
            if variant_key is None:
                continue
            if row["card_type"] not in VARIANT_BASE_CARD_TYPE_PRIORITY:
                continue
            base_rows_by_key.setdefault(variant_key, []).append(row)

        for row in rows:
            if row["card_type"] not in VARIANT_CARD_TYPES:
                continue

            variant_key = _build_variant_match_key(row)
            if variant_key is None:
                continue

            candidates = base_rows_by_key.get(variant_key, [])
            if not candidates:
                continue

            base_row = min(candidates, key=_variant_base_sort_key)
            if base_row["card_code"] == row["card_code"]:
                continue

            row["variant_base_card_code"] = base_row["card_code"]
            row["variant_kind"] = "reskin"

    def _finalize_merged_rows(
        self,
        rows: list[dict[str, Any]],
        existing_cards: Mapping[str, dict[str, Any]],
    ) -> None:
        for row in rows:
            existing_row = existing_cards.get(row["card_code"])
            canonical_hash = _stable_hash(row)
            if (
                existing_row is not None
                and existing_row["canonical_hash"] == canonical_hash
            ):
                row["canonical_hash"] = existing_row["canonical_hash"]
                row["updated_at"] = existing_row["updated_at"]
                continue

            row["canonical_hash"] = canonical_hash
            row["updated_at"] = _utcnow_text()

    def _row_to_card_summary(self, row: sqlite3.Row | dict[str, Any]) -> CardSummary:
        return CardSummary(
            card_code=row["card_code"],
            name=row["name"],
            faction=row["faction"],
            period=row["period"],
            rarity=row["rarity"],
            unit_type=row["unit_type"],
            cost_label=row["cost_label"],
            strat_name=row["strat_name"],
            strat_mp=row["strat_mp"],
            strat_caption=row["strat_caption"],
            strat_categories=tuple(_json_loads(row["strat_categories_json"], [])),
            strat_time_label=row["strat_time_label"],
            wiki_url=row["wiki_url"],
            official_url=row["official_url"],
            updated_at=row["updated_at"],
        )

    def _row_to_card_record(
        self,
        row: sqlite3.Row | dict[str, Any],
        *,
        detail_row: sqlite3.Row | Mapping[str, Any] | None = None,
        effect_rows: Iterable[sqlite3.Row | Mapping[str, Any]] = (),
    ) -> CardRecord:
        strat_effect_rows = tuple(
            _row_to_card_strat_effect_row(effect_row)
            for effect_row in effect_rows
        )
        strat_detail_parsed = _build_strat_detail_payload(
            detail_row=detail_row,
            effect_rows=strat_effect_rows,
            fallback_json=row["strat_detail_parsed_json"],
        )
        return CardRecord(
            card_code=row["card_code"],
            reuse_code=row["reuse_code"],
            gameplay_hash=row["gameplay_hash"],
            variant_base_card_code=row["variant_base_card_code"],
            variant_kind=row["variant_kind"],
            official_url=row["official_url"],
            wiki_url=row["wiki_url"],
            name=row["name"],
            kana=row["kana"],
            faction=row["faction"],
            period=row["period"],
            appear=row["appear"],
            card_type=row["card_type"],
            cost_label=row["cost_label"],
            cost_value=row["cost_value"],
            rarity=row["rarity"],
            unit_type=row["unit_type"],
            strength=row["strength"],
            intelligence=row["intelligence"],
            personal_skill=row["personal_skill"],
            extra_skills=tuple(_json_loads(row["extra_skills_json"], [])),
            strat_name=row["strat_name"],
            strat_kana=row["strat_kana"],
            strat_mp=row["strat_mp"],
            strat_caption=row["strat_caption"],
            strat_categories=tuple(_json_loads(row["strat_categories_json"], [])),
            strat_time_label=row["strat_time_label"],
            strat_range_code=row["strat_range_code"],
            strat_range_url=row["strat_range_url"],
            strat_search_text=row["strat_search_text"],
            illustrator=row["illustrator"],
            cv=row["cv"],
            appear_patterns=tuple(_json_loads(row["appear_patterns_json"], [])),
            image_keys=_json_loads(row["image_keys_json"], {}),
            image_urls=_json_loads(row["image_urls_json"], {}),
            page_title=row["page_title"],
            profile_text=row["profile_text"],
            strat_detail_text=row["strat_detail_text"],
            history_text=row["history_text"],
            impression_text=row["impression_text"],
            description_text=row["description_text"],
            lines_text=row["lines_text"],
            gift_text=row["gift_text"],
            wiki_sections=_json_loads(row["wiki_sections_json"], {}),
            strat_duration_text=(
                _nullable_text(detail_row["duration_text"])
                if detail_row is not None
                else _nullable_text(
                    strat_detail_parsed.get("duration_text")
                    if strat_detail_parsed
                    else None
                )
            ),
            strat_range_text=(
                _nullable_text(detail_row["range_text"])
                if detail_row is not None
                else _nullable_text(
                    strat_detail_parsed.get("range_text")
                    if strat_detail_parsed
                    else None
                )
            ),
            strat_notes_text=(
                _nullable_text(detail_row["notes_text"])
                if detail_row is not None
                else _nullable_text(
                    strat_detail_parsed.get("notes_text")
                    if strat_detail_parsed
                    else None
                )
            ),
            strat_effect_rows=strat_effect_rows,
            strat_detail_parsed=strat_detail_parsed,
            canonical_hash=row["canonical_hash"],
            updated_at=row["updated_at"],
        )

    def _row_to_web_card_catalog_item(
        self,
        row: sqlite3.Row | dict[str, Any],
    ) -> WebCardCatalogItem:
        skill_tags = _merge_web_skill_tags(
            row["personal_skill"],
            _json_loads(row["extra_skills_json"], []),
        )
        image_urls = _json_loads(row["image_urls_json"], {})
        return WebCardCatalogItem(
            card_code=row["card_code"],
            name=row["name"],
            faction=row["faction"],
            period=row["period"],
            card_type=row["card_type"],
            rarity=row["rarity"],
            unit_type=row["unit_type"],
            cost_value=row["cost_value"],
            cost_label=row["cost_label"],
            strength=row["strength"],
            intelligence=row["intelligence"],
            skill_tags=skill_tags,
            strat_name=row["strat_name"],
            strat_caption=row["strat_caption"],
            flavor_text=_build_web_flavor_text(
                impression_text=row["impression_text"],
                strat_caption=row["strat_caption"],
            ),
            image_url=_pick_web_catalog_image_url(image_urls),
            wiki_url=row["wiki_url"],
            official_url=row["official_url"],
            updated_at=row["updated_at"],
        )

    def _build_web_card_catalog_facets(
        self,
        items: tuple[WebCardCatalogItem, ...],
    ) -> WebCardCatalogFacets:
        factions = tuple(
            _sort_by_known_order(
                (item.faction for item in items if item.faction),
                WEB_FACTION_ORDER,
            )
        )
        unit_types = tuple(
            _sort_by_known_order(
                (item.unit_type for item in items if item.unit_type),
                WEB_UNIT_TYPE_ORDER,
            )
        )
        cost_values = [item.cost_value for item in items if item.cost_value is not None]
        strength_values = [item.strength for item in items if item.strength is not None]
        intelligence_values = [
            item.intelligence for item in items if item.intelligence is not None
        ]

        return WebCardCatalogFacets(
            factions=factions,
            unit_types=unit_types,
            cost_range=_numeric_range(cost_values, default=(0.0, 0.0)),
            strength_range=_numeric_range(strength_values, default=(0, 0)),
            intelligence_range=_numeric_range(intelligence_values, default=(0, 0)),
            total=len(items),
        )

    def _insert_sync_run(
        self,
        connection: sqlite3.Connection,
        *,
        run_id: str,
        source: str,
        scope: str,
        mode: str,
        started_at: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO sync_runs (
                run_id,
                source,
                scope,
                mode,
                started_at,
                finished_at,
                status,
                summary_json
            )
            VALUES (?, ?, ?, ?, ?, NULL, ?, ?)
            """,
            (
                run_id,
                source,
                scope,
                mode,
                started_at,
                "running",
                _json_dumps({}),
            ),
        )

    def _finish_sync_run(
        self,
        connection: sqlite3.Connection,
        result: SyncResult,
    ) -> None:
        if result.orphan_cleanup_count == 0:
            result = replace(
                result,
                orphan_cleanup_count=self._cleanup_orphan_snapshot_files(connection),
            )
        summary = {
            "snapshot_changed": result.snapshot_changed,
            "processed_count": result.processed_count,
            "inserted_count": result.inserted_count,
            "updated_count": result.updated_count,
            "deleted_count": result.deleted_count,
            "skipped_count": result.skipped_count,
            "error_count": result.error_count,
            "retry_count": result.retry_count,
            "failed_card_codes_sample": list(result.failed_card_codes_sample),
            "orphan_cleanup_count": result.orphan_cleanup_count,
            "summary": result.summary,
        }
        connection.execute(
            """
            UPDATE sync_runs
            SET finished_at = ?,
                status = ?,
                summary_json = ?
            WHERE run_id = ?
            """,
            (
                _utcnow_text(),
                result.status,
                _json_dumps(summary),
                result.run_id,
            ),
        )

    def _mark_sync_run_failed(
        self,
        connection: sqlite3.Connection,
        *,
        run_id: str,
        error: Exception,
        error_count: int = 1,
        retry_count: int = 0,
        failed_card_codes_sample: tuple[str, ...] = (),
        orphan_cleanup_count: int = 0,
    ) -> None:
        connection.execute(
            """
            UPDATE sync_runs
            SET finished_at = ?,
                status = ?,
                summary_json = ?
            WHERE run_id = ?
            """,
            (
                _utcnow_text(),
                "failed",
                _json_dumps(
                    {
                        "error_type": type(error).__name__,
                        "error_message": str(error),
                        "error_count": error_count,
                        "retry_count": retry_count,
                        "failed_card_codes_sample": list(failed_card_codes_sample),
                        "orphan_cleanup_count": orphan_cleanup_count,
                    }
                ),
                run_id,
            ),
        )

    def _insert_raw_snapshot(
        self,
        connection: sqlite3.Connection,
        *,
        run_id: str,
        source: str,
        scope: str,
        card_code: str | None,
        url: str,
        body_path: str,
        body_hash: str,
        semantic_hash: str | None,
        content_type: str,
    ) -> str:
        snapshot_id = str(uuid4())
        connection.execute(
            """
            INSERT INTO raw_snapshots (
                snapshot_id,
                run_id,
                source,
                scope,
                card_code,
                url,
                body_path,
                body_hash,
                semantic_hash,
                fetched_at,
                content_type
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                run_id,
                source,
                scope,
                card_code,
                url,
                body_path,
                body_hash,
                semantic_hash,
                _utcnow_text(),
                content_type,
            ),
        )
        return snapshot_id

    def _update_raw_snapshot_semantic_hash(
        self,
        connection: sqlite3.Connection,
        *,
        snapshot_id: str,
        semantic_hash: str,
    ) -> None:
        connection.execute(
            """
            UPDATE raw_snapshots
            SET semantic_hash = ?
            WHERE snapshot_id = ?
            """,
            (semantic_hash, snapshot_id),
        )

    def _get_latest_snapshot(
        self,
        connection: sqlite3.Connection,
        *,
        source: str,
        scope: str,
        exclude_run_id: str | None = None,
        card_code: str | None = None,
    ) -> dict[str, Any] | None:
        clauses = ["source = ?", "scope = ?"]
        parameters: list[Any] = [source, scope]

        if exclude_run_id is not None:
            clauses.append("run_id != ?")
            parameters.append(exclude_run_id)
        if card_code is None:
            clauses.append("card_code IS NULL")
        else:
            clauses.append("card_code = ?")
            parameters.append(card_code)

        row = connection.execute(
            f"""
            SELECT *
            FROM raw_snapshots
            WHERE {' AND '.join(clauses)}
            ORDER BY fetched_at DESC
            LIMIT 1
            """,
            tuple(parameters),
        ).fetchone()
        return dict(row) if row is not None else None

    def _insert_card_changes(
        self,
        connection: sqlite3.Connection,
        rows: Iterable[dict[str, Any]],
    ) -> None:
        rows = list(rows)
        if not rows:
            return

        columns = list(rows[0].keys())
        placeholders = ", ".join("?" for _ in columns)
        connection.executemany(
            f"""
            INSERT INTO card_changes ({", ".join(columns)})
            VALUES ({placeholders})
            """,
            [
                tuple(row[column] for column in columns)
                for row in rows
            ],
        )

    def _build_change_row(
        self,
        *,
        run_id: str,
        source: str,
        card_code: str,
        change_type: str,
        before_hash: str | None,
        after_hash: str | None,
        changed_fields: Iterable[str],
    ) -> dict[str, Any]:
        return {
            "change_id": str(uuid4()),
            "run_id": run_id,
            "source": source,
            "card_code": card_code,
            "change_type": change_type,
            "before_hash": before_hash,
            "after_hash": after_hash,
            "changed_fields_json": _json_dumps(sorted(set(changed_fields))),
            "created_at": _utcnow_text(),
        }

    def _new_run_id(self, source: str, scope: str) -> str:
        return f"{source}-{scope}-{uuid4().hex}"

    def _validate_mode(self, mode: str) -> None:
        if mode not in {"incremental", "full"}:
            raise ValueError(f"不支持的同步模式: {mode}")


def _utcnow_text() -> str:
    return _utcnow_datetime().replace(microsecond=0).isoformat()


def _utcnow_datetime() -> datetime:
    return datetime.now(timezone.utc)


def _json_dumps(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        default=_json_default,
    )


def _json_loads(value: str | None, default: Any) -> Any:
    if value in (None, ""):
        return default
    return json.loads(value)


def _json_default(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"对象无法直接序列化为 JSON: {type(value)!r}")


def _stable_hash(value: Any) -> str:
    payload = _json_dumps(value).encode("utf-8")
    return sha256(payload).hexdigest()


def _snapshot_hash_for_compare(snapshot: Mapping[str, Any]) -> str | None:
    return _nullable_text(snapshot.get("semantic_hash")) or _nullable_text(
        snapshot.get("body_hash")
    )


def _build_wiki_index_semantic_hash(entries: Iterable[Any]) -> str:
    payload = [
        {
            "card_code": entry.card_code,
            "wiki_url": entry.wiki_url,
            "name": entry.name,
            "faction": entry.faction,
            "period": entry.period,
            "rarity": entry.rarity,
        }
        for entry in entries
    ]
    return _stable_hash(payload)


def _build_wiki_detail_semantic_payload(
    *,
    page_title: str | None,
    profile_text: str | None,
    sections: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "page_title": _nullable_text(page_title),
        "profile_text": _nullable_text(profile_text),
        "sections": dict(sections),
    }


def _build_wiki_detail_semantic_hash(detail: Any) -> str:
    payload = _build_wiki_detail_semantic_payload(
        page_title=detail.page_title,
        profile_text=detail.profile_text,
        sections=detail.sections,
    )
    return _stable_hash(payload)


def _build_wiki_detail_semantic_hash_from_row(
    row: Mapping[str, Any],
) -> str | None:
    if _nullable_text(row.get("content_hash")) is None:
        return None
    payload = _build_wiki_detail_semantic_payload(
        page_title=row.get("page_title"),
        profile_text=row.get("profile_text"),
        sections=_json_loads(row.get("sections_json"), {}),
    )
    return _stable_hash(payload)


def _wiki_detail_change_hash(row: Mapping[str, Any]) -> str | None:
    return _nullable_text(row.get("semantic_hash")) or _nullable_text(
        row.get("content_hash")
    )


def _diff_fields(
    previous_row: Mapping[str, Any],
    next_row: Mapping[str, Any],
) -> list[str]:
    ignored_fields = {"updated_at", "content_hash", "semantic_hash", "canonical_hash"}
    changed_fields = []
    for key in sorted(set(previous_row) | set(next_row)):
        if key in ignored_fields:
            continue
        if previous_row.get(key) != next_row.get(key):
            changed_fields.append(key)
    return changed_fields


def _build_gameplay_hash(row: Mapping[str, Any]) -> str:
    payload = {
        "name": _nullable_text(row.get("name")),
        "faction": _nullable_text(row.get("faction")),
        "period": _nullable_text(row.get("period")),
        "cost_label": _nullable_text(row.get("cost_label")),
        "unit_type": _nullable_text(row.get("unit_type")),
        "strength": row.get("strength"),
        "intelligence": row.get("intelligence"),
        "personal_skill": _nullable_text(row.get("personal_skill")),
        "extra_skills": sorted(_json_loads(row.get("extra_skills_json"), [])),
        "strat_name": _nullable_text(row.get("strat_name")),
        "strat_mp": row.get("strat_mp"),
        "strat_caption": _nullable_text(row.get("strat_caption")),
        "strat_categories": sorted(_json_loads(row.get("strat_categories_json"), [])),
        "strat_time_label": _nullable_text(row.get("strat_time_label")),
        "strat_range_code": _nullable_text(row.get("strat_range_code")),
    }
    return _stable_hash(payload)


def _build_variant_match_key(
    row: Mapping[str, Any],
) -> tuple[str, str, str] | None:
    reuse_code = _nullable_text(row.get("reuse_code"))
    name = _nullable_text(row.get("name"))
    gameplay_hash = _nullable_text(row.get("gameplay_hash"))
    if reuse_code is None or name is None or gameplay_hash is None:
        return None
    return (reuse_code, name, gameplay_hash)


def _variant_base_sort_key(row: Mapping[str, Any]) -> tuple[int, str]:
    card_type = _nullable_text(row.get("card_type")) or ""
    priority = VARIANT_BASE_CARD_TYPE_PRIORITY.get(card_type, 99)
    return (priority, row["card_code"])


def _build_wiki_detail_issue_types(row: Mapping[str, Any]) -> tuple[str, ...]:
    parse_issue_types_json = row.get("parse_issue_types_json")
    if parse_issue_types_json not in (None, ""):
        return tuple(_json_loads(parse_issue_types_json, []))

    return _derive_wiki_detail_issue_types_from_columns(row)


def _derive_wiki_detail_issue_types_from_columns(
    row: Mapping[str, Any],
) -> tuple[str, ...]:
    issue_types: list[str] = []
    if _nullable_text(row.get("content_hash")) is None:
        issue_types.append("missing_content_hash")
    if _nullable_text(row.get("page_title")) is None:
        issue_types.append("missing_page_title")
    if _nullable_text(row.get("body_text")) is None:
        issue_types.append("missing_body_text")
    if (
        _nullable_text(row.get("content_hash")) is not None
        and _nullable_text(row.get("profile_text")) is None
    ):
        issue_types.append("missing_profile_text")
    sections = _json_loads(row.get("sections_json"), {})
    if _nullable_text(row.get("content_hash")) is not None and not sections:
        issue_types.append("missing_sections")
    return tuple(issue_types)



def _get_wiki_detail_parse_status(row: Mapping[str, Any]) -> str:
    parse_status = _nullable_text(row.get("parse_status"))
    if parse_status is not None:
        return parse_status

    return _derive_wiki_detail_parse_status_from_columns(
        row,
        _derive_wiki_detail_issue_types_from_columns(row),
    )


def _derive_wiki_detail_parse_status_from_columns(
    row: Mapping[str, Any],
    issue_types: tuple[str, ...],
) -> str:
    if "missing_content_hash" in issue_types:
        return "pending"
    if not issue_types:
        return "complete"
    severe_issue_types = {"missing_page_title", "missing_body_text"}
    if any(issue in severe_issue_types for issue in issue_types):
        return "failed"
    return "partial"


def _is_wiki_detail_pending(row: Mapping[str, Any]) -> bool:
    return _get_wiki_detail_parse_status(row) in {"pending", "failed"}


def _is_wiki_detail_complete(row: Mapping[str, Any]) -> bool:
    return _get_wiki_detail_parse_status(row) == "complete"


def _should_guard_wiki_detail_update(
    previous_row: Mapping[str, Any],
    detail: Any,
) -> bool:
    previous_status = _get_wiki_detail_parse_status(previous_row)
    if previous_status not in {"complete", "partial"}:
        return False

    if previous_status == "complete" and detail.parse_status != "complete":
        return True
    if previous_status == "partial" and detail.parse_status == "failed":
        return True
    if (
        _nullable_text(previous_row.get("profile_text")) is not None
        and _nullable_text(detail.profile_text) is None
    ):
        return True
    previous_sections = _json_loads(previous_row.get("sections_json"), {})
    return bool(previous_sections) and not detail.sections


def _parse_cost_float(value: str | None) -> float | None:
    if value in (None, ""):
        return None
    return float(value)


def _merge_web_skill_tags(
    personal_skill: str | None,
    extra_skills: Iterable[str],
) -> tuple[str, ...]:
    # 目录页标签需要稳定且易读：个人特技优先，其余额外特技按原顺序补在后面。
    merged_tags: list[str] = []
    for candidate in (personal_skill, *extra_skills):
        normalized = _nullable_text(candidate)
        if normalized is None or normalized in merged_tags:
            continue
        merged_tags.append(normalized)
    return tuple(merged_tags)


def _pick_web_catalog_image_url(image_urls: Mapping[str, Any]) -> str | None:
    for key in ("card_small", "card_face"):
        image_url = _nullable_text(image_urls.get(key))
        if image_url is not None:
            return image_url
    return None


def _build_web_flavor_text(
    *,
    impression_text: str | None,
    strat_caption: str | None,
) -> str:
    # 优先取所感首段，让卡片文案保持短句可扫读；缺失时再退回计略说明。
    normalized_impression = _nullable_text(impression_text)
    if normalized_impression is not None:
        paragraph_lines: list[str] = []
        for line in normalized_impression.splitlines():
            stripped = line.strip()
            if not stripped:
                if paragraph_lines:
                    break
                continue
            paragraph_lines.append(stripped)

        if paragraph_lines:
            return " ".join(paragraph_lines)

    return _nullable_text(strat_caption) or ""


def _sort_by_known_order(values: Iterable[str], known_order: tuple[str, ...]) -> list[str]:
    order_map = {value: index for index, value in enumerate(known_order)}
    unique_values = list(dict.fromkeys(values))
    return sorted(unique_values, key=lambda value: (order_map.get(value, len(order_map)), value))


def _numeric_range(
    values: Iterable[NumberT],
    *,
    default: tuple[NumberT, NumberT],
) -> tuple[NumberT, NumberT]:
    normalized_values = list(values)
    if not normalized_values:
        return default
    return (min(normalized_values), max(normalized_values))


def _nullable_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text == "None":
        return None
    return text


def _json_array_like_pattern(value: str) -> str:
    normalized = _nullable_text(value) or ""
    return f"%{json.dumps(normalized, ensure_ascii=False)}%"


def _build_strat_search_text(*parts: Any) -> str:
    normalized_parts: list[str] = []
    for part in parts:
        text = _nullable_text(part)
        if text is None:
            continue
        normalized_parts.append(" ".join(text.split()))
    return " ".join(normalized_parts)


def _build_strat_child_rows(
    card_row: Mapping[str, Any],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    parsed_payload = _build_strat_detail_payload(
        detail_row=None,
        effect_rows=(),
        fallback_json=card_row.get("strat_detail_parsed_json"),
    )
    if parsed_payload is None:
        parsed_payload = _parse_strat_detail_parsed(card_row.get("strat_detail_text"))

    if parsed_payload is None:
        return None, []

    updated_at = _nullable_text(card_row.get("updated_at")) or _utcnow_text()
    detail_row = {
        "card_code": card_row["card_code"],
        "duration_text": _nullable_text(parsed_payload.get("duration_text")),
        "range_text": _nullable_text(parsed_payload.get("range_text")),
        "notes_text": _nullable_text(parsed_payload.get("notes_text")),
        "updated_at": updated_at,
    }

    effect_rows: list[dict[str, Any]] = []
    for row_index, raw_columns in enumerate(parsed_payload.get("effect_rows") or []):
        normalized_columns = _normalize_strat_effect_columns(raw_columns)
        if not normalized_columns:
            continue
        effect_rows.append(
            {
                "card_code": card_row["card_code"],
                "row_index": row_index,
                "category": _nullable_text(normalized_columns.get("カテゴリ")),
                "mp_text": _nullable_text(normalized_columns.get("士気")),
                "strength_text": _nullable_text(normalized_columns.get("武力")),
                "intelligence_text": _nullable_text(normalized_columns.get("知力")),
                "speed_text": _nullable_text(normalized_columns.get("速度")),
                "hp_text": _nullable_text(normalized_columns.get("兵力")),
                "duration_text": _nullable_text(normalized_columns.get("効果時間")),
                "base_duration_text": _nullable_text(
                    normalized_columns.get("基礎効果時間")
                ),
                "notes_text": _nullable_text(normalized_columns.get("備考")),
                "raw_columns_json": _json_dumps(normalized_columns),
                "updated_at": updated_at,
            }
        )
    return detail_row, effect_rows


def _row_to_card_strat_effect_row(
    row: sqlite3.Row | Mapping[str, Any],
) -> CardStratEffectRow:
    raw_columns = _json_loads(_mapping_value(row, "raw_columns_json"), {})
    return CardStratEffectRow(
        card_code=row["card_code"],
        row_index=int(row["row_index"]),
        category=_nullable_text(_mapping_value(row, "category")),
        mp_text=_nullable_text(_mapping_value(row, "mp_text")),
        strength_text=_nullable_text(_mapping_value(row, "strength_text")),
        intelligence_text=_nullable_text(_mapping_value(row, "intelligence_text")),
        speed_text=_nullable_text(_mapping_value(row, "speed_text")),
        hp_text=_nullable_text(_mapping_value(row, "hp_text")),
        duration_text=_nullable_text(_mapping_value(row, "duration_text")),
        base_duration_text=_nullable_text(_mapping_value(row, "base_duration_text")),
        notes_text=_nullable_text(_mapping_value(row, "notes_text")),
        raw_columns=raw_columns,
    )


def _build_strat_detail_payload(
    *,
    detail_row: sqlite3.Row | Mapping[str, Any] | None,
    effect_rows: Iterable[CardStratEffectRow],
    fallback_json: Any,
) -> dict[str, Any] | None:
    if detail_row is None:
        return _json_loads(fallback_json, None)

    return {
        "duration_text": _nullable_text(_mapping_value(detail_row, "duration_text")),
        "range_text": _nullable_text(_mapping_value(detail_row, "range_text")),
        "notes_text": _nullable_text(_mapping_value(detail_row, "notes_text")),
        "effect_rows": [
            dict(effect_row.raw_columns)
            for effect_row in effect_rows
        ],
    }


def _normalize_strat_effect_columns(raw_columns: Any) -> dict[str, str]:
    if not isinstance(raw_columns, Mapping):
        return {}

    normalized_columns: dict[str, str] = {}
    for key, value in raw_columns.items():
        key_text = _nullable_text(key)
        value_text = _nullable_text(value)
        if key_text is None or value_text is None:
            continue
        normalized_columns[key_text] = value_text
    return normalized_columns


def _mapping_value(row: sqlite3.Row | Mapping[str, Any], key: str) -> Any:
    if isinstance(row, sqlite3.Row):
        return row[key] if key in row.keys() else None
    return row.get(key)


def _parse_strat_detail_parsed(strat_detail_text: str | None) -> dict[str, Any] | None:
    normalized_text = _nullable_text(strat_detail_text)
    if normalized_text is None:
        return None

    lines = _split_nonempty_lines(normalized_text)
    effect_rows, remaining_lines = _extract_strat_effect_rows(lines)
    duration_text = None
    if effect_rows:
        duration_text = _coalesce(
            effect_rows[0].get("効果時間"),
            effect_rows[0].get("基礎効果時間"),
        )

    range_text = _extract_strat_range_text(remaining_lines if effect_rows else lines)
    notes_lines = _extract_strat_note_lines(
        remaining_lines if effect_rows else lines,
        range_text=range_text,
    )
    notes_text = "\n".join(notes_lines) if notes_lines else None
    if notes_text is None and effect_rows:
        notes_text = _nullable_text(effect_rows[0].get("備考"))
    if not effect_rows and notes_text is None:
        notes_text = normalized_text

    return {
        "duration_text": duration_text,
        "range_text": range_text,
        "notes_text": notes_text,
        "effect_rows": effect_rows,
    }


def _split_nonempty_lines(text: str) -> list[str]:
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]


def _extract_strat_effect_rows(
    lines: list[str],
) -> tuple[list[dict[str, str]], list[str]]:
    # 这里只稳定提取首个“表头 + 一行数据”的块，剩余复杂内容仍保留原文。
    if not lines or lines[0] not in STRAT_EFFECT_TABLE_HEADERS:
        return [], lines

    headers: list[str] = []
    index = 0
    while index < len(lines) and lines[index] in STRAT_EFFECT_TABLE_HEADERS:
        headers.append(lines[index])
        index += 1

    if len(headers) < 2 or index + len(headers) > len(lines):
        return [], lines

    row_values = lines[index : index + len(headers)]
    effect_rows = [
        {
            header: value
            for header, value in zip(headers, row_values)
        }
    ]
    return effect_rows, lines[index + len(headers) :]


def _extract_strat_range_text(lines: list[str]) -> str | None:
    range_lines = [
        line
        for line in lines
        if "範囲" in line
    ]
    if not range_lines:
        return None
    return "\n".join(range_lines)


def _extract_strat_note_lines(
    lines: list[str],
    *,
    range_text: str | None,
) -> list[str]:
    ignored_lines = set(range_text.split("\n")) if range_text else set()
    return [
        line
        for line in lines
        if line not in ignored_lines
        and "最新Ver" not in line
    ]


def _coalesce(*values: Any) -> Any:
    for value in values:
        if value is None:
            continue
        if isinstance(value, str) and value.strip() == "":
            continue
        return value
    return None


def _name_from_wiki_row(wiki_row: Mapping[str, Any] | None) -> str | None:
    if wiki_row is None:
        return None

    page_title = _nullable_text(wiki_row.get("page_title"))
    if page_title is None:
        return None

    leaf = page_title.split(">")[-1].strip()
    if "_" in leaf:
        _, name = leaf.split("_", 1)
        return name.strip() or None
    return leaf or None


def _load_legacy_overrides() -> dict[str, dict[str, Any]]:
    if not LEGACY_CARD_DOWNLOAD_INFOS_PATH.exists():
        return {}

    items = json5.loads(LEGACY_CARD_DOWNLOAD_INFOS_PATH.read_text(encoding="utf-8"))
    overrides: dict[str, dict[str, Any]] = {}
    for item in items:
        card_code = _nullable_text(item.get("card_code")) or _nullable_text(item.get("id"))
        if card_code is None:
            continue
        overrides[card_code] = {
            "reuse_code": _nullable_text(item.get("reuse_code")),
            "wiki_url": _nullable_text(item.get("wiki_url")),
            "official_url": _nullable_text(item.get("official_url")),
            "faction": _nullable_text(item.get("faction")),
            "name": _nullable_text(item.get("name")),
        }
    return overrides


_DEFAULT_DATABASE: CardDatabase | None = None


def _get_default_database() -> CardDatabase:
    global _DEFAULT_DATABASE
    if _DEFAULT_DATABASE is None:
        _DEFAULT_DATABASE = CardDatabase()
    return _DEFAULT_DATABASE


def sync_official_base(mode: str = "incremental") -> SyncResult:
    return _get_default_database().sync_official_base(mode=mode)


def sync_wiki_index(mode: str = "incremental") -> SyncResult:
    return _get_default_database().sync_wiki_index(mode=mode)


def sync_wiki_details(
    card_codes: list[str] | None = None,
    mode: str = "incremental",
) -> SyncResult:
    return _get_default_database().sync_wiki_details(
        card_codes=card_codes,
        mode=mode,
    )


def get_card(card_code: str) -> CardRecord:
    return _get_default_database().get_card(card_code)


def get_web_card_catalog() -> WebCardCatalogResponse:
    return _get_default_database().get_web_card_catalog()


def search_cards(query: CardQuery) -> list[CardSummary]:
    return _get_default_database().search_cards(query)


def get_card_download_info(id: str) -> Card_Download_Info:
    return _get_default_database().get_card_download_info(id)


def list_wiki_detail_pending_card_codes(
    *,
    limit: int | None = None,
) -> list[str]:
    return _get_default_database().list_wiki_detail_pending_card_codes(limit=limit)


def get_wiki_detail_gap_report(
    *,
    limit: int = 200,
) -> WikiDetailGapReport:
    return _get_default_database().get_wiki_detail_gap_report(limit=limit)


def sync_wiki_detail_batches(
    *,
    batch_size: int = 50,
    max_batches: int | None = None,
    mode: str = "incremental",
) -> WikiDetailBatchResult:
    return _get_default_database().sync_wiki_detail_batches(
        batch_size=batch_size,
        max_batches=max_batches,
        mode=mode,
    )


def check_card_download_all_info() -> list[dict[str, Any]]:
    database = _get_default_database()
    with database._connect() as connection:
        official_count = connection.execute(
            "SELECT COUNT(*) FROM official_cards"
        ).fetchone()[0]
        wiki_count = connection.execute(
            "SELECT COUNT(*) FROM wiki_cards"
        ).fetchone()[0]

    return [
        {
            "cur_official_card_num": official_count,
            "cur_wiki_card_num": wiki_count,
        }
    ]


def update_card_download_all_info(value: dict[str, Any]) -> None:
    LEGACY_CARD_DOWNLOAD_ALL_INFO_PATH.write_text(
        _json_dumps([value]),
        encoding="utf-8",
    )


def check_card_download_info() -> list[dict[str, Any]]:
    database = _get_default_database()
    with database._connect() as connection:
        rows = connection.execute(
            """
            SELECT
                card_code AS id,
                card_code,
                reuse_code,
                wiki_url,
                official_url,
                faction,
                name
            FROM cards
            ORDER BY card_code
            """
        ).fetchall()
    return [dict(row) for row in rows]


def add_card_download_info(*_: Any, **__: Any) -> None:
    raise NotImplementedError("统一库已改为以 SQLite 为主，请使用 sync_* 接口写入数据。")


def update_card_download_info(*_: Any, **__: Any) -> None:
    raise NotImplementedError("统一库已改为以 SQLite 为主，请使用 sync_* 接口更新数据。")
