"""Proyección de demanda por calendario y transiciones observadas."""

from collections import defaultdict
import heapq

import numpy as np
import pandas as pd

from retencion import siguiente


SCENARIOS = ("Política calendario", "Comportamiento esperado", "Retención mejorada")
COMPONENTS = ("PANA existente", "NOPANA existente", "Entregas PANA futuras", "Capturas preventivas NOPANA futuras")
KEYS = ["mes", "escenario", "componente", "parque", "modelo", "hito esperado", "hito proyectado", "tipo"]


def referencias(opportunities, cutoff, config):
    """Identifica referencias compatibles por transición y marca su cobertura."""
    mature = opportunities[opportunities["madura"]].copy()
    mature["días desde origen"] = (mature["retorno"] - mature["origen"]).dt.days
    mature["días desde vencimiento"] = (mature["retorno"] - mature["esperada"]).dt.days
    limit = cutoff - pd.Timedelta(days=config["ventana_retorno_dias"]) - pd.DateOffset(months=config["meses_calibracion"])
    recent = mature[mature["esperada"].gt(limit)]
    levels = [
        ("Modelo, parque e hito recientes", recent, ["parque", "modelo", "hito"]),
        ("Parque e hito recientes", recent, ["parque", "hito"]),
        ("Hito reciente", recent, ["hito"]),
        ("Modelo, parque e hito históricos", mature, ["parque", "modelo", "hito"]),
        ("Parque e hito históricos", mature, ["parque", "hito"]),
        ("Hito histórico", mature, ["hito"]),
        ("Ciclos 10K+ recientes", recent[recent["hito"].ge(10)], []),
        ("Ciclos 10K+ históricos", mature[mature["hito"].ge(10)], []),
    ]
    return [
        (label, cols, ({key if isinstance(key, tuple) else (key,): group
                        for key, group in frame.groupby(cols[0] if len(cols) == 1 else cols)} if cols else {(): frame}))
        for label, frame, cols in levels
    ]


def adquisiciones(vehicles, preventive, coverage, cutoff, months, first_month, last_day, plan):
    """Estima altas mensuales por modelo usando solo meses interiores con filas de la fuente."""
    retail = vehicles[vehicles["entrega"].notna()].rename(columns={"entrega": "fecha"})
    first_preventive = preventive[preventive["parque"].eq("NOPANA")].drop_duplicates("vin")
    inputs = [
        (COMPONENTS[2], retail, coverage.iloc[0]),
        (COMPONENTS[3], first_preventive, coverage.iloc[1]),
    ]
    out = []
    for component, frame, observed in inputs:
        dates = pd.period_range(cutoff.to_period("M") - months, cutoff.to_period("M") - 1, freq="M")
        dates = dates[(dates.start_time >= observed["primera_fecha"]) &
                      (dates.end_time.normalize() <= observed["última_fecha"])]
        if component == COMPONENTS[3]:
            # El primer año observado contiene adquisiciones previas sin historia visible.
            dates = dates[dates.start_time >= observed["primera_fecha"] + pd.DateOffset(months=12)]
        history = frame[frame["fecha"].dt.to_period("M").isin(dates)]
        cols = ["modelo", "hito"] if component == COMPONENTS[3] else ["modelo"]
        counts = (history.groupby(cols, dropna=False).size().div(len(dates)).reset_index(name="cantidad")
                  if len(dates) else pd.DataFrame(columns=[*cols, "cantidad"]))
        if component == COMPONENTS[2] and plan is not None:
            for row in plan.itertuples(index=False):
                period = row.mes
                day = period.start_time + pd.Timedelta(days=14)
                if first_month <= period <= last_day.to_period("M") and row.entregas > 0:
                    out.append((component, row.modelo, None, day, row.entregas, "Plan retail", None))
            continue
        for month in pd.period_range(first_month, last_day, freq="M"):
            day = month.start_time + pd.Timedelta(days=14)
            for row in counts.itertuples(index=False):
                hito = getattr(row, "hito", None)
                out.append((component, row.modelo, int(hito) if pd.notna(hito) else None,
                            day, row.cantidad, "Promedio mensual histórico", len(dates)))
    return pd.DataFrame(out, columns=["componente", "modelo", "hito", "fecha", "cantidad", "fuente", "meses de referencia"])


