"""Volúmenes históricos, comparaciones, factores y lealtad agregada."""

import numpy as np
import pandas as pd

from datos import UNKNOWN
from retencion import estado_periodo


def volumen(orders, visits, preventive, keys):
    cols = ["órdenes", "órdenes_preventivas", "órdenes_no_preventivas", "visitas",
            "visitas_preventivas", "visitas_solo_no_preventivas", "visitas_mixtas", "vin_atendidos",
            "vin_preventivos"]

    def aggregate(frame):
        def count(data, col):
            return data.groupby(keys)[col].nunique() if keys else data[col].nunique()

        def size(data):
            return data.groupby(keys).size() if keys else len(data)

        return [
            count(frame, "orden"), count(frame[frame["preventivo"]], "orden"),
            count(frame[~frame["preventivo"]], "orden"), size(visits), size(preventive),
            size(visits[~visits["preventivo"]]), size(visits[visits["preventivo"] & ~visits["todos_preventivos"]]),
            count(visits, "vin"), count(preventive, "vin"),
        ]

    values = aggregate(orders)
    if keys:
        out = pd.concat(dict(zip(cols, values)), axis=1).fillna(0).astype(int).reset_index()
    else:
        out = pd.DataFrame([values], columns=cols)
    out["visitas por vin"] = out["visitas"] / out["vin_atendidos"].replace(0, np.nan)
    out["visitas comerciales con preventivo"] = out["visitas"] - out["visitas_solo_no_preventivas"]
    out["proporción visitas con preventivo_pct"] = out["visitas comerciales con preventivo"] / out["visitas"].replace(0, np.nan)
    return out


def evolucion(orders, visits, preventive, start, cutoff, freq):
    def annotate(frame):
        return frame.assign(periodo=frame["fecha"].dt.to_period(freq).astype(str))

    o, v, p = map(annotate, (orders, visits, preventive))
    total = volumen(o, v, p, ["periodo"]).assign(parque="TOTAL", modelo="TOTAL")
    model = volumen(o, v, p, ["periodo", "modelo"]).assign(parque="TOTAL")
    segmented = volumen(o, v, p, ["periodo", "parque", "modelo"])
    calendar = pd.DataFrame({"periodo": pd.period_range(start, cutoff, freq=freq).astype(str)})
    total = calendar.merge(total, on="periodo", how="left")
    total[["parque", "modelo"]] = "TOTAL"
    out = pd.concat([total, model, segmented], ignore_index=True)
    status = {}
    source_months = set(orders["fecha"].dt.to_period("M").unique())
    for period in pd.period_range(start, cutoff, freq=freq):
        label = estado_periodo(period.start_time, period.end_time.normalize(), start, cutoff)
        inner = pd.period_range(max(start, period.start_time), min(cutoff, period.end_time), freq="M")
        if not set(inner).issubset(source_months):
            label += " / Meses sin registros de taller"
        status[str(period)] = label
    out["cobertura"] = out["periodo"].map(status)
    return out[["periodo", "parque", "modelo", "cobertura", *[c for c in out if c not in
                                                               ["periodo", "parque", "modelo", "cobertura"]]]]


