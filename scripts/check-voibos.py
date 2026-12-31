"""Opt-in single-site Voibos connectivity check, using a fictitious Linz example."""

import json
from pathlib import Path

import requests

URL = "https://voibos.rechenraum.com/voibos/voibos"
Path("data/voibos-smoke").mkdir(parents=True, exist_ok=True)
for name in ("hoehenservice", "sonnengang"):
    params = {"name": name, "Koordinate": "14.2858,48.3069", "CRS": 4326}
    if name == "sonnengang":
        params.update(H=8, Output="JSONDownload")
    response = requests.get(URL, params=params, timeout=(10, 90))
    response.raise_for_status()
    value = response.json()
    Path(f"data/voibos-smoke/{name}.json").write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(name, {k: v for k, v in value.items() if k != "horizont"})
    if "horizont" in value:
        print("Horizon samples:", len(value["horizont"]), value["horizont"][:2])
