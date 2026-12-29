import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook

from datos import CONTRACT, fechas, grado, modelo, preparar
from excel import exportar
from historia import OTHER, agrupación, cascada, composición, comparación_visual, tasas_históricas
from historico import lealtad
from kilometraje import construir_kilometraje, medida
from main import configuracion, construir, leer_plan
from pronostico import SCENARIOS, proyectar
from retencion import movimientos, oportunidades, tasas


CONFIG = configuracion(Path(__file__).resolve().parents[1] / "config.json")
VIN_A = "TESTVIN0000000001"
VIN_B = "TESTVIN0000000002"
VIN_C = "TESTVIN0000000003"


def sources(deliveries, orders, customers=None):
    retail = pd.DataFrame(
        [(vin, "MODELO A", "2023", date, "SEDE A") for vin, date in deliveries],
        columns=CONTRACT["retail.xlsx"],
    )
    workshop = pd.DataFrame(
        [(str(index), date, service, str(hito) + "K" if hito else "", vin, "MODELO A", "2023", "SEDE A", document)
         for index, (vin, date, service, hito, document) in enumerate(orders, 1)],
        columns=[*CONTRACT["taller.xlsx"], "nro documento"],
    )
    return {
        "retail.xlsx": retail,
        "taller.xlsx": workshop,
        "clientes.xlsx": pd.DataFrame(customers or [("001", "PERSONA A"), ("002", "PERSONA B")],
                                    columns=["nro documento", "nombre"]),
    }


