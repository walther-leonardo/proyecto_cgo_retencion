"""Exportación local con gráficos nativos y comprobación del archivo guardado."""

from datetime import datetime
from math import isfinite
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.data_source import AxDataSource, NumData, NumVal, StrData, StrRef, StrVal
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.layout import Layout, ManualLayout
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.axis import ChartLines
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from datos import PRIORITY, UNKNOWN
from historia import Gráfico, OTHER, SAP, TOTAL, historia, modelo_visual, num, pct
from kilometraje import construir_kilometraje
from pronostico import SCENARIOS


BLUE = "2865A3"
PALETTE = [BLUE, "168779", "E6A442", "7157A6", "CC6472", "53A6DA", "6C8343", "AE704A",
           "4B549B", "C44E37", "327D55", "A46E9F"]
COLORS = dict(zip(PRIORITY, PALETTE))
COLORS.update({OTHER: "93A3AC", UNKNOWN: "616C77", "PANA": BLUE, "NOPANA": "E6A442",
               "Activo preventivo": "168779", "Activo solo comercial": BLUE,
               "Inactivo con atención previa": "E6A442", "Nunca atendido": "BEC9D3",
               "Stock": BLUE, "Entrada": "168779", "Salida": "B84651", "Retorno": BLUE, "Hito exacto": "168779",
               "2026": BLUE,
               SCENARIOS[0]: "7B8699", SCENARIOS[1]: BLUE, SCENARIOS[2]: "168779"})
MAX_DATA = 1_048_575
SENSITIVE = {"documento", "cliente_validado", "nro documento", "nombre", "correo", "teléfono",
             "telefono", "placa", "asesor"}


def valor(value):
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not isfinite(value):
        raise ValueError("El informe contiene un resultado numérico no finito.")
    return value