def comparaciones(orders, visits, preventive, opportunities, monthly, vehicles, coverage, start, cutoff, config):
    """Contrasta 2026 con el mismo intervalo calendario de cada año observado."""
    months = set(orders["fecha"].dt.to_period("M").unique())
    end = min(pd.Timestamp("2026-12-31"), cutoff)
    rows = []
    if end.year < 2026:
        return pd.DataFrame()

    def summarize(begin, stop):
        def selection(frame):
            return frame[frame["fecha"].between(begin, stop)]

        o, v, p = map(selection, (orders, visits, preventive))
        res = pd.concat([volumen(o, v, p, ["modelo"]), volumen(o, v, p, []).assign(modelo="TOTAL")])
        eligible = opportunities[opportunities["origen"].ge(start) & opportunities["esperada"].ge(begin) &
                                 opportunities["esperada"].add(pd.Timedelta(days=config["ventana_retorno_dias"])).le(stop)]
        kpi = eligible.groupby("modelo").agg(elegibles=("vin", "size"), retornos=("en ventana", "sum"),
                                             exactos=("exacto en ventana", "sum")).reset_index()
        total = pd.DataFrame([{"modelo": "TOTAL", "elegibles": len(eligible), "retornos": eligible["en ventana"].sum(),
                               "exactos": eligible["exacto en ventana"].sum()}])
        res = res.merge(pd.concat([kpi, total]), on="modelo", how="outer")
        res["participación_pct"] = res["visitas"] / len(v) if len(v) else np.nan
        res["participación preventiva_pct"] = res["visitas_preventivas"] / len(p) if len(p) else np.nan
        res["retención_pct"] = res["retornos"] / res["elegibles"].replace(0, np.nan)
        res["exactos_pct"] = res["exactos"] / res["elegibles"].replace(0, np.nan)
        covered_retail = coverage.iloc[0]["primera_fecha"] <= begin and coverage.iloc[0]["última_fecha"] >= stop
        for label, mask, frame in [
            ("entregas_pana", vehicles["entrega"].between(begin, stop), vehicles),
            ("capturas NOPANA", vehicles["parque"].eq("NOPANA") & vehicles["captura"].between(begin, stop), vehicles),
        ]:
            values = frame[mask].groupby("modelo").size()
            res[label] = res["modelo"].map(values).fillna(0).where(res["modelo"].ne("TOTAL"), mask.sum())
            if label == "entregas_pana" and not covered_retail:
                res[label] = np.nan
        for label, frame in (("activos comerciales", orders), ("activos preventivos", orders[orders["preventivo"]])):
            entry = frame["vin"].map(entries)
            active = frame[frame["fecha"].gt(stop - pd.DateOffset(months=config["meses_actividad"])) &
                           frame["fecha"].le(stop) & frame["fecha"].ge(entry)]
            res[label] = res["modelo"].map(active.groupby("modelo")["vin"].nunique()).fillna(0)
            res[label] = res[label].where(res["modelo"].ne("TOTAL"), active["vin"].nunique())
        last_full_month = stop.to_period("M") if stop.is_month_end else stop.to_period("M") - 1
        flow_months = pd.period_range(begin, last_full_month, freq="M").astype(str)
        for view in ("Comercial", "Preventiva"):
            m = monthly[monthly["mes"].isin(flow_months) & monthly["vista"].eq(view) & monthly["parque"].eq("TOTAL")]
            flows = m.groupby("modelo")[["reactivación", "nueva_inactividad"]].sum(min_count=len(flow_months))
            for col in flows:
                res[f"{col} {view.lower()}"] = res["modelo"].map(flows[col])
        return res

    entries = vehicles.set_index("vin")["ingreso"]
    for prior in range(start.year, 2026):
        for first_month in (1, 4):
            begin = pd.Timestamp(2026, first_month, 1)
            ref_start = begin.replace(year=prior)
            ref_end = end.replace(year=prior)
            if begin > end:
                continue
            if first_month == 4 and prior != 2025:
                continue
            name = "Sensibilidad desde abril" if first_month == 4 else "Mismo intervalo desde enero"
            complete = (start <= ref_start and start <= begin and
                        set(pd.period_range(ref_start, ref_end, freq="M")).issubset(months) and
                        set(pd.period_range(begin, end, freq="M")).issubset(months))
            status = ("Comparable con advertencia SAP Q1 2025" if prior == 2025 and first_month == 1
                      else "Intervalos observados")
            if not complete:
                rows.append(pd.DataFrame([{"año previo": prior, "comparación": name, "modelo": "TOTAL",
                                           "cobertura": "Intervalo sin cobertura suficiente",
                                           "inicio 2026": begin, "fin 2026": end,
                                           "inicio previo": ref_start, "fin previo": ref_end}]))
                continue
            now = summarize(begin, end)
            before = summarize(ref_start, ref_end)
            result = now.merge(before, on="modelo", how="outer", suffixes=(" 2026", " previo"))
            for metric in ["visitas", "visitas_preventivas", "vin_atendidos", "activos comerciales", "activos preventivos",
                           "entregas_pana", "capturas NOPANA", "reactivación comercial", "reactivación preventiva",
                           "nueva_inactividad comercial", "nueva_inactividad preventiva", "visitas por vin"]:
                x, y = result[f"{metric} 2026"], result[f"{metric} previo"]
                if metric in {"visitas", "visitas_preventivas", "vin_atendidos"}:
                    x, y = x.fillna(0), y.fillna(0)
                    result[f"{metric} 2026"], result[f"{metric} previo"] = x, y
                result[f"Δ {metric}"] = x - y
                result[f"Δ {metric}_pct"] = (x - y) / y.replace(0, np.nan)
            for metric in ["participación", "participación preventiva", "retención", "exactos"]:
                result[f"Δ {metric} pp"] = (result[f"{metric}_pct 2026"] - result[f"{metric}_pct previo"]) * 100
            enough = result[["elegibles 2026", "elegibles previo"]].ge(config["muestra_minima"]).all(axis=1)
            delta = result["Δ retención pp"]
            result["lectura de retención"] = np.select(
                [enough & delta.gt(0), enough & delta.lt(0), enough & delta.eq(0)],
                ["Mejora observada", "Deterioro observado", "Sin variación"], default="Muestra insuficiente",
            )
            rows.append(result.assign(**{"año previo": prior, "comparación": name, "cobertura": status,
                                         "inicio 2026": begin, "fin 2026": end,
                                         "inicio previo": ref_start, "fin previo": ref_end}))
    if not rows:
        return pd.DataFrame()
    report = pd.concat(rows, ignore_index=True)
    left = ["año previo", "comparación", "modelo", "cobertura", "inicio 2026", "fin 2026", "inicio previo", "fin previo"]
    return report[left + [col for col in report if col not in left]]


