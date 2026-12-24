import json
import os
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://www.powerdot.eu/api/locations"
SNAPSHOT_PATH = Path("data/powerdot_portugal.json")
REPORT_PATH = Path("report.md")

ES_ADDRESS_RE = re.compile(
    r"\b(spain|españa|espana|ourense|huelva|badajoz|cáceres|caceres|zamora|salamanca|verín|verin)\b",
    re.IGNORECASE,
)


def load_raw_data() -> list:
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    req = urllib.request.Request(URL, headers={"User-Agent": "powerdot-pt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def is_in_portugal(s: dict) -> bool:
    lat = s.get("latitude")
    lon = s.get("longitude")
    if lat is None or lon is None:
        return False

    in_mainland = 36.9 <= lat <= 42.2 and -9.6 <= lon <= -6.15
    in_madeira = 32.3 <= lat <= 33.2 and -17.3 <= lon <= -16.2
    in_azores = 36.9 <= lat <= 39.8 and -31.5 <= lon <= -24.9
    if not (in_mainland or in_madeira or in_azores):
        return False

    # Excluir moradas espanholas que caem dentro da bounding box junto à fronteira
    address = s.get("address") or ""
    if ES_ADDRESS_RE.search(address):
        return False
    name = s.get("name") or ""
    if re.search(r"\b(cáceres|caceres|badajoz|ourense|huelva|spain|españa)\b", name, re.I):
        return False

    return True


def normalize(s: dict) -> dict:
    connectors = s.get("connectors") or []
    connectors_total = sum(int(c.get("count") or 0) for c in connectors)
    max_power_kw = max(
        (int(c.get("maxPowerKw") or 0) for c in connectors),
        default=0,
    )

    return {
        "id": str(s["id"]),
        "slug": s.get("slug") or "",
        "name": s.get("name") or str(s["id"]),
        "address": s.get("address") or "",
        "state": s.get("status") or "unknown",
        "latitude": str(s.get("latitude", "")),
        "longitude": str(s.get("longitude", "")),
        "connectorsTotal": connectors_total,
        "maxPowerKw": max_power_kw,
    }


def fetch_portugal_stations() -> dict:
    data = load_raw_data()
    stations = [normalize(s) for s in data if is_in_portugal(s)]
    stations.sort(key=lambda s: s["id"])
    return {s["id"]: s for s in stations}


def set_output(name: str, value: str) -> None:
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as f:
            f.write(f"{name}={value}\n")


def format_station_link(s: dict) -> str:
    lat, lon = s.get("latitude"), s.get("longitude")
    if lat and lon:
        return f" ([mapa](https://www.google.com/maps?q={lat},{lon}))"
    return ""


def main() -> None:
    current = fetch_portugal_stations()

    if not SNAPSHOT_PATH.exists():
        SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT_PATH.write_text(
            json.dumps(current, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"Snapshot inicial criado com {len(current)} postos em Portugal.")
        set_output("has_changes", "false")
        return

    previous = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

    added = [current[k] for k in sorted(current.keys() - previous.keys())]
    removed = [previous[k] for k in sorted(previous.keys() - current.keys())]

    state_changes = []
    connector_changes = []
    for station_id in sorted(current.keys() & previous.keys()):
        old, new = previous[station_id], current[station_id]
        if old.get("state") != new.get("state"):
            state_changes.append((new, old.get("state"), new.get("state")))
        elif old.get("connectorsTotal") != new.get("connectorsTotal"):
            connector_changes.append(
                (new, old.get("connectorsTotal"), new.get("connectorsTotal"))
            )

    has_changes = bool(added or removed or state_changes or connector_changes)
    set_output("has_changes", "true" if has_changes else "false")

    if not has_changes:
        print(f"Sem alterações nos postos Powerdot em Portugal ({len(current)} registos).")
        return

    lines = [
        "# Relatório Powerdot Portugal",
        "",
        f"Total atual: **{len(current)}** postos (anterior: {len(previous)})",
        "",
    ]

    if added:
        lines.append("## 🆕 Novos postos")
        for s in added:
            power = f", máx: `{s['maxPowerKw']} kW`" if s.get("maxPowerKw") else ""
            addr = f" — {s['address']}" if s.get("address") else ""
            lines.append(
                f"- **{s['name']}**{addr} — estado: `{s['state']}`, "
                f"conectores: `{s['connectorsTotal']}`{power}{format_station_link(s)}"
            )
        lines.append("")

    if state_changes:
        lines.append("## 🔄 Mudanças de estado")
        for s, old_st, new_st in state_changes:
            lines.append(
                f"- **{s['name']}**: `{old_st}` → `{new_st}` "
                f"(conectores: `{s['connectorsTotal']}`){format_station_link(s)}"
            )
        lines.append("")

    if connector_changes:
        lines.append("## ⚡ Alteração de conectores")
        for s, old_c, new_c in connector_changes:
            lines.append(f"- **{s['name']}**: `{old_c}` → `{new_c}` conectores")
        lines.append("")

    if removed:
        lines.append("## ❌ Postos removidos")
        for s in removed:
            lines.append(f"- **{s['name']}** (era `{s['state']}`)")
        lines.append("")

    report = "\n".join(lines)
    REPORT_PATH.write_text(report, encoding="utf-8")
    SNAPSHOT_PATH.write_text(
        json.dumps(current, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(report)


if __name__ == "__main__":
    main()
