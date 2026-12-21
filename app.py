import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta, datetime
import json
import base64
import io
import hashlib
from PIL import Image
import streamlit.components.v1 as components

# =========================================================================
# CONFIGURACIÓN INICIAL
# =========================================================================
st.set_page_config(
    page_title="INTEGRA PMO | SEMBRA",
    layout="wide",
    page_icon="🏗️",
    initial_sidebar_state="expanded"
)

DOMINIO_CORREO = "@sembra.com"
CORREO_SOPORTE = "sistemas@sembra.com"
TITULO_SISTEMA = "GESTIÓN DE EJECUCIÓN DE OBRAS"
SHEET_ID = "1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8"

HOJAS_REQUERIDAS = {
    "Maestro_Proyectos": ["Nombre_Proyecto", "Presupuesto", "SPI", "CPI", "Avance_Plan", "Avance_Real", "EAC", "IP", "PPC"],
    "Usuarios_Roles": ["Email", "Nombre", "Rol", "Proyecto_Asignado", "Contrasena"],
    "RS_Campo": ["Fecha", "Proyecto", "Frente", "Partida", "Avance_Plan", "Avance_Real", "Cumplio", "Causa", "Responsable", "Comentario", "Registrado_Por"],
    "TH_Tareo": ["Fecha", "Proyecto", "Frente", "Categoria", "HH_Plan", "HH_Real", "Costo_HH", "Comentario", "Registrado_Por"],
    "CS_Compras": ["Fecha", "Proyecto", "Codigo_Req", "Descripcion", "Categoria", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por"],
    "ETL_Logs": ["Fecha_Hora", "Usuario", "Hoja", "Modo", "Filas", "Estado"]
}


# =========================================================================
# ESTILOS CSS
# =========================================================================
def local_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }

        header[data-testid="stHeader"] { display: none !important; }
        #MainMenu { visibility: hidden; }
        footer { visibility: hidden; }

        [data-testid="stAppViewContainer"] {
            background-color: #f1f5f9 !important;
        }

        .block-container {
            padding-top: 0.8rem !important;
            padding-bottom: 1rem !important;
            padding-left: 1.4rem !important;
            padding-right: 1.4rem !important;
            max-width: 100% !important;
        }

        iframe {
            width: 100% !important;
            border: none;
            border-radius: 12px;
        }

        /* ---------------- SIDEBAR OSCURO ---------------- */
        [data-testid="stSidebar"] {
            background-color: #0f172a !important;
            border-right: 1px solid #1e293b !important;
            width: 255px !important;
        }
        [data-testid="stSidebar"] > div:first-child {
            padding-top: 0.8rem !important;
        }
        [data-testid="stSidebar"] * {
            color: #e2e8f0 !important;
        }

        .sb-logo-wrap {
            display: flex;
            align-items: center;
            justify-content: flex-start;
            padding: 2px 4px 12px 4px;
            border-bottom: 1px solid #1e293b;
            margin-bottom: 10px;
        }
        .sb-logo {
            height: 38px !important;
            width: auto !important;
            max-width: 150px !important;
            object-fit: contain !important;
            filter: drop-shadow(0 0 0 transparent) !important;
        }

        .sb-section-label {
            font-size: 10px !important;
            font-weight: 700 !important;
            letter-spacing: 1.3px !important;
            text-transform: uppercase !important;
            color: #64748b !important;
            margin: 10px 0 4px 4px;
        }

        .sb-pills {
            display: flex;
            gap: 6px;
            margin: 4px 0 10px 0;
        }
        .sb-pill {
            flex: 1;
            text-align: center;
            font-size: 10.5px !important;
            font-weight: 700 !important;
            padding: 4px 6px;
            border-radius: 6px;
            background: #1e293b;
            color: #94a3b8 !important;
            border: 1px solid #334155;
        }
        .sb-pill.active {
            background: #0284c7 !important;
            color: #ffffff !important;
            border-color: #38bdf8 !important;
        }

        .sb-user-card {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 9px;
            padding: 8px 10px;
            margin-bottom: 8px;
        }
        .sb-user-name {
            font-size: 12.5px;
            font-weight: 700;
            color: #ffffff !important;
        }
        .sb-user-role {
            font-size: 10.5px;
            color: #94a3b8 !important;
        }

        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #1e293b !important;
            border: 1px solid #334155 !important;
            border-radius: 8px !important;
            color: #f8fafc !important;
            font-size: 12px !important;
            font-weight: 600 !important;
        }
        [data-testid="stSidebar"] label {
            font-size: 10.5px !important;
            font-weight: 600 !important;
            color: #94a3b8 !important;
            text-transform: uppercase;
            letter-spacing: 0.8px;
        }

        [data-testid="stSidebar"] .stButton > button {
            width: 100% !important;
            background-color: #1e293b !important;
            color: #cbd5e1 !important;
            border: 1px solid #334155 !important;
            border-radius: 7px !important;
            padding: 6px 10px !important;
            font-size: 12.5px !important;
            font-weight: 500 !important;
            text-align: left !important;
            justify-content: flex-start !important;
            transition: all 0.15s ease !important;
            margin-bottom: 2px !important;
        }
        [data-testid="stSidebar"] .stButton > button:hover {
            background-color: #334155 !important;
            color: #ffffff !important;
            border-color: #38bdf8 !important;
        }

        [data-testid="stSidebar"] button[kind="primary"] {
            background-color: #1d4ed8 !important;
            color: #ffffff !important;
            border-color: #3b82f6 !important;
            font-weight: 700 !important;
        }
        [data-testid="stSidebar"] button[kind="primary"]:hover {
            background-color: #2563eb !important;
        }

        [data-testid="stSidebar"] div[data-testid="stExpander"] details {
            background-color: transparent !important;
            border: none !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important;
            color: #94a3b8 !important;
            border: none !important;
            font-size: 10.5px !important;
            font-weight: 700 !important;
            letter-spacing: 1.1px !important;
            text-transform: uppercase !important;
            padding: 5px 2px !important;
        }

        /* ---------------- TOPBAR + HEADER COMPACTO ---------------- */
        .app-topbar {
            background: #0f172a;
            color: #ffffff;
            border-radius: 10px;
            padding: 10px 16px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 8px;
            box-shadow: 0 3px 10px rgba(15, 23, 42, 0.12);
        }
        .app-topbar-left {
            display: flex;
            align-items: center;
            gap: 12px;
        }
        .app-module-pill {
            background: #0284c7;
            color: #ffffff;
            font-size: 10.5px;
            font-weight: 700;
            padding: 3px 9px;
            border-radius: 5px;
            text-transform: uppercase;
        }
        .app-tab-active {
            color: #ffffff;
            font-size: 12px;
            font-weight: 700;
            border-bottom: 2px solid #f59e0b;
            padding-bottom: 3px;
        }
        .app-tab-muted {
            color: #94a3b8;
            font-size: 12px;
            font-weight: 600;
        }
        .app-topbar-right {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .app-project-chip {
            background: #1e293b;
            border: 1px solid #334155;
            color: #e2e8f0;
            font-size: 11.5px;
            font-weight: 600;
            padding: 4px 10px;
            border-radius: 6px;
        }
        .app-user-chip {
            display: flex;
            align-items: center;
            gap: 8px;
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 4px 10px 4px 5px;
        }
        .app-user-avatar {
            width: 25px;
            height: 25px;
            border-radius: 50%;
            background: #0284c7;
            color: #ffffff;
            font-size: 10.5px;
            font-weight: 800;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .app-user-meta {
            line-height: 1.1;
        }
        .app-user-meta strong {
            display: block;
            font-size: 11.5px;
            color: #ffffff;
        }
        .app-user-meta span {
            font-size: 9.5px;
            color: #94a3b8;
            text-transform: uppercase;
        }

        .page-strip {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 10px 16px;
            margin-bottom: 10px;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        .page-breadcrumb {
            font-size: 11px;
            color: #64748b;
        }
        .page-breadcrumb b { color: #0284c7; }
        .page-title {
            font-size: 18px;
            font-weight: 800;
            color: #0f172a;
            margin: 1px 0 0 0;
        }
        .page-subtitle {
            font-size: 12px;
            color: #64748b;
        }

        /* Tarjetas KPI nativas */
        .kpi-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            padding: 12px 14px;
        }
        .kpi-label {
            font-size: 11px;
            color: #64748b;
            font-weight: 600;
            text-transform: uppercase;
        }
        .kpi-value {
            font-size: 22px;
            font-weight: 800;
            color: #0f172a;
            margin-top: 2px;
        }
        .kpi-sub {
            font-size: 11px;
            color: #64748b;
        }

        /* Botones y formularios del área principal */
        .stButton > button {
            background-color: #ffffff;
            color: #0f172a;
            border: 1px solid #cbd5e1;
            border-radius: 8px;
            font-weight: 600;
            font-size: 13px;
            padding: 7px 14px;
        }
        .stButton > button:hover {
            background-color: #f8fafc;
            border-color: #0284c7;
            color: #0284c7;
        }
        div[data-testid="stForm"] {
            background-color: #ffffff;
            padding: 18px 20px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            border: 1px solid #e2e8f0;
        }
    </style>
    """, unsafe_allow_html=True)


def login_dm_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none !important;
        }

        [data-testid="stAppViewContainer"] {
            background: radial-gradient(circle at 50% 35%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important;
            font-family: 'Inter', sans-serif !important;
        }
        [data-testid="stAppViewContainer"]::before {
            content: "";
            position: fixed;
            inset: 0;
            background-image:
                linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
                linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
            background-size: 64px 64px;
            mask-image: radial-gradient(circle at center, black 30%, transparent 85%);
            pointer-events: none;
            z-index: 0;
        }

        .block-container {
            max-width: 430px !important;
            margin: 0 auto !important;
            padding-top: 6vh !important;
            padding-bottom: 2rem !important;
            padding-left: 1rem !important;
            padding-right: 1rem !important;
            position: relative;
            z-index: 1;
        }

        .dm-header { text-align: center; margin-bottom: 24px; }
        .dm-logo-box { display: flex; justify-content: center; align-items: center; margin-bottom: 10px; }
        .dm-logo-img { height: 62px !important; width: auto !important; max-width: 230px !important; object-fit: contain !important; }
        .dm-logo-fallback { font-size: 40px; font-weight: 800; letter-spacing: 2px; color: #ffffff; }
        .dm-system-title {
            font-size: 11.5px; font-weight: 600; letter-spacing: 2.2px;
            color: rgba(255, 255, 255, 0.75); text-transform: uppercase;
        }

        div[data-testid="stForm"] {
            background: rgba(34, 72, 136, 0.42) !important;
            border: 1px solid rgba(255, 255, 255, 0.16) !important;
            border-radius: 16px !important;
            padding: 30px 28px 22px !important;
            backdrop-filter: blur(14px);
            -webkit-backdrop-filter: blur(14px);
            box-shadow: 0 20px 45px rgba(0, 0, 0, 0.35) !important;
        }

        .dm-card-title { text-align: center; font-size: 18px; font-weight: 700; color: #ffffff; margin-bottom: 4px; }
        .dm-card-subtitle { text-align: center; font-size: 12.5px; color: rgba(255, 255, 255, 0.68); margin-bottom: 18px; }
        .dm-divider-text {
            display: flex; align-items: center; gap: 12px; margin-bottom: 14px;
            color: rgba(255, 255, 255, 0.58); font-size: 10.5px; font-weight: 600;
            letter-spacing: 1.6px; text-transform: uppercase;
        }
        .dm-divider-text::before, .dm-divider-text::after {
            content: ""; flex: 1; height: 1px; background: rgba(255, 255, 255, 0.14);
        }

        [data-testid="stForm"] [data-testid="stTextInputRootElement"],
        [data-testid="stForm"] [data-baseweb="input"] {
            background-color: rgba(255, 255, 255, 0.10) !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            border-radius: 9px !important;
            box-shadow: none !important;
            overflow: hidden !important;
        }
        [data-testid="stForm"] [data-testid="stTextInputRootElement"] > div,
        [data-testid="stForm"] [data-baseweb="base-input"],
        [data-testid="stForm"] [data-baseweb="input"] > div,
        [data-testid="stForm"] input {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }
        [data-testid="stForm"] input { font-size: 14px !important; padding: 11px 14px !important; caret-color: #ffffff !important; }
        [data-testid="stForm"] input::placeholder {
            color: rgba(255, 255, 255, 0.65) !important;
            -webkit-text-fill-color: rgba(255, 255, 255, 0.65) !important;
        }
        [data-testid="stForm"] [data-testid="stTextInputRootElement"]:focus-within {
            border-color: #38bdf8 !important;
            box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.25) !important;
        }

        [data-testid="stFormSubmitButton"] > button,
        [data-testid="stForm"] button[kind="formSubmit"],
        [data-testid="stForm"] button[kind="secondaryFormSubmit"] {
            width: 100% !important;
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            font-weight: 700 !important;
            font-size: 14.5px !important;
            border: none !important;
            border-radius: 9px !important;
            padding: 11px !important;
            margin-top: 6px !important;
            box-shadow: 0 4px 14px rgba(0, 110, 224, 0.35) !important;
        }

        [data-testid="stForm"] [data-testid="stAlert"] {
            background: rgba(239, 68, 68, 0.2) !important;
            color: #fecaca !important;
            border: 1px solid rgba(239, 68, 68, 0.45) !important;
            border-radius: 8px !important;
        }

        .dm-forgot-wrap { text-align: center; margin-top: 16px; margin-bottom: 18px; }
        .dm-forgot-wrap a { color: rgba(255, 255, 255, 0.78); font-size: 12.5px; text-decoration: none; }
        .dm-card-footer {
            border-top: 1px solid rgba(255, 255, 255, 0.12); padding-top: 14px;
            text-align: center; font-size: 12px; color: rgba(255, 255, 255, 0.68);
        }
        .dm-card-footer a { color: rgba(255, 255, 255, 0.88); text-decoration: none; font-weight: 500; }
    </style>
    """, unsafe_allow_html=True)


# =========================================================================
# LOGO BASE64 SIN FONDO NI SOMBRA
# =========================================================================
@st.cache_data
def obtener_logo_base64(ruta="logo.png"):
    try:
        img = Image.open(ruta).convert("RGBA")
        r0, g0, b0, a0 = img.getpixel((0, 0))
        if a0 > 200 and r0 > 190 and g0 > 190 and b0 > 190:
            gray = img.convert("L")
            alpha = gray.point(lambda p: 255 - p)
            logo_blanco = Image.new("RGBA", img.size, (255, 255, 255, 0))
            logo_blanco.putalpha(alpha)
            img_out = logo_blanco
        else:
            img_out = img

        bbox = img_out.getbbox()
        if bbox:
            img_out = img_out.crop(bbox)

        buffer = io.BytesIO()
        img_out.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception:
        try:
            with open(ruta, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        except Exception:
            return ""


# =========================================================================
# CONEXIÓN GOOGLE SHEETS + LECTURA / ESCRITURA
# =========================================================================
@st.cache_resource
def conectar_google():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"
        ]
    )
    gc = gspread.authorize(creds)
    return gc.open_by_key(SHEET_ID)


@st.cache_data(ttl=180)
def leer_tabla(_libro, nombre_hoja):
    try:
        return pd.DataFrame(_libro.worksheet(nombre_hoja).get_all_records())
    except Exception:
        return pd.DataFrame()


def obtener_o_crear_hoja(_libro, nombre_hoja, columnas_defecto=None):
    try:
        return _libro.worksheet(nombre_hoja)
    except Exception:
        ws = _libro.add_worksheet(title=nombre_hoja, rows=1000, cols=max(10, len(columnas_defecto or [])))
        cols = columnas_defecto or HOJAS_REQUERIDAS.get(nombre_hoja, [])
        if cols:
            ws.append_row(cols)
        return ws


def agregar_registro(_libro, nombre_hoja, registro_dict):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja)
    encabezados = ws.row_values(1)

    if not encabezados:
        encabezados = list(registro_dict.keys())
        ws.append_row(encabezados)

    fila = []
    for col in encabezados:
        val = registro_dict.get(col, "")
        fila.append("" if val is None else str(val))

    ws.append_row(fila)


