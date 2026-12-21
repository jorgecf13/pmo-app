import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, datetime, timedelta
import json
import base64
import io
import hashlib
import unicodedata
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
    "Insumos_Proyecto": ["Proyecto", "Fase", "Codigo", "Material", "Categoria", "Unidad", "Metrado", "Ppto_Unitario_Base", "Ppto_Base", "Meta_Unidad", "Meta_Total", "Stock_Minimo", "Registrado_Por", "Fecha_Carga"],
    "RS_Campo": ["Fecha", "Semana", "Proyecto", "Fase", "Frente", "Piso_Sector", "Partida", "Unidad", "Metrado_Plan", "Metrado_Real", "Avance_Plan", "Avance_Real", "Cumplio", "Causa", "Cuadrilla", "Responsable", "Comentario", "Registrado_Por"],
    "Restricciones_Produccion": ["Fecha_Registro", "Proyecto", "Fase", "Frente", "Partida", "Tipo_Restriccion", "Descripcion", "Responsable_Liberacion", "Fecha_Compromiso", "Estado", "Impacto_Dias", "Registrado_Por"],
    "TH_Tareo": ["Fecha", "Proyecto", "Fase", "Frente", "Categoria", "HH_Plan", "HH_Real", "Costo_HH", "Comentario", "Registrado_Por"],
    "CS_Compras": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Descripcion", "Categoria", "Cantidad", "Unidad", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por", "Comentario"],
    "Inventario_Stock": ["Codigo", "Material", "Categoria", "Fase", "Unidad", "Stock_Actual", "Stock_Minimo", "Costo_Unitario", "Ubicacion", "Ultima_Actualizacion", "Estado"],
    "CS_Movimientos": ["Fecha", "Proyecto", "Fase", "Codigo", "Material", "Tipo_Movimiento", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total", "Proyecto_Destino", "Documento_Ref", "Responsable", "Observacion"],
    "CS_Recepciones": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Material", "Cant_Pedida", "Cant_Recibida", "Conformidad", "Guia_Factura", "Responsable", "Observacion"],
    "ETL_Logs": ["Fecha_Hora", "Usuario", "Hoja", "Modo", "Filas", "Estado"]
}

HOJAS_CANDIDATAS_FASES = [
    "Maestro_Fases", "Fases_Proyecto", "Plan_Fases", "Fases", "Planificacion_Fases", "EDT_Fases", "Cronograma_Fases"
]


def normalizar_texto(txt):
    if txt is None:
        return ""
    s = str(txt).strip().lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return s.replace(" ", "_").replace("-", "_")


def normalizar_rol(rol):
    return normalizar_texto(rol)


def convertir_numero_seguro(valor, defecto=0.0):
    try:
        if valor is None or pd.isna(valor):
            return defecto
        txt = str(valor).replace(",", "").replace("S/", "").replace("%", "").strip()
        if txt == "":
            return defecto
        return float(txt)
    except Exception:
        return defecto


