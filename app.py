import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, datetime, timedelta
import json, base64, io, hashlib, unicodedata
from PIL import Image
import streamlit.components.v1 as components

# =========================================================================
# CONFIGURACIÓN INICIAL
# =========================================================================
st.set_page_config(page_title="INTEGRA PMO | SEMBRA", layout="wide", page_icon="🏗️", initial_sidebar_state="expanded")

DOMINIO_CORREO = "@sembra.com"
CORREO_SOPORTE = "sistemas@sembra.com"
TITULO_SISTEMA = "GESTIÓN DE EJECUCIÓN DE OBRAS"
SHEET_ID = "1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8"

HOJAS_REQUERIDAS = {
    "Maestro_Proyectos": ["Nombre_Proyecto", "Presupuesto", "SPI", "CPI", "Avance_Plan", "Avance_Real", "EAC", "IP", "PPC"],
    "Usuarios_Roles": ["Email", "Nombre", "Rol", "Proyecto_Asignado", "Contrasena"],
    "Insumos_Proyecto": ["Proyecto", "Fase", "Codigo", "Material", "Categoria", "Unidad", "Metrado", "Ppto_Unitario_Base", "Ppto_Base", "Meta_Unidad", "Meta_Total", "Stock_Minimo", "Registrado_Por", "Fecha_Carga"],
    "RS_Campo": ["Fecha", "Semana", "Proyecto", "Fase", "Frente", "Piso_Sector", "Partida", "Unidad", "Metrado_Plan", "Metrado_Real", "Avance_Plan", "Avance_Real", "Cumplio", "Causa", "Cuadrilla", "Responsable", "Comentario", "Registrado_Por", "Estado_Validacion", "Validado_Por", "Fecha_Validacion", "Comentario_Validacion"],
    "Restricciones_Produccion": ["Fecha_Registro", "Proyecto", "Fase", "Frente", "Partida", "Tipo_Restriccion", "Descripcion", "Responsable_Liberacion", "Fecha_Compromiso", "Estado", "Impacto_Dias", "Registrado_Por"],
    "TH_Tareo": ["Fecha", "Proyecto", "Fase", "Frente", "Categoria", "HH_Plan", "HH_Real", "Costo_HH", "Comentario", "Registrado_Por", "Estado_Validacion", "Validado_Por", "Fecha_Validacion", "Comentario_Validacion"],
    "CS_Compras": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Descripcion", "Categoria", "Cantidad", "Unidad", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por", "Comentario"],
    "Inventario_Stock": ["Codigo", "Material", "Categoria", "Fase", "Unidad", "Stock_Actual", "Stock_Minimo", "Costo_Unitario", "Ubicacion", "Ultima_Actualizacion", "Estado"],
    "CS_Movimientos": ["Fecha", "Proyecto", "Fase", "Codigo", "Material", "Tipo_Movimiento", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total", "Proyecto_Destino", "Documento_Ref", "Responsable", "Observacion"],
    "CS_Recepciones": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Material", "Cant_Pedida", "Cant_Recibida", "Conformidad", "Guia_Factura", "Responsable", "Observacion"],
    "ETL_Logs": ["Fecha_Hora", "Usuario", "Hoja", "Modo", "Filas", "Estado"]
}

HOJAS_CANDIDATAS_FASES = ["Fases_Proyecto", "Maestro_Fases", "Plan_Fases", "Fases", "Planificacion_Fases", "EDT_Fases", "Cronograma_Fases"]
COLUMNAS_FASES = ["Proyecto", "Fase", "Orden", "Peso_Pct", "Presupuesto_Fase", "Ingreso_Fase", "Avance_Plan", "Avance_Real", "Responsable", "Estado"]
ROLES_CAMPO = ["campo", "capataz"]

def normalizar_texto(txt):
    if txt is None: return ""
    s = str(txt).strip().lower()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return s.replace(" ", "_").replace("-", "_")

def normalizar_rol(rol): return normalizar_texto(rol)

def convertir_numero_seguro(valor, defecto=0.0):
    try:
        if valor is None or pd.isna(valor): return defecto
        txt = str(valor).replace(",", "").replace("S/", "").replace("%", "").strip()
        return float(txt) if txt != "" else defecto
    except Exception:
        return defecto

