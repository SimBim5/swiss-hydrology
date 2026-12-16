"""Robust reading of provider CSVs with explicit schema validation.

Provider CSV layouts change between releases. Instead of silently guessing, columns are matched against
documented alias patterns; if a required column cannot be matched a ``SchemaError`` lists the actual columns
so that the mapping can be updated deliberately.
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterable
from pathlib import Path

import pandas as pd


class SchemaError(ValueError):
    pass


def normalise(col: str) -> str:
    c = col.strip().lower()
    c = re.sub(r"\(.*?\)|\[.*?\]", "", c)          # drop units in brackets
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("é", "e"), ("è", "e")):
        c = c.replace(a, b)
    c = re.sub(r"[^a-z0-9]+", "_", c).strip("_")
    return c


def match_columns(columns: Iterable[str], aliases: dict[str, list[str]], required: Iterable[str]) -> dict[str, str]:
    """Map canonical names → actual column names using regex alias patterns (on normalised names)."""
    cols = list(columns)
    norm = {c: normalise(c) for c in cols}
    mapping: dict[str, str] = {}
    for canon, patterns in aliases.items():
        for pat in patterns:
            hits = [c for c, n in norm.items() if re.fullmatch(pat, n) and c not in mapping.values()]
            if hits:
                mapping[canon] = hits[0]
                break
    missing = [r for r in required if r not in mapping]
    if missing:
        raise SchemaError(f"required columns {missing} not found; available columns: {cols}")
    return mapping


def sniff_read_csv(path_or_buf, **kw) -> pd.DataFrame:
    """Read CSV with delimiter sniffing (MeteoSwiss uses ';', BFE ',') and BOM handling."""
    if isinstance(path_or_buf, (str, Path)):
        raw = Path(path_or_buf).read_bytes()
    else:
        raw = path_or_buf.read()
    text = raw.decode("utf-8-sig", errors="strict") if _is_utf8(raw) else raw.decode("latin-1")
    first = next((ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")), "")
    sep = max([",", ";", "\t"], key=first.count)
    return pd.read_csv(io.StringIO(text), sep=sep, comment=kw.pop("comment", None), **kw)


def _is_utf8(b: bytes) -> bool:
    try:
        b.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def iter_zip_csv(zip_path: Path, pattern: str = r".*\.csv$"):
    """Yield (member_name, bytes) for CSV members of a zip archive matching ``pattern``."""
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            if re.search(pattern, name, flags=re.IGNORECASE):
                yield name, zf.read(name)


def check_duplicates(df: pd.DataFrame, keys: list[str], source: str) -> pd.DataFrame:
    """Report duplicates; never drop them silently. Returns the duplicate rows (empty if none)."""
    dup = df[df.duplicated(keys, keep=False)]
    if len(dup):
        from ..utils.logging import get_logger, log_ctx
        log_ctx(get_logger("quality"), 30, "duplicates found", source=source, n=len(dup), keys=keys)
    return dup
