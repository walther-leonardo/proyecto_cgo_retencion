"""Exportación local con gráficos nativos y comprobación del archivo guardado."""

from datetime import datetime
from math import isfinite
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.data_source import AxDataSource, StrData, StrRef, StrVal
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.layout import Layout, ManualLayout
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.axis import ChartLines
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo


BLUE = "2865A3"
PALETTE = [BLUE, "168779", "E6A442", "7157A6", "CC6472", "53A6DA", "6C8343", "AE704A",
           "4B549B", "C44E37", "327D55", "A46E9F"]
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


def tablas_graficos(annual):
    data = annual[annual["parque"].eq("TOTAL")]
    totals = data[data["modelo"].eq("TOTAL")].set_index("periodo")
    by_model = data[~data["modelo"].eq("TOTAL")].copy()
    top = by_model.groupby("modelo")["visitas"].sum().nlargest(len(PALETTE)).index.tolist()
    grouped = len(top) < by_model["modelo"].nunique()
    if grouped:
        other = "Resto de modelos"
        while other in set(by_model["modelo"]):
            other += " agrupados"
        by_model["modelo"] = by_model["modelo"].where(by_model["modelo"].isin(top), other)
        top.append(other)
    result = {}
    for view, metric in (("Comercial", "visitas"), ("Preventiva", "visitas_preventivas")):
        matrix = by_model.pivot_table(index="periodo", columns="modelo", values=metric, aggfunc="sum")
        matrix = matrix.reindex(index=totals.index, columns=top).fillna(0)
        matrix.loc[totals[metric].isna(), :] = None
        matrix["Total visitas"] = totals[metric]
        difference = (matrix[top].sum(axis=1) - matrix["Total visitas"]).dropna()
        if difference.ne(0).any():
            raise ValueError("Los datos de los gráficos no reconcilian con los totales anuales.")
        labels = totals["cobertura"].map(lambda s: " (parcial)" if "Parcial" in s else "")
        matrix["periodo"] = [f"{period}{label}" for period, label in zip(matrix.index, labels)]
        cols = ["periodo", *top, "Total visitas"]
        result[view] = matrix[cols].reset_index(drop=True)
    return result, grouped


def gráficos(book, annual):
    matrices, grouped = tablas_graficos(annual)
    sheet = book.create_sheet("Gráficos históricos", 1)
    sheet.sheet_view.showGridLines = False
    sheet["B2"] = "Visitas analíticas por año"
    sheet["B2"].font = Font(size=20, bold=True, color="183F62")
    sheet["B3"] = ("Los gráficos agrupan los modelos de menor volumen. "
                   "El histórico mensual conserva todos los modelos." if grouped else
                   "El detalle mensual y las advertencias de cobertura están en Evolución mensual.")
    sheet["B4"] = "Q1 2025 puede estar afectado por la migración SAP."
    details = []
    for index, (view, data) in enumerate(matrices.items()):
        source_name = f"Datos gráfico {view.lower()}"
        details.extend(tabla(book, source_name, data))
        source = book[source_name]
        total_col = len(data.columns)
        if not len(data):
            continue
        categories = Reference(source, min_col=1, min_row=2, max_row=len(data) + 1)
        for row, grouping, label in (
            (6, "stacked", "Volumen por modelo"),
            (23, "percentStacked", "Composición por modelo"),
            (40, "clustered", "Volumen total"),
        ):
            chart = BarChart()
            chart.type, chart.grouping = "col", grouping
            chart.overlap = 100 if grouping != "clustered" else 0
            chart.title = f"{view} · {label}"
            chart.title.overlay = False
            chart.width, chart.height = 20, 8.3
            chart.layout = Layout(manualLayout=ManualLayout(
                layoutTarget="inner", xMode="edge", yMode="edge", wMode="factor", hMode="factor",
                x=0.14, y=0.17, w=0.82, h=0.60 if grouping != "clustered" else 0.67,
            ))
            chart.x_axis.axPos = "b"
            chart.x_axis.delete = False
            chart.x_axis.tickLblPos = "low"
            chart.y_axis.axPos = "l"
            chart.y_axis.delete = False
            chart.y_axis.tickLblPos = "low"
            chart.y_axis.majorGridlines = ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill="DCE5EC")))
            chart.y_axis.title = "Participación" if grouping == "percentStacked" else "Visitas"
            chart.y_axis.scaling.min = 0
            chart.y_axis.numFmt = "0%" if grouping == "percentStacked" else "#,##0"
            if grouping == "percentStacked":
                chart.y_axis.scaling.max = 1
            chart.display_blanks = "gap"
            low, high = (total_col, total_col) if grouping == "clustered" else (2, total_col - 1)
            if high < low:
                continue
            chart.add_data(Reference(source, min_col=low, max_col=high, min_row=1, max_row=len(data) + 1),
                           titles_from_data=True)
            for series, color in zip(chart.series, [BLUE] if grouping == "clustered" else PALETTE + ["8A94A0"]):
                labels = [StrVal(idx=i, v=str(label)) for i, label in enumerate(data["periodo"])]
                series.cat = AxDataSource(strRef=StrRef(f=str(categories), strCache=StrData(ptCount=len(labels), pt=labels)))
                series.graphicalProperties.solidFill = color
                series.graphicalProperties.line.noFill = True
            if grouping == "clustered":
                chart.legend = None
                chart.dataLabels = DataLabelList(showVal=True, showCatName=False, showSerName=False,
                                                showLegendKey=False, showPercent=False, dLblPos="outEnd", numFmt="#,##0")
            else:
                chart.legend.position = "b"
                chart.legend.overlay = False
            sheet.add_chart(chart, f"{'B' if index == 0 else 'N'}{row}")
    return details, matrices


