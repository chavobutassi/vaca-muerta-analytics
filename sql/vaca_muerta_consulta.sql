-- Vaca Muerta: producción de petróleo por empresa en 2025 (PostgreSQL)
-- Datos: docs/data/01_vm_produccion_mensual.csv (ejecutar desde la raíz del repo con psql)
DROP TABLE IF EXISTS produccion_mensual;
CREATE TABLE produccion_mensual (
    anio_mes TEXT, anio INT, mes INT, empresa_grupo TEXT,
    petroleo_m3 NUMERIC, gas_mm3 NUMERIC, agua_m3 NUMERIC, boe NUMERIC, pozos_activos INT
);
\copy produccion_mensual FROM 'docs/data/01_vm_produccion_mensual.csv' WITH (FORMAT csv, HEADER true)

SELECT empresa_grupo AS empresa,
  ROUND(SUM(petroleo_m3) / 1e6, 2) AS mm_m3,
  ROUND(100 * SUM(petroleo_m3)
    / SUM(SUM(petroleo_m3)) OVER (), 1) AS pct
FROM produccion_mensual
WHERE anio = 2025
GROUP BY empresa_grupo
ORDER BY mm_m3 DESC
LIMIT 5;
