from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from apps.api.data import DEFAULT_DATABASE_PATH, CardDatabase
from apps.api.main import create_app
from tests._samples import (
    WIKI_INDEX_URL,
    build_official_base_data,
    build_wiki_detail_html,
    build_wiki_index_html,
)


def _build_seeded_database(temp_dir: str) -> CardDatabase:
    official_body, official_base_data = build_official_base_data()
    wiki_index_html = build_wiki_index_html()
    wiki_detail_html = build_wiki_detail_html()

    def fake_fetch_wiki_page_html(url: str, *_: object, **__: object) -> str:
        if url == WIKI_INDEX_URL:
            return wiki_index_html
        if url == "https://w.atwiki.jp/eiketsu-taisen/pages/63.html":
            return wiki_detail_html
        raise AssertionError(f"未预期的 wiki URL: {url}")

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
        pending_codes = database.list_wiki_detail_pending_card_codes(limit=1)
        database.sync_wiki_details(pending_codes)

    return database


class WebApiTestCase(unittest.TestCase):
    def test_get_web_card_catalog_builds_frontend_ready_fields(self) -> None:
        with TemporaryDirectory() as temp_dir:
            database = _build_seeded_database(temp_dir)

            catalog = database.get_web_card_catalog()

            self.assertEqual(catalog.facets.total, 1)
            self.assertGreaterEqual(catalog.facets.cost_range[0], 1.0)
            self.assertEqual(catalog.facets.strength_range[1], 3)
            self.assertIn("剣豪", catalog.facets.unit_types)

            item = catalog.items[0]
            self.assertTrue(item.image_url)
            self.assertTrue(item.flavor_text)
            self.assertIn("気合", item.skill_tags)
            self.assertEqual(item.strat_caption, "武力が上がる")

    def test_api_catalog_endpoint_returns_camel_case_shape(self) -> None:
        with TemporaryDirectory() as temp_dir:
            database = _build_seeded_database(temp_dir)
            client = TestClient(create_app(database))

            response = client.get("/api/cards/catalog")

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertIn("items", payload)
            self.assertIn("facets", payload)
            self.assertEqual(payload["facets"]["total"], 1)
            self.assertIn("cardCode", payload["items"][0])
            self.assertIn("skillTags", payload["items"][0])
            self.assertIn("imageUrl", payload["items"][0])
            self.assertIn("stratCaption", payload["items"][0])

    @unittest.skipUnless(DEFAULT_DATABASE_PATH.exists(), "缺少真实数据库，跳过仓库级联调测试。")
    def test_api_catalog_endpoint_reads_repo_database(self) -> None:
        client = TestClient(create_app())

        response = client.get("/api/cards/catalog")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreater(payload["facets"]["total"], 1000)
        self.assertIn("蒼", payload["facets"]["factions"])
        self.assertIn("騎兵", payload["facets"]["unitTypes"])

        ex001 = next(
            item for item in payload["items"] if item["cardCode"] == "EX001"
        )
        self.assertTrue(ex001["imageUrl"])
        self.assertTrue(ex001["skillTags"])
        self.assertTrue(ex001["stratCaption"])
