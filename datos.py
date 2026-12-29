"""Normalización de fuentes y consolidación de órdenes en visitas."""

import re
import unicodedata

import pandas as pd


CONTRACT = {
    "retail.xlsx": ("vin", "modelo", "año", "f entrega", "sede"),
    "taller.xlsx": ("id doc", "f orden", "servicio1", "servicio2", "vin", "modelo", "año", "sede"),
    "clientes.xlsx": ("nro documento",),
}
UNKNOWN = "Sin dato"
PRIORITY = ("CRV", "WRV", "HRV", "PILOT")
EXCLUDED = ("GLORY", "MDX")
MODEL_ALIASES = {model: model for model in (*PRIORITY, *EXCLUDED, "ODISSEY")}
MODEL_ALIASES.update({"ODYSSET": "ODISSEY", "ODYSSEY": "ODISSEY"})
SAP_START = pd.Timestamp("2025-01-01")
SAP_END = pd.Timestamp("2025-03-31")


def texto(series):
    normalized = series.astype("string").str.strip().str.upper().str.replace(r"\s+", " ", regex=True)
    return normalized.mask(normalized.isin(["", "NAN", "NONE", "<NA>", "NULL", "N/A", "-", "SIN DATO"]))


def documento(series):
    result = texto(series).str.replace(r"^(\d+)\.0+$", r"\1", regex=True)
    return result.mask(result.str.fullmatch(r"0+", na=False))


def modelo(series):
    labels = texto(series)
    keys = labels.str.replace(r"[\s‐‑–—-]+", "", regex=True)
    return keys.map(MODEL_ALIASES).astype("string").fillna(labels)


def limpiar_modelos(retail, workshop, count):
    """Resuelve evidencia mixta antes de excluir VIN o clasificar el parque."""
    models = pd.concat([retail[["vin", "modelo", "fecha"]].assign(retail=True),
                        workshop[["vin", "modelo", "fecha"]].assign(retail=False)], ignore_index=True)
    suspects = models["modelo"].isin(EXCLUDED)
    flagged = pd.Index(models.loc[suspects, "vin"].dropna().unique())
    evidence = models[models["vin"].isin(flagged) & ~suspects & models["modelo"].notna()]
    resolved = {}
    ambiguous = 0
    for vin, group in evidence.groupby("vin"):
        deliveries = group[group["retail"] & group["fecha"].notna()]["modelo"].unique()
        service = group[~group["retail"] & group["fecha"].notna()]
        if len(deliveries) == 1:
            resolved[vin] = deliveries[0]
        elif not len(deliveries) and group["modelo"].nunique() == 1 and service["fecha"].nunique() >= 2:
            resolved[vin] = group["modelo"].iloc[0]
        else:
            ambiguous += 1
    if ambiguous:
        raise ValueError(f"{ambiguous} VIN con GLORY o MDX y evidencia válida contradictoria o insuficiente. "
                         "Valide el modelo canónico en Retail y Taller antes de regenerar.")
    excluded_vins = flagged.difference(list(resolved))
    count("Retail y Taller", "VIN excluidos por GLORY o MDX", len(excluded_vins))
    count("Retail y Taller", "VIN conservados con modelo válido comprobado", len(resolved))
    for label in EXCLUDED:
        count("Retail y Taller", f"VIN excluidos con etiqueta {label}",
              models.loc[models["vin"].isin(excluded_vins) & models["modelo"].eq(label), "vin"].nunique())
    clean = []
    for name, frame in (("retail.xlsx", retail), ("taller.xlsx", workshop)):
        incorrect = frame["modelo"].isin(EXCLUDED)
        replacement = frame["vin"].map(resolved)
        repaired = incorrect & replacement.notna()
        excluded = frame["vin"].isin(excluded_vins) | (incorrect & ~repaired)
        for label in EXCLUDED:
            count(name, f"Filas con etiqueta {label}", frame["modelo"].eq(label).sum())
        count(name, "Filas con GLORY o MDX corregidas mediante evidencia válida", repaired.sum())
        count(name, "Filas excluidas por GLORY o MDX", excluded.sum())
        count(name, "VIN retirados de la fuente por exclusión del parque",
              frame.loc[excluded, "vin"].nunique())
        retained = frame.loc[~excluded].copy()
        retained["modelo"] = retained["modelo"].where(~repaired.loc[retained.index], replacement)
        count(name, "Filas conservadas tras depurar modelos", len(retained))
        if len(frame) != int(excluded.sum()) + len(retained):
            raise ValueError("La depuración de modelos no reconcilia las filas de entrada.")
        clean.append(retained)
    return clean


