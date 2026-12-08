# Diorama 3D (Digital Twin esquemático)

## La idea en una frase

El diorama no es una ilustración suelta: es una **segunda vista del mismo pipeline** (`docs/data/*.csv`), renderizada en Three.js/WebGL puro — cada pumpjack, tanque, torre, edificio y pico de terreno es un objeto 3D cuyo tamaño, color y ficha de datos salen de un número real, nunca inventado.

## Cómo encaja en el proyecto

```
docs/data/*.csv  ──┬──► docs/index.html        (dashboard: gráficos, tablas, Power BI)
                    └──► docs/diorama/index.html (este módulo: la misma data en 3D)
```

Un solo archivo HTML, sin build step, sin framework, sin dependencias nuevas: carga `three.min.js` + `OrbitControls.js` (UMD, globals) y el resto es JavaScript vanilla. Corre tal cual en GitHub Pages.

## Qué representa cada objeto

| Objeto | Qué dato real muestra | ¿Posición/forma real o esquemática? |
|---|---|---|
| Monolito | Resumen del reporte (% interanual, pozos activos, corte de agua, veredicto) | — (panel, no objeto físico) |
| Pumpjacks | Participación de cada operadora en el BOE acumulado | Esquemática (tamaño = dato real; ubicación en fila, no geográfica) |
| Tanques y torres (Series) | Producción mensual de petróleo y corte de agua, últimos 13 meses | Esquemática (nivel = dato real) |
| Edificios (Validación) | Las 9 reglas de calidad del registro de activos (A01–A09) y su % de cumplimiento | Esquemática (altura = dato real) |
| **Picos del terreno** | Top 10 yacimientos reales por BOE del año más reciente (`02_vm_por_yacimiento.csv`): operador principal, BOE, petróleo, pozos con producción | **Dato 100% real** · posición/altura en el terreno esquemáticas (no hay coordenadas por yacimiento en la entrega) |
| Campo de pozos satelital | Cantidad real de pozos activos en la cuenca (KPI agregado) | Esquemático (no hay coordenadas ni trayectorias públicas por pozo individual) |
| Equipo de perforación / batería / antorcha | Variación mensual de pozos activos y niveles de petróleo/agua | Genéricos, sin dato de ubicación real |
| Colinas, arbustos, estrellas | — | Puramente decorativos (ambientación) |

Esta tabla es la aplicación directa del principio que pidió el proyecto: **nunca fabricar un indicador real**. Donde no existe el dato público (coordenadas por pozo o por yacimiento), el objeto se marca como esquemático en su propia ficha al tocarlo.

## Qué se sumó en esta vuelta

- **Detalle de pumpjacks**: cabeza, contrapeso, poleas, bulones y una textura de rugosidad generada por canvas (`noiseTex`) que simula desgaste metálico — sin agregar ningún archivo de textura externo.
- **"Bloom" sin post-procesado**: el build de Three.js cargado no incluye `EffectComposer`/`UnrealBloomPass` (eso exigiría sumar dependencias). En su lugar, `glowSprite()` genera sprites con blending aditivo (baliza en cada pumpjack, llama de la antorcha) y el loop de render les anima escala/opacidad para el efecto de pulso/parpadeo.
- **Optimización de draw calls**: `mergeMeshes()` fusiona a mano, por material, las geometrías puramente decorativas (colinas, arbustos, detalle de pumpjacks) en una sola malla — sin usar `BufferGeometryUtils` (evita sumar una dependencia de `three/examples`). Resultado medido con hooks sobre `drawElements`/`drawArrays`: de ~928 a ~734 draw calls en la misma vista, mismo resultado visual, picking intacto (el picking usa una hitbox propia por objeto registrado, no las mallas visuales).
- **Capa de yacimientos reales**: nueva carga de `02_vm_por_yacimiento.csv`, agregación del top 10 por BOE del año más reciente y representación como picos distintivos en el terreno (ver tabla arriba).

## Principio de integridad de datos

Cada objeto interactivo pasa por `register(objeto, ficha, radioDeInteracción)`, que guarda la ficha de datos (`info`) en `userData` y la muestra al tocarlo. La ficha siempre distingue, en su propio texto (`note`), si lo que se ve es:
1. un **valor real** del pipeline (ej. `fmt(y.boe/1e6,2)+' M'`), o
2. una **posición/forma esquemática** elegida solo para visualizar un patrón típico de la cuenca.

Nunca se mezclan: un número que se muestra como KPI es siempre trazable a una columna de un CSV de `docs/data/`.

## Cómo correrlo / editarlo localmente

```bash
cd docs && python3 -m http.server 8911
# abrir http://localhost:8911/diorama/index.html
```

Es un único archivo (`docs/diorama/index.html`): no hay paso de build. Para verificar un cambio sin abrir el navegador a mano, se puede:

```bash
node --check extracted.js        # valida sintaxis del <script> extraído
# y/o un script Playwright headless que navegue las 5 vistas
# (Vista general, Operadoras, Series, Validación, Pozos) y capture
# errores de consola + screenshots, en desktop y mobile.
```

## Glosario mínimo

- **Draw call**: una instrucción a la GPU para dibujar una malla. Más draw calls = más trabajo por frame, independiente de qué tan potente sea la GPU.
- **Bloom**: efecto de "resplandor" alrededor de zonas muy brillantes. La versión "real" es un paso de post-procesado (`EffectComposer`); acá se imita con sprites aditivos, más liviano y sin dependencias nuevas.
- **roughnessMap**: textura que modula qué tan rugosa/pulida se ve una superficie metálica en distintos puntos, sin modelar el relieve real (eso sería un *normal map*).
- **Digital Twin esquemático**: representación 3D cuyos valores están atados a datos reales de un sistema, pero cuya geometría/posición no pretende ser un gemelo geométrico exacto (no hay planos ni coordenadas de cada activo físico).
