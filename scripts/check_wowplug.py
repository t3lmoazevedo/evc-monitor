import json
import os
import sys
import urllib.request
from pathlib import Path

URL = "https://api.wowplug.com/map.json.php?b=1&c=w"
SNAPSHOT_PATH = Path("data/wowplug_portugal.json")
REPORT_PATH = Path("report.md")


def load_raw_data() -> list:
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    req = urllib.request.Request(URL, headers={"User-Agent": "wowplug-pt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def is_in_portugal(s: dict) -> bool:
    try:
        lat = float(s.get("latitude"))
        lon = float(s.get("longitude"))
    except (TypeError, ValueError):
        return False

    in_mainland = 36.9 <= lat <= 42.2 and -9.6 <= lon <= -6.15
    in_madeira = 32.3 <= lat <= 33.2 and -17.3 <= lon <= -16.2
    in_azores = 36.9 <= lat <= 39.8 and -31.5 <= lon <= -24.9
    return in_mainland or in_madeira or in_azores


def normalize(s: dict) -> dict:
    return {
        "id": str(s["id"]),
        "name": (s.get("name") or str(s["id"])).strip(),
        "city": (s.get("city") or "").strip(),
        "latitude": str(s.get("latitude", "")).strip(),
        "longitude": str(s.get("longitude", "")).strip(),
    }


def fetch_portugal_stations() -> dict:
    data = load_raw_data()
    stations = [normalize(s) for s in data if is_in_portugal(s)]
    stations.sort(key=lambda s: int(s["id"]) if s["id"].isdigit() else s["id"])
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

    renamed = []
    for station_id in sorted(current.keys() & previous.keys()):
        old, new = previous[station_id], current[station_id]
        if old.get("name") != new.get("name"):
            renamed.append((new, old.get("name"), new.get("name")))

    has_changes = bool(added or removed or renamed)
    set_output("has_changes", "true" if has_changes else "false")

    if not has_changes:
        print(f"Sem alterações nos postos WOWPlug em Portugal ({len(current)} registos).")
        return

    lines = [
        "# Relatório WOWPlug Portugal",
        "",
        f"Total atual: **{len(current)}** postos (anterior: {len(previous)})",
        "",
    ]

    if added:
        lines.append("## 🆕 Novos postos")
        for s in added:
            city = f" ({s['city']})" if s.get("city") else ""
            lines.append(f"- **{s['name']}**{city}{format_station_link(s)}")
        lines.append("")

    if renamed:
        lines.append("## ✏️ Postos renomeados")
        for s, old_name, new_name in renamed:
            city = f" ({s['city']})" if s.get("city") else ""
            lines.append(
                f"- `{old_name}` → **{new_name}**{city}{format_station_link(s)}"
            )
        lines.append("")

    if removed:
        lines.append("## ❌ Postos removidos")
        for s in removed:
            city = f" ({s['city']})" if s.get("city") else ""
            lines.append(f"- **{s['name']}**{city}")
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
