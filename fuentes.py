"""Lecturas de los tres libros de negocio con Microsoft Graph."""

import argparse
import os
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import msal
import pandas as pd
import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
LEGACY = ROOT.parent / "proyecto_cgo_demanda"
FILES = ("retail.xlsx", "taller.xlsx", "clientes.xlsx")
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["Sites.Read.All"]
SITE = "INTELIGENCIACOMERCIAL"
FOLDER = "33.- proyecto CGO demanda proyectada/registros negocio"


def token(interactive=False):
    env_file = Path(os.getenv("CGO_ENV_FILE", ROOT / ".env"))
    if not env_file.exists() and "CGO_ENV_FILE" not in os.environ:
        env_file = LEGACY / ".env"
    values = dotenv_values(env_file)
    tenant = os.getenv("TENANT_ID") or values.get("TENANT_ID")
    client = os.getenv("CLIENT_ID") or values.get("CLIENT_ID")
    if not tenant or not client:
        raise RuntimeError("Configure TENANT_ID y CLIENT_ID en .env o CGO_ENV_FILE.")

    local_cache = ROOT / "token_cache.bin"
    previous_cache = Path(os.getenv("CGO_TOKEN_CACHE", LEGACY / "token_cache.bin"))
    cache = msal.SerializableTokenCache()
    using_previous_cache = False
    for path in (local_cache, previous_cache):
        if path.exists():
            try:
                cache.deserialize(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise RuntimeError("La caché local de autenticación no se puede leer.") from None
            using_previous_cache = path != local_cache
            break
    http = requests.Session()
    try:
        app = msal.PublicClientApplication(
            client, authority=f"https://login.microsoftonline.com/{tenant}",
            token_cache=cache, timeout=20, http_client=http,
        )
        accounts = app.get_accounts()
        username = os.getenv("CGO_ACCOUNT")
        if username:
            accounts = app.get_accounts(username=username)
        # Al migrar una sesión, se pide un token nuevo con los permisos de este cliente.
        result = (app.acquire_token_silent_with_error(SCOPES, account=accounts[0], force_refresh=using_previous_cache)
                  if len(accounts) == 1 else None)
        if not result or "access_token" not in result:
            if not interactive:
                code = (result or {}).get("error", "inicio_requerido")
                raise RuntimeError(f"Autenticación ({code}). Ejecute python main.py --login.")
            flow = app.initiate_device_flow(scopes=SCOPES)
            if "user_code" not in flow:
                raise RuntimeError(f"No se pudo iniciar sesión ({flow.get('error', 'sin código')}).")
            print(flow["message"], flush=True)
            result = app.acquire_token_by_device_flow(flow)
            if "access_token" not in result:
                raise RuntimeError(f"Autenticación rechazada ({result.get('error', 'sin código')}).")
    except requests.RequestException as error:
        raise RuntimeError(f"Conexión con Microsoft Entra fallida ({type(error).__name__}).") from None
    except ValueError:
        raise RuntimeError("Microsoft Entra no aceptó la configuración local. Revise TENANT_ID y CLIENT_ID.") from None
    finally:
        http.close()

    if cache.has_state_changed:
        local_cache.write_text(cache.serialize(), encoding="utf-8")
    return result["access_token"]


def load_sources(interactive=False, probe=False):
    with requests.Session() as session:
        session.headers["Authorization"] = f"Bearer {token(interactive)}"

        def get(path, label, **kwargs):
            try:
                response = session.get(GRAPH + path, timeout=(15, 120), **kwargs)
            except requests.RequestException as error:
                raise RuntimeError(f"Lectura de {label} fallida ({type(error).__name__}).") from None
            if not response.ok:
                raise RuntimeError(f"Microsoft Graph devolvió HTTP {response.status_code} al leer {label}.")
            return response

        sites = get("/sites", "sitio", params={"search": SITE}).json()["value"]
        matches = [site for site in sites if site.get("webUrl", "").rstrip("/").split("/")[-1].casefold()
                   == SITE.casefold() or site.get("displayName", "").casefold() == SITE.casefold()]
        if len(matches) != 1:
            raise RuntimeError("El sitio de negocio no está disponible de forma inequívoca.")
        drives = get(f"/sites/{matches[0]['id']}/drives", "bibliotecas").json()["value"]
        drives = [drive for drive in drives if drive["name"].casefold() == "documentos"]
        if len(drives) != 1:
            raise RuntimeError("No se encontró la biblioteca Documentos.")
        sources = {}
        for name in FILES:
            path = quote(f"{FOLDER}/{name}", safe="/")
            content = get(f"/drives/{drives[0]['id']}/root:/{path}:/content", name).content
            try:
                sources[name] = pd.read_excel(BytesIO(content), dtype=object, keep_default_na=False)
            except (ValueError, OSError) as error:
                raise RuntimeError(f"No se pudo leer {name} como Excel ({type(error).__name__}).") from None
            if probe:
                print(f"{name}: {len(sources[name]):,} filas, {len(sources[name].columns)} columnas", flush=True)
                print("  " + ", ".join(map(str, sources[name].columns)), flush=True)
        return sources


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--login", action="store_true")
    args = parser.parse_args()
    try:
        load_sources(args.login, probe=True)
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")