def fechas(series):
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.normalize()
    # Los libros históricos combinan seriales de Excel y fechas de celda.
    numeric = pd.to_numeric(series, errors="coerce")
    serial = numeric.between(20_000, 100_000)
    parsed = pd.to_datetime(series.mask(serial | numeric.notna()), errors="coerce", format="mixed", dayfirst=True)
    iso = series.astype("string").str.match(r"^\d{4}-\d{2}-\d{2}", na=False)
    parsed.loc[iso] = pd.to_datetime(series.loc[iso], errors="coerce", format="ISO8601")
    parsed.loc[serial] = pd.to_datetime(numeric.loc[serial], unit="D", origin="1899-12-30")
    return parsed.dt.normalize()


def grado(label):
    """Lee el nivel nominal del servicio, expresado en miles de km."""
    if pd.isna(label):
        return None
    number = re.search(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d+)(?![\d.,])(?:\s*(K|MIL)\b)?", label)
    if not number:
        return None
    digits, suffix = number.groups()
    value = int(digits.replace(",", "").replace(".", ""))
    if suffix is None and value >= 1000 and value % 1000 == 0:
        value //= 1000
    return value if value == 1 or value >= 5 and value % 5 == 0 else None


def fuente(frame, name):
    result = frame.copy()
    result.columns = result.columns.map(lambda s: str(s).strip().casefold())
    if result.columns.has_duplicates:
        raise ValueError(f"{name} contiene encabezados duplicados.")
    missing = set(CONTRACT[name]) - set(result)
    if missing:
        raise ValueError(f"Columnas requeridas en {name}: {', '.join(sorted(missing))}.")
    return result


def consolidar(orders):
    orders = orders.sort_values(["vin", "fecha", "orden", "fila"]).copy()
    ids = []
    current_vin = anchor = None
    visit = 0
    for vin, date in orders[["vin", "fecha"]].itertuples(index=False, name=None):
        if vin != current_vin:
            current_vin, anchor, visit = vin, date, 1
        elif (date - anchor).days > 7:
            anchor, visit = date, visit + 1
        ids.append(visit)
    orders["visita"] = pd.Series(ids, index=orders.index, dtype="int64")
    keys = ["vin", "visita"]
    summaries = orders.groupby(keys, sort=False).agg(
        fecha=("fecha", "min"), fin=("fecha", "max"), ordenes=("orden", "nunique"),
        filas=("orden", "size"), preventivo=("preventivo", "any"), todos_preventivos=("preventivo", "all"),
        documentos=("documento", "nunique"), grados=("hito", "nunique"),
    ).reset_index()
    representatives = orders.drop_duplicates(keys, keep="last")[keys + ["sede", "documento", "hito"]]
    visits = summaries.merge(representatives, on=keys, validate="one_to_one")
    visits["documento"] = visits["documento"].where(visits["documentos"].eq(1))
    return visits


def secuencia(visits):
    visits = visits.copy()
    maximum = visits.groupby("vin", sort=False)["hito"].cummax()
    previous = maximum.groupby(visits["vin"], sort=False).ffill().groupby(visits["vin"], sort=False).shift()
    grade = visits["hito"]
    visits["avance"] = grade.notna() & (previous.isna() | grade.gt(previous))
    visits["secuencia"] = "Sin hito válido"
    visits.loc[grade.notna() & previous.isna(), "secuencia"] = "Primer hito observado"
    next_grade = (previous + 5).where(previous.ne(1), 5)
    for mask, label in (
        (grade.eq(previous), "Repite"), (grade.lt(previous), "Retrocede"),
        (grade.eq(next_grade), "Siguiente"), (grade.gt(next_grade), "Salta hitos"),
    ):
        visits.loc[mask, "secuencia"] = label
    return visits


