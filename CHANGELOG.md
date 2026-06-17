# Historial de cambios — CMVA Auditoría Pre-Radicación

## v1.0.0 — 2026-05-28
### Primera versión funcional
- Auditoría para EPS con contrato (EMSSANAR), EPS sin contrato, Aseguradora (SOAT) y ADRES
- Detección automática de archivos desde carpeta raíz (red o local)
- Soporte estructura Documentos/ + FURIPS/ y estructura legacy RIPS/ + XML/ + FURIPS/
- Clasificación de JSON por contenido cuando el nombre no incluye tipo
- Validaciones implementadas:
  - Cruce de valores entre RIPS, XML, FURIPS1, FURIPS2 y PDF
  - CUM de medicamentos en 4 fuentes (PDF, XML, RIPS, FURIPS2)
  - CUPS vs Superhomologador (1:1, 1:N, SIN_HOMOLOGACION)
  - Precios vs contrato EMSSANAR (EPS_CONTRATADA)
  - Validación FUR y SER (Aseguradora/ADRES)
- Para EPS: FURIPS deshabilitado automáticamente, sin validación de FURIPS2
- Informes en Excel, Word y TXT
- Interfaz gráfica tkinter con progreso, ETA y semáforos
