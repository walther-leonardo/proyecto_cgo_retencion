# CGO Retención

Analiza la historia de Retail, Taller y Clientes desde SharePoint. Genera un Excel en español para revisar el parque PANA y NOPANA, la retención por modelo e hito nominal, el Snowball, la lealtad y la demanda preventiva.

## Instalación y ejecución

Ejecute la instalación desde la raíz del proyecto en PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

En macOS o Linux, active el entorno con `source .venv/bin/activate`. La ejecución acepta las dependencias de un entorno ya instalado si cumple `requirements.txt`.

El informe verificado se guarda en `output/Retencion_CGO_AAAAMMDD_HHMMSS.xlsx`. Los tres Excel fuente se leen en memoria. El informe y sus bases internas por VIN se guardan localmente y contienen información comercial confidencial.

## Acceso a SharePoint

Configure `TENANT_ID` y `CLIENT_ID` en el entorno o en el archivo local `.env`. Si existe el checkout hermano `proyecto_cgo_demanda`, el programa puede leer su `.env` y reutilizar su sesión MSAL. Las variables opcionales `CGO_ENV_FILE` y `CGO_TOKEN_CACHE` indican otras rutas locales. Si la caché tiene varias cuentas, `CGO_ACCOUNT` selecciona el usuario. El proyecto guarda las renovaciones únicamente en su caché local ignorada por Git.

La aplicación pública de Microsoft Entra usa el permiso delegado `Sites.Read.All`. La cuenta debe tener acceso de lectura al sitio `INTELIGENCIACOMERCIAL` y a la biblioteca `Documentos`. Puede verificar el acceso o iniciar sesión en el navegador con Microsoft.

```powershell
python main.py --verify-sources
python main.py --verify-sources --login
```

La verificación confirma la lectura de `retail.xlsx`, `taller.xlsx` y `clientes.xlsx` y muestra conteos, cobertura y calidad. Si Microsoft Graph devuelve HTTP 403, el administrador de la aplicación puede comprobar el consentimiento delegado y el acceso de la cuenta al sitio. Configure valores en el equipo y mantenga las credenciales y la caché fuera de Git.

## Parámetros

Edite [config.json](config.json) o ejecute `python main.py --config local/analisis.json`.

| Parámetro | Valor inicial |
| --- | --- |
| `meses_pronostico` | 12 meses desde el mes siguiente al corte observado de Taller |
| `meses_calibracion` | 24 meses de oportunidades maduras antes de recurrir a referencias históricas |
| `ventana_retorno_dias` | 90 días desde el vencimiento esperado |
| `meses_actividad` | 12 meses previos para actividad de vehículos y clientes |
| `muestra_minima` | 30 observaciones antes de marcar muestra pequeña |
| `umbral_modelo_visual` | 5 % de las visitas preventivas del último año completo comparable o del parque observado. CRV, WRV, HRV y PILOT se muestran siempre |
| `mejora_retorno_pp` | 5 puntos porcentuales aprobados para el escenario mejorado |
| `probabilidad_recuperacion` | Estimación histórica si hay evidencia. Admite una probabilidad aprobada entre 0 y 1 |
| `fecha_inicio_pronostico` | Puede fijarse al primer día de un mes posterior al corte en formato AAAA-MM-DD |
| `plan_retail` | CSV opcional con `mes,modelo,entregas`. Un mes sin fila del plan queda fuera del volumen planificado |
| `eventos` | CSV opcional con `fecha,evento` y las columnas opcionales `sede,notas` |

Guarde los insumos opcionales confidenciales bajo `local/`. El pronóstico usa cantidades agregadas para las altas futuras. La proyección teórica sigue la política por calendario. La esperada usa retornos observados y probabilidades condicionales. El escenario mejorado requiere una entrada explícita.

## Validación

```powershell
python -m unittest discover -s tests -v
```

**Historia del parque** abre el informe con la composición, la evolución del stock activo, la retención, la comparación de 2026 y el pronóstico. Las secciones incluyen enlaces a las bases de cada gráfico. Las tablas detalladas y los seis gráficos originales de asistencia permanecen disponibles.

En la ingestión se unifican variantes de los modelos prioritarios y ODISSEY. Se excluyen GLORY y MDX del universo analítico en ambas fuentes. **Calidad de fuentes** registra el ajuste y **Cobertura** distingue el intervalo de origen del intervalo con filas utilizables tras el filtro. Si un VIN presenta etiquetas contradictorias y la evidencia es insuficiente, se solicita validar el modelo antes de generar el informe.

La ejecución revisa reconciliaciones de visitas, ventanas de retención, movimientos del parque y proyección. Al guardar, vuelve a abrir el Excel y comprueba las bases, los rangos, las familias de gráficos nativos y las interpretaciones. **Prueba retrospectiva** compara la proyección histórica con seis meses posteriores observados cuando hay cobertura.

Las fechas de enero a marzo de 2025 conservan la advertencia por la migración SAP. El análisis de 2026 compara el mismo intervalo observado de años previos y muestra sensibilidad desde abril frente a 2025. Las primeras visitas observadas y los cierres parciales llevan sus respectivas limitaciones de cobertura. Consulte [decisiones D01–D55](docs/RETENTION_REQUIREMENTS.md), [alcance del informe gerencial](docs/EXCEL_STORYTELLING_BRIEF.md) y [progreso](docs/PROGRESS.md).