def comprobar(path, manifests, matrices):
    book = load_workbook(path, read_only=True, data_only=False)
    try:
        for name, size, headers in manifests:
            sheet = book[name]
            if sheet.max_row != size + 1 or list(next(sheet.values)) != headers:
                raise ValueError(f"Dimensiones o encabezados incoherentes al reabrir {name}.")
            for row in sheet.iter_rows(min_row=2):
                if any(cell.data_type in {"e", "f"} for cell in row):
                    raise ValueError(f"Valor de error o fórmula inesperada al reabrir {name}.")
        for view, data in matrices.items():
            saved = list(book[f"Datos gráfico {view.lower()}"].values)[1:]
            expected = [tuple(map(valor, row)) for row in data.itertuples(index=False, name=None)]
            if saved != expected:
                raise ValueError(f"Los valores del gráfico de {view} cambiaron al guardar.")
    finally:
        book.close()
    with ZipFile(path) as archive:
        xmls = [item for item in archive.namelist() if item.startswith("xl/charts/chart") and item.endswith(".xml")]
        if len(xmls) != 6:
            raise ValueError(f"Se guardaron {len(xmls)} gráficos de los seis esperados.")
        ns = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
        combinations = [(v, d, g) for v, d in matrices.items() for g in ("stacked", "percentStacked", "clustered")]
        for chart, (view, data, expected_grouping) in zip(xmls, combinations):
            root = ElementTree.fromstring(archive.read(chart))
            grouping = root.find(".//c:grouping", ns).attrib["val"]
            if grouping != expected_grouping:
                raise ValueError("Tipo de gráfico inesperado al verificar el archivo.")
            series = root.findall(".//c:ser", ns)
            last_row = len(data) + 1
            prefix = f"'Datos gráfico {view.lower()}'!"
            pos = [len(data.columns)] if grouping == "clustered" else range(2, len(data.columns))
            if len(series) != len(pos):
                raise ValueError("Número incorrecto de series en un gráfico.")
            for item, col in zip(series, pos):
                letter = get_column_letter(col)
                if (item.find(".//c:val//c:f", ns).text != f"{prefix}${letter}$2:${letter}${last_row}" or
                        item.find(".//c:cat//c:f", ns).text != f"{prefix}$A$2:$A${last_row}"):
                    raise ValueError("Un gráfico no referencia la totalidad de su base anual.")


def exportar(tables, annual, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = output / f"Retencion_CGO_{stamp}.xlsx"
    temp = output / f".pendiente_{uuid4().hex}.xlsx"
    book = Workbook()
    book.remove(book.active)
    manifests = []
    for name, frame in tables.items():
        manifests.extend(tabla(book, name, frame))
    details, matrices = gráficos(book, annual)
    try:
        book.save(temp)
        comprobar(temp, manifests + details, matrices)
        if path.exists():
            path = output / f"Retencion_CGO_{stamp}_{uuid4().hex[:6]}.xlsx"
        temp.rename(path)
    finally:
        book.close()
        temp.unlink(missing_ok=True)
    return path