# =========================================================================
# CSS PLATAFORMA + FLECHA/BOTÓN MENÚ SIEMPRE VISIBLE
# =========================================================================
def local_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        *, *::before, *::after { box-sizing: border-box !important; }
        html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }

        header[data-testid="stHeader"] {
            display: block !important;
            visibility: visible !important;
            background: transparent !important;
            height: 2.6rem !important;
            pointer-events: auto !important;
            z-index: 9999999 !important;
        }
        #MainMenu, footer, [data-testid="stDecoration"], [data-testid="stStatusWidget"], [data-testid="manage-app-button"] {
            display: none !important;
        }

        [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"],
        [data-testid="stExpandSidebarButton"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            pointer-events: auto !important;
            position: fixed !important;
            top: 14px !important;
            left: 14px !important;
            z-index: 9999999 !important;
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            border: 1px solid rgba(255,255,255,0.45) !important;
            border-radius: 9px !important;
            padding: 6px 12px !important;
            box-shadow: 0 4px 14px rgba(0,0,0,0.45) !important;
            cursor: pointer !important;
        }
        [data-testid="stSidebarCollapsedControl"] button,
        [data-testid="collapsedControl"] button,
        [data-testid="stExpandSidebarButton"] button {
            background: transparent !important; color: #ffffff !important;
            border: none !important; padding: 0 !important; margin: 0 !important;
            display: flex !important; align-items: center !important; justify-content: center !important;
        }
        [data-testid="stSidebarCollapsedControl"] svg,
        [data-testid="collapsedControl"] svg,
        [data-testid="stExpandSidebarButton"] svg {
            fill: #ffffff !important; color: #ffffff !important; width: 18px !important; height: 18px !important;
        }
        [data-testid="stSidebarCollapsedControl"]::after,
        [data-testid="collapsedControl"]::after,
        [data-testid="stExpandSidebarButton"]::after {
            content: "Menú"; color: #ffffff !important; font-size: 13px !important; font-weight: 700 !important; margin-left: 6px !important;
        }

        [data-testid="stAppViewContainer"] {
            background: radial-gradient(circle at 50% 25%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important;
            color: #f8fafc !important;
        }
        [data-testid="stAppViewContainer"]::before {
            content: ""; position: fixed; inset: 0;
            background-image: linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px);
            background-size: 64px 64px;
            mask-image: radial-gradient(circle at center, black 35%, transparent 90%);
            pointer-events: none; z-index: 0;
        }
        .block-container { padding: 0.8rem 1.4rem 3.5rem 1.4rem !important; max-width: 100% !important; position: relative; z-index: 1; }
        iframe { width: 100% !important; border: none; border-radius: 12px; }

        [data-testid="stAppViewContainer"] .main h1, [data-testid="stAppViewContainer"] .main h2, [data-testid="stAppViewContainer"] .main h3,
        [data-testid="stAppViewContainer"] .main h4, [data-testid="stAppViewContainer"] .main p, [data-testid="stAppViewContainer"] .main span,
        [data-testid="stAppViewContainer"] .main label { color: #f1f5f9 !important; }

        [data-testid="stSidebar"] {
            background-color: #091326 !important;
            border-right: 1px solid rgba(255,255,255,0.10) !important;
            width: 265px !important; min-width: 265px !important;
            visibility: visible !important;
        }
        [data-testid="stSidebar"] * { color: #e2e8f0 !important; }
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"], [data-testid="stSidebar"] button[kind="header"] {
            display: flex !important; visibility: visible !important; opacity: 1 !important; color: #ffffff !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg, [data-testid="stSidebar"] button[kind="header"] svg {
            fill: #ffffff !important; color: #ffffff !important;
        }

        .sb-logo-wrap { display: flex; align-items: center; padding: 2px 4px 12px 4px; border-bottom: 1px solid rgba(255,255,255,0.10); margin-bottom: 10px; }
        .sb-logo { height: 38px !important; width: auto !important; max-width: 150px !important; object-fit: contain !important; }
        .sb-section-label { font-size: 10px !important; font-weight: 700 !important; letter-spacing: 1.3px !important; text-transform: uppercase !important; color: #94a3b8 !important; margin: 10px 0 4px 4px; }
        .sb-pills { display: flex; gap: 6px; margin: 4px 0 10px 0; }
        .sb-pill { flex: 1; text-align: center; font-size: 10.5px !important; font-weight: 700 !important; padding: 4px 6px; border-radius: 6px; background: rgba(255,255,255,0.06); color: #94a3b8 !important; border: 1px solid rgba(255,255,255,0.12); }
        .sb-pill.active { background: #0284c7 !important; color: #ffffff !important; border-color: #38bdf8 !important; }
        .sb-user-card { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12); border-radius: 9px; padding: 8px 10px; margin-bottom: 8px; }
        .sb-user-name { font-size: 12.5px; font-weight: 700; color: #ffffff !important; }
        .sb-user-role { font-size: 10.5px; color: #94a3b8 !important; }

        [data-testid="stSidebar"] div[data-baseweb="select"] > div { background-color: rgba(255,255,255,0.07) !important; border: 1px solid rgba(255,255,255,0.16) !important; border-radius: 8px !important; color: #f8fafc !important; font-size: 12px !important; font-weight: 600 !important; }
        [data-testid="stSidebar"] label { font-size: 10.5px !important; font-weight: 600 !important; color: #94a3b8 !important; text-transform: uppercase; letter-spacing: 0.8px; }
        [data-testid="stSidebar"] .stButton > button { width: 100% !important; background-color: rgba(255,255,255,0.06) !important; color: #e2e8f0 !important; border: 1px solid rgba(255,255,255,0.12) !important; border-radius: 7px !important; padding: 6px 10px !important; font-size: 12px !important; font-weight: 500 !important; text-align: left !important; justify-content: flex-start !important; margin-bottom: 2px !important; }
        [data-testid="stSidebar"] .stButton > button:hover { background-color: rgba(56,189,248,0.18) !important; color: #ffffff !important; border-color: #38bdf8 !important; }
        [data-testid="stSidebar"] button[kind="primary"] { background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important; color: #ffffff !important; border-color: #38bdf8 !important; font-weight: 700 !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; box-shadow: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary { background-color: transparent !important; color: #94a3b8 !important; border: none !important; font-size: 10.5px !important; font-weight: 700 !important; letter-spacing: 1.1px !important; text-transform: uppercase !important; padding: 4px 2px !important; }

        .app-topbar { background: rgba(8,19,38,0.92); color: #ffffff; border: 1px solid rgba(255,255,255,0.14); border-radius: 10px; padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; box-shadow: 0 6px 20px rgba(0,0,0,0.28); }
        .app-topbar-left { display: flex; align-items: center; gap: 12px; }
        .app-module-pill { background: #0b84f3; color: #ffffff; font-size: 10.5px; font-weight: 700; padding: 3px 9px; border-radius: 5px; text-transform: uppercase; }
        .app-tab-active { color: #ffffff; font-size: 12px; font-weight: 700; border-bottom: 2px solid #f59e0b; padding-bottom: 3px; }
        .app-topbar-right { display: flex; align-items: center; gap: 10px; }
        .app-project-chip { background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.16); color: #f8fafc; font-size: 11.5px; font-weight: 600; padding: 4px 10px; border-radius: 6px; }
        .app-user-chip { display: flex; align-items: center; gap: 8px; background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; padding: 4px 10px 4px 5px; }
        .app-user-avatar { width: 25px; height: 25px; border-radius: 50%; background: #0b84f3; color: #ffffff; font-size: 10.5px; font-weight: 800; display: flex; align-items: center; justify-content: center; }
        .app-user-meta { line-height: 1.1; }
        .app-user-meta strong { display: block; font-size: 11.5px; color: #ffffff; }
        .app-user-meta span { font-size: 9.5px; color: #cbd5e1; text-transform: uppercase; }

        .page-strip { background: rgba(34,72,136,0.42); border: 1px solid rgba(255,255,255,0.16); border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; display: flex; align-items: center; justify-content: space-between; backdrop-filter: blur(10px); }
        .page-breadcrumb { font-size: 11px; color: #cbd5e1; }
        .page-breadcrumb b { color: #38bdf8; }
        .page-title { font-size: 19px; font-weight: 800; color: #ffffff; margin: 2px 0 0 0; }
        .page-subtitle { font-size: 12px; color: #e2e8f0; }

        [data-baseweb="tab-list"] { background-color: rgba(15,38,84,0.45) !important; border: 1px solid rgba(255,255,255,0.15) !important; border-radius: 10px !important; padding: 4px 8px !important; gap: 6px !important; margin-bottom: 14px !important; }
        [data-baseweb="tab"] { color: #cbd5e1 !important; font-weight: 600 !important; font-size: 13px !important; }
        [data-baseweb="tab"][aria-selected="true"] { color: #ffffff !important; font-weight: 700 !important; background-color: rgba(11,132,243,0.28) !important; }
        [data-baseweb="tab-highlight"] { background-color: #38bdf8 !important; }
        [data-baseweb="tab-border"] { background-color: transparent !important; }

        div[data-testid="stForm"] { background: rgba(15,38,84,0.55) !important; padding: 20px 22px !important; border-radius: 16px !important; border: 1px solid rgba(255,255,255,0.16) !important; backdrop-filter: blur(14px); box-shadow: 0 16px 36px rgba(0,0,0,0.28) !important; }
        div[data-testid="stTextInputRootElement"], div[data-testid="stNumberInputContainer"], div[data-baseweb="input"], div[data-baseweb="base-input"], div[data-baseweb="select"] > div, [data-testid="stDateInput"] > div > div {
            background-color: rgba(255,255,255,0.08) !important; border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 9px !important; color: #ffffff !important; box-shadow: none !important;
        }
        [data-testid="stAppViewContainer"] input, [data-testid="stAppViewContainer"] textarea { background-color: transparent !important; color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; font-size: 14px !important; }
        [data-testid="stAppViewContainer"] input::placeholder { color: rgba(255,255,255,0.55) !important; -webkit-text-fill-color: rgba(255,255,255,0.55) !important; }
        div[data-baseweb="select"] svg, [data-testid="stDateInput"] svg { fill: #e2e8f0 !important; }
        div[data-baseweb="popover"], div[data-baseweb="popover"] ul, div[data-baseweb="popover"] li, div[data-baseweb="menu"] { background-color: #0d2b61 !important; color: #ffffff !important; }
        div[data-baseweb="popover"] li:hover, div[data-baseweb="popover"] li[aria-selected="true"] { background-color: #17458f !important; color: #ffffff !important; }

        [data-testid="stFormSubmitButton"] > button, [data-testid="stForm"] button[kind="formSubmit"], [data-testid="stForm"] button[kind="secondaryFormSubmit"] {
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important; color: #ffffff !important; -webkit-text-fill-color: #ffffff !important;
            font-weight: 700 !important; font-size: 13.5px !important; border: 1px solid rgba(56,189,248,0.45) !important; border-radius: 9px !important;
            padding: 9px 20px !important; margin-top: 6px !important; box-shadow: 0 4px 14px rgba(0,110,224,0.38) !important;
        }
        .stButton > button { background-color: rgba(255,255,255,0.10) !important; color: #ffffff !important; border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 8px !important; font-weight: 600 !important; font-size: 13px !important; }
        [data-testid="stDownloadButton"] > button { background: linear-gradient(180deg, #0f766e 0%, #115e59 100%) !important; color: #ffffff !important; border: 1px solid rgba(45,212,191,0.45) !important; border-radius: 9px !important; font-weight: 700 !important; font-size: 13px !important; }
        [data-testid="stMetric"] { background: rgba(15,38,84,0.52) !important; border: 1px solid rgba(255,255,255,0.15) !important; border-radius: 12px !important; padding: 12px 16px !important; }
        [data-testid="stMetricLabel"] p { color: #cbd5e1 !important; font-size: 12px !important; }
        [data-testid="stMetricValue"] { color: #ffffff !important; font-weight: 800 !important; }
        [data-testid="stDataFrame"] { border-radius: 10px !important; border: 1px solid rgba(255,255,255,0.15) !important; background: rgba(9,25,58,0.75) !important; }
        [data-testid="stAlert"] { border-radius: 10px !important; border: 1px solid rgba(255,255,255,0.18) !important; background: rgba(15,38,84,0.65) !important; }

        .alm-kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }
        .alm-kpi { background: rgba(15,38,84,0.55); border: 1px solid rgba(255,255,255,0.16); border-radius: 12px; padding: 14px 16px; backdrop-filter: blur(10px); }
        .alm-kpi-label { font-size: 10.5px; font-weight: 700; color: #cbd5e1; text-transform: uppercase; }
        .alm-kpi-val { font-size: 22px; font-weight: 800; color: #ffffff; margin-top: 3px; }
        .alm-kpi-sub { font-size: 11.5px; color: #94a3b8; margin-top: 2px; }
    </style>
    """, unsafe_allow_html=True)

def inyectar_boton_menu_flotante():
    components.html("""
    <script>
    (function() {
        const doc = window.parent.document;
        if (doc.getElementById('btn-menu-flotante-sembra')) return;
        const style = doc.createElement('style');
        style.innerHTML = `
            #btn-menu-flotante-sembra {
                position: fixed; bottom: 20px; left: 14px; z-index: 99999999;
                background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%);
                color: #fff; border: 1px solid rgba(255,255,255,0.45); border-radius: 9px;
                padding: 7px 12px; font-family: Inter, sans-serif; font-size: 13px; font-weight: 700;
                cursor: pointer; box-shadow: 0 4px 14px rgba(0,0,0,0.45);
                display: flex; align-items: center; gap: 6px;
            }`;
        doc.head.appendChild(style);
        const btn = doc.createElement('button');
        btn.id = 'btn-menu-flotante-sembra';
        btn.innerHTML = '☰ Menú';
        doc.body.appendChild(btn);
        const getSb = () => doc.querySelector('[data-testid="stSidebar"]');
        function pos() {
            const sb = getSb();
            if (!sb) return;
            const r = sb.getBoundingClientRect();
            const open = r.width > 80 && r.left >= -10;
            btn.style.left = open ? (r.right + 12) + 'px' : '14px';
            btn.innerHTML = open ? '❮ Menú' : '☰ Menú';
        }
        btn.addEventListener('click', () => {
            const sb = getSb();
            const r = sb ? sb.getBoundingClientRect() : {width:0,left:-300};
            const open = sb && r.width > 80 && r.left >= -10;
            const sels = open ? ['[data-testid="stSidebarCollapseButton"] button','[data-testid="stSidebarCollapseButton"]','[data-testid="stSidebar"] button[kind="header"]']
                              : ['[data-testid="stExpandSidebarButton"]','[data-testid="stExpandSidebarButton"] button','[data-testid="stSidebarCollapsedControl"] button','[data-testid="stSidebarCollapsedControl"]','[data-testid="collapsedControl"] button','[data-testid="collapsedControl"]'];
            for (const s of sels) { const el = doc.querySelector(s); if (el) { el.click(); break; } }
            setTimeout(pos, 350);
        });
        new MutationObserver(() => setTimeout(pos, 150)).observe(doc.body, {attributes:true, subtree:true, attributeFilter:['style','class','aria-expanded']});
        setInterval(pos, 600); pos();
    })();
    </script>
    """, height=0)

def login_dm_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        *, *::before, *::after { box-sizing: border-box !important; }
        header[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer,
        [data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"],
        [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"] { display: none !important; }

        [data-testid="stAppViewContainer"] { background: radial-gradient(circle at 50% 35%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important; font-family: 'Inter', sans-serif !important; }
        [data-testid="stAppViewContainer"]::before {
            content: ""; position: fixed; inset: 0;
            background-image: linear-gradient(rgba(255,255,255,0.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.035) 1px, transparent 1px);
            background-size: 64px 64px; mask-image: radial-gradient(circle at center, black 30%, transparent 85%);
            pointer-events: none; z-index: 0;
        }
        .block-container { width: 100% !important; min-width: 400px !important; max-width: 460px !important; margin: 0 auto !important; padding: 5.5vh 0rem 2rem 0rem !important; position: relative; z-index: 1; }
        .dm-header { text-align: center; margin-bottom: 24px; }
        .dm-logo-box { display: flex; justify-content: center; align-items: center; margin-bottom: 10px; }
        .dm-logo-img { height: 64px !important; width: auto !important; max-width: 240px !important; object-fit: contain !important; }
        .dm-logo-fallback { font-size: 40px; font-weight: 800; letter-spacing: 2px; color: #ffffff; }
        .dm-system-title { font-size: 11.5px; font-weight: 600; letter-spacing: 2.2px; color: rgba(255,255,255,0.78); text-transform: uppercase; }

        div[data-testid="stForm"] {
            width: 100% !important; min-width: 400px !important; max-width: 440px !important; margin: 0 auto !important;
            background: rgba(34,72,136,0.42) !important; border: 1px solid rgba(255,255,255,0.16) !important;
            border-radius: 16px !important; padding: 32px 30px 24px !important;
            backdrop-filter: blur(14px); box-shadow: 0 20px 45px rgba(0,0,0,0.35) !important;
        }
        .dm-card-title { text-align: center; font-size: 19px; font-weight: 700; color: #ffffff; margin-bottom: 6px; }
        .dm-card-subtitle { text-align: center; font-size: 12.5px; color: rgba(255,255,255,0.72); margin-bottom: 20px; white-space: nowrap; }
        .dm-divider-text { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; color: rgba(255,255,255,0.58); font-size: 10.5px; font-weight: 600; letter-spacing: 1.6px; text-transform: uppercase; }
        .dm-divider-text::before, .dm-divider-text::after { content: ""; flex: 1; height: 1px; background: rgba(255,255,255,0.14); }

        [data-testid="stForm"] [data-testid="stTextInputRootElement"], [data-testid="stForm"] [data-baseweb="input"] {
            background-color: rgba(255,255,255,0.10) !important; border: 1px solid rgba(255,255,255,0.22) !important; border-radius: 9px !important; box-shadow: none !important;
        }
        [data-testid="stForm"] input { background: transparent !important; border: none !important; color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; padding: 12px 14px !important; font-size: 14px !important; }
        [data-testid="stForm"] input::placeholder { color: rgba(255,255,255,0.65) !important; -webkit-text-fill-color: rgba(255,255,255,0.65) !important; }
        [data-testid="stFormSubmitButton"] > button, [data-testid="stForm"] button[kind="formSubmit"] {
            width: 100% !important; background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important; color: #ffffff !important;
            font-weight: 700 !important; font-size: 14.5px !important; border: none !important; border-radius: 9px !important; padding: 12px !important;
            margin-top: 8px !important; box-shadow: 0 4px 14px rgba(0,110,224,0.38) !important;
        }
        .dm-forgot-wrap { text-align: center; margin-top: 18px; margin-bottom: 20px; }
        .dm-forgot-wrap a { color: rgba(255,255,255,0.80); font-size: 12.5px; text-decoration: none; }
        .dm-card-footer { border-top: 1px solid rgba(255,255,255,0.12); padding-top: 15px; text-align: center; font-size: 12px; color: rgba(255,255,255,0.70); }
        .dm-card-footer a { color: rgba(255,255,255,0.90); text-decoration: none; font-weight: 500; }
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
        if bbox: img_out = img_out.crop(bbox)
        buffer = io.BytesIO()
        img_out.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception:
        try:
            with open(ruta, "rb") as f: return base64.b64encode(f.read()).decode("utf-8")
        except Exception: return ""

# =========================================================================
# GOOGLE SHEETS + HELPERS
# =========================================================================
@st.cache_resource
def conectar_google():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(creds_dict, scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"])
    gc = gspread.authorize(creds)
    return gc.open_by_key(SHEET_ID)

@st.cache_data(ttl=180)
def leer_tabla(_libro, nombre_hoja):
    try: return pd.DataFrame(_libro.worksheet(nombre_hoja).get_all_records())
    except Exception: return pd.DataFrame()

def leer_tabla_con_filas(_libro, nombre_hoja):
    try:
        ws = _libro.worksheet(nombre_hoja)
        values = ws.get_all_values()
        if not values or len(values) < 2:
            return pd.DataFrame(), []
        headers = values[0]
        rows, filas_sheet = [], []
        for i, row in enumerate(values[1:], start=2):
            if all(str(c).strip() == "" for c in row): continue
            row_pad = row + [""] * (len(headers) - len(row))
            rows.append(dict(zip(headers, row_pad)))
            filas_sheet.append(i)
        return pd.DataFrame(rows), filas_sheet
    except Exception:
        return pd.DataFrame(), []

def obtener_o_crear_hoja(_libro, nombre_hoja, columnas_defecto=None):
    try: return _libro.worksheet(nombre_hoja)
    except Exception:
        ws = _libro.add_worksheet(title=nombre_hoja, rows=1000, cols=max(10, len(columnas_defecto or [])))
        cols = columnas_defecto or HOJAS_REQUERIDAS.get(nombre_hoja, [])
        if cols: ws.append_row(cols)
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
        if ws.col_count < len(nuevos): ws.resize(cols=len(nuevos))
        ws.update(values=[nuevos], range_name="A1")
        return ws, nuevos
    return ws, encabezados_actuales

def agregar_registro(_libro, nombre_hoja, registro_dict):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja)
    encabezados = ws.row_values(1)
    if not encabezados:
        encabezados = list(registro_dict.keys())
        ws.append_row(encabezados)
    ws.append_row(["" if registro_dict.get(col) is None else str(registro_dict.get(col, "")) for col in encabezados])

def fila_a_texto(registro, encabezados):
    return ["" if registro.get(h) is None else str(registro.get(h, "")) for h in encabezados]

def escribir_hoja_completa(ws, matriz, value_input_option="RAW", previos=None):
    # Todo va en UNA sola petición y sin borrar antes: si Google la rechaza, los datos anteriores quedan intactos.
    # Las filas sobrantes de la versión anterior se vacían en esa misma petición.
    previos = ws.get_all_values() if previos is None else previos
    alto = max(len(matriz), len(previos))
    ancho = max([len(f) for f in matriz] + [len(f) for f in previos] + [1])
    completa = [list(f) + [""] * (ancho - len(f)) for f in matriz] + [[""] * ancho for _ in range(alto - len(matriz))]
    if ws.row_count < alto or ws.col_count < ancho:
        ws.resize(rows=max(ws.row_count, alto), cols=max(ws.col_count, ancho))
    ws.update(values=completa, range_name="A1", value_input_option=value_input_option)

def reemplazar_filas_proyecto(ws, encabezados, proyectos, filas_nuevas):
    # Cambia solo las filas de los proyectos indicados y conserva las demás tal como están en la hoja.
    previos = ws.get_all_values(value_render_option="UNFORMATTED_VALUE", date_time_render_option="FORMATTED_STRING")
    col_proy = _buscar_columna(encabezados, ["Proyecto", "Nombre_Proyecto", "Obra"])
    if not col_proy: raise ValueError(f"La hoja `{ws.title}` no tiene columna de Proyecto. No se cambió nada.")
    i_proy, objetivo = encabezados.index(col_proy), {str(p).strip().lower() for p in proyectos}
    conservar = [f for f in previos[1:] if any(str(c).strip() for c in f) and str(f[i_proy] if len(f) > i_proy else "").strip().lower() not in objetivo]
    escribir_hoja_completa(ws, [encabezados] + conservar + filas_nuevas, previos=previos)

def validar_columnas_carga(encabezados, columnas_archivo, reemplazar):
    if not encabezados: return
    faltan = [c for c in encabezados if c and c not in columnas_archivo]
    if reemplazar and faltan: raise ValueError(f"Al archivo le faltan columnas de la hoja: {', '.join(faltan)}. No se cambió nada.")
    if len(faltan) == len([c for c in encabezados if c]): raise ValueError("Ninguna columna del archivo coincide con la hoja destino. No se cambió nada.")

def reemplazar_hoja(_libro, nombre_hoja, df_nuevo):
    ws = obtener_o_crear_hoja(_libro, nombre_hoja)
    df_limpio = df_nuevo.astype(object).where(df_nuevo.notna(), "").astype(str)
    escribir_hoja_completa(ws, [[str(c) for c in df_limpio.columns]] + df_limpio.values.tolist(), value_input_option="USER_ENTERED")

def pagina_inicial_por_rol(rol_norm):
    # None = rol sin pantallas asignadas: no debe entrar a la plataforma.
    if rol_norm in ["gerencia", "pmo"]: return "Home"
    if rol_norm in ROLES_CAMPO or "produccion" in rol_norm: return "prod_panel"
    if rol_norm == "logistica": return "log_panel"
    return None

def verificar_password(pass_guardado, pass_ingresado):
    # Sin contraseña registrada no se entra (antes se aceptaba cualquiera).
    if pass_guardado is None or pd.isna(pass_guardado): return False
    pass_guardado, pass_ingresado = str(pass_guardado).strip(), str(pass_ingresado).strip()
    if pass_guardado == "" or pass_guardado.lower() == "nan": return False
    if pass_guardado.startswith("sha256$"):
        return hashlib.sha256(pass_ingresado.encode()).hexdigest() == pass_guardado.replace("sha256$", "")
    return pass_ingresado == pass_guardado

def actualizar_validacion_registro(libro, nombre_hoja, fila_sheet, nuevo_estado, usuario, comentario=""):
    try:
        ws, encabezados = asegurar_columnas_hoja(libro, nombre_hoja, HOJAS_REQUERIDAS[nombre_hoja])
        col_estado = encabezados.index("Estado_Validacion") + 1
        col_usuario = encabezados.index("Validado_Por") + 1
        col_fecha = encabezados.index("Fecha_Validacion") + 1
        col_coment = encabezados.index("Comentario_Validacion") + 1
        ws.update_cell(fila_sheet, col_estado, nuevo_estado)
        ws.update_cell(fila_sheet, col_usuario, usuario)
        ws.update_cell(fila_sheet, col_fecha, datetime.now().strftime("%Y-%m-%d %H:%M"))
        ws.update_cell(fila_sheet, col_coment, comentario)
        return True
    except Exception:
        return False

# =========================================================================
# PLAN DE FASES EXISTENTE
# =========================================================================
def _buscar_columna(columnas, candidatos):
    mapa = {normalizar_texto(c): c for c in columnas}
    for cand in candidatos:
        nc = normalizar_texto(cand)
        if nc in mapa: return mapa[nc]
    for c in columnas:
        nc = normalizar_texto(c)
        for cand in candidatos:
            if normalizar_texto(cand) in nc: return c
    return None

def detectar_hoja_fases(_libro):
    # Solo sirve una hoja con columnas de Proyecto y Fase. Los catálogos (Codigo_Subfase, Descripcion) no son plan de fases.
    hojas = {normalizar_texto(ws.title): ws for ws in _libro.worksheets()}
    for cand in HOJAS_CANDIDATAS_FASES:
        ws = hojas.get(normalizar_texto(cand))
        if ws is None: continue
        encabezados = [normalizar_texto(c) for c in ws.row_values(1)]
        if any(c in encabezados for c in ["proyecto", "nombre_proyecto", "obra", "proyecto_obra"]) and any(c in encabezados for c in ["fase", "etapa", "nombre_fase", "partida_grupo"]):
            return ws.title
    return None

@st.cache_data(ttl=180)
def obtener_plan_fases(_libro):
    hoja_detectada = detectar_hoja_fases(_libro)
    if not hoja_detectada: return pd.DataFrame(), None
    df_raw = leer_tabla(_libro, hoja_detectada)
    if df_raw.empty: return pd.DataFrame(), hoja_detectada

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
    if not col_proy or not col_fase: return pd.DataFrame(), hoja_detectada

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
    if df_plan.empty: return pd.DataFrame()
    p_low = str(proyecto or "").strip().lower()
    df_p = df_plan[df_plan["Proyecto"].astype(str).str.strip().str.lower() == p_low].copy()
    if df_p.empty:
        df_p = df_plan[df_plan["Proyecto"].astype(str).str.lower().str.contains(p_low[:18], regex=False)].copy()
    return df_p.reset_index(drop=True)

def actualizar_stock_kardex(libro, codigo_material, tipo_movimiento, cantidad):
    try:
        ws = obtener_o_crear_hoja(libro, "Inventario_Stock")
        registros = ws.get_all_records()
        if not registros: return False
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
                if "entrada" in tipo_low or "devol" in tipo_low: nuevo_stock = stock_actual + cantidad
                elif "salida" in tipo_low: nuevo_stock = max(0.0, stock_actual - cantidad)
                else: nuevo_stock = cantidad
                estado = "Agotado" if nuevo_stock <= 0 else ("Stock Bajo" if nuevo_stock <= stock_min else "OK")
                ws.update_cell(idx, col_stock, nuevo_stock)
                if col_est: ws.update_cell(idx, col_est, estado)
                if col_fecha: ws.update_cell(idx, col_fecha, datetime.now().strftime("%Y-%m-%d %H:%M"))
                return True
        return False
    except Exception:
        return False

# =========================================================================
# RO + CONSOLIDADO PRODUCCIÓN (SOLO APROBADOS)
# =========================================================================
def calcular_ro_fases(libro, proyecto):
    df_fases = obtener_fases_proyecto(libro, proyecto)
    if df_fases.empty: return pd.DataFrame()
    df_cs, df_mov, df_ins = leer_tabla(libro, "CS_Compras"), leer_tabla(libro, "CS_Movimientos"), leer_tabla(libro, "Insumos_Proyecto")
    proyecto_low = str(proyecto).strip().lower()
    compras_por_fase, salidas_por_fase, ppto_insumos_fase, meta_insumos_fase = {}, {}, {}, {}
    if not df_cs.empty and "Proyecto" in df_cs.columns and "Fase" in df_cs.columns:
        df_p = df_cs[df_cs["Proyecto"].astype(str).str.strip().str.lower() == proyecto_low].copy()
        df_p["Monto_Real_Num"] = pd.to_numeric(df_p.get("Monto_Real", 0), errors="coerce").fillna(0.0)
        compras_por_fase = df_p.groupby("Fase")["Monto_Real_Num"].sum().to_dict()
    if not df_mov.empty and "Proyecto" in df_mov.columns and "Fase" in df_mov.columns:
        df_p = df_mov[df_mov["Proyecto"].astype(str).str.strip().str.lower() == proyecto_low].copy()
        df_p = df_p[df_p["Tipo_Movimiento"].astype(str).str.strip().str.lower().str.contains("salida")]
        df_p["Costo_Total_Num"] = pd.to_numeric(df_p.get("Costo_Total", 0), errors="coerce").fillna(0.0)
        salidas_por_fase = df_p.groupby("Fase")["Costo_Total_Num"].sum().to_dict()
    if not df_ins.empty and "Proyecto" in df_ins.columns and "Fase" in df_ins.columns:
        df_p = df_ins[df_ins["Proyecto"].astype(str).str.strip().str.lower() == proyecto_low].copy()
        if not df_p.empty:
            df_p["Ppto_Base_Num"] = pd.to_numeric(df_p.get("Ppto_Base", 0), errors="coerce").fillna(0.0)
            df_p["Meta_Total_Num"] = pd.to_numeric(df_p.get("Meta_Total", 0), errors="coerce").fillna(0.0)
            ppto_insumos_fase = df_p.groupby("Fase")["Ppto_Base_Num"].sum().to_dict()
            meta_insumos_fase = df_p.groupby("Fase")["Meta_Total_Num"].sum().to_dict()
    df_out = df_fases.copy()
    df_out["Ppto_Insumos_Fase"] = df_out["Fase"].astype(str).map(ppto_insumos_fase).fillna(0.0)
    df_out["Meta_Insumos_Fase"] = df_out["Fase"].astype(str).map(meta_insumos_fase).fillna(0.0)
    df_out["Presupuesto_Fase"] = df_out.apply(lambda r: r["Presupuesto_Fase"] if r["Presupuesto_Fase"] > 0 else r["Ppto_Insumos_Fase"], axis=1)
    df_out["Costo_Logistica"] = df_out["Fase"].astype(str).map(compras_por_fase).fillna(0.0) + df_out["Fase"].astype(str).map(salidas_por_fase).fillna(0.0)
    df_out["Costo_Incurrido"] = df_out.apply(lambda r: r["Costo_Plan_Fase"] if r["Costo_Plan_Fase"] > 0 else r["Costo_Logistica"], axis=1)
    df_out["Ingreso_Base"] = df_out.apply(lambda r: r["Ingreso_Fase"] if r["Ingreso_Fase"] > 0 else round(r["Presupuesto_Fase"] / 0.82, 2), axis=1)
    df_out["RO_S/"] = df_out["Ingreso_Base"] - df_out["Costo_Incurrido"]
    df_out["RO_Pct"] = df_out.apply(lambda r: round((r["RO_S/"] / r["Ingreso_Base"]) * 100, 1) if r["Ingreso_Base"] > 0 else 0.0, axis=1)
    df_out["Desviacion_S/"] = df_out["Presupuesto_Fase"] - df_out["Costo_Incurrido"]
    df_out["Desviacion_Pct"] = df_out.apply(lambda r: round((r["Costo_Incurrido"] / r["Presupuesto_Fase"] - 1.0) * 100, 1) if r["Presupuesto_Fase"] > 0 else 0.0, axis=1)
    df_out["Semaforo_RO"] = df_out.apply(lambda r: "Rojo" if (r["Desviacion_Pct"] > 5.0 or r["RO_Pct"] < 0) else ("Ámbar" if r["Desviacion_Pct"] > 0.0 or r["RO_Pct"] < 15.0 else "Verde"), axis=1)
    return df_out

def consolidar_avance_produccion(libro, proyecto, fase_filtro="Todas"):
    df_rs = leer_tabla(libro, "RS_Campo")
    if df_rs.empty or "Proyecto" not in df_rs.columns: return pd.DataFrame(), pd.DataFrame()
    p_low = str(proyecto or "").strip().lower()
    df_r = df_rs[df_rs["Proyecto"].astype(str).str.strip().str.lower() == p_low].copy()
    if fase_filtro and fase_filtro not in ["Todas", "Todas las fases"] and "Fase" in df_r.columns:
        df_r = df_r[df_r["Fase"].astype(str).str.strip() == fase_filtro]
    if df_r.empty: return pd.DataFrame(), pd.DataFrame()

    if "Estado_Validacion" not in df_r.columns:
        df_r["Estado_Validacion"] = "Aprobado"
    df_r["Estado_Validacion"] = df_r["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()

    df_r_aprob = df_r[df_r["Estado_Validacion"].str.lower().isin(["aprobado", "aprobada", "ok", "validado"])].copy()
    if df_r_aprob.empty: return pd.DataFrame(), pd.DataFrame()

    for col in ["Avance_Plan", "Avance_Real", "Metrado_Plan", "Metrado_Real", "Cuadrilla"]:
        df_r_aprob[col] = pd.to_numeric(df_r_aprob[col], errors="coerce").fillna(0.0) if col in df_r_aprob.columns else 0.0
    df_r_aprob["Cumplio_Bool"] = df_r_aprob.get("Cumplio", pd.Series(dtype=str)).astype(str).str.strip().str.lower().isin(["si", "sí", "1", "true"])

    ag_fase = pd.DataFrame()
    if "Fase" in df_r_aprob.columns:
        ag_fase = df_r_aprob.groupby("Fase").agg(
            Registros=("Partida" if "Partida" in df_r_aprob.columns else "Fase", "count"),
            Partidas_Cumplidas=("Cumplio_Bool", "sum"),
            Avance_Plan_Prom=("Avance_Plan", "mean"),
            Avance_Real_Prom=("Avance_Real", "mean"),
            Metrado_Plan_Sum=("Metrado_Plan", "sum"),
            Metrado_Real_Sum=("Metrado_Real", "sum"),
        ).reset_index()
        ag_fase["PPC_Pct"] = ag_fase.apply(lambda r: round((r["Partidas_Cumplidas"] / r["Registros"]) * 100, 1) if r["Registros"] > 0 else 0.0, axis=1)
        ag_fase["Brecha_Avance_Pt"] = (ag_fase["Avance_Real_Prom"] - ag_fase["Avance_Plan_Prom"]).round(1)
        ag_fase["Semaforo"] = ag_fase["Brecha_Avance_Pt"].apply(lambda x: "Rojo" if x < -5 else ("Ámbar" if x < 0 else "Verde"))

    ag_part = pd.DataFrame()
    if "Partida" in df_r_aprob.columns:
        ag_part = df_r_aprob.groupby("Partida").agg(
            Registros=("Cumplio_Bool", "count"), Cumplidas=("Cumplio_Bool", "sum"),
            Avance_Plan_Prom=("Avance_Plan", "mean"), Avance_Real_Prom=("Avance_Real", "mean"),
            Metrado_Plan_Sum=("Metrado_Plan", "sum"), Metrado_Real_Sum=("Metrado_Real", "sum"),
        ).reset_index()
        ag_part["PPC_Pct"] = ag_part.apply(lambda r: round((r["Cumplidas"] / r["Registros"]) * 100, 1) if r["Registros"] > 0 else 0.0, axis=1)
        ag_part["Brecha_Avance_Pt"] = (ag_part["Avance_Real_Prom"] - ag_part["Avance_Plan_Prom"]).round(1)
        ag_part["Brecha_Metrado"] = (ag_part["Metrado_Real_Sum"] - ag_part["Metrado_Plan_Sum"]).round(2)
        ag_part = ag_part.sort_values("Avance_Real_Prom", ascending=False).reset_index(drop=True)
    return ag_fase, ag_part

def generar_datos_dashboard(_libro, proyecto, es_portafolio):
    df_proy, df_rs = leer_tabla(_libro, "Maestro_Proyectos"), leer_tabla(_libro, "RS_Campo")
    if not df_proy.empty and "Nombre_Proyecto" in df_proy.columns:
        df_b = df_proy.copy()
        df_b["Proyecto"] = df_b["Nombre_Proyecto"].astype(str)
        for col in ["SPI", "CPI", "Presupuesto"]:
            defecto = 10000.0 if col == "Presupuesto" else 1.0
            df_b[col] = pd.to_numeric(df_b[col], errors="coerce").fillna(defecto) if col in df_b.columns else defecto
        if not es_portafolio:
            filtro = df_b["Proyecto"].str.strip().str.lower() == str(proyecto).strip().lower()
            if filtro.any(): df_b = df_b[filtro]
        df_burbujas = df_b[["Proyecto", "SPI", "CPI", "Presupuesto"]].copy()
    else:
        df_burbujas = pd.DataFrame({"Proyecto": ["P01 Almare", "P02 Mar Azul", "P03 Lince", "P04 Parque Real"], "SPI": [0.93, 0.87, 0.98, 0.96], "CPI": [0.97, 0.99, 1.01, 0.94], "Presupuesto": [19000, 22300, 14100, 28500]}) if es_portafolio else pd.DataFrame({"Proyecto": [proyecto], "SPI": [0.94], "CPI": [0.97], "Presupuesto": [20000]})
    df_burbujas["Estado"] = df_burbujas.apply(lambda r: "Verde" if r["SPI"] >= 0.95 and r["CPI"] >= 0.98 else ("Rojo" if r["SPI"] < 0.90 or r["CPI"] < 0.95 else "Ámbar"), axis=1)
    fechas = pd.date_range(start="2026-01-01", periods=10, freq="ME")
    df_curva = pd.DataFrame({"Fecha": fechas.strftime("%Y-%m-%d"), "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100], "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]})
    df_pareto = pd.DataFrame({"Causa": ["Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima"], "Frecuencia": [12, 8, 5, 3, 1]})
    if not df_rs.empty and "Causa" in df_rs.columns:
        if "Estado_Validacion" in df_rs.columns:
            df_rs = df_rs[df_rs["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip().str.lower().isin(["aprobado", "aprobada", "ok", "validado"])]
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
        filas_html += f'<div style="margin-bottom:12px;"><div style="display:flex;justify-content:space-between;font-size:12.5px;color:#e2e8f0;font-weight:600;margin-bottom:4px;"><span>{etiqueta}</span><span style="color:#ffffff;font-weight:700;">{valor:,.2f}</span></div><div style="background:rgba(255,255,255,0.12);height:10px;border-radius:99px;overflow:hidden;"><div style="width:{pct}%;background:{color};height:10px;border-radius:99px;"></div></div></div>'
    st.markdown(f'<div style="background:rgba(15,38,84,0.55);border:1px solid rgba(255,255,255,0.16);border-radius:14px;padding:18px;backdrop-filter:blur(12px);margin-bottom:12px;"><div style="font-size:13.5px;font-weight:800;color:#ffffff;margin-bottom:14px;">{titulo}</div>{filas_html if filas_html else "<div style=\'font-size:12.5px;color:#cbd5e1;\'>Sin datos para graficar.</div>"}</div>', unsafe_allow_html=True)

# =========================================================================
# PROCESADORES INSUMOS Y FASES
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
    if not cols["material"]: raise ValueError("No se encontró la columna de Material/Descripción/Insumo en el archivo.")
    filas, fecha_hoy = [], datetime.now().strftime("%Y-%m-%d %H:%M")
    for idx, row in df_in.iterrows():
        material = str(row.get(cols["material"], "")).strip()
        if not material or material.lower() == "nan": continue
        fase_val = str(row.get(cols["fase"], "")).strip() if cols["fase"] else ""
        if not fase_val or fase_val.lower() == "nan": fase_val = fase_forzada
        codigo = str(row.get(cols["codigo"], "")).strip() if cols["codigo"] else ""
        if not codigo or codigo.lower() == "nan": codigo = f"MAT-{idx+1:04d}"
        categoria = str(row.get(cols["categoria"], "General")).strip() if cols["categoria"] else "General"
        unidad = str(row.get(cols["unidad"], "und")).strip() if cols["unidad"] else "und"
        metrado = convertir_numero_seguro(row.get(cols["metrado"], 0), 0.0) if cols["metrado"] else 0.0
        ppto_u = convertir_numero_seguro(row.get(cols["ppto_unit"], 0), 0.0) if cols["ppto_unit"] else 0.0
        ppto_base = convertir_numero_seguro(row.get(cols["ppto_base"], 0), 0.0) if cols["ppto_base"] else 0.0
        if ppto_base <= 0 and metrado > 0 and ppto_u > 0: ppto_base = round(metrado * ppto_u, 2)
        if ppto_u <= 0 and metrado > 0 and ppto_base > 0: ppto_u = round(ppto_base / metrado, 4)
        meta_u = convertir_numero_seguro(row.get(cols["meta_unit"], 0), 0.0) if cols["meta_unit"] else 0.0
        meta_total = convertir_numero_seguro(row.get(cols["meta_total"], 0), 0.0) if cols["meta_total"] else 0.0
        if meta_total <= 0 and metrado > 0 and meta_u > 0: meta_total = round(metrado * meta_u, 2)
        stock_min = convertir_numero_seguro(row.get(cols["stock_min"], 0), 0.0) if cols["stock_min"] else 0.0
        filas.append({
            "Proyecto": proyecto_forzado, "Fase": fase_val, "Codigo": codigo, "Material": material,
            "Categoria": categoria, "Unidad": unidad, "Metrado": metrado, "Ppto_Unitario_Base": ppto_u,
            "Ppto_Base": ppto_base, "Meta_Unidad": meta_u, "Meta_Total": meta_total, "Stock_Minimo": stock_min,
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

def guardar_fases_proyecto(libro, df_fases, proyecto_forzado, modo, usuario, proyectos_validos=None):
    cols = detectar_columnas_fases(df_fases)
    if not cols["fase"]: raise ValueError("No se encontró la columna de Fase/Etapa en el archivo.")
    oficiales = {str(p).strip().lower(): str(p).strip() for p in (proyectos_validos or [])}
    nuevas_filas = []
    for idx, row in df_fases.iterrows():
        fase_val = str(row.get(cols["fase"], "")).strip()
        if not fase_val or fase_val.lower() == "nan": continue
        proy_val = str(row.get(cols["proyecto"], "")).strip() if cols["proyecto"] else ""
        if not proy_val or proy_val.lower() == "nan": proy_val = proyecto_forzado
        if oficiales and proy_val.lower() not in oficiales:
            raise ValueError(f"El proyecto `{proy_val}` del archivo no existe en Maestro_Proyectos. Corrige el nombre; no se cambió nada.")
        proy_val = oficiales.get(proy_val.lower(), proy_val)
        nuevas_filas.append({
            "Proyecto": proy_val, "Fase": fase_val,
            "Orden": int(convertir_numero_seguro(row.get(cols["orden"], idx + 1), idx + 1)) if cols["orden"] else idx + 1,
            "Peso_Pct": convertir_numero_seguro(row.get(cols["peso"], 0), 0.0) if cols["peso"] else 0.0,
            "Presupuesto_Fase": convertir_numero_seguro(row.get(cols["ppto"], 0), 0.0) if cols["ppto"] else 0.0,
            "Ingreso_Fase": convertir_numero_seguro(row.get(cols["ingreso"], 0), 0.0) if cols["ingreso"] else 0.0,
            "Avance_Plan": convertir_numero_seguro(row.get(cols["av_plan"], 0), 0.0) if cols["av_plan"] else 0.0,
            "Avance_Real": convertir_numero_seguro(row.get(cols["av_real"], 0), 0.0) if cols["av_real"] else 0.0,
            "Responsable": str(row.get(cols["resp"], "")).strip() if cols["resp"] else "",
            "Estado": str(row.get(cols["estado"], "Activa")).strip() if cols["estado"] else "Activa"
        })
    if not nuevas_filas: raise ValueError("El archivo no contiene filas de fases válidas.")
    # El archivo ya está validado: recién aquí se toca la hoja.
    hoja_destino = detectar_hoja_fases(libro) or "Fases_Proyecto"
    if hoja_destino != "Fases_Proyecto" and not {"Proyecto", "Fase"}.issubset(libro.worksheet(hoja_destino).row_values(1)):
        raise ValueError(f"En la hoja `{hoja_destino}` renombra los encabezados a `Proyecto` y `Fase`. No se cambió nada.")
    ws_dest, encabezados = asegurar_columnas_hoja(libro, hoja_destino, COLUMNAS_FASES)
    filas, proyectos = [fila_a_texto(r, encabezados) for r in nuevas_filas], sorted({r["Proyecto"] for r in nuevas_filas})
    if modo == "Reemplazar fases del proyecto": reemplazar_filas_proyecto(ws_dest, encabezados, proyectos, filas)
    else: ws_dest.append_rows(filas)
    return len(filas), hoja_destino, proyectos

# =========================================================================
# APP PRINCIPAL
# =========================================================================
try:
    libro = conectar_google()
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].dropna().astype(str).tolist() if not df_proyectos.empty and "Nombre_Proyecto" in df_proyectos.columns else []
    df_usuarios = leer_tabla(libro, "Usuarios_Roles")

    # ---------------- LOGIN ----------------
    if "usuario" not in st.session_state:
        login_dm_css()
        logo_b64 = obtener_logo_base64("logo.png")
        logo_html = f'<img src="data:image/png;base64,{logo_b64}" class="dm-logo-img" alt="Sembra">' if logo_b64 else '<div class="dm-logo-fallback">SEMBRA</div>'
        st.markdown(f'<div class="dm-header"><div class="dm-logo-box">{logo_html}</div><div class="dm-system-title">{TITULO_SISTEMA}</div></div>', unsafe_allow_html=True)

        with st.form("dm_login_form", clear_on_submit=False):
            st.markdown('<div class="dm-card-title">Bienvenido</div>', unsafe_allow_html=True)
            st.markdown('<div class="dm-card-subtitle">Inicia sesión para acceder a tus aplicativos</div>', unsafe_allow_html=True)
            st.markdown('<div class="dm-divider-text">Acceso de la Comunidad</div>', unsafe_allow_html=True)
            email_input = st.text_input("Correo", placeholder=f"usuario{DOMINIO_CORREO}", label_visibility="collapsed")
            password_input = st.text_input("Contraseña", placeholder="Contraseña", type="password", label_visibility="collapsed")
            ingresar = st.form_submit_button("Ingresar", use_container_width=True)

            if ingresar:
                correo_limpio, pass_limpio = email_input.strip().lower(), password_input.strip()
                if not correo_limpio or not pass_limpio: st.error("Por favor, ingresa tu correo y contraseña.")
                elif not correo_limpio.endswith(DOMINIO_CORREO): st.error(f"Usa tu correo corporativo {DOMINIO_CORREO}.")
                elif df_usuarios.empty: st.error("Base de datos de usuarios vacía.")
                else:
                    col_email = next((c for c in df_usuarios.columns if str(c).strip().lower() == "email"), "Email")
                    user_data = df_usuarios[df_usuarios[col_email].astype(str).str.strip().str.lower() == correo_limpio]
                    if user_data.empty: st.error("Correo no registrado.")
                    else:
                        fila = user_data.iloc[0]
                        col_pass = next((c for c in df_usuarios.columns if str(c).strip().lower() in ["contraseña", "contrasena", "password", "clave"]), None)
                        pass_ok = verificar_password(fila.get(col_pass, ""), pass_limpio) if col_pass else False
                        col_rol = next((c for c in df_usuarios.columns if str(c).strip().lower() == "rol"), "Rol")
                        rol_detectado = str(fila.get(col_rol, "")).strip()
                        pagina_inicial = pagina_inicial_por_rol(normalizar_rol(rol_detectado))
                        if not col_pass or str(fila.get(col_pass, "")).strip().lower() in ["", "nan", "none"]: st.error(f"Tu usuario no tiene contraseña registrada. Escribe a {CORREO_SOPORTE}.")
                        elif not pass_ok: st.error("Contraseña incorrecta.")
                        elif not pagina_inicial: st.error(f"Tu rol ({rol_detectado or 'sin rol'}) no tiene pantallas asignadas. Escribe a {CORREO_SOPORTE}.")
                        else:
                            proy_raw = fila.get("Proyecto_Asignado", "")
                            col_nombre = next((c for c in df_usuarios.columns if str(c).strip().lower() == "nombre"), "Nombre")
                            st.session_state.usuario = {"email": correo_limpio, "nombre": fila.get(col_nombre, correo_limpio), "rol": rol_detectado, "proyecto_asignado": str(proy_raw).strip() if pd.notna(proy_raw) else ""}
                            st.session_state.pagina_actual = pagina_inicial
                            st.rerun()
            st.markdown(f'<div class="dm-forgot-wrap"><a href="mailto:{CORREO_SOPORTE}?subject=Recuperaci%C3%B3n%20de%20contrase%C3%B1a%20PMO">▸ ¿Olvidó su contraseña?</a></div><div class="dm-card-footer">¿Problemas? <a href="mailto:{CORREO_SOPORTE}">{CORREO_SOPORTE}</a></div>', unsafe_allow_html=True)
        st.stop()

    # ---------------- PLATAFORMA AUTENTICADA ----------------
    local_css()
    inyectar_boton_menu_flotante()

    rol_actual, rol_norm = st.session_state.usuario["rol"], normalizar_rol(st.session_state.usuario["rol"])
    nombre_actual, email_actual = st.session_state.usuario["nombre"], st.session_state.usuario.get("email", "")
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]
    logo_b64 = obtener_logo_base64("logo.png")
    es_pmo = rol_norm in ["gerencia", "pmo"]
    es_campo = rol_norm in ROLES_CAMPO
    es_logistica = rol_norm == "logistica"
    es_produccion = ("produccion" in rol_norm) or ("supervisor" in rol_norm and "produccion" in rol_norm)
    puede_validar = es_pmo or es_produccion

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "log_panel" if es_logistica else ("prod_panel" if (es_campo or es_produccion) else "Home")

    # ---------------- SIDEBAR ----------------
    st.sidebar.markdown(f'<div class="sb-logo-wrap"><img src="data:image/png;base64,{logo_b64}" class="sb-logo" alt="Sembra"></div>' if logo_b64 else '<div class="sb-logo-wrap"><span style="font-size:20px;font-weight:800;color:#fff;">SEMBRA</span></div>', unsafe_allow_html=True)
    st.sidebar.markdown(f'<div class="sb-section-label">Aplicativos</div><div class="sb-pills"><div class="sb-pill {"active" if es_pmo else ""}">PMO</div><div class="sb-pill {"active" if (es_campo or es_produccion) else ""}">OBRA</div><div class="sb-pill {"active" if es_logistica else ""}">LOG</div></div><div class="sb-user-card"><div class="sb-user-name">👤 {nombre_actual}</div><div class="sb-user-role">Rol: {rol_actual}</div></div>', unsafe_allow_html=True)

    if es_pmo:
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos)
    elif es_logistica:
        proyecto_global = st.sidebar.selectbox("Obra / Centro de Costo", ["📦 Todas las Obras"] + (lista_todos_proyectos or ["Obra General"]))
    elif es_produccion:
        if proyecto_asignado and proyecto_asignado.strip().lower() in [p.strip().lower() for p in lista_todos_proyectos]:
            match_p = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
            proyecto_global = st.sidebar.selectbox("Vista de Proyecto", match_p)
        else:
            proyecto_global = st.sidebar.selectbox("Vista de Proyecto", lista_todos_proyectos or ["Obra General"])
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
            menu_boton("✅ Validar Avance y Tareo", "btn_prod_val_pmo", "prod_validacion")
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
    elif es_produccion:
        with st.sidebar.expander("CAMPO Y PRODUCCION", expanded=True):
            menu_boton("📊 Panel de Producción", "btn_prod_panel_pr", "prod_panel")
            menu_boton("✅ Validar Avance y Tareo", "btn_prod_val_pr", "prod_validacion")
            menu_boton("📝 Registro Diario (RS)", "btn_rs_pr", "plan_rs")
            menu_boton("🏗️ Avance por Fase / Partidas", "btn_prod_av_pr", "prod_avance")
            menu_boton("⚠️ Restricciones", "btn_prod_rest_pr", "prod_restricciones")
            menu_boton("⏱️ Tareo (TH)", "btn_th_pr", "plan_th")
            menu_boton("📑 Reportes de Campo", "btn_prod_rep_pr", "prod_reportes")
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

    # ---------------- TOPBAR ----------------
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")
    iniciales = "".join([p[0].upper() for p in nombre_actual.split()[:2]]) if nombre_actual else "US"
    mapa_titulos = {
        "Home": ("Tablero Ejecutivo", "Control de cartera inmobiliaria y avance de obras"),
        "admin_carga": ("Carga de Excel (ETL)", "Importación y actualización de tablas maestras"),
        "carga_insumos": ("Carga de Insumos y Fases", "Subida de Excel de insumos consolidados (metrado, ppto base, meta) y fases del proyecto"),
        "prod_panel": ("Panel de Producción", "Control de PPC, avance físico real vs plan, brechas y causas de incumplimiento por fase"),
        "prod_validacion": ("Validación de Avance y Tareo", "Aprobar o rechazar registros de RS y TH antes de cargarlos al consolidado oficial"),
        "plan_rs": ("Registro Diario / Semanal (RS)", "Registro de producción diaria/semanal en campo por proyecto, fase y frente"),
        "prod_avance": ("Avance por Fase / Partidas", "Consolidado de metrado y avance por fase y partida (solo registros aprobados)"),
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
    st.markdown(f'<div class="app-topbar"><div class="app-topbar-left"><span class="app-module-pill">INTEGRA PMO</span><span class="app-tab-active">SEMBRA INMOBILIARIA</span></div><div class="app-topbar-right"><div class="app-project-chip">📁 {proyecto_global}</div><div class="app-user-chip"><div class="app-user-avatar">{iniciales}</div><div class="app-user-meta"><strong>{nombre_actual}</strong><span>{rol_actual}</span></div></div></div></div><div class="page-strip"><div><div class="page-breadcrumb">Integra PMO / <b>{titulo_vista}</b> / {proyecto_global}</div><div class="page-title">{titulo_vista}</div></div><div class="page-subtitle">{subtitulo_vista}</div></div>', unsafe_allow_html=True)

    def resolver_proyecto_y_fase(permitir_todas=False):
        if not permitir_todas and proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"]: proy_sel = proyecto_global
        else: proy_sel = st.selectbox("Seleccionar Proyecto / Obra", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="sel_proyecto_operativo")
        df_fases_p = obtener_fases_proyecto(libro, proy_sel)
        lista_fases = df_fases_p["Fase"].dropna().astype(str).tolist() if not df_fases_p.empty else []
        if lista_fases: fase_sel = st.selectbox(f"Fase del plan vigente para {proy_sel}", lista_fases, key=f"sel_fase_operativa_{proy_sel}")
        else:
            st.warning(f"No se encontraron fases en el plan para `{proy_sel}`. Cárgalas en 'Carga de Insumos y Fases'.")
            fase_sel = "Sin Fase"
        return proy_sel, fase_sel, df_fases_p

    # El aviso se guarda en sesión porque st.rerun() borra lo que se muestra justo antes.
    if st.session_state.get("aviso_carga"): st.success(st.session_state.pop("aviso_carga"))

    # ---------------- HOME PMO ----------------
    if pagina == "Home":
        if "⚠️" in proyecto_global: st.error("⚠️ Tu usuario no tiene un proyecto válido asignado.")
        else:
            df_burbujas, df_curva, df_pareto = generar_datos_dashboard(libro, proyecto_global, es_portafolio)
            json_string = json.dumps({"burbujas": df_burbujas.to_dict(orient="records"), "curva": df_curva.to_dict(orient="records"), "pareto": df_pareto.to_dict(orient="records"), "proyecto": proyecto_global})
            nombre_archivo_html = "Tablero_ejecutivo.html"
            try:
                with open(nombre_archivo_html, "r", encoding="utf-8") as f: html_content = f.read()
                html_content = html_content.replace("max-width:1280px", "max-width:100%")
                html_content = html_content.replace("d3.json('datos_tablero_pmo.json')", f"Promise.resolve({json_string})").replace('d3.json("datos_tablero_pmo.json")', f"Promise.resolve({json_string})")
                html_content = html_content.replace("fetch('datos_tablero_pmo.json')", f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})").replace('fetch("datos_tablero_pmo.json")', f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")
                html_content = html_content.replace("P01 · Edificio Almare (simulación)", str(proyecto_global)).replace("P01 - Edificio Almare (simulación)", str(proyecto_global))
                html_content = html_content.replace("</head>", f"<script>window.datos_pmo = {json_string};</script></head>")
                components.html(html_content, height=1550, scrolling=True)
            except FileNotFoundError: st.error(f"No se encontró '{nombre_archivo_html}' en el repositorio.")
            except Exception as e: st.error(f"Error al cargar el Tablero: {e}")

    # ---------------- CARGA INSUMOS Y FASES ----------------
    elif pagina == "carga_insumos":
        st.markdown("### 📥 Carga de Insumos Consolidados y Fases del Proyecto")
        hoja_fases_actual = detectar_hoja_fases(libro)
        if hoja_fases_actual: st.info(f"📌 Plan de fases detectado en la hoja existente: `{hoja_fases_actual}`.")
        else: st.warning("No se detectó hoja de fases existente. Al cargar el archivo se creará `Fases_Proyecto`.")

        tab1, tab2, tab3 = st.tabs(["📦 1. Insumos Consolidados (Metrado / Ppto Base / Meta)", "🧩 2. Fases del Proyecto", "📋 3. Insumos Cargados"])
        with tab1:
            st.markdown("#### Archivo Excel de Insumos Consolidados")
            plantilla_ins = pd.DataFrame([
                {"Codigo": "MAT-001", "Material": "Cemento Portland Tipo I", "Categoria": "Concreto", "Unidad": "bolsa", "Fase": "2. Cimentación y Estructuras", "Metrado": 1200.0, "Ppto_Unitario_Base": 28.5, "Ppto_Base": 34200.0, "Meta_Total": 31500.0, "Stock_Minimo": 50.0},
                {"Codigo": "MAT-002", "Material": "Fierro Corrugado 1/2\"", "Categoria": "Acero", "Unidad": "und", "Fase": "2. Cimentación y Estructuras", "Metrado": 450.0, "Ppto_Unitario_Base": 34.0, "Ppto_Base": 15300.0, "Meta_Total": 14500.0, "Stock_Minimo": 20.0},
            ])
            buf_ins = io.BytesIO()
            with pd.ExcelWriter(buf_ins, engine="openpyxl") as writer: plantilla_ins.to_excel(writer, index=False, sheet_name="Insumos")
            st.download_button("⬇️ Descargar plantilla Excel de Insumos", data=buf_ins.getvalue(), file_name="plantilla_insumos_proyecto.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="dl_plantilla_insumos")

            proy_ins_sel = st.selectbox("Proyecto al que pertenecen los insumos", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="proy_ins_sel")
            df_fases_proy_ins = obtener_fases_proyecto(libro, proy_ins_sel)
            fases_proy_ins_list = df_fases_proy_ins["Fase"].dropna().astype(str).tolist() if not df_fases_proy_ins.empty else []
            fase_default_ins = st.selectbox("Fase por defecto (si el Excel no trae columna Fase)", fases_proy_ins_list if fases_proy_ins_list else ["Sin Fase"], key="fase_default_ins")
            archivo_ins = st.file_uploader("Sube Excel/CSV de Insumos consolidados", type=["xlsx", "xls", "csv"], key="up_insumos")
            modo_ins = st.radio("Modo de carga de insumos", ["Reemplazar insumos del proyecto seleccionado", "Añadir insumos al final"], horizontal=True, key="modo_ins")

            if archivo_ins is not None:
                try:
                    df_ins_up = pd.read_csv(archivo_ins) if archivo_ins.name.lower().endswith(".csv") else pd.read_excel(archivo_ins)
                    st.dataframe(df_ins_up.head(15), use_container_width=True)
                    df_proc = procesar_insumos_df(df_ins_up, proy_ins_sel, fase_default_ins, email_actual or nombre_actual)
                    st.caption(f"Filas válidas: **{len(df_proc)}** | Ppto Base: **S/ {df_proc['Ppto_Base'].sum():,.2f}** | Meta: **S/ {df_proc['Meta_Total'].sum():,.2f}**")
                    if st.button("💾 Guardar Insumos en Google Sheets", key="btn_save_insumos"):
                        ws_ins, encabezados_ins = asegurar_columnas_hoja(libro, "Insumos_Proyecto", HOJAS_REQUERIDAS["Insumos_Proyecto"])
                        filas_ins = [fila_a_texto(r, encabezados_ins) for r in df_proc.to_dict(orient="records")]
                        if modo_ins == "Reemplazar insumos del proyecto seleccionado": reemplazar_filas_proyecto(ws_ins, encabezados_ins, [proy_ins_sel], filas_ins)
                        else: ws_ins.append_rows(filas_ins)
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": "Insumos_Proyecto", "Modo": modo_ins, "Filas": len(df_proc), "Estado": "OK"})
                        st.cache_data.clear()
                        st.session_state.aviso_carga = f"✅ Se guardaron {len(df_proc)} insumos para `{proy_ins_sel}`."
                        st.rerun()
                except Exception as e: st.error(f"Error procesando insumos: {e}")

        with tab2:
            st.markdown("#### Archivo Excel de Fases del Proyecto")
            proy_fase_sel = st.selectbox("Proyecto al que pertenecen las fases", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="proy_fase_sel")
            plantilla_fases = pd.DataFrame([
                {"Proyecto": proy_fase_sel, "Fase": "1. Preliminares y Mov. Tierras", "Orden": 1, "Peso_Pct": 8.0, "Presupuesto_Fase": 160000.0, "Ingreso_Fase": 195000.0, "Avance_Plan": 100.0, "Avance_Real": 95.0, "Responsable": "Ing. Residente", "Estado": "Activa"},
                {"Proyecto": proy_fase_sel, "Fase": "2. Cimentación y Estructuras", "Orden": 2, "Peso_Pct": 27.0, "Presupuesto_Fase": 540000.0, "Ingreso_Fase": 658000.0, "Avance_Plan": 60.0, "Avance_Real": 52.0, "Responsable": "Ing. Estructuras", "Estado": "Activa"},
            ])
            buf_fases = io.BytesIO()
            with pd.ExcelWriter(buf_fases, engine="openpyxl") as writer: plantilla_fases.to_excel(writer, index=False, sheet_name="Fases")
            st.download_button("⬇️ Descargar plantilla Excel de Fases", data=buf_fases.getvalue(), file_name="plantilla_fases_proyecto.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="dl_plantilla_fases")

            archivo_fases = st.file_uploader("Sube Excel/CSV de Fases del proyecto", type=["xlsx", "xls", "csv"], key="up_fases")
            modo_fases = st.radio("Modo de carga de fases", ["Reemplazar fases del proyecto", "Añadir fases al final"], horizontal=True, key="modo_fases")
            if archivo_fases is not None:
                try:
                    df_fases_up = pd.read_csv(archivo_fases) if archivo_fases.name.lower().endswith(".csv") else pd.read_excel(archivo_fases)
                    st.dataframe(df_fases_up.head(15), use_container_width=True)
                    if st.button("💾 Guardar Fases en el Plan del Proyecto", key="btn_save_fases"):
                        n_fases, hoja_usada, proys_fases = guardar_fases_proyecto(libro, df_fases_up, proy_fase_sel, modo_fases, email_actual or nombre_actual, lista_todos_proyectos)
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": hoja_usada, "Modo": modo_fases, "Filas": n_fases, "Estado": "OK"})
                        st.cache_data.clear()
                        st.session_state.aviso_carga = f"✅ Se guardaron {n_fases} fases de {', '.join(proys_fases)} en `{hoja_usada}`."
                        st.rerun()
                except Exception as e: st.error(f"Error procesando fases: {e}")

        with tab3:
            st.markdown("#### Insumos cargados por Proyecto y Fase")
            df_ins_all = leer_tabla(libro, "Insumos_Proyecto")
            if df_ins_all.empty: st.info("Aún no hay insumos cargados en `Insumos_Proyecto`.")
            else:
                proys_ins_disp = df_ins_all["Proyecto"].dropna().astype(str).unique().tolist() if "Proyecto" in df_ins_all.columns else []
                proy_filtro_ins = st.selectbox("Filtrar por Proyecto", ["Todos"] + proys_ins_disp, key="filtro_ins_tab3")
                df_ins_v = df_ins_all if proy_filtro_ins == "Todos" else df_ins_all[df_ins_all["Proyecto"].astype(str) == proy_filtro_ins]
                if not df_ins_v.empty:
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Insumos", len(df_ins_v))
                    c2.metric("Metrado Total", f"{pd.to_numeric(df_ins_v.get('Metrado', 0), errors='coerce').fillna(0).sum():,.2f}")
                    c3.metric("Ppto Base Total", f"S/ {pd.to_numeric(df_ins_v.get('Ppto_Base', 0), errors='coerce').fillna(0).sum():,.2f}")
                    c4.metric("Meta Total", f"S/ {pd.to_numeric(df_ins_v.get('Meta_Total', 0), errors='coerce').fillna(0).sum():,.2f}")
                    st.dataframe(df_ins_v, use_container_width=True)

    # ---------------- PANEL PRODUCCIÓN ----------------
    elif pagina == "prod_panel":
        st.markdown("### 📊 Panel de Producción — PPC, Avance Físico y Restricciones")
        proy_prod = proyecto_global if proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"] else st.selectbox("Proyecto a analizar en Producción", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="prod_panel_proy_sel")
        df_fases_p = obtener_fases_proyecto(libro, proy_prod)
        fases_disp = df_fases_p["Fase"].dropna().astype(str).tolist() if not df_fases_p.empty else []
        fase_filtro = st.selectbox("Filtrar por Fase del plan vigente", ["Todas las fases"] + fases_disp, key="prod_panel_fase_sel")

        df_rs_all = leer_tabla(libro, "RS_Campo")
        df_rs_p = df_rs_all[df_rs_all["Proyecto"].astype(str).str.strip().str.lower() == str(proy_prod).strip().lower()].copy() if not df_rs_all.empty and "Proyecto" in df_rs_all.columns else pd.DataFrame()
        df_rs_v = df_rs_p[df_rs_p["Fase"].astype(str).str.strip() == fase_filtro].copy() if (fase_filtro != "Todas las fases" and not df_rs_p.empty and "Fase" in df_rs_p.columns) else df_rs_p

        if df_rs_v.empty:
            st.info(f"Aún no hay registros de campo (RS) para `{proy_prod}` en el filtro seleccionado. Registra avances en 'Registro Diario / Semanal (RS)'.")
        else:
            if "Estado_Validacion" not in df_rs_v.columns: df_rs_v["Estado_Validacion"] = "Aprobado"
            df_rs_v["Estado_Validacion"] = df_rs_v["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()
            pendientes_rs = int(df_rs_v["Estado_Validacion"].str.lower().eq("pendiente").sum())
            if pendientes_rs > 0:
                st.warning(f"⏳ Hay **{pendientes_rs}** registros de avance (RS) pendientes de validación. No se incluyen en PPC/Avance hasta ser aprobados.")

            df_rs_aprob = df_rs_v[df_rs_v["Estado_Validacion"].str.lower().isin(["aprobado", "aprobada", "ok", "validado"])].copy()
            if df_rs_aprob.empty:
                st.info("No hay registros RS aprobados aún para calcular PPC y avance. Valida los registros en '✅ Validar Avance y Tareo'.")
            else:
                df_rs_aprob["Cumplio_Bool"] = df_rs_aprob.get("Cumplio", pd.Series(dtype=str)).astype(str).str.strip().str.lower().isin(["si", "sí", "1", "true"])
                total_part, cumplidas = len(df_rs_aprob), int(df_rs_aprob["Cumplio_Bool"].sum())
                ppc = round((cumplidas / total_part) * 100, 1) if total_part > 0 else 0.0
                av_plan_prom = pd.to_numeric(df_rs_aprob.get("Avance_Plan", 0), errors="coerce").fillna(0).mean()
                av_real_prom = pd.to_numeric(df_rs_aprob.get("Avance_Real", 0), errors="coerce").fillna(0).mean()
                brecha_pt = round(av_real_prom - av_plan_prom, 1)

                df_rest = leer_tabla(libro, "Restricciones_Produccion")
                rest_abiertas = 0
                if not df_rest.empty and "Proyecto" in df_rest.columns and "Estado" in df_rest.columns:
                    df_rest_p = df_rest[df_rest["Proyecto"].astype(str).str.strip().str.lower() == str(proy_prod).strip().lower()]
                    if fase_filtro != "Todas las fases" and "Fase" in df_rest_p.columns: df_rest_p = df_rest_p[df_rest_p["Fase"].astype(str).str.strip() == fase_filtro]
                    rest_abiertas = int((~df_rest_p["Estado"].astype(str).str.strip().str.lower().isin(["cerrada", "cerrado"])).sum())

                st.markdown(f'<div class="alm-kpi-grid"><div class="alm-kpi"><div class="alm-kpi-label">PPC (Cumplimiento)</div><div class="alm-kpi-val" style="color:{"#4ade80" if ppc >= 80 else ("#fbbf24" if ppc >= 65 else "#f87171")};">{ppc:.1f}%</div><div class="alm-kpi-sub">{cumplidas} de {total_part} partidas aprobadas</div></div><div class="alm-kpi"><div class="alm-kpi-label">Avance Real Promedio</div><div class="alm-kpi-val">{av_real_prom:.1f}%</div><div class="alm-kpi-sub">Plan promedio: {av_plan_prom:.1f}%</div></div><div class="alm-kpi"><div class="alm-kpi-label">Brecha Avance</div><div class="alm-kpi-val" style="color:{"#4ade80" if brecha_pt >= 0 else ("#fbbf24" if brecha_pt >= -5 else "#f87171")};">{brecha_pt:+.1f} pt</div><div class="alm-kpi-sub">Real − Plan</div></div><div class="alm-kpi"><div class="alm-kpi-label">Restricciones Abiertas</div><div class="alm-kpi-val" style="color:{"#f87171" if rest_abiertas > 0 else "#4ade80"};">{rest_abiertas}</div><div class="alm-kpi-sub">Pendientes de liberar</div></div></div>', unsafe_allow_html=True)

                col_g1, col_g2 = st.columns(2)
                with col_g1:
                    df_causas = df_rs_aprob[(~df_rs_aprob["Cumplio_Bool"]) & (df_rs_aprob.get("Causa", pd.Series(dtype=str)).astype(str).str.strip() != "") & (df_rs_aprob.get("Causa", pd.Series(dtype=str)).astype(str).str.strip().str.lower() != "nan")]
                    render_barras_svg("📉 Pareto de Causas de Incumplimiento", list(df_causas["Causa"].astype(str).value_counts().to_dict().items()) if not df_causas.empty else [], color="#f87171")
                with col_g2:
                    pares_frentes = list(df_rs_aprob["Frente"].dropna().astype(str).replace("", "Sin frente").value_counts().to_dict().items()) if "Frente" in df_rs_aprob.columns else []
                    render_barras_svg("🏗️ Registros Aprobados por Frente / Zona", pares_frentes, color="#38bdf8")

                df_ag_fase, _ = consolidar_avance_produccion(libro, proy_prod, fase_filtro if fase_filtro != "Todas las fases" else "Todas")
                col_g3, col_g4 = st.columns(2)
                with col_g3: render_barras_svg("📌 PPC por Fase (%)", [(str(r["Fase"]), float(r["PPC_Pct"])) for _, r in df_ag_fase.iterrows()] if not df_ag_fase.empty else [], color="#2dd4bf")
                with col_g4: render_barras_svg("📈 Avance Real por Fase (%)", [(str(r["Fase"]), float(r["Avance_Real_Prom"])) for _, r in df_ag_fase.iterrows()] if not df_ag_fase.empty else [], color="#60a5fa")
                if not df_ag_fase.empty:
                    st.markdown("#### Resumen Ejecutivo por Fase (solo aprobados)")
                    st.dataframe(df_ag_fase, use_container_width=True)

            st.markdown("#### Últimos registros de campo (RS) — Todos los estados")
            st.dataframe(df_rs_v.tail(20), use_container_width=True)

    # ---------------- VALIDACIÓN AVANCE Y TAREO ----------------
    elif pagina == "prod_validacion":
        if not puede_validar:
            st.error("⛔ Solo el Ing. de Producción, PMO o Gerencia pueden validar registros.")
            st.stop()
        st.markdown("### ✅ Validación de Avance (RS) y Tareo (TH)")
        st.markdown("Los registros ingresados por capataces/tareadores quedan en estado **Pendiente** y solo pasan a los consolidados oficiales cuando son **Aprobados**.")

        proys_val = lista_todos_proyectos if lista_todos_proyectos else ["Obra General"]
        if es_pmo:
            proy_val = st.selectbox("Proyecto a validar", ["Todos"] + proys_val, key="val_proy_sel")
        else:
            idx_def = 0
            if proyecto_asignado and proyecto_asignado.strip().lower() in [p.strip().lower() for p in proys_val]:
                idx_def = [p.strip().lower() for p in proys_val].index(proyecto_asignado.strip().lower())
            proy_val = st.selectbox("Proyecto a validar", proys_val, index=idx_def, key="val_proy_sel")

        if proy_val != "Todos":
            df_fases_v = obtener_fases_proyecto(libro, proy_val)
            fases_val = ["Todas"] + (df_fases_v["Fase"].dropna().astype(str).tolist() if not df_fases_v.empty else [])
        else:
            fases_val = ["Todas"]
        fase_val = st.selectbox("Fase", fases_val, key="val_fase_sel")

        tab_rs, tab_th = st.tabs(["📝 Avance RS Pendientes", "⏱️ Tareo TH Pendientes"])

        for tab_obj, hoja_val, cols_mostrar in [
            (tab_rs, "RS_Campo", ["Fecha", "Semana", "Proyecto", "Fase", "Frente", "Partida", "Avance_Plan", "Avance_Real", "Cumplio", "Causa", "Registrado_Por", "Estado_Validacion"]),
            (tab_th, "TH_Tareo", ["Fecha", "Proyecto", "Fase", "Frente", "Categoria", "HH_Plan", "HH_Real", "Costo_HH", "Registrado_Por", "Estado_Validacion"])
        ]:
            with tab_obj:
                asegurar_columnas_hoja(libro, hoja_val, HOJAS_REQUERIDAS[hoja_val])
                df_val, filas_sheet = leer_tabla_con_filas(libro, hoja_val)
                if df_val.empty:
                    st.info(f"Sin registros en `{hoja_val}`.")
                    continue
                if "Estado_Validacion" not in df_val.columns:
                    df_val["Estado_Validacion"] = "Aprobado"
                df_val["Estado_Validacion"] = df_val["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()
                df_val["_Fila_Sheet"] = filas_sheet

                df_filt = df_val.copy()
                if proy_val != "Todos" and "Proyecto" in df_filt.columns:
                    df_filt = df_filt[df_filt["Proyecto"].astype(str).str.strip().str.lower() == proy_val.strip().lower()]
                if fase_val != "Todas" and "Fase" in df_filt.columns:
                    df_filt = df_filt[df_filt["Fase"].astype(str).str.strip().str.lower() == fase_val.strip().lower()]

                df_pend = df_filt[df_filt["Estado_Validacion"].str.lower().eq("pendiente")].copy()
                st.markdown(f"**Pendientes de validación:** {len(df_pend)}")
                if df_pend.empty:
                    st.success("No hay registros pendientes en esta hoja/filtro.")
                else:
                    cols_vista = [c for c in cols_mostrar if c in df_pend.columns]
                    st.dataframe(df_pend[cols_vista], use_container_width=True)

                    opciones = df_pend.index.tolist()
                    def fmt_idx(i):
                        r = df_pend.loc[i]
                        if hoja_val == "RS_Campo":
                            return f"Fila {int(r['_Fila_Sheet'])} | {r.get('Fecha','')} | {r.get('Proyecto','')} | {r.get('Fase','')} | {r.get('Partida','')} | {r.get('Registrado_Por','')}"
                        return f"Fila {int(r['_Fila_Sheet'])} | {r.get('Fecha','')} | {r.get('Proyecto','')} | {r.get('Fase','')} | {r.get('Frente','')} | {r.get('Categoria','')} | {r.get('Registrado_Por','')}"
                    sel_idx = st.selectbox("Seleccione registro pendiente", opciones, format_func=fmt_idx, key=f"sel_val_{hoja_val}")
                    row = df_pend.loc[sel_idx]
                    fila_sheet = int(row["_Fila_Sheet"])
                    st.markdown("**Detalle del registro seleccionado:**")
                    st.write(row.drop(labels=["_Fila_Sheet"], errors="ignore").to_dict())
                    comentario = st.text_input("Comentario de validación (opcional)", key=f"com_val_{hoja_val}_{sel_idx}")
                    c_ap, c_re = st.columns(2)
                    if c_ap.button("✅ Aprobar registro", key=f"aprobar_{hoja_val}_{sel_idx}", use_container_width=True):
                        if actualizar_validacion_registro(libro, hoja_val, fila_sheet, "Aprobado", email_actual or nombre_actual, comentario):
                            st.cache_data.clear()
                            st.success("✅ Registro aprobado. Ya forma parte de los consolidados.")
                            st.rerun()
                        else: st.error("No se pudo aprobar el registro.")
                    if c_re.button("❌ Rechazar registro", key=f"rechazar_{hoja_val}_{sel_idx}", use_container_width=True):
                        if actualizar_validacion_registro(libro, hoja_val, fila_sheet, "Rechazado", email_actual or nombre_actual, comentario):
                            st.cache_data.clear()
                            st.success("❌ Registro rechazado.")
                            st.rerun()
                        else: st.error("No se pudo rechazar el registro.")

    # ---------------- REGISTRO DIARIO / SEMANAL (RS) ----------------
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
            f_met_plan = c7.number_input("Metrado Plan", min_value=0.0, value=0.0, step=0.1)
            f_met_real = c8.number_input("Metrado Real", min_value=0.0, value=0.0, step=0.1)
            f_cuadrilla = c9.number_input("Cuadrilla (N° personas)", min_value=0, value=8, step=1)
            c10, c11, c12 = st.columns(3)
            f_av_plan = c10.number_input("Avance Plan (%)", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
            f_av_real = c11.number_input("Avance Real (%)", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
            f_cumplio = c12.selectbox("¿Cumplió programación? (PPC)", ["Sí", "No"])
            c13, c14 = st.columns(2)
            f_causa = c13.selectbox("Causa de incumplimiento (si No cumplió)", ["Ninguna", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipo", "Permisos", "Subcontrata", "Otro"])
            f_resp = c14.text_input("Responsable / Capataz / Ingeniero", placeholder="Nombre")
            f_coment = st.text_input("Comentario / Observación", placeholder="Detalle de la ejecución, ocurrencias o metrado pendiente")
            if st.form_submit_button("Guardar Reporte RS"):
                if not f_partida.strip(): st.warning("Ingresa la partida o actividad.")
                else:
                    agregar_registro(libro, "RS_Campo", {
                        "Fecha": str(f_fecha), "Semana": f_semana, "Proyecto": proy_op, "Fase": fase_op, "Frente": f_frente,
                        "Piso_Sector": f_piso, "Partida": f_partida, "Unidad": f_unidad, "Metrado_Plan": f_met_plan, "Metrado_Real": f_met_real,
                        "Avance_Plan": f_av_plan, "Avance_Real": f_av_real, "Cumplio": f_cumplio, "Causa": "" if f_causa == "Ninguna" else f_causa,
                        "Cuadrilla": f_cuadrilla, "Responsable": f_resp, "Comentario": f_coment, "Registrado_Por": email_actual or nombre_actual,
                        "Estado_Validacion": "Pendiente", "Validado_Por": "", "Fecha_Validacion": "", "Comentario_Validacion": ""
                    })
                    st.cache_data.clear()
                    st.success("✅ Reporte RS guardado. Queda PENDIENTE de validación por el Ing. de Producción.")
                    st.rerun()
        st.markdown("#### Historial reciente de registros RS")
        if not df_rs.empty:
            if "Estado_Validacion" not in df_rs.columns: df_rs["Estado_Validacion"] = "Aprobado"
            df_rs["Estado_Validacion"] = df_rs["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()
            df_rs_f = df_rs[df_rs["Proyecto"].astype(str).str.strip().str.lower() == str(proy_op).strip().lower()] if "Proyecto" in df_rs.columns else df_rs
            filtro_estado = st.selectbox("Filtrar por Estado de Validación (RS)", ["Todos", "Pendiente", "Aprobado", "Rechazado"], key="filtro_estado_rs")
            if filtro_estado != "Todos":
                df_rs_f = df_rs_f[df_rs_f["Estado_Validacion"].str.lower() == filtro_estado.lower()]
            st.dataframe(df_rs_f.tail(30), use_container_width=True)
        else: st.info("Sin registros previos en RS_Campo.")

    # ---------------- AVANCE POR FASE / PARTIDAS ----------------
    elif pagina == "prod_avance":
        st.markdown("### 🏗️ Avance Consolidado por Fase y Partidas (solo registros aprobados)")
        proy_av = proyecto_global if proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"] else st.selectbox("Proyecto", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], key="av_proy_sel")
        df_fases_p = obtener_fases_proyecto(libro, proy_av)
        fases_disp = df_fases_p["Fase"].dropna().astype(str).tolist() if not df_fases_p.empty else []
        fase_filtro = st.selectbox("Fase", ["Todas las fases"] + fases_disp, key="av_fase_sel")

        df_rs_chk = leer_tabla(libro, "RS_Campo")
        if not df_rs_chk.empty and "Proyecto" in df_rs_chk.columns:
            if "Estado_Validacion" not in df_rs_chk.columns: df_rs_chk["Estado_Validacion"] = "Aprobado"
            df_rs_chk["Estado_Validacion"] = df_rs_chk["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()
            df_chk = df_rs_chk[df_rs_chk["Proyecto"].astype(str).str.strip().str.lower() == str(proy_av).strip().lower()]
            if fase_filtro != "Todas las fases" and "Fase" in df_chk.columns: df_chk = df_chk[df_chk["Fase"].astype(str).str.strip() == fase_filtro]
            pend = int(df_chk["Estado_Validacion"].str.lower().eq("pendiente").sum())
            if pend > 0: st.warning(f"⏳ Hay {pend} registros RS pendientes de validación en este proyecto/fase que NO están incluidos en el consolidado.")

        df_ag_fase, df_ag_part = consolidar_avance_produccion(libro, proy_av, fase_filtro)
        if df_ag_fase.empty and df_ag_part.empty: st.info("Aún no hay registros RS aprobados para consolidar avance en este proyecto/fase.")
        else:
            if not df_ag_fase.empty:
                st.markdown("#### Consolidado por Fase (aprobados)")
                st.dataframe(df_ag_fase, use_container_width=True)
            if not df_ag_part.empty:
                st.markdown("#### Consolidado por Partida / Actividad (aprobados)")
                st.dataframe(df_ag_part, use_container_width=True)

    # ---------------- RESTRICCIONES ----------------
    elif pagina == "prod_restricciones":
        st.markdown("### ⚠️ Restricciones de Producción (Último Planificador)")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=False)
        asegurar_columnas_hoja(libro, "Restricciones_Produccion", HOJAS_REQUERIDAS["Restricciones_Produccion"])
        df_rest = leer_tabla(libro, "Restricciones_Produccion")
        with st.form("form_restriccion"):
            st.markdown(f"**Registrar restricción** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            r1, r2, r3 = st.columns(3)
            r_fecha_reg = r1.date_input("Fecha Registro", value=date.today())
            r_frente = r2.text_input("Frente / Zona")
            r_partida = r3.text_input("Partida afectada")
            r4, r5, r6 = st.columns(3)
            r_tipo = r4.selectbox("Tipo Restricción", ["Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Permisos", "Equipo", "Clima", "Subcontrata", "Otro"])
            r_resp_lib = r5.text_input("Responsable de liberación")
            r_fecha_comp = r6.date_input("Fecha Compromiso Liberación", value=date.today() + timedelta(days=3))
            r7, r8 = st.columns(2)
            r_estado = r7.selectbox("Estado", ["Abierta", "En proceso", "Cerrada"])
            r_impacto = r8.number_input("Impacto estimado (días)", min_value=0, value=1, step=1)
            r_desc = st.text_input("Descripción de la restricción", placeholder="Ej. Falta de acero para vaciado de columnas")
            if st.form_submit_button("Guardar Restricción"):
                if not r_desc.strip(): st.warning("Ingresa la descripción de la restricción.")
                else:
                    agregar_registro(libro, "Restricciones_Produccion", {
                        "Fecha_Registro": str(r_fecha_reg), "Proyecto": proy_op, "Fase": fase_op, "Frente": r_frente,
                        "Partida": r_partida, "Tipo_Restriccion": r_tipo, "Descripcion": r_desc, "Responsable_Liberacion": r_resp_lib,
                        "Fecha_Compromiso": str(r_fecha_comp), "Estado": r_estado, "Impacto_Dias": r_impacto, "Registrado_Por": email_actual or nombre_actual
                    })
                    st.cache_data.clear()
                    st.success("✅ Restricción registrada.")
                    st.rerun()
        st.markdown("#### Restricciones registradas")
        if not df_rest.empty:
            df_rest_f = df_rest[df_rest["Proyecto"].astype(str).str.strip().str.lower() == str(proy_op).strip().lower()] if "Proyecto" in df_rest.columns else df_rest
            st.dataframe(df_rest_f.tail(30), use_container_width=True)
        else: st.info("Sin restricciones registradas.")

    # ---------------- REPORTES DE CAMPO ----------------
    elif pagina == "prod_reportes":
        st.markdown("### 📑 Reportes y Exportación de Campo / Producción")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=False)
        df_rs, df_rest, df_th = leer_tabla(libro, "RS_Campo"), leer_tabla(libro, "Restricciones_Produccion"), leer_tabla(libro, "TH_Tareo")
        df_ag_fase, df_ag_part = consolidar_avance_produccion(libro, proy_op, "Todas")
        tipo_rep = st.selectbox("Selecciona el reporte de campo", ["1. Registro Diario/Semanal (RS)", "2. Consolidado Avance por Fase (aprobados)", "3. Consolidado Avance por Partida (aprobados)", "4. Restricciones de Producción", "5. Tareo (TH)"])
        df_exp = df_rs if tipo_rep.startswith("1") else (df_ag_fase if tipo_rep.startswith("2") else (df_ag_part if tipo_rep.startswith("3") else (df_rest if tipo_rep.startswith("4") else df_th)))
        if not df_exp.empty:
            if "Proyecto" in df_exp.columns: df_exp = df_exp[df_exp["Proyecto"].astype(str).str.strip().str.lower() == str(proy_op).strip().lower()]
            st.dataframe(df_exp, use_container_width=True)
            st.download_button("⬇️ Descargar reporte CSV (Excel compatible)", data=df_exp.to_csv(index=False).encode("utf-8-sig"), file_name=f"campo_{tipo_rep[:1]}_{proy_op.replace(' ', '_')}.csv", mime="text/csv", use_container_width=True)
        else: st.info("No hay datos para el reporte seleccionado en este proyecto.")

    # ---------------- TAREO (TH) ----------------
    elif pagina == "plan_th":
        st.markdown("### ⏱️ Tareo de Horas Hombre (TH) e ISP")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=False)
        asegurar_columnas_hoja(libro, "TH_Tareo", HOJAS_REQUERIDAS["TH_Tareo"])
        df_th = leer_tabla(libro, "TH_Tareo")
        if not df_th.empty and {"HH_Plan", "HH_Real"}.issubset(df_th.columns):
            if "Estado_Validacion" not in df_th.columns: df_th["Estado_Validacion"] = "Aprobado"
            df_th["Estado_Validacion"] = df_th["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()
            df_th_p = df_th[df_th["Proyecto"].astype(str).str.strip().str.lower() == str(proy_op).strip().lower()] if "Proyecto" in df_th.columns else df_th
            df_th_aprob = df_th_p[df_th_p["Estado_Validacion"].str.lower().isin(["aprobado", "aprobada", "ok", "validado"])]
            hh_p, hh_r = pd.to_numeric(df_th_aprob["HH_Plan"], errors="coerce").fillna(0).sum(), pd.to_numeric(df_th_aprob["HH_Real"], errors="coerce").fillna(0).sum()
            isp = round(hh_p / hh_r, 2) if hh_r > 0 else 0.0
        else: hh_p, hh_r, isp = 0.0, 0.0, 0.0
        c1, c2, c3 = st.columns(3)
        c1.metric("HH Programadas (aprobadas)", f"{hh_p:,.1f}")
        c2.metric("HH Reales (aprobadas)", f"{hh_r:,.1f}")
        c3.metric("ISP", f"{isp:.2f}")
        with st.form("form_th"):
            st.markdown(f"**Registrar tareo** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            c1, c2 = st.columns(2)
            t_fecha = c1.date_input("Fecha", value=date.today())
            t_frente = c2.text_input("Frente / Cuadrilla")
            c3, c4, c5 = st.columns(3)
            t_cat = c3.selectbox("Categoría", ["Operario", "Oficial", "Peón", "Subcontrata", "Supervisión"])
            t_hhp = c4.number_input("HH Programadas", min_value=0.0, value=8.0, step=0.5)
            t_hhr = c5.number_input("HH Reales", min_value=0.0, value=8.0, step=0.5)
            c6, c7 = st.columns(2)
            t_costo = c6.number_input("Costo por HH (S/)", min_value=0.0, value=25.0, step=1.0)
            t_obs = c7.text_input("Observación")
            if st.form_submit_button("Guardar Tareo TH"):
                agregar_registro(libro, "TH_Tareo", {
                    "Fecha": str(t_fecha), "Proyecto": proy_op, "Fase": fase_op, "Frente": t_frente,
                    "Categoria": t_cat, "HH_Plan": t_hhp, "HH_Real": t_hhr, "Costo_HH": t_costo,
                    "Comentario": t_obs, "Registrado_Por": email_actual or nombre_actual,
                    "Estado_Validacion": "Pendiente", "Validado_Por": "", "Fecha_Validacion": "", "Comentario_Validacion": ""
                })
                st.cache_data.clear()
                st.success("✅ Tareo TH guardado. Queda PENDIENTE de validación por el Ing. de Producción.")
                st.rerun()
        if not df_th.empty:
            if "Estado_Validacion" not in df_th.columns: df_th["Estado_Validacion"] = "Aprobado"
            df_th["Estado_Validacion"] = df_th["Estado_Validacion"].fillna("Aprobado").astype(str).str.strip()
            df_th_f = df_th[df_th["Proyecto"].astype(str).str.strip().str.lower() == str(proy_op).strip().lower()] if "Proyecto" in df_th.columns else df_th
            filtro_estado_th = st.selectbox("Filtrar por Estado de Validación (TH)", ["Todos", "Pendiente", "Aprobado", "Rechazado"], key="filtro_estado_th")
            if filtro_estado_th != "Todos":
                df_th_f = df_th_f[df_th_f["Estado_Validacion"].str.lower() == filtro_estado_th.lower()]
            st.dataframe(df_th_f.tail(25), use_container_width=True)

    # ---------------- LOGÍSTICA: PANEL ----------------
    elif pagina == "log_panel":
        st.markdown("### 📊 Panel Logística — Stocks, Costos Incurridos y RO por Fase")
        df_plan_global, hoja_fases_det = obtener_plan_fases(libro)
        if hoja_fases_det: st.caption(f"Plan de fases leído desde la hoja existente: **`{hoja_fases_det}`**")
        proys_con_fases = df_plan_global["Proyecto"].dropna().unique().tolist() if not df_plan_global.empty else []
        proys_disp = proys_con_fases if proys_con_fases else (lista_todos_proyectos if lista_todos_proyectos else ["Obra General"])
        proy_analisis = proyecto_global if (proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"] and proyecto_global in proys_disp) else st.selectbox("Proyecto para análisis de RO / Fase", proys_disp, key="panel_proy_sel")
        df_ro = calcular_ro_fases(libro, proy_analisis)
        if df_ro.empty: st.warning(f"No se encontraron fases registradas en el plan para `{proy_analisis}`. Cárgalas en 'Carga de Insumos y Fases'.")
        else:
            fase_analisis = st.selectbox("Filtrar por Fase del plan vigente", ["Todas las fases (Consolidado RO)"] + df_ro["Fase"].astype(str).tolist(), key="panel_fase_sel")
            df_ro_v = df_ro if fase_analisis == "Todas las fases (Consolidado RO)" else df_ro[df_ro["Fase"].astype(str) == fase_analisis].copy()
            presup_tot, ingreso_tot, costo_tot = df_ro_v["Presupuesto_Fase"].sum(), df_ro_v["Ingreso_Base"].sum(), df_ro_v["Costo_Incurrido"].sum()
            meta_tot = df_ro_v.get("Meta_Insumos_Fase", pd.Series([0])).sum()
            ro_s_tot = ingreso_tot - costo_tot
            ro_pct_tot = round((ro_s_tot / ingreso_tot) * 100, 1) if ingreso_tot > 0 else 0.0
            desv_pct_tot = round(((costo_tot / presup_tot) - 1.0) * 100, 1) if presup_tot > 0 else 0.0

            df_stock = leer_tabla(libro, "Inventario_Stock")
            if not df_stock.empty:
                df_stock["Stock_Actual_Num"] = pd.to_numeric(df_stock.get("Stock_Actual", 0), errors="coerce").fillna(0.0)
                df_stock["Stock_Minimo_Num"] = pd.to_numeric(df_stock.get("Stock_Minimo", 0), errors="coerce").fillna(0.0)
                df_stock["Costo_Unit_Num"] = pd.to_numeric(df_stock.get("Costo_Unitario", 0), errors="coerce").fillna(0.0)
                df_stock["Valorizado"] = df_stock["Stock_Actual_Num"] * df_stock["Costo_Unit_Num"]
                stock_val, criticos = df_stock["Valorizado"].sum(), int((df_stock["Stock_Actual_Num"] <= df_stock["Stock_Minimo_Num"]).sum())
            else: stock_val, criticos = 0.0, 0

            st.markdown(f'<div class="alm-kpi-grid"><div class="alm-kpi"><div class="alm-kpi-label">Costo Incurrido ({proy_analisis})</div><div class="alm-kpi-val">S/ {costo_tot:,.2f}</div><div class="alm-kpi-sub">Desviación vs Presup: {desv_pct_tot:+.1f}%</div></div><div class="alm-kpi"><div class="alm-kpi-label">Ppto Base / Ingreso</div><div class="alm-kpi-val">S/ {presup_tot:,.2f}</div><div class="alm-kpi-sub">Ingreso Base: S/ {ingreso_tot:,.2f} · Meta: S/ {meta_tot:,.2f}</div></div><div class="alm-kpi"><div class="alm-kpi-label">RO Estimado</div><div class="alm-kpi-val" style="color:{"#4ade80" if ro_pct_tot >= 15 else ("#fbbf24" if ro_pct_tot >= 0 else "#f87171")};">{ro_pct_tot:.1f}%</div><div class="alm-kpi-sub">S/ {ro_s_tot:,.2f} margen</div></div><div class="alm-kpi"><div class="alm-kpi-label">Stock Valorizado</div><div class="alm-kpi-val">S/ {stock_val:,.2f}</div><div class="alm-kpi-sub">{criticos} ítems críticos/bajos</div></div></div>', unsafe_allow_html=True)

            cg1, cg2 = st.columns(2)
            with cg1: render_barras_svg("💸 Costo Incurrido por Fase (S/)", [(str(r["Fase"]), float(r["Costo_Incurrido"])) for _, r in df_ro_v.sort_values("Orden").iterrows()], color="#38bdf8")
            with cg2: render_barras_svg("📈 RO Estimado por Fase (%)", [(str(r["Fase"]), float(r["RO_Pct"])) for _, r in df_ro_v.sort_values("Orden").iterrows()], color="#2dd4bf")
            cg3, cg4 = st.columns(2)
            with cg3:
                pares_st_cat = [(str(k), float(v)) for k, v in df_stock.groupby("Categoria")["Valorizado"].sum().sort_values(ascending=False).items()] if (not df_stock.empty and "Categoria" in df_stock.columns) else []
                render_barras_svg("📦 Valorización de Stock por Categoría (S/)", pares_st_cat, color="#60a5fa")
            with cg4:
                df_cs_all = leer_tabla(libro, "CS_Compras")
                pares_est = list(df_cs_all[df_cs_all["Proyecto"].astype(str).str.strip().str.lower() == str(proy_analisis).strip().lower()]["Estado"].astype(str).value_counts().to_dict().items()) if (not df_cs_all.empty and "Proyecto" in df_cs_all.columns and "Estado" in df_cs_all.columns) else []
                render_barras_svg("📌 Requerimientos por Estado", pares_est, color="#fbbf24")
            cols_show = [c for c in ["Fase", "Peso_Pct", "Presupuesto_Fase", "Ppto_Insumos_Fase", "Meta_Insumos_Fase", "Ingreso_Base", "Costo_Incurrido", "Costo_Logistica", "Desviacion_S/", "Desviacion_Pct", "RO_S/", "RO_Pct", "Semaforo_RO"] if c in df_ro.columns]
            st.dataframe(df_ro[cols_show], use_container_width=True)

    # ---------------- LOGÍSTICA: COMPRAS ----------------
    elif pagina == "log_compras":
        st.markdown("### 📝 Requerimientos y Compras")
        df_cs = leer_tabla(libro, "CS_Compras")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=True)
        with st.form("form_cs_reg"):
            st.markdown(f"**Registro** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            c1, c2, c3 = st.columns(3)
            c_fecha, c_cod, c_est = c1.date_input("Fecha", value=date.today()), c2.text_input("Código Requerimiento", placeholder="Ej. REQ-001"), c3.selectbox("Estado", ["Pendiente", "Cotizado", "Aprobado", "Comprado", "Recibido", "Observado"])
            c4, c5, c6, c7 = st.columns([2.2, 1.3, 1.2, 1.0])
            c_desc, c_cat = c4.text_input("Descripción del material o servicio"), c5.selectbox("Categoría", ["Acero", "Concreto", "Agregados", "Acabados", "Instalaciones", "Servicios", "Seguridad", "Otros"])
            c_cant, c_unid = c6.number_input("Cantidad", min_value=0.0, value=1.0, step=1.0), c7.selectbox("Unidad", ["und", "m³", "m²", "kg", "tn", "bolsa", "glb"])
            c8, c9, c10 = st.columns(3)
            c_mp, c_mr, c_prov = c8.number_input("Monto Presupuestado (S/)", min_value=0.0, value=0.0, step=100.0), c9.number_input("Monto Real (S/)", min_value=0.0, value=0.0, step=100.0), c10.text_input("Proveedor")
            c_coment = st.text_input("Comentario")
            if st.form_submit_button("Guardar Registro"):
                if not c_desc.strip(): st.warning("Ingresa la descripción.")
                else:
                    agregar_registro(libro, "CS_Compras", {"Fecha": str(c_fecha), "Proyecto": proy_op, "Fase": fase_op, "Codigo_Req": c_cod or f"REQ-{datetime.now().strftime('%H%M%S')}", "Descripcion": c_desc, "Categoria": c_cat, "Cantidad": c_cant, "Unidad": c_unid, "Monto_Presupuestado": c_mp, "Monto_Real": c_mr, "Estado": c_est, "Proveedor": c_prov, "Registrado_Por": email_actual or nombre_actual, "Comentario": c_coment})
                    st.cache_data.clear()
                    st.success("✅ Requerimiento guardado.")
                    st.rerun()
        if not df_cs.empty:
            cols_vista = [c for c in ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Descripcion", "Categoria", "Cantidad", "Unidad", "Estado", "Monto_Presupuestado", "Monto_Real", "Proveedor"] if c in df_cs.columns]
            st.dataframe(df_cs[cols_vista].tail(30), use_container_width=True)
        else: st.info("Sin registros aún.")

    # ---------------- LOGÍSTICA: STOCK ----------------
    elif pagina == "log_stock":
        st.markdown("### 📦 Inventario y Stock")
        df_stock = leer_tabla(libro, "Inventario_Stock")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=True)
        with st.form("form_stock_item"):
            st.markdown(f"**Material** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            s1, s2, s3 = st.columns(3)
            st_cod, st_cat, st_unid = s1.text_input("Código", placeholder="Ej. MAT-001"), s2.selectbox("Categoría", ["Acero", "Concreto", "Agregados", "Acabados", "Instalaciones", "Seguridad", "Otros"]), s3.selectbox("Unidad", ["und", "m³", "m²", "kg", "tn", "bolsa"])
            st_mat = st.text_input("Material / Descripción")
            s4, s5, s6, s7 = st.columns(4)
            st_act, st_min = s4.number_input("Stock Actual", min_value=0.0, value=0.0, step=1.0), s5.number_input("Stock Mínimo", min_value=0.0, value=10.0, step=1.0)
            st_costo_u, st_ubic = s6.number_input("Costo Unitario (S/)", min_value=0.0, value=0.0, step=1.0), s7.text_input("Ubicación")
            if st.form_submit_button("Guardar Material"):
                if not st_mat.strip(): st.warning("Ingresa el nombre del material.")
                else:
                    estado_st = "Agotado" if st_act <= 0 else ("Stock Bajo" if st_act <= st_min else "OK")
                    agregar_registro(libro, "Inventario_Stock", {"Codigo": st_cod or f"MAT-{datetime.now().strftime('%H%M%S')}", "Material": st_mat, "Categoria": st_cat, "Fase": fase_op, "Unidad": st_unid, "Stock_Actual": st_act, "Stock_Minimo": st_min, "Costo_Unitario": st_costo_u, "Ubicacion": st_ubic, "Ultima_Actualizacion": datetime.now().strftime("%Y-%m-%d %H:%M"), "Estado": estado_st})
                    st.cache_data.clear()
                    st.success("✅ Material registrado.")
                    st.rerun()
        if not df_stock.empty:
            df_st = df_stock.copy()
            df_st["Stock_Actual_Num"] = pd.to_numeric(df_st.get("Stock_Actual", 0), errors="coerce").fillna(0.0)
            df_st["Stock_Minimo_Num"] = pd.to_numeric(df_st.get("Stock_Minimo", 0), errors="coerce").fillna(0.0)
            df_st["Costo_Unit_Num"] = pd.to_numeric(df_st.get("Costo_Unitario", 0), errors="coerce").fillna(0.0)
            df_st["Valorizado"] = df_st["Stock_Actual_Num"] * df_st["Costo_Unit_Num"]
            st.dataframe(df_st, use_container_width=True)
        else: st.info("Sin materiales en inventario.")

    # ---------------- LOGÍSTICA: KARDEX ----------------
    elif pagina == "log_kardex":
        st.markdown("### 🔄 Movimientos / Kardex")
        df_mov, df_stock = leer_tabla(libro, "CS_Movimientos"), leer_tabla(libro, "Inventario_Stock")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=True)
        lista_codigos = df_stock["Codigo"].dropna().astype(str).tolist() if not df_stock.empty and "Codigo" in df_stock.columns else []
        with st.form("form_stock_mov"):
            st.markdown(f"**Movimiento** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            m1, m2, m3 = st.columns(3)
            m_tipo, m_cod_sel = m1.selectbox("Tipo Movimiento", ["Entrada", "Salida", "Ajuste", "Devolución"]), m2.selectbox("Código en Catálogo", ["-- Seleccionar --"] + lista_codigos)
            m_cod_libre = m3.text_input("O Código Manual")
            m_cod = m_cod_libre.strip() or ("" if m_cod_sel == "-- Seleccionar --" else m_cod_sel)
            m4, m5, m6 = st.columns(3)
            m_cant, m_costo_u, m_doc = m4.number_input("Cantidad", min_value=0.1, value=1.0, step=1.0), m5.number_input("Costo Unitario (S/)", min_value=0.0, value=0.0, step=1.0), m6.text_input("Documento Ref.")
            m7, m8 = st.columns(2)
            m_proy_dest, m_resp = m7.text_input("Obra destino/origen", value=proy_op), m8.text_input("Responsable", value=nombre_actual)
            m_obs = st.text_input("Observación")
            if st.form_submit_button("Registrar y Actualizar Stock"):
                if not m_cod.strip(): st.warning("Selecciona o ingresa código.")
                else:
                    agregar_registro(libro, "CS_Movimientos", {"Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "Proyecto": proy_op, "Fase": fase_op, "Codigo": m_cod, "Material": m_cod, "Tipo_Movimiento": m_tipo, "Cantidad": m_cant, "Unidad": "und", "Costo_Unitario": m_costo_u, "Costo_Total": round(m_cant * m_costo_u, 2), "Proyecto_Destino": m_proy_dest, "Documento_Ref": m_doc, "Responsable": m_resp, "Observacion": m_obs})
                    actualizar_stock_kardex(libro, m_cod, m_tipo, m_cant)
                    st.cache_data.clear()
                    st.success("✅ Movimiento registrado y stock actualizado.")
                    st.rerun()
        if not df_mov.empty: st.dataframe(df_mov.tail(30), use_container_width=True)
        else: st.info("Sin movimientos registrados.")

    # ---------------- LOGÍSTICA: RECEPCIÓN ----------------
    elif pagina == "log_recepcion":
        st.markdown("### ✅ Recepción y Control de Calidad")
        df_rec = leer_tabla(libro, "CS_Recepciones")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=True)
        with st.form("form_recepcion"):
            st.markdown(f"**Recepción** · Proyecto: `{proy_op}` | Fase: `{fase_op}`")
            r1, r2, r3 = st.columns(3)
            r_fecha, r_req, r_guia = r1.date_input("Fecha Recepción", value=date.today()), r2.text_input("Código Requerimiento"), r3.text_input("Guía / Factura")
            r4, r5, r6, r7 = st.columns([2.2, 1.2, 1.2, 1.2])
            r_mat, r_ped, r_rec, r_conf = r4.text_input("Material / Descripción"), r5.number_input("Cant. Pedida", min_value=0.0, value=1.0, step=1.0), r6.number_input("Cant. Recibida", min_value=0.0, value=1.0, step=1.0), r7.selectbox("Conformidad", ["Conforme", "Observado", "Rechazado"])
            r8, r9 = st.columns(2)
            r_resp, r_obs = r8.text_input("Responsable", value=nombre_actual), r9.text_input("Observación")
            if st.form_submit_button("Guardar Recepción"):
                if not r_mat.strip(): st.warning("Ingresa material recibido.")
                else:
                    agregar_registro(libro, "CS_Recepciones", {"Fecha": str(r_fecha), "Proyecto": proy_op, "Fase": fase_op, "Codigo_Req": r_req, "Material": r_mat, "Cant_Pedida": r_ped, "Cant_Recibida": r_rec, "Conformidad": r_conf, "Guia_Factura": r_guia, "Responsable": r_resp, "Observacion": r_obs})
                    st.cache_data.clear()
                    st.success("✅ Recepción registrada.")
                    st.rerun()
        if not df_rec.empty: st.dataframe(df_rec.tail(30), use_container_width=True)
        else: st.info("Sin recepciones registradas.")

    # ---------------- LOGÍSTICA: REPORTES ----------------
    elif pagina == "log_reportes":
        st.markdown("### 📑 Reportes y Exportación (CSV / Excel)")
        proy_op, fase_op, _ = resolver_proyecto_y_fase(permitir_todas=True)
        df_cs, df_stock, df_mov, df_rec, df_ins = leer_tabla(libro, "CS_Compras"), leer_tabla(libro, "Inventario_Stock"), leer_tabla(libro, "CS_Movimientos"), leer_tabla(libro, "CS_Recepciones"), leer_tabla(libro, "Insumos_Proyecto")
        df_ro = calcular_ro_fases(libro, proy_op)
        tipo_reporte = st.selectbox("Selecciona el reporte a descargar", ["1. Consolidado RO por Fase", "2. Requerimientos y Compras (CS)", "3. Inventario y Stock Valorizado", "4. Movimientos / Kardex", "5. Recepciones y Calidad", "6. Insumos Consolidados (Metrado / Ppto Base / Meta)"])
        df_exp = df_ro if tipo_reporte.startswith("1") else (df_cs if tipo_reporte.startswith("2") else (df_stock.copy() if tipo_reporte.startswith("3") else (df_mov if tipo_reporte.startswith("4") else (df_rec if tipo_reporte.startswith("5") else df_ins))))
        if not df_exp.empty:
            if tipo_reporte.startswith("3") and "Valorizado" not in df_exp.columns:
                df_exp["Valorizado"] = pd.to_numeric(df_exp.get("Stock_Actual", 0), errors="coerce").fillna(0) * pd.to_numeric(df_exp.get("Costo_Unitario", 0), errors="coerce").fillna(0)
            if "Proyecto" in df_exp.columns and proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"]:
                df_exp = df_exp[df_exp["Proyecto"].astype(str).str.strip() == proyecto_global]
            st.dataframe(df_exp, use_container_width=True)
            st.download_button("⬇️ Descargar reporte en CSV (Excel compatible)", data=df_exp.to_csv(index=False).encode("utf-8-sig"), file_name=f"reporte_{tipo_reporte[:1]}_{proy_op.replace(' ', '_')}.csv", mime="text/csv", use_container_width=True)
        else: st.info("No hay datos disponibles para el reporte seleccionado.")

    # ---------------- ETL GENÉRICO ----------------
    elif pagina == "admin_carga":
        st.markdown("### 📥 Carga Masiva de Datos (ETL) a Google Sheets")
        with st.form("form_etl"):
            hojas_disponibles = [ws.title for ws in libro.worksheets()]
            hoja_destino = st.selectbox("Hoja destino", hojas_disponibles)
            modo = st.radio("Modo de carga", ["Añadir filas al final", "Reemplazar toda la hoja"], horizontal=True)
            archivo = st.file_uploader("Sube archivo CSV o Excel (.xlsx)", type=["csv", "xlsx", "xls"])
            procesar = st.form_submit_button("Procesar Carga ETL")
            if procesar:
                if archivo is None: st.warning("Selecciona un archivo primero.")
                else:
                    try:
                        df_subido = pd.read_csv(archivo) if archivo.name.lower().endswith(".csv") else pd.read_excel(archivo)
                        validar_columnas_carga(libro.worksheet(hoja_destino).row_values(1), [str(c) for c in df_subido.columns], modo == "Reemplazar toda la hoja")
                        if modo == "Reemplazar toda la hoja":
                            reemplazar_hoja(libro, hoja_destino, df_subido)
                            filas_proc = len(df_subido)
                        else:
                            ws = obtener_o_crear_hoja(libro, hoja_destino)
                            encabezados = ws.row_values(1) or df_subido.columns.tolist()
                            if not ws.row_values(1): ws.append_row(encabezados)
                            ws.append_rows([[str(row.get(c, "")) if pd.notna(row.get(c, "")) else "" for c in encabezados] for _, row in df_subido.iterrows()])
                            filas_proc = len(df_subido)
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": hoja_destino, "Modo": modo, "Filas": filas_proc, "Estado": "OK"})
                        st.cache_data.clear()
                        st.success(f"✅ Carga completada: {filas_proc} filas en `{hoja_destino}`.")
                    except Exception as e: st.error(f"Error procesando archivo: {e}")
        df_logs = leer_tabla(libro, "ETL_Logs")
        if not df_logs.empty:
            st.markdown("#### Bitácora reciente de cargas")
            st.dataframe(df_logs.tail(15), use_container_width=True)

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
