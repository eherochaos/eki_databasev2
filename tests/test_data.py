from __future__ import annotations

import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from apps.api.data import (
    ORPHAN_SNAPSHOT_GRACE_PERIOD,
    STALE_SYNC_RUN_TIMEOUT,
    CardDatabase,
    CardQuery,
)
from apps.crawler.downloader import compute_text_hash
from tests._samples import (
    WIKI_INDEX_URL,
    build_official_base_data,
    build_official_variant_base_data,
    build_wiki_detail_html,
    build_wiki_index_html,
)

# 此文件包含 CardDatabase 的数据层相关的单元测试。
# 主要覆盖对官方基础数据的增量同步、卡片查询等功能。

def _inject_head_noise(html: str, *, counter: str, client_time: str) -> str:
    noise = (
        "<head>"
        f'<meta name="counter-hash" content="{counter}">'
        f'<script src="https://example.invalid/noise.js?clientTime={client_time}"></script>'
        "</head>"
    )
    return html.replace("<body>", f"{noise}<body>", 1)


class CardDatabaseTestCase(unittest.TestCase):
    def test_sync_official_base_supports_incremental_skip_and_search(self) -> None:
        # 测试官方基础数据的增量同步功能，包括快照变化检测、插入更新计数等。
        body_text, base_data = build_official_base_data()

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(body_text, base_data),
            ):
                first_result = database.sync_official_base()
                second_result = database.sync_official_base()

            self.assertTrue(first_result.snapshot_changed)
            self.assertEqual(first_result.inserted_count, 1)
            self.assertEqual(first_result.updated_count, 0)
            self.assertFalse(second_result.snapshot_changed)
            self.assertEqual(second_result.processed_count, 0)

            card = database.get_card("蒼001")
            self.assertEqual(card.name, "池内蔵太")
            self.assertEqual(card.faction, "蒼")
            self.assertEqual(card.reuse_code, "official_personal:42")
            self.assertEqual(card.strength, 3)
            self.assertIn("card_small", card.image_urls)
            self.assertEqual(card.strat_categories, ("強化",))
            self.assertEqual(card.strat_time_label, "知力時間")
            self.assertEqual(
                card.strat_range_url,
                "https://eiketsu-taisen.net/strat/range/icon/range-code.png",
            )
            self.assertIn("気合戦法", card.strat_search_text or "")
            self.assertIsNone(card.strat_duration_text)
            self.assertIsNone(card.strat_range_text)
            self.assertIsNone(card.strat_notes_text)
            self.assertEqual(card.strat_effect_rows, ())
            self.assertIsNone(card.strat_detail_parsed)

            summaries = database.search_cards(CardQuery(keyword="池内"))
            self.assertEqual(len(summaries), 1)
            self.assertEqual(summaries[0].card_code, "蒼001")
            self.assertEqual(summaries[0].strat_name, "気合戦法")
            self.assertEqual(summaries[0].strat_mp, 3)
            self.assertEqual(summaries[0].strat_categories, ("強化",))
            self.assertEqual(summaries[0].strat_time_label, "知力時間")

            with database._connect() as connection:
                snapshot_count = connection.execute(
                    "SELECT COUNT(*) FROM raw_snapshots WHERE source = 'official'"
                ).fetchone()[0]
            self.assertEqual(snapshot_count, 2)

    def test_sync_official_base_tracks_single_card_update(self) -> None:
        # 测试官方基础数据的单张卡片更新跟踪，包括快照变化检测、插入更新计数等。
        first_body, first_base_data = build_official_base_data(strength=3)
        second_body, second_base_data = build_official_base_data(strength=5)

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                side_effect=[
                    (first_body, first_base_data),
                    (second_body, second_base_data),
                ],
            ):
                database.sync_official_base()
                second_result = database.sync_official_base()

            self.assertTrue(second_result.snapshot_changed)
            self.assertEqual(second_result.updated_count, 1)

            card = database.get_card("蒼001")
            self.assertEqual(card.strength, 5)

            with database._connect() as connection:
                row = connection.execute(
                    """
                    SELECT change_type, changed_fields_json
                    FROM card_changes
                    WHERE source = 'official'
                      AND card_code = '蒼001'
                      AND change_type = 'updated'
                    LIMIT 1
                    """
                ).fetchone()
            self.assertEqual(row["change_type"], "updated")
            self.assertIn("strength", row["changed_fields_json"])

    def test_sync_official_base_rolls_back_partial_writes_after_failure(self) -> None:
        first_body, first_base_data = build_official_base_data(strength=3)
        second_body, second_base_data = build_official_base_data(strength=5)

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(first_body, first_base_data),
            ):
                database.sync_official_base()

            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(second_body, second_base_data),
            ), patch(
                "apps.api.data._load_legacy_overrides",
                side_effect=RuntimeError("legacy overrides broken"),
            ):
                with self.assertRaises(RuntimeError):
                    database.sync_official_base()

            with database._connect() as connection:
                failed_run = connection.execute(
                    """
                    SELECT rowid, run_id, status, summary_json
                    FROM sync_runs
                    WHERE source = 'official'
                    ORDER BY started_at DESC, rowid DESC
                    LIMIT 1
                    """
                ).fetchone()
                official_strength = connection.execute(
                    """
                    SELECT strength
                    FROM official_cards
                    WHERE card_code = '蒼001'
                    """
                ).fetchone()["strength"]
                merged_strength = connection.execute(
                    """
                    SELECT strength
                    FROM cards
                    WHERE card_code = '蒼001'
                    """
                ).fetchone()["strength"]
                failed_change_count = connection.execute(
                    """
                    SELECT COUNT(*)
                    FROM card_changes
                    WHERE run_id = ?
                    """,
                    (failed_run["run_id"],),
                ).fetchone()[0]
                failed_snapshot_count = connection.execute(
                    """
                    SELECT COUNT(*)
                    FROM raw_snapshots
                    WHERE run_id = ?
                    """,
                    (failed_run["run_id"],),
                ).fetchone()[0]

            self.assertEqual(failed_run["status"], "failed")
            self.assertIn("legacy overrides broken", failed_run["summary_json"])
            self.assertEqual(official_strength, 3)
            self.assertEqual(merged_strength, 3)
            self.assertEqual(failed_change_count, 0)
            self.assertEqual(failed_snapshot_count, 0)

    def test_sync_wiki_index_and_detail_merges_into_cards(self) -> None:
        # 测试官方基础数据和维基索引/详情页面的合并逻辑，包括卡片字段更新、变更跟踪等。
        official_body, official_base_data = build_official_base_data()
        wiki_index_html = build_wiki_index_html()
        wiki_detail_html = build_wiki_detail_html()

        def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
            if url == WIKI_INDEX_URL:
                return wiki_index_html
            if url == "https://w.atwiki.jp/eiketsu-taisen/pages/63.html":
                return wiki_detail_html
            raise AssertionError(f"未预期的 wiki URL: {url}")

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(official_body, official_base_data),
            ):
                database.sync_official_base()

            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                index_result = database.sync_wiki_index()
                detail_result = database.sync_wiki_details(["蒼001"])
                detail_skip_result = database.sync_wiki_details(["蒼001"])

            self.assertEqual(index_result.inserted_count, 1)
            self.assertEqual(detail_result.inserted_count, 1)
            self.assertEqual(detail_skip_result.skipped_count, 1)

            card = database.get_card("蒼001")
            self.assertEqual(card.name, "池内蔵太")
            self.assertEqual(card.faction, "蒼")
            self.assertEqual(
                card.wiki_url,
                "https://w.atwiki.jp/eiketsu-taisen/pages/63.html",
            )
            self.assertIn("勢力 蒼", card.profile_text or "")
            self.assertEqual(card.strat_detail_text, "武力が上がる。")
            self.assertIn("所感", card.wiki_sections)
            self.assertIn("台詞", card.wiki_sections)
            self.assertEqual(card.strat_categories, ("強化",))
            self.assertEqual(card.strat_time_label, "知力時間")
            self.assertEqual(
                card.strat_detail_parsed,
                {
                    "duration_text": None,
                    "range_text": None,
                    "notes_text": "武力が上がる。",
                    "effect_rows": [],
                },
            )
            self.assertIsNone(card.strat_duration_text)
            self.assertIsNone(card.strat_range_text)
            self.assertEqual(card.strat_notes_text, "武力が上がる。")
            self.assertEqual(card.strat_effect_rows, ())

    def test_search_cards_supports_strat_filters_and_detail_parse(self) -> None:
        official_body, official_base_data = build_official_base_data()
        wiki_index_html = build_wiki_index_html()
        wiki_detail_html = """
        <html>
          <body>
            <div id="wikibody">
              <h2>カードリスト &gt; 蒼 &gt; 第1弾 &gt; 蒼001_池内蔵太</h2>
              <div>勢力 蒼\n武将名 池内蔵太\nコスト 1.0</div>
              <blockquote>計略内容</blockquote>
              <div>
                カテゴリ<br/>
                士気<br/>
                武力<br/>
                知力<br/>
                速度<br/>
                兵力<br/>
                効果時間<br/>
                備考<br/>
                号令<br/>
                3<br/>
                +4<br/>
                +3<br/>
                -<br/>
                -<br/>
                3.8c(知力依存0.2c)<br/>
                蒼勢力限定<br/>
                計略範囲は自身中心円横幅8部隊分<br/>
                (最新Ver.1.1.0A)
              </div>
              <blockquote>所感</blockquote>
              <div>扱いやすいカード。</div>
              <blockquote>解説</blockquote>
              <div>幕末の人物。</div>
            </div>
          </body>
        </html>
        """

        def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
            if url == WIKI_INDEX_URL:
                return wiki_index_html
            if url == "https://w.atwiki.jp/eiketsu-taisen/pages/63.html":
                return wiki_detail_html
            raise AssertionError(f"未预期的 wiki URL: {url}")

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(official_body, official_base_data),
            ):
                database.sync_official_base()

            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                database.sync_wiki_index()
                database.sync_wiki_details(["蒼001"])

            summaries = database.search_cards(
                CardQuery(
                    skill="防柵",
                    strat_category="強化",
                    strat_keyword="蒼勢力限定",
                    strat_time_label="知力時間",
                    has_strat_detail=True,
                )
            )

            self.assertEqual(len(summaries), 1)
            self.assertEqual(summaries[0].card_code, "蒼001")
            self.assertEqual(summaries[0].strat_categories, ("強化",))

            missing_detail = database.search_cards(
                CardQuery(
                    strat_category="強化",
                    has_strat_detail=False,
                )
            )
            self.assertEqual(missing_detail, [])

            card = database.get_card("蒼001")
            self.assertIn("蒼勢力限定", card.strat_search_text or "")
            self.assertEqual(
                card.strat_detail_parsed,
                {
                    "duration_text": "3.8c(知力依存0.2c)",
                    "range_text": "計略範囲は自身中心円横幅8部隊分",
                    "notes_text": "蒼勢力限定",
                    "effect_rows": [
                        {
                            "カテゴリ": "号令",
                            "士気": "3",
                            "武力": "+4",
                            "知力": "+3",
                            "速度": "-",
                            "兵力": "-",
                            "効果時間": "3.8c(知力依存0.2c)",
                            "備考": "蒼勢力限定",
                        }
                    ],
                },
            )
            self.assertEqual(card.strat_duration_text, "3.8c(知力依存0.2c)")
            self.assertEqual(card.strat_range_text, "計略範囲は自身中心円横幅8部隊分")
            self.assertEqual(card.strat_notes_text, "蒼勢力限定")
            self.assertEqual(len(card.strat_effect_rows), 1)
            self.assertEqual(card.strat_effect_rows[0].category, "号令")
            self.assertEqual(card.strat_effect_rows[0].duration_text, "3.8c(知力依存0.2c)")
            self.assertEqual(card.strat_effect_rows[0].raw_columns["備考"], "蒼勢力限定")

            with database._connect() as connection:
                detail_row = connection.execute(
                    """
                    SELECT duration_text, range_text, notes_text
                    FROM card_strat_details
                    WHERE card_code = '蒼001'
                    """
                ).fetchone()
                effect_row = connection.execute(
                    """
                    SELECT category, duration_text, notes_text
                    FROM card_strat_effect_rows
                    WHERE card_code = '蒼001'
                    ORDER BY row_index
                    LIMIT 1
                    """
                ).fetchone()
            self.assertEqual(
                tuple(detail_row),
                (
                    "3.8c(知力依存0.2c)",
                    "計略範囲は自身中心円横幅8部隊分",
                    "蒼勢力限定",
                ),
            )
            self.assertEqual(
                tuple(effect_row),
                ("号令", "3.8c(知力依存0.2c)", "蒼勢力限定"),
            )

    def test_reopen_database_backfills_strat_child_tables(self) -> None:
        official_body, official_base_data = build_official_base_data()
        wiki_index_html = build_wiki_index_html()
        wiki_detail_html = """
        <html>
          <body>
            <div id="wikibody">
              <h2>カードリスト &gt; 蒼 &gt; 第1弾 &gt; 蒼001_池内蔵太</h2>
              <div>勢力 蒼\n武将名 池内蔵太\nコスト 1.0</div>
              <blockquote>計略内容</blockquote>
              <div>
                カテゴリ<br/>
                士気<br/>
                武力<br/>
                知力<br/>
                速度<br/>
                兵力<br/>
                効果時間<br/>
                備考<br/>
                号令<br/>
                3<br/>
                +4<br/>
                +3<br/>
                -<br/>
                -<br/>
                3.8c(知力依存0.2c)<br/>
                蒼勢力限定<br/>
                計略範囲は自身中心円横幅8部隊分<br/>
                (最新Ver.1.1.0A)
              </div>
              <blockquote>所感</blockquote>
              <div>扱いやすいカード。</div>
            </div>
          </body>
        </html>
        """

        def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
            if url == WIKI_INDEX_URL:
                return wiki_index_html
            if url == "https://w.atwiki.jp/eiketsu-taisen/pages/63.html":
                return wiki_detail_html
            raise AssertionError(f"未预期的 wiki URL: {url}")

        with TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir)
            database = CardDatabase(db_path)
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(official_body, official_base_data),
            ):
                database.sync_official_base()
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                database.sync_wiki_index()
                database.sync_wiki_details(["蒼001"])

            with database._connect() as connection:
                connection.execute("DELETE FROM card_strat_effect_rows")
                connection.execute("DELETE FROM card_strat_details")

            reopened = CardDatabase(db_path)
            card = reopened.get_card("蒼001")
            self.assertEqual(card.strat_duration_text, "3.8c(知力依存0.2c)")
            self.assertEqual(len(card.strat_effect_rows), 1)

            with reopened._connect() as connection:
                detail_count = connection.execute(
                    "SELECT COUNT(*) FROM card_strat_details"
                ).fetchone()[0]
                effect_count = connection.execute(
                    "SELECT COUNT(*) FROM card_strat_effect_rows"
                ).fetchone()[0]
            self.assertEqual(detail_count, 1)
            self.assertEqual(effect_count, 1)

    def test_sync_official_base_preserves_multi_strat_categories(self) -> None:
        _, base_data = build_official_base_data()
        base_data["stratCategory"] = [
            "buff_all,全体強化",
            "heal,回復",
        ]
        base_data["strat"] = [
            "strat1,気合戦法,きあいせんぽう,3,武力が上がる,0:1,0,0",
        ]
        body_text = json.dumps(base_data, ensure_ascii=False, sort_keys=True)

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(body_text, base_data),
            ):
                database.sync_official_base()

            card = database.get_card("蒼001")
            self.assertEqual(card.strat_categories, ("全体強化", "回復"))

            summaries = database.search_cards(CardQuery(strat_category="回復"))
            self.assertEqual([summary.card_code for summary in summaries], ["蒼001"])

    def test_rebuild_cards_marks_ex_pl_reskin_variants(self) -> None:
        body_text, base_data = build_official_variant_base_data()

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_official_base_payload",
                return_value=(body_text, base_data),
            ):
                database.sync_official_base(mode="full")

            base_card = database.get_card("緋021")
            ex_card = database.get_card("EX013")
            pl_card = database.get_card("PL083")
            ex_other_card = database.get_card("EX121")

            self.assertIsNone(base_card.variant_base_card_code)
            self.assertIsNone(base_card.variant_kind)
            self.assertEqual(ex_card.variant_base_card_code, "緋021")
            self.assertEqual(ex_card.variant_kind, "reskin")
            self.assertEqual(pl_card.variant_base_card_code, "緋021")
            self.assertEqual(pl_card.variant_kind, "reskin")
            self.assertIsNone(ex_other_card.variant_base_card_code)
            self.assertIsNone(ex_other_card.variant_kind)
            self.assertEqual(ex_card.gameplay_hash, base_card.gameplay_hash)
            self.assertNotEqual(ex_other_card.gameplay_hash, base_card.gameplay_hash)

    def test_sync_wiki_index_ignores_noise_when_semantic_content_is_same(self) -> None:
        first_index_html = _inject_head_noise(
            build_wiki_index_html(),
            counter="index-a",
            client_time="1774773224882",
        )
        second_index_html = _inject_head_noise(
            build_wiki_index_html(),
            counter="index-b",
            client_time="1774773999000",
        )

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=[first_index_html, second_index_html],
            ):
                first_result = database.sync_wiki_index(mode="incremental")
                second_result = database.sync_wiki_index(mode="incremental")

            self.assertTrue(first_result.snapshot_changed)
            self.assertFalse(second_result.snapshot_changed)
            self.assertEqual(second_result.processed_count, 0)

            with database._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT body_hash, semantic_hash
                    FROM raw_snapshots
                    WHERE source = 'wiki'
                      AND scope = 'index'
                    """
                ).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(len({row["body_hash"] for row in rows}), 2)
            self.assertEqual(len({row["semantic_hash"] for row in rows}), 1)

    def test_sync_wiki_detail_ignores_noise_when_semantic_content_is_same(self) -> None:
        card_code = "AA001"
        wiki_index_html = build_wiki_index_html(
            card_code=card_code,
            name="Test Card",
        )
        first_detail_html = _inject_head_noise(
            build_wiki_detail_html(card_code=card_code, name="Test Card"),
            counter="detail-a",
            client_time="1774773224882",
        )
        second_detail_html = _inject_head_noise(
            build_wiki_detail_html(card_code=card_code, name="Test Card"),
            counter="detail-b",
            client_time="1774773999000",
        )

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=[wiki_index_html, first_detail_html, second_detail_html],
            ):
                database.sync_wiki_index(mode="full")
                first_result = database.sync_wiki_details([card_code], mode="incremental")
                second_result = database.sync_wiki_details([card_code], mode="incremental")

            self.assertEqual(first_result.inserted_count, 1)
            self.assertEqual(second_result.skipped_count, 1)

            with database._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT body_hash, semantic_hash
                    FROM raw_snapshots
                    WHERE source = 'wiki'
                      AND scope = 'detail'
                      AND card_code = ?
                    """,
                    (card_code,),
                ).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(len({row["body_hash"] for row in rows}), 2)
            self.assertEqual(len({row["semantic_hash"] for row in rows}), 1)

    def test_wiki_detail_gap_report_and_batch_sync(self) -> None:
        wiki_index_html = """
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
                  <td>蒼001</td>
                  <td>蒼</td>
                  <td>江戸･幕末</td>
                  <td>ノーマル</td>
                  <td><a href="/eiketsu-taisen/pages/63.html">池内蔵太</a></td>
                  <td>1.0</td>
                </tr>
                <tr>
                  <td>蒼002</td>
                  <td>蒼</td>
                  <td>江戸･幕末</td>
                  <td>ノーマル</td>
                  <td><a href="/eiketsu-taisen/pages/64.html">池田恒興</a></td>
                  <td>1.0</td>
                </tr>
              </table>
            </div>
          </body>
        </html>
        """
        detail_pages = {
            "https://w.atwiki.jp/eiketsu-taisen/pages/63.html": build_wiki_detail_html(),
            "https://w.atwiki.jp/eiketsu-taisen/pages/64.html": build_wiki_detail_html(
                card_code="蒼002",
                name="池田恒興",
            ),
        }

        def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
            if url == WIKI_INDEX_URL:
                return wiki_index_html
            if url in detail_pages:
                return detail_pages[url]
            raise AssertionError(f"未预期的 wiki URL: {url}")

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                database.sync_wiki_index(mode="full")
                report_before = database.get_wiki_detail_gap_report()
                batch_result = database.sync_wiki_detail_batches(batch_size=1)
                report_after = database.get_wiki_detail_gap_report()

            self.assertEqual(report_before.total_indexed_count, 2)
            self.assertEqual(report_before.pending_count, 2)
            self.assertEqual(report_before.missing_detail_count, 2)
            self.assertEqual(batch_result.batch_count, 2)
            self.assertEqual(batch_result.inserted_count, 2)
            self.assertEqual(batch_result.pending_after_count, 0)
            self.assertEqual(report_after.completed_count, 2)
            self.assertEqual(report_after.pending_count, 0)

    def test_sync_wiki_details_retries_incomplete_rows_even_when_hash_is_same(self) -> None:
        wiki_index_html = build_wiki_index_html()
        wiki_detail_html = build_wiki_detail_html()
        body_hash = compute_text_hash(wiki_detail_html)

        def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
            if url == WIKI_INDEX_URL:
                return wiki_index_html
            if url == "https://w.atwiki.jp/eiketsu-taisen/pages/63.html":
                return wiki_detail_html
            raise AssertionError(f"未预期的 wiki URL: {url}")

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                database.sync_wiki_index(mode="full")
                with database._connect() as connection:
                    connection.execute(
                        """
                        UPDATE wiki_cards
                        SET content_hash = ?,
                            page_title = NULL,
                            body_text = NULL
                        WHERE card_code = '蒼001'
                        """,
                        (body_hash,),
                    )
                result = database.sync_wiki_details(["蒼001"], mode="incremental")

            self.assertEqual(result.skipped_count, 0)
            self.assertEqual(result.inserted_count, 0)
            self.assertEqual(result.updated_count, 1)
            report = database.get_wiki_detail_gap_report()
            self.assertEqual(report.pending_count, 0)

    def test_sync_wiki_details_continues_after_single_card_failure(self) -> None:
        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                return_value=build_wiki_index_html(card_code="AA001", name="Card One"),
            ):
                database.sync_wiki_index(mode="full")

            with database._connect() as connection:
                database._upsert_card_rows(
                    connection,
                    "wiki_cards",
                    [
                        database._build_empty_wiki_card_row(
                            card_code="AA002",
                            wiki_url="https://w.atwiki.jp/eiketsu-taisen/pages/102.html",
                        )
                    ],
                )

            detail_pages = {
                "https://w.atwiki.jp/eiketsu-taisen/pages/63.html": build_wiki_detail_html(
                    card_code="AA001",
                    name="Card One",
                ),
            }

            def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
                if url in detail_pages:
                    return detail_pages[url]
                raise RuntimeError("temporary wiki failure")

            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                result = database.sync_wiki_details(["AA001", "AA002"], mode="incremental")

            self.assertEqual(result.status, "partial")
            self.assertEqual(result.inserted_count, 1)
            self.assertEqual(result.error_count, 1)
            self.assertEqual(result.failed_card_codes_sample, ("AA002",))

            card = database.get_card("AA001")
            self.assertEqual(card.wiki_url, "https://w.atwiki.jp/eiketsu-taisen/pages/63.html")

            report = database.get_wiki_detail_gap_report()
            self.assertEqual(report.pending_count, 1)
            self.assertEqual(report.items[0].card_code, "AA002")

    def test_sync_wiki_details_guards_existing_complete_row_from_bad_page(self) -> None:
        card_code = "AA001"
        wiki_index_html = build_wiki_index_html(card_code=card_code, name="Card One")
        good_detail_html = build_wiki_detail_html(card_code=card_code, name="Card One")
        bad_detail_html = """
        <html>
          <head><title>Card One</title></head>
          <body>
            <div id="wikibody">
              <h2>Card One</h2>
              <div>Only intro remains.</div>
            </div>
          </body>
        </html>
        """

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=[wiki_index_html, good_detail_html, bad_detail_html],
            ):
                database.sync_wiki_index(mode="full")
                first_result = database.sync_wiki_details([card_code], mode="incremental")
                with database._connect() as connection:
                    expected_profile_text = connection.execute(
                        """
                        SELECT profile_text
                        FROM wiki_cards
                        WHERE card_code = ?
                        """,
                        (card_code,),
                    ).fetchone()["profile_text"]
                second_result = database.sync_wiki_details([card_code], mode="incremental")

            self.assertEqual(first_result.inserted_count, 1)
            self.assertEqual(second_result.status, "failed")
            self.assertEqual(second_result.error_count, 1)

            with database._connect() as connection:
                row = connection.execute(
                    """
                    SELECT profile_text, parse_status, parse_issue_types_json
                    FROM wiki_cards
                    WHERE card_code = ?
                    """,
                    (card_code,),
                ).fetchone()

            self.assertEqual(row["profile_text"], expected_profile_text)
            self.assertEqual(row["parse_status"], "failed")
            self.assertIn("guarded_bad_page", row["parse_issue_types_json"])

    def test_sync_wiki_detail_batches_stops_after_zero_progress_batch(self) -> None:
        card_code = "AA001"
        wiki_index_html = build_wiki_index_html(card_code=card_code, name="Card One")

        def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
            if url == WIKI_INDEX_URL:
                return wiki_index_html
            raise RuntimeError("temporary wiki failure")

        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with patch(
                "apps.api.data.fetch_wiki_page_html",
                side_effect=fake_fetch_wiki_page_html,
            ):
                database.sync_wiki_index(mode="full")
                result = database.sync_wiki_detail_batches(batch_size=1, max_batches=5)

            self.assertEqual(result.batch_count, 1)
            self.assertEqual(result.inserted_count, 0)
            self.assertEqual(result.updated_count, 0)
            self.assertEqual(result.skipped_count, 0)
            self.assertEqual(result.pending_after_count, 1)

    def test_sync_wiki_index_recovers_stale_run_and_cleans_orphan_snapshot(self) -> None:
        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            orphan_dir = Path(temp_dir) / "raw" / "wiki" / "index"
            orphan_dir.mkdir(parents=True, exist_ok=True)
            orphan_path = orphan_dir / "orphan.html"
            orphan_path.write_text("orphan", encoding="utf-8")
            old_timestamp = (
                datetime.now(timezone.utc)
                - ORPHAN_SNAPSHOT_GRACE_PERIOD
                - timedelta(minutes=1)
            ).timestamp()
            os.utime(orphan_path, (old_timestamp, old_timestamp))

            stale_started_at = (
                datetime.now(timezone.utc)
                - STALE_SYNC_RUN_TIMEOUT
                - timedelta(minutes=1)
            ).replace(microsecond=0).isoformat()
            with database._connect() as connection:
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
                        "stale-run",
                        "wiki",
                        "detail",
                        "incremental",
                        stale_started_at,
                        "running",
                        "{}",
                    ),
                )

            with patch(
                "apps.api.data.fetch_wiki_page_html",
                return_value=build_wiki_index_html(card_code="AA001", name="Card One"),
            ):
                result = database.sync_wiki_index(mode="full")

            with database._connect() as connection:
                stale_row = connection.execute(
                    """
                    SELECT status
                    FROM sync_runs
                    WHERE run_id = 'stale-run'
                    """
                ).fetchone()

            self.assertEqual(stale_row["status"], "timed_out")
            self.assertFalse(orphan_path.exists())
            self.assertGreaterEqual(result.orphan_cleanup_count, 1)

    def test_connect_enables_wal_and_busy_timeout(self) -> None:
        with TemporaryDirectory() as temp_dir:
            database = CardDatabase(Path(temp_dir))
            with database._connect() as connection:
                journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
                busy_timeout = connection.execute("PRAGMA busy_timeout").fetchone()[0]

            self.assertEqual(str(journal_mode).lower(), "wal")
            self.assertGreaterEqual(int(busy_timeout), 5000)


if __name__ == "__main__":
    unittest.main()
