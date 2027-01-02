# EVC Monitor Portugal

Monitorização automática diária consolidada de postos de carregamento de veículos elétricos em **Portugal**, utilizando **GitHub Actions** acionada por um **Cloudflare Worker** (`evc-monitor-cron`).

## Redes monitorizadas

| Rede | Script | Snapshot | Fonte |
| :--- | :--- | :--- | :--- |
| **IONITY** | [`scripts/check_ionity.py`](scripts/check_ionity.py) | [`data/ionity_portugal.json`](data/ionity_portugal.json) | `wf-assets.com/ionity/mapdata.json` |
| **Atlante** | [`scripts/check_atlante.py`](scripts/check_atlante.py) | [`data/atlante_portugal.json`](data/atlante_portugal.json) | `map.atlante.energy/geodata.json` |
| **Powerdot** | [`scripts/check_powerdot.py`](scripts/check_powerdot.py) | [`data/powerdot_portugal.json`](data/powerdot_portugal.json) | `powerdot.eu/api/locations` |
| **WOWPlug** | [`scripts/check_wowplug.py`](scripts/check_wowplug.py) | [`data/wowplug_portugal.json`](data/wowplug_portugal.json) | `api.wowplug.com/map.json.php` |
| **Iberdrola \| bp pulse** | [`scripts/check_iberdrola_bppulse.py`](scripts/check_iberdrola_bppulse.py) | [`data/iberdrola_bppulse_portugal.json`](data/iberdrola_bppulse_portugal.json) | `iberdrola-bppulse.pt/mapa-iberdrola/api/sites.json` |
| **Tesla Supercharger** | [`scripts/check_tesla_supercharger.py`](scripts/check_tesla_supercharger.py) | [`data/tesla_supercharger_portugal.json`](data/tesla_supercharger_portugal.json) | `supercharge.info/service/supercharge/allSites` |

## Como funciona

O workflow [`.github/workflows/monitor-evc.yml`](.github/workflows/monitor-evc.yml) é disparado todos os dias às **05:43 UTC** via `workflow_dispatch` pelo Cloudflare Worker `evc-monitor-cron` (evitando atrasos do `schedule` nativo do GitHub Actions). Também permite execução manual em **Actions → EVC Monitor Portugal → Run workflow**:

1. Verifica cada uma das 6 redes de forma independente (se uma falhar temporariamente, as outras continuam).
2. Deteta **novos postos**, **mudanças de estado**, **alterações de conectores** e **remoções** em Portugal.
3. Atualiza os snapshots em `data/` e guarda os relatórios em `reports/YYYY-MM-DD <operador>.md`.
4. Abre uma **Issue no GitHub** por cada rede com alterações detetadas (basta ativar **Watch → Custom → Issues** neste repositório para receber alertas por email).
5. Faz **um único commit** diário com todas as alterações.