def reemplazar_hoja(_libro, nombre_hoja, df_nuevo):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja)
    ws.clear()
    df_limpio = df_nuevo.fillna("").astype(str)
    datos = [df_limpio.columns.tolist()] + df_limpio.values.tolist()
    ws.update(datos, value_input_option="USER_ENTERED")


def verificar_password(pass_guardado, pass_ingresado):
    pass_guardado = str(pass_guardado).strip()
    pass_ingresado = str(pass_ingresado).strip()

    if not pass_guardado:
        return True

    if pass_guardado.startswith("sha256$"):
        hash_esperado = pass_guardado.replace("sha256$", "")
        hash_ingresado = hashlib.sha256(pass_ingresado.encode()).hexdigest()
        return hash_ingresado == hash_esperado

    return pass_ingresado == pass_guardado


# =========================================================================
# DATOS DEL TABLERO (LECTURA REAL + FALLBACK SIMULADO)
# =========================================================================
def generar_datos_dashboard(_libro, proyecto, es_portafolio):
    df_proy = leer_tabla(_libro, "Maestro_Proyectos")
    df_rs = leer_tabla(_libro, "RS_Campo")
    df_th = leer_tabla(_libro, "TH_Tareo")

    # --- 1. BURBUJAS (CPI vs SPI) ---
    if not df_proy.empty and "Nombre_Proyecto" in df_proy.columns:
        df_b = df_proy.copy()
        df_b["Proyecto"] = df_b["Nombre_Proyecto"].astype(str)
        for col in ["SPI", "CPI", "Presupuesto"]:
            df_b[col] = pd.to_numeric(df_b.get(col, 0), errors="coerce").fillna(1.0 if col != "Presupuesto" else 10000)

        if not es_portafolio:
            filtro = df_b["Proyecto"].str.strip().str.lower() == str(proyecto).strip().lower()
            if filtro.any():
                df_b = df_b[filtro]

        df_burbujas = df_b[["Proyecto", "SPI", "CPI", "Presupuesto"]].copy()
    else:
        df_burbujas = pd.DataFrame({
            "Proyecto": ["P01 Almare", "P02 Mar Azul", "P03 Lince", "P04 Parque Real"],
            "SPI": [0.93, 0.87, 0.98, 0.96],
            "CPI": [0.97, 0.99, 1.01, 0.94],
            "Presupuesto": [19000, 22300, 14100, 28500]
        }) if es_portafolio else pd.DataFrame({
            "Proyecto": [proyecto], "SPI": [0.94], "CPI": [0.97], "Presupuesto": [20000]
        })

    df_burbujas["Estado"] = df_burbujas.apply(
        lambda r: "Verde" if r["SPI"] >= 0.95 and r["CPI"] >= 0.98
        else ("Rojo" if r["SPI"] < 0.90 or r["CPI"] < 0.95 else "Ámbar"),
        axis=1
    )

    # --- 2. CURVA S ---
    if not df_proy.empty and "Avance_Plan" in df_proy.columns and "Avance_Real" in df_proy.columns:
        if not es_portafolio:
            f = df_proy[df_proy["Nombre_Proyecto"].astype(str).str.strip().str.lower() == str(proyecto).strip().lower()]
            fila = f.iloc[0] if not f.empty else df_proy.iloc[0]
        else:
            fila = df_proy.iloc[0]

        ap = float(pd.to_numeric(fila.get("Avance_Plan", 100), errors="coerce") or 100)
        ar = float(pd.to_numeric(fila.get("Avance_Real", 80), errors="coerce") or 80)
        fechas = pd.date_range(start="2026-01-01", periods=10, freq="ME").strftime("%Y-%m-%d").tolist()
        plan = [round(ap * (i + 1) / 10, 1) for i in range(10)]
        real = [round(ar * (i + 1) / 10, 1) if i < 7 else None for i in range(10)]
        df_curva = pd.DataFrame({"Fecha": fechas, "Planificado": plan, "Real": real})
    else:
        fechas = pd.date_range(start="2026-01-01", periods=10, freq="ME")
        df_curva = pd.DataFrame({
            "Fecha": fechas.strftime("%Y-%m-%d"),
            "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100],
            "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]
        })

    # --- 3. PARETO DESDE RS_CAMPO ---
    if not df_rs.empty and "Causa" in df_rs.columns:
        df_r = df_rs.copy()
        if not es_portafolio and "Proyecto" in df_r.columns:
            df_r = df_r[df_r["Proyecto"].astype(str).str.strip().str.lower() == str(proyecto).strip().lower()]
        df_r = df_r[(df_r["Causa"].astype(str).str.strip() != "") & (df_r["Causa"].astype(str).str.lower() != "nan")]
        if not df_r.empty:
            vc = df_r["Causa"].value_counts().reset_index()
            vc.columns = ["Causa", "Frecuencia"]
            df_pareto = vc.head(6)
        else:
            df_pareto = pd.DataFrame({"Causa": ["Sin incidencias"], "Frecuencia": [1]})
    else:
        df_pareto = pd.DataFrame({
            "Causa": ["Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima"],
            "Frecuencia": [12, 8, 5, 3, 1]
        })

    return df_burbujas, df_curva, df_pareto


