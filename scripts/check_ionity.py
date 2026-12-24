import json
import os
import urllib.request
from pathlib import Path

URL = "https://wf-assets.com/ionity/mapdata.json"
SNAPSHOT_PATH = Path("data/ionity_portugal.json")
REPORT_PATH = Path("report.md")


def fetch_portugal_stations() -> dict:
    req = urllib.request.Request(URL, headers={"User-Agent": "ionity-pt-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    stations = [
        s for s in data.get("LocationDetails", [])
        if str(s.get("country", "")).lower() == "portugal"
    ]
    stations.sort(key=lambda s: s["name"])
    return {s["name"]: s for s in stations}


def set_output(name: str, value: str) -> None:
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as f:
            f.write(f"{name}={value}\n")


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
    for name in sorted(current.keys() & previous.keys()):
        old, new = previous[name], current[name]
        if old.get("state") != new.get("state"):
            state_changes.append((name, old.get("state"), new.get("state"), new))
        elif old.get("connectorsTotal") != new.get("connectorsTotal"):
            connector_changes.append(
                (name, old.get("connectorsTotal"), new.get("connectorsTotal"), new)
            )

    has_changes = bool(added or removed or state_changes or connector_changes)
    set_output("has_changes", "true" if has_changes else "false")

    if not has_changes:
        print("Sem alterações nos postos IONITY em Portugal.")
        return

    lines = [
        "# Relatório IONITY Portugal",
        "",
        f"Total atual: **{len(current)}** postos (anterior: {len(previous)})",
        "",
    ]

    if added:
        lines.append("## 🆕 Novos postos")
        for s in added:
            maps = f"https://www.google.com/maps?q={s['latitude']},{s['longitude']}"
            lines.append(
                f"- **{s['name']}** — estado: `{s['state']}`, "
                f"conectores: `{s['connectorsTotal']}` ([mapa]({maps}))"
            )
        lines.append("")

    if state_changes:
        lines.append("## 🔄 Mudanças de estado")
        for name, old_st, new_st, s in state_changes:
            lines.append(
                f"- **{name}**: `{old_st}` → `{new_st}` "
                f"(conectores: `{s['connectorsTotal']}`)"
            )
        lines.append("")

    if connector_changes:
        lines.append("## ⚡ Alteração de conectores")
        for name, old_c, new_c, _ in connector_changes:
            lines.append(f"- **{name}**: `{old_c}` → `{new_c}` conectores")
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
