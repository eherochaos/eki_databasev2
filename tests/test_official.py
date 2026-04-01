from __future__ import annotations

import io
import unittest
import urllib.error
from unittest.mock import patch

from apps.crawler.official import fetch_official_base_payload


class OfficialFetchTestCase(unittest.TestCase):
    def test_fetch_official_base_payload_retries_transient_errors(self) -> None:
        payload = '{"status":"ok"}'
        stats: dict[str, int] = {}

        class FakeResponse(io.BytesIO):
            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *_: object) -> None:
                self.close()

        with patch(
            "apps.crawler.official.urllib.request.urlopen",
            side_effect=[
                urllib.error.URLError("temporary"),
                FakeResponse(payload.encode("utf-8")),
            ],
        ):
            body_text, parsed = fetch_official_base_payload(
                stats=stats,
                sleep_fn=lambda _: None,
            )

        self.assertEqual(body_text, payload)
        self.assertEqual(parsed, {"status": "ok"})
        self.assertEqual(stats["attempt_count"], 2)
        self.assertEqual(stats["retry_count"], 1)


if __name__ == "__main__":
    unittest.main()