# =========================================================================
# INICIO DE APP
# =========================================================================
try:
    libro = conectar_google()
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].dropna().astype(str).tolist() if not df_proyectos.empty and "Nombre_Proyecto" in df_proyectos.columns else []
    df_usuarios = leer_tabla(libro, "Usuarios_Roles")

    # =========================================================================
    # LOGIN
    # =========================================================================
    if "usuario" not in st.session_state:
        login_dm_css()
        logo_b64 = obtener_logo_base64("logo.png")
        logo_html = (
            f'<img src="data:image/png;base64,{logo_b64}" class="dm-logo-img" alt="Sembra">'
            if logo_b64 else '<div class="dm-logo-fallback">SEMBRA</div>'
        )

        st.markdown(f"""
            <div class="dm-header">
                <div class="dm-logo-box">{logo_html}</div>
                <div class="dm-system-title">{TITULO_SISTEMA}</div>
            </div>
        """, unsafe_allow_html=True)

        with st.form("dm_login_form", clear_on_submit=False):
            st.markdown('<div class="dm-card-title">Bienvenido</div>', unsafe_allow_html=True)
            st.markdown('<div class="dm-card-subtitle">Inicia sesión para acceder a tus aplicativos</div>', unsafe_allow_html=True)
            st.markdown('<div class="dm-divider-text">Acceso de la Comunidad</div>', unsafe_allow_html=True)

            email_input = st.text_input("Correo", placeholder=f"usuario{DOMINIO_CORREO}", label_visibility="collapsed")
            password_input = st.text_input("Contraseña", placeholder="Contraseña", type="password", label_visibility="collapsed")
            ingresar = st.form_submit_button("Ingresar", use_container_width=True)

            if ingresar:
                correo_limpio = email_input.strip().lower()
                pass_limpio = password_input.strip()

                if not correo_limpio or not pass_limpio:
                    st.error("Por favor, ingresa tu correo y contraseña.")
                elif not correo_limpio.endswith(DOMINIO_CORREO):
                    st.error(f"Usa tu correo corporativo {DOMINIO_CORREO}.")
                elif df_usuarios.empty:
                    st.error("Base de datos de usuarios vacía.")
                else:
                    col_email = next((c for c in df_usuarios.columns if str(c).strip().lower() == "email"), "Email")
                    user_data = df_usuarios[df_usuarios[col_email].astype(str).str.strip().str.lower() == correo_limpio]

                    if user_data.empty:
                        st.error("Correo no registrado.")
                    else:
                        fila = user_data.iloc[0]
                        col_pass = next(
                            (c for c in df_usuarios.columns if str(c).strip().lower() in ["contraseña", "contrasena", "password", "clave"]),
                            None
                        )
                        pass_ok = True
                        if col_pass is not None:
                            pass_ok = verificar_password(fila.get(col_pass, ""), pass_limpio)

                        if not pass_ok:
                            st.error("Contraseña incorrecta.")
                        else:
                            proy_raw = fila.get("Proyecto_Asignado", "")
                            col_nombre = next((c for c in df_usuarios.columns if str(c).strip().lower() == "nombre"), "Nombre")
                            col_rol = next((c for c in df_usuarios.columns if str(c).strip().lower() == "rol"), "Rol")

                            st.session_state.usuario = {
                                "email": correo_limpio,
                                "nombre": fila.get(col_nombre, correo_limpio),
                                "rol": fila.get(col_rol, "Campo"),
                                "proyecto_asignado": str(proy_raw).strip() if pd.notna(proy_raw) else ""
                            }
                            st.rerun()

            st.markdown(f"""
                <div class="dm-forgot-wrap">
                    <a href="mailto:{CORREO_SOPORTE}?subject=Recuperaci%C3%B3n%20de%20contrase%C3%B1a%20PMO">
                        ▸ ¿Olvidó su contraseña?
                    </a>
                </div>
                <div class="dm-card-footer">
                    ¿Problemas? <a href="mailto:{CORREO_SOPORTE}">{CORREO_SOPORTE}</a>
                </div>
            """, unsafe_allow_html=True)

        st.stop()

    # =========================================================================
    # PLATAFORMA AUTENTICADA
    # =========================================================================
    local_css()

    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    email_actual = st.session_state.usuario.get("email", "")
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]
    logo_b64 = obtener_logo_base64("logo.png")

    # ---------------- SIDEBAR ----------------
    if logo_b64:
        st.sidebar.markdown(
            f'<div class="sb-logo-wrap"><img src="data:image/png;base64,{logo_b64}" class="sb-logo" alt="Sembra"></div>',
            unsafe_allow_html=True
        )
    else:
        st.sidebar.markdown(
            '<div class="sb-logo-wrap"><span style="font-size:20px;font-weight:800;color:#fff;">SEMBRA</span></div>',
            unsafe_allow_html=True
        )

    pill_pmo = "active" if rol_actual in ["Gerencia", "PMO"] else ""
    pill_obra = "active" if rol_actual == "Campo" else ""
    pill_log = "active" if rol_actual == "Logística" else ""

    st.sidebar.markdown(f"""
        <div class="sb-section-label">Aplicativos</div>
        <div class="sb-pills">
            <div class="sb-pill {pill_pmo}">PMO</div>
            <div class="sb-pill {pill_obra}">OBRA</div>
            <div class="sb-pill {pill_log}">LOG</div>
        </div>
        <div class="sb-user-card">
            <div class="sb-user-name">👤 {nombre_actual}</div>
            <div class="sb-user-role">Rol: {rol_actual}</div>
        </div>
    """, unsafe_allow_html=True)

    if rol_actual in ["Gerencia", "PMO"]:
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
    else:
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        opciones_selector = [match[0]] if match else [proyecto_asignado or "⚠️ Sin Proyecto Asignado"]

    proyecto_global = st.sidebar.selectbox("Vista de Proyecto", opciones_selector)

    if st.sidebar.button("🔄 Actualizar Datos", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

    st.sidebar.markdown('<div class="sb-section-label">Navegación</div>', unsafe_allow_html=True)

    if st.sidebar.button(
        "🏠 Inicio / Tablero",
        use_container_width=True,
        type="primary" if st.session_state.pagina_actual == "Home" else "secondary"
    ):
        st.session_state.pagina_actual = "Home"
        st.rerun()

    def menu_boton(label, key, target_page):
        if st.sidebar.button(
            label,
            key=key,
            use_container_width=True,
            type="primary" if st.session_state.pagina_actual == target_page else "secondary"
        ):
            st.session_state.pagina_actual = target_page
            st.rerun()

    if rol_actual in ["Gerencia", "PMO"]:
        with st.sidebar.expander("ADMINISTRACION", expanded=True):
            menu_boton("Carga de Excel (ETL)", "btn_carga", "admin_carga")
    elif rol_actual == "Campo":
        with st.sidebar.expander("LLENADO DE CAMPO", expanded=True):
            menu_boton("Reporte Diario (RS)", "btn_rs_campo", "plan_rs")
            menu_boton("Tareo (TH)", "btn_th_campo", "plan_th")
    elif rol_actual == "Logística":
        with st.sidebar.expander("ALMACEN Y COMPRAS", expanded=True):
            menu_boton("Registro de Compras (CS)", "btn_cs_log", "log_cs")

    st.sidebar.markdown("<div style='margin-top: 10px;'></div>", unsafe_allow_html=True)
    if st.sidebar.button("Cerrar Sesión", use_container_width=True):
        del st.session_state.usuario
        st.session_state.pagina_actual = "Home"
        st.rerun()

    # ---------------- TOPBAR + CABECERA COMPACTA ----------------
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")
    iniciales = "".join([p[0].upper() for p in nombre_actual.split()[:2]]) if nombre_actual else "US"

    mapa_titulos = {
        "Home": ("Tablero Ejecutivo", "Control de cartera inmobiliaria y avance de obras"),
        "admin_carga": ("Carga de Excel (ETL)", "Importación y actualización de tablas maestras"),
        "plan_rs": ("Reporte Diario (RS)", "Registro de avance en campo y cálculo de PPC"),
        "plan_th": ("Tareo (TH)", "Control de horas hombre y productividad ISP"),
        "log_cs": ("Registro de Compras (CS)", "Gestión de requerimientos y costos de suministros")
    }
    titulo_vista, subtitulo_vista = mapa_titulos.get(pagina, ("Integra PMO", "Plataforma de ejecución de obras"))

    st.markdown(f"""
        <div class="app-topbar">
            <div class="app-topbar-left">
                <span class="app-module-pill">INTEGRA PMO</span>
                <span class="app-tab-active">EJECUCIÓN DE OBRAS</span>
                <span class="app-tab-muted">SEMBRA INMOBILIARIA</span>
            </div>
            <div class="app-topbar-right">
                <div class="app-project-chip">📁 {proyecto_global}</div>
                <div class="app-user-chip">
                    <div class="app-user-avatar">{iniciales}</div>
                    <div class="app-user-meta">
                        <strong>{nombre_actual}</strong>
                        <span>{rol_actual}</span>
                    </div>
                </div>
            </div>
        </div>
        <div class="page-strip">
            <div>
                <div class="page-breadcrumb">Integra PMO / <b>{titulo_vista}</b> / {proyecto_global}</div>
                <div class="page-title">{titulo_vista}</div>
            </div>
            <div class="page-subtitle">{subtitulo_vista}</div>
        </div>
    """, unsafe_allow_html=True)

    # =========================================================================
    # VISTA 1: HOME / TABLERO
    # =========================================================================
    if pagina == "Home":
        if "⚠️" in proyecto_global:
            st.error("⚠️ Tu usuario no tiene un proyecto válido asignado.")
        else:
            df_burbujas, df_curva, df_pareto = generar_datos_dashboard(libro, proyecto_global, es_portafolio)
            datos_dict = {
                "burbujas": df_burbujas.to_dict(orient="records"),
                "curva": df_curva.to_dict(orient="records"),
                "pareto": df_pareto.to_dict(orient="records"),
                "proyecto": proyecto_global
            }
            json_string = json.dumps(datos_dict)
            nombre_archivo_html = "Tablero_ejecutivo.html"

            try:
                with open(nombre_archivo_html, "r", encoding="utf-8") as f:
                    html_content = f.read()

                html_content = html_content.replace("max-width:1280px", "max-width:100%")
                html_content = html_content.replace("d3.json('datos_tablero_pmo.json')", f"Promise.resolve({json_string})")
                html_content = html_content.replace('d3.json("datos_tablero_pmo.json")', f"Promise.resolve({json_string})")
                html_content = html_content.replace("fetch('datos_tablero_pmo.json')", f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")
                html_content = html_content.replace('fetch("datos_tablero_pmo.json")', f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")

                # Sincronizar el selector interno del HTML con el proyecto elegido en el sidebar
                html_content = html_content.replace("P01 · Edificio Almare (simulación)", str(proyecto_global))
                html_content = html_content.replace("P01 - Edificio Almare (simulación)", str(proyecto_global))

                inyeccion = f"<script>window.datos_pmo = {json_string};</script>"
                html_content = html_content.replace("</head>", f"{inyeccion}</head>")

                components.html(html_content, height=1550, scrolling=True)
            except FileNotFoundError:
                st.error(f"No se encontró '{nombre_archivo_html}' en el repositorio.")
            except Exception as e:
                st.error(f"Error al cargar el Tablero: {e}")

    # =========================================================================
    # VISTA 2: REPORTE DIARIO / SEMANAL (RS) - CAMPO
    # =========================================================================
    elif pagina == "plan_rs":
        st.markdown("### 📋 Reporte Diario / Semanal de Campo (RS)")
        df_rs = leer_tabla(libro, "RS_Campo")

        # KPIs rápidos
        if not df_rs.empty and "Cumplio" in df_rs.columns:
            df_filtro = df_rs if es_portafolio else df_rs[df_rs["Proyecto"].astype(str).str.strip() == proyecto_global]
            total = len(df_filtro)
            si = df_filtro["Cumplio"].astype(str).str.strip().str.lower().isin(["si", "sí", "1", "true"]).sum()
            ppc = round((si / total) * 100, 1) if total > 0 else 0.0
        else:
            ppc = 0.0
            total = 0

        c1, c2, c3 = st.columns(3)
        c1.metric("PPC Acumulado", f"{ppc:.1f} %")
        c2.metric("Registros", total)
        c3.metric("Proyecto Activo", proyecto_global if not es_portafolio else "Portafolio Global")

        with st.form("form_rs"):
            st.markdown("**Nuevo registro de campo**")
            col1, col2, col3 = st.columns(3)
            f_fecha = col1.date_input("Fecha", value=date.today())
            f_proyecto = col2.text_input("Proyecto", value=proyecto_asignado or proyecto_global, disabled=es_portafolio)
            f_frente = col3.text_input("Frente / Zona")

            col4, col5, col6 = st.columns(3)
            f_partida = col4.text_input("Partida / Actividad")
            f_av_plan = col5.number_input("Avance Plan (%)", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
            f_av_real = col6.number_input("Avance Real (%)", min_value=0.0, max_value=100.0, value=0.0, step=0.5)

            col7, col8, col9 = st.columns(3)
            f_cumplio = col7.selectbox("¿Cumplió programación?", ["Sí", "No"])
            f_causa = col8.selectbox("Causa (si No cumplió)", ["Ninguna", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipo", "Otro"])
            f_resp = col9.text_input("Responsable / Capataz")

            f_coment = st.text_input("Comentario / Observación")
            guardar_rs = st.form_submit_button("Guardar Reporte RS")

            if guardar_rs:
                if not f_partida.strip():
                    st.warning("Ingresa la partida o actividad.")
                else:
                    agregar_registro(libro, "RS_Campo", {
                        "Fecha": str(f_fecha),
                        "Proyecto": f_proyecto or proyecto_global,
                        "Frente": f_frente,
                        "Partida": f_partida,
                        "Avance_Plan": f_av_plan,
                        "Avance_Real": f_av_real,
                        "Cumplio": f_cumplio,
                        "Causa": "" if f_causa == "Ninguna" else f_causa,
                        "Responsable": f_resp,
                        "Comentario": f_coment,
                        "Registrado_Por": email_actual or nombre_actual
                    })
                    st.cache_data.clear()
                    st.success("✅ Reporte RS guardado en Google Sheets.")
                    st.rerun()

        st.markdown("#### Historial reciente RS")
        if not df_rs.empty:
            st.dataframe(df_rs.tail(20), use_container_width=True)
        else:
            st.info("Aún no hay registros en la hoja RS_Campo.")

    # =========================================================================
    # VISTA 3: TAREO / HORAS HOMBRE (TH) - CAMPO
    # =========================================================================
    elif pagina == "plan_th":
        st.markdown("### ⏱️ Tareo de Horas Hombre (TH) e ISP")
        df_th = leer_tabla(libro, "TH_Tareo")

        if not df_th.empty and {"HH_Plan", "HH_Real"}.issubset(df_th.columns):
            hh_p = pd.to_numeric(df_th["HH_Plan"], errors="coerce").fillna(0).sum()
            hh_r = pd.to_numeric(df_th["HH_Real"], errors="coerce").fillna(0).sum()
            isp = round(hh_p / hh_r, 2) if hh_r > 0 else 0.0
        else:
            hh_p, hh_r, isp = 0.0, 0.0, 0.0

        c1, c2, c3 = st.columns(3)
        c1.metric("HH Programadas", f"{hh_p:,.1f}")
        c2.metric("HH Reales", f"{hh_r:,.1f}")
        c3.metric("ISP (HH Ganadas / Gastadas)", f"{isp:.2f}")

        with st.form("form_th"):
            st.markdown("**Registrar tareo**")
            col1, col2, col3 = st.columns(3)
            t_fecha = col1.date_input("Fecha", value=date.today())
            t_proyecto = col2.text_input("Proyecto", value=proyecto_asignado or proyecto_global)
            t_frente = col3.text_input("Frente / Cuadrilla")

            col4, col5, col6 = st.columns(3)
            t_cat = col4.selectbox("Categoría", ["Operario", "Oficial", "Peón", "Subcontrata", "Supervisión"])
            t_hhp = col5.number_input("HH Programadas", min_value=0.0, value=8.0, step=0.5)
            t_hhr = col6.number_input("HH Reales", min_value=0.0, value=8.0, step=0.5)

            col7, col8 = st.columns(2)
            t_costo = col7.number_input("Costo por HH (S/)", min_value=0.0, value=25.0, step=1.0)
            t_obs = col8.text_input("Observación")

            guardar_th = st.form_submit_button("Guardar Tareo TH")
            if guardar_th:
                agregar_registro(libro, "TH_Tareo", {
                    "Fecha": str(t_fecha),
                    "Proyecto": t_proyecto or proyecto_global,
                    "Frente": t_frente,
                    "Categoria": t_cat,
                    "HH_Plan": t_hhp,
                    "HH_Real": t_hhr,
                    "Costo_HH": t_costo,
                    "Comentario": t_obs,
                    "Registrado_Por": email_actual or nombre_actual
                })
                st.cache_data.clear()
                st.success("✅ Tareo TH guardado.")
                st.rerun()

        st.markdown("#### Historial reciente TH")
        if not df_th.empty:
            st.dataframe(df_th.tail(20), use_container_width=True)
        else:
            st.info("Aún no hay registros en la hoja TH_Tareo.")

    # =========================================================================
    # VISTA 4: REGISTRO DE COMPRAS (CS) - LOGÍSTICA
    # =========================================================================
    elif pagina == "log_cs":
        st.markdown("### 🛒 Registro de Compras y Suministros (CS)")
        df_cs = leer_tabla(libro, "CS_Compras")

        if not df_cs.empty and {"Monto_Presupuestado", "Monto_Real"}.issubset(df_cs.columns):
            mp = pd.to_numeric(df_cs["Monto_Presupuestado"], errors="coerce").fillna(0).sum()
            mr = pd.to_numeric(df_cs["Monto_Real"], errors="coerce").fillna(0).sum()
            desv = mp - mr
        else:
            mp, mr, desv = 0.0, 0.0, 0.0

        c1, c2, c3 = st.columns(3)
        c1.metric("Presupuestado (S/)", f"{mp:,.2f}")
        c2.metric("Real Comprado (S/)", f"{mr:,.2f}")
        c3.metric("Saldo / Ahorro (S/)", f"{desv:,.2f}")

        with st.form("form_cs"):
            st.markdown("**Registrar requerimiento / compra**")
            col1, col2, col3 = st.columns(3)
            c_fecha = col1.date_input("Fecha", value=date.today())
            c_proy = col2.text_input("Proyecto", value=proyecto_asignado or proyecto_global)
            c_cod = col3.text_input("Código Requerimiento (Ej. REQ-001)")

            col4, col5, col6 = st.columns(3)
            c_desc = col4.text_input("Descripción del material/servicio")
            c_cat = col5.selectbox("Categoría", ["Acero", "Concreto", "Agregados", "Acabados", "Instalaciones", "Servicios", "Otros"])
            c_prov = col6.text_input("Proveedor")

            col7, col8, col9 = st.columns(3)
            c_mp = col7.number_input("Monto Presupuestado (S/)", min_value=0.0, value=0.0, step=100.0)
            c_mr = col8.number_input("Monto Real (S/)", min_value=0.0, value=0.0, step=100.0)
            c_est = col9.selectbox("Estado", ["Cotizado", "Aprobado", "Comprado", "Recibido", "Observado"])

            guardar_cs = st.form_submit_button("Guardar Compra CS")
            if guardar_cs:
                if not c_desc.strip():
                    st.warning("Ingresa la descripción.")
                else:
                    agregar_registro(libro, "CS_Compras", {
                        "Fecha": str(c_fecha),
                        "Proyecto": c_proy or proyecto_global,
                        "Codigo_Req": c_cod,
                        "Descripcion": c_desc,
                        "Categoria": c_cat,
                        "Monto_Presupuestado": c_mp,
                        "Monto_Real": c_mr,
                        "Estado": c_est,
                        "Proveedor": c_prov,
                        "Registrado_Por": email_actual or nombre_actual
                    })
                    st.cache_data.clear()
                    st.success("✅ Registro CS guardado.")
                    st.rerun()

        st.markdown("#### Historial reciente CS")
        if not df_cs.empty:
            st.dataframe(df_cs.tail(20), use_container_width=True)
        else:
            st.info("Aún no hay registros en la hoja CS_Compras.")

    # =========================================================================
    # VISTA 5: ADMINISTRACIÓN / CARGA EXCEL (ETL)
    # =========================================================================
    elif pagina == "admin_carga":
        st.markdown("### 📥 Carga Masiva de Datos (ETL) a Google Sheets")

        with st.expander("📌 Estructura de columnas esperadas por hoja", expanded=False):
            for hoja, cols in HOJAS_REQUERIDAS.items():
                st.markdown(f"- **`{hoja}`**: `{', '.join(cols)}`")

        with st.form("form_etl"):
            hoja_destino = st.selectbox("Hoja destino", list(HOJAS_REQUERIDAS.keys()))
            modo = st.radio("Modo de carga", ["Añadir filas al final", "Reemplazar toda la hoja"], horizontal=True)
            archivo = st.file_uploader("Sube archivo CSV o Excel (.xlsx)", type=["csv", "xlsx", "xls"])
            procesar = st.form_submit_button("Procesar Carga ETL")

            if procesar:
                if archivo is None:
                    st.warning("Selecciona un archivo primero.")
                else:
                    try:
                        if archivo.name.lower().endswith(".csv"):
                            df_subido = pd.read_csv(archivo)
                        else:
                            df_subido = pd.read_excel(archivo)

                        if modo == "Reemplazar toda la hoja":
                            reemplazar_hoja(libro, hoja_destino, df_subido)
                            filas_proc = len(df_subido)
                        else:
                            ws = obtener_o_crear_hoja(libro, hoja_destino)
                            encabezados = ws.row_values(1)
                            if not encabezados:
                                encabezados = df_subido.columns.tolist()
                                ws.append_row(encabezados)
                            for _, row in df_subido.iterrows():
                                fila = [str(row.get(c, "")) if pd.notna(row.get(c, "")) else "" for c in encabezados]
                                ws.append_row(fila)
                            filas_proc = len(df_subido)

                        agregar_registro(libro, "ETL_Logs", {
                            "Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "Usuario": email_actual or nombre_actual,
                            "Hoja": hoja_destino,
                            "Modo": modo,
                            "Filas": filas_proc,
                            "Estado": "OK"
                        })
                        st.cache_data.clear()
                        st.success(f"✅ Carga completada: {filas_proc} filas en `{hoja_destino}`.")
                    except Exception as e:
                        st.error(f"Error procesando archivo: {e}")

        st.markdown("#### Bitácora reciente de cargas (ETL_Logs)")
        df_logs = leer_tabla(libro, "ETL_Logs")
        if not df_logs.empty:
            st.dataframe(df_logs.tail(15), use_container_width=True)
        else:
            st.info("Sin registros de carga todavía.")

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
