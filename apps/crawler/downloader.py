from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any

import json


def compute_text_hash(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


def compute_json_hash(payload: Any) -> str:
    text = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return compute_text_hash(text)


def save_text_snapshot(
    raw_dir: Path,
    *,
    source: str,
    scope: str,
    run_id: str,
    content: str,
    suffix: str,
    card_code: str | None = None,
) -> tuple[str, str]:
    body_hash = compute_text_hash(content)
    target_dir = raw_dir / source / scope
    target_dir.mkdir(parents=True, exist_ok=True)

    file_name = _build_snapshot_file_name(
        run_id=run_id,
        scope=scope,
        suffix=suffix,
        body_hash=body_hash,
        card_code=card_code,
    )
    file_path = target_dir / file_name
    file_path.write_text(content, encoding="utf-8")
    relative_path = file_path.relative_to(raw_dir).as_posix()
    return relative_path, body_hash


def _build_snapshot_file_name(
    *,
    run_id: str,
    scope: str,
    suffix: str,
    body_hash: str,
    card_code: str | None,
) -> str:
    if card_code:
        card_hash = sha256(card_code.encode("utf-8")).hexdigest()[:10]
        prefix = f"{scope}_{card_hash}"
    else:
        prefix = scope
    return f"{run_id}_{prefix}_{body_hash[:12]}{suffix}"
