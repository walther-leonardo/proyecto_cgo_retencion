# Progreso de implementación

## Plan inicial

1. Adaptar autenticación delegada y lecturas de Microsoft Graph del proyecto de demanda al acceso de solo lectura. Validar los tres archivos en memoria y documentar coberturas.
2. Construir una base canónica de órdenes, visitas y secuencias. Implementar oportunidades, cohortes y movimientos mensuales con pruebas de frontera.
3. Implementar pronóstico, lealtad y comparaciones de 2026. Documentar parámetros y reglas de elegibilidad.
4. Generar el Excel en español, reconciliar sus bases y gráficos y reabrir el archivo real. Registrar hallazgos y limitaciones verificadas.

Se revisaron D01–D48, el brief y el checkout de referencia `1844b4f`. Se adaptarán la consolidación anclada, el registro representativo, las referencias de ciclo y el flujo MSAL de la base anterior. La configuración local de demanda contiene `TENANT_ID` y `CLIENT_ID`. Se verificará la lectura con alcance delegado `Sites.Read.All`. El alcance de escritura del cliente anterior queda fuera de esta implementación.

## Lectura real y pruebas

- Conexión de solo lectura verificada con Microsoft Graph. Se cargaron 6,015 filas de Retail, 73,449 de Taller y 72,405 de Clientes.
- Taller está fechado entre 2021-02-08 y 2026-12-27. Retail contiene fechas posteriores al corte de Taller, incluido 2027. El parque y la proyección de nuevas altas aplican el corte observado. Se preservan las fechas crudas de Q1 2025 y se prepara una comparación desde abril.
- Auditoría inicial de Taller: 1,545 filas duplicadas exactas, 699 sin VIN utilizable, 59 sin fecha interpretable, 163 filas preventivas sin hito válido y 213 filas anteriores a la entrega registrada. Las categorías pueden solaparse.
- Implementadas las tablas y verificaciones automatizadas. Ocho pruebas aisladas pasan, incluida la reapertura de un Excel de prueba con seis gráficos. La ejecución final con datos reales está en curso.
- Pendiente decisión de Walther sobre la mejora del retorno preventivo en puntos porcentuales. El Excel marcará el escenario mejorado como pendiente de aprobación mientras el valor esté vacío.

## Validación de equivalencia y decisión de escenario

- Consolidación anterior y nueva sobre las mismas órdenes preventivas con hito interpretable: 36,012 visitas en cada motor y cero diferencias de ancla. El nuevo histórico incluye 36,155 visitas preventivas al incorporar los preventivos sin hito válido. Se mantuvo el cambio de seis a doce meses para Snowball según D23–D24.
- Taller contiene órdenes en todos los meses interiores. Una entrega tiene fecha posterior al corte. Se excluyeron 686 documentos incompatibles tras normalizar nombres y se validó el vínculo de 40,364 visitas con el maestro. Las comprobaciones preservan únicamente conteos agregados.
- Walther aprobó +5 puntos porcentuales sobre la probabilidad histórica de retorno regular. Se aplicó en config.json y se separaron reactivaciones preventivas de otras recuperaciones de oportunidades vencidas.
- Ocho pruebas aprobadas en pandas 3.0.5. Excel de escritorio abrió el libro inicial en modo lectura y renderizó seis gráficos. Se corrigió la disposición de ejes y etiquetas y se volvieron a revisar los seis gráficos con los datos reales de la base anual.

## Entrega validada

- Informe final local `output/Retencion_CGO_20261229_050926.xlsx`. Corte de Taller 2026-12-27. Se verificaron 41 hojas, seis gráficos nativos renderizados en Excel, 17 conciliaciones sin diferencias y cuatro trazas reales de reglas de mantenimiento sin exponer VIN. Las ocho pruebas automatizadas pasan.
- El período 2026-01-01 a 2026-12-27 tuvo 12,843 visitas comerciales (+11.1%) y 8,172 preventivas (+6.3%) frente a las mismas fechas de 2025. La retención fue 57.3% (3,871 de 6,755 oportunidades maduras), +1.23 pp frente a 2025 y −0.26 pp en la sensibilidad desde abril. El cambio de signo limita las conclusiones sobre la mejora interanual.
- Proyección enero a diciembre de 2027: 9,740.33 oportunidades teóricas de calendario, 6,047.35 servicios en el escenario base y 6,719.30 con la mejora aprobada de +5 pp. En la prueba retrospectiva de junio a noviembre de 2026, el escenario base subestimó el volumen acumulado en 17.82% y registró un error absoluto ponderado de 27.57%. Es una limitación de la planificación por escenario.
- No se realizaron commits ni push. Los archivos fuente permanecieron en memoria, y la caché de sesión y el Excel están ignorados por Git.

## Fase 2 · Historia del parque

- Se incorporaron D49–D55 y el brief desde la revisión remota `25a41be`. La ruta de generación sigue siendo `python main.py` con las dependencias existentes.
- Auditoría directa del Excel de Taller antes de filtrar: GLORY, 2 filas de 1 VIN. MDX, 10 filas de 1 VIN. Ninguno presentó evidencia de modelo válido. Se observaron 716 filas ODYSSET y 82 ODYSSEY para normalizar a ODISSEY.
- La ejecución en curso conserva la cobertura cruda de Taller (2021-02-08 a 2026-12-27). Tras la depuración registra 52,784 visitas de taller y 36,147 preventivas, 10 y 8 menos que en la fase 1. Se conservará el informe anterior.
- Se agregó la primera hoja Historia del parque, cuadros comparables, mapas de cohortes e hitos, composición y cascadas de los cinco ámbitos, y gráficos de escenarios, componentes y demanda. Las lecturas se forman con las mismas bases numéricas de los gráficos. Se mantienen las tablas anteriores y los seis gráficos históricos originales.
- Pasaron 14 pruebas automatizadas. Se está generando el Excel real y queda pendiente su revisión visual en Excel y la conciliación final de los resultados publicados.

