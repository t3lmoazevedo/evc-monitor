import json
import os
import re
import sys
import urllib.request
from pathlib import Path

URL = "https://iberdrola-bppulse.pt/mapa-iberdrola/api/sites.json"
SNAPSHOT_PATH = Path("data/iberdrola_bppulse_portugal.json")
REPORT_PATH = Path("report.md")


def load_raw_data() -> list:
    if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    req = urllib.request.Request(URL, headers={"User-Agent": "iberdrola-bppulse-pt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def clean_address(addr: str) -> str:
    if not addr:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<br\s*/?>", ", ", addr, flags=re.I)).strip(" ,")


def normalize(s: dict) -> dict:
    station_id = str(s.get("id_site") or s.get("codigo") or s.get("id"))
    return {
        "id": station_id,
        "code": (s.get("codigo") or "").strip(),
        "name": (s.get("nombre") or station_id).strip(),
        "city": (s.get("ciudad") or "").strip(),
        "postalCode": (s.get("cp") or "").strip(),
        "address": clean_address(s.get("direccion") or ""),
        "state": (s.get("estado") or "unknown").strip(),
        "latitude": str(s.get("lat", "")).strip(),
        "longitude": str(s.get("lng", "")).strip(),
        "connectorsTotal": int(s.get("puntos_carga") or 0),
        "spotsTotal": int(s.get("plazas_totales") or 0),
        "maxPowerKw": int(s.get("potencia_max_kw") or 0),
    }


def fetch_portugal_stations() -> dict:
    data = load_raw_data()
    stations = [
        normalize(s)
        for s in data
        if str(s.get("pais", "")).upper() == "PT"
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
    power_changes = []
    for station_id in sorted(current.keys() & previous.keys()):
        old, new = previous[station_id], current[station_id]
        if old.get("state") != new.get("state"):
            state_changes.append((new, old.get("state"), new.get("state")))
        if old.get("connectorsTotal") != new.get("connectorsTotal"):
            connector_changes.append(
                (new, old.get("connectorsTotal"), new.get("connectorsTotal"))
            )
        if old.get("maxPowerKw") != new.get("maxPowerKw"):
            power_changes.append(
                (new, old.get("maxPowerKw"), new.get("maxPowerKw"))
            )

    has_changes = bool(added or removed or state_changes or connector_changes or power_changes)
    set_output("has_changes", "true" if has_changes else "false")

    if not has_changes:
        print(f"Sem alterações nos postos Iberdrola bp pulse em Portugal ({len(current)} registos).")
        return

    lines = [
        "# Relatório Iberdrola | bp pulse Portugal",
        "",
        f"Total atual: **{len(current)}** postos (anterior: {len(previous)})",
        "",
    ]

    if added:
        lines.append("## 🆕 Novos postos")
        for s in added:
            city = f" ({s['city']})" if s.get("city") else ""
            power = f", máx: `{s['maxPowerKw']} kW`" if s.get("maxPowerKw") else ""
            code = f" [{s['code']}]" if s.get("code") else ""
            lines.append(
                f"- **{s['name']}**{city}{code} — estado: `{s['state']}`, "
                f"pontos: `{s['connectorsTotal']}`{power}{format_station_link(s)}"
            )
        lines.append("")

    if state_changes:
        lines.append("## 🔄 Mudanças de estado")
        for s, old_st, new_st in state_changes:
            lines.append(
                f"- **{s['name']}**: `{old_st}` → `{new_st}` "
                f"(pontos: `{s['connectorsTotal']}`, máx: `{s['maxPowerKw']} kW`){format_station_link(s)}"
            )
        lines.append("")

    if connector_changes:
        lines.append("## ⚡ Alteração de pontos de carregamento")
        for s, old_c, new_c in connector_changes:
            lines.append(f"- **{s['name']}**: `{old_c}` → `{new_c}` pontos")
        lines.append("")

    if power_changes:
        lines.append("## 🔋 Alteração de potência máxima")
        for s, old_p, new_p in power_changes:
            lines.append(f"- **{s['name']}**: `{old_p} kW` → `{new_p} kW`")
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
