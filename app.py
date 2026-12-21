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
    "CS_Compras": ["Fecha", "Proyecto", "Codigo_Req", "Descripcion", "Categoria", "Cantidad", "Unidad", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por", "Comentario"],
    "Inventario_Stock": ["Codigo", "Material", "Categoria", "Unidad", "Stock_Actual", "Stock_Minimo", "Ubicacion", "Ultima_Actualizacion", "Estado"],
    "CS_Movimientos": ["Fecha", "Codigo", "Material", "Tipo_Movimiento", "Cantidad", "Unidad", "Proyecto", "Responsable", "Observacion"],
    "ETL_Logs": ["Fecha_Hora", "Usuario", "Hoja", "Modo", "Filas", "Estado"]
}


def normalizar_rol(rol):
    if not rol:
        return ""
    return str(rol).strip().lower().replace("í", "i").replace("á", "a").replace("é", "e").replace("ó", "o").replace("ú", "u")


# =========================================================================
# ESTILOS CSS (PLATAFORMA AUTENTICADA - TEMA OSCURO AZUL CORPORATIVO)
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

        /* Fondo azul corporativo idéntico a la pantalla de acceso */
        [data-testid="stAppViewContainer"] {
            background: radial-gradient(circle at 50% 25%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important;
            color: #f8fafc !important;
        }
        [data-testid="stAppViewContainer"]::before {
            content: "";
            position: fixed;
            inset: 0;
            background-image:
                linear-gradient(rgba(255, 255, 255, 0.03) 1px, transparent 1px),
                linear-gradient(90deg, rgba(255, 255, 255, 0.03) 1px, transparent 1px);
            background-size: 64px 64px;
            mask-image: radial-gradient(circle at center, black 35%, transparent 90%);
            pointer-events: none;
            z-index: 0;
        }

        .block-container {
            padding-top: 0.8rem !important;
            padding-bottom: 1.5rem !important;
            padding-left: 1.4rem !important;
            padding-right: 1.4rem !important;
            max-width: 100% !important;
            position: relative;
            z-index: 1;
        }

        iframe {
            width: 100% !important;
            border: none;
            border-radius: 12px;
        }

        /* Forzar textos claros en toda el área principal */
        [data-testid="stAppViewContainer"] .main h1,
        [data-testid="stAppViewContainer"] .main h2,
        [data-testid="stAppViewContainer"] .main h3,
        [data-testid="stAppViewContainer"] .main h4,
        [data-testid="stAppViewContainer"] .main p,
        [data-testid="stAppViewContainer"] .main span,
        [data-testid="stAppViewContainer"] .main label,
        [data-testid="stAppViewContainer"] .main [data-testid="stWidgetLabel"] p,
        [data-testid="stAppViewContainer"] .main [data-testid="stMarkdownContainer"] p {
            color: #f1f5f9 !important;
        }

        /* ---------------- SIDEBAR OSCURO ---------------- */
        [data-testid="stSidebar"] {
            background-color: #091326 !important;
            border-right: 1px solid rgba(255, 255, 255, 0.10) !important;
            width: 255px !important;
        }
        [data-testid="stSidebar"] > div:first-child { padding-top: 0.8rem !important; }
        [data-testid="stSidebar"] * { color: #e2e8f0 !important; }

        .sb-logo-wrap {
            display: flex;
            align-items: center;
            justify-content: flex-start;
            padding: 2px 4px 12px 4px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.10);
            margin-bottom: 10px;
        }
        .sb-logo {
            height: 38px !important;
            width: auto !important;
            max-width: 150px !important;
            object-fit: contain !important;
        }

        .sb-section-label {
            font-size: 10px !important;
            font-weight: 700 !important;
            letter-spacing: 1.3px !important;
            text-transform: uppercase !important;
            color: #94a3b8 !important;
            margin: 10px 0 4px 4px;
        }

        .sb-pills { display: flex; gap: 6px; margin: 4px 0 10px 0; }
        .sb-pill {
            flex: 1;
            text-align: center;
            font-size: 10.5px !important;
            font-weight: 700 !important;
            padding: 4px 6px;
            border-radius: 6px;
            background: rgba(255, 255, 255, 0.06);
            color: #94a3b8 !important;
            border: 1px solid rgba(255, 255, 255, 0.12);
        }
        .sb-pill.active {
            background: #0284c7 !important;
            color: #ffffff !important;
            border-color: #38bdf8 !important;
        }

        .sb-user-card {
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 9px;
            padding: 8px 10px;
            margin-bottom: 8px;
        }
        .sb-user-name { font-size: 12.5px; font-weight: 700; color: #ffffff !important; }
        .sb-user-role { font-size: 10.5px; color: #94a3b8 !important; }

        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: rgba(255, 255, 255, 0.07) !important;
            border: 1px solid rgba(255, 255, 255, 0.16) !important;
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
            background-color: rgba(255, 255, 255, 0.06) !important;
            color: #e2e8f0 !important;
            border: 1px solid rgba(255, 255, 255, 0.12) !important;
            border-radius: 7px !important;
            padding: 6px 10px !important;
            font-size: 12.5px !important;
            font-weight: 500 !important;
            text-align: left !important;
            justify-content: flex-start !important;
            margin-bottom: 2px !important;
        }
        [data-testid="stSidebar"] .stButton > button:hover {
            background-color: rgba(56, 189, 248, 0.18) !important;
            color: #ffffff !important;
            border-color: #38bdf8 !important;
        }

        [data-testid="stSidebar"] button[kind="primary"] {
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            color: #ffffff !important;
            border-color: #38bdf8 !important;
            font-weight: 700 !important;
        }

        /* Expanders del sidebar limpios sin caja vacía */
        [data-testid="stSidebar"] div[data-testid="stExpander"] details {
            background-color: transparent !important;
            border: none !important;
            box-shadow: none !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important;
            color: #94a3b8 !important;
            border: none !important;
            font-size: 10.5px !important;
            font-weight: 700 !important;
            letter-spacing: 1.1px !important;
            text-transform: uppercase !important;
            padding: 4px 2px !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] [data-testid="stExpanderDetails"] {
            border: none !important;
            padding-top: 4px !important;
        }

        /* ---------------- TOPBAR + HEADER ---------------- */
        .app-topbar {
            background: rgba(8, 19, 38, 0.92);
            color: #ffffff;
            border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 10px;
            padding: 10px 16px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 8px;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
        }
        .app-topbar-left { display: flex; align-items: center; gap: 12px; }
        .app-module-pill {
            background: #0b84f3;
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
        .app-tab-muted { color: #94a3b8; font-size: 12px; font-weight: 600; }
        .app-topbar-right { display: flex; align-items: center; gap: 10px; }
        .app-project-chip {
            background: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.16);
            color: #f8fafc;
            font-size: 11.5px;
            font-weight: 600;
            padding: 4px 10px;
            border-radius: 6px;
        }
        .app-user-chip {
            display: flex;
            align-items: center;
            gap: 8px;
            background: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 8px;
            padding: 4px 10px 4px 5px;
        }
        .app-user-avatar {
            width: 25px;
            height: 25px;
            border-radius: 50%;
            background: #0b84f3;
            color: #ffffff;
            font-size: 10.5px;
            font-weight: 800;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .app-user-meta { line-height: 1.1; }
        .app-user-meta strong { display: block; font-size: 11.5px; color: #ffffff; }
        .app-user-meta span { font-size: 9.5px; color: #cbd5e1; text-transform: uppercase; }

        .page-strip {
            background: rgba(34, 72, 136, 0.42);
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 12px;
            padding: 12px 18px;
            margin-bottom: 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            backdrop-filter: blur(10px);
        }
        .page-breadcrumb { font-size: 11px; color: #cbd5e1; }
        .page-breadcrumb b { color: #38bdf8; }
        .page-title { font-size: 19px; font-weight: 800; color: #ffffff; margin: 2px 0 0 0; }
        .page-subtitle { font-size: 12px; color: #e2e8f0; }

        /* ---------------- PESTAÑAS (TABS) ---------------- */
        [data-baseweb="tab-list"] {
            background-color: rgba(15, 38, 84, 0.45) !important;
            border: 1px solid rgba(255, 255, 255, 0.15) !important;
            border-radius: 10px !important;
            padding: 4px 8px !important;
            gap: 6px !important;
            margin-bottom: 14px !important;
        }
        [data-baseweb="tab"] {
            color: #cbd5e1 !important;
            font-weight: 600 !important;
            font-size: 13px !important;
            border-radius: 7px !important;
            padding: 8px 14px !important;
        }
        [data-baseweb="tab"] p {
            color: inherit !important;
        }
        [data-baseweb="tab"][aria-selected="true"] {
            color: #ffffff !important;
            font-weight: 700 !important;
            background-color: rgba(11, 132, 243, 0.28) !important;
        }
        [data-baseweb="tab-highlight"] {
            background-color: #38bdf8 !important;
        }
        [data-baseweb="tab-border"] {
            background-color: transparent !important;
        }

        /* ---------------- FORMULARIOS E INPUTS ---------------- */
        div[data-testid="stForm"] {
            background: rgba(15, 38, 84, 0.55) !important;
            padding: 22px 24px !important;
            border-radius: 16px !important;
            border: 1px solid rgba(255, 255, 255, 0.16) !important;
            backdrop-filter: blur(14px);
            -webkit-backdrop-filter: blur(14px);
            box-shadow: 0 16px 36px rgba(0, 0, 0, 0.28) !important;
        }

        /* Cajas de texto, fecha, número */
        div[data-testid="stTextInputRootElement"],
        div[data-testid="stNumberInputContainer"],
        div[data-baseweb="input"],
        div[data-baseweb="base-input"],
        div[data-baseweb="select"] > div,
        [data-testid="stDateInput"] > div > div {
            background-color: rgba(255, 255, 255, 0.08) !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            border-radius: 9px !important;
            color: #ffffff !important;
            box-shadow: none !important;
        }

        [data-testid="stAppViewContainer"] input,
        [data-testid="stAppViewContainer"] textarea {
            background-color: transparent !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            font-size: 14px !important;
            caret-color: #ffffff !important;
        }
        [data-testid="stAppViewContainer"] input::placeholder {
            color: rgba(255, 255, 255, 0.55) !important;
            -webkit-text-fill-color: rgba(255, 255, 255, 0.55) !important;
        }

        /* Botones +/- de number_input y calendario */
        [data-testid="stNumberInputStepUp"],
        [data-testid="stNumberInputStepDown"] {
            background-color: rgba(255, 255, 255, 0.10) !important;
            color: #ffffff !important;
            border-color: rgba(255, 255, 255, 0.16) !important;
        }
        [data-testid="stNumberInputStepUp"]:hover,
        [data-testid="stNumberInputStepDown"]:hover {
            background-color: rgba(56, 189, 248, 0.25) !important;
        }

        /* Iconos dentro de inputs */
        div[data-baseweb="select"] svg,
        [data-testid="stDateInput"] svg,
        [data-testid="stTextInputRootElement"] button svg {
            fill: #e2e8f0 !important;
            color: #e2e8f0 !important;
        }

        /* Menú desplegable del selectbox y calendario (popover) */
        div[data-baseweb="popover"],
        div[data-baseweb="popover"] ul,
        div[data-baseweb="popover"] li,
        div[data-baseweb="menu"] {
            background-color: #0d2b61 !important;
            color: #ffffff !important;
            border-color: rgba(255, 255, 255, 0.18) !important;
        }
        div[data-baseweb="popover"] li:hover,
        div[data-baseweb="popover"] li[aria-selected="true"] {
            background-color: #17458f !important;
            color: #ffffff !important;
        }

        /* Foco en inputs */
        div[data-testid="stTextInputRootElement"]:focus-within,
        div[data-testid="stNumberInputContainer"]:focus-within,
        div[data-baseweb="select"] > div:focus-within,
        [data-testid="stDateInput"] > div > div:focus-within {
            border-color: #38bdf8 !important;
            box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.24) !important;
        }

        /* ---------------- BOTONES ---------------- */
        [data-testid="stFormSubmitButton"] > button,
        [data-testid="stForm"] button[kind="formSubmit"],
        [data-testid="stForm"] button[kind="secondaryFormSubmit"],
        [data-testid="stForm"] button[kind="primaryFormSubmit"] {
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            font-weight: 700 !important;
            font-size: 13.5px !important;
            border: 1px solid rgba(56, 189, 248, 0.45) !important;
            border-radius: 9px !important;
            padding: 9px 20px !important;
            margin-top: 6px !important;
            box-shadow: 0 4px 14px rgba(0, 110, 224, 0.38) !important;
        }
        [data-testid="stFormSubmitButton"] > button:hover {
            background: linear-gradient(180deg, #1b8ef7 0%, #0078f0 100%) !important;
            transform: translateY(-1px);
        }

        .stButton > button {
            background-color: rgba(255, 255, 255, 0.10) !important;
            color: #ffffff !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            font-size: 13px !important;
        }
        .stButton > button:hover {
            background-color: rgba(56, 189, 248, 0.22) !important;
            border-color: #38bdf8 !important;
        }

        /* ---------------- METRICAS (st.metric) ---------------- */
        [data-testid="stMetric"] {
            background: rgba(15, 38, 84, 0.52) !important;
            border: 1px solid rgba(255, 255, 255, 0.15) !important;
            border-radius: 12px !important;
            padding: 12px 16px !important;
        }
        [data-testid="stMetricLabel"] p {
            color: #cbd5e1 !important;
            font-size: 12px !important;
            font-weight: 600 !important;
        }
        [data-testid="stMetricValue"] {
            color: #ffffff !important;
            font-weight: 800 !important;
        }

        /* ---------------- DATAFRAMES ---------------- */
        [data-testid="stDataFrame"] {
            border-radius: 10px !important;
            overflow: hidden !important;
            border: 1px solid rgba(255, 255, 255, 0.15) !important;
            background: rgba(9, 25, 58, 0.75) !important;
        }

        /* ---------------- ALERTAS ---------------- */
        [data-testid="stAlert"] {
            border-radius: 10px !important;
            border: 1px solid rgba(255, 255, 255, 0.18) !important;
            background: rgba(15, 38, 84, 0.65) !important;
        }
        [data-testid="stAlert"] p {
            color: #f8fafc !important;
        }

        /* ---------------- TARJETAS KPI ALMACÉN ---------------- */
        .alm-kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 12px;
            margin-bottom: 14px;
        }
        .alm-kpi {
            background: rgba(15, 38, 84, 0.55);
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 12px;
            padding: 14px 16px;
            backdrop-filter: blur(10px);
        }
        .alm-kpi-label {
            font-size: 10.5px;
            font-weight: 700;
            color: #cbd5e1;
            text-transform: uppercase;
            letter-spacing: 0.7px;
        }
        .alm-kpi-val {
            font-size: 23px;
            font-weight: 800;
            color: #ffffff;
            margin-top: 3px;
        }
        .alm-kpi-sub {
            font-size: 11.5px;
            color: #94a3b8;
            margin-top: 2px;
        }

        /* Expanders del área principal */
        [data-testid="stAppViewContainer"] div[data-testid="stExpander"] details {
            background: rgba(15, 38, 84, 0.50) !important;
            border: 1px solid rgba(255, 255, 255, 0.15) !important;
            border-radius: 10px !important;
        }
        [data-testid="stAppViewContainer"] div[data-testid="stExpander"] summary {
            color: #ffffff !important;
            font-weight: 600 !important;
        }
    </style>
    """, unsafe_allow_html=True)


def login_dm_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        [data-testid="stSidebar"], [data-testid="collapsedControl"] { display: none !important; }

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
# CONEXIÓN GOOGLE SHEETS + FUNCIONES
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
    if pass_guardado is None or pd.isna(pass_guardado):
        return True
    pass_guardado = str(pass_guardado).strip()
    pass_ingresado = str(pass_ingresado).strip()
    if pass_guardado == "" or pass_guardado.lower() == "nan":
        return True
    if pass_guardado.startswith("sha256$"):
        return hashlib.sha256(pass_ingresado.encode()).hexdigest() == pass_guardado.replace("sha256$", "")
    return pass_ingresado == pass_guardado


def convertir_numero_seguro(valor, defecto=0.0):
    try:
        if valor is None or pd.isna(valor):
            return defecto
        return float(valor)
    except Exception:
        return defecto


# =========================================================================
# GENERACIÓN DE DATOS DASHBOARD PMO
# =========================================================================
def generar_datos_dashboard(_libro, proyecto, es_portafolio):
    df_proy = leer_tabla(_libro, "Maestro_Proyectos")
    df_rs = leer_tabla(_libro, "RS_Campo")

    if not df_proy.empty and "Nombre_Proyecto" in df_proy.columns:
        df_b = df_proy.copy()
        df_b["Proyecto"] = df_b["Nombre_Proyecto"].astype(str)
        for col in ["SPI", "CPI", "Presupuesto"]:
            defecto = 10000.0 if col == "Presupuesto" else 1.0
            if col in df_b.columns:
                df_b[col] = pd.to_numeric(df_b[col], errors="coerce").fillna(defecto)
            else:
                df_b[col] = defecto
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

    if not df_proy.empty and "Avance_Plan" in df_proy.columns and "Avance_Real" in df_proy.columns:
        if not es_portafolio:
            f = df_proy[df_proy["Nombre_Proyecto"].astype(str).str.strip().str.lower() == str(proyecto).strip().lower()]
            fila = f.iloc[0] if not f.empty else df_proy.iloc[0]
        else:
            fila = df_proy.iloc[0]
        ap = convertir_numero_seguro(fila.get("Avance_Plan", 100), 100.0)
        ar = convertir_numero_seguro(fila.get("Avance_Real", 80), 80.0)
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
# GRÁFICO DE BARRAS OSCURO (GLASSMORPHISM)
# =========================================================================
def render_barras_svg(titulo, datos_pares, color="#38bdf8"):
    max_val = max([v for _, v in datos_pares], default=1) or 1
    filas_html = ""
    for etiqueta, valor in datos_pares:
        pct = int((valor / max_val) * 100) if max_val > 0 else 0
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
# INICIO DE APP
# =========================================================================
try:
    libro = conectar_google()
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = (
        df_proyectos["Nombre_Proyecto"].dropna().astype(str).tolist()
        if not df_proyectos.empty and "Nombre_Proyecto" in df_proyectos.columns
        else []
    )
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
                            rol_detectado = str(fila.get(col_rol, "Campo")).strip()
                            rol_norm = normalizar_rol(rol_detectado)

                            if rol_norm == "logistica":
                                pagina_inicial = "log_cs"
                            elif rol_norm == "campo":
                                pagina_inicial = "plan_rs"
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
            st.session_state.pagina_actual = "log_cs"
        elif es_campo:
            st.session_state.pagina_actual = "plan_rs"
        else:
            st.session_state.pagina_actual = "Home"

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
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", opciones_selector)
    elif es_logistica:
        opciones_log = ["📦 Todas las Obras"] + (lista_todos_proyectos if lista_todos_proyectos else ["Obra General"])
        proyecto_global = st.sidebar.selectbox("Obra / Centro de Costo", opciones_log)
    else:
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        opciones_selector = [match[0]] if match else [proyecto_asignado or "Obra General"]
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", opciones_selector)

    if st.sidebar.button("🔄 Actualizar Datos", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.sidebar.markdown('<div class="sb-section-label">Navegación</div>', unsafe_allow_html=True)

    def menu_boton(label, key, target_page):
        if st.sidebar.button(
            label,
            key=key,
            use_container_width=True,
            type="primary" if st.session_state.pagina_actual == target_page else "secondary"
        ):
            st.session_state.pagina_actual = target_page
            st.rerun()

    if es_pmo:
        menu_boton("🏠 Inicio / Tablero", "btn_home_pmo", "Home")
        with st.sidebar.expander("ADMINISTRACION", expanded=True):
            menu_boton("Carga de Excel (ETL)", "btn_carga", "admin_carga")
        with st.sidebar.expander("ALMACEN Y COMPRAS", expanded=True):
            menu_boton("Panel de Almacén (LOG)", "btn_log_pmo", "log_cs")

    elif es_campo:
        with st.sidebar.expander("LLENADO DE CAMPO", expanded=True):
            menu_boton("Reporte Diario (RS)", "btn_rs_campo", "plan_rs")
            menu_boton("Tareo (TH)", "btn_th_campo", "plan_th")

    elif es_logistica:
        with st.sidebar.expander("ALMACEN Y COMPRAS", expanded=True):
            menu_boton("Panel de Almacén", "btn_log_main", "log_cs")

    st.sidebar.markdown("<div style='margin-top: 10px;'></div>", unsafe_allow_html=True)
    if st.sidebar.button("Cerrar Sesión", use_container_width=True):
        del st.session_state.usuario
        st.session_state.pagina_actual = "Home"
        st.rerun()

    # ---------------- TOPBAR + CABECERA ----------------
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")
    iniciales = "".join([p[0].upper() for p in nombre_actual.split()[:2]]) if nombre_actual else "US"

    mapa_titulos = {
        "Home": ("Tablero Ejecutivo", "Control de cartera inmobiliaria y avance de obras"),
        "admin_carga": ("Carga de Excel (ETL)", "Importación y actualización de tablas maestras"),
        "plan_rs": ("Reporte Diario (RS)", "Registro de avance en campo y cálculo de PPC"),
        "plan_th": ("Tareo (TH)", "Control de horas hombre y productividad ISP"),
        "log_cs": ("Almacén, Compras y Stock", "Registro operativo, estatus con gráficos y control de inventario")
    }
    titulo_vista, subtitulo_vista = mapa_titulos.get(pagina, ("Integra PMO", "Plataforma de ejecución de obras"))

    st.markdown(f"""
        <div class="app-topbar">
            <div class="app-topbar-left">
                <span class="app-module-pill">INTEGRA PMO</span>
                <span class="app-tab-active">{'ALMACÉN Y LOGÍSTICA' if es_logistica else 'EJECUCIÓN DE OBRAS'}</span>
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
    # VISTA 1: HOME / TABLERO PMO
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
    # VISTA 2: REPORTE DIARIO (RS)
    # =========================================================================
    elif pagina == "plan_rs":
        st.markdown("### 📋 Reporte Diario / Semanal de Campo (RS)")
        df_rs = leer_tabla(libro, "RS_Campo")

        if not df_rs.empty and "Cumplio" in df_rs.columns:
            df_filtro = df_rs if es_portafolio else df_rs[df_rs["Proyecto"].astype(str).str.strip() == proyecto_global]
            total = len(df_filtro)
            si = df_filtro["Cumplio"].astype(str).str.strip().str.lower().isin(["si", "sí", "1", "true"]).sum()
            ppc = round((si / total) * 100, 1) if total > 0 else 0.0
        else:
            ppc, total = 0.0, 0

        c1, c2, c3 = st.columns(3)
        c1.metric("PPC Acumulado", f"{ppc:.1f} %")
        c2.metric("Registros", total)
        c3.metric("Proyecto Activo", proyecto_global)

        with st.form("form_rs"):
            st.markdown("**Nuevo registro de campo**")
            col1, col2, col3 = st.columns(3)
            f_fecha = col1.date_input("Fecha", value=date.today())
            f_proyecto = col2.text_input("Proyecto", value=proyecto_asignado or proyecto_global)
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
                        "Fecha": str(f_fecha), "Proyecto": f_proyecto or proyecto_global, "Frente": f_frente,
                        "Partida": f_partida, "Avance_Plan": f_av_plan, "Avance_Real": f_av_real,
                        "Cumplio": f_cumplio, "Causa": "" if f_causa == "Ninguna" else f_causa,
                        "Responsable": f_resp, "Comentario": f_coment, "Registrado_Por": email_actual or nombre_actual
                    })
                    st.cache_data.clear()
                    st.success("✅ Reporte RS guardado.")
                    st.rerun()

        st.markdown("#### Historial reciente RS")
        if not df_rs.empty:
            st.dataframe(df_rs.tail(20), use_container_width=True)

    # =========================================================================
    # VISTA 3: TAREO (TH)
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
        c3.metric("ISP", f"{isp:.2f}")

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

            if st.form_submit_button("Guardar Tareo TH"):
                agregar_registro(libro, "TH_Tareo", {
                    "Fecha": str(t_fecha), "Proyecto": t_proyecto or proyecto_global, "Frente": t_frente,
                    "Categoria": t_cat, "HH_Plan": t_hhp, "HH_Real": t_hhr, "Costo_HH": t_costo,
                    "Comentario": t_obs, "Registrado_Por": email_actual or nombre_actual
                })
                st.cache_data.clear()
                st.success("✅ Tareo TH guardado.")
                st.rerun()

        st.markdown("#### Historial reciente TH")
        if not df_th.empty:
            st.dataframe(df_th.tail(20), use_container_width=True)

    # =========================================================================
    # VISTA 4: ALMACÉN, COMPRAS Y STOCK
    # =========================================================================
    elif pagina == "log_cs":
        df_cs = leer_tabla(libro, "CS_Compras")
        df_stock = leer_tabla(libro, "Inventario_Stock")
        df_mov = leer_tabla(libro, "CS_Movimientos")

        if not es_portafolio and proyecto_global not in ["📦 Todas las Obras", "Portafolio"]:
            if not df_cs.empty and "Proyecto" in df_cs.columns:
                df_cs_f = df_cs[df_cs["Proyecto"].astype(str).str.strip() == proyecto_global]
            else:
                df_cs_f = df_cs
        else:
            df_cs_f = df_cs

        tab_reg, tab_est, tab_stock = st.tabs([
            "📝 1. Registro de Compras / Requerimientos",
            "📊 2. Estatus y Gráficos",
            "📦 3. Control de Stocks"
        ])

        # ---------------------------------------------------------------------
        # PESTAÑA 1: REGISTRO
        # ---------------------------------------------------------------------
        with tab_reg:
            st.markdown("#### 📝 Registro de Pedido / Requerimiento de Almacén")

            proy_base = ""
            for cand in [proyecto_asignado, proyecto_global]:
                txt = str(cand or "").strip()
                if txt and not any(k in txt.lower() for k in ["portafolio", "todas las obras", "sin proyecto"]):
                    proy_base = txt
                    break

            with st.form("form_cs_reg"):
                col1, col2, col3 = st.columns(3)
                c_fecha = col1.date_input("Fecha", value=date.today())
                c_proy = col2.text_input("Proyecto / Obra", value=proy_base, placeholder="Ej. Edificio Almare")
                c_cod = col3.text_input("Código Requerimiento", placeholder="Ej. REQ-001")

                col4, col5, col6, col7 = st.columns([2.2, 1.3, 1.2, 1.0])
                c_desc = col4.text_input("Descripción del material o servicio", placeholder="Ej. Cemento Portland Tipo I")
                c_cat = col5.selectbox("Categoría", ["Acero", "Concreto", "Agregados", "Acabados", "Instalaciones", "Servicios", "Seguridad", "Otros"])
                c_cant = col6.number_input("Cantidad", min_value=0.0, value=1.0, step=1.0)
                c_unid = col7.selectbox("Unidad", ["und", "m³", "m²", "kg", "tn", "bolsa", "glb"])

                col8, col9, col10, col11 = st.columns(4)
                c_mp = col8.number_input("Monto Presupuestado (S/)", min_value=0.0, value=0.0, step=100.0)
                c_mr = col9.number_input("Monto Real (S/)", min_value=0.0, value=0.0, step=100.0)
                c_prov = col10.text_input("Proveedor", placeholder="Razón social")
                c_est = col11.selectbox("Estado", ["Pendiente", "Cotizado", "Aprobado", "Comprado", "Recibido", "Observado"])

                c_coment = st.text_input("Comentario / Observación", placeholder="Detalle adicional")
                guardar_cs = st.form_submit_button("Guardar Registro")

                if guardar_cs:
                    if not c_desc.strip():
                        st.warning("Ingresa la descripción del material/servicio.")
                    else:
                        agregar_registro(libro, "CS_Compras", {
                            "Fecha": str(c_fecha),
                            "Proyecto": c_proy or "General",
                            "Codigo_Req": c_cod or f"REQ-{datetime.now().strftime('%H%M%S')}",
                            "Descripcion": c_desc,
                            "Categoria": c_cat,
                            "Cantidad": c_cant,
                            "Unidad": c_unid,
                            "Monto_Presupuestado": c_mp,
                            "Monto_Real": c_mr,
                            "Estado": c_est,
                            "Proveedor": c_prov,
                            "Registrado_Por": email_actual or nombre_actual,
                            "Comentario": c_coment
                        })
                        st.cache_data.clear()
                        st.success("✅ Registro guardado en CS_Compras.")
                        st.rerun()

            st.markdown("#### Últimos registros ingresados")
            if not df_cs_f.empty:
                cols_vista = [c for c in ["Fecha", "Proyecto", "Codigo_Req", "Descripcion", "Categoria", "Cantidad", "Unidad", "Estado", "Monto_Presupuestado", "Monto_Real", "Proveedor", "Registrado_Por"] if c in df_cs_f.columns]
                st.dataframe(df_cs_f[cols_vista].tail(25), use_container_width=True)
            else:
                st.info("Aún no hay requerimientos registrados en CS_Compras.")

        # ---------------------------------------------------------------------
        # PESTAÑA 2: ESTATUS Y GRÁFICOS
        # ---------------------------------------------------------------------
        with tab_est:
            if df_cs_f.empty:
                st.info("Registra compras o requerimientos en la pestaña 1 para visualizar los gráficos de estatus.")
            else:
                mp = pd.to_numeric(df_cs_f.get("Monto_Presupuestado", 0), errors="coerce").fillna(0).sum()
                mr = pd.to_numeric(df_cs_f.get("Monto_Real", 0), errors="coerce").fillna(0).sum()
                total_req = len(df_cs_f)

                estados_serie = df_cs_f["Estado"].astype(str).str.strip() if "Estado" in df_cs_f.columns else pd.Series(dtype=str)
                cerrados = estados_serie.isin(["Comprado", "Recibido"]).sum()
                pendientes = total_req - cerrados
                avance_pct = round((cerrados / total_req) * 100, 1) if total_req > 0 else 0.0
                desv_pct = round(((mr - mp) / mp) * 100, 1) if mp > 0 else 0.0
                desv_color = "#f87171" if desv_pct > 0 else "#4ade80"

                st.markdown(f"""
                    <div class="alm-kpi-grid">
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Total Requerimientos</div>
                            <div class="alm-kpi-val">{total_req}</div>
                            <div class="alm-kpi-sub">{pendientes} en proceso · {cerrados} atendidos</div>
                        </div>
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Presupuestado</div>
                            <div class="alm-kpi-val">S/ {mp:,.2f}</div>
                            <div class="alm-kpi-sub">Monto estimado inicial</div>
                        </div>
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Real Comprado</div>
                            <div class="alm-kpi-val">S/ {mr:,.2f}</div>
                            <div class="alm-kpi-sub" style="color:{desv_color};font-weight:700;">Desviación: {desv_pct:+.1f}%</div>
                        </div>
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Atención de Pedidos</div>
                            <div class="alm-kpi-val">{avance_pct:.1f}%</div>
                            <div class="alm-kpi-sub">Comprado / Recibido</div>
                        </div>
                    </div>
                """, unsafe_allow_html=True)

                col_g1, col_g2 = st.columns(2)

                with col_g1:
                    conteo_estados = estados_serie.value_counts().to_dict()
                    pares_estado = list(conteo_estados.items())
                    render_barras_svg("📌 Requerimientos por Estado", pares_estado, color="#38bdf8")

                with col_g2:
                    if "Categoria" in df_cs_f.columns:
                        df_cat = df_cs_f.copy()
                        df_cat["Monto_Real_Num"] = pd.to_numeric(df_cat.get("Monto_Real", 0), errors="coerce").fillna(0)
                        agrup = df_cat.groupby("Categoria")["Monto_Real_Num"].sum().sort_values(ascending=False)
                        pares_cat = [(str(k), float(v)) for k, v in agrup.items()]
                    else:
                        pares_cat = []
                    render_barras_svg("💰 Gasto Real por Categoría (S/)", pares_cat, color="#2dd4bf")

                st.markdown("#### Detalle de estatus por requerimiento")
                cols_est = [c for c in ["Codigo_Req", "Proyecto", "Descripcion", "Categoria", "Cantidad", "Unidad", "Estado", "Monto_Presupuestado", "Monto_Real", "Proveedor", "Fecha"] if c in df_cs_f.columns]
                st.dataframe(df_cs_f[cols_est].tail(30), use_container_width=True)

        # ---------------------------------------------------------------------
        # PESTAÑA 3: CONTROL DE STOCKS
        # ---------------------------------------------------------------------
        with tab_stock:
            st.markdown("#### 📦 Control de Inventario y Stock Mínimo")
            col_form1, col_form2 = st.columns(2)

            with col_form1:
                with st.form("form_stock_item"):
                    st.markdown("**1) Registrar / Actualizar Material en Catálogo**")
                    s1, s2 = st.columns(2)
                    st_cod = s1.text_input("Código", placeholder="Ej. MAT-001")
                    st_cat = s2.selectbox("Categoría", ["Acero", "Concreto", "Agregados", "Acabados", "Instalaciones", "Seguridad", "Otros"])
                    st_mat = st.text_input("Material / Descripción", placeholder="Ej. Fierro corrugado 1/2\"")
                    s3, s4, s5 = st.columns(3)
                    st_unid = s3.selectbox("Unidad", ["und", "m³", "m²", "kg", "tn", "bolsa"])
                    st_act = s4.number_input("Stock Actual", min_value=0.0, value=0.0, step=1.0)
                    st_min = s5.number_input("Stock Mínimo Alerta", min_value=0.0, value=10.0, step=1.0)
                    st_ubic = st.text_input("Ubicación en Almacén", placeholder="Ej. Pasillo A-1")

                    if st.form_submit_button("Guardar en Inventario"):
                        if not st_mat.strip():
                            st.warning("Ingresa el nombre del material.")
                        else:
                            estado_st = "Agotado" if st_act <= 0 else ("Stock Bajo" if st_act <= st_min else "OK")
                            agregar_registro(libro, "Inventario_Stock", {
                                "Codigo": st_cod or f"MAT-{datetime.now().strftime('%H%M%S')}",
                                "Material": st_mat,
                                "Categoria": st_cat,
                                "Unidad": st_unid,
                                "Stock_Actual": st_act,
                                "Stock_Minimo": st_min,
                                "Ubicacion": st_ubic,
                                "Ultima_Actualizacion": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "Estado": estado_st
                            })
                            st.cache_data.clear()
                            st.success("✅ Material registrado en Inventario_Stock.")
                            st.rerun()

            with col_form2:
                with st.form("form_stock_mov"):
                    st.markdown("**2) Registrar Movimiento (Entrada / Salida)**")
                    m1, m2 = st.columns(2)
                    m_cod = m1.text_input("Código o Material existente", placeholder="Ej. MAT-001")
                    m_tipo = m2.selectbox("Tipo Movimiento", ["Entrada", "Salida"])
                    m3, m4 = st.columns(2)
                    m_cant = m3.number_input("Cantidad a mover", min_value=0.1, value=1.0, step=1.0)
                    m_proy = m4.text_input("Obra destino / origen", value=proy_base or "General")
                    m_resp = st.text_input("Responsable / Solicitante", value=nombre_actual)
                    m_obs = st.text_input("Observación", placeholder="Guía, vale de salida, etc.")

                    if st.form_submit_button("Registrar Movimiento"):
                        if not m_cod.strip():
                            st.warning("Ingresa el código o nombre del material.")
                        else:
                            agregar_registro(libro, "CS_Movimientos", {
                                "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                "Codigo": m_cod,
                                "Material": m_cod,
                                "Tipo_Movimiento": m_tipo,
                                "Cantidad": m_cant,
                                "Unidad": "und",
                                "Proyecto": m_proy,
                                "Responsable": m_resp,
                                "Observacion": m_obs
                            })
                            st.cache_data.clear()
                            st.success("✅ Movimiento registrado en CS_Movimientos.")
                            st.rerun()

            st.markdown("#### Estado actual del inventario")
            if not df_stock.empty:
                df_st = df_stock.copy()
                df_st["Stock_Actual_Num"] = pd.to_numeric(df_st.get("Stock_Actual", 0), errors="coerce").fillna(0)
                df_st["Stock_Minimo_Num"] = pd.to_numeric(df_st.get("Stock_Minimo", 0), errors="coerce").fillna(0)

                total_skus = len(df_st)
                bajos = df_st[df_st["Stock_Actual_Num"] <= df_st["Stock_Minimo_Num"]].shape[0]
                agotados = df_st[df_st["Stock_Actual_Num"] <= 0].shape[0]
                ok = total_skus - bajos

                st.markdown(f"""
                    <div class="alm-kpi-grid">
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Total Materiales</div>
                            <div class="alm-kpi-val">{total_skus}</div>
                            <div class="alm-kpi-sub">SKUs registrados</div>
                        </div>
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Stock Saludable (OK)</div>
                            <div class="alm-kpi-val" style="color:#4ade80;">{ok}</div>
                            <div class="alm-kpi-sub">Por encima del mínimo</div>
                        </div>
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Alertas Stock Bajo</div>
                            <div class="alm-kpi-val" style="color:#fbbf24;">{max(0, bajos - agotados)}</div>
                            <div class="alm-kpi-sub">Reponer pronto</div>
                        </div>
                        <div class="alm-kpi">
                            <div class="alm-kpi-label">Agotados</div>
                            <div class="alm-kpi-val" style="color:#f87171;">{agotados}</div>
                            <div class="alm-kpi-sub">Stock = 0</div>
                        </div>
                    </div>
                """, unsafe_allow_html=True)

                pares_stock = [
                    (f"{r.get('Material', r.get('Codigo', ''))} ({r.get('Unidad', '')})", float(r["Stock_Actual_Num"]))
                    for _, r in df_st.head(8).iterrows()
                ]
                render_barras_svg("📊 Top Materiales por Stock Actual", pares_stock, color="#60a5fa")

                st.markdown("#### Tabla de Inventario")
                cols_st = [c for c in ["Codigo", "Material", "Categoria", "Unidad", "Stock_Actual", "Stock_Minimo", "Ubicacion", "Estado", "Ultima_Actualizacion"] if c in df_st.columns]
                st.dataframe(df_st[cols_st], use_container_width=True)
            else:
                st.info("Aún no hay materiales en Inventario_Stock. Usa el formulario superior para agregar el primer SKU.")

            st.markdown("#### Últimos movimientos de almacén")
            if not df_mov.empty:
                st.dataframe(df_mov.tail(15), use_container_width=True)

    # =========================================================================
    # VISTA 5: ADMINISTRACIÓN / ETL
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
