import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import control_fuentes as cf  # noqa: E402

# Octubre 2026, cifras oficiales en bbl/d
BASE, PROV = 707_559.0, 707_659.0


def estado(base, sec, prov):
    return cf.evaluar("2026-10", base, {"secretaria": sec, "provincia": prov})


def test_estados():
    assert estado(BASE, BASE, PROV)["estado"] == "VALIDADO"
    assert estado(BASE, BASE, None)["estado"] == "VALIDADO"
    fila = estado(BASE, BASE, PROV * 1.10)
    assert (fila["estado"], fila["fuentes_descartadas"]) == ("REVISAR", "provincia")
    assert estado(1_500.0, BASE, PROV)["estado"] == "RETENIDO"   # mes a medio cargar
    assert estado(None, BASE, None)["estado"] == "RETENIDO"      # mes ausente
    assert estado(BASE, None, None)["estado"] == "SIN CONTROL"


def _preparar(tmp_path, monkeypatch, petroleo_por_pozo):
    """Arma caché, metadata y referencia mínimas y corre main() sin red."""
    monkeypatch.chdir(tmp_path)
    for d in ("cache_csv", "output", "referencias"):
        (tmp_path / d).mkdir()
    filas = [{"idpozo": i, "anio": 2026, "mes": m, "prod_pet": petroleo_por_pozo, "provincia": "Neuquén",
              "tipo_de_recurso": "NO CONVENCIONAL", "sub_tipo_recurso": "SHALE"}
             for i in range(10) for m in (8, 9, 10)]
    filas.append({**filas[-1], "idpozo": 99, "tipo_de_recurso": "CONVENCIONAL", "prod_pet": 1e9})
    pd.DataFrame(filas).to_csv("cache_csv/prod_2026.csv", index=False)
    pd.DataFrame([{"indice_tiempo": f"2026-{m:02d}", "provincia": "Neuquén", "concepto": "Shale Oil",
                   "cantidad_m3": 10_000.0} for m in (8, 9, 10)]).to_csv(
        "cache_csv/control_secretaria.csv", index=False)
    Path("output/_metadata.json").write_text(json.dumps({"periodo_hasta": "2026-10"}))


def test_publica_si_coincide(tmp_path, monkeypatch):
    _preparar(tmp_path, monkeypatch, 1_000.0)   # 10 pozos x 1000 = 10000 m3
    assert cf.main() == 0
    assert set(pd.read_csv("docs/data/14_control_fuentes.csv")["estado"]) == {"VALIDADO"}


def test_retiene_si_falta_produccion(tmp_path, monkeypatch):
    _preparar(tmp_path, monkeypatch, 100.0)
    assert cf.main() == 2
    assert not Path("docs/data/14_control_fuentes.csv").exists()