def factores(orders, visits, preventive, vehicles, monthly, coverage):
    retail = vehicles[vehicles["entrega"].notna()].copy()
    annual = evolucion(orders, visits, preventive, coverage.iloc[1]["primera_fecha"], coverage.iloc[1]["última_fecha"], "Y")
    annual = annual[annual["modelo"].eq("TOTAL")].copy()
    annual["visitas reconstruidas"] = annual["vin_atendidos"] * annual["visitas por vin"]
    annual["descuadre"] = annual["visitas"] - annual["visitas reconstruidas"]
    dates = visits.merge(vehicles[["vin", "entrega", "ingreso"]], on="vin", validate="many_to_one")
    dates["cohorte"] = dates["ingreso"].dt.strftime("%Y-%m").fillna(UNKNOWN)
    age = (dates["fecha"] - dates["entrega"]).dt.days
    dates["edad al visitar"] = pd.cut(age, [-1, 364, 729, 1094, 1824, np.inf],
                                     labels=["0–11 meses", "12–23 meses", "24–35 meses", "36–59 meses", "60+ meses"])
    dates["edad al visitar"] = dates["edad al visitar"].astype("string").fillna(UNKNOWN)
    dates["año visita"] = dates["fecha"].dt.year
    dimensions = ["año visita", "parque", "modelo", "sede", "cohorte", "edad al visitar"]
    mix = dates.groupby(dimensions).agg(visitas=("vin", "size"), vin_atendidos=("vin", "nunique"),
                                       visitas_con_preventivo=("preventivo", "sum")).reset_index()

    park = monthly[monthly["vista"].eq("Comercial") & monthly["modelo"].eq("TOTAL") & monthly["parque"].eq("TOTAL")]
    sales = retail.groupby(retail["entrega"].dt.strftime("%Y-%m")).size().rename("entregas")
    monthly_vol = visits.groupby(visits["fecha"].dt.strftime("%Y-%m")).size().rename("visitas")
    lagged = park[["mes", "cobertura", "capturas_comerciales", "capturas_preventivas", "reactivación",
                   "nueva_inactividad"]].set_index("mes").join([sales, monthly_vol])
    for lag in (1, 3, 6, 12):
        lagged[f"entregas {lag}m antes"] = lagged["entregas"].shift(lag)
    clean = lagged["cobertura"].eq("Dentro de cobertura")
    correlations = []
    for lag in (0, 1, 3, 6, 12):
        sales_label = "entregas" if not lag else f"entregas {lag}m antes"
        pairs = lagged.loc[clean & clean.shift(lag, fill_value=False), [sales_label, "visitas"]].dropna()
        corr = pairs.iloc[:, 0].corr(pairs.iloc[:, 1]) if len(pairs) > 2 else np.nan
        correlations.append((lag, len(pairs), corr))
    return annual, mix, lagged.reset_index(), pd.DataFrame(correlations, columns=["rezago meses", "pares", "correlación"])


