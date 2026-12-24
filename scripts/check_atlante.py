import json
import os
import sys
import urllib.request
from pathlib import Path

URL = "https://map.atlante.energy/geodata.json"
SNAPSHOT_PATH = Path("data/atlante_portugal.json")
REPORT_PATH = Path("report.md")


def load_raw_data() -> list:
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    req = urllib.request.Request(URL, headers={"User-Agent": "atlante-pt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize(s: dict) -> dict:
    evses = s.get("evses") or []
    connectors_total = sum(len(e.get("connectors") or []) for e in evses)

    max_power_w = 0
    for e in evses:
        for c in e.get("connectors") or []:
            p = c.get("max_electric_power") or 0
            if isinstance(p, (int, float)) and p > max_power_w:
                max_power_w = p

    coords = s.get("coordinates") or {}
    lat = s.get("latitude") if s.get("latitude") is not None else coords.get("latitude")
    lon = s.get("longitude") if s.get("longitude") is not None else coords.get("longitude")
    status = s.get("site_status") or "ONLINE"

    return {
        "id": s["id"],
        "name": s.get("name") or s["id"],
        "country": s.get("country"),
        "state": status,
        "city": s.get("city") or s.get("province") or "",
        "street": s.get("street") or "",
        "latitude": str(lat) if lat is not None else "",
        "longitude": str(lon) if lon is not None else "",
        "connectorsTotal": connectors_total,
        "maxPowerKw": round(max_power_w / 1000) if max_power_w else 0,
        "commissioningForecast": s.get("commissioning_date_forecast") or "",
    }


def fetch_portugal_stations() -> dict:
    data = load_raw_data()
    stations = [
        normalize(s)
        for s in data
        if str(s.get("country", "")).upper() in ("PT", "PRT")
    ]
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
        print(f"Sem alterações nos postos Atlante em Portugal ({len(current)} registos).")
        return

    lines = [
        "# Relatório Atlante Portugal",
        "",
        f"Total atual: **{len(current)}** postos (anterior: {len(previous)})",
        "",
    ]

    if added:
        lines.append("## 🆕 Novos postos")
        for s in added:
            city = f" ({s['city']})" if s.get("city") else ""
            power = f", máx: `{s['maxPowerKw']} kW`" if s.get("maxPowerKw") else ""
            lines.append(
                f"- **{s['name']}**{city} — estado: `{s['state']}`, "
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
            city = f" ({s['city']})" if s.get("city") else ""
            lines.append(f"- **{s['name']}**{city} (era `{s['state']}`)")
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
