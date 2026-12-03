# Validación BIM sobre un modelo real externo (no es Vaca Muerta)

Esta carpeta **no contiene datos de Vaca Muerta ni de ninguna empresa del sector**.
Es una prueba aparte: correr la misma lógica de validación de `bim_validacion.py`
sobre un modelo IFC **real**, exportado por un software comercial, en vez del
modelo sintético con errores sembrados que usa el módulo principal.

## Por qué existe

El validador de Vaca Muerta Analytics usa un property set propio
(`Pset_Activo_VM`) pensado para activos de superficie de oil & gas. No hay
ningún modelo BIM público de una instalación de Vaca Muerta para probarlo
contra datos reales. En lugar de inventar más datos sintéticos, esta carpeta
toma un modelo real de **otra industria** (de uso público) para comprobar que
la lógica de validación —tags, duplicados, propiedades obligatorias,
cantidades, ubicación espacial— generaliza a un IFC real, con los errores
y faltantes que trae un modelo exportado de verdad, y no solo a los errores
que uno mismo sembró.

## El modelo

`modelo/SampleBuilding.ifc`: edificio de estructura metálica/hormigón
(vigas, columnas, losas, fundaciones), schema IFC4, 1221 elementos.
Fuente: [viktor-platform/ifc-sample-models](https://github.com/viktor-platform/ifc-sample-models)
(GitHub, de acceso público). No tiene ninguna relación con Vaca Muerta ni con
instalaciones de oil & gas.

## Reglas aplicadas

Adaptadas de las R01–R07 del módulo principal a los property sets
**estándar** de IFC (`Pset_BeamCommon`, `Qto_SlabBaseQuantities`, etc.), ya
que este modelo no usa `Pset_Activo_VM`:

| Regla | Qué chequea |
|---|---|
| R01 | Tag IFC obligatorio |
| R02 | GlobalId único (integridad del archivo) |
| R03 | Tag único dentro de su clase IFC |
| R04 | Property set "Common" de su tipo presente y con su campo clave cargado |
| R05 | Cantidad base (largo/área/volumen) mayor a cero |
| R06 | Elemento asignado a un piso (`IfcBuildingStorey`) |

## Resultado de la última corrida

1221 elementos evaluados, 1122 sin observaciones. Las fallas reales encontradas
(no sembradas): 86 elementos sin su propiedad clave cargada (`LoadBearing` /
`IsExternal`) y 13 con cantidad base en cero o sin calcular — típico de un
modelo exportado de Revit donde no todos los elementos reciben su ficha de
propiedades completa.

## Cómo correrlo

```bash
cd validacion_modelo_real
pip install ifcopenshell pandas
python validar_modelo_real.py
```

Salida en `output/` (no se copia a `docs/data/`, porque no es Vaca Muerta y
no debe mezclarse con el dashboard público).