def lealtad(visits, start, cutoff, activity_months):
    known = visits.dropna(subset=["cliente_validado"]).sort_values(["fecha", "vin", "visita"])
    grouped = known.groupby("cliente_validado", sort=False)
    first = grouped["fecha"].min()
    last = grouped["fecha"].max()
    previous = grouped["fecha"].shift()
    known = known.assign(reactivación=previous.notna() & known["fecha"].gt(previous + pd.DateOffset(months=activity_months)))
    pairs = known.groupby(["cliente_validado", "vin"]).size()
    customer_visits = grouped.size()
    per_vin = known.groupby("vin")["cliente_validado"].nunique()
    returning = customer_visits.gt(1)
    active = last.gt(cutoff - pd.DateOffset(months=activity_months))
    reactivated = known.loc[known["reactivación"], "cliente_validado"].nunique()
    metrics = [
        ("Visitas con cliente vinculado al maestro", len(known), len(visits)),
        ("Clientes recurrentes", returning.sum(), len(customer_visits)),
        ("Clientes activos al corte", active.sum(), len(customer_visits)),
        ("Clientes inactivos al corte", (~active).sum(), len(customer_visits)),
        ("Clientes con reactivación observada", reactivated, len(customer_visits)),
        ("Visitas por cliente vinculado", len(known), len(customer_visits)),
        ("Clientes que repiten con el mismo VIN", pairs[pairs.gt(1)].index.get_level_values(0).nunique(), len(customer_visits)),
        ("Clientes con más de un VIN observado", grouped["vin"].nunique().gt(1).sum(), len(customer_visits)),
        ("VIN atendidos con clientes asociados distintos", per_vin.gt(1).sum(), len(per_vin)),
        ("Pares cliente–VIN con visitas repetidas", pairs.gt(1).sum(), len(pairs)),
    ]
    summary = pd.DataFrame(metrics, columns=["indicador", "numerador", "denominador"])
    summary["resultado"] = summary["numerador"] / summary["denominador"].replace(0, np.nan)
    months = []
    for month in pd.period_range(start, cutoff, freq="M"):
        end = min(cutoff, month.end_time.normalize())
        past = known[known["fecha"].le(end)]
        observed = past[past["fecha"].ge(month.start_time)]
        latest = past.groupby("cliente_validado")["fecha"].max()
        active = latest.gt(end - pd.DateOffset(months=activity_months))
        months.append((str(month), len(latest), int(active.sum()), int((~active).sum()),
                       int(first.between(month.start_time, end).sum()), observed["cliente_validado"].nunique(),
                       observed.loc[observed["reactivación"], "cliente_validado"].nunique(), len(observed)))
    return summary, pd.DataFrame(months, columns=["mes", "clientes observados", "activos", "inactivos",
                                                "primeros observados", "clientes atendidos", "reactivados", "visitas vinculadas"])
