"""Oportunidades preventivas, cohortes y movimientos del parque."""

import numpy as np
import pandas as pd

from datos import SAP_END, SAP_START, UNKNOWN, secuencia


def siguiente(hito):
    return 5 if hito == 1 else hito + 5


def estado_periodo(start, end, observed_start, observed_end):
    labels = []
    if start < observed_start or end > observed_end:
        labels.append("Parcial")
    if start <= SAP_END and end >= SAP_START:
        labels.append("SAP Q1 2025")
    return " / ".join(labels) or "Dentro de cobertura"


def oportunidades(vehicles, preventive, start, cutoff, config):
    usable = preventive.merge(vehicles[["vin", "entrega"]], on="vin", validate="many_to_one")
    usable = usable[usable["fecha"].le(cutoff) & (usable["entrega"].isna() | usable["fecha"].ge(usable["entrega"]))]
    usable = secuencia(usable)
    histories = {vin: g[["fecha", "hito"]].itertuples(index=False, name=None)
                 for vin, g in usable[usable["avance"]].groupby("vin", sort=False)}
    rows = []
    lag = pd.Timedelta(days=config["ventana_retorno_dias"])
    for vehicle in vehicles.itertuples(index=False):
        if pd.notna(vehicle.ingreso) and vehicle.ingreso > cutoff:
            continue
        history = list(histories.get(vehicle.vin, ()))
        cohort = vehicle.ingreso.strftime("%Y-%m") if pd.notna(vehicle.ingreso) else UNKNOWN
        delivery = vehicle.entrega

        def add(hito, origin, due, result, tipo):
            date, observed = result if result else (pd.NaT, None)
            mature = origin >= start and due + lag <= cutoff
            returned = pd.notna(date)
            within = returned and date <= due + lag
            exact = returned and observed == hito
            rows.append((vehicle.vin, vehicle.parque, vehicle.modelo, vehicle.año, cohort, tipo, hito,
                         origin, due, date, observed, origin >= start, mature, returned, within,
                         exact, within and exact, exact and abs((date - due).days) <= 30,
                         returned and not within, not returned and due + pd.DateOffset(months=12) <= cutoff))

        if pd.notna(delivery):
            add(1, delivery, delivery + pd.DateOffset(months=1), next(iter(history), None), "Entrega")
            next_5 = next((item for item in history if item[1] >= 5), None)
            add(5, delivery, delivery + pd.DateOffset(months=6), next_5, "Entrega")
        for index, (origin, observed) in enumerate(history):
            if observed == 1 and pd.notna(delivery):
                continue
            result = history[index + 1] if index + 1 < len(history) else None
            add(siguiente(observed), origin, origin + pd.DateOffset(months=6), result, "Ciclo observado")

    names = ["vin", "parque", "modelo", "año", "cohorte", "tipo", "hito", "origen", "esperada", "retorno",
             "hito observado", "origen cubierto", "madura", "retorno observado", "en ventana",
             "exacto observado", "exacto en ventana", "puntual", "retorno tardío", "atraso 12m"]
    result = pd.DataFrame(rows, columns=names)
    for col in ("origen", "esperada", "retorno"):
        result[col] = pd.to_datetime(result[col])
    return result


def tasas(frame, keys, minimum):
    eligible = frame[frame["madura"]]
    result = eligible.groupby(keys, dropna=False, sort=True).agg(
        oportunidades=("vin", "size"), vin_elegibles=("vin", "nunique"),
        retornos_90d=("en ventana", "sum"), exactos_90d=("exacto en ventana", "sum"),
        retornos_observados=("retorno observado", "sum"), exactos_observados=("exacto observado", "sum"),
        puntuales=("puntual", "sum"), retornos_tardíos=("retorno tardío", "sum"),
    ).reset_index()
    denom = result["oportunidades"]
    result["sin_retorno_90d"] = denom - result["retornos_90d"]
    result["sin_hito_exacto_90d"] = denom - result["exactos_90d"]
    result["sin_retorno_observado"] = denom - result["retornos_observados"]
    result["retención_90d_pct"] = result["retornos_90d"] / denom
    result["hito_exacto_90d_pct"] = result["exactos_90d"] / denom
    result["retorno_eventual_pct"] = result["retornos_observados"] / denom
    result["adherencia_pct"] = result["exactos_observados"] / result["retornos_observados"].replace(0, np.nan)
    result["puntualidad_pct"] = result["puntuales"] / result["exactos_observados"].replace(0, np.nan)
    result["muestra pequeña"] = denom.lt(minimum)
    return result