## Punto de reanudación · Fase 2

- Se generó `output/Retencion_CGO_20261229_063250.xlsx` con SharePoint real y corte 2026-12-27. Se compararon sus tablas clave con la versión de revisión y coincidieron. Pasaron 14 pruebas y 17 conciliaciones. Excel abrió el archivo final en solo lectura y renderizó 43 gráficos en 95 hojas.
- La primera revisión visual cubrió Historia del parque. Se regeneró con líneas sin suavizado, rótulos enteros en la cascada y una lectura más explícita para postventa. La verificación visual de todas las bandas renderizadas de la versión final queda pendiente al retomar. Esta PC conserva los archivos temporales bajo `output/.qa_fase2/`. En otra PC se puede reproducir el Excel con `python main.py` y acceso delegado de solo lectura a SharePoint.
- En 2026 hubo 12,841 visitas de taller (+11.10%) y 8,170 preventivas (+6.34%) frente al intervalo equivalente de 2025. El retorno de 3,871 de 6,754 oportunidades maduras equivale a 57.31%. Variación de +1.22 pp frente a 2025 y −0.29 pp desde abril por la sensibilidad a SAP. CRV mejoró +1.89 pp y HRV retrocedió −0.74 pp aunque aumentaron sus visitas preventivas 7.40%.
- La proyección recalculada da 9,737.58 oportunidades de calendario, 6,046.22 servicios base y 6,718.00 con la mejora de +5 pp. La base subestimó 17.82% en la prueba retrospectiva, con error absoluto ponderado de 27.55%. CIVIC se muestra individualmente por su 5.22% del parque observado.
- Reanudar desde la rama `feature/excel-storytelling`. Mantener el Excel y la caché fuera de Git. El informe de fase 1 sigue disponible localmente. Cuando concluya la revisión visual, conservar la edición final de fase 2 y retirar solo el intermedio de revisión y sus renderizados.

## Cierre visual · Fase 2

- Se revisaron las 23 bandas renderizadas en Excel de la edición final, incluida la primera hoja Historia del parque. Los 43 gráficos, sus títulos, ejes, rótulos y notas se comprobaron visualmente. Las cascadas muestran cantidades enteras y signo negativo para las bajas. Las notas distinguen el retorno de las visitas y advierten sobre SAP, madurez y alcance del pronóstico.
- Se volvió a comprobar la integridad del libro y se confirmaron 95 hojas y 17 conciliaciones sin diferencias. Pasaron las 14 pruebas automatizadas. No fue necesario regenerar el archivo ni releer SharePoint.
- Se conservan `output/Retencion_CGO_20261229_063250.xlsx` como entrega final de fase 2 y `output/Retencion_CGO_20261229_050926.xlsx` como informe de fase 1. Se retiraron únicamente el intermedio de revisión y sus renderizados. El libro y la caché siguen fuera de Git.

## Mejora · Historia preventiva por kilometraje nominal

- Se incorporan cinco secciones de gráficos, para TOTAL, CRV, WRV, HRV y PILOT. Cada una presenta composición mensual y anual en cantidades y porcentajes, variación interanual mensual y comparación de 2026 con períodos equivalentes de años anteriores.
- La unidad es una visita analítica de Base preventiva. Se conserva Sin hito en los totales y denominadores. Los gráficos agrupan de 45K en adelante para dar espacio a las leyendas. Las tablas mensuales, anuales y de variación conservan los 32 hitos de 1K a 170K por separado.
- La comparación mensual respeta el día de corte. La anual de 2026 reutiliza los intervalos y controles de cobertura existentes, incluida la sensibilidad desde abril frente a 2025. Los períodos parciales se indican y se conserva la advertencia SAP de Q1 2025. Las notas separan volumen de retención y reportan cantidades, tasas de variación y cambios de participación.
- Pasaron 15 pruebas. La ejecución real de solo lectura de SharePoint confirmó 36,147 visitas preventivas entre 2021-02-08 y 2026-12-27. El libro se está guardando y reabriendo antes de la revisión visual.

- Entrega validada `output/Retencion_CGO_20261229_075725.xlsx`. Se abrieron 123 hojas y se revisaron en Excel las 15 bandas de los 30 gráficos nuevos. Se comprobaron los vínculos y las series de los 73 gráficos del libro. Las barras que descienden conservan el color de su serie.
- La auditoría cotejó individualmente los totales de hito de las vistas mensual y anual con la base de 36,147 visitas. Hubo 150 visitas sin hito identificado. Se verificó que la composición suma 100% donde hay visitas y que los intervalos equivalentes coinciden con la comparación principal.
- En el período al 27 de diciembre, el parque pasó de 7,683 a 8,170 visitas preventivas (+6.34%). El hito 5K bajó de 1,085 a 899 (−186, −17.14%, −3.12 pp de participación). El hito 25K subió de 551 a 659 (+108, +19.60%, +0.89 pp). Desde abril se mantienen las direcciones, con −152 en 5K y +65 en 25K.
- En WRV el 5K cayó de 279 a 107 visitas. En ese mismo comparativo la retención global de WRV aumentó 1.25 pp, sobre oportunidades maduras. Las 15 pruebas y las 17 conciliaciones pasaron. Se conservan los informes de entregas anteriores y se retira solo el borrador de esta mejora.