class RetentionTests(unittest.TestCase):
    def test_mileage_keeps_unknowns_and_tail_and_matches_partial_month(self):
        dates = ["2025-12-10"] * 12 + ["2025-12-30", "2026-12-20", "2026-12-27"]
        grades = list(range(5, 60, 5)) + [None, 5, 5, None]
        visits = pd.DataFrame({"fecha": pd.to_datetime(dates), "modelo": "CRV", "hito": grades})
        cover = ["primera_fecha", "última_fecha"]
        coverage = pd.DataFrame([[pd.NaT, pd.NaT], [pd.Timestamp("2025-12-01"), pd.Timestamp("2026-12-27")]], columns=cover)
        annual = pd.DataFrame({
            "periodo": ["2025", "2026"] * 2, "modelo": ["TOTAL"] * 2 + ["CRV"] * 2,
            "parque": "TOTAL", "visitas_preventivas": [13, 2] * 2, "cobertura": ["Parcial", "Parcial"] * 2,
        })
        monthly = annual.assign(periodo=annual["periodo"] + "-12")
        sources = {"Base preventiva": visits, "Evolución mensual": monthly, "Evolución anual": annual,
                   "Comparación 2026": pd.DataFrame(), "Cobertura": coverage}
        bases, charts = construir_kilometraje(sources)
        total_matrix = bases["Datos KM TOTAL mensual"].set_index("Período")
        self.assertEqual(total_matrix.loc["2025-12*", "50K y más"], 2)
        self.assertEqual(total_matrix.loc["2026-12*", "Sin hito"], 1)
        self.assertEqual(total_matrix.sum(axis=1).tolist(), [13, 2])
        detail = bases["Volumen mensual por KM"]
        self.assertEqual(detail.loc[detail["Ámbito"].eq("TOTAL") & detail["Período"].eq("2025-12") &
                                    detail["Hito nominal"].eq("55K"), "Visitas"].item(), 1)
        comparison = bases["Variación por KM"]
        comparison = comparison.loc[comparison["Ámbito"].eq("CRV") & comparison["Vista"].eq("Mensual")].set_index("Hito nominal")
        self.assertEqual(comparison.loc["5K", ["Actual", "Anterior", "Δ visitas"]].tolist(), [1, 1, 0])
        self.assertEqual(comparison.loc["5K", "Corte anterior"], pd.Timestamp("2025-12-27"))
        self.assertAlmostEqual(comparison.loc["5K", "Δ participación pp"], 100 * (1/2 - 1/12))
        self.assertTrue(any(chart.tipo == "percentStacked" for chart in charts["KM · PILOT"]))
        self.assertTrue(pd.isna(medida(pd.Series([2]), pd.Series([0])).iloc[0]["Δ visitas_pct"]))

    def test_dates_and_grades(self):
        parsed = fechas(pd.Series(["2026-03-01", "01/03/2026", 46082, "fecha inválida"]))
        self.assertEqual(parsed.iloc[0], pd.Timestamp("2026-03-01"))
        self.assertEqual(parsed.iloc[0], parsed.iloc[1])
        self.assertTrue(pd.notna(parsed.iloc[2]))
        self.assertTrue(pd.isna(parsed.iloc[3]))
        self.assertEqual(grado("MANT. 170K"), 170)
        self.assertEqual(grado("MANT. 15,000 KM"), 15)
        self.assertIsNone(grado("5.5K"))

    def test_schema_and_empty(self):
        with self.assertRaisesRegex(ValueError, "Columnas requeridas"):
            preparar({name: pd.DataFrame() for name in CONTRACT})
        with self.assertRaisesRegex(ValueError, "VIN y fecha"):
            preparar(sources([], []))

    def test_anchored_visits_and_mix(self):
        frame = sources([(VIN_A, "2023-01-01")], [
            (VIN_A, "2023-01-02", "REPARACIÓN", None, "001"),
            (VIN_A, "2023-01-06", "PREVENTIVO", 1, "001"),
            (VIN_A, "2023-01-09", "REPARACIÓN", None, "002"),
            (VIN_A, "2023-01-10", "PREVENTIVO", 5, "002"),
            (VIN_A, "2023-01-17", "PREVENTIVO", 10, "002"),
            (VIN_A, "mal", "PREVENTIVO", 10, "002"),
            ("???", "2023-01-17", "PREVENTIVO", 10, "002"),
        ])
        _, orders, workshop, preventive, _, _ = preparar(frame)
        self.assertEqual(workshop["ordenes"].tolist(), [3, 2])
        self.assertEqual(preventive["ordenes"].tolist(), [2, 1])
        self.assertEqual(preventive["hito"].tolist(), [5, 10])
        self.assertEqual(len(orders), 5)
        self.assertTrue(workshop.iloc[0]["preventivo"])
        self.assertFalse(workshop.iloc[0]["todos_preventivos"])
        self.assertTrue(pd.isna(workshop.iloc[0]["cliente_validado"]))

    def test_maturity_boundary_skips_and_overdue(self):
        frame = sources([(VIN_A, "2023-01-01"), (VIN_B, "2023-01-01"), (VIN_C, "2023-04-01")], [
            (VIN_A, "2023-01-01", "REPARACIÓN", None, "001"),
            (VIN_A, "2023-02-01", "PREVENTIVO", 1, "001"),
            (VIN_A, "2023-09-29", "PREVENTIVO", 10, "001"),
            (VIN_A, "2023-10-15", "PREVENTIVO", 10, "001"),
            (VIN_A, "2023-11-01", "PREVENTIVO", 5, "001"),
            (VIN_B, "2023-10-01", "PREVENTIVO", 5, "001"),
            (VIN_A, "2025-01-31", "REPARACIÓN", None, "001"),
        ])
        vehicles, _, _, preventive, _, _ = preparar(frame)
        origin = pd.Timestamp("2023-01-01")
        early = oportunidades(vehicles, preventive, origin, pd.Timestamp("2023-09-28"), CONFIG)
        exact = oportunidades(vehicles, preventive, origin, pd.Timestamp("2023-09-29"), CONFIG)
        selector = lambda table: table[table["vin"].eq(VIN_A) & table["hito"].eq(5)].iloc[0]
        self.assertFalse(selector(early)["madura"])
        self.assertEqual(selector(exact)["esperada"], pd.Timestamp("2023-07-01"))
        self.assertTrue(selector(exact)["en ventana"])
        self.assertFalse(selector(exact)["exacto en ventana"])
        self.assertEqual(preventive.filter(items=["secuencia"]).iloc[1:4]["secuencia"].tolist(),
                         ["Salta hitos", "Repite", "Retrocede"])
        late = oportunidades(vehicles, preventive, origin, pd.Timestamp("2025-01-31"), CONFIG)
        self.assertTrue(late[late["vin"].eq(VIN_B) & late["hito"].eq(5)].iloc[0]["retorno tardío"])
        self.assertTrue(late[late["vin"].eq(VIN_C) & late["hito"].eq(1)].iloc[0]["atraso 12m"])
        empty = tasas(early.iloc[:0], ["parque"], 30)
        self.assertTrue(empty.empty)

    def test_stock_activation_inactivity_and_reactivation(self):
        frame = sources([(VIN_A, "2023-01-01"), (VIN_B, "2023-01-15")], [
            (VIN_A, "2023-01-31", "PREVENTIVO", 1, "001"),
            (VIN_C, "2023-02-01", "REPARACIÓN", None, "002"),
            (VIN_A, "2024-02-01", "REPARACIÓN", None, "001"),
            (VIN_C, "2024-02-18", "PREVENTIVO", 10, "002"),
            (VIN_A, "2024-02-29", "REPARACIÓN", None, "001"),
        ])
        vehicles, orders, _, _, coverage, _ = preparar(frame)
        monthly, detail = movimientos(vehicles, orders, pd.Timestamp("2023-01-01"), coverage.iloc[1]["última_fecha"], 12)
        sel = monthly[monthly["parque"].eq("PANA") & monthly["modelo"].eq("TOTAL") & monthly["vista"].eq("Comercial")]
        jan = sel[sel["mes"].eq("2024-01")].iloc[0]
        feb = sel[sel["mes"].eq("2024-02")].iloc[0]
        self.assertEqual(jan["nueva_inactividad"], 1)
        self.assertEqual(feb["reactivación"], 1)
        self.assertEqual(feb["nunca_atendidos"], 1)
        self.assertTrue(detail.set_index("vin").loc[VIN_A, "activa_comercial"])
        self.assertFalse(detail.set_index("vin").loc[VIN_A, "activa_preventiva"])
        self.assertEqual(monthly["descuadre"].fillna(0).abs().sum(), 0)
        self.assertEqual(detail.set_index("vin").loc[VIN_C, "primera_comercial"], pd.Timestamp("2023-02-01"))
        self.assertEqual(detail.set_index("vin").loc[VIN_C, "primera_preventiva"], pd.Timestamp("2024-02-18"))

    def test_identity_disambiguation(self):
        frame = sources([(VIN_A, "2023-01-01")], [
            (VIN_A, "2023-02-01", "PREVENTIVO", 1, "001"),
            (VIN_A, "2023-05-01", "PREVENTIVO", 5, "001"),
            (VIN_A, "2023-09-01", "PREVENTIVO", 10, "002"),
            (VIN_C, "2023-10-01", "REPARACIÓN", None, "001"),
            (VIN_C, "2024-10-02", "REPARACIÓN", None, "001"),
        ], customers=[("001", "ANA PÉREZ"), ("001", "PEREZ ANA"), ("002", "PERSONA B"), ("002", "PERSONA C")])
        _, _, visits, _, coverage, _ = preparar(frame)
        start, cutoff = coverage.iloc[1][["primera_fecha", "última_fecha"]]
        self.assertEqual(visits["cliente_validado"].notna().sum(), 4)
        indicators, _ = lealtad(visits, start, cutoff, 12)
        self.assertEqual(indicators.loc[indicators["indicador"].eq("Clientes con más de un VIN observado"), "numerador"].item(), 1)
        self.assertEqual(indicators.loc[indicators["indicador"].eq("Clientes con reactivación observada"), "numerador"].item(), 1)

    def test_forecast_probability_and_exact_grade(self):
        frame = sources([(VIN_A, "2023-01-01"), (VIN_B, "2023-01-01"), (VIN_C, "2024-01-01")], [
            (VIN_A, "2023-01-01", "REPARACIÓN", None, "001"),
            (VIN_A, "2023-02-01", "PREVENTIVO", 5, "001"),
            (VIN_A, "2023-08-01", "PREVENTIVO", 10, "001"),
            (VIN_C, "2024-01-31", "REPARACIÓN", None, "001"),
        ])
        vehicles, _, _, preventive, coverage, _ = preparar(frame)
        start, cutoff = coverage.iloc[1][["primera_fecha", "última_fecha"]]
        config = dict(CONFIG, muestra_minima=1, meses_pronostico=5, mejora_retorno_pp=10)
        opportunities_frame = oportunidades(vehicles, preventive, start, cutoff, config)
        forecast, _, backlog, _, forecast_start, _ = proyectar(vehicles, preventive, opportunities_frame, coverage, cutoff, config)
        self.assertEqual(forecast_start, pd.Timestamp("2024-02-01"))
        theoretical = forecast[(forecast["escenario"].eq(SCENARIOS[0])) & (forecast["componente"].eq("PANA existente"))]
        self.assertEqual(theoretical.loc[theoretical["hito esperado"].eq(1), "servicios"].sum(), 1)
        self.assertTrue((forecast["servicios hito exacto"] <= forecast["servicios"]).all())
        self.assertGreaterEqual(backlog["oportunidades"].sum(), 1)
        self.assertFalse(forecast.duplicated(subset=forecast.columns[:-2]).any())

    def test_workbook_round_trip_and_charts(self):
        frame = sources([(VIN_A, "2023-01-01")], [
            (VIN_A, "2023-01-01", "REPARACIÓN", None, "001"),
            (VIN_A, "2023-02-01", "PREVENTIVO", 1, "001"),
            (VIN_A, "2023-07-01", "PREVENTIVO", 5, "001"),
            (VIN_A, "2024-02-12", "PREVENTIVO", 10, "001"),
            (VIN_C, "2024-08-29", "REPARACIÓN", None, "002"),
        ])
        tables, annual = construir(frame, dict(CONFIG, muestra_minima=1, meses_pronostico=3))
        with tempfile.TemporaryDirectory() as target:
            path = exportar(tables, annual, target, dict(CONFIG, muestra_minima=1, meses_pronostico=3))
            book = load_workbook(path, read_only=True)
            try:
                self.assertEqual(book.sheetnames[0], "Historia del parque")
                self.assertIn("Base oportunidades", book.sheetnames)
                self.assertIn("Cascada prev CRV", book.sheetnames)
                self.assertIn("Mapa cohortes PANA", book.sheetnames)
            finally:
                book.close()
            with ZipFile(path) as archive:
                charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
                self.assertGreater(len(charts), 30)
                self.assertEqual(sum(b"percentStacked" in archive.read(name) for name in charts), 12)
                xml = [archive.read(name) for name in charts]
                variations = [chart for chart in xml if b"interanual mensual por KM" in chart]
                self.assertEqual(len(variations), 5)
                self.assertTrue(all(b'<invertIfNegative val="0"' in chart for chart in variations))

    def test_priority_aliases_and_plan_exclusions(self):
        names = modelo(pd.Series(["CR-V", "Wr V", "H‑R V", "Pilot", "ODYSSET", "CR-V Touring", "MD-X"]))
        self.assertEqual(names.tolist(), ["CRV", "WRV", "HRV", "PILOT", "ODISSEY", "CR-V TOURING", "MDX"])
        plan = pd.DataFrame({"mes": ["2027-01"] * 3, "modelo": ["CR-V", "MDX", "ODYSSET"], "entregas": ["2", "5", "3"]})
        with patch("main.entrada_opcional", return_value=plan):
            actual = leer_plan(CONFIG)
        self.assertEqual(actual["modelo"].tolist(), ["CRV", "ODISSEY"])
        self.assertEqual(actual["entregas"].sum(), 5)
        self.assertEqual(actual.attrs["auditoría"]["Filas excluidas del plan retail por GLORY o MDX"], 1)

    def test_excludes_vin_across_both_sources_without_false_capture(self):
        frame = sources([(VIN_A, "2023-01-01"), (VIN_B, "2023-01-02")], [
            (VIN_A, "2023-02-01", "PREVENTIVO", 1, "001"),
            (VIN_B, "2023-02-01", "PREVENTIVO", 1, "001"),
            (VIN_C, "2023-08-01", "PREVENTIVO", 10, "002"),
        ])
        frame["retail.xlsx"]["modelo"] = ["GLORY", "CR-V"]
        frame["taller.xlsx"]["modelo"] = ["GLORY", "MDX", "WR-V"]
        vehicles, orders, _, _, coverage, quality = preparar(frame)
        self.assertNotIn(VIN_A, vehicles["vin"].tolist())
        self.assertNotIn(VIN_A, orders["vin"].tolist())
        self.assertEqual(vehicles.set_index("vin").loc[VIN_B, ["parque", "modelo"]].tolist(), ["PANA", "CRV"])
        self.assertEqual(coverage.iloc[0]["primera_fecha"], pd.Timestamp("2023-01-01"))
        self.assertEqual(coverage.iloc[0]["primera_fecha_usable"], pd.Timestamp("2023-01-02"))
        self.assertEqual(quality.loc[quality["control"].eq("VIN excluidos por GLORY o MDX"), "filas o unidades"].item(), 1)

    def test_ambiguous_mixed_labels_require_canonical_evidence(self):
        frame = sources([(VIN_A, "2023-01-01")], [(VIN_A, "2023-02-02", "PREVENTIVO", 1, "001")])
        frame["retail.xlsx"]["modelo"] = "MDX"
        frame["taller.xlsx"]["modelo"] = "CRV"
        with self.assertRaisesRegex(ValueError, "evidencia válida contradictoria o insuficiente"):
            preparar(frame)

    def test_grouping_is_stable_and_rates_are_recomputed(self):
        annual = pd.DataFrame([
            ("2024", "TOTAL", "TOTAL", "Dentro de cobertura", 100),
            ("2024", "TOTAL", "CRV", "Dentro de cobertura", 90),
            ("2024", "TOTAL", "CIVIC", "Dentro de cobertura", 4),
            ("2024", "TOTAL", "CITY", "Dentro de cobertura", 3),
            ("2024", "TOTAL", "JAZZ", "Dentro de cobertura", 3),
        ], columns=["periodo", "parque", "modelo", "cobertura", "visitas_preventivas"])
        park = pd.DataFrame([("TOTAL", "Comercial", "TOTAL", 100), ("TOTAL", "Comercial", "JAZZ", 6)],
                            columns=["parque", "vista", "modelo", "parque_observado"])
        mapping, labels, _ = agrupación(annual, park, .05)
        self.assertEqual(mapping["JAZZ"], "JAZZ")
        self.assertEqual(mapping["CIVIC"], OTHER)
        self.assertIn("PILOT", labels)
        comparison = pd.DataFrame({"año previo": [2025, 2025], "comparación": ["enero"] * 2,
                                   "cobertura": ["Comparable"] * 2, "modelo": ["CIVIC", "CITY"]})
        for suffix in ("2026", "previo"):
            for label, values in [("elegibles", [10, 90]), ("retornos", [9, 9]), ("exactos", [5, 6]),
                                  ("visitas", [40, 60]), ("visitas_preventivas", [20, 25])]:
                comparison[f"{label} {suffix}"] = values
        row = comparación_visual(comparison, mapping, 30).iloc[0]
        self.assertEqual(row["retención 2026_pct"], .18)
        self.assertEqual(row["visitas 2026"], 100)

    def test_composition_and_waterfall_reconcile(self):
        park = pd.DataFrame([("TOTAL", "Comercial", "TOTAL", 7, 12, 2, 3),
                             ("TOTAL", "Preventiva", "TOTAL", 4, 12, 3, 5)],
                            columns=["parque", "vista", "modelo", "cierre", "parque_observado",
                                     "nunca_atendidos", "inactivos_previos"])
        self.assertEqual(composición(park).iloc[0, :6].tolist(), ["TOTAL", 12, 4, 3, 3, 2])
        snow = pd.DataFrame([("TOTAL", "TOTAL", "2026-01", 10, 2, 1, 4, 9),
                             ("TOTAL", "TOTAL", "2026-02", 9, 0, 1, 1, 9)],
                            columns=["modelo", "parque", "mes", "apertura", "primera_activación",
                                     "reactivación", "nueva_inactividad", "cierre"])
        result = cascada(snow, "TOTAL", pd.Timestamp("2026-02-28"))
        self.assertEqual(result["Variación con signo"].tolist(), [10, 2, 2, -5, 9])
        self.assertEqual(result.loc[result["Movimiento"].eq("Nueva inactividad"), "Base invisible"].item(), 9)

    def test_retention_history_excludes_immature_and_early_pana_cycles(self):
        opp = pd.DataFrame({"vin": [VIN_A, VIN_A, VIN_B, VIN_C], "modelo": ["CRV"] * 4,
                            "esperada": pd.to_datetime(["2026-01-15"] * 3 + ["2026-05-15"]),
                            "parque": ["PANA", "PANA", "NOPANA", "PANA"],
                            "tipo": ["Entrega", "Ciclo observado", "Ciclo observado", "Ciclo observado"],
                            "hito": [1, 10, 10, 15], "madura": [True, True, True, False],
                            "origen cubierto": [True] * 4, "en ventana": [True, False, True, True],
                            "exacto en ventana": [True, False, True, True]})
        start, end = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-05-31")
        history = tasas_históricas(opp, pd.period_range(start, end, freq="M"), "M", 1, {}, ["CRV"], 90, start, end)
        data = history.set_index(["periodo", "segmento"])
        self.assertEqual(data.loc[("2026-01", "TOTAL"), "elegibles"], 3)
        self.assertEqual(data.loc[("2026-01", "PANA"), "elegibles"], 1)
        self.assertEqual(data.loc[("2026-01", "NOPANA"), "retornos"], 1)
        self.assertTrue(pd.isna(data.loc[("2026-05", "TOTAL"), "retención_pct"]))
        self.assertEqual(data.loc[("2026-05", "TOTAL"), "inmaduras"], 1)


if __name__ == "__main__":
    unittest.main()