def tabla(book, name, data):
    if not len(data.columns):
        data = pd.DataFrame({"estado": ["Sin datos comparables disponibles"]})
    if any(str(col).casefold() in SENSITIVE for col in data):
        raise ValueError("La tabla contiene una columna de identidad restringida.")
    names = []
    for part, offset in enumerate(range(0, max(len(data), 1), MAX_DATA), 1):
        title = name if part == 1 else f"{name[:27]} {part}"
        sheet = book.create_sheet(title)
        page = data.iloc[offset:offset + MAX_DATA]
        headers = list(map(str, page.columns))
        sheet.append(headers)
        widths = [min(45, max(13, len(col) + 2)) for col in headers]
        for cell in sheet[1]:
            cell.font = Font(name="Calibri", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="183F62")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.row_dimensions[1].height = 32
        for index, row in enumerate(page.itertuples(index=False, name=None), 2):
            values = [valor(item) for item in row]
            sheet.append(values)
            for col, item in enumerate(values, 1):
                if isinstance(item, str):
                    cell = sheet.cell(index, col)
                    cell.data_type = "s"
                    if index <= 500:
                        widths[col - 1] = min(65, max(widths[col - 1], len(item) + 2))
                    if len(item) > 62:
                        cell.alignment = Alignment(wrap_text=True, vertical="top")
                        sheet.row_dimensions[index].height = min(78, max(sheet.row_dimensions[index].height or 15,
                                                                         (len(item) // 59 + 1) * 15))
                elif isinstance(item, datetime):
                    sheet.cell(index, col).number_format = "yyyy-mm-dd"
                elif isinstance(item, (float, int)) and not isinstance(item, bool):
                    label = headers[col - 1]
                    sheet.cell(index, col).number_format = ("0.0%" if "_pct" in label else
                                                            "#,##0.00" if isinstance(item, float) else "#,##0")
        for col, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(col)].width = width
        sheet.freeze_panes = "B2"
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.tabColor = BLUE if part == 1 else "7B98AD"
        scope = f"A1:{get_column_letter(len(headers))}{max(2, len(page) + 1)}"
        if len(page):
            obj = Table(displayName=f"Datos{len(book.worksheets)}", ref=scope)
            obj.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
            sheet.add_table(obj)
        else:
            sheet.auto_filter.ref = scope
        for col, label in enumerate(headers, 1):
            if len(page) and (label.startswith("Δ ") or label == "descuadre"):
                letters = get_column_letter(col)
                zone = f"{letters}2:{letters}{len(page) + 1}"
                sheet.conditional_formatting.add(zone, CellIsRule(
                    operator="lessThan" if label.startswith("Δ ") else "notEqual", formula=["0"],
                    fill=PatternFill("solid", fgColor="FDE7E7")))
                if label.startswith("Δ "):
                    sheet.conditional_formatting.add(zone, CellIsRule(
                        operator="greaterThan", formula=["0"], fill=PatternFill("solid", fgColor="E0F3E8")))
        names.append((title, len(page), headers))
    return names


def asistencia(tables, annual, mapping, groups):
    bases, charts = {}, []
    data = annual
    data = data[data["parque"].eq(TOTAL)]
    totals = data[data["modelo"].eq(TOTAL)].set_index("periodo")
    by_model = data[~data["modelo"].eq(TOTAL)].assign(
        modelo=lambda d: modelo_visual(d["modelo"], mapping))
    for view, field in [("Taller", "visitas"), ("Preventivo", "visitas_preventivas")]:
        matrix = by_model.groupby(["periodo", "modelo"])[field].sum().unstack()
        matrix = matrix.reindex(index=totals.index, columns=groups).fillna(0)
        matrix.loc[totals[field].isna(), :] = np.nan
        if not np.allclose(matrix[groups].sum(axis=1, min_count=1), totals[field], equal_nan=True):
            raise ValueError("Los gráficos de asistencia no reconcilian con el histórico anual.")
        labels = [f"{key} (parcial)" if "Parcial" in value else str(key) for key, value in totals["cobertura"].items()]
        matrix.insert(0, "Año", labels)
        matrix["Total visitas"] = totals[field]
        base = f"Datos gráfico {view.lower()}"
        bases[base] = matrix.reset_index(drop=True)
        last = matrix.dropna(subset=["Total visitas"]).iloc[-1]
        dominant = last[groups].astype(float).idxmax()
        share = last[dominant] / last["Total visitas"] if last["Total visitas"] else np.nan
        for kind, title, series, reading in (
            ("stacked", "Volumen por modelo", groups,
             f"{dominant} aportó {num(last[dominant])} de {num(last['Total visitas'])} visitas en {last['Año']}. "
             "La composición del volumen ayuda a dimensionar capacidad por modelo."),
            ("percentStacked", "Participación por modelo", groups,
             f"{dominant} representó {pct(share)} de las visitas en {last['Año']}. La participación cambia con el volumen relativo "
             "de todos los modelos. Consulte tasas de retorno para evaluar retención."),
            ("clustered", "Visitas totales", ["Total visitas"],
             f"En {last['Año']} se registraron {num(last['Total visitas'])} visitas analíticas. Compare fechas equivalentes "
             "para evaluar crecimiento, especialmente en el primer y último año observado."),
        ):
            charts.append(Gráfico(base, f"{view} · {title}", series, f"{reading} {SAP}", kind,
                                  "%" if kind == "percentStacked" else "Visitas", "asistencia original"))
    for label in ("mensual", "trimestral"):
        table = tables[f"Evolución {label}"]
        frame = table[table["parque"].eq(TOTAL) & table["modelo"].eq(TOTAL)]
        base = f"Asistencia {label}"
        bases[base] = frame[["periodo", "visitas", "visitas_preventivas"]].rename(
            columns={"periodo": "Período", "visitas": "Taller", "visitas_preventivas": "Preventivo"})
        last = frame.iloc[-1]
        charts.append(Gráfico(base, f"Asistencia {label} de todo el histórico", ["Taller", "Preventivo"],
                              f"En {last['periodo']} aparecen {num(last['visitas'])} visitas de taller y "
                              f"{num(last['visitas_preventivas'])} preventivas. Cobertura: {last['cobertura']}. "
                              f"Las dos series se consolidan por separado. {SAP}", "line", "Visitas", "asistencia histórica"))
    return bases, charts


def texto_presentación(sheet, row, col, width, text, size=11, color="183F62", fill=None, height=None, bold=False):
    sheet.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col + width - 1)
    cell = sheet.cell(row, col, text)
    cell.data_type = "s"
    cell.font = Font(name="Calibri", size=size, color=color, bold=bold)
    cell.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    if fill:
        cell.fill = PatternFill("solid", fgColor=fill)
    if height:
        sheet.row_dimensions[row].height = max(height, sheet.row_dimensions[row].height or 0)
    return cell


def preparar_página(sheet, story=False):
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 85
    sheet.sheet_properties.tabColor = "168779" if story else BLUE
    sheet.column_dimensions["A"].width = 3
    for col in range(2, 28):
        sheet.column_dimensions[get_column_letter(col)].width = 7


def gráfico_nativo(sheet, source, data, spec, anchor, model_colors):
    horizontal = spec.tipo == "barStacked"
    is_line = spec.tipo == "line"
    grouping = "stacked" if spec.tipo in {"barStacked", "waterfall"} else spec.tipo
    chart = LineChart() if is_line else BarChart()
    if is_line:
        chart.grouping = "standard"
        chart.smooth = False
        grouping = "standard"
    else:
        chart.type = "bar" if horizontal else "col"
        chart.grouping = grouping
        chart.overlap = 100 if grouping != "clustered" else 0
        chart.gapWidth = 90 if spec.tipo == "waterfall" else 65
    chart.title = spec.título
    chart.title.overlay = False
    chart.width = 16.4
    chart.height = 8.7
    chart.display_blanks = "gap"
    chart.layout = Layout(manualLayout=ManualLayout(
        layoutTarget="inner", xMode="edge", yMode="edge", wMode="factor", hMode="factor",
        x=0.14, y=0.17, w=0.82, h=0.56 if len(spec.series) > 1 else 0.66,
    ))
    chart.x_axis.axPos = "l" if horizontal else "b"
    chart.y_axis.axPos = "b" if horizontal else "l"
    for axis in (chart.x_axis, chart.y_axis):
        axis.delete = False
        axis.tickLblPos = "low"
    if len(data) > 14:
        chart.x_axis.tickLblSkip = (len(data) + 11) // 12
    chart.y_axis.majorGridlines = ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill="DCE5EC")))
    chart.y_axis.title = ("Participación" if grouping == "percentStacked" else "Tasa") if spec.unidad == "%" else spec.unidad
    chart.y_axis.numFmt = "0%" if spec.unidad == "%" else "#,##0"
    if spec.unidad != "Δ visitas":
        chart.y_axis.scaling.min = 0
    if spec.unidad == "%":
        chart.y_axis.scaling.max = 1
    if horizontal:
        chart.x_axis.tickLblPos = "none"
    if len(spec.series) == 1 or spec.tipo == "waterfall":
        chart.legend = None
    else:
        chart.legend.position = "b"
        chart.legend.overlay = False
    end_row = len(data) + 1
    categories = str(Reference(source, min_col=1, min_row=2, max_row=end_row))
    labels = [StrVal(idx=i, v=str(label)) for i, label in enumerate(data.iloc[:, 0])]
    expected = []
    for index, name in enumerate(spec.series):
        col = data.columns.get_loc(name) + 1
        chart.add_data(Reference(source, min_col=col, min_row=1, max_row=end_row), titles_from_data=True)
        series = chart.series[-1]
        series.cat = AxDataSource(strRef=StrRef(f=categories, strCache=StrData(ptCount=len(labels), pt=labels)))
        numbers = [NumVal(idx=i, v=float(value)) for i, value in enumerate(data[name]) if pd.notna(value)]
        series.val.numRef.numCache = NumData(ptCount=len(data), pt=numbers)
        color = COLORS.get(name, model_colors.get(name, PALETTE[index % len(PALETTE)]))
        if spec.familia == "comparación 2026" and index == 0:
            color = "A3B3C3"
        if is_line:
            series.smooth = False
            series.graphicalProperties.line.solidFill = color
            series.graphicalProperties.line.width = 28000
            if len(data) <= 14:
                series.marker.symbol = "circle"
                series.marker.size = 4
                series.marker.graphicalProperties.solidFill = color
                series.marker.graphicalProperties.line.solidFill = color
        else:
            if spec.unidad == "Δ visitas":
                series.invertIfNegative = False
            if name == "Base invisible":
                series.graphicalProperties.noFill = True
            else:
                series.graphicalProperties.solidFill = color
            series.graphicalProperties.line.noFill = True
        if spec.tipo == "waterfall" and name != "Base invisible":
            series.dLbls = etiquetas("inEnd", '"-"#,##0' if name == "Salida" else "#,##0")
        expected.append((series.tx.strRef.f, series.val.numRef.f, color, name == "Base invisible"))
    if (spec.tipo == "clustered" and len(spec.series) == 1) or spec.familia == "pronóstico anual":
        chart.dataLabels = etiquetas("outEnd", "#,##0")
    sheet.add_chart(chart, anchor)
    return (spec.título, spec.familia, "lineChart" if is_line else "barChart", grouping, categories, expected)


