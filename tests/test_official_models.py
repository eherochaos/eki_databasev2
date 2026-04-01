from __future__ import annotations

import unittest

from apps.api.official_models import (
    build_official_detail_url,
    build_official_image_urls,
    build_official_lookup_tables,
    decode_official_general_row,
    parse_official_general_rows,
)
from tests._samples import build_official_base_data


class OfficialModelsTestCase(unittest.TestCase):
    def test_decode_official_general_row(self) -> None:
        _, base_data = build_official_base_data()
        lookup = build_official_lookup_tables(base_data)
        raw_row = parse_official_general_rows(base_data)[0]
        decoded = decode_official_general_row(raw_row, lookup)

        self.assertEqual(decoded.card_code, "蒼001")
        self.assertEqual(decoded.name, "池内蔵太")
        self.assertEqual(decoded.faction, "蒼")
        self.assertEqual(decoded.period, "江戸･幕末")
        self.assertEqual(decoded.cost_label, "1.0")
        self.assertEqual(decoded.rarity, "ノーマル")
        self.assertEqual(decoded.unit_type, "剣豪")
        self.assertEqual(decoded.reuse_code, "official_personal:42")
        self.assertIsNone(decoded.personal_skill)
        self.assertEqual(decoded.extra_skills, ("防柵", "気合"))
        self.assertEqual(decoded.strat_name, "気合戦法")
        self.assertEqual(decoded.strat_mp, 3)
        self.assertEqual(decoded.strat_categories, ("強化",))
        self.assertEqual(decoded.strat_time_label, "知力時間")
        self.assertEqual(decoded.strat_range_code, "range-code")
        self.assertEqual(
            decoded.strat_range_url,
            "https://eiketsu-taisen.net/strat/range/icon/range-code.png",
        )
        self.assertEqual(decoded.appear_patterns[0].way, "武将獲得")

    def test_build_official_urls(self) -> None:
        _, base_data = build_official_base_data()
        lookup = build_official_lookup_tables(base_data)
        raw_row = parse_official_general_rows(base_data)[0]

        self.assertEqual(
            build_official_detail_url(raw_row),
            "https://eiketsu-taisen.net/datalist/?v=general&s=general&c=small-code",
        )
        self.assertEqual(
            build_official_image_urls(raw_row, lookup),
            {
                "card_small": "https://eiketsu-taisen.net/general/card_small/small-code.jpg",
                "card_ds": "https://eiketsu-taisen.net/general/card_ds/ds-code.jpg",
                "card_face": "https://eiketsu-taisen.net/general/avatar/face-code.png",
            },
        )


if __name__ == "__main__":
    unittest.main()
