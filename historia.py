"""Resúmenes y lecturas gerenciales derivados de las bases analíticas."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from datos import PRIORITY, UNKNOWN
from pronostico import COMPONENTS, SCENARIOS
from retencion import estado_periodo

TOTAL = "TOTAL"
OTHER = "Otros modelos"
SAP = "Las fechas de enero a marzo de 2025 pueden estar afectadas por SAP."
PARTS = ("Activo preventivo", "Activo solo comercial", "Inactivo con atención previa", "Nunca atendido")
FLOWS = ("Primera activación", "Reactivación", "Nueva inactividad")


@dataclass
class Gráfico:
    base: str
    título: str
    series: list
    lectura: str
    tipo: str = "line"
    unidad: str = "VIN"
    familia: str = ""


def num(value, digits=0, signed=False):
    if pd.isna(value):
        return "sin dato"
    return f"{value:{'+' if signed else ''},.{digits}f}".translate(str.maketrans(",.", ".,"))


def pct(value, signed=False):
    return f"{num(value * 100, 1, signed)} %" if pd.notna(value) else "sin tasa"


def pp(value):
    return f"{num(value * 100, 2, True)} pp" if pd.notna(value) else "sin cambio calculable"


def agrupación(annual, park, minimum):
    sales_view = annual[annual["parque"].eq(TOTAL)]
    years = sales_view[sales_view["modelo"].eq(TOTAL) & sales_view["cobertura"].eq("Dentro de cobertura")]
    if years.empty:
        years = sales_view[sales_view["modelo"].eq(TOTAL)]
    year = years["periodo"].max()
    visits = sales_view[sales_view["periodo"].eq(year)].set_index("modelo")["visitas_preventivas"]
    observed = park[park["parque"].eq(TOTAL) & park["vista"].eq("Comercial")].set_index("modelo")["parque_observado"]
    names = set(sales_view["modelo"]) | set(observed.index)
    rows = []
    for name in sorted(names - {TOTAL}):
        visit_share = visits.get(name, 0) / visits[TOTAL] if TOTAL in visits.index and visits[TOTAL] > 0 else np.nan
        park_share = observed.get(name, 0) / observed[TOTAL] if TOTAL in observed.index and observed[TOTAL] > 0 else np.nan
        group = (name if name in (*PRIORITY, UNKNOWN) or visit_share >= minimum or park_share >= minimum else OTHER)
        rows.append((name, group, year, visit_share, park_share))
    audit = pd.DataFrame(rows, columns=["modelo", "grupo visual", "año de visitas", "visitas preventivas_pct", "parque observado_pct"])
    mapping = audit.set_index("modelo")["grupo visual"].to_dict()
    known = set(mapping.values()) - {*PRIORITY, OTHER, UNKNOWN}
    groups = [*PRIORITY, *sorted(known), OTHER, UNKNOWN]
    return mapping, groups, audit


def modelo_visual(series, mapping):
    return series.map(mapping).fillna(series.where(series.isin([*PRIORITY, UNKNOWN, TOTAL]), OTHER))


def tasas_históricas(opp, calendar, freq, minimum, mapping, groups, window, start, cutoff):
    """Mantiene los vencimientos aún inmaduros fuera de las líneas de retención."""
    period = opp["esperada"].dt.to_period(freq)
    data = opp.assign(periodo=period, grupo=modelo_visual(opp["modelo"], mapping))
    comparable = data[data["tipo"].eq("Ciclo observado") & data["hito"].ge(10)]
    blocks = [data.assign(segmento=TOTAL), data.assign(segmento=data["grupo"]),
              comparable.assign(segmento=comparable["parque"])]
    pooled = pd.concat(blocks, ignore_index=True)
    eligible = pooled[pooled["madura"]]
    nums = eligible.groupby(["periodo", "segmento"]).agg(
        elegibles=("vin", "size"), retornos=("en ventana", "sum"), exactos=("exacto en ventana", "sum"),
    )
    open_windows = pooled[pooled["origen cubierto"] & ~pooled["madura"]].groupby(["periodo", "segmento"]).size()
    frame = pd.MultiIndex.from_product([calendar, [TOTAL, *groups, "PANA", "NOPANA"]],
                                      names=["periodo", "segmento"]).to_frame(index=False)
    frame = frame.join(nums, on=["periodo", "segmento"]).join(open_windows.rename("inmaduras"), on=["periodo", "segmento"])
    counts = ["elegibles", "retornos", "exactos", "inmaduras"]
    frame[counts] = frame[counts].fillna(0).astype(int)
    denom = frame["elegibles"].where(frame["elegibles"].gt(0))
    frame["retención_pct"] = frame["retornos"] / denom
    frame["exacto_pct"] = frame["exactos"] / denom
    frame["muestra pequeña"] = frame["elegibles"].between(1, minimum - 1)
    dates = {p: p.end_time.normalize() for p in calendar}
    frame["cobertura"] = frame["periodo"].map({
        p: estado_periodo(p.start_time, dates[p], start, cutoff) +
        (" / Ventana incompleta" if dates[p] + pd.Timedelta(days=window) > cutoff else "") for p in calendar})
    frame["periodo"] = frame["periodo"].astype(str)
    return frame


def matriz(frame, index, series, value, columns=None):
    if frame.empty:
        return pd.DataFrame({index: ["Sin datos"], **{name: [np.nan] for name in columns or []}})
    result = frame.pivot(index=index, columns=series, values=value)
    if columns is not None:
        result = result.reindex(columns=columns)
    result.columns.name = None
    return result.reset_index()


def composición(park):
    subset = park[park["parque"].eq(TOTAL)].set_index(["vista", "modelo"])
    rows = []
    for scope in [TOTAL, *PRIORITY]:
        c = subset.loc[("Comercial", scope)] if ("Comercial", scope) in subset.index else None
        p = subset.loc[("Preventiva", scope)] if ("Preventiva", scope) in subset.index else None
        values = ([p["cierre"], c["cierre"] - p["cierre"], c["inactivos_previos"], c["nunca_atendidos"]]
                  if c is not None else [0] * 4)
        observed = c["parque_observado"] if c is not None else 0
        if min(values) < 0 or sum(values) != observed:
            raise ValueError(f"La composición del parque de {scope} no reconcilia.")
        rows.append((scope, observed, *values))
    data = pd.DataFrame(rows, columns=["modelo", "observado", *PARTS])
    for part in PARTS:
        data[f"{part}_pct"] = data[part] / data["observado"].replace(0, np.nan)
    return data


def cascada(snow, scope, cutoff):
    """Columnas flotantes para el cierre del año observado y sus movimientos."""
    current = snow[snow["modelo"].eq(scope) & snow["parque"].eq(TOTAL)]
    year = current[current["mes"].str.startswith(str(cutoff.year))]
    opening = year.iloc[0]["apertura"] if not year.empty else np.nan
    closing = year.iloc[-1]["cierre"] if not year.empty else 0
    flows = year[["primera_activación", "reactivación", "nueva_inactividad"]].sum(min_count=len(year)).tolist()
    if current.empty:
        opening, flows = 0, [0, 0, 0]
    values = [opening, flows[0], flows[1], -flows[2], closing]
    idx = ["Apertura", *FLOWS, "Cierre"]
    running = opening
    data = []
    for label, delta in zip(idx, values):
        if label in ("Apertura", "Cierre"):
            data.append((label, 0, delta, None, None, delta))
        elif pd.notna(running) and pd.notna(delta):
            after = running + delta
            data.append((label, min(running, after), None, delta if delta >= 0 else None, -delta if delta < 0 else None, delta))
            running = after
        else:
            data.append((label, None, None, None, None, delta))
    if pd.notna(opening) and pd.notna(running) and running != closing:
        raise ValueError(f"La cascada de {scope} no reconcilia.")
    result = pd.DataFrame(data, columns=["Movimiento", "Base invisible", "Stock", "Entrada", "Salida", "Variación con signo"])
    return result.astype({name: "Int64" for name in result.columns[1:]})


def comparación_visual(table, mapping, minimum):
    if "retornos 2026" not in table:
        return pd.DataFrame()
    columns = [f"{measure} {period}" for measure in ("elegibles", "retornos", "exactos", "visitas", "visitas_preventivas")
               for period in ("2026", "previo")]
    keys = ["año previo", "comparación", "cobertura", "modelo"]
    comparable = table[~table["cobertura"].str.startswith("Intervalo sin")].copy()
    comparable["modelo"] = modelo_visual(comparable["modelo"], mapping)
    result = comparable.groupby(keys, as_index=False)[columns].sum(min_count=1)
    for period in ("2026", "previo"):
        result[f"retención {period}_pct"] = result[f"retornos {period}"] / result[f"elegibles {period}"].replace(0, np.nan)
    result["Δ retención pp"] = (result["retención 2026_pct"] - result["retención previo_pct"]) * 100
    for measure in ("visitas", "visitas_preventivas"):
        result[f"Δ {measure}"] = result[f"{measure} 2026"] - result[f"{measure} previo"]
        result[f"Δ {measure}_pct"] = result[f"Δ {measure}"] / result[f"{measure} previo"].replace(0, np.nan)
    result["muestra suficiente"] = result[["elegibles 2026", "elegibles previo"]].ge(minimum).all(axis=1)
    return result


def historia(tables, config):
    annual = tables["Evolución anual"]
    park = tables["Parque vehicular"]
    mapping, groups, grouping = agrupación(annual, park, config["umbral_modelo_visual"])
    start, cutoff = tables["Cobertura"].iloc[1][["primera_fecha", "última_fecha"]]
    minimum = config["muestra_minima"]
    window = config["ventana_retorno_dias"]
    activity = config["meses_actividad"]
    bases = {"Agrupación de modelos": grouping}
    sections = {name: [] for name in ("Historia del parque", "Retención y cohortes", "Parque y movimientos", "Demanda y escenarios", "Factores de taller")}

    def chart(section, base, title, series, note, kind="line", unit="VIN", family=""):
        item = Gráfico(base, title, series, note, kind, unit, family or base)
        sections[section].append(item)
        return item

    main, retention, park_page, forecast_page, factors = sections
    comp = composición(park)
    bases["Composición del parque"] = comp
    for _, row in comp.iterrows():
        scope = row["modelo"]
        base = f"Composición {scope}"
        columns = [*PARTS, *(f"{part}_pct" for part in PARTS)]
        bases[base] = pd.DataFrame([[scope, *row[columns]]], columns=["Parque", *columns])
        note = (f"Al {cutoff:%d/%m/%Y}, {num(row['observado'])} VIN observados. "
                f"{num(row[PARTS[0]])} ({pct(row[PARTS[0]+'_pct'])}) activos en preventivo y "
                f"{num(row[PARTS[1]])} activos solo en taller, un grupo para revisar próximas citas. "
                f"{num(row[PARTS[2]])} estuvieron atendidos y hoy están inactivos. "
                f"{num(row[PARTS[3]])} no registran atenciones en el histórico. Actividad medida en {activity} meses.")
        chart(main if scope == TOTAL else park_page, base, f"{scope} · Composición al corte", list(PARTS),
              note, "barStacked", "VIN", "composición")
    for view in ("preventivo", "comercial"):
        source = tables[f"Snowball {view}"]
        for scope in ([TOTAL, *PRIORITY] if view == "preventivo" else [TOTAL]):
            base = f"Cascada {view[:4]} {scope}"
            data = cascada(source, scope, cutoff)
            bases[base] = data
            values = data["Variación con signo"]
            opening, close = values.iloc[[0, -1]]
            change = close - opening
            note = (f"Del cierre de {cutoff.year-1} al {cutoff:%d/%m/%Y}, el parque {view} pasa de "
                    f"{num(opening)} a {num(close)} VIN. Entraron {num(values.iloc[1])} por primera activación y "
                    f"{num(values.iloc[2])} por reactivación, y {num(-values.iloc[3])} pasaron a inactividad. "
                    f"Saldo {num(change, signed=True)} VIN ({pct(change/opening, True) if pd.notna(opening) and opening else 'sin base porcentual'}). "
                    "Las inactividades son recuperables y el último corte puede ser parcial."
                    if pd.notna(opening) else "La historia disponible no permite verificar la apertura de este período.")
            chart(main if scope == TOTAL and view == "preventivo" else park_page, base,
                  f"{scope} · Movimiento {view} {cutoff.year}", list(data.columns[1:5]), note, "waterfall", "VIN", "cascada")

    commercial = tables["Snowball comercial"]
    preventive = tables["Snowball preventivo"]
    def stock(frame):
        return frame[frame["modelo"].eq(TOTAL) & frame["parque"].eq(TOTAL)].set_index("mes")
    c, p = stock(commercial), stock(preventive)
    active = pd.DataFrame({"Observado": c["parque_observado"], "Comercial activo": c["cierre"],
                           "Preventivo activo": p["cierre"]})
    bases["Trayectoria del parque"] = active.rename_axis("Mes").reset_index()
    observed = active.iloc[-1]
    chart(main, "Trayectoria del parque", "Parque observado y actividad", list(active.columns),
          f"Al corte hay {num(observed['Comercial activo'])} VIN activos en taller y "
          f"{num(observed['Preventivo activo'])} en preventivo. La brecha separa contacto de taller de continuidad preventiva. "
          f"Son stocks a cada corte sobre actividad de {activity} meses. Los primeros registros pueden ser capturas observadas tardíamente. {SAP}")

    opp = tables["Base oportunidades"]
    for freq, label in [("M", "mensual"), ("Q", "trimestral"), ("Y", "anual")]:
        calendar = pd.period_range(start, cutoff, freq=freq)
        frame = tasas_históricas(opp, calendar, freq, minimum, mapping, groups, window, start, cutoff)
        bases[f"Tasas {label}es" if label != "anual" else "Tasas anuales"] = frame
        total = frame[frame["segmento"].eq(TOTAL)].rename(columns={"periodo": "Vencimiento",
                                                                  "retención_pct": "Retorno_pct", "exacto_pct": "Hito exacto_pct"})
        hist_base = f"Retorno {label}"
        bases[hist_base] = total[["Vencimiento", "Retorno_pct", "Hito exacto_pct"]].rename(
            columns={"Retorno_pct": "Retorno", "Hito exacto_pct": "Hito exacto"})
        # Una tasa parcial en el último período puede confundir una tendencia con diferente exposición.
        pending = total["cobertura"].str.contains("Ventana incompleta") & total["inmaduras"].gt(0)
        bases[hist_base].loc[(pending | total["elegibles"].lt(minimum)).to_numpy(), ["Retorno", "Hito exacto"]] = np.nan
        valid = bases[hist_base].dropna(subset=["Retorno"])
        note = (f"En {valid.iloc[-1, 0]}, {pct(valid.iloc[-1, 1])} volvió y {pct(valid.iloc[-1, 2])} cumplió el hito exacto. "
                "La brecha muestra vehículos que regresaron a otro hito. "
                if not valid.empty else "No hay períodos con madurez y muestra suficiente para mostrar una tasa. ")
        note += f"Fecha de vencimiento, ventana de {window} días y mínimo {minimum} oportunidades. Los períodos con observación pendiente quedan en blanco. {SAP}"
        chart(main if freq == "Q" else retention, hist_base, f"Retención preventiva {label}", ["Retorno", "Hito exacto"],
              note, "line", "%", "retención histórica")
        if freq in ("M", "Q", "Y"):
            mature = frame.copy()
            incomplete = mature["cobertura"].str.contains("Ventana incompleta") & mature["inmaduras"].gt(0)
            mature["retorno visible"] = mature["retención_pct"].where(mature["elegibles"].ge(minimum) & ~incomplete)
            model_series = [g for g in groups if g in PRIORITY or mature.loc[mature["segmento"].eq(g), "retorno visible"].notna().any()]
            model_base = f"Modelos {label}"
            bases[model_base] = matriz(mature[mature["segmento"].isin(model_series)], "periodo", "segmento", "retorno visible", model_series)
            model_values = bases[model_base].set_index("periodo").stack().dropna()
            if not model_values.empty:
                period = model_values.index.get_level_values(0)[-1]
                row = model_values.loc[period].sort_values()
                model_note = f"En {period}, las tasas visibles van de {pct(row.iloc[0])} ({row.index[0]}) a {pct(row.iloc[-1])} ({row.index[-1]}). "
            else:
                model_note = "Muestra insuficiente para comparar los modelos en el gráfico. "
            chart(retention, model_base, f"Retención {label} por modelo", model_series,
                  model_note + f"Compare tasas con sus elegibles y con la mezcla de hitos. Se omiten muestras menores a {minimum} o con ventana pendiente. {SAP}",
                  "line", "%", "retención por modelo")
            if freq in ("Q", "Y"):
                cycle_base = f"Ciclos 10K+ {label}"
                cycle = matriz(mature[mature["segmento"].isin(["PANA", "NOPANA"])], "periodo", "segmento",
                               "retorno visible", ["PANA", "NOPANA"])
                bases[cycle_base] = cycle
                both = cycle.dropna(subset=["PANA", "NOPANA"])
                cycle_note = (f"En {both.iloc[-1, 0]} el retorno fue {pct(both.iloc[-1]['PANA'])} en PANA y "
                              f"{pct(both.iloc[-1]['NOPANA'])} en NOPANA. "
                              if not both.empty else "No hay cortes con muestra suficiente en ambos parques. ")
                chart(retention, cycle_base, f"PANA y NOPANA · Ciclos 10K+ {label}es", ["PANA", "NOPANA"],
                      cycle_note + f"Se comparan siguientes servicios de 10K en adelante. Los primeros servicios desde entrega quedan fuera. {SAP}",
                      "line", "%", "PANA vs NOPANA")

    comparison = comparación_visual(tables["Comparación 2026"], mapping, minimum)
    bases["Divergencias 2026"] = comparison
    priorities = []
    for label, year in [("Mismo intervalo desde enero", 2025), ("Sensibilidad desde abril", 2025),
                        ("Mismo intervalo desde enero", 2024), ("Mismo intervalo desde enero", 2023),
                        ("Mismo intervalo desde enero", 2022)]:
        if comparison.empty:
            break
        selected = comparison[comparison["año previo"].eq(year) & comparison["comparación"].eq(label)].set_index("modelo")
        if selected.empty:
            continue
        base = f"Retención vs {year}" if label.startswith("Mismo") else "Retención desde abril"
        values = selected.reindex([TOTAL, *groups])
        values = values.loc[values.index.isin([TOTAL, *PRIORITY]) | values["elegibles 2026"].notna()]
        period_labels = [str(year), "2026"]
        bases[base] = values[["retención previo_pct", "retención 2026_pct"]].where(
            values["muestra suficiente"].eq(True), axis=0).set_axis(period_labels, axis=1).reset_index()
        total = selected.loc[TOTAL]
        shift = total["Δ retención pp"] / 100
        visit_delta = total["Δ visitas_pct"]
        explanation = (f"Frente a {year}, las visitas de taller variaron {pct(visit_delta, True)}. "
                       f"El retorno fue {pct(total['retención 2026_pct'])} ({num(total['retornos 2026'])}/{num(total['elegibles 2026'])}), {pp(shift)}. "
                       "El volumen mide uso del taller y la tasa mide continuidad sobre oportunidades maduras. ")
        groups_rank = selected.drop(index=TOTAL).loc[lambda x: x["muestra suficiente"]]
        better = groups_rank[groups_rank["Δ retención pp"].gt(0)].nlargest(1, "Δ retención pp")
        worse = groups_rank[groups_rank["Δ retención pp"].lt(0)].nsmallest(1, "Δ retención pp")
        highlights = []
        for block in (better, worse):
            if not block.empty:
                highlights.append(f"{block.index[0]} {pp(block.iloc[0]['Δ retención pp']/100)}")
        if highlights:
            explanation += "Los cambios más marcados fueron " + " y ".join(highlights) + ". "
        explanation += SAP if year == 2025 and label.startswith("Mismo") else "Se comparan el mismo intervalo y ventanas completas."
        if year == 2025 and label.startswith("Mismo"):
            priority_models = groups_rank[groups_rank.index.isin(PRIORITY)]
            diverging = priority_models[priority_models["Δ visitas_preventivas_pct"].gt(0) &
                                        priority_models["Δ retención pp"].lt(0)].nlargest(1, "Δ visitas_preventivas_pct")
            if not diverging.empty:
                trend = diverging.iloc[0]
                priorities.append(f"Revise continuidad de {trend.name}. Aumentaron las visitas preventivas "
                                  f"({pct(trend['Δ visitas_preventivas_pct'], True)}) mientras cayó el retorno "
                                  f"({pp(trend['Δ retención pp']/100)}). El mayor volumen puede ocultar oportunidades pendientes.")
        if label.startswith("Sensibilidad"):
            priorities.append(f"Desde abril, la retención cambia {pp(shift)} frente a 2025. Use ambas lecturas al evaluar continuidad.")
        chart(main if base == "Retención vs 2025" else retention, base,
              f"Retención 2026 vs {year}" + (" desde abril" if label.startswith("Sensibilidad") else ""),
              period_labels, explanation, "clustered", "%", "comparación 2026")

    cumulative = tables["Cohortes PANA acumuladas"].copy()
    cumulative["año entrega"] = cumulative["cohorte"].str[:4]
    cohort = cumulative.groupby(["año entrega", "hito"], as_index=False)[["elegibles", "alcanzaron_en_ventana"]].sum()
    cohort["alcance_pct"] = cohort["alcanzaron_en_ventana"] / cohort["elegibles"]
    cohort["muestra pequeña"] = cohort["elegibles"].lt(minimum)
    bases["Cohortes PANA por año"] = cohort
    cohort["visible"] = cohort["alcance_pct"].where(~cohort["muestra pequeña"])
    cohort["hito"] = cohort["hito"].astype(str) + "K"
    bases["Mapa cohortes PANA"] = matriz(
        cohort, "año entrega", "hito", "visible",
        sorted(cohort["hito"].unique(), key=lambda h: int(h[:-1])) or ["1K"])
    grades = [h for h in ["1K", "5K", "10K", "15K", "20K"] if h in set(cohort["hito"])] or ["1K", "5K"]
    base = "Gráfico cohorte PANA"
    bases[base] = matriz(cohort, "año entrega", "hito", "visible", grades)
    recent_cohort = cohort[cohort["hito"].eq("1K") & cohort["visible"].notna()]
    cohort_note = (f"En la cohorte {recent_cohort.iloc[-1]['año entrega']}, "
                   f"{num(recent_cohort.iloc[-1]['alcanzaron_en_ventana'])} de {num(recent_cohort.iloc[-1]['elegibles'])} VIN maduros alcanzaron 1K. "
                   if not recent_cohort.empty else "La muestra visible de 1K es insuficiente. ")
    chart(retention, base, "PANA · Hito exacto por año de entrega", grades,
          cohort_note + "Compare una misma línea entre años. Las cohortes recientes solo aportan VIN con tiempo suficiente para ese hito. "
          "La edad de entrega y la madurez pueden cambiar la composición de cada grupo.", "line", "%", "cohortes")

    mileage = tables["Retención modelo y KM"].assign(
        modelo=lambda d: modelo_visual(d["modelo"], mapping)).groupby(["modelo", "hito"], as_index=False)[
            ["oportunidades", "retornos_90d", "exactos_90d", "sin_retorno_90d"]].sum()
    mileage["sin retorno_pct"] = mileage["sin_retorno_90d"] / mileage["oportunidades"]
    mileage["hito exacto_pct"] = mileage["exactos_90d"] / mileage["oportunidades"]
    mileage["muestra pequeña"] = mileage["oportunidades"].lt(minimum)
    bases["Modelo e hito visual"] = mileage.copy()
    visible_mileage = mileage.assign(
        **{key: mileage[key].where(~mileage["muestra pequeña"]) for key in ("sin retorno_pct", "hito exacto_pct")})
    for key, name in [("sin retorno_pct", "Mapa sin retorno KM"), ("hito exacto_pct", "Mapa hito exacto KM")]:
        piv = matriz(visible_mileage, "hito", "modelo", key, groups)
        bases[name] = piv
    enough = mileage[~mileage["muestra pequeña"] & mileage["modelo"].isin(PRIORITY)].sort_values("hito")
    milestones = sorted(enough["hito"].unique())
    high = enough[enough["sin_retorno_90d"].gt(0)].nlargest(1, "sin_retorno_90d")
    priority_note = (f"Para seguimiento, {high.iloc[0]['modelo']} {high.iloc[0]['hito']}K concentra "
                     f"{num(high.iloc[0]['sin_retorno_90d'])} oportunidades maduras sin retorno dentro de la ventana "
                     f"({pct(high.iloc[0]['sin retorno_pct'])}). " if not high.empty else
                     "No hay oportunidades sin retorno con muestra suficiente en los cuatro modelos prioritarios. ")
    priorities.append(priority_note.strip())
    for field, title in [("sin retorno_pct", "Sin retorno dentro de la ventana"),
                         ("hito exacto_pct", "Cumplimiento del hito exacto")]:
        base = f"KM {title[:22]}"
        data = matriz(enough, "hito", "modelo", field, list(PRIORITY))
        if milestones:
            data["hito"] = [f"{value}K" for value in milestones]
        bases[base] = data
        chart(retention, base, title, list(PRIORITY),
              priority_note + (f"Solo hitos con al menos {minimum} oportunidades en algún modelo prioritario. "
                               "Quedan posibles retornos tardíos. Los grados son nominales." if field.startswith("sin") else
                               "Un VIN puede regresar a otro grado sin cumplir el hito esperado. Los grados son nominales."),
              "line", "%", "deserción")

    demand = tables["Demanda mensual"].assign(servicios=lambda d: pd.to_numeric(d["servicios"]))
    monthly = demand.groupby(["mes", "escenario"], as_index=False)["servicios"].sum(min_count=1)
    guidance = ("Escenarios estimados. La política de calendario representa oportunidades teóricas. "
                "La demanda base e incrementada son servicios esperados. El parque futuro y su retención realizada se desconocen.")
    monthly_matrix = matriz(monthly, "mes", "escenario", "servicios", list(SCENARIOS))
    bases["Escenarios por mes"] = monthly_matrix
    totals = monthly.groupby("escenario")["servicios"].sum(min_count=1).reindex(SCENARIOS)
    base_volume, improved = totals.loc[list(SCENARIOS[1:])]
    uplift = config["mejora_retorno_pp"]
    forecast_note = (f"{monthly_matrix.iloc[0, 0]} a {monthly_matrix.iloc[-1, 0]}. {num(totals.iloc[0])} oportunidades teóricas, "
                     f"{num(base_volume)} servicios base y {num(improved)} con retención mejorada. "
                     f"El supuesto de +{uplift:g} pp en el retorno regular suma {num(improved-base_volume)} servicios esperados. "
                     if uplift is not None else "El escenario mejorado requiere un supuesto aprobado. ")
    summary = tables["Resumen ejecutivo"].set_index("indicador")["tasa_pct"]
    bias = summary.get("Sesgo de la proyección base", np.nan)
    wape = summary.get("Error absoluto ponderado de la proyección base", np.nan)
    uncertainty = (f"Prueba retrospectiva de la base: sesgo {pct(bias, True)} y error absoluto ponderado {pct(wape)}."
                   if pd.notna(bias) else "La cobertura disponible no permite estimar el error retrospectivo.")
    chart(main, "Escenarios por mes", f"Escenarios preventivos {monthly_matrix.iloc[0, 0][:4]}", list(SCENARIOS),
          forecast_note + uncertainty, "line", "Oportunidades o servicios", "pronóstico mensual")
    annual_totals = monthly.assign(año=monthly["mes"].str[:4]).groupby(["año", "escenario"], as_index=False)["servicios"].sum(min_count=1)
    bases["Escenarios por año"] = matriz(annual_totals, "año", "escenario", "servicios", list(SCENARIOS))
    chart(forecast_page, "Escenarios por año", "Oportunidades y servicios por año proyectado", list(SCENARIOS),
          forecast_note + guidance, "clustered", "Oportunidades o servicios", "pronóstico anual")
    components = demand.groupby(["escenario", "componente"], as_index=False)["servicios"].sum(min_count=1)
    bases["Componentes de demanda"] = matriz(components, "escenario", "componente", "servicios", list(COMPONENTS))
    bases["Componentes de demanda"] = bases["Componentes de demanda"].set_index("escenario").reindex(SCENARIOS).reset_index()
    check_demand(bases["Componentes de demanda"].set_index("escenario").sum(axis=1, min_count=1), totals)
    baseline_components = components[components["escenario"].eq(SCENARIOS[1])].dropna(subset=["servicios"])
    best_component = baseline_components.nlargest(1, "servicios")
    component_note = (f"{best_component.iloc[0]['componente']} aporta {num(best_component.iloc[0]['servicios'])} servicios base. "
                      if not best_component.empty else "Sin contribuciones disponibles en el escenario base. ")
    chart(forecast_page, "Componentes de demanda", "Los cuatro componentes de la demanda", list(COMPONENTS),
          component_note + "Dimensione capacidad según cartera existente y altas estimadas. " + guidance,
          "stacked", "Oportunidades o servicios", "componentes")
    forecast = tables["Demanda por hito"].assign(servicios=lambda d: pd.to_numeric(d["servicios"]))
    forecast["grupo"] = modelo_visual(forecast["modelo"], mapping)
    per_model = forecast.groupby(["grupo", "escenario"], as_index=False)["servicios"].sum()
    check_demand(per_model.groupby("escenario")["servicios"].sum().reindex(SCENARIOS), totals)
    bases["Demanda visual por modelo"] = matriz(per_model, "grupo", "escenario", "servicios", list(SCENARIOS))
    bases["Demanda visual por modelo"] = bases["Demanda visual por modelo"].set_index("grupo").reindex(groups).reset_index()
    best_model = per_model[per_model["escenario"].eq(SCENARIOS[1])].nlargest(1, "servicios")
    model_note = (f"{best_model.iloc[0]['grupo']} concentra {num(best_model.iloc[0]['servicios'])} servicios base. "
                  if not best_model.empty else "Sin volumen base por modelo. ")
    chart(forecast_page, "Demanda visual por modelo", "Volumen proyectado por modelo", list(SCENARIOS),
          model_note + "Use el detalle por hito para programar capacidad y repuestos. " + uncertainty,
          "clustered", "Oportunidades o servicios", "demanda por modelo")
    forecast["Hito"] = forecast["hito proyectado"].map(lambda v: f"{int(v)}K" if pd.notna(v) else "Sin hito")
    by_grade = forecast.groupby(["escenario", "grupo", "hito proyectado", "Hito"], dropna=False, as_index=False)[
        ["servicios", "servicios hito exacto"]].sum()
    check_demand(by_grade.groupby("escenario")["servicios"].sum().reindex(SCENARIOS), totals)
    bases["Demanda grupo e hito"] = by_grade
    base_grades = by_grade[by_grade["escenario"].eq(SCENARIOS[1])].copy()
    base_grades["orden"] = pd.to_numeric(base_grades["hito proyectado"]).fillna(float("inf"))
    by_stage = base_grades.groupby(["orden", "Hito"], as_index=False)["servicios"].sum()
    stages = by_stage.nsmallest(12, "orden")["Hito"].tolist()
    remaining = base_grades.loc[~base_grades["Hito"].isin(stages), "servicios"].sum()
    base_grades["Hito"] = base_grades["Hito"].where(base_grades["Hito"].isin(stages), "Otros hitos o sin hito")
    grade_matrix = matriz(base_grades.groupby(["Hito", "grupo"], as_index=False)["servicios"].sum(),
                          "Hito", "grupo", "servicios", groups)
    bases["Hitos de demanda base"] = grade_matrix.set_index("Hito").reindex(
        stages + (["Otros hitos o sin hito"] if remaining > 0 else []) or ["Sin datos"]).reset_index()
    if pd.notna(base_volume) and not np.isclose(grade_matrix[groups].sum().sum(), base_volume):
        raise ValueError("Los hitos de demanda base no suman el escenario base.")
    best_grade = by_stage.nlargest(1, "servicios")
    backlog = tables["Backlog"]["oportunidades"].sum()
    kind = tables["Demanda por tipo"]
    reactivated = kind[kind["escenario"].eq(SCENARIOS[1]) & kind["tipo"].eq("Reactivación preventiva estimada")]["servicios"].sum()
    grade_note = (f"El hito {best_grade.iloc[0]['Hito']} aporta {num(best_grade.iloc[0]['servicios'])} servicios base. "
                  if not best_grade.empty else "Sin hitos con volumen base. ")
    chart(forecast_page, "Hitos de demanda base", "Demanda base por grado nominal y modelo", groups,
          grade_note + f"Hay {num(backlog)} oportunidades vencidas al corte y {num(reactivated)} reactivaciones preventivas esperadas. "
          "Revise por separado el backlog y la demanda regular al programar contactos.", "stacked", "Servicios esperados", "demanda por hito")

    visit_factors = tables["Factores anuales"].dropna(subset=["visitas"]).copy()
    metrics = ["vin_atendidos", "visitas por vin", "visitas"]
    covered = visit_factors[visit_factors["cobertura"].eq("Dentro de cobertura")]
    reference = covered.iloc[0] if not covered.empty else visit_factors.iloc[0]
    index_data = visit_factors[metrics].div(reference[metrics].astype(float)).mul(100)
    index_data.columns = ["VIN atendidos", "Visitas por VIN", "Visitas"]
    index_data.insert(0, "Año", visit_factors["periodo"] + visit_factors["cobertura"].map(
        lambda s: " (parcial)" if "Parcial" in s else ""))
    bases["Frecuencia y alcance"] = index_data
    latest = visit_factors.iloc[-1]
    chart(factors, "Frecuencia y alcance", "Volumen, alcance y frecuencia", list(index_data.columns[1:]),
          f"En {latest['periodo']} se observaron {num(latest['visitas'])} visitas, {num(latest['vin_atendidos'])} VIN y "
          f"{num(latest['visitas por vin'], 2)} visitas por VIN. La frecuencia y el alcance explican aritméticamente el volumen. "
          f"Índice 100 en {reference['periodo']}. La mezcla de cohortes y modelos afecta la lectura. {SAP}", "line", "Índice")
    lagged = tables["Factores y ventas"].dropna(subset=["entregas 6m antes", "visitas"]).copy()
    lag_values = lagged[["entregas 6m antes", "visitas"]].div(lagged[["entregas 6m antes", "visitas"]].mean()).mul(100)
    lag_values.insert(0, "Mes", lagged["mes"])
    if lag_values.empty:
        lag_values = pd.DataFrame({"Mes": ["Sin datos"], "entregas 6m antes": [np.nan], "visitas": [np.nan]})
    bases["Ventas y visitas con rezago"] = lag_values
    coeff = tables["Rezagos retail"].set_index("rezago meses").loc[6]
    chart(factors, "Ventas y visitas con rezago", "Entregas seis meses antes y visitas", ["entregas 6m antes", "visitas"],
          f"La prueba de rezago usa {num(coeff['pares'])} meses comparables y arroja una correlación de {num(coeff['correlación'], 2)}. "
          f"Los índices se expresan sobre el promedio de cada serie. La asociación no identifica causas. {SAP}", "line", "Índice")

    split = park[park["vista"].eq("Comercial") & park["modelo"].eq(TOTAL)].set_index("parque")
    headline = (f"{num(comp.iloc[0]['observado'])} VIN observados | "
                f"PANA {num(split['parque_observado'].get('PANA', 0))} · NOPANA {num(split['parque_observado'].get('NOPANA', 0))} | "
                f"Corte {cutoff:%d/%m/%Y}")
    return bases, sections, mapping, groups, headline, priorities


def check_demand(by_scope, totals):
    if not np.allclose(by_scope.reindex(totals.index).to_numpy(dtype=float),
                       totals.to_numpy(dtype=float), equal_nan=True):
        raise ValueError("El desglose visual de demanda no reconcilia con los escenarios.")