def etiquetas(position, number):
    return DataLabelList(showVal=True, showCatName=False, showSerName=False,
                         showLegendKey=False, showPercent=False, dLblPos=position, numFmt=number)


def páginas(book, bases, sections, headline, reads, group_colors):
    manifest = []
    notes = []
    for number, (title, specs) in enumerate(sections.items()):
        sheet = book.create_sheet(title, number)
        preparar_página(sheet, title == "Historia del parque")
        texto_presentación(sheet, 2, 2, 25, title, 22, height=36, bold=True)
        start = 6
        if title == "Historia del parque":
            texto_presentación(sheet, 3, 2, 25, headline, 14, "FFFFFF", "183F62", 30, True)
            links = ["Gráficos históricos", "Retención y cohortes", "Parque y movimientos",
                     "Demanda y escenarios", "Factores de taller"]
            for idx, link in enumerate(links):
                cell = texto_presentación(sheet, 5, 2 + 5 * idx, 5, link, 10, BLUE, "EDF4F8", 24, True)
                cell.hyperlink = f"#'{link}'!B2"
            cell = texto_presentación(sheet, 6, 2, 12, "Volumen preventivo por KM", 10, BLUE, "EDF4F8", 22, True)
            cell.hyperlink = "#'KM · TOTAL'!B2"
            start = 7
        else:
            link = texto_presentación(sheet, 4, 2, 12, "Volver a Historia del parque", 10, BLUE, "EDF4F8", 22)
            link.hyperlink = "#'Historia del parque'!B2"
            supporting = {
                "Retención y cohortes": "Mapa cohortes PANA",
                "Parque y movimientos": "Composición del parque",
                "Demanda y escenarios": "Demanda por tipo",
                "Gráficos históricos": "Evolución mensual",
                "Factores de taller": "Factores por sede y cohorte",
            }
            dest = supporting.get(title, "Variación por KM")
            linked = texto_presentación(sheet, 4, 15, 12, dest, 10, BLUE, "EDF4F8", 22)
            linked.hyperlink = f"#'{dest}'!A1"
            if title.startswith("KM · "):
                names = [name for name in sections if name.startswith("KM · ")]
                for idx, name in enumerate(names):
                    cell = texto_presentación(sheet, 5, 2 + idx * 5, 5, name, 10, BLUE, "EDF4F8", 22)
                    cell.hyperlink = f"#'{name}'!B2"
        for index, spec in enumerate(specs):
            col = 2 if index % 2 == 0 else 15
            row = start + (index // 2) * 23
            source = book[spec.base]
            manifest.append(gráfico_nativo(sheet, source, bases[spec.base], spec,
                                           f"{get_column_letter(col)}{row}", group_colors))
            cell = texto_presentación(sheet, row + 17, col, 12, spec.lectura, 10, "243E54", "EDF4F8",
                                      max(65, (len(spec.lectura) // 86 + 1) * 14))
            notes.append((title, cell.coordinate, spec.lectura))
            link = texto_presentación(sheet, row + 18, col, 12, "Ver datos del gráfico", 10, BLUE, height=18)
            link.hyperlink = f"#'{spec.base}'!A1"
        if title == "Historia del parque":
            row = start + ((len(specs) + 1) // 2) * 23
            texto_presentación(sheet, row, 2, 25, "Decisiones para postventa", 16, height=28, bold=True)
            for idx, reading in enumerate(reads, 1):
                cell = texto_presentación(sheet, row + idx, 2, 25, reading, 11, fill="EDF4F8",
                                          height=max(22, (len(reading) // 165 + 1) * 15))
                notes.append((title, cell.coordinate, reading))
    return manifest, notes


def comprobar(path, manifests, bases, charts, notes):
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        if book.sheetnames[0] != "Historia del parque":
            raise ValueError("Falta la primera hoja Historia del parque.")
        for name, size, headers in manifests:
            sheet = book[name]
            if sheet.max_row != size + 1 or list(next(sheet.values)) != headers:
                raise ValueError(f"Dimensiones o encabezados incoherentes al reabrir {name}.")
            for row in sheet.iter_rows(min_row=2):
                if any(cell.data_type in {"e", "f"} for cell in row):
                    raise ValueError(f"Valor de error o fórmula inesperada al reabrir {name}.")
        for name, data in bases.items():
            saved = list(book[name].values)[1:]
            expected = [tuple(map(valor, row)) for row in data.itertuples(index=False, name=None)]
            numeric = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
            if len(saved) != len(expected) or any(
                not (np.isclose(a, b, rtol=1e-12, atol=1e-12) if numeric(a) and numeric(b) else a == b)
                for left, right in zip(saved, expected) for a, b in zip(left, right)
            ):
                raise ValueError(f"Los valores del gráfico {name} cambiaron al guardar.")
        for sheet_name, cell, value in notes:
            if book[sheet_name][cell].value != value:
                raise ValueError(f"Cambió la interpretación de {sheet_name} {cell}.")
    finally:
        book.close()
    families = pd.Series([item[1] for item in charts]).value_counts()
    required = {"asistencia original": 6, "composición": 5, "cascada": 6, "retención histórica": 3,
                "retención por modelo": 3, "PANA vs NOPANA": 2, "cohortes": 1, "deserción": 2,
                "pronóstico mensual": 1, "pronóstico anual": 1, "componentes": 1,
                "demanda por modelo": 1, "demanda por hito": 1, "KM histórico": 20}
    if any(families.get(key, 0) != value for key, value in required.items()):
        raise ValueError("Falta una familia de gráficos para el informe gerencial.")
    with ZipFile(path) as archive:
        xmls = [item for item in archive.namelist() if item.startswith("xl/charts/chart") and item.endswith(".xml")]
        expected = {item[0]: item for item in charts}
        if len(xmls) != len(charts) or len(expected) != len(charts):
            raise ValueError("El manifiesto de gráficos guardados no coincide con las familias propuestas.")
        ns = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
              "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for chart in xmls:
            root = ElementTree.fromstring(archive.read(chart))
            title = "".join(el.text or "" for el in root.findall(".//c:chart/c:title//a:t", ns))
            if title not in expected:
                raise ValueError(f"Gráfico inesperado: {title}.")
            _, _, chart_type, grouping, categories, series = expected.pop(title)
            plot = root.find(f".//c:{chart_type}", ns)
            if plot is None or plot.find("c:grouping", ns).attrib["val"] != grouping:
                raise ValueError(f"Tipo inesperado en {title}.")
            native_series = plot.findall("c:ser", ns)
            if len(native_series) != len(series):
                raise ValueError(f"Número incorrecto de series en {title}.")
            for item, (label, values, color, hidden) in zip(native_series, series):
                if (item.find(".//c:tx//c:f", ns).text != label or item.find(".//c:val//c:f", ns).text != values or
                        item.find(".//c:cat//c:f", ns).text != categories):
                    raise ValueError(f"Rango de datos incorrecto en {title}.")
                if hidden and item.find("c:spPr/a:noFill", ns) is None:
                    raise ValueError(f"Base visible en la cascada {title}.")
                if not hidden and not any(point.get("val") == color for point in item.findall("c:spPr//a:srgbClr", ns)):
                    raise ValueError(f"El color de una serie no coincide con la agrupación de {title}.")


def exportar(tables, annual, output, config=None):
    config = config or {"muestra_minima": 30, "ventana_retorno_dias": 90, "meses_actividad": 12,
                        "umbral_modelo_visual": 0.05, "mejora_retorno_pp": None}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output / f"Retencion_CGO_{stamp}.xlsx"
    temp = output / f".pendiente_{uuid4().hex}.xlsx"
    book = Workbook()
    book.remove(book.active)
    manifests = []
    bases, sections, mapping, groups, headline, reads = historia(tables, config)
    attendance, extras = asistencia(tables, annual, mapping, groups)
    bases.update(attendance)
    mileage, mileage_sections = construir_kilometraje(tables)
    bases.update(mileage)
    sections = {"Historia del parque": sections.pop("Historia del parque"), "Gráficos históricos": extras,
                **mileage_sections, **sections}
    graph_bases = {spec.base: bases[spec.base] for items in sections.values() for spec in items}
    try:
        for name, frame in {**tables, **bases}.items():
            manifests.extend(tabla(book, name, frame))
        for items in sections.values():
            for spec in items:
                if spec.unidad == "%" and spec.tipo != "percentStacked":
                    for key in spec.series:
                        col = bases[spec.base].columns.get_loc(key) + 1
                        for cell in book[spec.base].iter_cols(min_row=2, min_col=col, max_col=col):
                            for value in cell:
                                value.number_format = "0.0%"
                if spec.tipo == "waterfall":
                    column = bases[spec.base].columns.get_loc("Salida") + 1
                    for col in book[spec.base].iter_cols(min_row=2, min_col=column, max_col=column):
                        for value in col:
                            value.number_format = '"−"#,##0'
        for name, cols in [("Modelo e hito visual", ["sin retorno_pct", "hito exacto_pct"]),
                           ("Cohortes PANA por año", ["alcance_pct"])]:
            sheet = book[name]
            if len(bases[name]):
                for key in cols:
                    letter = get_column_letter(bases[name].columns.get_loc(key) + 1)
                    sheet.conditional_formatting.add(
                        f"{letter}2:{letter}{sheet.max_row}",
                        ColorScaleRule(start_type="min", start_color="F2F6FA", end_type="max", end_color="79B3C9"))
        for name in ("Mapa cohortes PANA", "Mapa sin retorno KM", "Mapa hito exacto KM"):
            sheet = book[name]
            for row in sheet.iter_rows(min_row=2, min_col=2):
                for cell in row:
                    cell.number_format = "0.0%"
            sheet.conditional_formatting.add(
                f"B2:{get_column_letter(sheet.max_column)}{sheet.max_row}",
                ColorScaleRule(start_type="num", start_value=0, start_color="F4F8FB",
                               end_type="num", end_value=1, end_color="6DA4CA"))
        group_colors = dict(zip((g for g in groups if g not in COLORS), PALETTE[len(PRIORITY):]))
        chart_manifest, notes = páginas(book, bases, sections, headline, reads, group_colors)
        book.save(temp)
        comprobar(temp, manifests, graph_bases, chart_manifest, notes)
        if path.exists():
            path = output / f"Retencion_CGO_{stamp}_{uuid4().hex[:6]}.xlsx"
        temp.rename(path)
    finally:
        book.close()
        temp.unlink(missing_ok=True)
    return path
