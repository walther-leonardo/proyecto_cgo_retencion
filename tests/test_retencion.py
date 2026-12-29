import tempfile
import unittest
from pathlib import Path

import pandas as pd

from datos import CONTRACT, fechas, grado, preparar
from excel import exportar
from historico import lealtad
from main import configuracion, construir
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
            (VIN_C, "2024-08-29", "REPARACIÓN", None, "002"),
        ])
        tables, annual = construir(frame, dict(CONFIG, muestra_minima=1, meses_pronostico=3))
        with tempfile.TemporaryDirectory() as target:
            path = exportar(tables, annual, target)
            self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
