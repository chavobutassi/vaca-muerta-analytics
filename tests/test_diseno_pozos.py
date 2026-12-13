import pandas as pd

import diseno_pozos as d


def _prod(pozo, inicio, meses, petroleo=100.0, gas=10.0, empresa="A"):
    fechas = pd.date_range(inicio, periods=meses, freq="MS")
    return pd.DataFrame({"pozo_id": pozo, "fecha": fechas.strftime("%Y-%m-%d"),
                         "petroleo_m3": petroleo, "gas_mm3": gas, "empresa_grupo": empresa,
                         "yacimiento": "Z"})


def _frac(pozo, rama=2000, etapas=30, arena=6000):
    return {"idpozo": pozo, "longitud_rama_horizontal_m": rama, "cantidad_fracturas": etapas,
            "arena_bombeada_nacional_tn": arena, "arena_bombeada_importada_tn": 0}


def test_ventana_cobertura_y_normalizacion():
    prod = pd.concat([
        _prod(9, "2020-01-01", 60),                 # fija el rango de datos; sin fractura
        _prod(1, "2022-03-01", 20),                 # comparable
        _prod(2, "2024-06-01", 7),                  # menos de 12 meses
        _prod(3, "2022-01-01", 12, gas=1000.0),     # gasífero
        _prod(4, "2022-01-01", 12),                 # rama fuera de rango
    ])
    frac = pd.DataFrame([_frac(1), _frac(1, etapas=10), _frac(2), _frac(3), _frac(4, rama=100)])
    pozos, grupos, cobertura = d.construir(prod, frac)

    assert list(pozos["pozo_id"]) == [1]
    fila = pozos.iloc[0]
    assert fila["etapas"] == 30 and fila["anio_inicio"] == 2022
    assert fila["petroleo_bbl_12m"] == round(1200 * d.M3_A_BBL)
    assert fila["bbl_por_1000m"] == round(fila["petroleo_bbl_12m"] / 2)
    assert grupos.empty                             # un solo pozo no forma grupo
    assert cobertura["pozos_comparables"] == 1
    assert cobertura["pozos_petroleo_con_12_meses"] == 2   # pozos 1 y 4


def test_pozo_que_ya_producia_al_empezar_los_datos_no_entra():
    prod = _prod(1, "2020-01-01", 24)
    assert d.primeros_meses(prod).empty


def test_descarta_disenos_implausibles():
    frac = pd.DataFrame([_frac(1), _frac(2, arena=77000), _frac(3, etapas=5, rama=3000)])
    assert list(d.preparar_fractura(frac)["pozo_id"]) == [1]


def test_comparacion_por_zona():
    pozos = pd.DataFrame({"yacimiento": ["Z"] * 16 + ["CHICA"] * 2,
                          "anio_inicio": [2020] * 8 + [2025] * 8 + [2020, 2025],
                          "bbl_por_1000m": [100.0] * 8 + [80.0] * 8 + [1.0, 1.0]})
    z = d.comparar_zonas(pozos)
    assert list(z["yacimiento"]) == ["Z"]
    assert z.iloc[0]["variacion_pct"] == -20.0
