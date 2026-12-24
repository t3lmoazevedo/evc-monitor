import json
import os
import sys
import urllib.request
from pathlib import Path

URL = "https://supercharge.info/service/supercharge/allSites"
SNAPSHOT_PATH = Path("data/tesla_supercharger_portugal.json")
REPORT_PATH = Path("report.md")


def load_raw_data() -> list:
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    req = urllib.request.Request(URL, headers={"User-Agent": "tesla-sc-pt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize(s: dict) -> dict:
    addr = s.get("address") or {}
    gps = s.get("gps") or {}
    return {
        "id": str(s["id"]),
        "locationId": str(s.get("locationId") or ""),
        "name": (s.get("name") or str(s["id"])).strip(),
        "state": (s.get("status") or "UNKNOWN").strip(),
        "city": (addr.get("city") or "").strip(),
        "street": (addr.get("street") or "").strip(),
        "zip": (addr.get("zip") or "").strip(),
        "latitude": str(gps.get("latitude", "")),
        "longitude": str(gps.get("longitude", "")),
        "stallCount": int(s.get("stallCount") or 0),
        "powerKilowatt": int(s.get("powerKilowatt") or 0),
        "otherEVs": bool(s.get("otherEVs")),
    }


def fetch_portugal_stations() -> dict:
    data = load_raw_data()
    stations = [
        normalize(s)
        for s in data
        if str((s.get("address") or {}).get("country", "")).strip().lower() == "portugal"
    ]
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

    state_changes = []
    stall_changes = []
    power_changes = []
    other_ev_changes = []
    for station_id in sorted(current.keys() & previous.keys()):
        old, new = previous[station_id], current[station_id]
        if old.get("state") != new.get("state"):
            state_changes.append((new, old.get("state"), new.get("state")))
        if old.get("stallCount") != new.get("stallCount"):
            stall_changes.append((new, old.get("stallCount"), new.get("stallCount")))
        if old.get("powerKilowatt") != new.get("powerKilowatt"):
            power_changes.append((new, old.get("powerKilowatt"), new.get("powerKilowatt")))
        if old.get("otherEVs") != new.get("otherEVs"):
            other_ev_changes.append((new, old.get("otherEVs"), new.get("otherEVs")))

    has_changes = bool(
        added or removed or state_changes or stall_changes or power_changes or other_ev_changes
    )
    set_output("has_changes", "true" if has_changes else "false")

    if not has_changes:
        print(f"Sem alterações nos Superchargers Tesla em Portugal ({len(current)} registos).")
        return

    lines = [
        "# Relatório Tesla Supercharger Portugal",
        "",
        f"Total atual: **{len(current)}** postos (anterior: {len(previous)})",
        "",
    ]

    if added:
        lines.append("## 🆕 Novos postos")
        for s in added:
            other = "sim" if s.get("otherEVs") else "não"
            lines.append(
                f"- **{s['name']}** — estado: `{s['state']}`, "
                f"stalls: `{s['stallCount']}`, máx: `{s['powerKilowatt']} kW`, "
                f"outros EVs: `{other}`{format_station_link(s)}"
            )
        lines.append("")

    if state_changes:
        lines.append("## 🔄 Mudanças de estado")
        for s, old_st, new_st in state_changes:
            lines.append(
                f"- **{s['name']}**: `{old_st}` → `{new_st}` "
                f"(stalls: `{s['stallCount']}`, máx: `{s['powerKilowatt']} kW`){format_station_link(s)}"
            )
        lines.append("")

    if stall_changes:
        lines.append("## ⚡ Alteração de stalls")
        for s, old_c, new_c in stall_changes:
            lines.append(f"- **{s['name']}**: `{old_c}` → `{new_c}` stalls")
        lines.append("")

    if power_changes:
        lines.append("## 🔋 Alteração de potência máxima")
        for s, old_p, new_p in power_changes:
            lines.append(f"- **{s['name']}**: `{old_p} kW` → `{new_p} kW`")
        lines.append("")

    if other_ev_changes:
        lines.append("## 🚗 Acesso a outros EVs")
        for s, old_v, new_v in other_ev_changes:
            old_lbl = "sim" if old_v else "não"
            new_lbl = "sim" if new_v else "não"
            lines.append(f"- **{s['name']}**: `{old_lbl}` → `{new_lbl}`")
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