def proyectar(vehicles, preventive, opportunities, coverage, cutoff, config, plan=None):
    start = (pd.Timestamp(config["fecha_inicio_pronostico"]) if config["fecha_inicio_pronostico"]
             else (cutoff.to_period("M") + 1).start_time)
    start_month = start.to_period("M")
    end = (start_month + config["meses_pronostico"] - 1).end_time.normalize()
    if start <= cutoff or start.day != 1:
        raise ValueError("El inicio del pronóstico debe ser el primer día de un mes posterior al corte.")
    refs = referencias(opportunities, cutoff, config)
    acquisitions = adquisiciones(vehicles, preventive, coverage, cutoff, config["meses_calibracion"], start_month, end, plan)
    records = defaultdict(float)
    calibration = {}
    backlog = []
    window = config["ventana_retorno_dias"]
    no_attendance = pd.Timestamp.min
    last_preventive = preventive.groupby("vin")["fin"].max()

    def choose(park, model, grade, risk_age=None, overdue=False):
        lookup = park, model, grade, risk_age, overdue
        if lookup in calibration:
            return calibration[lookup]
        values = {"parque": park, "modelo": model, "hito": grade}
        options = []
        for label, cols, groups in refs:
            if not cols and grade < 10:
                continue
            sample = groups.get(tuple(values[col] for col in cols))
            if sample is None:
                continue
            if risk_age is not None:
                from_due = sample["días desde vencimiento"]
                eligible = from_due.isna() | from_due.gt(risk_age)
                if overdue:
                    eligible &= sample["esperada"] + pd.to_timedelta(risk_age + 90, unit="D") <= cutoff
                sample = sample[eligible]
            if len(sample):
                options.append((label, sample))
            if len(sample) >= config["muestra_minima"]:
                break

        if not options:
            value = ("Sin referencia", 0, None, None, 0, (), np.nan)
        else:
            label, sample = next((item for item in options if len(item[1]) >= config["muestra_minima"]),
                                 max(options, key=lambda item: len(item[1])))
            if risk_age is None:
                returned = sample[sample["en ventana"]]
                delay = "días desde origen"
            elif overdue:
                returned = sample[sample["días desde vencimiento"].between(risk_age + 1, risk_age + 90)]
                delay = "días desde vencimiento"
            else:
                returned = sample[sample["días desde vencimiento"].between(risk_age + 1, window)]
                delay = "días desde vencimiento"
            if returned.empty:
                alternatives = ()
            else:
                deltas = (returned["hito observado"] - returned["hito"]).astype(int)
                alternatives = tuple((delta, len(group) / len(returned), int(group[delay].median()))
                                     for delta, group in returned.groupby(deltas))
            p = len(returned) / len(sample)
            value = (label, len(sample), sample["esperada"].min(), sample["esperada"].max(),
                     len(returned), alternatives, p)
        calibration[lookup] = value
        return value

    def add(date, scenario, component, park, model, expected, actual, kind, count):
        if start <= date <= end and count > 0:
            records[(date.strftime("%Y-%m"), scenario, component, park, model, expected, actual, kind)] += count

    open_ops = opportunities[~opportunities["retorno observado"]].sort_values(["esperada", "hito"])
    current = open_ops.drop_duplicates("vin", keep="first")
    # Trabajar con pesos agregados por estado evita proyectar VIN nuevos ficticios.
    for scenario in SCENARIOS:
        uplift = config["mejora_retorno_pp"]
        if scenario == SCENARIOS[2] and uplift is None:
            continue
        queue, states = [], defaultdict(float)

        def enqueue(origin, due, grade, component, park, model, delivery, weight, existing=False,
                    last_attendance=no_attendance):
            if origin > end or weight <= 0:
                return
            state = (origin, due, grade, component, park, model, delivery, existing, last_attendance)
            if state not in states:
                heapq.heappush(queue, state)
            states[state] += weight

        deliveries = vehicles.set_index("vin")["entrega"]
        for row in current.itertuples(index=False):
            origin, due, grade = row.origen, row.esperada, row.hito
            delivery = deliveries.loc[row.vin]
            component = COMPONENTS[0] if row.parque == "PANA" else COMPONENTS[1]
            enqueue(origin, due, grade, component, row.parque, row.modelo,
                    delivery if grade == 1 and pd.notna(delivery) else no_attendance, 1, True,
                    last_preventive.get(row.vin, no_attendance))

        for component, model, grade, day, count, _, _ in acquisitions.itertuples(index=False, name=None):
            if component == COMPONENTS[2]:
                enqueue(day, day + pd.DateOffset(months=1), 1, component, "PANA", model, day, count)
            else:
                valid_grade = int(grade) if pd.notna(grade) else None
                add(day, scenario, component, "NOPANA", model, valid_grade, valid_grade, "Captura preventiva", count)
                if valid_grade is not None:
                    enqueue(day, day + pd.DateOffset(months=6), siguiente(valid_grade), component,
                            "NOPANA", model, no_attendance, count, last_attendance=day)

        while queue:
            state = heapq.heappop(queue)
            origin, due, grade, component, park, model, delivery, existing, last_attendance = state
            weight = states.pop(state)
            age = (cutoff - due).days
            overdue = existing and age >= window
            if scenario == SCENARIOS[0]:
                if existing and due <= cutoff:
                    backlog.append((due.strftime("%Y-%m"), component, park, model, grade, weight,
                                    "Atraso superior a la ventana" if overdue else "Vencida dentro de la ventana"))
                    if grade == 1 and delivery != no_attendance:
                        five_due = delivery + pd.DateOffset(months=6)
                        if five_due > cutoff:
                            enqueue(origin, five_due, 5, component, park, model, no_attendance, weight, True, last_attendance)
                    continue
                alternatives = ((0, 1.0, (due - origin).days),)
                probability = 1.0
                risk_age = None
            else:
                risk_age = None
                if existing:
                    risk_age = (age // 30) * 30
                    if overdue:
                        risk_age = max(risk_age, window)
                _, _, _, _, _, alternatives, probability = choose(park, model, grade, risk_age, overdue)
                recovery = config["probabilidad_recuperacion"]
                if overdue and recovery is not None:
                    probability = recovery
                if pd.isna(probability):
                    continue
                if scenario == SCENARIOS[2] and not overdue:
                    probability = min(1.0, probability + uplift / 100)
                if probability > 0 and not alternatives:
                    continue

            for delta, share, lag in alternatives:
                actual = grade + delta
                if actual != 1 and (actual < 5 or actual % 5):
                    continue
                if scenario == SCENARIOS[0]:
                    date = due
                elif risk_age is not None:
                    date = max(origin + pd.Timedelta(days=8), due + pd.Timedelta(days=lag + age - risk_age))
                    if not overdue:
                        date = min(date, due + pd.Timedelta(days=window))
                else:
                    date = origin + pd.Timedelta(days=max(8, lag))
                if existing and date <= cutoff:
                    continue
                if date > end:
                    continue
                volume = weight * probability * share
                reactivation = (scenario != SCENARIOS[0] and last_attendance != no_attendance and
                                last_attendance <= date - pd.DateOffset(months=config["meses_actividad"]))
                kind = ("Reactivación preventiva estimada" if reactivation else
                        "Recuperación de vencida" if overdue else "Oportunidad regular")
                add(date, scenario, component, park, model, grade, actual, kind, volume)
                next_origin = date if scenario == SCENARIOS[0] else date.replace(day=15)
                next_due = (max(next_origin + pd.Timedelta(days=8), delivery + pd.DateOffset(months=6))
                            if actual == 1 and delivery != no_attendance else next_origin + pd.DateOffset(months=6))
                next_lag = next_due - next_origin
                if next_origin.day == 15 and next_origin != date and date.day > 15 and next_lag.days < 30:
                    next_origin = date
                enqueue(next_origin, next_due, siguiente(actual), component, park, model, no_attendance,
                        volume, last_attendance=next_origin)

    forecast = pd.DataFrame([(*key, count) for key, count in records.items()], columns=KEYS + ["servicios"])
    forecast["servicios hito exacto"] = forecast["servicios"].where(forecast["hito esperado"].eq(forecast["hito proyectado"]), 0)
    references = pd.DataFrame(
        [(park, model, grade, age, overdue, label, size, begin, last, returns, probability, size < config["muestra_minima"])
         for (park, model, grade, age, overdue), (label, size, begin, last, returns, _, probability) in calibration.items()],
        columns=["parque", "modelo", "hito", "días desde vencimiento", "es recuperación", "referencia", "elegibles", "desde", "hasta",
                 "retornos", "probabilidad_pct", "muestra pequeña"],
    )
    delayed = pd.DataFrame(backlog, columns=["mes original", "componente", "parque", "modelo", "hito", "oportunidades", "estado"])
    delayed = delayed.groupby(list(delayed.columns.drop("oportunidades")), as_index=False)["oportunidades"].sum()
    return forecast.sort_values(KEYS), references, delayed, acquisitions, start, end
