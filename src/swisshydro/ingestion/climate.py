"""Climate scenario discovery (CH2025 / CH2018) on the FSDI STAC API.

Scenario collections are discovered by keyword on the public STAC root instead of hardcoding collection IDs.
Delta-change factors are derived from the ingested data in ``swisshydro.scenarios.delta`` – no projection
numbers are typed into this repository.
"""

from __future__ import annotations

import re

from ..config import get_settings
from .base import client


def discover_scenario_collections(pattern: str = r"(ch2025|ch2018|climate.?scenario|klimaszenari)") -> list[dict]:
    root = get_settings().sources["meteoswiss_stac_root"]["url"]
    out, url = [], root
    while url:
        page = client().get_json(url)
        for c in page.get("collections", []):
            text = " ".join(str(c.get(k, "")) for k in ("id", "title", "description"))
            if re.search(pattern, text, re.I):
                out.append({"id": c["id"], "title": c.get("title"), "license": c.get("license"),
                            "extent": c.get("extent"), "href": next((lk["href"] for lk in c.get("links", [])
                                                                       if lk.get("rel") == "self"), None)})
        url = next((lk["href"] for lk in page.get("links", []) if lk.get("rel") == "next"), None)
    return out