# =========================================================================
# ESTILOS CSS (PLATAFORMA + BOTÓN FLECHA PARA MOSTRAR MENÚ)
# =========================================================================
def local_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }

        /* Mantener header transparente y sin bloquear para no perder el botón nativo de sidebar */
        header[data-testid="stHeader"] {
            background: transparent !important;
            height: 0rem !important;
            pointer-events: none !important;
        }
        [data-testid="stToolbar"],
        [data-testid="stDecoration"],
        [data-testid="stStatusWidget"],
        #MainMenu,
        footer,
        [data-testid="manage-app-button"] {
            display: none !important;
        }

        /* FLECHA FLOTANTE PARA MOSTRAR LA BARRA LATERAL CUANDO ESTÁ COLAPSADA */
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            pointer-events: auto !important;
            position: fixed !important;
            top: 14px !important;
            left: 14px !important;
            z-index: 9999999 !important;
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            border: 1px solid rgba(255,255,255,0.40) !important;
            border-radius: 9px !important;
            padding: 6px 8px !important;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.45) !important;
            cursor: pointer !important;
        }
        [data-testid="stSidebarCollapsedControl"] button,
        [data-testid="collapsedControl"] button {
            background: transparent !important;
            color: #ffffff !important;
            border: none !important;
            padding: 0 !important;
            margin: 0 !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }
        [data-testid="stSidebarCollapsedControl"] svg,
        [data-testid="collapsedControl"] svg {
            fill: #ffffff !important;
            color: #ffffff !important;
            width: 20px !important;
            height: 20px !important;
        }

        [data-testid="stAppViewContainer"] {
            background: radial-gradient(circle at 50% 25%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important;
            color: #f8fafc !important;
        }
        [data-testid="stAppViewContainer"]::before {
            content: ""; position: fixed; inset: 0;
            background-image:
                linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px),
                linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px);
            background-size: 64px 64px;
            mask-image: radial-gradient(circle at center, black 35%, transparent 90%);
            pointer-events: none; z-index: 0;
        }
        .block-container {
            padding: 0.8rem 1.4rem 1.5rem 1.4rem !important;
            max-width: 100% !important; position: relative; z-index: 1;
        }
        iframe { width: 100% !important; border: none; border-radius: 12px; }

        [data-testid="stAppViewContainer"] .main h1,
        [data-testid="stAppViewContainer"] .main h2,
        [data-testid="stAppViewContainer"] .main h3,
        [data-testid="stAppViewContainer"] .main h4,
        [data-testid="stAppViewContainer"] .main p,
        [data-testid="stAppViewContainer"] .main span,
        [data-testid="stAppViewContainer"] .main label { color: #f1f5f9 !important; }

        /* SIDEBAR */
        [data-testid="stSidebar"] {
            background-color: #091326 !important;
            border-right: 1px solid rgba(255,255,255,0.10) !important;
            width: 265px !important;
        }
        [data-testid="stSidebar"] * { color: #e2e8f0 !important; }

        /* Flecha << dentro de la barra lateral cuando está abierta */
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"],
        [data-testid="stSidebar"] button[kind="header"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            color: #ffffff !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
        [data-testid="stSidebar"] button[kind="header"] svg {
            fill: #ffffff !important;
            color: #ffffff !important;
        }

        .sb-logo-wrap {
            display: flex; align-items: center; padding: 2px 4px 12px 4px;
            border-bottom: 1px solid rgba(255,255,255,0.10); margin-bottom: 10px;
        }
        .sb-logo { height: 38px !important; width: auto !important; max-width: 150px !important; object-fit: contain !important; }
        .sb-section-label {
            font-size: 10px !important; font-weight: 700 !important; letter-spacing: 1.3px !important;
            text-transform: uppercase !important; color: #94a3b8 !important; margin: 10px 0 4px 4px;
        }
        .sb-pills { display: flex; gap: 6px; margin: 4px 0 10px 0; }
        .sb-pill {
            flex: 1; text-align: center; font-size: 10.5px !important; font-weight: 700 !important;
            padding: 4px 6px; border-radius: 6px; background: rgba(255,255,255,0.06);
            color: #94a3b8 !important; border: 1px solid rgba(255,255,255,0.12);
        }
        .sb-pill.active { background: #0284c7 !important; color: #ffffff !important; border-color: #38bdf8 !important; }
        .sb-user-card {
            background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12);
            border-radius: 9px; padding: 8px 10px; margin-bottom: 8px;
        }
        .sb-user-name { font-size: 12.5px; font-weight: 700; color: #ffffff !important; }
        .sb-user-role { font-size: 10.5px; color: #94a3b8 !important; }

        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: rgba(255,255,255,0.07) !important;
            border: 1px solid rgba(255,255,255,0.16) !important;
            border-radius: 8px !important; color: #f8fafc !important;
            font-size: 12px !important; font-weight: 600 !important;
        }
        [data-testid="stSidebar"] label {
            font-size: 10.5px !important; font-weight: 600 !important; color: #94a3b8 !important;
            text-transform: uppercase; letter-spacing: 0.8px;
        }
        [data-testid="stSidebar"] .stButton > button {
            width: 100% !important; background-color: rgba(255,255,255,0.06) !important;
            color: #e2e8f0 !important; border: 1px solid rgba(255,255,255,0.12) !important;
            border-radius: 7px !important; padding: 6px 10px !important; font-size: 12px !important;
            font-weight: 500 !important; text-align: left !important; justify-content: flex-start !important;
            margin-bottom: 2px !important;
        }
        [data-testid="stSidebar"] .stButton > button:hover {
            background-color: rgba(56,189,248,0.18) !important; color: #ffffff !important; border-color: #38bdf8 !important;
        }
        [data-testid="stSidebar"] button[kind="primary"] {
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            color: #ffffff !important; border-color: #38bdf8 !important; font-weight: 700 !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] details {
            background-color: transparent !important; border: none !important; box-shadow: none !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important; color: #94a3b8 !important; border: none !important;
            font-size: 10.5px !important; font-weight: 700 !important; letter-spacing: 1.1px !important;
            text-transform: uppercase !important; padding: 4px 2px !important;
        }

        .app-topbar {
            background: rgba(8,19,38,0.92); color: #ffffff;
            border: 1px solid rgba(255,255,255,0.14); border-radius: 10px; padding: 10px 16px;
            display: flex; align-items: center; justify-content: space-between;
            margin-bottom: 8px; box-shadow: 0 6px 20px rgba(0,0,0,0.28);
        }
        .app-topbar-left { display: flex; align-items: center; gap: 12px; }
        .app-module-pill {
            background: #0b84f3; color: #ffffff; font-size: 10.5px; font-weight: 700;
            padding: 3px 9px; border-radius: 5px; text-transform: uppercase;
        }
        .app-tab-active {
            color: #ffffff; font-size: 12px; font-weight: 700;
            border-bottom: 2px solid #f59e0b; padding-bottom: 3px;
        }
        .app-topbar-right { display: flex; align-items: center; gap: 10px; }
        .app-project-chip {
            background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.16);
            color: #f8fafc; font-size: 11.5px; font-weight: 600; padding: 4px 10px; border-radius: 6px;
        }
        .app-user-chip {
            display: flex; align-items: center; gap: 8px; background: rgba(255,255,255,0.08);
            border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; padding: 4px 10px 4px 5px;
        }
        .app-user-avatar {
            width: 25px; height: 25px; border-radius: 50%; background: #0b84f3; color: #ffffff;
            font-size: 10.5px; font-weight: 800; display: flex; align-items: center; justify-content: center;
        }
        .app-user-meta { line-height: 1.1; }
        .app-user-meta strong { display: block; font-size: 11.5px; color: #ffffff; }
        .app-user-meta span { font-size: 9.5px; color: #cbd5e1; text-transform: uppercase; }

        .page-strip {
            background: rgba(34,72,136,0.42); border: 1px solid rgba(255,255,255,0.16);
            border-radius: 12px; padding: 12px 18px; margin-bottom: 14px;
            display: flex; align-items: center; justify-content: space-between;
            backdrop-filter: blur(10px);
        }
        .page-breadcrumb { font-size: 11px; color: #cbd5e1; }
        .page-breadcrumb b { color: #38bdf8; }
        .page-title { font-size: 19px; font-weight: 800; color: #ffffff; margin: 2px 0 0 0; }
        .page-subtitle { font-size: 12px; color: #e2e8f0; }

        [data-baseweb="tab-list"] {
            background-color: rgba(15,38,84,0.45) !important;
            border: 1px solid rgba(255,255,255,0.15) !important;
            border-radius: 10px !important; padding: 4px 8px !important;
            gap: 6px !important; margin-bottom: 14px !important;
        }
        [data-baseweb="tab"] { color: #cbd5e1 !important; font-weight: 600 !important; font-size: 13px !important; }
        [data-baseweb="tab"][aria-selected="true"] {
            color: #ffffff !important; font-weight: 700 !important;
            background-color: rgba(11,132,243,0.28) !important;
        }
        [data-baseweb="tab-highlight"] { background-color: #38bdf8 !important; }
        [data-baseweb="tab-border"] { background-color: transparent !important; }

        div[data-testid="stForm"] {
            background: rgba(15,38,84,0.55) !important; padding: 20px 22px !important;
            border-radius: 16px !important; border: 1px solid rgba(255,255,255,0.16) !important;
            backdrop-filter: blur(14px); box-shadow: 0 16px 36px rgba(0,0,0,0.28) !important;
        }
        div[data-testid="stTextInputRootElement"],
        div[data-testid="stNumberInputContainer"],
        div[data-baseweb="input"],
        div[data-baseweb="base-input"],
        div[data-baseweb="select"] > div,
        [data-testid="stDateInput"] > div > div {
            background-color: rgba(255,255,255,0.08) !important;
            border: 1px solid rgba(255,255,255,0.22) !important;
            border-radius: 9px !important; color: #ffffff !important; box-shadow: none !important;
        }
        [data-testid="stAppViewContainer"] input,
        [data-testid="stAppViewContainer"] textarea {
            background-color: transparent !important; color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important; font-size: 14px !important;
        }
        [data-testid="stAppViewContainer"] input::placeholder {
            color: rgba(255,255,255,0.55) !important; -webkit-text-fill-color: rgba(255,255,255,0.55) !important;
        }
        div[data-baseweb="select"] svg, [data-testid="stDateInput"] svg { fill: #e2e8f0 !important; }
        div[data-baseweb="popover"], div[data-baseweb="popover"] ul,
        div[data-baseweb="popover"] li, div[data-baseweb="menu"] {
            background-color: #0d2b61 !important; color: #ffffff !important;
        }
        div[data-baseweb="popover"] li:hover,
        div[data-baseweb="popover"] li[aria-selected="true"] {
            background-color: #17458f !important; color: #ffffff !important;
        }

        [data-testid="stFormSubmitButton"] > button,
        [data-testid="stForm"] button[kind="formSubmit"],
        [data-testid="stForm"] button[kind="secondaryFormSubmit"] {
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            color: #ffffff !important; -webkit-text-fill-color: #ffffff !important;
            font-weight: 700 !important; font-size: 13.5px !important;
            border: 1px solid rgba(56,189,248,0.45) !important; border-radius: 9px !important;
            padding: 9px 20px !important; margin-top: 6px !important;
            box-shadow: 0 4px 14px rgba(0,110,224,0.38) !important;
        }
        .stButton > button {
            background-color: rgba(255,255,255,0.10) !important; color: #ffffff !important;
            border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 8px !important;
            font-weight: 600 !important; font-size: 13px !important;
        }
        [data-testid="stDownloadButton"] > button {
            background: linear-gradient(180deg, #0f766e 0%, #115e59 100%) !important;
            color: #ffffff !important; border: 1px solid rgba(45,212,191,0.45) !important;
            border-radius: 9px !important; font-weight: 700 !important; font-size: 13px !important;
        }

        [data-testid="stMetric"] {
            background: rgba(15,38,84,0.52) !important;
            border: 1px solid rgba(255,255,255,0.15) !important;
            border-radius: 12px !important; padding: 12px 16px !important;
        }
        [data-testid="stMetricLabel"] p { color: #cbd5e1 !important; font-size: 12px !important; }
        [data-testid="stMetricValue"] { color: #ffffff !important; font-weight: 800 !important; }
        [data-testid="stDataFrame"] {
            border-radius: 10px !important; border: 1px solid rgba(255,255,255,0.15) !important;
            background: rgba(9,25,58,0.75) !important;
        }
        [data-testid="stAlert"] {
            border-radius: 10px !important; border: 1px solid rgba(255,255,255,0.18) !important;
            background: rgba(15,38,84,0.65) !important;
        }

        .alm-kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }
        .alm-kpi {
            background: rgba(15,38,84,0.55); border: 1px solid rgba(255,255,255,0.16);
            border-radius: 12px; padding: 14px 16px; backdrop-filter: blur(10px);
        }
        .alm-kpi-label { font-size: 10.5px; font-weight: 700; color: #cbd5e1; text-transform: uppercase; }
        .alm-kpi-val { font-size: 22px; font-weight: 800; color: #ffffff; margin-top: 3px; }
        .alm-kpi-sub { font-size: 11.5px; color: #94a3b8; margin-top: 2px; }
    </style>
    """, unsafe_allow_html=True)


def login_dm_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="stSidebarCollapseButton"] { display: none !important; }

        [data-testid="stAppViewContainer"] {
            background: radial-gradient(circle at 50% 35%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important;
            font-family: 'Inter', sans-serif !important;
        }
        [data-testid="stAppViewContainer"]::before {
            content: ""; position: fixed; inset: 0;
            background-image:
                linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px),
                linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
            background-size: 64px 64px;
            mask-image: radial-gradient(circle at center, black 30%, transparent 85%);
            pointer-events: none; z-index: 0;
        }
        .block-container {
            max-width: 430px !important; margin: 0 auto !important;
            padding-top: 6vh !important; padding-bottom: 2rem !important; position: relative; z-index: 1;
        }
        .dm-header { text-align: center; margin-bottom: 24px; }
        .dm-logo-box { display: flex; justify-content: center; align-items: center; margin-bottom: 10px; }
        .dm-logo-img { height: 62px !important; width: auto !important; max-width: 230px !important; object-fit: contain !important; }
        .dm-logo-fallback { font-size: 40px; font-weight: 800; letter-spacing: 2px; color: #ffffff; }
        .dm-system-title { font-size: 11.5px; font-weight: 600; letter-spacing: 2.2px; color: rgba(255,255,255,0.75); text-transform: uppercase; }

        div[data-testid="stForm"] {
            background: rgba(34,72,136,0.42) !important;
            border: 1px solid rgba(255,255,255,0.16) !important;
            border-radius: 16px !important; padding: 30px 28px 22px !important;
            backdrop-filter: blur(14px); box-shadow: 0 20px 45px rgba(0,0,0,0.35) !important;
        }
        .dm-card-title { text-align: center; font-size: 18px; font-weight: 700; color: #ffffff; margin-bottom: 4px; }
        .dm-card-subtitle { text-align: center; font-size: 12.5px; color: rgba(255,255,255,0.68); margin-bottom: 18px; }
        .dm-divider-text {
            display: flex; align-items: center; gap: 12px; margin-bottom: 14px;
            color: rgba(255,255,255,0.58); font-size: 10.5px; font-weight: 600; letter-spacing: 1.6px; text-transform: uppercase;
        }
        .dm-divider-text::before, .dm-divider-text::after { content: ""; flex: 1; height: 1px; background: rgba(255,255,255,0.14); }
        [data-testid="stForm"] [data-testid="stTextInputRootElement"],
        [data-testid="stForm"] [data-baseweb="input"] {
            background-color: rgba(255,255,255,0.10) !important;
            border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 9px !important;
        }
        [data-testid="stForm"] input {
            background: transparent !important; border: none !important;
            color: #ffffff !important; -webkit-text-fill-color: #ffffff !important;
            padding: 11px 14px !important;
        }
        [data-testid="stForm"] input::placeholder {
            color: rgba(255,255,255,0.65) !important; -webkit-text-fill-color: rgba(255,255,255,0.65) !important;
        }
        [data-testid="stFormSubmitButton"] > button,
        [data-testid="stForm"] button[kind="formSubmit"] {
            width: 100% !important;
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            color: #ffffff !important; font-weight: 700 !important; font-size: 14.5px !important;
            border: none !important; border-radius: 9px !important; padding: 11px !important;
        }
        .dm-forgot-wrap { text-align: center; margin-top: 16px; margin-bottom: 18px; }
        .dm-forgot-wrap a { color: rgba(255,255,255,0.78); font-size: 12.5px; text-decoration: none; }
        .dm-card-footer {
            border-top: 1px solid rgba(255,255,255,0.12); padding-top: 14px;
            text-align: center; font-size: 12px; color: rgba(255,255,255,0.68);
        }
        .dm-card-footer a { color: rgba(255,255,255,0.88); text-decoration: none; font-weight: 500; }
    </style>
    """, unsafe_allow_html=True)


# =========================================================================
# LOGO BASE64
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
# CONEXIÓN GOOGLE SHEETS + HELPERS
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


def asegurar_columnas_hoja(_libro, nombre_hoja, columnas_requeridas):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja, columnas_requeridas)
    encabezados_actuales = ws.row_values(1)
    if not encabezados_actuales:
        ws.append_row(columnas_requeridas)
        return ws, columnas_requeridas
    faltantes = [c for c in columnas_requeridas if c not in encabezados_actuales]
    if faltantes:
        nuevos = encabezados_actuales + faltantes
        ws.update("A1", [nuevos])
        return ws, nuevos
    return ws, encabezados_actuales


def agregar_registro(_libro, nombre_hoja, registro_dict):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja)
    encabezados = ws.row_values(1)
    if not encabezados:
        encabezados = list(registro_dict.keys())
        ws.append_row(encabezados)
    fila = ["" if registro_dict.get(col) is None else str(registro_dict.get(col, "")) for col in encabezados]
    ws.append_row(fila)


def reemplazar_hoja(_libro, nombre_hoja, df_nuevo):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja)
    ws.clear()
    df_limpio = df_nuevo.fillna("").astype(str)
    datos = [df_limpio.columns.tolist()] + df_limpio.values.tolist()
    ws.update(datos, value_input_option="USER_ENTERED")


def verificar_password(pass_guardado, pass_ingresado):
    if pass_guardado is None or pd.isna(pass_guardado):
        return True
    pass_guardado = str(pass_guardado).strip()
    pass_ingresado = str(pass_ingresado).strip()
    if pass_guardado == "" or pass_guardado.lower() == "nan":
        return True
    if pass_guardado.startswith("sha256$"):
        return hashlib.sha256(pass_ingresado.encode()).hexdigest() == pass_guardado.replace("sha256$", "")
    return pass_ingresado == pass_guardado


# =========================================================================
# PLAN DE FASES EXISTENTE
# =========================================================================
def _buscar_columna(columnas, candidatos):
    mapa = {normalizar_texto(c): c for c in columnas}
    for cand in candidatos:
        nc = normalizar_texto(cand)
        if nc in mapa:
            return mapa[nc]
    for c in columnas:
        nc = normalizar_texto(c)
        for cand in candidatos:
            if normalizar_texto(cand) in nc:
                return c
    return None


def detectar_hoja_fases(_libro):
    nombres_hojas = [ws.title for ws in _libro.worksheets()]
    for cand in HOJAS_CANDIDATAS_FASES:
        for h in nombres_hojas:
            if normalizar_texto(h) == normalizar_texto(cand):
                return h
    for h in nombres_hojas:
        if h in ["Insumos_Proyecto", "Usuarios_Roles", "ETL_Logs", "RS_Campo", "Restricciones_Produccion"]:
            continue
        df_tmp = leer_tabla(_libro, h)
        if df_tmp.empty:
            continue
        col_proy = _buscar_columna(df_tmp.columns, ["Proyecto", "Nombre_Proyecto", "Obra", "Proyecto_Obra"])
        col_fase = _buscar_columna(df_tmp.columns, ["Fase", "Etapa", "Nombre_Fase", "Partida_Grupo"])
        if col_proy and col_fase:
            return h
    return None


@st.cache_data(ttl=180)
def obtener_plan_fases(_libro):
    hoja_detectada = detectar_hoja_fases(_libro)
    if not hoja_detectada:
        return pd.DataFrame(), None
    df_raw = leer_tabla(_libro, hoja_detectada)
    if df_raw.empty:
        return pd.DataFrame(), hoja_detectada

    col_proy = _buscar_columna(df_raw.columns, ["Proyecto", "Nombre_Proyecto", "Obra", "Proyecto_Obra"])
    col_fase = _buscar_columna(df_raw.columns, ["Fase", "Etapa", "Nombre_Fase", "Partida_Grupo"])
    col_orden = _buscar_columna(df_raw.columns, ["Orden", "Item", "Nro", "Secuencia"])
    col_peso = _buscar_columna(df_raw.columns, ["Peso_Pct", "Peso", "Participacion", "%_Peso"])
    col_presup = _buscar_columna(df_raw.columns, ["Presupuesto_Fase", "Presupuesto", "Ppto_Base", "Costo_Plan", "Monto_Presupuestado", "Costo_Presupuestado"])
    col_ingreso = _buscar_columna(df_raw.columns, ["Ingreso_Fase", "Ingreso", "Venta", "Valor_Venta", "Ingreso_Plan", "Precio_Venta"])
    col_costo_real = _buscar_columna(df_raw.columns, ["Costo_Real", "Costo_Incurrido", "Costo_Ejecutado", "Monto_Real", "Costo_Actual"])
    col_av_plan = _buscar_columna(df_raw.columns, ["Avance_Plan", "Avance_Programado"])
    col_av_real = _buscar_columna(df_raw.columns, ["Avance_Real", "Avance_Ejecutado"])
    col_resp = _buscar_columna(df_raw.columns, ["Responsable", "Ingeniero", "Residente"])
    col_estado = _buscar_columna(df_raw.columns, ["Estado", "Situacion"])

    if not col_proy or not col_fase:
        return pd.DataFrame(), hoja_detectada

    df_norm = pd.DataFrame()
    df_norm["Proyecto"] = df_raw[col_proy].astype(str).str.strip()
    df_norm["Fase"] = df_raw[col_fase].astype(str).str.strip()
    df_norm["Orden"] = pd.to_numeric(df_raw[col_orden], errors="coerce").fillna(999).astype(int) if col_orden else range(1, len(df_raw) + 1)
    df_norm["Peso_Pct"] = pd.to_numeric(df_raw[col_peso], errors="coerce").fillna(0.0) if col_peso else 0.0
    df_norm["Presupuesto_Fase"] = pd.to_numeric(df_raw[col_presup], errors="coerce").fillna(0.0) if col_presup else 0.0
    df_norm["Ingreso_Fase"] = pd.to_numeric(df_raw[col_ingreso], errors="coerce").fillna(0.0) if col_ingreso else 0.0
    df_norm["Costo_Plan_Fase"] = pd.to_numeric(df_raw[col_costo_real], errors="coerce").fillna(0.0) if col_costo_real else 0.0
    df_norm["Avance_Plan"] = pd.to_numeric(df_raw[col_av_plan], errors="coerce").fillna(0.0) if col_av_plan else 0.0
    df_norm["Avance_Real"] = pd.to_numeric(df_raw[col_av_real], errors="coerce").fillna(0.0) if col_av_real else 0.0
    df_norm["Responsable"] = df_raw[col_resp].astype(str) if col_resp else ""
    df_norm["Estado"] = df_raw[col_estado].astype(str) if col_estado else "Activa"
    df_norm = df_norm[df_norm["Proyecto"] != ""].sort_values(["Proyecto", "Orden"]).reset_index(drop=True)
    return df_norm, hoja_detectada


def obtener_fases_proyecto(_libro, proyecto):
    df_plan, _hoja = obtener_plan_fases(_libro)
    if df_plan.empty:
        return pd.DataFrame()
    p_low = str(proyecto or "").strip().lower()
    df_p = df_plan[df_plan["Proyecto"].astype(str).str.strip().str.lower() == p_low].copy()
    if df_p.empty:
        df_p = df_plan[df_plan["Proyecto"].astype(str).str.lower().str.contains(p_low[:18], regex=False)].copy()
    return df_p.reset_index(drop=True)


def actualizar_stock_kardex(libro, codigo_material, tipo_movimiento, cantidad):
    try:
        ws = obtener_o_crear_hoja(libro, "Inventario_Stock")
        registros = ws.get_all_records()
        if not registros:
            return False
        encabezados = ws.row_values(1)
        col_stock = encabezados.index("Stock_Actual") + 1
        col_est = encabezados.index("Estado") + 1 if "Estado" in encabezados else None
        col_fecha = encabezados.index("Ultima_Actualizacion") + 1 if "Ultima_Actualizacion" in encabezados else None

        cod_buscado = str(codigo_material).strip().lower()
        for idx, reg in enumerate(registros, start=2):
            if str(reg.get("Codigo", "")).strip().lower() == cod_buscado:
                stock_actual = convertir_numero_seguro(reg.get("Stock_Actual", 0), 0.0)
                stock_min = convertir_numero_seguro(reg.get("Stock_Minimo", 0), 0.0)
                tipo_low = str(tipo_movimiento).strip().lower()
                if "entrada" in tipo_low or "devol" in tipo_low:
                    nuevo_stock = stock_actual + cantidad
                elif "salida" in tipo_low:
                    nuevo_stock = max(0.0, stock_actual - cantidad)
                else:
                    nuevo_stock = cantidad
                estado = "Agotado" if nuevo_stock <= 0 else ("Stock Bajo" if nuevo_stock <= stock_min else "OK")
                ws.update_cell(idx, col_stock, nuevo_stock)
                if col_est:
                    ws.update_cell(idx, col_est, estado)
                if col_fecha:
                    ws.update_cell(idx, col_fecha, datetime.now().strftime("%Y-%m-%d %H:%M"))
                return True
        return False
    except Exception:
        return False


# =========================================================================
# CÁLCULO DE RO (LOGÍSTICA + PLAN DE FASES + INSUMOS)
# =========================================================================
def calcular_ro_fases(libro, proyecto):
    df_fases = obtener_fases_proyecto(libro, proyecto)
    if df_fases.empty:
        return pd.DataFrame()

    df_cs = leer_tabla(libro, "CS_Compras")
    df_mov = leer_tabla(libro, "CS_Movimientos")
    df_ins = leer_tabla(libro, "Insumos_Proyecto")

    proyecto_low = str(proyecto).strip().lower()

    if not df_cs.empty and "Proyecto" in df_cs.columns and "Fase" in df_cs.columns:
        df_cs_p = df_cs[df_cs["Proyecto"].astype(str).str.strip().str.lower() == proyecto_low].copy()
        df_cs_p["Monto_Real_Num"] = pd.to_numeric(df_cs_p.get("Monto_Real", 0), errors="coerce").fillna(0.0)
        compras_por_fase = df_cs_p.groupby("Fase")["Monto_Real_Num"].sum().to_dict()
    else:
        compras_por_fase = {}

    if not df_mov.empty and "Proyecto" in df_mov.columns and "Fase" in df_mov.columns:
        df_mov_p = df_mov[df_mov["Proyecto"].astype(str).str.strip().str.lower() == proyecto_low].copy()
        df_mov_p = df_mov_p[df_mov_p["Tipo_Movimiento"].astype(str).str.strip().str.lower().str.contains("salida")]
        df_mov_p["Costo_Total_Num"] = pd.to_numeric(df_mov_p.get("Costo_Total", 0), errors="coerce").fillna(0.0)
        salidas_por_fase = df_mov_p.groupby("Fase")["Costo_Total_Num"].sum().to_dict()
    else:
        salidas_por_fase = {}

    ppto_insumos_fase, meta_insumos_fase = {}, {}
    if not df_ins.empty and "Proyecto" in df_ins.columns and "Fase" in df_ins.columns:
        df_ins_p = df_ins[df_ins["Proyecto"].astype(str).str.strip().str.lower() == proyecto_low].copy()
        if not df_ins_p.empty:
            df_ins_p["Ppto_Base_Num"] = pd.to_numeric(df_ins_p.get("Ppto_Base", 0), errors="coerce").fillna(0.0)
            df_ins_p["Meta_Total_Num"] = pd.to_numeric(df_ins_p.get("Meta_Total", 0), errors="coerce").fillna(0.0)
            ppto_insumos_fase = df_ins_p.groupby("Fase")["Ppto_Base_Num"].sum().to_dict()
            meta_insumos_fase = df_ins_p.groupby("Fase")["Meta_Total_Num"].sum().to_dict()

    df_out = df_fases.copy()
    df_out["Ppto_Insumos_Fase"] = df_out["Fase"].astype(str).map(ppto_insumos_fase).fillna(0.0)
    df_out["Meta_Insumos_Fase"] = df_out["Fase"].astype(str).map(meta_insumos_fase).fillna(0.0)
    df_out["Presupuesto_Fase"] = df_out.apply(
        lambda r: r["Presupuesto_Fase"] if r["Presupuesto_Fase"] > 0 else r["Ppto_Insumos_Fase"], axis=1
    )
    df_out["Costo_Logistica"] = df_out["Fase"].astype(str).map(compras_por_fase).fillna(0.0) + df_out["Fase"].astype(str).map(salidas_por_fase).fillna(0.0)
    df_out["Costo_Incurrido"] = df_out.apply(
        lambda r: r["Costo_Plan_Fase"] if r["Costo_Plan_Fase"] > 0 else r["Costo_Logistica"], axis=1
    )
    df_out["Ingreso_Base"] = df_out.apply(
        lambda r: r["Ingreso_Fase"] if r["Ingreso_Fase"] > 0 else round(r["Presupuesto_Fase"] / 0.82, 2), axis=1
    )
    df_out["RO_S/"] = df_out["Ingreso_Base"] - df_out["Costo_Incurrido"]
    df_out["RO_Pct"] = df_out.apply(
        lambda r: round((r["RO_S/"] / r["Ingreso_Base"]) * 100, 1) if r["Ingreso_Base"] > 0 else 0.0, axis=1
    )
    df_out["Desviacion_S/"] = df_out["Presupuesto_Fase"] - df_out["Costo_Incurrido"]
    df_out["Desviacion_Pct"] = df_out.apply(
        lambda r: round((r["Costo_Incurrido"] / r["Presupuesto_Fase"] - 1.0) * 100, 1) if r["Presupuesto_Fase"] > 0 else 0.0, axis=1
    )
    df_out["Semaforo_RO"] = df_out.apply(
        lambda r: "Rojo" if (r["Desviacion_Pct"] > 5.0 or r["RO_Pct"] < 0)
        else ("Ámbar" if r["Desviacion_Pct"] > 0.0 or r["RO_Pct"] < 15.0 else "Verde"), axis=1
    )
    return df_out


# =========================================================================
# CONSOLIDADO DE PRODUCCIÓN / CAMPO
# =========================================================================
def consolidar_avance_produccion(libro, proyecto, fase_filtro="Todas"):
    df_rs = leer_tabla(libro, "RS_Campo")
    if df_rs.empty or "Proyecto" not in df_rs.columns:
        return pd.DataFrame(), pd.DataFrame()

    p_low = str(proyecto or "").strip().lower()
    df_r = df_rs[df_rs["Proyecto"].astype(str).str.strip().str.lower() == p_low].copy()
    if fase_filtro and fase_filtro != "Todas" and "Fase" in df_r.columns:
        df_r = df_r[df_r["Fase"].astype(str).str.strip() == fase_filtro]
    if df_r.empty:
        return pd.DataFrame(), pd.DataFrame()

    for col in ["Avance_Plan", "Avance_Real", "Metrado_Plan", "Metrado_Real", "Cuadrilla"]:
        if col in df_r.columns:
            df_r[col] = pd.to_numeric(df_r[col], errors="coerce").fillna(0.0)
        else:
            df_r[col] = 0.0

    df_r["Cumplio_Bool"] = df_r.get("Cumplio", pd.Series(dtype=str)).astype(str).str.strip().str.lower().isin(["si", "sí", "1", "true"])

    if "Fase" in df_r.columns:
        ag_fase = df_r.groupby("Fase").agg(
            Registros=("Partida" if "Partida" in df_r.columns else "Fase", "count"),
            Partidas_Cumplidas=("Cumplio_Bool", "sum"),
            Avance_Plan_Prom=("Avance_Plan", "mean"),
            Avance_Real_Prom=("Avance_Real", "mean"),
            Metrado_Plan_Sum=("Metrado_Plan", "sum"),
            Metrado_Real_Sum=("Metrado_Real", "sum"),
        ).reset_index()
        ag_fase["PPC_Pct"] = ag_fase.apply(lambda r: round((r["Partidas_Cumplidas"] / r["Registros"]) * 100, 1) if r["Registros"] > 0 else 0.0, axis=1)
        ag_fase["Brecha_Avance_Pt"] = (ag_fase["Avance_Real_Prom"] - ag_fase["Avance_Plan_Prom"]).round(1)
        ag_fase["Semaforo"] = ag_fase["Brecha_Avance_Pt"].apply(lambda x: "Rojo" if x < -5 else ("Ámbar" if x < 0 else "Verde"))
    else:
        ag_fase = pd.DataFrame()

    if "Partida" in df_r.columns:
        ag_part = df_r.groupby("Partida").agg(
            Registros=("Cumplio_Bool", "count"),
            Cumplidas=("Cumplio_Bool", "sum"),
            Avance_Plan_Prom=("Avance_Plan", "mean"),
            Avance_Real_Prom=("Avance_Real", "mean"),
            Metrado_Plan_Sum=("Metrado_Plan", "sum"),
            Metrado_Real_Sum=("Metrado_Real", "sum"),
        ).reset_index()
        ag_part["PPC_Pct"] = ag_part.apply(lambda r: round((r["Cumplidas"] / r["Registros"]) * 100, 1) if r["Registros"] > 0 else 0.0, axis=1)
        ag_part["Brecha_Avance_Pt"] = (ag_part["Avance_Real_Prom"] - ag_part["Avance_Plan_Prom"]).round(1)
        ag_part["Brecha_Metrado"] = (ag_part["Metrado_Real_Sum"] - ag_part["Metrado_Plan_Sum"]).round(2)
        ag_part = ag_part.sort_values("Avance_Real_Prom", ascending=False).reset_index(drop=True)
    else:
        ag_part = pd.DataFrame()

    return ag_fase, ag_part


# =========================================================================
# DASHBOARD PMO + SVG BARRAS
# =========================================================================
def generar_datos_dashboard(_libro, proyecto, es_portafolio):
    df_proy = leer_tabla(_libro, "Maestro_Proyectos")
    df_rs = leer_tabla(_libro, "RS_Campo")

    if not df_proy.empty and "Nombre_Proyecto" in df_proy.columns:
        df_b = df_proy.copy()
        df_b["Proyecto"] = df_b["Nombre_Proyecto"].astype(str)
        for col in ["SPI", "CPI", "Presupuesto"]:
            defecto = 10000.0 if col == "Presupuesto" else 1.0
            df_b[col] = pd.to_numeric(df_b[col], errors="coerce").fillna(defecto) if col in df_b.columns else defecto
        if not es_portafolio:
            filtro = df_b["Proyecto"].str.strip().str.lower() == str(proyecto).strip().lower()
            if filtro.any():
                df_b = df_b[filtro]
        df_burbujas = df_b[["Proyecto", "SPI", "CPI", "Presupuesto"]].copy()
    else:
        df_burbujas = pd.DataFrame({
            "Proyecto": ["P01 Almare", "P02 Mar Azul", "P03 Lince", "P04 Parque Real"],
            "SPI": [0.93, 0.87, 0.98, 0.96], "CPI": [0.97, 0.99, 1.01, 0.94], "Presupuesto": [19000, 22300, 14100, 28500]
        }) if es_portafolio else pd.DataFrame({"Proyecto": [proyecto], "SPI": [0.94], "CPI": [0.97], "Presupuesto": [20000]})

    df_burbujas["Estado"] = df_burbujas.apply(
        lambda r: "Verde" if r["SPI"] >= 0.95 and r["CPI"] >= 0.98
        else ("Rojo" if r["SPI"] < 0.90 or r["CPI"] < 0.95 else "Ámbar"), axis=1
    )

    fechas = pd.date_range(start="2026-01-01", periods=10, freq="ME")
    df_curva = pd.DataFrame({
        "Fecha": fechas.strftime("%Y-%m-%d"),
        "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100],
        "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]
    })

    df_pareto = pd.DataFrame({
        "Causa": ["Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima"],
        "Frecuencia": [12, 8, 5, 3, 1]
    })
    if not df_rs.empty and "Causa" in df_rs.columns:
        df_r = df_rs[df_rs["Causa"].astype(str).str.strip() != ""]
        if not df_r.empty:
            vc = df_r["Causa"].value_counts().reset_index()
            vc.columns = ["Causa", "Frecuencia"]
            df_pareto = vc.head(6)

    return df_burbujas, df_curva, df_pareto


def render_barras_svg(titulo, datos_pares, color="#38bdf8"):
    max_val = max([v for _, v in datos_pares], default=1) or 1
    filas_html = ""
    for etiqueta, valor in datos_pares:
        pct = int((max(valor, 0) / max_val) * 100) if max_val > 0 else 0
        filas_html += f"""
        <div style="margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;font-size:12.5px;color:#e2e8f0;font-weight:600;margin-bottom:4px;">
                <span>{etiqueta}</span>
                <span style="color:#ffffff;font-weight:700;">{valor:,.2f}</span>
            </div>
            <div style="background:rgba(255,255,255,0.12);height:10px;border-radius:99px;overflow:hidden;">
                <div style="width:{pct}%;background:{color};height:10px;border-radius:99px;"></div>
            </div>
        </div>
        """
    st.markdown(f"""
        <div style="background:rgba(15,38,84,0.55);border:1px solid rgba(255,255,255,0.16);border-radius:14px;padding:18px;backdrop-filter:blur(12px);margin-bottom:12px;">
            <div style="font-size:13.5px;font-weight:800;color:#ffffff;margin-bottom:14px;">{titulo}</div>
            {filas_html if filas_html else '<div style="font-size:12.5px;color:#cbd5e1;">Sin datos para graficar.</div>'}
        </div>
    """, unsafe_allow_html=True)


# =========================================================================
# PROCESADORES DE ARCHIVOS: INSUMOS Y FASES
# =========================================================================
def detectar_columnas_insumos(df):
    return {
        "fase": _buscar_columna(df.columns, ["Fase", "Etapa", "Frente", "Zona"]),
        "codigo": _buscar_columna(df.columns, ["Codigo", "Codigo_Insumo", "SKU", "Item", "Cod"]),
        "material": _buscar_columna(df.columns, ["Material", "Descripcion", "Insumo", "Recurso", "Descripcion_Material"]),
        "categoria": _buscar_columna(df.columns, ["Categoria", "Rubro", "Familia", "Tipo"]),
        "unidad": _buscar_columna(df.columns, ["Unidad", "Und", "UM", "Uom"]),
        "metrado": _buscar_columna(df.columns, ["Metrado", "Cantidad", "Metrado_Plan", "Cantidad_Plan", "Metrado_Base"]),
        "ppto_unit": _buscar_columna(df.columns, ["Ppto_Unitario_Base", "Precio_Unitario", "Ppto_Unitario", "Costo_Unitario_Base", "PU_Base", "Precio_Base"]),
        "ppto_base": _buscar_columna(df.columns, ["Ppto_Base", "Presupuesto_Base", "Monto_Base", "Ppto_Total", "Presupuesto", "Costo_Base"]),
        "meta_unit": _buscar_columna(df.columns, ["Meta_Unidad", "Precio_Meta", "Meta_Unitario", "Costo_Meta_Unit", "PU_Meta"]),
        "meta_total": _buscar_columna(df.columns, ["Meta_Total", "Meta", "Ppto_Meta", "Monto_Meta", "Presupuesto_Meta", "Meta_Costo", "Consumo_Meta"]),
        "stock_min": _buscar_columna(df.columns, ["Stock_Minimo", "Stock_Min", "Minimo"])
    }


def procesar_insumos_df(df_in, proyecto_forzado, fase_forzada, usuario):
    cols = detectar_columnas_insumos(df_in)
    if not cols["material"]:
        raise ValueError("No se encontró la columna de Material/Descripción/Insumo en el archivo.")

    filas = []
    fecha_hoy = datetime.now().strftime("%Y-%m-%d %H:%M")

    for idx, row in df_in.iterrows():
        material = str(row.get(cols["material"], "")).strip()
        if not material or material.lower() == "nan":
            continue

        fase_val = str(row.get(cols["fase"], "")).strip() if cols["fase"] else ""
        if not fase_val or fase_val.lower() == "nan":
            fase_val = fase_forzada

        codigo = str(row.get(cols["codigo"], "")).strip() if cols["codigo"] else ""
        if not codigo or codigo.lower() == "nan":
            codigo = f"MAT-{idx+1:04d}"

        categoria = str(row.get(cols["categoria"], "General")).strip() if cols["categoria"] else "General"
        unidad = str(row.get(cols["unidad"], "und")).strip() if cols["unidad"] else "und"

        metrado = convertir_numero_seguro(row.get(cols["metrado"], 0), 0.0) if cols["metrado"] else 0.0
        ppto_u = convertir_numero_seguro(row.get(cols["ppto_unit"], 0), 0.0) if cols["ppto_unit"] else 0.0
        ppto_base = convertir_numero_seguro(row.get(cols["ppto_base"], 0), 0.0) if cols["ppto_base"] else 0.0
        if ppto_base <= 0 and metrado > 0 and ppto_u > 0:
            ppto_base = round(metrado * ppto_u, 2)
        if ppto_u <= 0 and metrado > 0 and ppto_base > 0:
            ppto_u = round(ppto_base / metrado, 4)

        meta_u = convertir_numero_seguro(row.get(cols["meta_unit"], 0), 0.0) if cols["meta_unit"] else 0.0
        meta_total = convertir_numero_seguro(row.get(cols["meta_total"], 0), 0.0) if cols["meta_total"] else 0.0
        if meta_total <= 0 and metrado > 0 and meta_u > 0:
            meta_total = round(metrado * meta_u, 2)

        stock_min = convertir_numero_seguro(row.get(cols["stock_min"], 0), 0.0) if cols["stock_min"] else 0.0

        filas.append({
            "Proyecto": proyecto_forzado, "Fase": fase_val, "Codigo": codigo,
            "Material": material, "Categoria": categoria, "Unidad": unidad,
            "Metrado": metrado, "Ppto_Unitario_Base": ppto_u, "Ppto_Base": ppto_base,
            "Meta_Unidad": meta_u, "Meta_Total": meta_total, "Stock_Minimo": stock_min,
            "Registrado_Por": usuario, "Fecha_Carga": fecha_hoy
        })

    return pd.DataFrame(filas)


def detectar_columnas_fases(df):
    return {
        "proyecto": _buscar_columna(df.columns, ["Proyecto", "Nombre_Proyecto", "Obra", "Proyecto_Obra"]),
        "fase": _buscar_columna(df.columns, ["Fase", "Etapa", "Nombre_Fase", "Partida_Grupo"]),
        "orden": _buscar_columna(df.columns, ["Orden", "Item", "Nro", "Secuencia"]),
        "peso": _buscar_columna(df.columns, ["Peso_Pct", "Peso", "Participacion", "%_Peso"]),
        "ppto": _buscar_columna(df.columns, ["Presupuesto_Fase", "Presupuesto", "Ppto_Base", "Costo_Plan", "Monto_Presupuestado"]),
        "ingreso": _buscar_columna(df.columns, ["Ingreso_Fase", "Ingreso", "Venta", "Valor_Venta", "Ingreso_Plan"]),
        "av_plan": _buscar_columna(df.columns, ["Avance_Plan", "Avance_Programado"]),
        "av_real": _buscar_columna(df.columns, ["Avance_Real", "Avance_Ejecutado"]),
        "resp": _buscar_columna(df.columns, ["Responsable", "Ingeniero", "Residente"]),
        "estado": _buscar_columna(df.columns, ["Estado", "Situacion"])
    }


def guardar_fases_proyecto(libro, df_fases, proyecto_forzado, modo, usuario):
    cols = detectar_columnas_fases(df_fases)
    if not cols["fase"]:
        raise ValueError("No se encontró la columna de Fase/Etapa en el archivo.")

    hoja_destino = detectar_hoja_fases(libro)
    if not hoja_destino:
        hoja_destino = "Maestro_Fases"
        ws_dest = obtener_o_crear_hoja(
            libro, hoja_destino,
            ["Proyecto", "Fase", "Orden", "Peso_Pct", "Presupuesto_Fase", "Ingreso_Fase", "Avance_Plan", "Avance_Real", "Responsable", "Estado"]
        )
    else:
        ws_dest = obtener_o_crear_hoja(libro, hoja_destino)

    encabezados_dest = ws_dest.row_values(1)
    if not encabezados_dest:
        encabezados_dest = ["Proyecto", "Fase", "Orden", "Peso_Pct", "Presupuesto_Fase", "Ingreso_Fase", "Avance_Plan", "Avance_Real", "Responsable", "Estado"]
        ws_dest.append_row(encabezados_dest)

    nuevas_filas = []
    for idx, row in df_fases.iterrows():
        fase_val = str(row.get(cols["fase"], "")).strip()
        if not fase_val or fase_val.lower() == "nan":
            continue
        proy_val = str(row.get(cols["proyecto"], "")).strip() if cols["proyecto"] else ""
        if not proy_val or proy_val.lower() == "nan":
            proy_val = proyecto_forzado

        nuevas_filas.append({
            "Proyecto": proy_val,
            "Fase": fase_val,
            "Orden": int(convertir_numero_seguro(row.get(cols["orden"], idx + 1), idx + 1)) if cols["orden"] else idx + 1,
            "Peso_Pct": convertir_numero_seguro(row.get(cols["peso"], 0), 0.0) if cols["peso"] else 0.0,
            "Presupuesto_Fase": convertir_numero_seguro(row.get(cols["ppto"], 0), 0.0) if cols["ppto"] else 0.0,
            "Ingreso_Fase": convertir_numero_seguro(row.get(cols["ingreso"], 0), 0.0) if cols["ingreso"] else 0.0,
            "Avance_Plan": convertir_numero_seguro(row.get(cols["av_plan"], 0), 0.0) if cols["av_plan"] else 0.0,
            "Avance_Real": convertir_numero_seguro(row.get(cols["av_real"], 0), 0.0) if cols["av_real"] else 0.0,
            "Responsable": str(row.get(cols["resp"], "")).strip() if cols["resp"] else "",
            "Estado": str(row.get(cols["estado"], "Activa")).strip() if cols["estado"] else "Activa"
        })

    if not nuevas_filas:
        raise ValueError("El archivo no contiene filas de fases válidas.")

    df_nuevas = pd.DataFrame(nuevas_filas)

    if modo == "Reemplazar fases del proyecto":
        registros_actuales = ws_dest.get_all_records()
        encabezados_actuales = ws_dest.row_values(1)
        if registros_actuales and encabezados_actuales:
            col_proy_actual = _buscar_columna(encabezados_actuales, ["Proyecto", "Nombre_Proyecto", "Obra"])
            proy_low = str(proyecto_forzado).strip().lower()
            conservar = [
                [reg.get(h, "") for h in encabezados_actuales]
                for reg in registros_actuales
                if str(reg.get(col_proy_actual, "")).strip().lower() != proy_low
            ]
            ws_dest.clear()
            ws_dest.append_row(encabezados_actuales)
            for fila in conservar:
                ws_dest.append_row(["" if v is None else str(v) for v in fila])
        else:
            ws_dest.append_row(encabezados_dest)

        for _, r in df_nuevas.iterrows():
            ws_dest.append_row(["" if r.get(h) is None else str(r.get(h, "")) for h in encabezados_actuales])
        return len(df_nuevas), hoja_destino
    else:
        for _, r in df_nuevas.iterrows():
            ws_dest.append_row(["" if r.get(h) is None else str(r.get(h, "")) for h in encabezados_dest])
        return len(df_nuevas), hoja_destino


# =========================================================================
# APP PRINCIPAL
# =========================================================================
try:
    libro = conectar_google()
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = (
        df_proyectos["Nombre_Proyecto"].dropna().astype(str).tolist()
        if not df_proyectos.empty and "Nombre_Proyecto" in df_proyectos.columns else []
    )
    df_usuarios = leer_tabla(libro, "Usuarios_Roles")

    # LOGIN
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
                        col_pass = next((c for c in df_usuarios.columns if str(c).strip().lower() in ["contraseña", "contrasena", "password", "clave"]), None)
                        pass_ok = verificar_password(fila.get(col_pass, ""), pass_limpio) if col_pass else True
                        if not pass_ok:
                            st.error("Contraseña incorrecta.")
                        else:
                            proy_raw = fila.get("Proyecto_Asignado", "")
                            col_nombre = next((c for c in df_usuarios.columns if str(c).strip().lower() == "nombre"), "Nombre")
                            col_rol = next((c for c in df_usuarios.columns if str(c).strip().lower() == "rol"), "Rol")
                            rol_detectado = str(fila.get(col_rol, "Campo")).strip()
                            rol_norm = normalizar_rol(rol_detectado)
                            if rol_norm == "logistica":
                                pagina_inicial = "log_panel"
                            elif rol_norm == "campo":
                                pagina_inicial = "prod_panel"
                            else:
                                pagina_inicial = "Home"
                            st.session_state.usuario = {
                                "email": correo_limpio,
                                "nombre": fila.get(col_nombre, correo_limpio),
                                "rol": rol_detectado,
                                "proyecto_asignado": str(proy_raw).strip() if pd.notna(proy_raw) else ""
                            }
                            st.session_state.pagina_actual = pagina_inicial
                            st.rerun()

            st.markdown(f"""
                <div class="dm-forgot-wrap">
                    <a href="mailto:{CORREO_SOPORTE}?subject=Recuperaci%C3%B3n%20de%20contrase%C3%B1a%20PMO">▸ ¿Olvidó su contraseña?</a>
                </div>
                <div class="dm-card-footer">¿Problemas? <a href="mailto:{CORREO_SOPORTE}">{CORREO_SOPORTE}</a></div>
            """, unsafe_allow_html=True)
        st.stop()

    # PLATAFORMA AUTENTICADA
    local_css()
    rol_actual = st.session_state.usuario["rol"]
    rol_norm = normalizar_rol(rol_actual)
    nombre_actual = st.session_state.usuario["nombre"]
    email_actual = st.session_state.usuario.get("email", "")
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]
    logo_b64 = obtener_logo_base64("logo.png")

    es_pmo = rol_norm in ["gerencia", "pmo"]
    es_campo = rol_norm == "campo"
    es_logistica = rol_norm == "logistica"

    if "pagina_actual" not in st.session_state:
        if es_logistica:
            st.session_state.pagina_actual = "log_panel"
        elif es_campo:
            st.session_state.pagina_actual = "prod_panel"
        else:
            st.session_state.pagina_actual = "Home"

    # SIDEBAR
    if logo_b64:
        st.sidebar.markdown(f'<div class="sb-logo-wrap"><img src="data:image/png;base64,{logo_b64}" class="sb-logo" alt="Sembra"></div>', unsafe_allow_html=True)
    else:
        st.sidebar.markdown('<div class="sb-logo-wrap"><span style="font-size:20px;font-weight:800;color:#fff;">SEMBRA</span></div>', unsafe_allow_html=True)

    pill_pmo = "active" if es_pmo else ""
    pill_obra = "active" if es_campo else ""
    pill_log = "active" if es_logistica else ""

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

    if es_pmo:
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos)
    elif es_logistica:
        proyecto_global = st.sidebar.selectbox("Obra / Centro de Costo", ["📦 Todas las Obras"] + (lista_todos_proyectos or ["Obra General"]))
    else:
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", [match[0]] if match else [proyecto_asignado or "Obra General"])

    if st.sidebar.button("🔄 Actualizar Datos", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.sidebar.markdown('<div class="sb-section-label">Navegación</div>', unsafe_allow_html=True)

    def menu_boton(label, key, target_page):
        if st.sidebar.button(label, key=key, use_container_width=True, type="primary" if st.session_state.pagina_actual == target_page else "secondary"):
            st.session_state.pagina_actual = target_page
            st.rerun()

    if es_pmo:
        menu_boton("🏠 Inicio / Tablero", "btn_home_pmo", "Home")
        with st.sidebar.expander("ADMINISTRACION", expanded=False):
            menu_boton("Carga de Excel (ETL)", "btn_carga", "admin_carga")
            menu_boton("Carga de Insumos y Fases", "btn_carga_ins", "carga_insumos")
        with st.sidebar.expander("CAMPO Y PRODUCCION", expanded=False):
            menu_boton("📊 Panel de Producción", "btn_prod_panel_pmo", "prod_panel")
            menu_boton("📝 Registro Diario (RS)", "btn_rs_pmo", "plan_rs")
            menu_boton("🏗️ Avance por Fase / Partidas", "btn_prod_av_pmo", "prod_avance")
            menu_boton("⚠️ Restricciones", "btn_prod_rest_pmo", "prod_restricciones")
            menu_boton("⏱️ Tareo (TH)", "btn_th_pmo", "plan_th")
            menu_boton("📑 Reportes de Campo", "btn_prod_rep_pmo", "prod_reportes")
        with st.sidebar.expander("ALMACEN Y LOGISTICA", expanded=False):
            menu_boton("📊 Panel Logística", "btn_log_panel", "log_panel")
            menu_boton("📝 Requerimientos y Compras", "btn_log_compras", "log_compras")
            menu_boton("📦 Inventario y Stock", "btn_log_stock", "log_stock")
            menu_boton("🔄 Movimientos / Kardex", "btn_log_kardex", "log_kardex")
            menu_boton("✅ Recepción y Calidad", "btn_log_recepcion", "log_recepcion")
            menu_boton("📑 Reportes y Exportación", "btn_log_reportes", "log_reportes")

    elif es_campo:
        with st.sidebar.expander("CAMPO Y PRODUCCION", expanded=True):
            menu_boton("📊 Panel de Producción (Inicio)", "btn_prod_panel_c", "prod_panel")
            menu_boton("📝 Registro Diario / Semanal (RS)", "btn_rs_campo", "plan_rs")
            menu_boton("🏗️ Avance por Fase / Partidas", "btn_prod_av_c", "prod_avance")
            menu_boton("⚠️ Restricciones", "btn_prod_rest_c", "prod_restricciones")
            menu_boton("⏱️ Tareo (TH)", "btn_th_campo", "plan_th")
            menu_boton("📑 Reportes de Campo", "btn_prod_rep_c", "prod_reportes")

    elif es_logistica:
        with st.sidebar.expander("ALMACEN Y LOGISTICA", expanded=True):
            menu_boton("📊 Panel Logística (Inicio)", "btn_log_panel", "log_panel")
            menu_boton("📥 Carga de Insumos y Fases", "btn_carga_ins_log", "carga_insumos")
            menu_boton("📝 Requerimientos y Compras", "btn_log_compras", "log_compras")
            menu_boton("📦 Inventario y Stock", "btn_log_stock", "log_stock")
            menu_boton("🔄 Movimientos / Kardex", "btn_log_kardex", "log_kardex")
            menu_boton("✅ Recepción y Calidad", "btn_log_recepcion", "log_recepcion")
            menu_boton("📑 Reportes y Exportación", "btn_log_reportes", "log_reportes")

    if st.sidebar.button("Cerrar Sesión", use_container_width=True):
        del st.session_state.usuario
        st.session_state.pagina_actual = "Home"
        st.rerun()

    # TOPBAR UNIFICADA
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")
    iniciales = "".join([p[0].upper() for p in nombre_actual.split()[:2]]) if nombre_actual else "US"

    mapa_titulos = {
        "Home": ("Tablero Ejecutivo", "Control de cartera inmobiliaria y avance de obras"),
        "admin_carga": ("Carga de Excel (ETL)", "Importación y actualización de tablas maestras"),
        "carga_insumos": ("Carga de Insumos y Fases", "Subida de Excel de insumos consolidados (metrado, ppto base, meta) y fases del proyecto"),
        "prod_panel": ("Panel de Producción", "Control de PPC, avance físico real vs plan, brechas y causas de incumplimiento por fase"),
        "plan_rs": ("Registro Diario / Semanal (RS)", "Registro de producción diaria/semanal en campo por proyecto, fase y frente"),
        "prod_avance": ("Avance por Fase / Partidas", "Consolidado de metrado y avance por fase y partida"),
        "prod_restricciones": ("Restricciones de Producción", "Control de restricciones / último planificador y liberación de frentes"),
        "prod_reportes": ("Reportes de Campo", "Exportación de RS, avance, restricciones y tareo"),
        "plan_th": ("Tareo (TH)", "Control de horas hombre y productividad ISP"),
        "log_panel": ("Panel Logística", "Dashboard de stocks, costos incurridos y RO por fase (según plan vigente)"),
        "log_compras": ("Requerimientos y Compras", "Registro y seguimiento de pedidos asociados a proyecto y fase"),
        "log_stock": ("Inventario y Stock", "Catálogo de materiales, stock valorizado y alertas de mínimos"),
        "log_kardex": ("Movimientos / Kardex", "Entradas, salidas y actualización automática de inventario"),
        "log_recepcion": ("Recepción y Calidad", "Control de conformidad de entregas frente a requerimientos"),
        "log_reportes": ("Reportes y Exportación", "Descarga de información operativa y financiera del módulo")
    }
    titulo_vista, subtitulo_vista = mapa_titulos.get(pagina, ("Integra PMO", "Plataforma de ejecución de obras"))

    st.markdown(f"""
        <div class="app-topbar">
            <div class="app-topbar-left">
                <span class="app-module-pill">INTEGRA PMO</span>
                <span class="app-tab-active">SEMBRA INMOBILIARIA</span>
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

    def resolver_proyecto_y_fase(permitir_todas=False):
        if not permitir_todas and proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"]:
            proy_sel = proyecto_global
        else:
            base_proys = lista_todos_proyectos if lista_todos_proyectos else ["Obra General"]
            proy_sel = st.selectbox("Seleccionar Proyecto / Obra", base_proys, key="sel_proyecto_operativo")

        df_fases_p = obtener_fases_proyecto(libro, proy_sel)
        lista_fases = df_fases_p["Fase"].dropna().astype(str).tolist() if not df_fases_p.empty else []
        if lista_fases:
            fase_sel = st.selectbox(
                f"Fase del plan vigente para {proy_sel}",
                lista_fases,
                key=f"sel_fase_operativa_{proy_sel}"
            )
        else:
            st.warning(f"No se encontraron fases en el plan para `{proy_sel}`. Cárgalas en 'Carga de Insumos y Fases'.")
            fase_sel = "Sin Fase"
        return proy_sel, fase_sel, df_fases_p

    # =========================================================================
    # VISTA HOME PMO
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
    # CARGA DE INSUMOS Y FASES
    # =========================================================================
    elif pagina == "carga_insumos":
        st.markdown("### 📥 Carga de Insumos Consolidados y Fases del Proyecto")
        st.markdown("Sube dos archivos Excel: **(1)** Insumos consolidados del proyecto (metrado, ppto base, meta) y **(2)** Fases de ese proyecto. Todo se asocia a `Proyecto → Fase` para el cálculo del RO.")

        hoja_fases_actual = detectar_hoja_fases(libro)
        if hoja_fases_actual:
            st.info(f"📌 Plan de fases detectado en la hoja existente: `{hoja_fases_actual}`. Al cargar las fases se respetará este plan.")
        else:
            st.warning("No se detectó hoja de fases existente. Al cargar el archivo se creará `Maestro_Fases`.")

        tab1, tab2, tab3 = st.tabs([
            "📦 1. Insumos Consolidados (Metrado / Ppto Base / Meta)",
            "🧩 2. Fases del Proyecto",
            "📋 3. Insumos Cargados"
        ])

        with tab1:
            st.markdown("#### Archivo Excel de Insumos Consolidados")
            st.caption("Columnas recomendadas: `Codigo`, `Material`, `Categoria`, `Unidad`, `Metrado`, `Ppto_Unitario_Base` (o `Ppto_Base`), `Meta_Total` (o `Meta`), `Stock_Minimo`. Opcional: columna `Fase`.")

            plantilla_ins = pd.DataFrame([
                {"Codigo": "MAT-001", "Material": "Cemento Portland Tipo I", "Categoria": "Concreto", "Unidad": "bolsa", "Fase": "2. Cimentación y Estructuras", "Metrado": 1200.0, "Ppto_Unitario_Base": 28.5, "Ppto_Base": 34200.0, "Meta_Total": 31500.0, "Stock_Minimo": 50.0},
                {"Codigo": "MAT-002", "Material": "Fierro Corrugado 1/2\"", "Categoria": "Acero", "Unidad": "und", "Fase": "2. Cimentación y Estructuras", "Metrado": 450.0, "Ppto_Unitario_Base": 34.0, "Ppto_Base": 15300.0, "Meta_Total": 14500.0, "Stock_Minimo": 20.0},
                {"Codigo": "MAT-003", "Material": "Ladrillo King Kong", "Categoria": "Acabados", "Unidad": "millar", "Fase": "3. Albañilería y Muros", "Metrado": 80.0, "Ppto_Unitario_Base": 420.0, "Ppto_Base": 33600.0, "Meta_Total": 32000.0, "Stock_Minimo": 5.0},
            ])
            buf_ins = io.BytesIO()
            with pd.ExcelWriter(buf_ins, engine="openpyxl") as writer:
                plantilla_ins.to_excel(writer, index=False, sheet_name="Insumos")
            st.download_button(
                "⬇️ Descargar plantilla Excel de Insumos",
                data=buf_ins.getvalue(),
                file_name="plantilla_insumos_proyecto.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dl_plantilla_insumos"
            )

            proy_ins_sel = st.selectbox("Proyecto al que pertenecen los insumos", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="proy_ins_sel")
            df_fases_proy_ins = obtener_fases_proyecto(libro, proy_ins_sel)
            fases_proy_ins_list = df_fases_proy_ins["Fase"].dropna().astype(str).tolist() if not df_fases_proy_ins.empty else []
            fase_default_ins = st.selectbox("Fase por defecto (si el Excel no trae columna Fase)", fases_proy_ins_list if fases_proy_ins_list else ["Sin Fase"], key="fase_default_ins")

            archivo_ins = st.file_uploader("Sube Excel/CSV de Insumos consolidados", type=["xlsx", "xls", "csv"], key="up_insumos")
            modo_ins = st.radio("Modo de carga de insumos", ["Reemplazar insumos del proyecto seleccionado", "Añadir insumos al final"], horizontal=True, key="modo_ins")

            if archivo_ins is not None:
                try:
                    df_ins_up = pd.read_csv(archivo_ins) if archivo_ins.name.lower().endswith(".csv") else pd.read_excel(archivo_ins)
                    st.markdown("**Vista previa del archivo:**")
                    st.dataframe(df_ins_up.head(15), use_container_width=True)
                    df_proc = procesar_insumos_df(df_ins_up, proy_ins_sel, fase_default_ins, email_actual or nombre_actual)
                    st.caption(f"Filas válidas detectadas: **{len(df_proc)}** | Ppto Base total: **S/ {df_proc['Ppto_Base'].sum():,.2f}** | Meta total: **S/ {df_proc['Meta_Total'].sum():,.2f}**")

                    if st.button("💾 Guardar Insumos en Google Sheets", key="btn_save_insumos"):
                        ws_ins, encabezados_ins = asegurar_columnas_hoja(libro, "Insumos_Proyecto", HOJAS_REQUERIDAS["Insumos_Proyecto"])
                        if modo_ins == "Reemplazar insumos del proyecto seleccionado":
                            registros_act = ws_ins.get_all_records()
                            proy_low = str(proy_ins_sel).strip().lower()
                            conservar = [
                                [reg.get(h, "") for h in encabezados_ins]
                                for reg in registros_act
                                if str(reg.get("Proyecto", "")).strip().lower() != proy_low
                            ]
                            ws_ins.clear()
                            ws_ins.append_row(encabezados_ins)
                            for f in conservar:
                                ws_ins.append_row(["" if v is None else str(v) for v in f])

                        for _, r in df_proc.iterrows():
                            ws_ins.append_row(["" if r.get(h) is None else str(r.get(h, "")) for h in encabezados_ins])

                        agregar_registro(libro, "ETL_Logs", {
                            "Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "Usuario": email_actual or nombre_actual,
                            "Hoja": "Insumos_Proyecto", "Modo": modo_ins,
                            "Filas": len(df_proc), "Estado": "OK"
                        })
                        st.cache_data.clear()
                        st.success(f"✅ Se guardaron {len(df_proc)} insumos para `{proy_ins_sel}`.")
                        st.rerun()
                except Exception as e:
                    st.error(f"Error procesando insumos: {e}")

        with tab2:
            st.markdown("#### Archivo Excel de Fases del Proyecto")
            st.caption("Columnas recomendadas: `Proyecto`, `Fase` (obligatoria), `Orden`, `Peso_Pct`, `Presupuesto_Fase`, `Ingreso_Fase`, `Avance_Plan`, `Avance_Real`, `Responsable`, `Estado`.")

            plantilla_fases = pd.DataFrame([
                {"Proyecto": "Edificio Almare", "Fase": "1. Preliminares y Mov. Tierras", "Orden": 1, "Peso_Pct": 8.0, "Presupuesto_Fase": 160000.0, "Ingreso_Fase": 195000.0, "Avance_Plan": 100.0, "Avance_Real": 95.0, "Responsable": "Ing. Residente", "Estado": "Activa"},
                {"Proyecto": "Edificio Almare", "Fase": "2. Cimentación y Estructuras", "Orden": 2, "Peso_Pct": 27.0, "Presupuesto_Fase": 540000.0, "Ingreso_Fase": 658000.0, "Avance_Plan": 60.0, "Avance_Real": 52.0, "Responsable": "Ing. Estructuras", "Estado": "Activa"},
            ])
            buf_fases = io.BytesIO()
            with pd.ExcelWriter(buf_fases, engine="openpyxl") as writer:
                plantilla_fases.to_excel(writer, index=False, sheet_name="Fases")
            st.download_button(
                "⬇️ Descargar plantilla Excel de Fases",
                data=buf_fases.getvalue(),
                file_name="plantilla_fases_proyecto.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dl_plantilla_fases"
            )

            proy_fase_sel = st.selectbox("Proyecto al que pertenecen las fases", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="proy_fase_sel")
            archivo_fases = st.file_uploader("Sube Excel/CSV de Fases del proyecto", type=["xlsx", "xls", "csv"], key="up_fases")
            modo_fases = st.radio("Modo de carga de fases", ["Reemplazar fases del proyecto", "Añadir fases al final"], horizontal=True, key="modo_fases")

            if archivo_fases is not None:
                try:
                    df_fases_up = pd.read_csv(archivo_fases) if archivo_fases.name.lower().endswith(".csv") else pd.read_excel(archivo_fases)
                    st.markdown("**Vista previa del archivo de fases:**")
                    st.dataframe(df_fases_up.head(15), use_container_width=True)

                    if st.button("💾 Guardar Fases en el Plan del Proyecto", key="btn_save_fases"):
                        n_fases, hoja_usada = guardar_fases_proyecto(libro, df_fases_up, proy_fase_sel, modo_fases, email_actual or nombre_actual)
                        agregar_registro(libro, "ETL_Logs", {
                            "Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "Usuario": email_actual or nombre_actual,
                            "Hoja": hoja_usada, "Modo": modo_fases,
                            "Filas": n_fases, "Estado": "OK"
                        })
                        st.cache_data.clear()
                        st.success(f"✅ Se guardaron {n_fases} fases para `{proy_fase_sel}` en la hoja `{hoja_usada}`.")
                        st.rerun()
                except Exception as e:
                    st.error(f"Error procesando fases: {e}")

        with tab3:
            st.markdown("#### Insumos cargados por Proyecto y Fase")
            df_ins_all = leer_tabla(libro, "Insumos_Proyecto")
            if df_ins_all.empty:
                st.info("Aún no hay insumos cargados en `Insumos_Proyecto`.")
            else:
                proys_ins_disp = df_ins_all["Proyecto"].dropna().astype(str).unique().tolist() if "Proyecto" in df_ins_all.columns else []
                proy_filtro_ins = st.selectbox("Filtrar por Proyecto", ["Todos"] + proys_ins_disp, key="filtro_ins_tab3")
                df_ins_v = df_ins_all if proy_filtro_ins == "Todos" else df_ins_all[df_ins_all["Proyecto"].astype(str) == proy_filtro_ins]

                if not df_ins_v.empty:
                    ppto_base_tot = pd.to_numeric(df_ins_v.get("Ppto_Base", 0), errors="coerce").fillna(0).sum()
                    meta_tot = pd.to_numeric(df_ins_v.get("Meta_Total", 0), errors="coerce").fillna(0).sum()
                    metrado_tot = pd.to_numeric(df_ins_v.get("Metrado", 0), errors="coerce").fillna(0).sum()

                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Insumos", len(df_ins_v))
                    c2.metric("Metrado Total", f"{metrado_tot:,.2f}")
                    c3.metric("Ppto Base Total", f"S/ {ppto_base_tot:,.2f}")
                    c4.metric("Meta Total", f"S/ {meta_tot:,.2f}")

                    st.dataframe(df_ins_v, use_container_width=True)

    # =========================================================================
    # PANEL DE PRODUCCIÓN (CAMPO)
    # =========================================================================
    elif pagina == "prod_panel":
        st.markdown("### 📊 Panel de Producción — PPC, Avance Físico y Restricciones")

        if proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"]:
            proy_prod = proyecto_global
        else:
            proys_campo = lista_todos_proyectos if lista_todos_proyectos else ["Obra General"]
            proy_prod = st.selectbox("Proyecto a analizar en Producción", proys_campo, key="prod_panel_proy_sel")

        df_fases_p = obtener_fases_proyecto(libro, proy_prod)
        fases_disp = df_fases_p["Fase"].dropna().astype(str).tolist() if not df_fases_p.empty else []
        fase_filtro = st.selectbox(
            "Filtrar por Fase del plan vigente",
            ["Todas las fases"] + fases_disp,
            key="prod_panel_fase_sel"
        )

        df_rs_all = leer_tabla(libro, "RS_Campo")
        df_rs_p = df_rs_all[df_rs_all["Proyecto"].astype(str).str.strip().str.lower() == str(proy_prod).strip().lower()].copy() if not df_rs_all.empty and "Proyecto" in df_rs_all.columns else pd.DataFrame()

        if fase_filtro != "Todas las fases" and not df_rs_p.empty and "Fase" in df_rs_p.columns:
            df_rs_v = df_rs_p[df_rs_p["Fase"].astype(str).str.strip() == fase_filtro].copy()
        else:
            df_rs_v = df_rs_p

        if df_rs_v.empty:
            st.info(f"Aún no hay registros de campo (RS) para `{proy_prod}` en el filtro seleccionado. Registra avances en 'Registro Diario / Semanal (RS)'.")
        else:
            df_rs_v["Cumplio_Bool"] = df_rs_v.get("Cumplio", pd.Series(dtype=str)).astype(str).str.strip().str.lower().isin(["si", "sí", "1", "true"])
            total_part = len(df_rs_v)
            cumplidas = int(df_rs_v["Cumplio_Bool"].sum())
            ppc = round((cumplidas / total_part) * 100, 1) if total_part > 0 else 0.0

            av_plan_prom = pd.to_numeric(df_rs_v.get("Avance_Plan", 0), errors="coerce").fillna(0).mean()
            av_real_prom = pd.to_numeric(df_rs_v.get("Avance_Real", 0), errors="coerce").fillna(0).mean()
            brecha_pt = round(av_real_prom - av_plan_prom, 1)

            df_rest = leer_tabla(libro, "Restricciones_Produccion")
            if not df_rest.empty and "Proyecto" in df_rest.columns and "Estado" in df_rest.columns:
                df_rest_p = df_rest[df_rest["Proyecto"].astype(str).str.strip().str.lower() == str(proy_prod).strip().lower()]
                if fase_filtro != "Todas las fases" and "Fase" in df_rest_p.columns:
                    df_rest_p = df_rest_p[df_rest_p["Fase"].astype(str).str.strip() == fase_filtro]
                rest_abiertas = int((~df_rest_p["Estado"].astype(str).str.strip().str.lower().isin(["cerrada", "cerrado"])).sum())
            else:
                rest_abiertas = 0

            st.markdown(f"""
                <div class="alm-kpi-grid">
                    <div class="alm-kpi">
                        <div class="alm-kpi-label">PPC (Cumplimiento)</div>
                        <div class="alm-kpi-val" style="color:{'#4ade80' if ppc >= 80 else ('#fbbf24' if ppc >= 65 else '#f87171')};">{ppc:.1f}%</div>
                        <div class="alm-kpi-sub">{cumplidas} de {total_part} partidas cumplidas</div>
                    </div>
                    <div class="alm-kpi">
                        <div class="alm-kpi-label">Avance Real Promedio</div>
                        <div class="alm-kpi-val">{av_real_prom:.1f}%</div>
                        <div class="alm-kpi-sub">Plan promedio: {av_plan_prom:.1f}%</div>
                    </div>
                    <div class="alm-kpi">
                        <div class="alm-kpi-label">Brecha Avance</div>
                        <div class="alm-kpi-val" style="color:{'#4ade80' if brecha_pt >= 0 else ('#fbbf24' if brecha_pt >= -5 else '#f87171')};">{brecha_pt:+.1f} pt</div>
                        <div class="alm-kpi-sub">Real − Plan</div>
                    </div>
                    <div class="alm-kpi">
                        <div class="alm-kpi-label">Restricciones Abiertas</div>
                        <div class="alm-kpi-val" style="color:{'#f87171' if rest_abiertas > 0 else '#4ade80'};">{rest_abiertas}</div>
                        <div class="alm-kpi-sub">Pendientes de liberar</div>
                    </div>
                </div>
            """, unsafe_allow_html=True)

            col_g1, col_g2 = st.columns(2)
            with col_g1:
                df_causas = df_rs_v[
                    (~df_rs_v["Cumplio_Bool"]) &
                    (df_rs_v.get("Causa", pd.Series(dtype=str)).astype(str).str.strip() != "") &
                    (df_rs_v.get("Causa", pd.Series(dtype=str)).astype(str).str.strip().str.lower() != "nan")
                ]
                pares_causas = list(df_causas["Causa"].astype(str).value_counts().to_dict().items()) if not df_causas.empty else []
                render_barras_svg("📉 Pareto de Causas de Incumplimiento", pares_causas, color="#f87171")

            with col_g2:
                if "Frente" in df_rs_v.columns:
                    pares_frentes = list(df_rs_v["Frente"].dropna().astype(str).replace("", "Sin frente").value_counts().to_dict().items())
                else:
                    pares_frentes = []
                render_barras_svg("🏗️ Registros por Frente / Zona", pares_frentes, color="#38bdf8")

            df_ag_fase, _ = consolidar_avance_produccion(libro, proy_prod, fase_filtro if fase_filtro != "Todas las fases" else "Todas")

            col_g3, col_g4 = st.columns(2)
            with col_g3:
                pares_ppc_fase = [(str(r["Fase"]), float(r["PPC_Pct"])) for _, r in df_ag_fase.iterrows()] if not df_ag_fase.empty else []
                render_barras_svg("📌 PPC por Fase (%)", pares_ppc_fase, color="#2dd4bf")
            with col_g4:
                pares_av_fase = [(str(r["Fase"]), float(r["Avance_Real_Prom"])) for _, r in df_ag_fase.iterrows()] if not df_ag_fase.empty else []
                render_barras_svg("📈 Avance Real por Fase (%)", pares_av_fase, color="#60a5fa")

            st.markdown("#### Resumen Ejecutivo por Fase")
            if not df_ag_fase.empty:
                st.dataframe(df_ag_fase, use_container_width=True)

            st.markdown("#### Últimos registros de campo (RS)")
            st.dataframe(df_rs_v.tail(20), use_container_width=True)

    # =========================================================================
    # REGISTRO DIARIO / SEMANAL (RS)
    # =========================================================================
    elif pagina == "plan_rs":
        st.markdown("### 📝 Registro Diario / Semanal de Producción en Campo (RS)")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=False)

        asegurar_columnas_hoja(libro, "RS_Campo", HOJAS_REQUERIDAS["RS_Campo"])
        df_rs = leer_tabla(libro, "RS_Campo")

        with st.form("form_rs"):
            st.markdown(f"**Nuevo registro de producción** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            c1, c2, c3 = st.columns(3)
            f_fecha = c1.date_input("Fecha", value=date.today())
            f_semana = c2.text_input("Semana (ISO)", value=f"{f_fecha.isocalendar()[0]}-W{f_fecha.isocalendar()[1]:02d}")
            f_frente = c3.text_input("Frente / Zona", placeholder="Ej. Torre A / Bloque 2")

            c4, c5, c6 = st.columns(3)
            f_piso = c4.text_input("Piso / Sector / Anillo", placeholder="Ej. Anillo 1 / Nivel 3")
            f_partida = c5.text_input("Partida / Actividad", placeholder="Ej. Vaciado de losa")
            f_unidad = c6.selectbox("Unidad", ["m³", "m²", "ml", "und", "kg", "tn", "glb", "pto"])

            c7, c8, c9 = st.columns(3)
            f_met_plan
