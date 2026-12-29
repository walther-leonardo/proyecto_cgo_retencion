"""Ejecuta el análisis local de CGO Retención."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from datos import EXCLUDED, SAP_END, SAP_START, fechas, modelo, preparar
from excel import exportar
from fuentes import FILES, ROOT, load_sources
from historico import comparaciones, evolucion, factores, lealtad
from pronostico import COMPONENTS, SCENARIOS, proyectar
from retencion import acumulados, movimientos, oportunidades, resumir_movimientos, tasas


def configuracion(path):
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    for key in ("meses_pronostico", "meses_calibracion", "ventana_retorno_dias", "meses_actividad", "muestra_minima"):
        if type(config.get(key)) is not int or config[key] < 1:
            raise ValueError(f"{key} debe ser un entero positivo.")
    config.setdefault("umbral_modelo_visual", 0.05)
    for key, maximum in (("mejora_retorno_pp", 100), ("probabilidad_recuperacion", 1), ("umbral_modelo_visual", 1)):
        value = config.get(key)
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= maximum):
            raise ValueError(f"{key} debe estar entre 0 y {maximum}.")
    return config


def entrada_opcional(config, key, required):
    path = config.get(key)
    if not path:
        return None
    frame = pd.read_csv(ROOT / path, encoding="utf-8-sig", dtype="string")
    if not set(required).issubset(frame):
        raise ValueError(f"{key} requiere las columnas {', '.join(required)}.")
    return frame


def leer_plan(config):
    plan = entrada_opcional(config, "plan_retail", ["mes", "modelo", "entregas"])
    if plan is None:
        return None
    if not plan["mes"].str.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", na=False).all():
        raise ValueError("El plan retail requiere meses AAAA-MM.")
    plan["mes"] = pd.PeriodIndex(plan["mes"], freq="M")
    original = plan["modelo"]
    plan["modelo"] = modelo(original)
    excluded = plan["modelo"].isin(EXCLUDED)
    audit = {"Alias corregidos del plan retail": int(original.str.strip().str.upper().ne(plan["modelo"]).sum()),
             "Filas excluidas del plan retail por GLORY o MDX": int(excluded.sum())}
    plan = plan[~excluded].copy()
    plan["entregas"] = pd.to_numeric(plan["entregas"], errors="coerce")
    if (plan["modelo"].isna().any() or plan["entregas"].isna().any() or
            not np.isfinite(plan["entregas"]).all() or plan["entregas"].lt(0).any() or
            plan["entregas"].mod(1).ne(0).any() or plan.duplicated(["mes", "modelo"]).any()):
        raise ValueError("El plan retail requiere modelos válidos, entregas enteras y una fila por mes y modelo.")
    plan = plan[["mes", "modelo", "entregas"]]
    plan.attrs["auditoría"] = audit
    return plan


def leer_eventos(config):
    events = entrada_opcional(config, "eventos", ["fecha", "evento"])
    columns = ["fecha", "evento", "sede", "notas"]
    if events is None:
        return pd.DataFrame(columns=columns)
    events["fecha"] = fechas(events["fecha"])
    if events["fecha"].isna().any() or events["evento"].fillna("").str.strip().eq("").any():
        raise ValueError("Cada evento requiere fecha y descripción válidas.")
    return events.reindex(columns=columns).sort_values("fecha")


def validar(vehicles, orders, visits, preventive, opp, snowball, detail, forecast, cutoff, config):
    """Reconciliaciones antes de escribir el libro, sin imprimir identificadores."""
    checks = []

    def control(label, violations):
        checks.append((label, int(violations)))
        if violations:
            raise ValueError(f"{label}. Diferencias: {violations}.")

    control("VIN único en parque observado", vehicles["vin"].duplicated().sum())
    control("Visitas asignadas a PANA o NOPANA", (~visits["parque"].isin(["PANA", "NOPANA"])).sum())
    control("Filas normalizadas conciliadas con visitas comerciales", abs(len(orders) - visits["filas"].sum()))
    control("Filas preventivas conciliadas con visitas preventivas", abs(orders["preventivo"].sum() - preventive["filas"].sum()))
    for priority, frame in (("comerciales", visits), ("preventivas", preventive)):
        control(f"Ventana anclada de visitas {priority}", (frame["fin"] - frame["fecha"]).dt.days.gt(7).sum())
    control("Una oportunidad por VIN e hito", opp.duplicated(["vin", "hito"]).sum())
    control("Ventana madura observable en el corte",
            (opp["madura"] & (opp["esperada"] + pd.Timedelta(days=config["ventana_retorno_dias"]) > cutoff)).sum())
    control("Adherencia en ventana exige retorno en ventana", (opp["exacto en ventana"] & ~opp["en ventana"]).sum())
    control("Retornos entre el origen y el corte",
            (opp["retorno observado"] & (opp["retorno"].lt(opp["origen"]) | opp["retorno"].gt(cutoff))).sum())
    control("Stock y movimientos conciliados por mes, parque y modelo", snowball["descuadre"].fillna(0).ne(0).sum())
    stock = snowball.pivot(index=["mes", "parque", "modelo"], columns="vista", values="cierre")
    control("Actividad preventiva dentro de actividad comercial en todos los cortes",
            stock["Preventiva"].gt(stock["Comercial"]).sum())
    control("VIN preventivamente activos dentro de VIN comercialmente activos",
            (detail["activa_preventiva"] & ~detail["activa_comercial"]).sum())
    control("Ventas, capturas e inactividad consistentes con el volumen del parque",
            (snowball["cierre"] + snowball["nunca_atendidos"] + snowball["inactivos_previos"]
             ).ne(snowball["parque_observado"]).sum())
    control("Proyección con servicios exactos dentro de servicios proyectados",
            (forecast["servicios hito exacto"].gt(forecast["servicios"]) | forecast["servicios"].lt(0)).sum())
    control("Desglose del pronóstico suma al total por escenario", int(not np.allclose(
        forecast.groupby("escenario")["servicios"].sum().sort_index().to_numpy(dtype=float),
        forecast.groupby(["escenario", "mes", "componente"])["servicios"].sum().groupby(level=0).sum()
        .sort_index().to_numpy(dtype=float),
    )))

    # Repite la asignación histórica de la visita a partir de las órdenes de una muestra
    # determinista, con el mismo criterio de anclaje de motor/demanda.py del proyecto previo.
    counts = orders.groupby("vin").size()
    actual_sample = set(vehicles.loc[vehicles["parque"].eq("PANA"), "vin"].sort_values().iloc[::max(1, len(vehicles) // 8)].head(8))
    actual_sample.update(counts.nlargest(8).index)
    mismatches = 0
    for raw, actual in ((orders, visits), (orders[orders["preventivo"]], preventive)):
        previous_counts = {}
        for vin, group in raw[raw["vin"].isin(actual_sample)].groupby("vin"):
            anchors = []
            for date in sorted(group["fecha"]):
                if not anchors or (date - anchors[-1]).days > 7:
                    anchors.append(date)
            previous_counts[vin] = anchors
        for vin, group in actual[actual["vin"].isin(actual_sample)].groupby("vin"):
            mismatches += int(group["fecha"].tolist() != previous_counts.get(vin))
    control(f"Anclas de visita replicadas en muestra local de {len(actual_sample)} VIN", mismatches)
    return pd.DataFrame(checks, columns=["control", "diferencias"])


def backtest(sources, cutoff, actual_visits, config):
    end_month = cutoff.to_period("M") - (0 if cutoff.is_month_end else 1)
    historical_cutoff = (end_month - 6).end_time.normalize()
    history = {}
    for name, col in ((FILES[0], "f entrega"), (FILES[1], "f orden")):
        history[name] = sources[name][fechas(sources[name][col]).le(historical_cutoff)]
    history[FILES[2]] = sources[FILES[2]]
    if history[FILES[0]].empty or history[FILES[1]].empty:
        return pd.DataFrame({"estado": ["Historial insuficiente para reservar seis meses."]})
    vehicles, orders, _, preventive, coverage, _ = preparar(history)
    start, actual_cutoff = coverage.iloc[1][["primera_fecha", "última_fecha"]]
    if actual_cutoff.to_period("M") != historical_cutoff.to_period("M"):
        return pd.DataFrame({"estado": ["Sin observaciones en el mes de corte de la prueba retrospectiva."]})
    cfg = dict(config, meses_pronostico=6, fecha_inicio_pronostico=None, mejora_retorno_pp=None,
               probabilidad_recuperacion=None)
    opp = oportunidades(vehicles, preventive, start, actual_cutoff, cfg)
    forecast, _, _, _, forecast_start, end = proyectar(vehicles, preventive, opp, coverage, actual_cutoff, cfg)
    expected = forecast[forecast["escenario"].eq(SCENARIOS[1])].groupby("mes")["servicios"].sum()
    actuals = actual_visits[actual_visits["fecha"].between(forecast_start, end)]
    observed = actuals.groupby(actuals["fecha"].dt.strftime("%Y-%m")).size()
    calendar = pd.period_range(forecast_start, end, freq="M").astype(str)
    result = pd.DataFrame({"pronóstico": expected.reindex(calendar), "observado": observed.reindex(calendar)})
    result["error"] = result["pronóstico"] - result["observado"]
    result["error absoluto"] = result["error"].abs()
    result["error_pct"] = result["error"] / result["observado"].replace(0, np.nan)
    result["corte de calibración"] = actual_cutoff
    return result.rename_axis("mes").reset_index()


def metodologia(config, coverage, start_forecast, end_forecast, detail):
    rows = [
        ("Fecha de corte", coverage.iloc[1]["última_fecha"].strftime("%Y-%m-%d")),
        ("Histórico", "Las fechas de orden se conservan. Un mes interior sin órdenes queda sin volumen verificado."),
        ("SAP Q1 2025", "Enero a marzo puede contener fechas desplazadas. Se conservan las fechas y se incluye sensibilidad desde abril."),
        ("PANA", "VIN en Retail. Entra al parque con la entrega observada. Un VIN sin fecha válida se excluye del stock y de las cohortes de entrega."),
        ("NOPANA", "VIN en Taller ausente de Retail. La primera captura observada puede ser posterior a la primera visita real."),
        ("Visita analítica", "Órdenes del mismo VIN dentro de siete días inclusive desde la primera orden. La última orden es el registro representativo."),
        ("Vistas de taller", "Visitas comerciales y preventivas se consolidan por separado. Una visita comercial puede contener servicios mixtos."),
        ("Órdenes", "Los ID distintos se cuentan una vez en cada grupo. Una orden con registros de varias clases puede estar en ambas columnas de tipo."),
        ("Hitos", "Niveles nominales 1K, 5K y múltiplos de 5K sin tope. Los retrocesos y repeticiones se auditan y no avanzan el ciclo."),
        ("Política", "Referencia de calendario. 1K a un mes de la entrega, 5K a seis meses de la entrega y ciclos siguientes a seis meses del hito previo."),
        ("Retención 90d", "Una oportunidad cuenta si el origen y la ventana completa son observables. Permite el siguiente avance válido desde el origen, aunque salte el hito."),
        ("Adherencia", "Hito esperado exacto entre retornos observados. Puntualidad entre exactos dentro de ±30 días de la fecha esperada."),
        ("Madurez acumulada", "Fecha de entrega más 1 mes para 1K o seis meses por cada ciclo 5K, más la ventana. Se distingue alcance en ventana y hasta el corte."),
        ("Actividad", "Al menos una orden elegible en los 12 meses previos. Excluye el límite inferior exacto y conserva atenciones anteriores al corte."),
        ("Vigencia", "vigencia_pct divide los activos por VIN previamente atendidos. activos_sobre_observado_pct incluye todo el parque observado."),
        ("Agrupación visual", "Los cuatro modelos prioritarios se muestran siempre. La hoja Agrupación de modelos documenta la participación de cada modelo y el grupo aplicado."),
        ("Base Snowball", "El primer corte es una base observada. El índice 100 inicia en el primer mes completo con cierre positivo por vista, parque y modelo."),
        ("Atraso", "Oportunidad sin retorno observado a 12 meses de la fecha esperada. Se cuenta independientemente de la inactividad."),
        ("Clasificación por VIN", "Se prioriza el modelo de la primera entrega válida y, si falta, el modelo de la primera orden observada."),
        ("Cliente", "Se excluyen documentos con nombres incompatibles tras normalización y visitas sin un documento representativo inequívoco."),
        ("Asociaciones", "La continuidad cliente–VIN se calcula con asociaciones de taller. Los factores describen patrones observados."),
        ("Inicio del pronóstico", start_forecast.strftime("%Y-%m-%d")),
        ("Fin del pronóstico", end_forecast.strftime("%Y-%m-%d")),
        ("Demanda teórica", "Presenta el calendario de oportunidades vigentes. Las ya vencidas figuran en Backlog y se conserva su mes original."),
        ("Demanda esperada", "Distribuye retornos por distancia de hito y tiempo histórico. Para los ciclos posteriores agrupa el origen en el día 15 del mes proyectado."),
        ("Recuperación", "La referencia mide retornos de oportunidades aún abiertas en los siguientes 90 días. La edad del atraso se agrupa por 30 días."),
        ("Reactivación proyectada", "Se informa por separado el retorno estimado después de un periodo de inactividad preventiva, medido desde la última asistencia."),
        ("Nuevas altas", "Medias mensuales históricas por modelo y día 15 como fecha de cálculo. La proyección de capturas preventivas excluye el primer año observado."),
        ("Cobertura pronóstico", f"NOPANA con atención comercial y sin actividad preventiva observada: "
                               f"{(detail['parque'].eq('NOPANA') & detail['primera_preventiva'].isna()).sum():,}. No tienen grado de partida."),
        ("Escenario mejorado", "Pendiente de mejora aprobada en puntos porcentuales." if config["mejora_retorno_pp"] is None
         else f"Se aplica +{config['mejora_retorno_pp']:g} pp al retorno regular hasta un máximo de 100%."),
        ("Eventos de negocio", "Las fechas de cambios de administración quedan pendientes de evidencia. Se incluyen eventos documentados si se configura el CSV."),
    ]
    rows.extend((key, "Sin configurar" if val is None else str(val)) for key, val in config.items())
    return pd.DataFrame(rows, columns=["tema", "definición o valor"])


def construir(sources, config):
    vehicles, orders, visits, preventive, coverage, quality = preparar(sources)
    start, cutoff = coverage.iloc[1][["primera_fecha", "última_fecha"]]
    minimum = config["muestra_minima"]
    print(f"Cobertura Taller: {start:%Y-%m-%d} a {cutoff:%Y-%m-%d} | "
          f"{len(visits):,} visitas comerciales, {len(preventive):,} preventivas", flush=True)
    opp = oportunidades(vehicles, preventive, start, cutoff, config)
    opp["mes esperado"] = opp["esperada"].dt.strftime("%Y-%m")
    opp["mes retorno"] = opp["retorno"].dt.strftime("%Y-%m").fillna("Sin retorno observado")
    opp["ventana SAP Q1 2025"] = opp["origen"].le(SAP_END) & opp["esperada"].add(
        pd.Timedelta(days=config["ventana_retorno_dias"])).ge(SAP_START)
    park_start = min(start, coverage.iloc[0]["primera_fecha"])
    monthly, detail = movimientos(vehicles, orders, park_start, cutoff, config["meses_actividad"])
    detail = detail.drop(columns="sede")
    overdue = opp.groupby("vin")["atraso 12m"].sum()
    detail["hitos con atraso 12m"] = detail["vin"].map(overdue).fillna(0).astype(int)
    first_expected = detail["entrega"] + pd.DateOffset(months=1)
    never = detail["entrega"].notna() & detail["primera_comercial"].isna()
    detail["entrega sin atención"] = np.select(
        [never & first_expected.gt(cutoff),
         never & first_expected.add(pd.Timedelta(days=config["ventana_retorno_dias"])).le(cutoff) & detail["entrega"].ge(start),
         never & detail["entrega"].lt(start), never],
        ["Aún no vence 1K", "Ventana 1K vencida", "Entrega previa a cobertura", "Ventana 1K abierta"], default="",
    )
    park = monthly[monthly["corte"].eq(cutoff)].copy()
    park["activos_sobre_observado_pct"] = park["cierre"] / park["parque_observado"].replace(0, np.nan)
    backlog = detail.assign(atrasado=detail["hitos con atraso 12m"].gt(0)).groupby(["parque", "modelo"])["atrasado"].sum()
    park["VIN con atraso 12m"] = [
        int(backlog[(backlog.index.get_level_values(0) == p) | (p == "TOTAL")]
            .loc[lambda frame: (frame.index.get_level_values(1) == m) | (m == "TOTAL")].sum())
        for p, m in park[["parque", "modelo"]].itertuples(index=False, name=None)
    ]

    plan = leer_plan(config)
    if plan is not None:
        quality = pd.concat([quality, pd.DataFrame(
            [("Plan retail", label, count) for label, count in plan.attrs["auditoría"].items()],
            columns=quality.columns)], ignore_index=True)
    events = leer_eventos(config)
    print("Oportunidades y cortes del parque calculados. Calibrando escenarios de demanda.", flush=True)
    forecast, references, delayed, acquisitions, forecast_start, forecast_end = proyectar(
        vehicles, preventive, opp, coverage, cutoff, config, plan)
    checks = validar(vehicles, orders, visits, preventive, opp, monthly, detail, forecast, cutoff, config)
    print("Conciliaciones del parque, visitas y demanda verificadas. Ejecutando prueba retrospectiva.", flush=True)
    retrospective = backtest(sources, cutoff, preventive, config)
    historical_m = evolucion(orders, visits, preventive, start, cutoff, "M")
    historical_q = evolucion(orders, visits, preventive, start, cutoff, "Q")
    historical_y = evolucion(orders, visits, preventive, start, cutoff, "Y")
    comparisons = comparaciones(orders, visits, preventive, opp, monthly, vehicles, coverage, start, cutoff, config)
    loyalty, loyalty_month = lealtad(visits, start, cutoff, config["meses_actividad"])
    factors_year, mix, factors_month, lag = factores(orders, visits, preventive, vehicles, monthly, coverage)

    by_milestone = tasas(opp, ["parque", "modelo", "tipo", "hito"], minimum)
    by_year = tasas(opp, ["parque", "año", "tipo", "hito"], minimum)
    cohort = tasas(opp, ["parque", "cohorte", "modelo", "tipo", "hito"], minimum)
    comparable_cycles = tasas(opp[opp["hito"].ge(10) & opp["tipo"].eq("Ciclo observado")],
                              ["parque", "tipo", "hito"], minimum)
    matrix = opp[opp["madura"]].groupby(
        ["parque", "hito", "mes esperado", "mes retorno"]).agg(
            oportunidades=("vin", "size"), exactos=("exacto observado", "sum"), en_ventana=("en ventana", "sum"),
        ).reset_index()
    mature = opp[opp["madura"]]
    snapshot = park[(park["parque"].eq("TOTAL")) & (park["modelo"].eq("TOTAL"))].set_index("vista")
    observations = [
        ("Corte de Taller", cutoff.strftime("%Y-%m-%d"), None, "El último mes puede ser parcial."),
        ("Visitas comerciales históricas", len(visits), None, "Visitas analíticas de cualquier servicio."),
        ("Visitas preventivas históricas", len(preventive), None, "Consolidación de órdenes preventivas."),
        ("Parque observado al corte", snapshot.loc["Comercial", "parque_observado"], None, "PANA y NOPANA."),
        ("Parque comercial activo", snapshot.loc["Comercial", "cierre"], None, "Actividad en los últimos 12 meses."),
        ("Parque preventivo activo", snapshot.loc["Preventiva", "cierre"], None, "Actividad preventiva en los últimos 12 meses."),
        ("Retención dentro de ventana", int(mature["en ventana"].sum()), len(mature), "Sobre oportunidades maduras."),
        ("Hito exacto dentro de ventana", int(mature["exacto en ventana"].sum()), len(mature), "Sobre oportunidades maduras."),
        ("Visitas con cliente vinculado", visits["cliente_validado"].notna().sum(), len(visits), "Maestro de clientes."),
    ]
    if "error" in retrospective:
        matched = retrospective.dropna(subset=["pronóstico", "observado"])
        if not matched.empty:
            actual_total = matched["observado"].sum()
            span = f"{matched['mes'].min()} a {matched['mes'].max()}"
            observations.extend([
                ("Sesgo de la proyección base", matched["error"].sum(), actual_total,
                 f"Prueba retrospectiva {span}. Error neto dividido por visitas observadas."),
                ("Error absoluto ponderado de la proyección base", matched["error absoluto"].sum(), actual_total,
                 f"Prueba retrospectiva {span}. Suma del error absoluto mensual dividida por visitas observadas."),
            ])
    if not comparisons.empty and "Δ retención pp" in comparisons:
        valid = comparisons[comparisons["lectura de retención"].isin(["Mejora observada", "Deterioro observado"])]
        valid = valid[valid["modelo"].ne("TOTAL") & valid["comparación"].eq("Mismo intervalo desde enero")]
        if not valid.empty:
            recent = valid[valid["año previo"].eq(valid["año previo"].max())]
            extremes = pd.concat([recent.nlargest(2, "Δ retención pp").loc[lambda f: f["Δ retención pp"].gt(0)],
                                  recent.nsmallest(2, "Δ retención pp").loc[lambda f: f["Δ retención pp"].lt(0)]])
            for model, year, change, note in extremes[["modelo", "año previo", "Δ retención pp", "cobertura"]].itertuples(index=False, name=None):
                observations.append((f"{model}: retención 2026 vs {year} (pp)", change, None, note))
    summary = pd.DataFrame(observations, columns=["indicador", "valor", "denominador", "lectura"])
    summary["tasa_pct"] = pd.to_numeric(summary["valor"], errors="coerce") / summary["denominador"]
    forecast_total = forecast.groupby(["mes", "escenario", "componente"], as_index=False)[
        ["servicios", "servicios hito exacto"]].sum()
    scope = pd.MultiIndex.from_product(
        [pd.period_range(forecast_start, forecast_end, freq="M").astype(str), SCENARIOS, COMPONENTS],
        names=["mes", "escenario", "componente"],
    ).to_frame(index=False)
    forecast_total = scope.merge(forecast_total, how="left")
    forecast_total["estado"] = np.where(forecast_total["servicios"].notna(), "Estimación",
                                        "Sin volumen proyectado o sin referencia")
    forecast_kind = forecast.groupby(["mes", "escenario", "componente", "tipo"], as_index=False)[
        ["servicios", "servicios hito exacto"]].sum()
    pending = forecast_total["escenario"].eq(SCENARIOS[2]) & pd.isna(config["mejora_retorno_pp"])
    forecast_total.loc[pending, "estado"] = "Pendiente de mejora aprobada"
    table_visits = visits.drop(columns=["documento", "cliente_validado"])
    table_preventive = preventive.drop(columns="documento")
    tables = {
        "Resumen ejecutivo": summary, "Comparación 2026": comparisons, "Evolución mensual": historical_m,
        "Evolución trimestral": historical_q, "Evolución anual": historical_y,
        "Parque vehicular": park, "Retención modelo y KM": by_milestone,
        "Retención año modelo": by_year, "Ciclos comparables 10K+": comparable_cycles,
        "Cohortes por entrada": cohort, "Cohortes PANA acumuladas": acumulados(vehicles, preventive, start, cutoff, config),
        "Cohortes por retorno": matrix, "Snowball comercial": monthly[monthly["vista"].eq("Comercial")],
        "Snowball preventivo": monthly[monthly["vista"].eq("Preventiva")],
        "Snowball trimestral": resumir_movimientos(monthly, "Q", park_start, cutoff),
        "Snowball anual": resumir_movimientos(monthly, "Y", park_start, cutoff),
        "Demanda mensual": forecast_total, "Demanda por tipo": forecast_kind, "Demanda por hito": forecast, "Backlog": delayed,
        "Calibración": references, "Altas estimadas": acquisitions, "Prueba retrospectiva": retrospective,
        "Lealtad clientes": loyalty, "Lealtad histórica": loyalty_month, "Factores anuales": factors_year,
        "Factores por sede y cohorte": mix, "Factores y ventas": factors_month, "Rezagos retail": lag,
        "Eventos": events, "Metodología": metodologia(config, coverage, forecast_start, forecast_end, detail),
        "Cobertura": coverage, "Calidad de fuentes": quality, "Conciliaciones": checks,
        "Base parque VIN": detail, "Base visitas": table_visits,
        "Base preventiva": table_preventive, "Base oportunidades": opp,
    }
    return tables, historical_y


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--login", action="store_true", help="Permite una autenticación interactiva de Microsoft Entra.")
    parser.add_argument("--verify-sources", action="store_true", help="Lee los tres archivos y valida esquema y cobertura.")
    parser.add_argument("--config", type=Path, default=ROOT / "config.json")
    args = parser.parse_args()
    try:
        config = configuracion(args.config)
        sources = load_sources(args.login, probe=args.verify_sources)
        if args.verify_sources:
            _, _, _, _, coverage, quality = preparar(sources)
            print(coverage.to_string(index=False))
            print(quality.to_string(index=False))
            return
        tables, annual = construir(sources, config)
        print("Guardando y reabriendo el informe para verificar sus tablas y gráficos.", flush=True)
        path = exportar(tables, annual, ROOT / "output", config)
        print(path)
    except (RuntimeError, ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