def preparar(sources):
    retail, orders, customers = (fuente(sources[name], name) for name in CONTRACT)
    quality = []

    def count(source, label, value):
        quality.append((source, label, int(value)))

    for name, frame in zip(CONTRACT, (retail, orders, customers)):
        count(name, "Filas recibidas", len(frame))
        count(name, "Duplicados exactos", frame.duplicated().sum())
        if "nro documento" in frame:
            frame["documento"] = documento(frame["nro documento"])
        else:
            frame["documento"] = pd.Series(pd.NA, index=frame.index, dtype="string")
        count(name, "Filas sin documento de cliente", frame["documento"].isna().sum())

    for name, frame, date_col in (("retail.xlsx", retail, "f entrega"), ("taller.xlsx", orders, "f orden")):
        for col in ("vin", "modelo", "año", "sede"):
            frame[col] = texto(frame[col])
        raw_vin = frame["vin"]
        frame["vin"] = raw_vin.where(raw_vin.str.fullmatch(r"[A-Z0-9]+", na=False) & ~raw_vin.str.fullmatch(r"0+", na=False))
        frame["fecha"] = fechas(frame[date_col])
        original_model = frame["modelo"]
        frame["modelo"] = modelo(original_model)
        changed = original_model.notna() & original_model.ne(frame["modelo"])
        for alias, size in original_model[changed].value_counts().items():
            canonical = MODEL_ALIASES[re.sub(r"[\s‐‑–—-]+", "", alias)]
            count(name, f"Alias corregido {alias} → {canonical}", size)
        count(name, "VIN vacío o inválido", frame["vin"].isna().sum())
        count(name, "VIN válido con longitud distinta de 17", (frame["vin"].notna() & frame["vin"].str.len().ne(17)).sum())
        count(name, "Fecha vacía o inválida", frame["fecha"].isna().sum())
        count(name, "Modelo sin dato", frame["modelo"].isna().sum())
        count(name, "Filas fechadas en Q1 2025", frame["fecha"].between(SAP_START, SAP_END).sum())

    raw_ranges = [frame.dropna(subset=["vin", "fecha"])["fecha"].agg(["min", "max"])
                  for frame in (retail, orders)]
    retail, orders = limpiar_modelos(retail, orders, count)
    usable_ranges = [frame.dropna(subset=["vin", "fecha"])["fecha"].agg(["min", "max"])
                     for frame in (retail, orders)]
    retail = retail.drop_duplicates()
    orders = orders.drop_duplicates().copy()
    retail_ids = pd.Index(retail["vin"].dropna().unique())
    r = retail.dropna(subset=["vin", "fecha"]).sort_values(["fecha", "modelo", "año"], kind="stable")
    count("retail.xlsx", "VIN con varias fechas de entrega", r.groupby("vin")["fecha"].nunique().gt(1).sum())
    vehicles = r.drop_duplicates("vin")[["vin", "fecha", "modelo", "año", "sede"]].rename(columns={"fecha": "entrega"})
    book = orders.dropna(subset=["vin", "fecha"]).copy()
    book["fila"] = book.index
    book["orden"] = documento(book["id doc"])
    book["servicio"] = texto(book["servicio1"]).fillna(UNKNOWN)
    book["preventivo"] = book["servicio"].eq("PREVENTIVO")
    book["hito"] = texto(book["servicio2"]).where(book["preventivo"]).map(grado).astype("Int64")
    count("taller.xlsx", "Filas elegibles sin ID de orden", book["orden"].isna().sum())
    count("taller.xlsx", "ID de orden compartido entre VIN", book.groupby("orden")["vin"].nunique().gt(1).sum())
    count("taller.xlsx", "Preventivos sin hito válido", (book["preventivo"] & book["hito"].isna()).sum())
    count("taller.xlsx", "Filas con VIN de Retail sin entrega válida",
          (book["vin"].isin(retail_ids) & ~book["vin"].isin(vehicles["vin"])).sum())
    retail_start, retail_end = raw_ranges[0]
    start, cut = raw_ranges[1]
    if pd.isna(cut) or pd.isna(retail_start):
        raise ValueError("Retail y Taller deben contener registros con VIN y fecha válidos.")
    count("retail.xlsx", "Filas con fecha de entrega posterior al corte de Taller", r["fecha"].gt(cut).sum())

    book["parque"] = book["vin"].isin(retail_ids).map({True: "PANA", False: "NOPANA"})
    delivery = book["vin"].map(vehicles.set_index("vin")["entrega"])
    count("taller.xlsx", "Filas anteriores a entrega Retail", book["fecha"].lt(delivery).sum())
    first_taller = (book.sort_values(["fecha", "fila"], kind="stable")
                   .drop_duplicates("vin")[["vin", "fecha", "modelo", "año", "sede", "parque"]])
    vehicles = vehicles[vehicles["entrega"].le(cut)].assign(parque="PANA")
    unmatched = first_taller[~first_taller["vin"].isin(vehicles["vin"])].drop(columns="fecha")
    vehicles = pd.concat([vehicles, unmatched], ignore_index=True)
    first = first_taller.set_index("vin")
    for col in ("modelo", "año"):
        vehicles[col] = vehicles[col].fillna(vehicles["vin"].map(first[col])).fillna(UNKNOWN)
    vehicles["captura"] = vehicles["vin"].map(first["fecha"])
    vehicles["ingreso"] = vehicles["entrega"].where(vehicles["parque"].eq("PANA"), vehicles["captura"])
    book = book.merge(vehicles[["vin", "modelo", "año"]], on="vin", suffixes=("_orden", ""), validate="many_to_one")
    book["sede"] = book["sede"].fillna(UNKNOWN)
    all_visits = consolidar(book)
    preventive = secuencia(consolidar(book[book["preventivo"]]))
    dims = vehicles[["vin", "parque", "modelo", "año"]]
    all_visits = all_visits.merge(dims, on="vin", validate="many_to_one")
    preventive = preventive.merge(dims, on="vin", validate="many_to_one")

    registry = customers["documento"].dropna()
    count("clientes.xlsx", "Documentos únicos", registry.nunique())
    count("clientes.xlsx", "Documentos con varias filas", registry.value_counts().gt(1).sum())
    validated_registry = pd.Index(registry.unique())
    if "nombre" in customers:
        def name_key(value):
            plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
            return " ".join(sorted(re.findall(r"[A-Z0-9]+", plain)))

        names = texto(customers["nombre"])
        raw_names = customers.assign(nombre=names).groupby("documento")["nombre"].nunique()
        distinct = customers.assign(nombre=names.map(name_key, na_action="ignore")).groupby("documento")["nombre"].nunique()
        ambiguous = distinct[distinct.gt(1)].index
        validated_registry = validated_registry.difference(ambiguous)
        count("clientes.xlsx", "Documentos con nombres originales diferentes", raw_names.gt(1).sum())
        count("clientes.xlsx", "Documentos excluidos por nombres incompatibles tras normalización", len(ambiguous))
    count("taller.xlsx", "Órdenes con documento reconocido en maestro", book["documento"].isin(registry).sum())
    count("taller.xlsx", "Visitas con varios documentos", all_visits["documentos"].gt(1).sum())
    count("taller.xlsx", "Visitas con documento representativo en maestro", all_visits["documento"].isin(registry).sum())
    count("taller.xlsx", "Visitas preventivas con varios hitos", preventive["grados"].gt(1).sum())
    all_visits["cliente_validado"] = all_visits["documento"].where(all_visits["documento"].isin(validated_registry))
    count("taller.xlsx", "Visitas con cliente validado tras control de consistencia", all_visits["cliente_validado"].notna().sum())

    coverage = pd.DataFrame([
        ("retail.xlsx", retail_start, retail_end, *usable_ranges[0]),
        ("taller.xlsx", start, cut, *usable_ranges[1]),
        ("clientes.xlsx", pd.NaT, pd.NaT, pd.NaT, pd.NaT),
    ], columns=["fuente", "primera_fecha", "última_fecha", "primera_fecha_usable", "última_fecha_usable"])
    return (vehicles, book, all_visits, preventive, coverage,
            pd.DataFrame(quality, columns=["fuente", "control", "filas o unidades"]))
