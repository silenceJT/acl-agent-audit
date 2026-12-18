from datetime import date
from pathlib import Path

import pytest

from acl_audit.review_pack import DEFAULT_IDS, build_pack


def test_default_pack_builds(tmp_path: Path) -> None:
    out = tmp_path / "pack.html"
    n = build_pack(Path("scenarios"), out, today=date(2026, 12, 18))
    text = out.read_text(encoding="utf-8")
    assert n == len(DEFAULT_IDS)
    assert text.count('<section class="card">') == n
    assert "<script" not in text
    assert "Approve with changes" in text


def test_unknown_id_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ACL-X-999"):
        build_pack(Path("scenarios"), tmp_path / "p.html", ["ACL-X-999"])