def acumulados(vehicles, preventive, start, cutoff, config):
    """Cohortes PANA con madurez uniforme por fecha de entrega y hito nominal."""
    valid = preventive[preventive["avance"]].merge(vehicles[["vin", "entrega"]], on="vin")
    valid = valid[valid["fecha"].ge(valid["entrega"]) & valid["fecha"].le(cutoff)]
    exact = valid.groupby(["vin", "hito"])["fecha"].min()
    p = vehicles[vehicles["entrega"].between(start, cutoff)][["vin", "modelo", "año", "entrega"]].copy()
    p["cohorte"] = p["entrega"].dt.strftime("%Y-%m")
    rows = []
    lag = pd.Timedelta(days=config["ventana_retorno_dias"])
    for hito in sorted(preventive["hito"].dropna().unique()):
        due = p["entrega"] + pd.DateOffset(months=1 if hito == 1 else (hito // 5) * 6)
        group = p.loc[due.add(lag).le(cutoff)].copy()
        keys = pd.MultiIndex.from_arrays([group["vin"], [hito] * len(group)])
        result = exact.reindex(keys).to_numpy()
        group["alcanzaron"] = pd.notna(result)
        group["alcanzaron_en_ventana"] = pd.to_datetime(result) <= (due.loc[group.index] + lag).to_numpy()
        group["hito"] = hito
        rows.append(group)
    if not rows:
        return pd.DataFrame(columns=["modelo", "año", "cohorte", "hito", "elegibles", "alcanzaron",
                                     "alcanzaron_en_ventana", "alcance_pct", "alcance_en_ventana_pct", "muestra pequeña"])
    result = pd.concat(rows).groupby(["modelo", "año", "cohorte", "hito"], as_index=False).agg(
        elegibles=("vin", "size"), alcanzaron=("alcanzaron", "sum"),
        alcanzaron_en_ventana=("alcanzaron_en_ventana", "sum"),
    )
    result["alcance_pct"] = result["alcanzaron"] / result["elegibles"]
    result["alcance_en_ventana_pct"] = result["alcanzaron_en_ventana"] / result["elegibles"]
    result["muestra pequeña"] = result["elegibles"].lt(config["muestra_minima"])
    return result


FLOWS = ["primera_activación", "reactivación", "nueva_inactividad", "entregas_pana",
         "capturas_comerciales", "capturas_preventivas"]
STOCKS = ["cierre", "parque_observado", "nunca_atendidos", "inactivos_previos", "vigencia_pct"]


def movimientos(vehicles, orders, start, cutoff, months):
    """Compara estados observados a fin de mes, con las órdenes como evidencia de actividad."""
    frame = vehicles.set_index("vin").sort_index()
    orders = orders.sort_values("fecha")
    groups = ["parque", "modelo"]
    dates = pd.period_range(start, cutoff, freq="M")
    # El parque PANA entra por entrega. Las atenciones previas se conservan en el histórico
    # de taller, pero no activan el parque PANA antes de que exista una entrega válida.
    entry = orders["vin"].map(frame["ingreso"])
    valid = orders[orders["fecha"].ge(entry)]
    first_com = valid.groupby("vin")["fecha"].min().reindex(frame.index)
    first_prev = valid[valid["preventivo"]].groupby("vin")["fecha"].min().reindex(frame.index)
    frame["primera_comercial"] = first_com
    frame["primera_preventiva"] = first_prev
    frames = []
    detail = frame.copy()
    for perspective, history, first in (("Comercial", valid, first_com),
                                        ("Preventiva", valid[valid["preventivo"]], first_prev)):
        previous = pd.Series(False, index=frame.index)
        previous_end = start - pd.Timedelta(days=1)
        last = pd.Series(pd.NaT, dtype="datetime64[ns]", index=frame.index)
        for index, month in enumerate(dates):
            month_end = month.end_time.normalize()
            end = min(cutoff, month_end)
            observed = history[history["fecha"].gt(previous_end) & history["fecha"].le(end)]
            last.update(observed.groupby("vin")["fecha"].max())
            exists = frame["ingreso"].le(end)
            active = exists & last.gt(end - pd.DateOffset(months=months))
            ever = exists & first.le(end)
            first_in_month = first.gt(previous_end) & first.le(end)
            rows = frame[groups].assign(
                apertura=previous.astype(int), primera_activación=active & ~previous & first_in_month,
                reactivación=active & ~previous & ~first_in_month, nueva_inactividad=previous & ~active,
                cierre=active, parque_observado=exists, nunca_atendidos=exists & ~ever,
                inactivos_previos=ever & ~active,
                entregas_pana=frame["entrega"].gt(previous_end) & frame["entrega"].le(end),
                capturas_comerciales=frame["parque"].eq("NOPANA") & first_com.gt(previous_end) & first_com.le(end),
                capturas_preventivas=frame["parque"].eq("NOPANA") & first_prev.gt(previous_end) & first_prev.le(end),
            )
            groupings = []
            for by in (groups, ["parque"], ["modelo"], []):
                agg = rows.groupby(by).sum().reset_index() if by else rows.drop(columns=groups).sum().to_frame().T
                for col in groups:
                    if col not in by:
                        agg[col] = "TOTAL"
                groupings.append(agg)
            result = pd.concat(groupings, ignore_index=True)
            result.insert(0, "mes", month.strftime("%Y-%m"))
            result.insert(1, "vista", perspective)
            result["corte"] = end
            result["cobertura"] = "Base observada" if index == 0 else estado_periodo(month.start_time, month_end, start, cutoff)
            if index == 0:
                result[["apertura", *FLOWS[:3]]] = np.nan
            frames.append(result)
            previous, previous_end = active, end
        detail[f"última_{perspective.lower()}"] = last
        detail[f"activa_{perspective.lower()}"] = previous

    monthly = pd.concat(frames, ignore_index=True)
    monthly["cambio_neto"] = monthly["cierre"] - monthly["apertura"]
    monthly["descuadre"] = (monthly["apertura"] + monthly["primera_activación"] + monthly["reactivación"]
                            - monthly["nueva_inactividad"] - monthly["cierre"])
    monthly["vigencia_pct"] = monthly["cierre"] / (monthly["parque_observado"] - monthly["nunca_atendidos"]).replace(0, np.nan)
    grouping = ["vista", *groups]
    base = monthly["cierre"].where(monthly["cierre"].gt(0) & monthly["cobertura"].eq("Dentro de cobertura"))
    base = base.groupby([monthly[key] for key in grouping]).transform("first")
    available = monthly["cierre"].gt(0) & base.eq(monthly["cierre"]) & monthly["cobertura"].eq("Dentro de cobertura")
    established = available.groupby([monthly[key] for key in grouping]).cummax()
    monthly["índice_base_100"] = (monthly["cierre"] / base * 100).where(established)
    return monthly, detail.reset_index()


def resumir_movimientos(monthly, freq, start, cutoff):
    report = monthly.assign(periodo=pd.PeriodIndex(monthly["mes"], freq="M").asfreq(freq))
    keys = ["periodo", "vista", "parque", "modelo"]
    grouped = report.groupby(keys, sort=True)
    first = report.drop_duplicates(keys).set_index(keys)
    last = report.drop_duplicates(keys, keep="last").set_index(keys)
    out = last[[*STOCKS, "índice_base_100", "corte"]].join(first[["apertura"]]).join(grouped[FLOWS].sum(min_count=1))
    out.loc[out["apertura"].isna(), FLOWS[:3]] = np.nan
    out["cambio_neto"] = out["cierre"] - out["apertura"]
    out["descuadre"] = out["apertura"] + out["primera_activación"] + out["reactivación"] - out["nueva_inactividad"] - out["cierre"]
    periods = out.index.get_level_values("periodo")
    out["cobertura"] = [estado_periodo(p.start_time, p.end_time.normalize(), start, cutoff) for p in periods]
    out = out.reset_index()
    prior = out[["periodo", *keys[1:], "cierre", "cobertura"]].copy()
    prior["periodo"] = prior["periodo"] + (4 if freq == "Q" else 1)
    out = out.merge(prior.rename(columns={"cierre": "cierre previo", "cobertura": "cobertura previa"}), on=keys, how="left")
    comparable = out["cobertura"].eq("Dentro de cobertura") & out["cobertura previa"].eq("Dentro de cobertura")
    out["variación interanual_pct"] = ((out["cierre"] - out["cierre previo"]) / out["cierre previo"].replace(0, np.nan)).where(comparable)
    out["periodo"] = out["periodo"].astype(str)
    return out
