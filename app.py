import re
import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import timedelta
from urllib.parse import quote
import base64, html, io, hashlib, uuid
import altair as alt
from PIL import Image
import streamlit.components.v1 as components
import pmo_datos as D

# =========================================================================
# CONFIGURACIÓN INICIAL
# =========================================================================
st.set_page_config(page_title="PMO | SEMBRA", layout="wide", page_icon="🏗️", initial_sidebar_state="auto")

DOMINIO_CORREO = "@sembra.pe"
# Se aceptan ambos dominios: quien decide si entra es la hoja Usuarios_Roles, donde el correo debe estar registrado.
DOMINIOS_ACEPTADOS = (DOMINIO_CORREO, "@sembra.com")
CORREO_SOPORTE = "sistemas@sembra.com"
TITULO_SISTEMA = "GESTIÓN DE EJECUCIÓN DE OBRAS"
SHEET_ID = "1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8"

HOJAS_REQUERIDAS = {
    "Maestro_Proyectos": ["ID_Proyecto", "Nombre_Proyecto", "Prefijo", "Ubicacion", "Estado", "Inicio", "Fin"],
    "Usuarios_Roles": ["Email", "Nombre", "Rol", "Proyecto_Asignado", "Contraseña", "Celular"],
    "Insumos_Proyecto": ["Proyecto", "Fase", "Codigo", "Material", "Categoria", "Unidad", "Metrado", "Ppto_Unitario_Base", "Ppto_Base", "Meta_Unidad", "Meta_Total", "Stock_Minimo", "Registrado_Por", "Fecha_Carga", "Suministra", "Compra_Plan"],
    "RS_Campo": ["Fecha", "Semana", "Proyecto", "Fase", "Frente", "Piso_Sector", "Partida", "Unidad", "Metrado_Plan", "Metrado_Real", "Avance_Plan", "Avance_Real", "Cumplio", "Causa", "Cuadrilla", "Responsable", "Comentario", "Registrado_Por", "Codigo_Partida"] + D.COLS_REGISTRO + ["Ejecuta", "Subfase", "Subcontratista", "Etapa"],
    "Restricciones_Produccion": ["Fecha_Registro", "Proyecto", "Fase", "Frente", "Partida", "Tipo_Restriccion", "Descripcion", "Responsable_Liberacion", "Fecha_Compromiso", "Estado", "Impacto_Dias", "Registrado_Por", "Id_Registro", "Subfase", "Codigo_Partida", "Fecha_Levantamiento", "Sustento", "Historial"],
    "TH_Tareo": ["Fecha", "Proyecto", "Fase", "Frente", "Categoria", "HH_Plan", "HH_Real", "Costo_HH", "Comentario", "Registrado_Por"] + D.COLS_REGISTRO + ["Codigo_Partida", "Partida", "Unidad", "HH_Extra", "Trabajadores", "Detalle", "Subfase"],
    "CS_Compras": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Descripcion", "Categoria", "Cantidad", "Unidad", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por", "Comentario", "Compra_Plan", "Recurso", "Destino"] + D.COLS_REGISTRO + ["Subfase"],
    "Inventario_Stock": ["Codigo", "Material", "Categoria", "Fase", "Unidad", "Stock_Actual", "Stock_Minimo", "Costo_Unitario", "Ubicacion", "Ultima_Actualizacion", "Estado", "Proyecto"],
    "CS_Movimientos": ["Fecha", "Proyecto", "Fase", "Codigo", "Material", "Tipo_Movimiento", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total", "Proyecto_Destino", "Documento_Ref", "Responsable", "Observacion", "Registrado_Por"] + D.COLS_REGISTRO + ["Proveedor", "Codigo_Req", "Codigo_Partida", "Partida", "Subfase"],
    "CS_Recepciones": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Material", "Cant_Pedida", "Cant_Recibida", "Conformidad", "Guia_Factura", "Responsable", "Observacion", "Registrado_Por"] + D.COLS_REGISTRO + ["Subfase"],
    "ETL_Logs": ["Fecha_Hora", "Usuario", "Hoja", "Modo", "Filas", "Estado"],
    "Config_Reportes": D.COLS_CONFIG,
    "Cumplimiento_Reportes": ["Fecha", "Email", "Codigo", "Proyecto", "Motivo", "Fecha_Hora"],
    "Cierres_Mensuales": D.COLS_CIERRE,
    **D.TABLAS_FORMATOS, **D.TABLAS_CONTROL,
}

HOJAS_CANDIDATAS_FASES = ["Fases_Proyecto", "Maestro_Fases", "Plan_Fases", "Fases", "Planificacion_Fases", "EDT_Fases", "Cronograma_Fases"]
COLUMNAS_FASES = ["Proyecto", "Fase", "Orden", "Peso_Pct", "Presupuesto_Fase", "Ingreso_Fase", "Avance_Plan", "Avance_Real", "Responsable", "Estado"]
ROLES_CAMPO = ["produccion", "capataz"]
# Pantallas de cada función sin menú propio. La primera es la de inicio.
P_CAMPO, P_ALMACEN = "CAMPO Y PRODUCCION", "ALMACEN Y LOGISTICA"
MENU_ROL = {
    "proyectos": {P_CAMPO: [("📊 Panel de Producción (Inicio)", "prod_panel"), ("📈 Avance y SPI", "prod_avance"), ("⚠️ Restricciones", "prod_restricciones")]},
    "ssoma": {P_CAMPO: [("📊 Panel de Producción (Inicio)", "prod_panel"), ("⚠️ Restricciones", "prod_restricciones")]},
    "oficina_tecnica": {P_CAMPO: [("📊 Panel de Producción (Inicio)", "prod_panel"), ("📈 Avance y SPI", "prod_avance"), ("⚠️ Restricciones", "prod_restricciones"), ("📐 Productividad (ISP)", "prod_isp"), ("🧱 Control de concreto", "prod_concreto"), ("👷 Personal y planilla", "plan_personal"), ("📑 Reportes de Campo", "prod_reportes")],
                        "COSTO": [("📈 Resultado Operativo (RO)", "ro_obra")],
                        P_ALMACEN: [("📊 Panel Logística", "log_panel"), ("📦 Inventario y Stock", "log_stock"), ("📑 Reportes y Exportación", "log_reportes")]},
    "administracion": {"PERSONAL Y COMPRAS": [("👷 Personal y planilla (Inicio)", "plan_personal"), ("⏱️ Tareo faseado (TH)", "plan_th"), ("📝 Requerimientos y Compras", "log_compras"), ("🔄 Ingresos y salidas", "log_kardex"), ("✅ Recepción y Calidad", "log_recepcion")]},
    "almacen": {P_ALMACEN: [("🔄 Ingresos y salidas (Inicio)", "log_kardex"), ("📦 Inventario y Stock", "log_stock"), ("✅ Recepción y Calidad", "log_recepcion"), ("📝 Requerimientos y Compras", "log_compras")]},
}
# Funciones que no ven los montos del presupuesto meta.
SIN_MONTOS = ROLES_CAMPO + ["proyectos", "ssoma", "almacen"]
UNIDADES = ["m2", "m3", "ml", "und", "kg", "tn", "bol", "gln", "glb", "pto", "mes"]

# Registros que pasan por validación: nombre, columnas que se muestran y campos que el autor puede corregir.
VALIDABLES = {
    "RS_Campo": ("📝 Avance (RS)", ["Fecha", "Proyecto", "Codigo_Partida", "Partida", "Etapa", "Metrado_Real", "Unidad", "Ejecuta", "Subcontratista", "Al_Aprobar", "Piso_Sector", "Subfase", "Metrado_Plan", "Cumplio", "Causa", "Registrado_Por"], ["Etapa", "Metrado_Plan", "Metrado_Real", "Ejecuta", "Subcontratista", "Piso_Sector", "Causa", "Comentario"]),
    "TH_Tareo": ("⏱️ Tareo (TH)", ["Fecha", "Proyecto", "Subfase", "Codigo_Partida", "Partida", "HH_Real", "HH_Extra", "Obreros", "Comentario", "Registrado_Por"], ["HH_Real", "Comentario"]),
    "Concreto_Vaciados": ("🧱 Concreto", ["Fecha", "Proyecto", "Etapa", "Elemento", "M3_Teorico", "M3_Recibido", "Material", "Guias", "Subfase", "Partida", "Comentario", "Registrado_Por"], ["Elemento", "M3_Teorico", "M3_Recibido", "Guias", "Comentario"]),
    "CS_Compras": ("🧾 Compras", ["Fecha", "Proyecto", "Fase", "Subfase", "Codigo_Req", "Descripcion", "Cantidad", "Unidad", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por"], ["Cantidad", "Monto_Real", "Proveedor", "Comentario"]),
    "CS_Movimientos": ("🔄 Ingresos y salidas", ["Fecha", "Proyecto", "Fase", "Subfase", "Codigo", "Material", "Tipo_Movimiento", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total", "Documento_Ref", "Responsable", "Partida", "Proveedor", "Registrado_Por"], ["Cantidad", "Costo_Unitario", "Documento_Ref", "Observacion"]),
    "CS_Recepciones": ("✅ Recepciones", ["Fecha", "Proyecto", "Fase", "Subfase", "Codigo_Req", "Material", "Cant_Pedida", "Cant_Recibida", "Conformidad", "Guia_Factura", "Registrado_Por"], ["Cant_Recibida", "Guia_Factura", "Observacion"]),
    "Planilla_Semanal": ("👷 Planilla", ["Fecha", "Proyecto", "Tipo", "Trabajador", "Categoria", "Fase", "Trabajadores", "HH_Pagadas", "Costo_Total", "Fecha_Pago", "Estado", "Registrado_Por"], ["Trabajadores", "HH_Pagadas", "Costo_Total", "Comentario"]),
    "Flujo_Movimientos": ("💵 Caja", ["Fecha", "Proyecto", "Tipo", "Concepto", "Monto", "Documento", "Comentario", "Registrado_Por"], ["Monto", "Documento", "Comentario"]),
}
HOJAS_RESTRICCION = ("Restricciones_Produccion", "Meta_Subfase", "Partidas_Proyecto", "Contratos_SC", "RS_Campo", "Usuarios_Roles", "Cumplimiento_Reportes")
ICONO_REST = {"Por confirmar": "🟣", "Vencida": "🔴", "Vence en 7 días": "🟠", "En plazo": "🔵", "Sin fecha": "⚪", "Anulada": "⚫"}
NOMBRES_CONCRETO = {"M3_Teorico": "m³ plano", "M3_Recibido": "m³ mixers", "M3_Reusado": "m³ aprovechado"}
NOMBRES_VACIADOS = {**NOMBRES_CONCRETO, "Material": "Resistencia", "Desperdicio": "Desperdicio (m³)", "Desperdicio_Pct": "Desperdicio (%)", "Ppto_Pct": "Presupuestado (%)", "Precio": "Precio (S/ por m³)", "Origen_Precio": "Origen del precio", "Costo": "Costo (S/)", "Perdida": "Costo del desperdicio (S/)", "Guias": "Guías", "Estado_Validacion": "Validación", "Comentario": "Causa de la diferencia",
                    "Dia_Pct": "Desperdicio del día (%)", "Acum_Pct": "Desperdicio acumulado (%)"}
NOMBRES_RS = {"Codigo_Partida": "Ítem", "Metrado_Real": "Ejecutado", "Unidad": "Und", "Ejecuta": "In house o SC", "Subcontratista": "Nombre del SC", "Estado_Validacion": "Estado", "Piso_Sector": "Elemento o sector", "Metrado_Plan": "Programado", "Cumplio": "Cumplió", "Comentario_Validacion": "Observación", "Registrado_Por": "Registró", "Al_Aprobar": "Avance al aprobar (%)"}
NOMBRES_AVANCE = {"Avance_Real": "Avance (%)", "Avance_Plan": "Plan (%)", "Meta": "Presupuesto (S/)", "Valor_Plan": "Planificado (S/)", "Valor_Ganado": "Ganado (S/)", "PU_Meta": "P.U. (S/)", "Unidad": "Und", "Aprobado": "Ejecutado", "Por_Validar": "Por validar", "Plan_Pct": "Plan (%)", "Real_Pct": "Avance (%)"}
CONTRASTE_AVISO = {"Falta el vaciado": "no hay vaciados de esta partida ese día en Control de concreto.", "No coincide": "el avance del día suma {Registrado:,.2f} m³ y el volumen teórico de sus vaciados, {Teorico:,.2f} m³. Revisa cuál es el correcto."}
CAMPOS_NUMERICOS = ["Metrado_Plan", "Metrado_Real", "HH_Plan", "HH_Real", "Costo_HH", "Cantidad", "Monto_Real", "Costo_Unitario", "Cant_Recibida", "M3_Teorico", "M3_Recibido", "M3_Reusado", "Trabajadores", "HH_Pagadas", "Costo_Total", "Monto"]
# Lo que se elige en el reporte de avance: solo lo marcado in house da HH ganadas en el ISP.
EJECUTA = {"Subcontrato": "Subcontratista (SC)", "In house": "In house (personal de casa)"}
NOMBRES_ISP = {"HH_Ganadas": "HH ganadas", "HH_Invertidas": "HH invertidas", "HH_GP": "Gana (+) o pierde (−)", "Indice": "Índice", "HH_GP_Venta": "Contra la venta", "HH_Ganadas_Venta": "HH ganadas (venta)", "Ganadas_Semana": "Ganadas, semana", "Invertidas_Semana": "Invertidas, semana", "IP_Real": "IP real", "IP_Meta": "IP meta", "IP_Venta": "IP venta", "Con_SC": "También hubo SC",
               "Semana_al": "Semana al", "Ganadas_Acum": "Ganadas, acumulado", "Invertidas_Acum": "Invertidas, acumulado", "Indice_Acum": "Índice acumulado"}
CAUSAS = ["Ninguna", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipo", "Permisos", "Subcontrata", "Otro"]

normalizar_texto = D.norm

def normalizar_rol(rol): return D.funcion(rol)

def convertir_numero_seguro(valor, defecto=0.0): return D.num(valor, defecto)

def cuantos(n, palabra, sufijo="s"): return f"{n} {palabra}{'' if n == 1 else sufijo}"

def tabla_visible(df, columnas=None):
    # Google devuelve números y textos mezclados en una misma columna, y así st.dataframe no puede mostrarla.
    v = df[[c for c in columnas if c in df.columns]].copy() if columnas else df.copy()
    for c in v.columns:
        if v[c].dtype == object:
            es_num = v[c].map(lambda x: isinstance(x, (int, float)) and not isinstance(x, bool))
            if es_num.all(): v[c] = v[c].astype(float)
            else: v[c] = v[c].map(lambda x: "" if x is None else (f"{x:g}" if isinstance(x, float) else str(x)))
    return v

# =========================================================================
# CSS PLATAFORMA + FLECHA/BOTÓN MENÚ SIEMPRE VISIBLE
# =========================================================================
def local_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        *, *::before, *::after { box-sizing: border-box !important; }
        html, body, [class*="css"] { font-family: 'Inter', sans-serif !important; }
        /* La misma paleta clara del tablero ejecutivo. Para cambiar el aspecto de toda la app se cambia aquí, en COLORES y en .streamlit/config.toml */
        :root { --fondo: #f3f6f6; --tarjeta: #ffffff; --linea: #dde3e5; --texto: #1d2327; --suave: #5f6b72; --pista: #e6ebec; --marca: #0d3b45; --acento: #0f766e; --acento-suave: #e3f1ef; }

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
            background: var(--marca) !important;
            border: 1px solid var(--marca) !important;
            border-radius: 9px !important;
            padding: 6px 12px !important;
            box-shadow: 0 2px 8px rgba(13,59,69,0.18) !important;
            cursor: pointer !important;
        }
        [data-testid="stSidebarCollapsedControl"] button,
        [data-testid="collapsedControl"] button,
        [data-testid="stExpandSidebarButton"] button {
            background: transparent !important; color: #ffffff !important;
            border: none !important; padding: 0 !important; margin: 0 !important;
            display: flex !important; align-items: center !important; justify-content: center !important;
        }
        [data-testid="stSidebarCollapsedControl"] svg, [data-testid="stSidebarCollapsedControl"] span,
        [data-testid="collapsedControl"] svg, [data-testid="collapsedControl"] span,
        [data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] span {
            fill: #ffffff !important; color: #ffffff !important;
        }
        [data-testid="stSidebarCollapsedControl"]::after,
        [data-testid="collapsedControl"]::after,
        [data-testid="stExpandSidebarButton"]::after {
            content: "Menú"; color: #ffffff !important; font-size: 13px !important; font-weight: 700 !important; margin-left: 6px !important;
        }

        [data-testid="stAppViewContainer"] { background: var(--fondo) !important; color: var(--texto) !important; }
        .block-container { padding: 0.8rem 1.4rem 3.5rem 1.4rem !important; max-width: 100% !important; position: relative; z-index: 1; }
        iframe { width: 100% !important; border: none; border-radius: 12px; }

        [data-testid="stSidebar"] {
            background-color: var(--marca) !important;
            border-right: 1px solid var(--linea) !important;
            width: 265px !important; min-width: 265px !important;
            visibility: visible !important;
        }
        [data-testid="stSidebar"] * { color: #e6f0f0 !important; }
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"], [data-testid="stSidebar"] button[kind="header"] {
            display: flex !important; visibility: visible !important; opacity: 1 !important; color: #ffffff !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg, [data-testid="stSidebar"] button[kind="header"] svg {
            fill: #ffffff !important; color: #ffffff !important;
        }

        .sb-logo-wrap { display: flex; align-items: center; padding: 2px 4px 12px 4px; border-bottom: 1px solid rgba(255,255,255,0.14); margin-bottom: 10px; }
        .sb-logo { height: 38px !important; width: auto !important; max-width: 150px !important; object-fit: contain !important; }
        .sb-section-label { font-size: 10px !important; font-weight: 700 !important; letter-spacing: 1.3px !important; text-transform: uppercase !important; color: #a9c4c7 !important; margin: 10px 0 4px 4px; }
        .sb-pills { display: flex; gap: 6px; margin: 4px 0 10px 0; }
        .sb-pill { flex: 1; text-align: center; font-size: 10.5px !important; font-weight: 700 !important; padding: 4px 6px; border-radius: 6px; background: rgba(255,255,255,0.07); color: #a9c4c7 !important; border: 1px solid rgba(255,255,255,0.14); }
        .sb-pill.active { background: var(--acento) !important; color: #ffffff !important; border-color: #51d6c5 !important; }
        .sb-user-card { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.14); border-radius: 9px; padding: 8px 10px; margin-bottom: 8px; }
        .sb-user-name { font-size: 12.5px; font-weight: 700; color: #ffffff !important; }
        .sb-user-role { font-size: 10.5px; color: #a9c4c7 !important; }

        [data-testid="stSidebar"] div[data-baseweb="select"] > div { background-color: rgba(255,255,255,0.09) !important; border: 1px solid rgba(255,255,255,0.20) !important; border-radius: 8px !important; color: #ffffff !important; font-size: 12px !important; font-weight: 600 !important; }
        [data-testid="stSidebar"] input { color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; }
        [data-testid="stSidebar"] div[data-baseweb="select"] svg { fill: #e6f0f0 !important; }
        [data-testid="stSidebar"] label { font-size: 10.5px !important; font-weight: 600 !important; color: #a9c4c7 !important; text-transform: uppercase; letter-spacing: 0.8px; }
        [data-testid="stSidebar"] .stButton > button { width: 100% !important; background-color: rgba(255,255,255,0.07) !important; color: #e6f0f0 !important; border: 1px solid rgba(255,255,255,0.14) !important; border-radius: 7px !important; padding: 6px 10px !important; font-size: 12px !important; font-weight: 500 !important; text-align: left !important; justify-content: flex-start !important; margin-bottom: 2px !important; }
        [data-testid="stSidebar"] .stButton > button:hover { background-color: rgba(81,214,197,0.20) !important; color: #ffffff !important; border-color: #51d6c5 !important; }
        [data-testid="stSidebar"] button[kind="primary"] { background: var(--acento) !important; color: #ffffff !important; border-color: #51d6c5 !important; font-weight: 700 !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; box-shadow: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary { background-color: transparent !important; color: #a9c4c7 !important; border: none !important; font-size: 10.5px !important; font-weight: 700 !important; letter-spacing: 1.1px !important; text-transform: uppercase !important; padding: 4px 2px !important; }

        .app-topbar { background: var(--tarjeta); color: var(--texto); border: 1px solid var(--linea); border-radius: 10px; padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; box-shadow: 0 1px 3px rgba(13,59,69,0.06); }
        .app-topbar-left { display: flex; align-items: center; gap: 12px; }
        .app-module-pill { background: var(--marca); color: #ffffff; font-size: 10.5px; font-weight: 700; padding: 3px 9px; border-radius: 5px; text-transform: uppercase; }
        .app-tab-active { color: var(--texto); font-size: 12px; font-weight: 700; border-bottom: 2px solid #4fb2a3; padding-bottom: 3px; }
        .app-topbar-right { display: flex; align-items: center; gap: 10px; }
        .app-project-chip { background: var(--acento-suave); border: 1px solid #c5e2de; color: var(--marca); font-size: 11.5px; font-weight: 600; padding: 4px 10px; border-radius: 6px; }
        .app-user-chip { display: flex; align-items: center; gap: 8px; background: var(--fondo); border: 1px solid var(--linea); border-radius: 8px; padding: 4px 10px 4px 5px; }
        .app-user-avatar { width: 25px; height: 25px; border-radius: 50%; background: var(--acento); color: #ffffff; font-size: 10.5px; font-weight: 800; display: flex; align-items: center; justify-content: center; }
        .app-user-meta { line-height: 1.1; }
        .app-user-meta strong { display: block; font-size: 11.5px; color: var(--texto); }
        .app-user-meta span { font-size: 9.5px; color: var(--suave); text-transform: uppercase; }

        .page-strip { background: var(--acento-suave); border: 1px solid #cfe6e2; border-radius: 12px; padding: 12px 18px; margin-bottom: 14px; display: flex; align-items: center; justify-content: space-between; }
        .page-breadcrumb { font-size: 11px; color: #4d5b61; }
        .page-breadcrumb b { color: var(--acento); }
        .page-title { font-size: 19px; font-weight: 800; color: var(--marca); margin: 2px 0 0 0; }
        .page-subtitle { font-size: 12px; color: #4d5b61; }

        [data-baseweb="tab-highlight"] { background-color: var(--acento) !important; }
        [data-testid="stMain"] [data-testid="stSelectbox"] [role="group"], [data-testid="stMain"] [data-testid="stMultiSelect"] [role="group"] { background-color: #ffffff !important; }
        [data-testid="stSidebar"] [data-testid="stSelectbox"] [role="group"] { background-color: rgba(255,255,255,0.09) !important; border: 1px solid rgba(255,255,255,0.20) !important; border-radius: 8px !important; }
        [data-testid="stMain"] [data-testid="stCheckbox"] label > div:first-of-type { border-color: #7d8a90 !important; }
        [data-baseweb="tab"], [data-testid="stMain"] [role="tab"] { font-weight: 600 !important; font-size: 13px !important; }

        div[data-testid="stForm"], .tarjeta { background: var(--tarjeta) !important; border-radius: 14px !important; border: 1px solid var(--linea) !important; box-shadow: 0 1px 3px rgba(13,59,69,0.06) !important; }
        div[data-testid="stForm"] { padding: 20px 22px !important; }
        [data-testid="stMain"] [data-testid="stExpander"] details { background: var(--tarjeta) !important; border-color: var(--linea) !important; }
        [data-testid="stMain"] div[data-testid="stTextInputRootElement"], [data-testid="stMain"] div[data-testid="stNumberInputContainer"], [data-testid="stMain"] div[data-baseweb="select"] > div, [data-testid="stMain"] [data-testid="stDateInput"] > div > div, [data-testid="stMain"] div[data-baseweb="textarea"] {
            background-color: #ffffff !important; border: 1px solid #c3ccd0 !important; border-radius: 9px !important; box-shadow: none !important;
        }
        [data-testid="stMain"] div[data-baseweb="input"], [data-testid="stMain"] div[data-baseweb="base-input"] { background-color: transparent !important; border: none !important; }
        [data-testid="stMain"] input, [data-testid="stMain"] textarea { background-color: transparent !important; font-size: 14px !important; }
        [data-testid="stMain"] input::placeholder { color: #6b777d !important; -webkit-text-fill-color: #6b777d !important; }

        [data-testid="stFormSubmitButton"] > button, [data-testid="stForm"] button[kind="formSubmit"], [data-testid="stForm"] button[kind="secondaryFormSubmit"], [data-testid="stMain"] .stButton > button[kind="primary"] {
            background: var(--acento) !important; color: #ffffff !important; font-weight: 700 !important; font-size: 13.5px !important; border: 1px solid var(--acento) !important; border-radius: 9px !important;
        }
        [data-testid="stFormSubmitButton"] > button { padding: 9px 20px !important; margin-top: 6px !important; }
        [data-testid="stFormSubmitButton"] > button *, [data-testid="stMain"] .stButton > button[kind="primary"] * { color: #ffffff !important; }
        [data-testid="stFormSubmitButton"] > button:hover, [data-testid="stMain"] .stButton > button[kind="primary"]:hover { background: #0c5f59 !important; }
        [data-testid="stMain"] .stButton > button[kind="secondary"] { background-color: #ffffff !important; color: var(--texto) !important; border: 1px solid #c3ccd0 !important; border-radius: 8px !important; font-weight: 600 !important; font-size: 13px !important; }
        [data-testid="stMain"] .stButton > button[kind="secondary"]:hover { border-color: var(--acento) !important; color: var(--acento) !important; }
        .stButton > button:disabled, [data-testid="stFormSubmitButton"] > button:disabled { opacity: 0.45 !important; cursor: not-allowed !important; }
        [data-testid="stDownloadButton"] > button { background: #ffffff !important; color: var(--acento) !important; border: 1px solid var(--acento) !important; border-radius: 9px !important; font-weight: 700 !important; font-size: 13px !important; }
        [data-testid="stDownloadButton"] > button * { color: var(--acento) !important; }
        [data-testid="stMetric"] { background: var(--tarjeta) !important; border: 1px solid var(--linea) !important; border-radius: 12px !important; padding: 12px 16px !important; }
        [data-testid="stMetricLabel"] p { color: var(--suave) !important; font-size: 12px !important; }
        [data-testid="stMetricValue"] { color: var(--texto) !important; font-weight: 800 !important; font-size: clamp(1.15rem, 1.75vw, 2.1rem) !important; }
        [data-testid="stDataFrame"] { border-radius: 10px !important; border: 1px solid var(--linea) !important; background: var(--tarjeta) !important; }
        [data-testid="stAlert"] { border-radius: 10px !important; }
        [data-testid="stMain"] [data-testid="stCaptionContainer"], [data-testid="stMain"] [data-testid="stCaptionContainer"] p { color: var(--suave) !important; opacity: 1 !important; }

        .alm-kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 14px; }
        .alm-kpi { background: var(--tarjeta); border: 1px solid var(--linea); border-radius: 12px; padding: 14px 16px; }
        .alm-kpi-label { font-size: 10.5px; font-weight: 700; color: var(--suave); text-transform: uppercase; }
        .alm-kpi-val { font-size: 22px; font-weight: 800; color: var(--texto); margin-top: 3px; }
        .alm-kpi-sub { font-size: 11.5px; color: var(--suave); margin-top: 2px; }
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
                background: #0d3b45;
                color: #fff; border: 1px solid rgba(255,255,255,0.45); border-radius: 9px;
                padding: 7px 12px; font-family: Inter, sans-serif; font-size: 13px; font-weight: 700;
                cursor: pointer; box-shadow: 0 2px 8px rgba(13,59,69,0.18);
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

        [data-testid="stAppViewContainer"] { background: #f3f6f6 !important; font-family: 'Inter', sans-serif !important; }
        .block-container { width: 100% !important; min-width: 400px !important; max-width: 460px !important; margin: 0 auto !important; padding: 5.5vh 0rem 2rem 0rem !important; position: relative; z-index: 1; }
        .dm-header { text-align: center; margin-bottom: 24px; }
        .dm-logo-box { display: flex; justify-content: center; align-items: center; margin-bottom: 10px; }
        .dm-logo-img { height: 64px !important; width: auto !important; max-width: 240px !important; object-fit: contain !important; filter: brightness(0); }
        .dm-logo-fallback { font-size: 40px; font-weight: 800; letter-spacing: 2px; color: #1d2327; }
        .dm-system-title { font-size: 11.5px; font-weight: 600; letter-spacing: 2.2px; color: #5f6b72; text-transform: uppercase; }

        div[data-testid="stForm"] {
            width: 100% !important; min-width: 400px !important; max-width: 440px !important; margin: 0 auto !important;
            background: #ffffff !important; border: 1px solid #dde3e5 !important;
            border-radius: 16px !important; padding: 32px 30px 24px !important; box-shadow: 0 10px 30px rgba(13,59,69,0.08) !important;
        }
        .dm-card-title { text-align: center; font-size: 19px; font-weight: 700; color: #0d3b45; margin-bottom: 6px; }
        .dm-card-subtitle { text-align: center; font-size: 12.5px; color: #5f6b72; margin-bottom: 20px; white-space: nowrap; }
        .dm-divider-text { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; color: #5f6b72; font-size: 10.5px; font-weight: 600; letter-spacing: 1.6px; text-transform: uppercase; }
        .dm-divider-text::before, .dm-divider-text::after { content: ""; flex: 1; height: 1px; background: #dde3e5; }

        [data-testid="stForm"] [data-testid="stTextInputRootElement"] { background-color: #ffffff !important; border: 1px solid #c3ccd0 !important; border-radius: 9px !important; box-shadow: none !important; }
        [data-testid="stForm"] [data-baseweb="input"], [data-testid="stForm"] [data-baseweb="base-input"] { background-color: transparent !important; border: none !important; }
        [data-testid="stForm"] input { background: transparent !important; border: none !important; padding: 12px 14px !important; font-size: 14px !important; }
        [data-testid="stForm"] input::placeholder { color: #6b777d !important; -webkit-text-fill-color: #6b777d !important; }
        [data-testid="stFormSubmitButton"] > button, [data-testid="stForm"] button[kind="formSubmit"] {
            width: 100% !important; background: #0f766e !important; color: #ffffff !important;
            font-weight: 700 !important; font-size: 14.5px !important; border: none !important; border-radius: 9px !important; padding: 12px !important; margin-top: 8px !important;
        }
        [data-testid="stFormSubmitButton"] > button * { color: #ffffff !important; }
        .dm-forgot-wrap { text-align: center; margin-top: 18px; margin-bottom: 20px; }
        .dm-forgot-wrap a { color: #0f766e; font-size: 12.5px; text-decoration: none; }
        .dm-card-footer { border-top: 1px solid #dde3e5; padding-top: 15px; text-align: center; font-size: 12px; color: #5f6b72; }
        .dm-card-footer a { color: #0f766e; text-decoration: none; font-weight: 500; }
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

@st.cache_data(ttl=180, show_spinner=False)
def leer_tablas(_libro, hojas):
    # Lee varias hojas en una sola petición, porque Google limita las lecturas por minuto. Las que aún no existen salen vacías.
    existentes = {ws.title for ws in _libro.worksheets()}
    pedir = [h for h in hojas if h in existentes]
    tablas = {h: pd.DataFrame() for h in hojas}
    if pedir:
        r = _libro.values_batch_get([f"'{h}'" for h in pedir], params={"valueRenderOption": "UNFORMATTED_VALUE", "dateTimeRenderOption": "FORMATTED_STRING"})
        for h, v in zip(pedir, r.get("valueRanges", [])): tablas[h] = D.valores_a_tabla(v.get("values", []))
    return tablas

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
    ws, encabezados = asegurar_columnas_hoja(_libro, nombre_hoja, HOJAS_REQUERIDAS.get(nombre_hoja, list(registro_dict.keys())))
    ws.append_row(fila_a_texto(registro_dict, encabezados))

def agregar_registros(_libro, nombre_hoja, registros):
    # Varias filas en una sola petición: entran todas o ninguna.
    ws, encabezados = asegurar_columnas_hoja(_libro, nombre_hoja, HOJAS_REQUERIDAS[nombre_hoja])
    ws.append_rows([fila_a_texto(r, encabezados) for r in registros])

def guardar_tabla_obra(libro, hoja, proyecto, filas, usuario):
    # Listas que se guardan completas por obra (personal, ratios, parámetros). Las demás obras no se tocan.
    ws, enc = asegurar_columnas_hoja(libro, hoja, HOJAS_REQUERIDAS[hoja])
    marca = {"Proyecto": proyecto, "Actualizado_Por": usuario, "Fecha": D.ahora().strftime("%Y-%m-%d %H:%M")}
    reemplazar_filas_proyecto(ws, enc, [proyecto], [fila_a_texto({**f, **marca}, enc) for f in filas])

def guardar_parametros(libro, proyecto, valores, usuario):
    # Se relee la hoja al guardar, para no perder lo que otra persona haya cambiado. Un valor vacío borra ese parámetro.
    ws, enc = asegurar_columnas_hoja(libro, "Parametros_Obra", HOJAS_REQUERIDAS["Parametros_Obra"])
    df = D.del_proyecto(D.valores_a_tabla(ws.get_all_values()), proyecto)
    actual = {} if df.empty else {str(k).strip().upper(): v for k, v in zip(df["Clave"], df["Valor"])}
    actual.update({k.strip().upper(): v for k, v in valores.items()})
    guardar_tabla_obra(libro, "Parametros_Obra", proyecto, [{"Clave": k, "Valor": v} for k, v in actual.items() if str(v).strip() != ""], usuario)

def registro_aprobado(datos, usuario):
    # Lo que registra la PMO o Gerencia en planilla y caja no necesita que ellos mismos lo validen después.
    return {**registro_nuevo(datos, usuario), "Estado_Validacion": "Aprobado", "Validado_Por": usuario, "Fecha_Validacion": D.ahora().strftime("%Y-%m-%d %H:%M")}

def registro_nuevo(datos, usuario):
    # Todo registro nace pendiente y con un código propio, para ubicarlo aunque la hoja cambie de orden.
    return {**datos, "Registrado_Por": usuario, "Estado_Validacion": "Pendiente", "Id_Registro": uuid.uuid4().hex[:10], "Historial": D.sumar_historial({}, "Registrado", usuario)}

def cambiar_registros(_libro, nombre_hoja, cambios):
    """cambios = [(registro leído, {columna: valor nuevo})]. Se escribe todo en una petición; si algo no coincide, no se cambia nada."""
    ws, enc = asegurar_columnas_hoja(_libro, nombre_hoja, HOJAS_REQUERIDAS[nombre_hoja])
    valores = ws.get_all_values()
    celda = lambda fila, col: str(fila[enc.index(col)]).strip() if col in enc and enc.index(col) < len(fila) else ""
    peticiones = []
    for reg, nuevos in cambios:
        rid = str(reg.get("Id_Registro", "") or "").strip()
        if rid: filas = [n for n, f in enumerate(valores[1:], 2) if celda(f, "Id_Registro") == rid]
        else:
            n = int(reg["_Fila"])
            filas = [n] if n <= len(valores) and all(celda(valores[n - 1], c) == str(reg.get(c, "") or "").strip() for c in ["Proyecto", "Fase", "Registrado_Por"]) else []
        if len(filas) != 1: raise ValueError("Un registro cambió de lugar en la hoja. Pulsa «Actualizar Datos» y vuelve a intentarlo; no se cambió nada.")
        for col in [c for c in ("Estado_Validacion", "Estado") if c in nuevos]:
            if celda(valores[filas[0] - 1], col) != str(reg.get(col, "") or "").strip(): raise ValueError("Otra persona ya atendió uno de estos registros. Pulsa «Actualizar Datos»; no se cambió nada.")
        peticiones += [{"range": gspread.utils.rowcol_to_a1(filas[0], enc.index(c) + 1), "values": [["" if v is None else str(v)]]} for c, v in nuevos.items()]
    if peticiones: ws.batch_update(peticiones, value_input_option="RAW")

def validar_registros(_libro, nombre_hoja, registros, estado, usuario, comentario=""):
    marca = D.ahora().strftime("%Y-%m-%d %H:%M")
    cambiar_registros(_libro, nombre_hoja, [(r, {"Estado_Validacion": estado, "Validado_Por": usuario, "Fecha_Validacion": marca, "Comentario_Validacion": comentario, "Historial": D.sumar_historial(r, estado, usuario, comentario)}) for r in registros])

def registros_de(tablas, hoja, estados=None):
    # Registros como diccionarios, con su estado de validación y el número de fila que tienen en Google.
    df = tablas.get(hoja)
    if df is None or df.empty: return []
    est = D.estado_validacion(df)
    regs = [{**r, "_Fila": n, "_Estado": e} for (n, r), e in zip(df.to_dict(orient="index").items(), est)]
    return [r for r in regs if not estados or r["_Estado"].lower() in estados]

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
    if rol_norm in ROLES_CAMPO or rol_norm == "residencia": return "prod_panel"
    if rol_norm == "logistica": return "log_panel"
    if rol_norm in MENU_ROL: return next(iter(MENU_ROL[rol_norm].values()))[0][1]
    return None

def verificar_password(pass_guardado, pass_ingresado):
    # Sin contraseña registrada no se entra (antes se aceptaba cualquiera).
    if pass_guardado is None or pd.isna(pass_guardado): return False
    pass_guardado, pass_ingresado = str(pass_guardado).strip(), str(pass_ingresado).strip()
    if pass_guardado == "" or pass_guardado.lower() == "nan": return False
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

# =========================================================================
# RO POR FASE, TABLERO Y CARGA DE FORMATOS (SOLO CUENTA LO APROBADO)
# =========================================================================
def calcular_ro_fases(libro, proyecto):
    df = obtener_fases_proyecto(libro, proyecto)
    if df.empty: return pd.DataFrame()
    t = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
    costo = {}
    for f, _, v, _ in D.costos_reales(t, proyecto, D.mapa_fases(t, proyecto)): costo[f or "Sin fase"] = costo.get(f or "Sin fase", 0.0) + v
    filas = [{"Fase": r["Fase"], "Orden": r["Orden"], "Peso_Pct": r["Peso_Pct"], "Meta": r["Presupuesto_Fase"], "Venta": r["Ingreso_Fase"], "Costo_Real": costo.pop(str(r["Fase"]), 0.0)} for _, r in df.iterrows()]
    filas += [{"Fase": f, "Orden": 999, "Peso_Pct": 0.0, "Meta": 0.0, "Venta": 0.0, "Costo_Real": v} for f, v in costo.items()]
    out = pd.DataFrame(filas)
    out["Saldo_Meta"] = out["Meta"] - out["Costo_Real"]
    out["Consumo_Pct"] = [round(c / m * 100, 1) if m > 0 else None for c, m in zip(out["Costo_Real"], out["Meta"])]
    # Sin venta cargada no hay resultado operativo que calcular: se deja vacío.
    out["RO_S/"] = [v - c if v > 0 else None for v, c in zip(out["Venta"], out["Costo_Real"])]
    out["RO_Pct"] = [round((v - c) / v * 100, 1) if v > 0 else None for v, c in zip(out["Venta"], out["Costo_Real"])]
    out["Semaforo"] = ["Sin costo" if c <= 0 else ("Rojo" if m <= 0 or c > m * 1.05 else ("Ámbar" if c > m else "Verde")) for c, m in zip(out["Costo_Real"], out["Meta"])]
    return out

@st.cache_data(ttl=180, show_spinner="Calculando…")
def datos_tablero(_libro, corte): return D.construir_tablero(leer_tablas(_libro, tuple(D.HOJAS_TABLERO)), corte)

@st.cache_data(ttl=180, show_spinner="Armando el tablero…")
def preparar_tablero(_libro, proyecto, corte):
    tablero = datos_tablero(_libro, corte)
    with open("Tablero_plantilla.html", encoding="utf-8") as f: plantilla = f.read().replace("max-width:1280px", "max-width:100%")
    return D.html_tablero(plantilla, tablero, proyecto), tablero["avisos"]

def guardar_cierre(libro, fin_mes, usuario):
    nuevas = D.filas_cierre(D.construir_tablero(leer_tablas(libro, tuple(D.HOJAS_TABLERO)), fin_mes), fin_mes, usuario)
    if not nuevas: raise ValueError("Ningún proyecto tiene meta cargada todavía.")
    ws, enc = asegurar_columnas_hoja(libro, "Cierres_Mensuales", HOJAS_REQUERIDAS["Cierres_Mensuales"])
    previos = ws.get_all_values()
    i_p, i_c = enc.index("Proyecto"), enc.index("Cierre")
    claves = {(r["Proyecto"].strip().lower(), r["Cierre"]) for r in nuevas}
    conservar = [f for f in previos[1:] if any(str(c).strip() for c in f) and (str(f[i_p]).strip().lower(), str(f[i_c]).strip()) not in claves]
    escribir_hoja_completa(ws, [enc] + conservar + [fila_a_texto(r, enc) for r in nuevas], previos=previos)
    return len(nuevas)

@st.cache_data(max_entries=40, show_spinner=False)
def leer_formato(contenido, nombre): return D.leer_formato(contenido, nombre)

def guardar_formatos(libro, leidos, usuario):
    """Escribe en la base lo leído de los formatos. Solo cambia las filas de los proyectos que se cargan."""
    ws, enc = asegurar_columnas_hoja(libro, "Maestro_Proyectos", HOJAS_REQUERIDAS["Maestro_Proyectos"])
    previos = ws.get_all_values()
    maestro = [dict(zip(enc, list(f) + [""] * (len(enc) - len(f)))) for f in previos[1:] if any(str(c).strip() for c in f)]
    # La clave ignora espacios y tildes: INSPIRADOS e INSPIRA DOS son la misma obra.
    por_nombre = {D.clave_obra(m["Nombre_Proyecto"]): m for m in maestro}
    fichas = {}
    for r in leidos:
        for p in r["proyectos"]:
            k = D.clave_obra(p["Nombre_Proyecto"])
            if k not in fichas or k == D.clave_obra(r["proyecto"]): fichas[k] = p
        fichas.setdefault(D.clave_obra(r["proyecto"]), {"ID_Proyecto": f"P-{r['prefijo']}", "Nombre_Proyecto": r["proyecto"], "Prefijo": r["prefijo"]})
    codigos = {D.codigo_obra(m): m["Nombre_Proyecto"] for m in maestro if D.codigo_obra(m)}
    for k, p in fichas.items():
        cod = D.codigo_obra(p)
        if k not in por_nombre and cod in codigos: raise ValueError(f"el código {cod} ya es de «{codigos[cod]}» en Maestro_Proyectos y el formato lo usa para «{p['Nombre_Proyecto']}». Corrige el nombre o el código en esa hoja y vuelve a guardar")
    nuevos = []
    for k, p in fichas.items():
        if k in por_nombre: por_nombre[k].update({c: v for c, v in p.items() if v and c not in ("ID_Proyecto", "Nombre_Proyecto")})
        else: maestro.append(dict(p)); por_nombre[k] = maestro[-1]; nuevos.append(p["Nombre_Proyecto"])
    escribir_hoja_completa(ws, [enc] + [fila_a_texto(m, enc) for m in maestro], previos=previos)

    destino = {}
    for r in leidos:
        nombre = por_nombre[D.clave_obra(r["proyecto"])]["Nombre_Proyecto"]
        for hoja, filas in r["tablas"].items():
            d = destino.setdefault(hoja, {})
            d[nombre] = [{**f, "Proyecto": nombre} for f in filas]
    actuales = leer_tablas(libro, tuple(destino))
    resumen, bitacora, ahora = [], [], D.ahora().strftime("%Y-%m-%d %H:%M:%S")
    for hoja, por_proy in destino.items():
        for nombre in [n for n, f in por_proy.items() if not f and hoja not in ("Cambios_Alcance", "Contratos_SC")]:
            if not D.del_proyecto(actuales.get(hoja), nombre).empty: resumen.append(f"⚠️ {hoja}: el formato de {nombre} está vacío y la base ya tiene datos; se conservaron.")
            por_proy.pop(nombre)
        if not por_proy: continue
        real = (detectar_hoja_fases(libro) or hoja) if hoja == "Fases_Proyecto" else hoja
        columnas = COLUMNAS_FASES if hoja == "Fases_Proyecto" else HOJAS_REQUERIDAS[hoja]
        ws_d, enc_d = asegurar_columnas_hoja(libro, real, columnas)
        filas = [fila_a_texto(f, enc_d) for lista in por_proy.values() for f in lista]
        reemplazar_filas_proyecto(ws_d, enc_d, list(por_proy), filas)
        resumen.append(f"✅ {real}: {len(filas)} filas de {', '.join(por_proy)}.")
        bitacora.append({"Fecha_Hora": ahora, "Usuario": usuario, "Hoja": real, "Modo": "Formatos SEM-PMO: " + ", ".join(por_proy), "Filas": len(filas), "Estado": "OK"})
    if bitacora:
        ws_l, enc_l = asegurar_columnas_hoja(libro, "ETL_Logs", HOJAS_REQUERIDAS["ETL_Logs"])
        ws_l.append_rows([fila_a_texto(b, enc_l) for b in bitacora])
    if nuevos: resumen.insert(0, f"✅ Proyectos agregados al maestro: {', '.join(nuevos)}.")
    for k, obra in {D.clave_obra(r["proyecto"]): r["proyecto"] for r in leidos}.items():
        nombre = por_nombre[k]["Nombre_Proyecto"]
        if nombre.strip().lower() != obra.strip().lower(): resumen.append(f"ℹ️ {obra} se guardó como «{nombre}», que es como figura en Maestro_Proyectos.")
    return resumen

def guardar_celulares(libro, celulares):
    # Solo se toca la columna Celular: el resto de Usuarios_Roles queda como está.
    ws, enc = asegurar_columnas_hoja(libro, "Usuarios_Roles", ["Celular"])
    col_mail = next((i for i, c in enumerate(enc) if normalizar_texto(c) in ("email", "correo")), None)
    if col_mail is None: raise ValueError("Usuarios_Roles no tiene columna Email. No se cambió nada.")
    pet = []
    for n, f in enumerate(ws.get_all_values()[1:], 2):
        mail = str(f[col_mail]).strip().lower() if col_mail < len(f) else ""
        if mail in celulares: pet.append({"range": gspread.utils.rowcol_to_a1(n, enc.index("Celular") + 1), "values": [[celulares[mail]]]})
    if pet: ws.batch_update(pet, value_input_option="RAW")

# Los textos y las líneas de las gráficas, iguales a los del CSS de la app.
COLORES = {"texto": "#1d2327", "suave": "#5f6b72", "azul": "#1f7fd1", "rojo": "#c2453a", "verde": "#0f8a6a", "ambar": "#b97f00"}

def render_barras_svg(titulo, datos_pares, color="#1f7fd1", dec=2):
    max_val = max([v for _, v in datos_pares], default=1) or 1
    filas_html = ""
    for etiqueta, valor in datos_pares:
        pct = int((max(valor, 0) / max_val) * 100) if max_val > 0 else 0
        filas_html += f'<div style="margin-bottom:12px;"><div style="display:flex;justify-content:space-between;font-size:12.5px;color:var(--texto);font-weight:600;margin-bottom:4px;"><span>{etiqueta}</span><span style="color:var(--texto);font-weight:700;">{valor:,.{dec}f}</span></div><div style="background:var(--pista);height:10px;border-radius:99px;overflow:hidden;"><div style="width:{pct}%;background:{color};height:10px;border-radius:99px;"></div></div></div>'
    filas_html = filas_html or '<div style="font-size:12.5px;color:var(--suave);">Sin datos para graficar.</div>'
    st.markdown(f'<div style="background:var(--tarjeta);border:1px solid var(--linea);border-radius:14px;padding:18px;margin-bottom:12px;"><div style="font-size:13.5px;font-weight:800;color:var(--texto);margin-bottom:14px;">{titulo}</div>{filas_html}</div>', unsafe_allow_html=True)

# HH ganadas contra invertidas: siempre los mismos dos colores, legibles también con daltonismo.
C_GANADAS, C_INVERTIDAS = "#1f7fd1", "#d4550f"
C_PLANO, C_MIXERS, C_DESP, C_DESP_DIA = "#1f7fd1", "#d4550f", "#7a62d6", "#0f8a6a"
EJES_GRAFICO = dict(labelColor=COLORES["suave"], titleColor=COLORES["suave"], gridColor="#e3e9ea", domainColor="#b9c2c6", tickColor="#b9c2c6")

def render_barras_par(titulo, filas):
    """filas = [(subfase, HH ganadas, HH invertidas)]. Al pasar el cursor se ve el resultado de cada subfase."""
    tope = max([max(g, i) for _, g, i in filas], default=0) or 1
    def barra(valor, color): return f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:2px;"><div style="flex:1;"><div style="width:{max(valor, 0) / tope * 100:.1f}%;min-width:2px;background:{color};height:11px;border-radius:0 4px 4px 0;"></div></div><span style="width:64px;text-align:right;font-size:12px;color:var(--texto);font-variant-numeric:tabular-nums;">{valor:,.1f}</span></div>'
    cuerpo = "".join(f'<div title="{html.escape(e, quote=True)}: ganadas {g:,.1f} HH, invertidas {i:,.1f} HH, {"gana" if g >= i else "pierde"} {abs(g - i):,.1f} HH" style="margin-bottom:12px;"><div style="font-size:12.5px;color:var(--texto);font-weight:600;margin-bottom:4px;">{html.escape(e)}</div>{barra(g, C_GANADAS)}{barra(i, C_INVERTIDAS)}</div>' for e, g, i in filas)
    leyenda = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:16px;"><span style="width:10px;height:10px;border-radius:3px;background:{c};"></span>{n}</span>' for n, c in (("HH ganadas", C_GANADAS), ("HH invertidas", C_INVERTIDAS)))
    st.markdown(f'<div style="background:var(--tarjeta);border:1px solid var(--linea);border-radius:14px;padding:18px;margin-bottom:12px;"><div style="font-size:13.5px;font-weight:800;color:var(--texto);margin-bottom:8px;">{titulo}</div><div style="font-size:12px;color:var(--suave);margin-bottom:14px;">{leyenda}</div>{cuerpo}</div>', unsafe_allow_html=True)

def render_volumen_desperdicio(titulo, filas):
    """filas = [(nombre, m³ del plano, m³ de mixers, desperdicio m³, % de desperdicio, es total)]. La barra es el volumen de mixers: lo del plano más lo que se perdió."""
    tope = max([max(p, m) for _, p, m, *_ in filas], default=0) or 1
    cuerpo = ""
    for e, plano, mix, desp, pct, total in filas:
        seg = f'<div style="width:{plano / tope * 100:.2f}%;min-width:2px;background:{C_PLANO};height:14px;border-radius:{"0" if desp > 0 else "0 4px 4px 0"};"></div>' + (f'<div style="width:{desp / tope * 100:.2f}%;min-width:3px;background:{C_DESP};height:14px;margin-left:2px;border-radius:0 4px 4px 0;"></div>' if desp > 0 else "")
        cuerpo += (f'<div title="{html.escape(e, quote=True)}: plano {plano:,.2f} m³, mixers {mix:,.2f} m³, desperdicio {desp:,.2f} m³" style="margin-bottom:14px;{"border-top:1px solid var(--linea);padding-top:12px;" if total else ""}">'
                   f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:12.5px;color:var(--texto);font-weight:{800 if total else 600};"><span>{html.escape(e)}</span><span style="color:var(--texto);font-variant-numeric:tabular-nums;">{pct:.1f} %</span></div>'
                   f'<div style="font-size:11.5px;color:var(--suave);margin-bottom:4px;">{plano:,.1f} m³ del plano · {mix:,.1f} m³ de mixers · {desp:,.1f} m³ de desperdicio</div><div style="display:flex;">{seg}</div></div>')
    leyenda = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:16px;"><span style="width:10px;height:10px;border-radius:3px;background:{c};"></span>{n}</span>' for n, c in (("Volumen del plano", C_PLANO), ("Desperdicio", C_DESP)))
    st.markdown(f'<div style="background:var(--tarjeta);border:1px solid var(--linea);border-radius:14px;padding:18px;margin-bottom:12px;"><div style="font-size:13.5px;font-weight:800;color:var(--texto);margin-bottom:8px;">{titulo}</div><div style="font-size:12px;color:var(--suave);margin-bottom:14px;">{leyenda}</div>{cuerpo}</div>', unsafe_allow_html=True)

def grafico_concreto(df, volumen=False, ppto=None):
    """Líneas con marcadores por fecha de vaciado: el desperdicio en %, con el presupuestado de referencia, o los m³ del plano y de mixers."""
    eje, series = ("m³ vaciados en el día", {"Plano": ("M3_Teorico", C_PLANO), "Mixers": ("M3_Recibido", C_MIXERS)}) if volumen else ("Desperdicio (%)", {"Del día": ("Dia_Pct", C_DESP_DIA), "Acumulado": ("Acum_Pct", C_DESP)})
    d = pd.DataFrame([{"Fecha": f"{r['_f']:%d/%m/%y}", "Serie": s, "Valor": r[c], "Elementos": r["Elementos"]} for r in df.to_dict(orient="records") for s, (c, _) in series.items()])
    g = alt.Chart(d).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=75, filled=True)).encode(
        x=alt.X("Fecha:O", sort=list(dict.fromkeys(d["Fecha"])), title="Fecha de vaciado", axis=alt.Axis(labelAngle=0, labelOverlap=True, **{**EJES_GRAFICO, "grid": False})),
        y=alt.Y("Valor:Q", title=eje, axis=alt.Axis(tickCount=5, **EJES_GRAFICO)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=list(series), range=[c for _, c in series.values()]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
        tooltip=["Fecha", "Serie", alt.Tooltip("Valor:Q", title=eje, format=",.1f"), "Elementos"])
    if ppto is not None and not volumen:
        ref = alt.Chart(pd.DataFrame({"Valor": [ppto], "Texto": [f"Presupuestado {ppto:g} %"]}))
        g = g + ref.mark_rule(strokeDash=[6, 4], strokeWidth=2, color=COLORES["texto"]).encode(y="Valor:Q") + ref.mark_text(align="left", dy=-8, color=COLORES["texto"], fontSize=11).encode(y="Valor:Q", x=alt.value(6), text="Texto:N")
    st.altair_chart(g.properties(height=260, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def eje_fechas(dias):
    """Eje de fechas con marcas en las semanas medidas, unas nueve como máximo."""
    f = sorted(set(dias)); paso = max(1, -(-len(f) // 9))
    return alt.X("Dia:T", title="Semana al", axis=alt.Axis(format="%d/%m/%y" if (f[-1] - f[0]).days > 300 else "%d/%m", values=[alt.DateTime(year=x.year, month=x.month, date=x.day) for x in f[::-1][::paso]], labelAngle=0, labelOverlap=True, **{**EJES_GRAFICO, "grid": False}))

def grafico_avance(df, soles=False):
    """Curva de avance por semana, acumulada: lo planificado en la línea base contra lo ganado con el avance aprobado."""
    eje, cols, f = ("Soles acumulados", ("Valor_Plan", "Valor_Ganado"), ",.0f") if soles else ("Avance acumulado (%)", ("Plan_Pct", "Real_Pct"), ",.1f")
    d = pd.DataFrame([{"Dia": pd.Timestamp(r["Fecha"]), "Serie": s, "Valor": r[c]} for r in df.to_dict(orient="records") for s, c in zip(("Planificado", "Ganado"), cols) if r[c] is not None and not pd.isna(r[c])])
    g = alt.Chart(d).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60 if len(df) <= 40 else 25, filled=True)).encode(
        x=eje_fechas(d["Dia"]), y=alt.Y("Valor:Q", title=eje, scale=alt.Scale(domainMin=0), axis=alt.Axis(tickCount=5, format=",.0f", **EJES_GRAFICO)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=["Planificado", "Ganado"], range=[C_PLANO, C_MIXERS]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
        tooltip=[alt.Tooltip("Dia:T", title="Al", format="%d/%m/%Y"), "Serie", alt.Tooltip("Valor:Q", title=eje, format=f)])
    st.altair_chart(g.properties(height=300, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def grafico_restricciones(df):
    """Restricciones registradas y levantadas, acumuladas por semana: la distancia entre las dos líneas son las que siguen abiertas."""
    d = pd.DataFrame([{"Dia": pd.Timestamp(r["Semana_al"]), "Serie": s, "Valor": r[s], "Abiertas": r["Abiertas"]} for r in df.to_dict(orient="records") for s in ("Registradas", "Levantadas")])
    g = alt.Chart(d).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70, filled=True)).encode(
        x=eje_fechas(d["Dia"]), y=alt.Y("Valor:Q", title="Restricciones acumuladas", scale=alt.Scale(domainMin=0), axis=alt.Axis(tickCount=5, tickMinStep=1, format=",.0f", **EJES_GRAFICO)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=["Registradas", "Levantadas"], range=[C_MIXERS, C_PLANO]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
        tooltip=[alt.Tooltip("Dia:T", title="Semana al", format="%d/%m/%Y"), "Serie", alt.Tooltip("Valor:Q", title="Acumuladas"), alt.Tooltip("Abiertas:Q", title="Siguen abiertas")])
    st.altair_chart(g.properties(height=260, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def grafico_spi(df):
    """SPI acumulado de cada semana, con la referencia de 1."""
    d = pd.DataFrame([{"Dia": pd.Timestamp(r["Fecha"]), "SPI": r["SPI"]} for r in df.to_dict(orient="records")])
    g = alt.Chart(d).mark_line(strokeWidth=2, color=C_DESP_DIA, point=alt.OverlayMarkDef(size=60 if len(d) <= 40 else 25, filled=True, color=C_DESP_DIA)).encode(
        x=eje_fechas(d["Dia"]), y=alt.Y("SPI:Q", title="SPI", scale=alt.Scale(domain=[0, max(1.2, float(d["SPI"].max()) * 1.05)]), axis=alt.Axis(tickCount=5, format=".2f", **EJES_GRAFICO)),
        tooltip=[alt.Tooltip("Dia:T", title="Al", format="%d/%m/%Y"), alt.Tooltip("SPI:Q", format=".2f")])
    ref = alt.Chart(pd.DataFrame({"SPI": [1.0], "Texto": ["1.00 = según plan"]}))
    g = g + ref.mark_rule(strokeDash=[6, 4], strokeWidth=2, color=COLORES["texto"]).encode(y="SPI:Q") + ref.mark_text(align="left", dy=-8, color=COLORES["texto"], fontSize=11).encode(y="SPI:Q", x=alt.value(6), text="Texto:N")
    st.altair_chart(g.properties(height=230, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def grafico_hh_semanas(df, acumulado=False):
    """HH ganadas e invertidas de cada semana, en columnas, o su acumulado, en líneas."""
    y, cols = ("HH acumuladas", ("Ganadas_Acum", "Invertidas_Acum")) if acumulado else ("HH de la semana", ("Ganadas_Semana", "Invertidas_Semana"))
    d = pd.DataFrame([{"Semana al": f"{r['Semana_al']:%d/%m/%y}", "Serie": s, y: r[c]} for r in df.to_dict(orient="records") for s, c in zip(("HH ganadas", "HH invertidas"), cols)])
    aire = max(0.3, 1 - 50 * len(df) / 900)  # columnas de unos 24 px, haya pocas o muchas semanas
    ejes = EJES_GRAFICO
    base = alt.Chart(d).encode(
        x=alt.X("Semana al:O", sort=None, scale=alt.Scale(paddingInner=aire, paddingOuter=0.3), axis=alt.Axis(labelAngle=0, labelOverlap=True, **{**ejes, "grid": False})), y=alt.Y(f"{y}:Q", axis=alt.Axis(tickCount=5, format=",.0f", **ejes)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=["HH ganadas", "HH invertidas"], range=[C_GANADAS, C_INVERTIDAS]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
        tooltip=["Semana al", "Serie", alt.Tooltip(f"{y}:Q", format=",.1f")])
    if acumulado: g = base.mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70, filled=True))
    else: g = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(xOffset=alt.XOffset("Serie:N", sort=["HH ganadas", "HH invertidas"], scale=alt.Scale(paddingInner=0.08)))
    st.altair_chart(g.properties(height=280, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

# La rejilla de Streamlit usa el idioma del navegador: en español ignora el punto y 1.5 quedaba en 15.
# Por eso sus números se escriben como texto, con punto o con coma, y se convierten aquí.
NUMERO_ESCRITO = r"\d+(\.\d*)?|\.\d+|\d+,\d{1,2}|0?,\d+|[1-9]\d{0,2}(,\d{3})+\.\d+"
MILES_ESCRITO = NUMERO_ESCRITO + r"|[1-9]\d{0,2}(,\d{3})+"

def leer_numero(t, miles=False):
    t = "" if t is None or (not isinstance(t, str) and pd.isna(t)) else str(t).strip()
    if not re.fullmatch(MILES_ESCRITO if miles else NUMERO_ESCRITO, t): return None
    con_miles = re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+(\.\d+)?", t)
    return float(t.replace(",", "" if con_miles else "."))

def rejilla(df, numeros, key, column_config=None, **opciones):
    """numeros: {columna: (título, ayuda, acepta coma de miles[, ancho])}. Devuelve la tabla con esas columnas como número."""
    df_t, cfg = df.copy(), dict(column_config or {})
    for c, (titulo, ayuda, miles, *ancho) in numeros.items():
        df_t[c] = pd.Series(["" if v is None or pd.isna(v) else f"{float(v):.4f}".rstrip("0").rstrip(".") for v in df[c]], index=df.index, dtype="string")
        cfg[c] = st.column_config.TextColumn(titulo, width=ancho[0] if ancho else None, help=(ayuda + " " if ayuda else "") + "Decimales con punto o con coma.", validate=f"^\\s*({MILES_ESCRITO if miles else NUMERO_ESCRITO})?\\s*$")
    ed = st.data_editor(df_t, key=key, column_config=cfg, **opciones)
    for c, (_, _, miles, *_) in numeros.items(): ed[c] = pd.Series([leer_numero(v, miles) for v in ed[c]], index=ed.index, dtype="float64")
    return ed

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
    filas, fecha_hoy = [], D.ahora().strftime("%Y-%m-%d %H:%M")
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
                elif not correo_limpio.endswith(DOMINIOS_ACEPTADOS): st.error(f"Usa tu correo corporativo {DOMINIO_CORREO}.")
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
    es_residencia = rol_norm == "residencia"
    puede_validar = es_pmo or rol_norm in D.NIVEL
    ve_montos = rol_norm not in SIN_MONTOS
    sin_meta = lambda df: df if ve_montos else df.drop(columns=["Meta", "Total_Meta", "PU_Meta", "Valor_Plan", "Valor_Ganado"], errors="ignore")
    # Quien tiene una obra asignada trabaja solo en ella; «Portafolio» abre todas.
    obra_usuario = next((p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()), None)
    ve_todas = es_pmo or (obra_usuario is None and D.norm(proyecto_asignado) in ("portafolio", "todas", "todos", "todas_las_obras"))

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = pagina_inicial_por_rol(rol_norm) or "mis_tareas"

    # ---------------- SIDEBAR ----------------
    st.sidebar.markdown(f'<div class="sb-logo-wrap"><img src="data:image/png;base64,{logo_b64}" class="sb-logo" alt="Sembra"></div>' if logo_b64 else '<div class="sb-logo-wrap"><span style="font-size:20px;font-weight:800;color:#fff;">SEMBRA</span></div>', unsafe_allow_html=True)
    st.sidebar.markdown(f'<div class="sb-section-label">Aplicativos</div><div class="sb-pills"><div class="sb-pill {"active" if es_pmo else ""}">PMO</div><div class="sb-pill {"active" if not es_pmo and rol_norm not in ("logistica", "almacen") else ""}">OBRA</div><div class="sb-pill {"active" if rol_norm in ("logistica", "almacen") else ""}">LOG</div></div><div class="sb-user-card"><div class="sb-user-name">👤 {nombre_actual}</div><div class="sb-user-role">Rol: {rol_actual}</div></div>', unsafe_allow_html=True)

    if es_pmo:
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos)
    elif ve_todas and rol_norm in ("logistica", "almacen"):
        proyecto_global = st.sidebar.selectbox("Obra / Centro de Costo", ["📦 Todas las Obras"] + (lista_todos_proyectos or ["Obra General"]))
    elif ve_todas:
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", lista_todos_proyectos or ["Obra General"])
    else:
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", [obra_usuario or proyecto_asignado or "Obra General"])
        if not obra_usuario: st.sidebar.warning("Tu obra asignada no está en la lista de proyectos. Avisa a la PMO.")

    if st.sidebar.button("🔄 Actualizar Datos", use_container_width=True):
        st.cache_data.clear()
        st.session_state.pop("re_firma", None)
        st.rerun()

    st.sidebar.markdown('<div class="sb-section-label">Navegación</div>', unsafe_allow_html=True)
    def menu_boton(label, key, target_page):
        if st.sidebar.button(label, key=key, use_container_width=True, type="primary" if st.session_state.pagina_actual == target_page else "secondary"):
            st.session_state.pagina_actual = target_page
            st.rerun()

    if es_pmo: menu_boton("🏠 Inicio / Tablero", "btn_home_pmo", "Home")
    menu_boton("📌 Mis tareas", "btn_tareas", "mis_tareas")
    if es_pmo:
        with st.sidebar.expander("ADMINISTRACION", expanded=False):
            menu_boton("📂 Cargar formatos SEM-PMO", "btn_formatos_pmo", "carga_formatos")
            menu_boton("🔔 Recordatorios", "btn_recordatorios", "recordatorios")
            menu_boton("Carga de Excel (ETL)", "btn_carga", "admin_carga")
            menu_boton("Carga de Insumos y Fases", "btn_carga_ins", "carga_insumos")
        with st.sidebar.expander("CAMPO Y PRODUCCION", expanded=False):
            menu_boton("📊 Panel de Producción", "btn_prod_panel_pmo", "prod_panel")
            menu_boton("✅ Validar registros", "btn_prod_val_pmo", "prod_validacion")
            menu_boton("📝 Reporte diario de avance", "btn_rs_pmo", "plan_rs")
            menu_boton("📈 Avance y SPI", "btn_prod_av_pmo", "prod_avance")
            menu_boton("⚠️ Restricciones", "btn_prod_rest_pmo", "prod_restricciones")
            menu_boton("⏱️ Tareo faseado (TH)", "btn_th_pmo", "plan_th")
            menu_boton("📐 Productividad (ISP)", "btn_isp_pmo", "prod_isp")
            menu_boton("🧱 Control de concreto", "btn_vc_pmo", "prod_concreto")
            menu_boton("👷 Personal y planilla", "btn_per_pmo", "plan_personal")
            menu_boton("📑 Reportes de Campo", "btn_prod_rep_pmo", "prod_reportes")
        with st.sidebar.expander("COSTO Y CAJA", expanded=False):
            menu_boton("📈 Resultado Operativo (RO)", "btn_ro_pmo", "ro_obra")
            menu_boton("💵 Flujo de Caja", "btn_fc_pmo", "flujo_caja")
        with st.sidebar.expander("ALMACEN Y LOGISTICA", expanded=False):
            menu_boton("📊 Panel Logística", "btn_log_panel", "log_panel")
            menu_boton("📝 Requerimientos y Compras", "btn_log_compras", "log_compras")
            menu_boton("📦 Inventario y Stock", "btn_log_stock", "log_stock")
            menu_boton("🔄 Ingresos y salidas", "btn_log_kardex", "log_kardex")
            menu_boton("✅ Recepción y Calidad", "btn_log_recepcion", "log_recepcion")
            menu_boton("📑 Reportes y Exportación", "btn_log_reportes", "log_reportes")
    elif es_campo:
        with st.sidebar.expander("CAMPO Y PRODUCCION", expanded=True):
            menu_boton("📊 Panel de Producción (Inicio)", "btn_prod_panel_c", "prod_panel")
            menu_boton("⏱️ Tareo faseado (TH)", "btn_th_campo", "plan_th")
            if rol_norm == "produccion": menu_boton("✅ Validar tareo", "btn_prod_val_c", "prod_validacion")
            menu_boton("🧱 Control de concreto", "btn_vc_c", "prod_concreto")
            menu_boton("📝 Reporte diario de avance", "btn_rs_campo", "plan_rs")
            menu_boton("⚠️ Restricciones", "btn_prod_rest_c", "prod_restricciones")
            menu_boton("📈 Avance y SPI", "btn_prod_av_c", "prod_avance")
            if rol_norm == "produccion": menu_boton("📐 Productividad (ISP)", "btn_isp_c", "prod_isp")
            menu_boton("📑 Reportes de Campo", "btn_prod_rep_c", "prod_reportes")
    elif es_residencia:
        with st.sidebar.expander("CAMPO Y PRODUCCION", expanded=True):
            menu_boton("📊 Panel de Producción", "btn_prod_panel_pr", "prod_panel")
            menu_boton("✅ Validar registros", "btn_prod_val_pr", "prod_validacion")
            menu_boton("📝 Reporte diario de avance", "btn_rs_pr", "plan_rs")
            menu_boton("📈 Avance y SPI", "btn_prod_av_pr", "prod_avance")
            menu_boton("⚠️ Restricciones", "btn_prod_rest_pr", "prod_restricciones")
            menu_boton("⏱️ Tareo faseado (TH)", "btn_th_pr", "plan_th")
            menu_boton("📐 Productividad (ISP)", "btn_isp_pr", "prod_isp")
            menu_boton("🧱 Control de concreto", "btn_vc_pr", "prod_concreto")
            menu_boton("👷 Personal y planilla", "btn_per_pr", "plan_personal")
            menu_boton("📑 Reportes de Campo", "btn_prod_rep_pr", "prod_reportes")
        with st.sidebar.expander("COSTO", expanded=True):
            menu_boton("📈 Resultado Operativo (RO)", "btn_ro_pr", "ro_obra")
    elif es_logistica:
        with st.sidebar.expander("ALMACEN Y LOGISTICA", expanded=True):
            menu_boton("📊 Panel Logística (Inicio)", "btn_log_panel", "log_panel")
            menu_boton("📥 Carga de Insumos y Fases", "btn_carga_ins_log", "carga_insumos")
            menu_boton("📝 Requerimientos y Compras", "btn_log_compras", "log_compras")
            menu_boton("📦 Inventario y Stock", "btn_log_stock", "log_stock")
            menu_boton("🔄 Ingresos y salidas", "btn_log_kardex", "log_kardex")
            menu_boton("✅ Recepción y Calidad", "btn_log_recepcion", "log_recepcion")
            menu_boton("📑 Reportes y Exportación", "btn_log_reportes", "log_reportes")
    else:
        for seccion, pantallas in MENU_ROL.get(rol_norm, {}).items():
            with st.sidebar.expander(seccion, expanded=True):
                for texto_m, destino_m in pantallas: menu_boton(texto_m, f"btn_{rol_norm}_{destino_m}", destino_m)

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
        "mis_tareas": ("Mis tareas", "Reportes que te tocan hoy, su hora límite y los registros por corregir"),
        "recordatorios": ("Recordatorios", "Cumplimiento de reportes por persona y avisos por WhatsApp"),
        "carga_formatos": ("Cargar formatos SEM-PMO", "Presupuesto meta, línea base, paquetes, compras y materiales de cada obra"),
        "admin_carga": ("Carga de Excel (ETL)", "Importación y actualización de tablas maestras"),
        "carga_insumos": ("Carga de Insumos y Fases", "Subida de Excel de insumos consolidados (metrado, ppto base, meta) y fases del proyecto"),
        "prod_panel": ("Panel de Producción", "Control de PPC, avance físico real vs plan, brechas y causas de incumplimiento por fase"),
        "prod_validacion": ("Validación de registros", "Aprobar, observar o rechazar lo registrado antes de que entre a los consolidados"),
        "plan_rs": ("Reporte diario de avance", "Metrado ejecutado de cada partida del presupuesto, in house o SC"),
        "prod_avance": ("Avance, valor ganado y SPI", "Avance real contra la línea base, por capítulo y partida, y lo ejecutado por cada SC (solo registros aprobados)"),
        "prod_restricciones": ("Restricciones", "Se cargan y se levantan una vez por semana, en la reunión de la obra"),
        "prod_reportes": ("Reportes de Campo", "Exportación de RS, avance, restricciones y tareo"),
        "plan_th": ("Tareo faseado (TH)", "Personal de casa: primero la asistencia, después las horas de cada obrero por subfase"),
        "prod_isp": ("Productividad (ISP)", "HH ganadas del avance in house contra HH invertidas, por subfase"),
        "prod_concreto": ("Control de concreto", "Volumen del plano contra mixers, por etapa"),
        "plan_personal": ("Personal y planilla", "Obreros en planilla propia, costo semanal pagado y staff de la obra"),
        "ro_obra": ("Resultado Operativo (RO)", "Costo real de tareo, almacén, concreto, compras y subcontratos contra la meta"),
        "flujo_caja": ("Flujo de Caja", "Lo que entra y sale cada mes, y cuánto dinero falta"),
        "log_panel": ("Panel Logística", "Stock, costo real aprobado y resultado por fase"),
        "log_compras": ("Requerimientos y Compras", "Registro y seguimiento de pedidos asociados a proyecto y fase"),
        "log_stock": ("Inventario y Stock", "Catálogo de materiales, stock valorizado y alertas de mínimos"),
        "log_kardex": ("Ingresos y salidas", "Lo que llega al almacén y lo que se entrega a cada fase de la obra"),
        "log_recepcion": ("Recepción y Calidad", "Control de conformidad de entregas frente a requerimientos"),
        "log_reportes": ("Reportes y Exportación", "Descarga de información operativa y financiera del módulo")
    }
    titulo_vista, subtitulo_vista = mapa_titulos.get(pagina, ("PMO SEMBRA", "Plataforma de ejecución de obras"))
    st.markdown(f'<div class="app-topbar"><div class="app-topbar-left"><span class="app-module-pill">PMO</span><span class="app-tab-active">SEMBRA INMOBILIARIA</span></div><div class="app-topbar-right"><div class="app-project-chip">📁 {proyecto_global}</div><div class="app-user-chip"><div class="app-user-avatar">{iniciales}</div><div class="app-user-meta"><strong>{nombre_actual}</strong><span>{rol_actual}</span></div></div></div></div><div class="page-strip"><div><div class="page-breadcrumb">PMO SEMBRA / <b>{titulo_vista}</b> / {proyecto_global}</div><div class="page-title">{titulo_vista}</div></div><div class="page-subtitle">{subtitulo_vista}</div></div>', unsafe_allow_html=True)

    # Las listas de obras abren en la primera que ya tiene su plan cargado.
    con_plan = set(obtener_plan_fases(libro)[0].get("Proyecto", pd.Series(dtype=str)))
    idx_obra = next((i for i, p in enumerate(lista_todos_proyectos) if p.strip() in con_plan), 0)

    def resolver_proyecto():
        if proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"]: return proyecto_global
        return st.selectbox("Seleccionar Proyecto / Obra", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], index=idx_obra, key="sel_proyecto_operativo")

    def elegir_subfase(t, proy, key, donde=st, valor="", titulo="Subfase"):
        """La misma lista de subfases en todos los controles. Devuelve {Subfase, Fase}, vacíos mientras no se elija. Una obra sin subfases cargadas muestra sus fases."""
        subs = D.subfases(t, proy)
        if not subs:
            df_f = obtener_fases_proyecto(libro, proy)
            fases = df_f["Fase"].dropna().astype(str).tolist() if not df_f.empty else []
            if not fases:
                donde.warning(f"`{proy}` todavía no tiene subfases cargadas. La PMO las carga con el formato PP en 'Cargar formatos SEM-PMO'.")
                return {"Subfase": "", "Fase": "Sin Fase"}
            return {"Subfase": "", "Fase": donde.selectbox("Fase", fases, key=f"{key}_f_{proy}")}
        s = donde.selectbox(titulo, list(subs), index=list(subs).index(valor) if valor in subs else None, placeholder="Elige o escribe para buscar", format_func=lambda k: f"{k} · {subs[k]['Nombre']}", key=f"{key}_{proy}_{valor}")
        return {"Subfase": s or "", "Fase": subs[s]["Fase"] if s else ""}

    # El aviso se guarda en sesión porque st.rerun() borra lo que se muestra justo antes.
    # Tiene un lugar fijo: si apareciera y desapareciera, las pestañas volverían a la primera.
    lugar_aviso = st.empty()
    if st.session_state.get("aviso_carga"): lugar_aviso.success(st.session_state.pop("aviso_carga"))

    def terminar(mensaje):
        st.cache_data.clear()
        st.session_state.aviso_carga = mensaje
        st.session_state.n_reg = st.session_state.get("n_reg", 0) + 1
        st.rerun()

    n_reg = st.session_state.get("n_reg", 0)  # cambia al guardar, para que los formularios vuelvan en blanco

    usuario_reg = (email_actual or str(nombre_actual)).strip().lower()

    # ---------------- TAREAS DEL DÍA ----------------
    try: tareas_hoy = D.tareas_del_dia(leer_tablas(libro, tuple(D.HOJAS_TAREAS)))
    except Exception:
        tareas_hoy = []
        st.warning("No se pudieron leer las tareas del día. Pulsa «Actualizar Datos» en un minuto.")
    mis_tareas = [x for x in tareas_hoy if x["Email"] == usuario_reg]
    urgentes = [x for x in mis_tareas if x["Estado"] in ("Vencido", "Por vencer")]
    if urgentes and pagina != "mis_tareas":
        c_av, c_ir = st.columns([5, 1])
        c_av.warning("⏰ " + " · ".join(f"**{x['Reporte']}**: {'venció' if x['Estado'] == 'Vencido' else 'vence'} a las {x['Hora_Limite']}" for x in urgentes))
        if c_ir.button("Ver mis tareas", key="ir_tareas", use_container_width=True):
            st.session_state.pagina_actual = "mis_tareas"
            st.rerun()

    # ---------------- HOME PMO ----------------
    if pagina == "Home":
        try:
            html_panel, avisos_panel = preparar_tablero(libro, "" if es_portafolio else proyecto_global, D.hoy())
            components.html(html_panel, height=1550, scrolling=True)
            if avisos_panel:
                with st.expander(f"⚠️ Observaciones de los datos ({len(avisos_panel)})"):
                    for a in avisos_panel: st.markdown(f"- {a}")
        except FileNotFoundError: st.error("Falta el archivo `Tablero_plantilla.html` en el repositorio.")
        except Exception as e: st.error(f"No se pudo armar el tablero: {e}")
        with st.expander("🗓️ Cierre mensual"):
            fin_mes = D.hoy().replace(day=1) - timedelta(days=1)
            st.markdown(f"Guarda la foto del tablero al **{fin_mes:%d/%m/%Y}** (avance, costo, proyección y margen de cada obra) para ver su evolución mes a mes. Si ese cierre ya existe, se reemplaza.")
            if st.button(f"Guardar cierre de {fin_mes:%m/%Y}", key="btn_cierre"):
                try: n_cierre = guardar_cierre(libro, fin_mes, usuario_reg)
                except Exception as e: st.error(f"No se guardó el cierre: {e}")
                else: terminar(f"✅ Cierre de {fin_mes:%m/%Y} guardado para {n_cierre} obras.")

    # ---------------- MIS TAREAS ----------------
    elif pagina == "mis_tareas":
        st.markdown(f"### 📌 Mis tareas de hoy, {D.hoy():%d/%m/%Y}")
        PAGINA_TAREA = {"RS": "plan_rs", "TH": "plan_th", "KX": "log_kardex", "RES": "prod_restricciones", "VAL": "prod_validacion", "CIE": "Home"}
        ICONO = {"Vencido": "🔴", "Por vencer": "🟠", "Pendiente": "🔵", "Cumplido": "🟢"}
        if not mis_tareas: st.info("No tienes reportes programados para hoy.")
        for x in mis_tareas:
            c1, c2, c3 = st.columns([4, 1.3, 1.5])
            falta = "" if x["Estado"] == "Cumplido" else (f" · venció hace {-x['Minutos'] // 60} h {-x['Minutos'] % 60} min" if x["Minutos"] < 0 else f" · faltan {x['Minutos'] // 60} h {x['Minutos'] % 60} min")
            c1.markdown(f"{ICONO[x['Estado']]} **{x['Reporte']}**: {x['Estado'].lower()}{' · ' + x['Detalle'] if x['Detalle'] else ''}  \nHora límite {x['Hora_Limite']}{falta}")
            if x["Estado"] != "Cumplido" and x["Codigo"] in PAGINA_TAREA and c2.button("Ir a registrar" if x["Codigo"] in D.HOJA_REPORTE else "Ir", key=f"ir_{x['Codigo']}", use_container_width=True):
                st.session_state.pagina_actual = PAGINA_TAREA[x["Codigo"]]
                st.rerun()
            if x["Estado"] != "Cumplido" and x["Codigo"] in D.HOJA_REPORTE:
                with c3.popover("Sin restricciones esta semana" if x["Codigo"] == "RES" else "Hoy no hubo actividad", use_container_width=True):
                    motivo = st.text_input("Motivo", key=f"motivo_{x['Codigo']}", placeholder="Ej. feriado, sin personal en obra")
                    if st.button("Declarar sin actividad", key=f"declarar_{x['Codigo']}"):
                        if not motivo.strip(): st.warning("Escribe el motivo.")
                        else:
                            agregar_registro(libro, "Cumplimiento_Reportes", {"Fecha": str(D.hoy()), "Email": usuario_reg, "Codigo": x["Codigo"], "Proyecto": x["Proyecto"], "Motivo": motivo.strip(), "Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M")})
                            terminar(f"✅ {x['Reporte']}: declarado sin actividad hoy.")

        t_val = leer_tablas(libro, tuple(D.HOJAS_TAREAS))
        cargo = D.a_mi_cargo(t_val, nombre_actual)
        if cargo:
            cargo = D.a_mi_cargo({**t_val, **leer_tablas(libro, ("Meta_Subfase", "Partidas_Proyecto"))}, nombre_actual)
            st.markdown(f"#### ⚠️ Restricciones a tu cargo ({len(cargo)})")
            for reg_c, f_c in cargo:
                c1, c2 = st.columns([5.3, 1.5])
                plazo = "sin fecha" if f_c["Requerida"] is None else f"debe estar libre el {f_c['Requerida']:%d/%m/%Y}" + (f", venció hace {cuantos(int(-f_c['Dias']), 'día')}" if f_c["Situacion"] == "Vencida" else "")
                c1.markdown(f"{ICONO_REST[f_c['Situacion']]} **{f_c['Restriccion']}**  \n{f_c['Proyecto']} · {f_c['Actividad']} · {plazo}")
                if f_c["Estado"] == "Por confirmar": c2.caption("Avisaste que ya está. Se confirma en la reunión de la semana."); continue
                with c2.popover("Ya la levanté", use_container_width=True):
                    dia_c = st.date_input("¿Qué día se levantó?", value=D.hoy(), min_value=min(f_c["Registrada"] or D.hoy(), D.hoy()), max_value=D.hoy(), key=f"lev_f_{f_c['_Fila']}")
                    como_c = st.text_input("¿Cómo se levantó? (opcional)", placeholder="Ej. plano aprobado, carta 045", key=f"lev_c_{f_c['_Fila']}")
                    if st.button("Guardar", key=f"lev_b_{f_c['_Fila']}"):
                        try: cambiar_registros(libro, "Restricciones_Produccion", [(reg_c, D.levantar(reg_c, dia_c, como_c, usuario_reg, puede_validar))])
                        except ValueError as e: st.error(str(e))
                        else: terminar("✅ Restricción levantada." if puede_validar else "✅ Avisado. Se confirma en la reunión de la semana.")
        observados = [(h, r) for h in VALIDABLES for r in registros_de(t_val, h, ["observado"]) if str(r.get("Registrado_Por", "")).strip().lower() == usuario_reg]
        st.markdown(f"#### ✏️ Registros observados por corregir ({len(observados)})")
        aux_th = leer_tablas(libro, ("Personal_Obra", "Parametros_Obra", "TH_Tareo", "Asistencia_Obra")) if any(h == "TH_Tareo" for h, _ in observados) else {}
        t_eta = leer_tablas(libro, ("Etapas_Partida",)) if any(h == "RS_Campo" for h, _ in observados) else {}
        if not observados: st.caption("Cuando quien valida observa un registro tuyo, aparece aquí con su comentario para que lo corrijas y lo reenvíes.")
        for h, r in observados:
            titulo_reg = (r.get("Elemento") if h == "Concreto_Vaciados" else "") or r.get("Partida") or r.get("Material") or r.get("Descripcion") or r.get("Categoria") or ""
            if h == "RS_Campo" and isinstance(r.get("Etapa"), str) and r["Etapa"]: titulo_reg += f" · {r['Etapa']}"
            with st.expander(f"{VALIDABLES[h][0]} · {r.get('Fecha', '')} · {r.get('Proyecto', '')} · {titulo_reg}", expanded=len(observados) == 1):
                st.warning(f"**{r.get('Validado_Por', '')}** observó: {r.get('Comentario_Validacion', '') or 'sin comentario'}")
                with st.form(f"corregir_{h}_{r['_Fila']}"):
                    det_th = D.detalle_a_dict(r.get("Detalle")) if h == "TH_Tareo" else {}
                    det_mx = D.texto_a_mixers(r.get("Detalle_Mixers")) if h == "Concreto_Vaciados" else []
                    eta_c = [e for e, _ in D.etapas_partida(t_eta, r.get("Proyecto")).get(str(r.get("Codigo_Partida", "")).strip(), {}).values()] if h == "RS_Campo" else []
                    campos_f = [c for c in VALIDABLES[h][2] if not (h == "RS_Campo" and c == "Etapa" and not eta_c) and not (det_th and c == "HH_Real") and not (det_mx and c in ("M3_Recibido", "Guias"))]
                    if det_mx: ed_mx = rejilla(pd.DataFrame(det_mx)[["Guia", "M3"]], {"M3": ("m³ de esta guía para el elemento", "", False)}, key=f"mix_{r['_Fila']}", num_rows="dynamic", hide_index=True, use_container_width=True, column_config={"Guia": "Número de guía"})
                    if det_th:
                        quien_th = {str(q["Codigo"]).strip(): q for q in D.del_proyecto(aux_th["Personal_Obra"], r.get("Proyecto")).to_dict(orient="records")}
                        ed_th = rejilla(pd.DataFrame([{"Código": k, "Trabajador": str(quien_th.get(k, {}).get("Trabajador", "")), "Horas": float(v)} for k, v in det_th.items()]), {"Horas": ("Horas", "", False)}, key=f"det_{r['_Fila']}", hide_index=True, use_container_width=True, disabled=["Código", "Trabajador"])
                    nuevos, cols_f, tit_f = {}, [c for k in range(0, len(campos_f), 4) for c in st.columns(4 if len(campos_f) > 4 else len(campos_f))], {**NOMBRES_CONCRETO, **(NOMBRES_RS if h == "RS_Campo" else {})}
                    for col_f, campo in zip(cols_f, campos_f):
                        if campo == "Ejecuta": nuevos[campo] = col_f.selectbox("¿Quién lo ejecutó?", list(EJECUTA), index=int(D.es_casa(r.get("Ejecuta"))), format_func=EJECUTA.get, key=f"c_{h}_{r['_Fila']}_{campo}")
                        elif campo == "Etapa" and h == "RS_Campo": nuevos[campo] = col_f.selectbox("Etapa", eta_c, index=next((k for k, x in enumerate(eta_c) if D.norm(x) == D.norm(r.get(campo))), None), placeholder="Partida completa", key=f"c_{h}_{r['_Fila']}_{campo}") or ""
                        elif campo == "Subcontratista":
                            scs = D.subcontratistas(t_val, r.get("Proyecto"), [r.get(campo)])
                            nuevos[campo] = col_f.selectbox("Nombre del SC", scs, index=next((k for k, x in enumerate(scs) if D.norm(x) == D.norm(r.get(campo))), None), placeholder="Elige o escribe", accept_new_options=True, key=f"c_{h}_{r['_Fila']}_{campo}") or ""
                        elif campo in CAMPOS_NUMERICOS: nuevos[campo] = col_f.number_input(tit_f.get(campo, campo.replace("_", " ")), min_value=0.0, value=D.num(r.get(campo)), key=f"c_{h}_{r['_Fila']}_{campo}")
                        else: nuevos[campo] = col_f.text_input(tit_f.get(campo, campo.replace("_", " ")), value=str(r.get(campo, "") or ""), key=f"c_{h}_{r['_Fila']}_{campo}")
                    anular = st.checkbox("Anular este registro (no corresponde)", key=f"anular_{h}_{r['_Fila']}")
                    reenviar = st.form_submit_button("Reenviar a validación")
                    mix_c, err_mx = D.revisar_mixers(ed_mx.to_dict(orient="records")) if det_mx else ([], [])
                    err_as = D.exceso_de_asistencia(aux_th, r, dict(zip(ed_th["Código"], ed_th["Horas"])), {k: str(q.get("Trabajador", k)) for k, q in quien_th.items()}) if det_th and reenviar and not anular else []
                    if err_as: st.error(" ".join(err_as))
                    elif reenviar and det_th and any(D.num(h_) > 16 for h_ in ed_th["Horas"]): st.error("Un trabajador no puede tener más de 16 horas en el día.")
                    elif reenviar and not anular and h == "RS_Campo" and D.es_casa(nuevos["Ejecuta"]) and nuevos["Subcontratista"]: st.error("Dice in house y también tiene el nombre de un SC. Deja solo uno.")
                    elif reenviar and not anular and (err_mx or (det_mx and not mix_c)): st.error(" ".join(err_mx) or "Pon al menos un mixer.")
                    elif reenviar:
                        if det_th: nuevos.update(D.corregir_tareo(r, dict(zip(ed_th["Código"], ed_th["Horas"])), D.parametros(aux_th, r.get("Proyecto")), D.costos_persona(aux_th["Personal_Obra"], r.get("Proyecto"), D.parametros(aux_th, r.get("Proyecto")))))
                        if det_mx: nuevos.update({"M3_Recibido": round(sum(x["M3"] for x in mix_c), 3), "Guias": ", ".join(x["Guia"] for x in mix_c), "Mixers": len(mix_c), "Detalle_Mixers": D.mixers_a_texto(mix_c)})
                        if h == "Concreto_Vaciados": nuevos["Elemento"] = D.limpiar_elemento(nuevos["Elemento"])
                        if h == "CS_Movimientos": nuevos["Costo_Total"] = round(nuevos["Cantidad"] * nuevos["Costo_Unitario"], 2)
                        if h == "RS_Campo": nuevos["Cumplio"] = "No programado" if nuevos["Metrado_Plan"] <= 0 else ("Sí" if nuevos["Metrado_Real"] >= nuevos["Metrado_Plan"] else "No")
                        estado_n = "Anulado" if anular else "Pendiente"
                        cambios = {} if anular else nuevos
                        try: cambiar_registros(libro, h, [(r, {**cambios, "Estado_Validacion": estado_n, "Historial": D.sumar_historial(r, "Anulado" if anular else "Corregido y reenviado", usuario_reg)})])
                        except ValueError as e: st.error(str(e))
                        else: terminar("✅ Registro anulado." if anular else "✅ Registro corregido. Volvió a quedar pendiente de validación.")

    # ---------------- RECORDATORIOS ----------------
    elif pagina == "recordatorios" and es_pmo:
        st.markdown(f"### 🔔 Cumplimiento de reportes, {D.ahora():%d/%m/%Y %H:%M}")
        r_hoy, r_cel, r_hor, r_env = st.tabs(["📋 Hoy", "📱 Celulares", "🕒 Horarios", "🤖 Envío automático"])
        with r_hoy:
            if not tareas_hoy: st.info("Hoy no hay reportes programados, o los usuarios no tienen un rol con tareas.")
            else:
                conteo = pd.Series([x["Estado"] for x in tareas_hoy]).value_counts()
                for c_m, e in zip(st.columns(4), ["Cumplido", "Pendiente", "Por vencer", "Vencido"]): c_m.metric(e, int(conteo.get(e, 0)))
                pendientes = [x for x in tareas_hoy if x["Estado"] != "Cumplido"]
                st.caption("«Avisar» abre WhatsApp con el mensaje ya escrito; tú decides si lo envías.")
                for n, x in enumerate(pendientes):
                    c1, c2, c3, c4 = st.columns([2.2, 3, 1.6, 1.4])
                    c1.markdown(f"**{x['Nombre']}**  \n{x['Rol']}")
                    c2.markdown(f"{x['Reporte']}  \n{x['Proyecto']}{' · ' + x['Detalle'] if x['Detalle'] else ''}")
                    c3.markdown(f"{ {'Vencido': '🔴', 'Por vencer': '🟠', 'Pendiente': '🔵'}[x['Estado']]} {x['Estado']}  \nLímite {x['Hora_Limite']}")
                    if x["Celular"]: c4.link_button("Avisar", f"https://wa.me/{x['Celular']}?text={quote(D.mensaje_wa(x))}", use_container_width=True)
                    else: c4.caption("Sin celular")
                if not pendientes: st.success("Todos cumplieron sus reportes de hoy.")
        with r_cel:
            lista_us = D.usuarios(df_usuarios)
            st.markdown("Escribe el celular de cada persona (9 dígitos, o con código de país). Se guarda solo en la hoja `Usuarios_Roles`.")
            df_cel = st.data_editor(pd.DataFrame([{"Email": u["email"], "Nombre": u["nombre"], "Rol": u["rol"], "Celular": u["celular"]} for u in lista_us]).astype(str), disabled=["Email", "Nombre", "Rol"], hide_index=True, use_container_width=True, key="editor_cel")
            if st.button("Guardar celulares", key="btn_cel"):
                malos = [r["Nombre"] for _, r in df_cel.iterrows() if str(r["Celular"] or "").strip() and not D.celular_wa(r["Celular"])]
                if malos: st.error(f"Revisa el celular de: {', '.join(malos)}. Debe tener 9 dígitos y empezar en 9, o llevar código de país.")
                else:
                    guardar_celulares(libro, {r["Email"]: D.celular_wa(r["Celular"]) for _, r in df_cel.iterrows()})
                    terminar("✅ Celulares guardados.")
        with r_hor:
            st.markdown("Estos horarios son una **propuesta inicial**: ajústalos a lo que acuerdes con cada obra. En *Días* usa L, M, X, J, V, S, D; en el cierre mensual, el número de día hábil. *Aviso min* es con cuántos minutos de anticipación se avisa. En *Rol*, «campo» incluye al Ingeniero de Campo, «produccion» al Residente y «logistica» al Jefe de Almacén.")
            cfg = D.tabla_config(leer_tablas(libro, tuple(D.HOJAS_TAREAS))["Config_Reportes"]).astype({"Aviso_Min": int})
            cfg = cfg.assign(Dias=cfg["Dias"].astype(str), Hora_Limite=cfg["Hora_Limite"].astype(str))
            cfg_n = st.data_editor(cfg, hide_index=True, disabled=["Codigo", "Reporte"], use_container_width=True, key="editor_cfg", column_config={"Frecuencia": st.column_config.SelectboxColumn(options=["Diario", "Semanal", "Mensual"]), "Activo": st.column_config.SelectboxColumn(options=["Sí", "No"])})
            if st.button("Guardar horarios", key="btn_cfg"):
                error_cfg = D.revisar_config(cfg_n)
                if error_cfg: st.error(error_cfg)
                else:
                    ws_c, enc_c = asegurar_columnas_hoja(libro, "Config_Reportes", D.COLS_CONFIG)
                    escribir_hoja_completa(ws_c, [enc_c] + [fila_a_texto(r, enc_c) for r in cfg_n.to_dict(orient="records")])
                    terminar("✅ Horarios guardados.")
        with r_env:
            st.markdown("El envío automático lo hace un script de Google que revisa esta misma base cada 10 minutos, aunque nadie tenga la app abierta. Se instala una vez con el archivo `Recordatorios_WhatsApp.gs` y necesita una cuenta de WhatsApp Business. Mientras no la conectes, trabaja en modo de prueba: anota a quién avisaría, sin enviar nada.")
            av = leer_tablas(libro, ("Avisos_WhatsApp",))["Avisos_WhatsApp"]
            if av.empty: st.info("Todavía no hay avisos registrados: el script aún no se ha instalado o no ha tenido a quién avisar.")
            else: st.dataframe(tabla_visible(av.tail(50).iloc[::-1]), use_container_width=True, hide_index=True)

    # ---------------- CARGA DE FORMATOS SEM-PMO ----------------
    elif pagina == "carga_formatos" and es_pmo:
        st.markdown("### 📂 Cargar formatos SEM-PMO")
        st.markdown("Sube los formatos de tus carpetas, de una o varias obras a la vez: **PF** plan de fases, **PP** presupuesto meta, **RS** reporte semanal, **SC** subcontratos, **CS** compras y **KX** kardex. La app reconoce cada uno y su obra. Volver a subir un formato reemplaza solo los datos de esa obra.")
        archivos_f = st.file_uploader("Formatos (.xlsx)", type=["xlsx"], accept_multiple_files=True, key=f"up_formatos_{st.session_state.get('n_formatos', 0)}")
        leidos, errores_f, vistos = [], [], {}
        for a in archivos_f or []:
            try:
                r = leer_formato(a.getvalue(), a.name)
                if (r["tipo"], r["proyecto"]) in vistos: errores_f.append(f"«{a.name}» repite el formato {r['tipo']} de {r['proyecto']} («{vistos[(r['tipo'], r['proyecto'])]}»). Deja solo uno.")
                else: vistos[(r["tipo"], r["proyecto"])] = a.name; leidos.append(r)
            except Exception as e: errores_f.append(str(e))
        for e in errores_f: st.error(e)
        if leidos:
            st.dataframe(pd.DataFrame([{"Formato": r["tipo"], "Obra": r["proyecto"], "Contenido": (f"{len(r['proyectos'])} proyectos" if r["proyectos"] else ", ".join(f"{k}: {len(v)}" for k, v in r["tablas"].items())), "Meta (S/)": D.meta_de(r), "Archivo": r["archivo"]} for r in leidos]), use_container_width=True, hide_index=True)
            if not errores_f and st.button(f"💾 Guardar {cuantos(len(leidos), 'formato')} en la base", key="btn_formatos"):
                try:
                    with st.spinner("Guardando en Google Sheets…"): resumen_f = guardar_formatos(libro, leidos, usuario_reg)
                except Exception as e: st.error(f"La carga se detuvo: {e}. Lo que ya se guardó queda bien; vuelve a pulsar Guardar para completar.")
                else:
                    st.session_state.n_formatos = st.session_state.get("n_formatos", 0) + 1
                    terminar("  \n".join(resumen_f))

        st.markdown("#### 🏗️ Avance acumulado de obras ya iniciadas")
        st.markdown("Para que el tablero no muestre atrasada a una obra que ya venía trabajando, descarga su plantilla, escribe el metrado ejecutado acumulado de cada partida (en las que van por etapas, el de cada etapa) y súbela. Queda pendiente de validación, como cualquier avance, y no afecta el PPC.")
        t_ac = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        con_part = [p for p in lista_todos_proyectos if not D.del_proyecto(t_ac["Partidas_Proyecto"], p).empty]
        if not con_part: st.info("Primero carga el formato RS de la obra.")
        else:
            a1, a2, a3 = st.columns([2, 1, 1.5])
            proy_ac = a1.selectbox("Obra", con_part, key="ac_proy")
            fecha_ac = a2.date_input("Fecha de corte", value=D.hoy(), max_value=D.hoy(), key="ac_fecha")
            part_ac = D.renglones_avance(t_ac, proy_ac)
            buf_ac = io.BytesIO()
            with pd.ExcelWriter(buf_ac, engine="openpyxl") as writer: part_ac[["Item", "Fase", "Partida", "Etapa", "Unidad", "Metrado", "Aprobado", "Por_Validar"]].assign(Metrado_Acumulado=None).to_excel(writer, index=False, sheet_name="Avance")
            a3.download_button("⬇️ Descargar plantilla", data=buf_ac.getvalue(), file_name=f"avance_acumulado_{proy_ac.replace(' ', '_')}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="dl_avance", use_container_width=True)
            archivo_ac = st.file_uploader("Plantilla llena (.xlsx)", type=["xlsx"], key=f"up_avance_{n_reg}")
            if archivo_ac is not None:
                try: regs_ac, err_ac = D.avance_acumulado(pd.read_excel(archivo_ac, dtype={"Item": str}), part_ac, proy_ac, fecha_ac)
                except Exception as e: regs_ac, err_ac = [], [f"No se pudo leer la plantilla: {e}"]
                for e in err_ac[:10]: st.error(e)
                if not regs_ac and not err_ac: st.info("La plantilla no trae metrados nuevos.")
                if regs_ac and not err_ac and st.button(f"💾 Registrar el avance de {cuantos(len(regs_ac), 'partida')} de {proy_ac}", key="btn_avance"):
                    ws_ac, enc_ac = asegurar_columnas_hoja(libro, "RS_Campo", HOJAS_REQUERIDAS["RS_Campo"])
                    ws_ac.append_rows([fila_a_texto(registro_nuevo(r, usuario_reg), enc_ac) for r in regs_ac])
                    terminar(f"✅ Avance acumulado de {cuantos(len(regs_ac), 'partida')} registrado. Apruébalo en Validar registros.")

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
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": "Insumos_Proyecto", "Modo": modo_ins, "Filas": len(df_proc), "Estado": "OK"})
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
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": hoja_usada, "Modo": modo_fases, "Filas": n_fases, "Estado": "OK"})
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
        proy_prod = proyecto_global if proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"] else st.selectbox("Proyecto a analizar en Producción", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], index=idx_obra, key="prod_panel_proy_sel")
        t_prod = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Restricciones_Produccion"]))
        df_rs_p = D.del_proyecto(t_prod["RS_Campo"], proy_prod)
        fases_disp = obtener_fases_proyecto(libro, proy_prod)
        fase_filtro = st.selectbox("Filtrar por Fase del plan vigente", ["Todas las fases"] + (fases_disp["Fase"].astype(str).tolist() if not fases_disp.empty else []), key="prod_panel_fase_sel")
        en_fase = lambda df: df if df.empty or fase_filtro == "Todas las fases" or "Fase" not in df.columns else df[df["Fase"].astype(str).str.strip() == fase_filtro]
        df_rs_v = en_fase(df_rs_p)
        pendientes_rs = int(D.estado_validacion(df_rs_v).str.lower().isin(["pendiente", "observado"]).sum()) if not df_rs_v.empty else 0
        if pendientes_rs: st.warning(f"⏳ {cuantos(pendientes_rs, 'registro')} de avance sin aprobar. No cuentan hasta que se validen.")
        df_rs_aprob, df_ag_fase = D.solo_aprobados(df_rs_v), en_fase(D.avance_fases(t_prod, proy_prod))
        ppc = D.calcular_ppc(df_rs_aprob) if not df_rs_aprob.empty else None
        real = plan = None
        if not df_ag_fase.empty and "Meta" in df_ag_fase.columns and df_ag_fase["Meta"].sum() > 0:
            real, plan = ((df_ag_fase[c] * df_ag_fase["Meta"]).sum() / df_ag_fase["Meta"].sum() for c in ("Avance_Real", "Avance_Plan"))
        rest_p = D.kpi_restricciones(en_fase(D.restricciones(t_prod, proy_prod)))
        rest_abiertas = rest_p["Abiertas"]
        sin_avance = df_rs_aprob.empty
        color = lambda v, verde, ambar: COLORES["texto"] if v is None else (COLORES["verde"] if v >= verde else (COLORES["ambar"] if v >= ambar else COLORES["rojo"]))
        st.markdown(f'<div class="alm-kpi-grid"><div class="alm-kpi"><div class="alm-kpi-label">PPC (Cumplimiento)</div><div class="alm-kpi-val" style="color:{color(ppc, 0.75, 0.60)};">{"—" if ppc is None else f"{ppc * 100:.1f}%"}</div><div class="alm-kpi-sub">{len(df_rs_aprob)} aprobados</div></div><div class="alm-kpi"><div class="alm-kpi-label">Avance real</div><div class="alm-kpi-val">{"—" if real is None or sin_avance else f"{real:.1f}%"}</div><div class="alm-kpi-sub">Línea base a hoy: {"—" if plan is None else f"{plan:.1f}%"}</div></div><div class="alm-kpi"><div class="alm-kpi-label">Brecha de avance</div><div class="alm-kpi-val" style="color:{color(None if real is None or sin_avance else real - plan, 0, -5)};">{"—" if real is None or sin_avance else f"{real - plan:+.1f} pt"}</div><div class="alm-kpi-sub">Real − línea base</div></div><div class="alm-kpi"><div class="alm-kpi-label">Restricciones Abiertas</div><div class="alm-kpi-val" style="color:{COLORES["rojo"] if rest_abiertas > 0 else COLORES["verde"]};">{rest_abiertas}</div><div class="alm-kpi-sub">{cuantos(rest_p["Vencidas"], "vencida")}</div></div></div>', unsafe_allow_html=True)
        if df_rs_v.empty: st.info(f"Aún no hay registros de campo (RS) para `{proy_prod}` en este filtro. Regístralos en 'Reporte diario de avance'.")
        else:
            col_g1, col_g2 = st.columns(2)
            causas = D.columna(df_rs_aprob, "Causa").astype(str).str.strip()
            with col_g1: render_barras_svg("📉 Causas de Incumplimiento", list(causas[~causas.str.lower().isin(["", "nan", "ninguna"])].value_counts().to_dict().items()), color=COLORES["rojo"])
            with col_g2: render_barras_svg("🏗️ Registros Aprobados por Subfase", list(D.con_subfase(df_rs_aprob, t_prod, proy_prod)["Subfase"].replace("", "Sin subfase").value_counts().head(8).to_dict().items()) if not df_rs_aprob.empty else [], color=COLORES["azul"])
        if not df_ag_fase.empty:
            col_g3, col_g4 = st.columns(2)
            with_ppc = df_ag_fase[df_ag_fase["PPC_Pct"].notna()]
            with col_g3: render_barras_svg("📌 PPC por Fase (%)", [(str(r["Fase"]), float(r["PPC_Pct"])) for _, r in with_ppc.iterrows()], color=COLORES["verde"])
            with col_g4: render_barras_svg("📈 Avance Real por Fase (%)", [(str(r["Fase"]), float(r["Avance_Real"])) for _, r in df_ag_fase.iterrows() if r["Avance_Real"] > 0] if "Avance_Real" in df_ag_fase.columns else [], color=COLORES["azul"])
            st.markdown("#### Resumen por Fase (solo aprobados)")
            st.dataframe(sin_meta(df_ag_fase), use_container_width=True, hide_index=True)
        if not df_rs_v.empty:
            st.markdown("#### Últimos registros de campo (RS), todos los estados")
            st.dataframe(tabla_visible(df_rs_v.tail(20)), use_container_width=True, hide_index=True)

    # ---------------- VALIDACIÓN ----------------
    elif pagina == "prod_validacion":
        if not puede_validar:
            st.error("⛔ Solo Producción, Residencia, la PMO o Gerencia pueden validar registros.")
            st.stop()
        st.markdown("### ✅ Validación de registros")
        st.markdown("Cada registro nace **Pendiente**. Al **aprobarlo** entra a los avances, costos y stock; al **observarlo** vuelve a su autor con tu comentario para que lo corrija; al **rechazarlo** queda fuera. Todo queda en su historial.")
        opciones_val = ["Todos"] + lista_todos_proyectos if ve_todas else [proyecto_global]
        proy_val = st.selectbox("Proyecto a validar", opciones_val, index=opciones_val.index(proyecto_global) if proyecto_global in opciones_val else 0, key="val_proy_sel")
        t_val = leer_tablas(libro, tuple(D.HOJAS_TAREAS + ["Partidas_Proyecto", "Etapas_Partida", "Insumos_Proyecto", "Inventario_Stock", "Parametros_Obra", "Meta_Subfase", "Personal_Obra", "Asistencia_Obra"]))
        en_proy, regla_v = lambda r: proy_val == "Todos" or str(r.get("Proyecto", "")).strip().lower() == proy_val.strip().lower(), D.quien_valida(D.usuarios(t_val["Usuarios_Roles"]))
        pend = {h: [{**r, "Valida": regla_v(h, r.get("Registrado_Por"), r.get("Proyecto"))} for r in registros_de(t_val, h, ["pendiente"]) if en_proy(r)] for h in VALIDABLES}
        if es_pmo: st.caption("La PMO puede validar todo. La columna «Valida» dice a quién le toca: producción el tareo; residencia el avance, el concreto y los ingresos y salidas de almacén.")
        else:
            propios = [r["Valida"] for rs in pend.values() for r in rs if str(r.get("Registrado_Por", "")).strip().lower() == usuario_reg]
            pend = {h: [r for r in rs if r["Valida"] == rol_norm] for h, rs in pend.items()}
            if propios: st.info(f"Tienes {cuantos(len(propios), 'registro')} sin validar: lo hace {' o '.join(D.NOMBRE_NIVEL[x] for x in D.NIVEL if x in propios)}.")
        hojas_val = [h for h in VALIDABLES if es_pmo or pend[h] or D.VALIDADOR[h] == rol_norm]
        saldos, contra_v = {}, {}
        for p in {r["Proyecto"] for r in pend["RS_Campo"]}:
            df_av = D.avance_partidas(t_val, p)
            if not df_av.empty: saldos.update({(p, x["Item"], D.norm(x.get("Etapa", ""))): (x["Metrado"], x["Aprobado"], x["Unidad"]) for q in (df_av, D.renglones_avance(t_val, p)) for x in q.to_dict(orient="records")})
        stock_v = D.tabla_stock(t_val) if pend.get("CS_Movimientos") else pd.DataFrame()
        stock_d = {(r["Proyecto"], r["Codigo"]): r["Stock"] for _, r in stock_v.iterrows()} if not stock_v.empty else {}

        for tab_obj, h in zip(st.tabs([f"{VALIDABLES[h][0]} ({len(pend[h])})" for h in hojas_val]), hojas_val):
            with tab_obj:
                regs = pend[h]
                if not regs:
                    st.success("No hay registros pendientes.")
                    continue
                avisos_v = []
                for r in regs:
                    if h == "RS_Campo":
                        et_r = r.get("Etapa") if isinstance(r.get("Etapa"), str) else ""
                        s = saldos.get((r["Proyecto"], str(r.get("Codigo_Partida", "")).strip(), D.norm(et_r)))
                        if s and s[0] > 0: r["Al_Aprobar"] = round((s[1] + D.num(r.get("Metrado_Real"))) / s[0] * 100, 1)
                        if s and s[1] + D.num(r.get("Metrado_Real")) > s[0] * 1.001: avisos_v.append(f"Fila {r['_Fila']}: {r.get('Partida')}{f' · {et_r}' if et_r else ''} pasaría a {s[1] + D.num(r.get('Metrado_Real')):,.2f} {s[2]}, más que los {s[0]:,.2f} del presupuesto. Si es un mayor metrado, regístralo en el control de cambios.")
                        if not s: avisos_v.append(f"Fila {r['_Fila']}: {f'la etapa «{et_r}» no está en esa partida' if et_r else 'no tiene partida del presupuesto'}; al aprobarla cuenta para el PPC, pero no para el avance.")
                    if h == "RS_Campo" and r.get("Comentario") != D.COMENTARIO_ACUM and (f_c := D.a_fecha(r.get("Fecha"))):
                        if (r["Proyecto"], f_c) not in contra_v: contra_v[(r["Proyecto"], f_c)] = {c["Item"]: c for c in D.contraste_concreto(t_val, r["Proyecto"], f_c)}
                        c = contra_v[(r["Proyecto"], f_c)].get(str(r.get("Codigo_Partida", "")).strip(), {})
                        if c.get("Contraste") in CONTRASTE_AVISO: avisos_v.append(f"Fila {r['_Fila']}, {f_c:%d/%m}, {c['Item']} {c['Partida']}: {CONTRASTE_AVISO[c['Contraste']].format(**c)}")
                    if h == "CS_Movimientos" and "salida" in str(r.get("Tipo_Movimiento", "")).lower():
                        hay = stock_d.get((str(r.get("Proyecto", "")).strip().upper(), str(r.get("Codigo", "")).strip().upper()), 0.0)
                        if D.num(r.get("Cantidad")) > hay: avisos_v.append(f"Fila {r['_Fila']}: salen {D.num(r.get('Cantidad')):g} de {r.get('Material')} y el stock aprobado es {hay:g}. Revisa si falta aprobar una entrada.")
                    if h == "CS_Movimientos" and "entrada" in str(r.get("Tipo_Movimiento", "")).lower() and D.num(r.get("Costo_Unitario")) <= 0: avisos_v.append(f"Fila {r['_Fila']}: {r.get('Material')} ingresa sin precio. Ponlo en Ingresos y salidas, pestaña Precios; mientras tanto se usa el precio meta.")
                    if h == "Concreto_Vaciados" and D.num(r.get("M3_Teorico")) > 0:
                        pct_v, ppto_v = (D.num(r.get("M3_Recibido")) - D.num(r.get("M3_Reusado"))) / D.num(r.get("M3_Teorico")) * 100 - 100, D.desperdicio_ppto(t_val, r.get("Proyecto")).get(str(r.get("Etapa") or "").strip())
                        if (est_v := D.estado_desperdicio(round(pct_v, 1), ppto_v)) in ("Sobre lo presupuestado", "Llegó menos que el plano"): avisos_v.append(f"Fila {r['_Fila']}: {r.get('Elemento')} tiene {pct_v:.1f} % de desperdicio{f' y lo presupuestado es {ppto_v:g} %' if est_v.startswith('Sobre') else ': los mixers suman menos que el plano'}. Causa: {r.get('Comentario') or 'sin causa'}.")
                if h == "TH_Tareo":
                    nom_s, nom_o, hh_s = {}, {}, {}
                    for p in {r["Proyecto"] for r in regs}:
                        nom_s.update(D.nombres_subfase(t_val, p)); nom_o.update({(p, str(q["Codigo"]).strip()): str(q["Trabajador"]) for q in D.del_proyecto(t_val["Personal_Obra"], p).to_dict(orient="records")})
                    for r in regs:
                        r["Obreros"] = ", ".join(f"{nom_o.get((r['Proyecto'], k), k)} {v:g}" for k, v in D.detalle_a_dict(r.get("Detalle")).items())
                        et_s = f"{r.get('Subfase') or ''} {nom_s.get(str(r.get('Subfase') or '').strip(), '')}".strip() or str(r.get("Fase") or "Sin fase")
                        hh_s[et_s] = hh_s.get(et_s, 0.0) + D.num(r.get("HH_Real"))
                    render_barras_svg("HH por subfase, por validar", sorted(hh_s.items()), dec=1)
                    for p, f_ in sorted({(r["Proyecto"], D.a_fecha(r.get("Fecha"))) for r in regs if D.a_fecha(r.get("Fecha"))}, key=str):
                        falta_r = D.por_repartir(t_val, p, f_)
                        if falta_r: avisos_v.append(f"{f_:%d/%m/%Y}: según la asistencia faltan repartir {sum(falta_r.values()):,.1f} HH de " + ", ".join(f"{nom_o.get((p, k), k)} ({v:g})" for k, v in list(falta_r.items())[:6]) + ".")
                st.dataframe(tabla_visible(D.con_subfase(pd.DataFrame(regs), t_val), ["_Fila"] + VALIDABLES[h][1] + (["Valida"] if es_pmo else [])).rename(columns={"_Fila": "Fila", **NOMBRES_CONCRETO, **(NOMBRES_RS if h == "RS_Campo" else {})}), use_container_width=True, hide_index=True)
                for a in avisos_v: st.warning(a)
                por_fila = {r["_Fila"]: r for r in regs}
                etiqueta = lambda n, m=por_fila: f"Fila {n} · {m[n].get('Fecha', '')} · {(m[n].get('Elemento') if 'M3_Teorico' in m[n] else '') or m[n].get('Partida') or m[n].get('Material') or m[n].get('Descripcion') or m[n].get('Categoria') or ''}{' · ' + str(m[n].get('Categoria')) if m[n].get('Partida') and m[n].get('Categoria') else ''}{' · ' + m[n]['Etapa'] if 'Metrado_Real' in m[n] and isinstance(m[n].get('Etapa'), str) and m[n]['Etapa'] else ''} · {m[n].get('Registrado_Por', '')}"
                if h == "TH_Tareo":
                    with st.expander("🔀 Corregir la distribución: pasar horas a otra actividad o subfase"):
                        r_m = por_fila[st.selectbox("Registro de tareo", list(por_fila), format_func=lambda n: f"{etiqueta(n)} · {D.num(por_fila[n].get('HH_Real')):g} HH", key=f"mover_reg_{n_reg}")]
                        dest = D.actividades(t_val, r_m["Proyecto"])
                        k_m = st.selectbox("Actividad correcta", list(dest), index=None, placeholder="Busca por nombre, ítem o subfase", format_func=lambda k: f"{dest[k]['Subfase']} · {dest[k]['Partida']}" + (f" ({k})" if dest[k]["Item"] else ""), key=f"mover_dest_{n_reg}")
                        st.caption("Pasa el registro completo y sigue pendiente hasta que lo apruebes. Si solo cambian algunas horas, obsérvalo y lo corrige su autor.")
                        if st.button("Pasar a esa actividad", key="btn_mover"):
                            if not k_m: st.warning("Elige la actividad correcta.")
                            elif (dest[k_m]["Item"], dest[k_m]["Subfase"]) == (str(r_m.get("Codigo_Partida") or "").strip(), str(r_m.get("Subfase") or "").strip()): st.warning("El registro ya está en esa actividad.")
                            else:
                                antes = f"{r_m.get('Codigo_Partida') or 'sin partida'}, {r_m.get('Subfase') or r_m.get('Fase')}"
                                try: cambiar_registros(libro, h, [(r_m, {"Estado_Validacion": r_m["Estado_Validacion"], "Fase": dest[k_m]["Fase"], "Subfase": dest[k_m]["Subfase"], "Codigo_Partida": dest[k_m]["Item"], "Partida": dest[k_m]["Partida"], "Unidad": dest[k_m]["Unidad"], "Historial": D.sumar_historial(r_m, "Cambió de actividad", usuario_reg, f"antes {antes}")})])
                                except ValueError as e: st.error(str(e))
                                else: terminar(f"✅ {D.num(r_m.get('HH_Real')):g} HH pasaron a {dest[k_m]['Partida']}. Falta aprobarlas.")
                todos_v = st.checkbox(f"Seleccionar {'el único registro' if len(regs) == 1 else f'los {len(regs)}'}", key=f"todos_{h}_{n_reg}")
                elegidas = list(por_fila) if todos_v else st.multiselect("Registros a validar", list(por_fila), format_func=etiqueta, key=f"sel_val_{h}_{n_reg}", placeholder="Elige uno o varios")
                if len(elegidas) == 1 and str(por_fila[elegidas[0]].get("Historial", "")).strip(): st.caption("Historial: " + str(por_fila[elegidas[0]]["Historial"]).replace(" | ", "  →  "))
                comentario = st.text_input("Comentario (obligatorio para observar o rechazar)", key=f"com_val_{h}_{n_reg}")
                for col_b, texto_b, estado_b in zip(st.columns(3), ["✅ Aprobar", "✏️ Observar", "❌ Rechazar"], ["Aprobado", "Observado", "Rechazado"]):
                    if col_b.button(texto_b, key=f"{estado_b}_{h}", use_container_width=True):
                        if not elegidas: st.warning("Selecciona al menos un registro.")
                        elif estado_b != "Aprobado" and not comentario.strip(): st.warning("Escribe el comentario: es lo que leerá el autor.")
                        else:
                            try: validar_registros(libro, h, [por_fila[n] for n in elegidas], estado_b, usuario_reg, comentario.strip())
                            except Exception as e: st.error(f"No se guardó la validación: {e}")
                            else: terminar(f"✅ {cuantos(len(elegidas), 'registro')} {estado_b.lower()}{'' if len(elegidas) == 1 else 's'}.")

    # ---------------- REPORTE DIARIO DE AVANCE ----------------
    elif pagina == "plan_rs":
        st.markdown("### 📝 Reporte diario de avance")
        proy_op = resolver_proyecto()
        t_rs = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        df_part = D.renglones_avance(t_rs, proy_op)
        if df_part.empty: st.info(f"`{proy_op}` todavía no tiene su presupuesto cargado, y el avance se registra sobre sus partidas. La PMO lo carga en «Cargar formatos SEM-PMO».")
        else:
            f1, f2, f3, f4 = st.columns([1, 1.7, 1.7, 1.2])
            a_fecha = f1.date_input("Fecha", value=D.hoy(), max_value=D.hoy(), key=f"av_f_{proy_op}")
            cap_a = f2.selectbox("Capítulo del presupuesto", list(dict.fromkeys(df_part["Capitulo_Ppto"])), index=None, placeholder="Todos", key=f"av_cap_{proy_op}")
            sub_a = elegir_subfase(t_rs, proy_op, "rs_sub", donde=f3, titulo="Subfase (opcional)")
            busca = [x for x in D.norm(f4.text_input("Buscar partida", placeholder="Ej. 2.06 o acero", key=f"av_bus_{proy_op}")).split("_") if x]
            nuevos_sc = st.session_state.setdefault(f"av_sc_{proy_op}", [])
            lista_sc = D.subcontratistas(t_rs, proy_op, nuevos_sc)
            with st.expander("➕ Agregar un SC a la lista", expanded=not lista_sc):
                s1, s2 = st.columns([3, 1], vertical_alignment="bottom")
                sc_n = " ".join(s1.text_input("Nombre del subcontratista", placeholder="Ej. ESTRUCTURAS DEL SUR SAC", key=f"av_scn_{proy_op}_{len(nuevos_sc)}").upper().split())
                if s2.button("Agregar", key="btn_sc_n") and sc_n:
                    if D.norm(sc_n) in {D.norm(x) for x in lista_sc}: st.info("Ese SC ya está en la lista.")
                    else: nuevos_sc.append(sc_n); st.rerun()
                st.caption("Agrégalo una sola vez: queda en la lista de la obra cuando guardas un avance con su nombre.")
            con_prog = st.checkbox("Registrar también lo programado del día (alimenta el PPC)", key=f"av_prog_{proy_op}")
            por_ren = {r["Id"]: r for r in df_part.to_dict(orient="records")}
            nom_p = {i: f"{r['Item']} {r['Partida']}" for i, r in por_ren.items()}
            vista = [r for r in por_ren.values() if cap_a in (None, r["Capitulo_Ppto"]) and sub_a["Subfase"] in ("", r["Subfase"]) and all(r["Item"].startswith(x) if re.fullmatch(r"[\d.]+", x) and "." in x else x in D.norm(f"{nom_p[r['Id']]} {r['Etapa']} {r['Capitulo']}") for x in busca)]
            # Lo escrito se guarda en un borrador: cambiar de subfase no lo borra, y al final se registra todo junto.
            borr, firma = st.session_state.setdefault(f"av_borr_{proy_op}", {}), hashlib.md5("|".join([proy_op, str(con_prog)] + lista_sc + [r["Id"] for r in vista]).encode()).hexdigest()
            if st.session_state.get("av_firma") != firma or f"av_ed_{st.session_state.get('n_av', 0)}" not in st.session_state:
                st.session_state.update(av_firma=firma, av_foto={k: dict(v) for k, v in borr.items()}, n_av=st.session_state.get("n_av", 0) + 1)
            foto = st.session_state.av_foto
            if not vista: st.info("Ninguna partida coincide con ese filtro.")
            else:
                subs_a = D.subfases(t_rs, proy_op)
                de = lambda r, c: foto.get(r["Id"], {}).get(c) or None
                con_et = any(r["Etapa"] for r in vista)
                base_a = pd.DataFrame([{"Item": r["Item"], "Partida": r["Partida"], **({"Etapa": r["Etapa"]} if con_et else {}), "Und": r["Unidad"], "Ppto": f"{r['Metrado']:,.2f}", "Acum": f"{r['Acumulado']:,.2f}", "Pct": r["Acum_Pct"], "Saldo": f"{r['Saldo']:,.2f}", "Hoy": de(r, "Hoy"), "Quien": de(r, "Quien"), "SC": de(r, "SC"), **({"Prog": de(r, "Prog"), "Causa": de(r, "Causa")} if con_prog else {}), "Sector": de(r, "Sector"), "Subfase": f"{r['Subfase']} {subs_a.get(r['Subfase'], {}).get('Nombre', '')}".strip()} for r in vista])
                for c in ("Hoy", "Prog"):
                    if c in base_a: base_a[c] = base_a[c].astype(float)
                for c in ("Quien", "SC", "Causa", "Sector"):
                    if c in base_a: base_a[c] = base_a[c].astype("string")
                texto = lambda t_, w=None, **k: st.column_config.TextColumn(t_, width=w, **k)
                numeros = {"Hoy": ("Ejecutado del día", "Solo lo hecho en esa fecha, no el acumulado. En la unidad de la partida.", True, 135), **({"Prog": ("Programado", "Lo que se había programado para ese día.", True, 95)} if con_prog else {})}
                ed_a = rejilla(base_a, numeros, key=f"av_ed_{st.session_state.n_av}", use_container_width=True, hide_index=True, placeholder="", disabled=["Item", "Partida", "Etapa", "Und", "Ppto", "Acum", "Pct", "Saldo", "Subfase"],
                               column_config={"Item": texto("Ítem", 58, pinned=True), "Partida": texto("Partida", 195 if con_et else 225, pinned=True), "Etapa": texto("Etapa", 118, pinned=True, help="Esta partida se ejecuta por partes: registra cada una en su fila. Vacío: la partida va completa."), "Und": texto("Und", 42), "Ppto": texto("Presupuesto", 82, help="Metrado de la partida en el presupuesto."), "Acum": texto("Ejecutado", 78, help="Lo ya registrado a la fecha, aprobado o por validar."), "Pct": st.column_config.ProgressColumn("Avance", format="%.0f %%", min_value=0, max_value=100, width=95, color=C_PLANO, help="Ejecutado ÷ presupuesto, contando lo que está por validar."), "Saldo": texto("Saldo", 72, help="Lo que falta para llegar al metrado del presupuesto."), "Subfase": texto("Subfase", 200, help="La que tiene la partida en el plan de fases. Es solo referencia."), "Quien": st.column_config.SelectboxColumn("In house o SC", options=list(EJECUTA), width=130, help="Lo que marques in house da las HH ganadas del ISP. Si una parte la hizo casa y otra un SC, guarda una y luego registra la otra."),
                                              "SC": st.column_config.SelectboxColumn("Nombre del SC", options=lista_sc, width=175, help="Solo si lo hizo un SC. Con este nombre sale en su resumen para valorizar. Si no está en la lista, agrégalo arriba."),
                                              "Causa": st.column_config.SelectboxColumn("Causa", options=CAUSAS, help="Solo si se hizo menos de lo programado."), "Sector": texto("Elemento o sector", 170, help="Opcional. Ej. COLUMNAS C-01 A C-04 - PISO 3")})
                D.leer_marcas(borr, [r["Id"] for r in vista], ed_a.to_dict(orient="records"))
            st.caption("Escribe solo lo ejecutado ese día y elige si fue in house o SC; si fue SC, pon también su nombre. Puedes cambiar de capítulo sin perder lo escrito.")
            a_com = st.text_input("Comentario", placeholder="Ocurrencias del día (opcional)", key=f"av_com_{n_reg}")
            regs_a, err_a, avi_a = D.armar_avance(a_fecha, proy_op, borr, df_part, str(nombre_actual), a_com.strip())
            if borr:
                st.markdown(f"**Por guardar: {cuantos(len(borr), 'actividad', 'es')}**")
                ren = lambda r: por_ren[f"{r['Codigo_Partida']}|{D.norm(r['Etapa'])}" if r["Etapa"] else r["Codigo_Partida"]]
                if regs_a: st.dataframe(pd.DataFrame([{"Partida": f"{r['Codigo_Partida']} {r['Partida']}{' · ' + r['Etapa'] if r['Etapa'] else ''}", "Del día": f"{r['Metrado_Real']:,.2f} {r['Unidad']}", "Avance": f"{ren(r)['Acum_Pct']:.1f} % → {(ren(r)['Acumulado'] + r['Metrado_Real']) / (ren(r)['Metrado'] or 1) * 100:.1f} %", "Quién": r["Subcontratista"] or EJECUTA.get(r["Ejecuta"], ""), "Elemento o sector": r["Piso_Sector"]} for r in regs_a]), use_container_width=True, hide_index=True)
                for x in err_a + avi_a: st.warning(x, icon="⚠️")
                hoy_c = {i: m["Hoy"] for i, m in borr.items() if m["Hoy"] > 0 and "|" not in i}
                for c in D.contraste_concreto(t_rs, proy_op, a_fecha, hoy_c):
                    if c["Item"] in hoy_c and c["Contraste"] in CONTRASTE_AVISO: st.warning(f"{c['Item']} {c['Partida']}, {a_fecha:%d/%m}: {CONTRASTE_AVISO[c['Contraste']].format(**c)} Puedes guardar igual.")
            b_g, b_l = st.columns([1, 3])
            if b_g.button("Guardar avance", type="primary", key="btn_av", disabled=not borr or bool(err_a)):
                st.cache_data.clear(); t_rs = leer_tablas(libro, tuple(D.HOJAS_TABLERO))  # lo último de la hoja, por si otra persona registró mientras tanto
                regs_a, err_a, _ = D.armar_avance(a_fecha, proy_op, borr, D.renglones_avance(t_rs, proy_op), str(nombre_actual), a_com.strip())
                if err_a:
                    for x in err_a: st.error(x)
                else:
                    agregar_registros(libro, "RS_Campo", [registro_nuevo(r, usuario_reg) for r in regs_a])
                    for k in (f"av_borr_{proy_op}", "av_firma"): st.session_state.pop(k, None)
                    terminar(f"✅ Avance del {a_fecha:%d/%m/%Y} guardado: {cuantos(len(regs_a), 'actividad', 'es')}. Queda pendiente de validación.")
            if borr and b_l.button("Quitar todo lo escrito", key="btn_av_x"):
                for k in (f"av_borr_{proy_op}", "av_firma"): st.session_state.pop(k, None)
                st.rerun()
        st.markdown("#### Registros recientes")
        df_rs_f = D.del_proyecto(t_rs["RS_Campo"], proy_op)
        if df_rs_f.empty: st.info("Sin registros previos en esta obra.")
        else:
            filtro_estado = st.selectbox("Filtrar por estado", ["Todos", "Pendiente", "Aprobado", "Observado", "Rechazado"], key="filtro_estado_rs")
            if filtro_estado != "Todos": df_rs_f = df_rs_f[D.estado_validacion(df_rs_f) == filtro_estado]
            st.dataframe(tabla_visible(D.con_subfase(df_rs_f.tail(30)[::-1], t_rs, proy_op), ["Fecha", "Codigo_Partida", "Partida", "Etapa", "Metrado_Real", "Unidad", "Ejecuta", "Subcontratista", "Estado_Validacion", "Piso_Sector", "Subfase", "Metrado_Plan", "Cumplio", "Causa", "Comentario", "Comentario_Validacion", "Registrado_Por"]).rename(columns=NOMBRES_RS), use_container_width=True, hide_index=True)

    # ---------------- AVANCE, VALOR GANADO Y SPI ----------------
    elif pagina == "prod_avance":
        st.markdown("### 📈 Avance, valor ganado y SPI")
        proy_av = proyecto_global if proyecto_global not in ["📦 Todas las Obras", "📊 Portafolio Global (Todos)"] else st.selectbox("Proyecto", lista_todos_proyectos if lista_todos_proyectos else ["Obra General"], index=idx_obra, key="av_proy_sel")
        t_av = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        df_ap = D.avance_partidas(t_av, proy_av)
        if not df_ap.empty: df_ap = df_ap.assign(Partida=df_ap["Nombre"])
        if df_ap.empty: st.info("Esta obra todavía no tiene su presupuesto cargado. Sin partidas ni P.U. no hay valor ganado.")
        else:
            tab_av, tab_sc, tab_et = st.tabs(["📈 Avance y SPI", "🤝 Avance por SC", "⚖️ Etapas y pesos"])
            et_av = D.etapas_partida(t_av, proy_av)
            with tab_av:
                sub_v = elegir_subfase(t_av, proy_av, "av_sub", titulo="Subfase (vacío: toda la obra)")["Subfase"]
                if sub_v: df_ap = df_ap[df_ap["Subfase"] == sub_v]
                items_v = set(df_ap["Item"])
                vg, vp, bac = (float(df_ap[c].sum()) for c in ("Valor_Ganado", "Valor_Plan", "Total_Meta"))
                df_vg = D.valor_ganado(t_av, proy_av, items=items_v)
                spi_v = vg / vp if vp > 0 and vp / bac > 0.0005 else None
                datos_v = [("Avance real", f"{vg / bac * 100:.1f} %" if bac else "—"), ("Avance planificado", f"{vp / bac * 100:.1f} %" if bac else "—"), ("SPI", "—" if spi_v is None else f"{spi_v:.2f}")]
                if ve_montos: datos_v += [("Valor ganado", f"S/ {vg:,.0f}"), ("Valor planificado", f"S/ {vp:,.0f}")]
                for c_m, (et, v) in zip(st.columns(len(datos_v)), datos_v): c_m.metric(et, v)
                st.caption(("Valor ganado = metrado aprobado × P.U. meta de cada partida" + (" × peso de la etapa. " if et_av else ". ") if ve_montos else "Cada partida pesa según su valor en el presupuesto. ") + "El planificado sale de la línea base a la fecha. SPI = ganado ÷ planificado: menos de 1 es atraso.")
                if spi_v is None and (ini_lb := [f for f in df_ap["Inicio_LB"] if f]): st.info(f"La línea base empieza el {min(ini_lb):%d/%m/%Y}: el SPI sale cuando haya plan a la fecha.")
                n_pv = int((df_ap["Por_Validar"] > 0).sum())
                if n_pv: st.warning(f"⏳ {cuantos(n_pv, 'partida')} con avance por validar. No suma hasta que se apruebe.")
                if not df_vg.empty:
                    st.markdown("#### Curva de avance")
                    g1, g2 = st.columns(2)
                    hasta = g1.radio("Mostrar", ["Hasta hoy", "Toda la obra"], horizontal=True, key="av_hasta")
                    en_soles = ve_montos and g2.radio("En", ["% de avance", "Soles"], horizontal=True, key="av_unid") == "Soles"
                    grafico_avance(df_vg if hasta == "Toda la obra" else df_vg[df_vg["Fecha"] <= D.hoy()], en_soles)
                    df_spi = df_vg[df_vg["SPI"].notna()]
                    if not df_spi.empty:
                        st.markdown("#### SPI por semana")
                        grafico_spi(df_spi)
                    with st.expander("Ver los datos de las gráficas"): st.dataframe(sin_meta(df_vg).rename(columns=NOMBRES_AVANCE), use_container_width=True, hide_index=True, placeholder="")
                marca = {"En plan": "✅ ", "Atraso leve": "🟡 ", "Atrasada": "🔴 "}
                cfg_v = {"Avance (%)": st.column_config.NumberColumn(format="%.1f"), "Plan (%)": st.column_config.NumberColumn(format="%.1f"), "SPI": st.column_config.NumberColumn(format="%.2f"), **{c: st.column_config.NumberColumn(format="localized") for c in ("Presupuesto (S/)", "Planificado (S/)", "Ganado (S/)", "P.U. (S/)", "Metrado", "Ejecutado", "Por validar")}}
                if not sub_v:
                    st.markdown("#### Resumen")
                    por_g = {"Capítulo del presupuesto": "Capitulo_Ppto", "Subfase": "Subfase"}[st.radio("Agrupar por", ["Capítulo del presupuesto", "Subfase"], horizontal=True, key="av_por")]
                    nom_av, df_sv = D.subfases(t_av, proy_av), D.avance_fases(t_av, proy_av, por=por_g)
                    df_sv["Grupo"] = [f"{s} {nom_av.get(s, {}).get('Nombre', '')}".strip() if por_g == "Subfase" else s for s in df_sv[por_g]]
                    df_sv = df_sv.iloc[sorted(range(len(df_sv)), key=lambda k: D.orden_item(df_sv["Grupo"].iloc[k].split(" ")[0]))]
                    df_sv["Estado"] = [marca.get(e, "") + e for e in df_sv["Estado"]]
                    st.dataframe(sin_meta(df_sv[["Grupo", "Avance_Real", "Avance_Plan", "SPI", "Estado", "Meta", "Valor_Plan", "Valor_Ganado"]].round({"Meta": 0, "Valor_Plan": 0, "Valor_Ganado": 0})).rename(columns={**NOMBRES_AVANCE, "Grupo": "Capítulo" if por_g == "Capitulo_Ppto" else "Subfase"}), use_container_width=True, hide_index=True, placeholder="", column_config=cfg_v)
                st.markdown("#### Por partida")
                if st.checkbox("Solo partidas con avance o que ya debieron empezar", value=True, key="av_solo_mov"): df_ap = df_ap[(df_ap["Aprobado"] > 0) | (df_ap["Por_Validar"] > 0) | (df_ap["Avance_Plan"] > 0)]
                if et_av:
                    por_et = {}
                    for x in D.renglones_avance(t_av, proy_av).to_dict(orient="records"):
                        if x["Etapa"]: por_et.setdefault(x["Item"], []).append(f"{x['Etapa']} {x['Aprobado'] / x['Metrado'] * 100 if x['Metrado'] else 0:.0f} %")
                    df_ap = df_ap.assign(Etapas=[" · ".join(por_et.get(i, [])) for i in df_ap["Item"]])
                    st.caption("En las partidas con etapas, lo ejecutado es el equivalente: el metrado de cada etapa por su peso. La columna «Avance de cada etapa» muestra cuánto va de cada una.")
                df_ap = df_ap.assign(Estado=[marca.get(D.estado_spi(x), "") + D.estado_spi(x) for x in df_ap["SPI"]])
                st.dataframe(sin_meta(df_ap[["Item", "Partida", "Unidad", "Metrado", "Aprobado", "Por_Validar", "Avance_Real", "Avance_Plan", "SPI", "Estado", *(["Etapas"] if et_av else []), "PU_Meta", "Valor_Ganado", "Subfase"]].round({"Valor_Ganado": 0})).rename(columns=NOMBRES_AVANCE), use_container_width=True, hide_index=True, placeholder="", column_config={**cfg_v, "Item": st.column_config.TextColumn("Ítem", width=62, pinned=True), "Partida": st.column_config.TextColumn(width=230, pinned=True), "Etapas": st.column_config.TextColumn("Avance de cada etapa", width=330)})
                contra = [c for c in D.contraste_concreto(t_av, proy_av) if c["Item"] in items_v]
                if contra:
                    st.markdown("#### Concreto: avance contra volumen teórico de los vaciados")
                    st.dataframe(pd.DataFrame([{"Partida": f"{c['Item']} {c['Partida']}", "Avance (m³)": c["Registrado"], "Teórico (m³)": c["Teorico"], "Diferencia (m³)": c["Diferencia"], "Contraste": ("✅ " if c["Contraste"] == "Coincide" else "⚠️ ") + c["Contraste"]} for c in sorted(contra, key=lambda c: c["Contraste"] == "Coincide")]), use_container_width=True, hide_index=True,
                                 column_config={k: st.column_config.NumberColumn(k, format="%.2f") for k in ("Avance (m³)", "Teórico (m³)", "Diferencia (m³)")})
                    st.caption("Solo contrasta: el vaciado no suma avance. Cuenta lo aprobado y lo que está por validar, sin el avance acumulado que se cargó al inicio.")
            with tab_sc:
                v1, v2, v3 = st.columns([2, 1, 1])
                f_corte = v2.date_input("Fecha de corte", value=D.hoy(), max_value=D.hoy(), key="sc_corte")
                f_ant = v3.date_input("Corte anterior (opcional)", value=None, max_value=f_corte, key="sc_ant", help="La fecha hasta donde ya valorizaste. Vacío: todo lo ejecutado está por valorizar.")
                df_sc, df_det = D.resumen_sc(t_av, proy_av, f_corte, f_ant)
                if df_sc.empty: st.info("Todavía no hay avance marcado como SC a esa fecha. Sale aquí cuando en el reporte diario se elige SC y su nombre.")
                else:
                    sc_v = v1.selectbox("Subcontratista", ["Todos"] + list(dict.fromkeys(df_sc["SC"])), key="sc_sel")
                    if sc_v != "Todos": df_sc, df_det = df_sc[df_sc["SC"] == sc_v], (df_det[df_det["SC"] == sc_v] if len(df_det) else df_det)
                    if D.SIN_SC in set(df_sc["SC"]): st.warning("Hay avance de SC sin nombre. Para que entre en la valorización de alguien, observa ese registro y que su autor ponga el nombre.")
                    if (df_sc["Por_Validar"] > 0).any(): st.warning(f"⏳ {cuantos(df_sc.loc[df_sc['Por_Validar'] > 0, 'Item'].nunique(), 'partida')} con metrado por validar. No entra en «A valorizar» hasta que se apruebe.")
                    if len(pasan := df_sc[df_sc["Saldo"] < -0.001]): st.warning("El metrado ya pasó el del presupuesto en: " + "; ".join(dict.fromkeys(f"{i} {p}" for i, p in zip(pasan["Item"], pasan["Partida"]))) + ". Revísalo antes de valorizar.")
                    nom_sc = {"SC": "Subcontratista", "Item": "Ítem", "Peso_Pct": "Peso (%)", "Unidad": "Und", "Metrado": "Presupuesto", "Anterior": "Hasta corte anterior", "Periodo": "A valorizar", "Por_Validar": "Por validar", "PU_Meta": "P.U. meta (S/)", "Periodo_Meta": "A valorizar a P.U. meta (S/)"}
                    con_et = (df_sc["Etapa"] != "").any()
                    if not con_et: df_sc, df_det = df_sc.drop(columns=["Etapa", "Peso_Pct"]), df_det.drop(columns=["Etapa"], errors="ignore")
                    quita = [c for c, x in (("SC", sc_v != "Todos"), ("Anterior", not f_ant), ("Acumulado", not f_ant)) if x]
                    m2 = {c: st.column_config.NumberColumn(format="localized") for c in ("Presupuesto", "Hasta corte anterior", "A valorizar", "Acumulado", "Por validar", "Saldo", "P.U. meta (S/)", "A valorizar a P.U. meta (S/)")}
                    df_pub = df_sc.drop(columns=["PU_Meta", "Periodo_Meta"])  # lo que se descarga puede ir al SC: nunca lleva precios meta
                    st.dataframe((df_sc if ve_montos else df_pub).drop(columns=quita).rename(columns=nom_sc), use_container_width=True, hide_index=True, column_config={**m2, "Partida": st.column_config.TextColumn(width=230), "Etapa": st.column_config.TextColumn(width=145)})
                    st.caption("A valorizar = metrado aprobado del SC " + (f"del {f_ant + timedelta(days=1):%d/%m/%Y} al {f_corte:%d/%m/%Y}" if f_ant else f"hasta el {f_corte:%d/%m/%Y}") + ". El saldo es el de la partida y descuenta lo que hicieron todos." + (" En las partidas con etapas, cada etapa se valoriza con su peso." if con_et else "") + (" El monto a P.U. meta es solo referencia: la valorización va con el P.U. del contrato." if ve_montos else ""))
                    det_pub = df_det.rename(columns={"SC": "Subcontratista", "Item": "Ítem", "Unidad": "Und", "Elemento": "Elemento o sector"}) if len(df_det) else pd.DataFrame()
                    with st.expander("Ver el sustento, día por día"):
                        if len(det_pub): st.dataframe(det_pub, use_container_width=True, hide_index=True, column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY"), "Metrado": st.column_config.NumberColumn(format="localized")})
                        else: st.caption("Sin avance después del corte anterior.")
                    buf_sc = io.BytesIO()
                    with pd.ExcelWriter(buf_sc, engine="openpyxl") as writer:
                        df_pub.rename(columns=nom_sc).to_excel(writer, index=False, sheet_name="Resumen")
                        if len(det_pub): det_pub.to_excel(writer, index=False, sheet_name="Sustento")
                        for h_x in writer.sheets.values():
                            for col_x in h_x.columns: h_x.column_dimensions[col_x[0].column_letter].width = min(48, max(len(str(c.value if c.value is not None else "")) for c in col_x) + 3)
                    st.download_button("⬇️ Descargar resumen (Excel, sin precios)", data=buf_sc.getvalue(), file_name=f"avance_SC_{'todos' if sc_v == 'Todos' else D.norm(sc_v)}_{D.norm(proy_av)}_{f_corte}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="dl_sc")

            with tab_et:
                puede_e = es_pmo or rol_norm == "oficina_tecnica"
                st.markdown("Hay partidas que se ejecutan por partes: la canalización, en casco, acabado húmedo y acabado seco; la pintura, en varias manos. Aquí se dice **cuánto pesa cada etapa** dentro del P.U. El valor ganado es metrado × P.U. × peso, y el mismo peso va a las HH del ISP y a la valorización del SC.")
                todas_e = D.avance_partidas(t_av, proy_av).to_dict(orient="records")
                nom_e, cap_e = {r["Item"]: f"{r['Item']} {r['Nombre']} ({r['Unidad']})" for r in todas_e}, {r["Item"]: r["Capitulo_Ppto"] for r in todas_e}
                if puede_e:
                    pl_e = st.selectbox("Partir de", list(D.PLANTILLAS_ETAPAS), key="et_pl")
                    ed_e = rejilla(pd.DataFrame(D.PLANTILLAS_ETAPAS[pl_e], columns=["Etapa", "Peso"]).astype({"Etapa": "string", "Peso": float}), {"Peso": ("Peso (%)", "Cuánto vale esta etapa dentro del P.U.", False)}, key=f"et_ed_{pl_e}_{n_reg}", num_rows="dynamic", hide_index=True, use_container_width=True, placeholder="", column_config={"Etapa": "Etapa, en el orden en que se ejecuta"})
                    lista_e, err_e = D.revisar_etapas(ed_e.to_dict(orient="records"))
                    if err_e: st.warning(" ".join(err_e), icon="⚠️")
                    else: st.caption("Suma: 100 %. Los pesos de las plantillas son supuestos para arrancar; cámbialos por los de tu análisis de precios.")
                    e1, e2 = st.columns(2)
                    caps_e = e1.multiselect("Aplicar a capítulos completos", list(dict.fromkeys(cap_e.values())), placeholder="Elige o escribe para buscar", key=f"et_cap_{n_reg}")
                    sue_e = e2.multiselect("O a partidas sueltas", list(nom_e), format_func=nom_e.get, placeholder="Elige o escribe para buscar", key=f"et_par_{n_reg}")
                    items_e = [i for i in nom_e if i in sue_e or cap_e[i] in caps_e]
                    if items_e: st.caption(f"Se aplicará a {cuantos(len(items_e), 'partida')}: " + ", ".join(items_e[:12]) + ("…" if len(items_e) > 12 else "."))
                    g_e, q_e = st.columns([1, 2])
                    poner, quitar = g_e.button("Guardar etapas", type="primary", key="btn_et", disabled=not items_e or bool(err_e)), q_e.button("Quitar etapas de esas partidas", key="btn_et_x", disabled=not any(i in et_av for i in items_e))
                    if poner or quitar:
                        st.cache_data.clear()
                        filas_e, mal_e, avi_e = D.aplicar_etapas(leer_tablas(libro, tuple(D.HOJAS_TABLERO)), proy_av, items_e, lista_e if poner else [])
                        if mal_e:
                            for x in mal_e[:6]: st.error(x)
                        else:
                            guardar_tabla_obra(libro, "Etapas_Partida", proy_av, filas_e, usuario_reg)
                            terminar(f"✅ Etapas {'guardadas en' if poner else 'quitadas de'} {cuantos(len(items_e), 'partida')}. " + " ".join(avi_e))
                else: st.caption("Las etapas y sus pesos los define Oficina Técnica o la PMO.")
                st.markdown(f"#### Partidas con etapas ({len(et_av)})")
                if et_av: st.dataframe(pd.DataFrame([{"Partida": nom_e.get(i, i), "Etapas y pesos": D.texto_etapas(d)} for i, d in sorted(et_av.items(), key=lambda x: D.orden_item(x[0]))]), use_container_width=True, hide_index=True)
                else: st.info("Todavía ninguna. Mientras tanto, cada partida gana el 100 % de su P.U. con el metrado que se registra.")

    # ---------------- RESTRICCIONES ----------------
    elif pagina == "prod_restricciones":
        st.markdown("### ⚠️ Restricciones")
        proy_op = resolver_proyecto()
        t_rest = leer_tablas(libro, HOJAS_RESTRICCION)
        df_r, subs_r = D.restricciones(t_rest, proy_op), D.subfases(t_rest, proy_op)
        et_sub, et_par = {k: f"{k} · {v['Nombre']}" for k, v in subs_r.items()}, {i: f"{i} {n}" for i, n in D.nombres_partidas(t_rest, proy_op).items()}
        dice = lambda r: f"{ICONO_REST.get(r['Situacion'], '🟢')} " + (f"Vencida {-r['Dias']:.0f} d" if r["Situacion"] == "Vencida" else ("Vence hoy" if r["Dias"] == 0 else f"Vence en {r['Dias']:.0f} d") if r["Situacion"] == "Vence en 7 días" else r["Situacion"])
        tab_reu, tab_seg = st.tabs(["📋 Reunión de la semana", "📊 Seguimiento"])
        with tab_reu:
            c1, c2 = st.columns([1, 3], vertical_alignment="bottom")
            f_reu = c1.date_input("Fecha de la reunión", value=D.hoy(), max_value=D.hoy(), key=f"re_f_{proy_op}")
            hecha, lun = D.reunion_semana(t_rest, proy_op, f_reu), f_reu - timedelta(days=f_reu.weekday())
            c2.markdown(f"Semana del {lun:%d/%m} al {lun + timedelta(days=6):%d/%m}: " + (f"✅ ya revisada el {hecha['Fecha']:%d/%m}. Puedes volver a guardar si algo cambió." if hecha else "⏳ falta la revisión."))
            # La tabla se arma una vez y conserva lo escrito hasta guardar: lo nuevo no se pierde al agregar un responsable ni al actualizar los datos.
            firma, ult = f"{proy_op}|{n_reg}|{puede_validar}", st.session_state.get("re_ult", {})
            escritas = ult.get("filas", []) if ult.get("obra") == proy_op else []
            if st.session_state.get("re_firma") != firma:
                ya = [{**r, "Situacion": dice(r), "Subfase": et_sub.get(r["Subfase"], r["Subfase"]) or None, "Partida": et_par.get(r["Item"], r["Item"]) or None, "_Estado": r["Estado"]} for r in df_r.to_dict(orient="records") if r["Estado"] in D.ABIERTAS] if puede_validar and not df_r.empty else []
                st.session_state.update(re_firma=firma, re_base=ya + [r for r in escritas if r.get("_Fila") is None], n_re=st.session_state.get("n_re", 0) + 1)
            nuevos_r = st.session_state.setdefault(f"re_resp_{proy_op}", [])
            lista_r = D.responsables(t_rest, proy_op, nuevos_r)
            with st.expander("➕ Agregar un responsable a la lista"):
                s1, s2 = st.columns([3, 1], vertical_alignment="bottom")
                resp_n = " ".join(s1.text_input("Nombre o empresa", placeholder="Ej. PROYECTISTA DE ESTRUCTURAS", key=f"re_rn_{proy_op}_{len(nuevos_r)}").split())
                if s2.button("Agregar", key="btn_re_rn") and resp_n:
                    if D.norm(resp_n) in {D.norm(x) for x in lista_r}: st.info("Ya está en la lista.")
                    else: nuevos_r.append(resp_n); st.session_state.update(re_base=escritas, n_re=st.session_state.n_re + 1); st.rerun()
            cols_r = ["_Fila", "_Estado", "Situacion", "Restriccion", "Estado", "Subfase", "Responsable", "Requerida", "Tipo", "Partida", "Levantada_El", "Sustento"]
            base_r = pd.DataFrame(st.session_state.re_base + [{"Estado": "Abierta"}] * max(1, 4 - len(st.session_state.re_base)), columns=cols_r)
            for c in cols_r: base_r[c] = base_r[c].astype("float64") if c == "_Fila" else (pd.to_datetime(base_r[c]) if c in ("Requerida", "Levantada_El") else base_r[c].astype("string"))
            lista = lambda t_, op, w, **k: st.column_config.SelectboxColumn(t_, options=op, width=w, **k)
            hay = lambda c, op: op + [x for x in dict.fromkeys(base_r[c].dropna()) if x not in op]
            ed_r = st.data_editor(base_r, key=f"re_ed_{st.session_state.n_re}", num_rows="dynamic", hide_index=True, use_container_width=True, disabled=["Situacion"], column_config={
                "_Fila": None, "_Estado": None, "Situacion": st.column_config.TextColumn("Situación", width=112, pinned=True, help="La pone la app según la fecha en que debe estar libre."),
                "Restriccion": st.column_config.TextColumn("Restricción", width=325, pinned=True, help=f"Qué falta, en qué elemento y dónde. Ej. {D.EJEMPLO_RESTRICCION}"),
                "Estado": lista("Estado", hay("Estado", ["Abierta", "Levantada", "Anulada"]), 100, default="Abierta", help="Pon Levantada en las que ya se resolvieron; Anulada, si no correspondía."),
                "Subfase": lista("Subfase", hay("Subfase", list(et_sub.values())), 165, help="A qué subfase frena. Si eliges la partida, la app pone la suya.") if subs_r else None,
                "Responsable": lista("Responsable", hay("Responsable", lista_r), 145, help="Quién la levanta. Si no está en la lista, agrégalo arriba."),
                "Requerida": st.column_config.DateColumn("Debe estar libre el", width=125, format="DD/MM/YYYY"), "Tipo": lista("Tipo", hay("Tipo", D.TIPOS_RESTRICCION), 125),
                "Partida": lista("Partida (opcional)", hay("Partida", list(et_par.values())), 190) if et_par else None, "Levantada_El": st.column_config.DateColumn("Levantada el", width=110, format="DD/MM/YYYY", help="Vacío: se toma la fecha de la reunión."),
                "Sustento": st.column_config.TextColumn("Cómo se levantó", width=190, help="Opcional. Ej. plano aprobado, carta 045")})
            filas_r = ed_r.astype(object).where(ed_r.notna(), None).to_dict(orient="records")
            st.session_state["re_ult"] = {"obra": proy_op, "filas": [r for r in filas_r if r["_Fila"] is not None or any(r[c] is not None for c in cols_r[2:] if c != "Estado")]}
            cod_s, cod_p = {v: k for k, v in et_sub.items()}, {v: k for k, v in et_par.items()}
            en_cod = [{**r, "Subfase": cod_s.get(r["Subfase"], r["Subfase"]), "Item": cod_p.get(r["Partida"], r["Partida"])} for r in filas_r]
            st.caption(f"Escribe la restricción así: {D.EJEMPLO_RESTRICCION}. Las que ya estaban salen arriba: cambia su estado, su fecha o su responsable en la misma fila." if puede_validar else f"Escribe la restricción así: {D.EJEMPLO_RESTRICCION}. Las que están a tu cargo se marcan como levantadas en «Mis tareas».")
            nue, cam, err_r, avi_r = D.armar_reunion(t_rest, proy_op, f_reu, en_cod, usuario_reg)
            lev_n = sum(x.get("Estado") == "Levantada" for x in nue + [c for _, c in cam])
            resumen = " · ".join([cuantos(len(nue), "nueva"), cuantos(lev_n, "levantada")] + ([f"{len(cam) - sum(c.get('Estado') == 'Levantada' for _, c in cam)} con otros cambios"] if any(c.get("Estado") != "Levantada" for _, c in cam) else []))
            if nue or cam: st.markdown(f"**Por guardar:** {resumen}")
            quitadas = {r["_Fila"] for r in st.session_state.re_base if r.get("_Fila") is not None} - {r["_Fila"] for r in filas_r}
            for x in err_r + avi_r + (["Quitaste de la tabla restricciones que ya estaban guardadas: seguirán abiertas. Para sacarlas, ponles el estado Anulada."] if quitadas else []): st.warning(x, icon="⚠️")
            if st.button("Guardar reunión" if puede_validar else "Guardar restricciones", type="primary", key="btn_reunion", disabled=bool(err_r) or (not puede_validar and not nue)):
                st.cache_data.clear(); t_rest = leer_tablas(libro, HOJAS_RESTRICCION)  # lo último de la hoja, por si alguien avisó mientras tanto que levantó la suya
                nue, cam, err_r, _ = D.armar_reunion(t_rest, proy_op, f_reu, en_cod, usuario_reg)
                try:
                    if err_r: raise ValueError(" ".join(err_r))
                    if cam: cambiar_registros(libro, "Restricciones_Produccion", cam)
                except ValueError as e: st.error(str(e))
                else:
                    if nue: agregar_registros(libro, "Restricciones_Produccion", [{**r, "Id_Registro": uuid.uuid4().hex[:10]} for r in nue])
                    if puede_validar: agregar_registro(libro, "Cumplimiento_Reportes", {"Fecha": str(f_reu), "Email": usuario_reg, "Codigo": "RES", "Proyecto": proy_op, "Motivo": f"{D.REUNION}: {resumen}", "Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M")})
                    st.session_state.pop("re_ult", None)
                    terminar(f"✅ Reunión del {f_reu:%d/%m/%Y} guardada: {resumen}." if puede_validar else f"✅ Guardado: {cuantos(len(nue), 'restricción nueva') if len(nue) == 1 else f'{len(nue)} restricciones nuevas'}.")
            if puede_validar and not nue and not cam and not err_r and not hecha: st.caption("Si esta semana no hubo cambios, guarda igual: la semana queda como revisada.")
        with tab_seg:
            if df_r.empty: st.info("Todavía no hay restricciones registradas en esta obra.")
            else:
                k_r = D.kpi_restricciones(df_r)
                for c, (tit, val, ayuda) in zip(st.columns(5), [("Abiertas", k_r["Abiertas"], "Incluye las que esperan confirmación."), ("Vencidas", k_r["Vencidas"], "Ya debían estar libres."), ("Vencen en 7 días", k_r["Por_Vencer"], None), ("Por confirmar", k_r["Por_Confirmar"], "Su responsable avisó que ya la levantó. Se confirma en la reunión."), ("Levantadas a tiempo", "—" if k_r["A_Tiempo_Pct"] is None else f"{k_r['A_Tiempo_Pct']:.0f} %", "De las que ya debían estar libres o ya se levantaron, cuántas se levantaron hasta su fecha.")]): c.metric(tit, val, help=ayuda)
                sem_r = D.restricciones_semanas(df_r)
                if not sem_r.empty:
                    st.markdown("#### Registradas y levantadas"); grafico_restricciones(sem_r)
                    st.caption("La distancia entre las dos líneas son las restricciones que siguen abiertas.")
                    with st.expander("Ver los datos por semana"): st.dataframe(sem_r.rename(columns={"Semana_al": "Semana al"}), use_container_width=True, hide_index=True, column_config={"Semana al": st.column_config.DateColumn(format="DD/MM/YYYY")})
                ab_r = df_r[df_r["Estado"].isin(D.ABIERTAS)]
                if not ab_r.empty:
                    for c, tit, campo in zip(st.columns(2), ("Abiertas por tipo", "Abiertas por responsable"), ("Tipo", "Responsable")):
                        with c: render_barras_svg(tit, list(ab_r[campo].replace("", "Sin dato").value_counts().head(8).to_dict().items()), dec=0)
                st.markdown("#### Lista de restricciones")
                ver_r = st.radio("Mostrar", ["Abiertas", "Levantadas", "Todas"], horizontal=True, key="re_ver")
                v_r = df_r if ver_r == "Todas" else (ab_r if ver_r == "Abiertas" else df_r[df_r["Estado"] == "Levantada"])
                if v_r.empty: st.info("No hay restricciones en ese grupo.")
                else:
                    v_r = v_r.assign(Situacion=[dice(r) for r in v_r.to_dict(orient="records")])[["Situacion", "Restriccion", "Actividad", "Responsable", "Requerida", "Tipo", "Registrada", "Levantada_El", "Sustento", "Reprogramada"]]
                    fecha_r = lambda t_: st.column_config.DateColumn(t_, format="DD/MM/YYYY")
                    st.dataframe(v_r, use_container_width=True, hide_index=True, column_config={"Situacion": "Situación", "Restriccion": st.column_config.TextColumn("Restricción", width="large"), "Actividad": "Partida o subfase", "Requerida": fecha_r("Debe estar libre el"), "Registrada": fecha_r("Registrada"), "Levantada_El": fecha_r("Levantada el"), "Sustento": "Cómo se levantó", "Reprogramada": st.column_config.NumberColumn("Cambios de fecha", help="Cuántas veces se movió la fecha en que debía estar libre.")})
                lev_r = {r["_Fila"]: r for r in df_r[df_r["Estado"] == "Levantada"].to_dict(orient="records")}
                if puede_validar and lev_r:
                    with st.expander("Reabrir una que se marcó como levantada"):
                        s1, s2 = st.columns([4, 1], vertical_alignment="bottom")
                        cual = s1.selectbox("Restricción", list(lev_r), index=None, placeholder="Elige", format_func=lambda n: f"{lev_r[n]['Restriccion']} · levantada el {lev_r[n]['Levantada_El']:%d/%m/%Y}" if lev_r[n]["Levantada_El"] else lev_r[n]["Restriccion"], key=f"re_ab_{n_reg}")
                        if s2.button("Reabrir", key="btn_re_ab", disabled=cual is None):
                            reg_x = {**t_rest["Restricciones_Produccion"].loc[cual].to_dict(), "_Fila": cual}
                            try: cambiar_registros(libro, "Restricciones_Produccion", [(reg_x, {"Estado": "Abierta", "Fecha_Levantamiento": "", "Historial": D.sumar_historial(reg_x, "Reabierta", usuario_reg)})])
                            except ValueError as e: st.error(str(e))
                            else: terminar("✅ Restricción abierta de nuevo.")

    # ---------------- REPORTES DE CAMPO ----------------
    elif pagina == "prod_reportes":
        st.markdown("### 📑 Reportes y Exportación de Campo / Producción")
        proy_op = resolver_proyecto()
        t_rc = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Restricciones_Produccion"]))
        df_rs, df_rest, df_th = t_rc["RS_Campo"], t_rc["Restricciones_Produccion"], t_rc["TH_Tareo"] if ve_montos else t_rc["TH_Tareo"].drop(columns=["Costo_HH"], errors="ignore")
        df_ag_fase, df_ag_part = sin_meta(D.avance_fases(t_rc, proy_op)), sin_meta(D.avance_partidas(t_rc, proy_op))
        tipo_rep = st.selectbox("Selecciona el reporte de campo", ["1. Registro Diario/Semanal (RS)", "2. Consolidado Avance por Fase (aprobados)", "3. Consolidado Avance por Partida (aprobados)", "4. Restricciones de Producción", "5. Tareo (TH)"])
        df_exp = df_rs if tipo_rep.startswith("1") else (df_ag_fase if tipo_rep.startswith("2") else (df_ag_part if tipo_rep.startswith("3") else (df_rest if tipo_rep.startswith("4") else df_th)))
        if not df_exp.empty:
            if "Proyecto" in df_exp.columns: df_exp = df_exp[df_exp["Proyecto"].astype(str).str.strip().str.lower() == str(proy_op).strip().lower()]
            st.dataframe(tabla_visible(df_exp), use_container_width=True, hide_index=True)
            st.download_button("⬇️ Descargar reporte CSV (Excel compatible)", data=df_exp.to_csv(index=False).encode("utf-8-sig"), file_name=f"campo_{tipo_rep[:1]}_{proy_op.replace(' ', '_')}.csv", mime="text/csv", use_container_width=True)
        else: st.info("No hay datos para el reporte seleccionado en este proyecto.")

    # ---------------- TAREO FASEADO (TH) ----------------
    elif pagina == "plan_th":
        st.markdown("### ⏱️ Tareo faseado del personal de casa")
        proy_op = resolver_proyecto()
        t_th = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Personal_Obra", "Asistencia_Obra"]))
        p_obra, df_th, df_per = D.parametros(t_th, proy_op), D.del_proyecto(t_th["TH_Tareo"], proy_op), D.del_proyecto(t_th["Personal_Obra"], proy_op)
        costos_o = D.costos_persona(t_th["Personal_Obra"], proy_op, p_obra)
        if not df_per.empty: df_per = df_per[D.columna(df_per, "Activo", "Sí").map(D.es_si)]
        por_persona = not df_per.empty
        c1, c2 = st.columns([1, 1.6])
        f_dia = c1.date_input("Día", value=D.hoy(), max_value=D.hoy(), key="th_fecha")
        cuad = "Todo el personal"
        if por_persona:
            cuad = c2.selectbox("Cuadrilla", ["Todo el personal"] + sorted({str(x).strip() for x in D.columna(df_per, "Cuadrilla") if str(x).strip()}), key="th_cuad")
            if cuad != "Todo el personal": df_per = df_per[df_per["Cuadrilla"].astype(str).str.strip() == cuad]
        obreros = [{"Codigo": str(r["Codigo"]).strip(), "Trabajador": str(r["Trabajador"])} for r in df_per.to_dict(orient="records")] if por_persona else []
        asis, previas, jor = D.asistencia_del_dia(t_th, proy_op, f_dia), D.horas_del_dia(t_th, proy_op, f_dia), D.jornada(p_obra, f_dia)
        vinieron = [x for x in obreros if asis.get(x["Codigo"], {}).get("Estado") == "Asistió"]
        tab_asi, tab_dia, tab_sem, tab_per = st.tabs(["1️⃣ Asistencia", "2️⃣ Horas por actividad", "🗓️ Semana por subfase", "👷 Semana por obrero"])

        with tab_asi:
            if not por_persona: st.info("Esta obra todavía no tiene su lista de obreros. La cargan Administración, Residencia u Oficina Técnica en Personal y planilla. Mientras tanto puedes registrar el total de horas por actividad en el paso 2.")
            else:
                n_conf = sum(x["Codigo"] in asis for x in obreros)
                nom_a, cod_a = {x["Codigo"]: x["Trabajador"] for x in obreros}, [x["Codigo"] for x in obreros]
                estado_a = lambda k: str(asis.get(k, {}).get("Estado") or ("Asistió" if jor > 0 else "Descanso"))
                if n_conf == len(obreros): st.success(f"Asistencia del {f_dia:%d/%m/%Y} confirmada. Puedes corregirla y volver a guardarla.")
                clave_a = f"{proy_op}_{f_dia}_{cuad}_{n_reg}"
                if jor > 0:
                    ausentes = st.multiselect("¿Quién no vino?", cod_a, default=[k for k in cod_a if estado_a(k) != "Asistió"], format_func=lambda k: nom_a.get(k, k), key=f"asis_no_{clave_a}", placeholder="Vinieron todos. Si alguien faltó, búscalo aquí")
                    cols_m = st.columns(3)
                    motivo = {k: cols_m[n % 3].selectbox(nom_a[k], D.ESTADOS_ASISTENCIA[1:], index=D.ESTADOS_ASISTENCIA[1:].index(estado_a(k)) if estado_a(k) in D.ESTADOS_ASISTENCIA[1:] else 0, key=f"asis_mot_{k}_{clave_a}") for n, k in enumerate(ausentes)}
                else:
                    si_dom = st.multiselect("Es domingo. ¿Quién trabajó?", cod_a, default=[k for k in cod_a if estado_a(k) == "Asistió"], format_func=lambda k: nom_a.get(k, k), key=f"asis_si_{clave_a}", placeholder="Nadie: todos descansan")
                    motivo = {k: estado_a(k) if estado_a(k) != "Asistió" else "Descanso" for k in cod_a if k not in si_dom}
                hoja_a, presentes = st.session_state.get("asis_g"), [k for k in cod_a if k not in motivo]
                if not hoja_a or hoja_a["clave"] != clave_a:
                    hoja_a = st.session_state.asis_g = {"clave": clave_a, "vino": None, "v": st.session_state.get("asis_v", 0), "hh": {k: (D.num(asis[k].get("HH_Dia")) or jor or None) if k in asis else (jor or None) for k in cod_a}, "obs": {k: str(asis.get(k, {}).get("Observacion") or "") for k in cod_a}}
                if hoja_a["vino"] != presentes:
                    hoja_a["base"] = pd.DataFrame([{"Obrero": nom_a[k], "HH_Dia": hoja_a["hh"][k], "Observacion": hoja_a["obs"][k]} for k in presentes], columns=["Obrero", "HH_Dia", "Observacion"]).astype({"HH_Dia": "float64"})
                    hoja_a["vino"] = presentes; hoja_a["v"] += 1; st.session_state.asis_v = hoja_a["v"]
                if presentes:
                    st.markdown(f"**Horas de los que vinieron.** " + (f"Salen con la jornada de {jor:g} h: cambia solo las que fueron distintas." if jor > 0 else "En domingo todas son horas extra."))
                    ed_a = rejilla(hoja_a["base"], {"HH_Dia": ("Horas del día", f"Lo que pase de {jor:g} h cuenta como hora extra." if jor > 0 else "En domingo todo cuenta como hora extra.", False)}, key=f"asis_ed_{hoja_a['v']}", use_container_width=True, hide_index=True, disabled=["Obrero"], height=min(560, 38 + 35 * len(presentes)),
                                   column_config={"Obrero": st.column_config.TextColumn("Obrero", pinned=True), "Observacion": st.column_config.TextColumn("Observación")})
                    for k, r in zip(presentes, ed_a.to_dict(orient="records")): hoja_a["hh"][k], hoja_a["obs"][k] = r["HH_Dia"], "" if r["Observacion"] is None or pd.isna(r["Observacion"]) else str(r["Observacion"])
                filas_a = [{**x, "Estado": motivo.get(x["Codigo"], "Asistió"), "HH_Dia": hoja_a["hh"][x["Codigo"]], "Observacion": hoja_a["obs"][x["Codigo"]]} for x in obreros]
                regs_a, err_a = D.armar_asistencia(f_dia, proy_op, filas_a, previas)
                no_vino = [f"{r['Trabajador']} ({r['Estado'].lower()})" for r in regs_a if r["Estado"] != "Asistió"]
                st.caption(f"**{cuantos(sum(r['Estado'] == 'Asistió' for r in regs_a), 'obrero')} de {len(obreros)}** · {sum(r['HH_Dia'] for r in regs_a):,.1f} HH del día" + (f" · no vinieron: {', '.join(no_vino[:10])}{'…' if len(no_vino) > 10 else ''}" if no_vino else ""))
                for e_ in err_a: st.error(e_)
                if st.button("Confirmar asistencia", type="primary", key="btn_asistencia", disabled=bool(err_a)):
                    nuevos_a, cambios_a = [r for r in regs_a if r["Codigo"] not in asis], []
                    for r in regs_a:
                        v_ = asis.get(r["Codigo"])
                        if v_ and (r["Estado"], r["HH_Dia"], r["Observacion"]) != (v_["Estado"], D.num(v_["HH_Dia"]), str(v_.get("Observacion") or "")): cambios_a.append((v_, {"Estado": r["Estado"], "HH_Dia": r["HH_Dia"], "Observacion": r["Observacion"], "Historial": D.sumar_historial(v_, f"Cambió de {v_['Estado']} {D.num(v_['HH_Dia']):g} h a {r['Estado']} {r['HH_Dia']:g} h", usuario_reg)}))
                    try:
                        if cambios_a: cambiar_registros(libro, "Asistencia_Obra", cambios_a)
                        if nuevos_a: agregar_registros(libro, "Asistencia_Obra", [registro_nuevo(r, usuario_reg) for r in nuevos_a])
                    except ValueError as e: st.error(str(e))
                    else: terminar(f"✅ Asistencia del {f_dia:%d/%m/%Y} confirmada: {cuantos(sum(r['Estado'] == 'Asistió' for r in regs_a), 'obrero')} y {sum(r['HH_Dia'] for r in regs_a):,.1f} HH. Ahora reparte las horas en el paso 2.")

        with tab_dia:
            activ = D.actividades(t_th, proy_op)
            pendientes_r = [x for x in vinieron if D.num(asis[x["Codigo"]]["HH_Dia"]) - previas.get(x["Codigo"], 0.0) > 0.01]
            if por_persona and not any(x["Codigo"] in asis for x in obreros): st.info("Primero confirma la asistencia de este día en el paso 1.")
            elif por_persona and not vinieron: st.info("Nadie asistió este día, según la asistencia confirmada.")
            elif not activ: st.info("Esta obra no tiene presupuesto cargado: falta para saber a qué subfase va cada hora.")
            elif por_persona and not pendientes_r: st.success(f"Las horas del {f_dia:%d/%m/%Y} ya están repartidas por completo.")
            else:
                etq_p = lambda k: "" if k is None else f"{activ[k]['Subfase']} · {activ[k]['Partida']}" + (f" ({k})" if activ[k]["Item"] else "")
                # La lista va por subfase. Arriba salen las del último tareo, que casi siempre continúan.
                recientes = []
                if not df_th.empty:
                    previo = max([f for f in df_th["Fecha"].map(D.a_fecha) if f and f <= f_dia], default=None)
                    recientes = [k for k in dict.fromkeys(str(i).strip() or f"GEN|{str(s).strip()}" for i, s, f in zip(D.columna(df_th, "Codigo_Partida"), D.columna(df_th, "Subfase"), df_th["Fecha"]) if D.a_fecha(f) == previo) if k in activ][:8]
                opciones = recientes + [k for k in sorted(activ, key=lambda k: (activ[k]["Subfase"], not activ[k]["Item"])) if k not in recientes]
                nombre_a = {k: etq_p(k) for k in opciones}
                clave_de = {v: k for k, v in nombre_a.items()}
                tope = {x["Codigo"]: D.num(asis[x["Codigo"]]["HH_Dia"]) for x in vinieron}
                filas_g = [{"_k": x["Codigo"], "Trabajador": x["Trabajador"], "Resto": round(tope[x["Codigo"]] - previas.get(x["Codigo"], 0.0), 2)} for x in pendientes_r] if por_persona else [{"_k": "", "Trabajador": "Total del día", "Resto": None}]
                clave_g = (proy_op, str(f_dia), cuad, por_persona, n_reg)
                hoja_g = st.session_state.get("tareo_g")
                def armar_grilla(datos):
                    # datos = {(obrero, columna): valor}. La grilla se vuelve a dibujar solo al llenarla con un botón; lo que se escribe a mano lo guarda ella misma.
                    base = pd.DataFrame([{"Obrero": x["Trabajador"], **({"Horas del día": f"{x['Resto']:g}"} if por_persona else {}), **{c_ + str(n): datos.get((x["_k"], c_ + str(n))) for n in range(1, 5) for c_ in "SH"}} for x in filas_g])
                    for n in range(1, 5): base[f"S{n}"], base[f"H{n}"] = base[f"S{n}"].astype("string"), pd.to_numeric(base[f"H{n}"], errors="coerce").astype(float)
                    st.session_state.tareo_v = st.session_state.get("tareo_v", 0) + 1
                    st.session_state.tareo_g = {"clave": clave_g, "base": base, "v": st.session_state.tareo_v}
                    return st.session_state.tareo_g
                if not hoja_g or hoja_g["clave"] != clave_g: hoja_g = armar_grilla({})
                st.markdown("En la fila de cada trabajador elige la **subfase de su actividad** y escribe sus horas: hasta 4 actividades por persona, de cualquier subfase del presupuesto.")
                if por_persona and len(filas_g) > 1:
                    q1, q2 = st.columns([2.6, 1.4])
                    st.markdown('<style>[data-testid="stSelectboxVirtualDropdown"] { min-width: min(560px, 92vw) !important; }</style>', unsafe_allow_html=True)
                    comun = q1.selectbox("Si varios hicieron lo mismo (opcional)", list(nombre_a), index=None, format_func=lambda k: nombre_a.get(k, ""), placeholder="Elige una actividad para ponerla en las filas vacías", key=f"th_comun_{proy_op}_{f_dia}_{n_reg}")
                    q2.markdown('<div style="height:28px"></div>', unsafe_allow_html=True)
                    poner_comun = q2.button("Poner en las filas vacías", use_container_width=True, key="btn_comun", disabled=not comun)
                else: comun, poner_comun = None, False
                ed = rejilla(hoja_g["base"], {f"H{n}": (f"HH {n}", f"Horas de la actividad {n}.", False) for n in range(1, 5)}, key=f"tareo_ed_{hoja_g['v']}", placeholder="Elegir", use_container_width=True, hide_index=True, disabled=["Obrero", "Horas del día"], height=min(600, 38 + 35 * len(filas_g)),
                             column_config={"Obrero": st.column_config.TextColumn("Trabajador", pinned=True, width=130), "Horas del día": st.column_config.TextColumn("Horas del día", width=90),
                                            **{f"S{n}": st.column_config.SelectboxColumn(f"Subfase de actividad {n}", options=list(nombre_a.values()), width=250) for n in range(1, 5)}})
                escrito = {(x["_k"], c_ + str(n)): (None if pd.isna(r[c_ + str(n)]) else r[c_ + str(n)]) for x, r in zip(filas_g, ed.to_dict(orient="records")) for n in range(1, 5) for c_ in "SH"}
                puesto = lambda x: sum(D.num(escrito[(x["_k"], f"H{n}")]) for n in range(1, 5))
                if poner_comun:
                    for x in filas_g:
                        if not any(escrito[(x["_k"], c_ + str(n))] for n in range(1, 5) for c_ in "SH"): escrito[(x["_k"], "S1")], escrito[(x["_k"], "H1")] = nombre_a[comun], x["Resto"]
                    armar_grilla(escrito); st.rerun()
                if por_persona and st.button("Completar las horas que faltan", key="btn_llenar", help="A cada trabajador le pone las horas que le faltan en su última actividad elegida sin horas."):
                    for x in filas_g:
                        libre, falta = [n for n in range(1, 5) if escrito[(x["_k"], f"S{n}")] and not D.num(escrito[(x["_k"], f"H{n}")])], round(x["Resto"] - puesto(x), 2)
                        if libre and falta > 0: escrito[(x["_k"], f"H{libre[-1]}")] = falta
                    armar_grilla(escrito); st.rerun()
                f_com = st.text_input("Observación", key=f"th_obs_{n_reg}")
                filas_t, err_f = [], []
                for x in filas_g:
                    horas_x = {}
                    for n in range(1, 5):
                        s_, h_ = escrito[(x["_k"], f"S{n}")], D.num(escrito[(x["_k"], f"H{n}")])
                        if h_ and not s_: err_f.append(f"{x['Trabajador']}: escribiste {h_:g} HH y falta elegir la subfase de su actividad {n}.")
                        elif s_ and not h_: err_f.append(f"{x['Trabajador']}: faltan las horas de su actividad {n}.")
                        elif s_ and h_: horas_x[clave_de[s_]] = horas_x.get(clave_de[s_], 0.0) + h_
                    filas_t.append({"Codigo": x["_k"] or None, "Trabajador": x["Trabajador"], "Costo_HH": costos_o.get(x["_k"]), "Horas": horas_x})
                regs_t, err_t = D.armar_tareo(f_dia, proy_op, filas_t, activ, p_obra, previas if por_persona else None, cuad if cuad != "Todo el personal" else "", f_com, tope if por_persona else None)
                err_t = err_f + err_t
                hh_t, faltan = sum(r["HH_Real"] for r in regs_t), [(x["Trabajador"], round(x["Resto"] - puesto(x), 2)) for x in filas_g if por_persona and x["Resto"] - puesto(x) > 0.01]
                nom_sub = D.nombres_subfase(t_th, proy_op)
                if regs_t:
                    st.markdown("**Resumen por subfase**")
                    st.dataframe(pd.DataFrame([{"Subfase": f"{r['Subfase']} {nom_sub.get(r['Subfase'], '')}".strip(), "Actividad": r["Partida"], "Trabajadores": r["Trabajadores"], "HH": r["HH_Real"], "HH extra": r["HH_Extra"]} for r in regs_t]), use_container_width=True, hide_index=True)
                    st.caption(f"**{hh_t:,.1f} HH** en {cuantos(len(regs_t), 'actividad', 'es')}.")
                for e_ in err_t[:8]: st.error(e_)
                if len(err_t) > 8: st.error(f"Y {len(err_t) - 8} avisos más como estos.")
                if faltan and regs_t and not err_t: st.warning(f"Faltan repartir {sum(h for _, h in faltan):,.1f} HH: " + ", ".join(f"{a} {h:g}" for a, h in faltan[:8]) + ("…" if len(faltan) > 8 else "") + ". Puedes guardar y completarlas después.")
                if st.button("Guardar tareo del día", type="primary", key="btn_guardar_th", disabled=bool(err_t)):
                    if not regs_t: st.warning("Elige la subfase y escribe las horas en la grilla.")
                    else:
                        agregar_registros(libro, "TH_Tareo", [registro_nuevo(r, usuario_reg) for r in regs_t])
                        terminar(f"✅ Tareo del {f_dia:%d/%m/%Y} guardado: {hh_t:,.1f} HH en {cuantos(len(regs_t), 'actividad', 'es')}. Producción revisa su distribución por fases.")
            if not df_th.empty:
                st.markdown("#### Tareos recientes")
                st.dataframe(tabla_visible(df_th.tail(25)[::-1], ["Fecha", "Subfase", "Codigo_Partida", "Partida", "Trabajadores", "HH_Real", "HH_Extra", "Registrado_Por", "Estado_Validacion", "Comentario_Validacion"]), use_container_width=True, hide_index=True)

        with tab_sem:
            dom_s = D.domingo(f_dia)
            df_tf = D.tareo_faseado(t_th, proy_op, dom_s)
            st.markdown(f"**Semana del {dom_s - timedelta(days=6):%d/%m/%Y} al {dom_s:%d/%m/%Y}**")
            if df_tf.empty: st.info("Sin tareo hasta esa semana.")
            else:
                k1, k2, k3 = st.columns(3)
                k1.metric("HH de la semana", f"{df_tf['HH_Semana'].sum():,.1f}"); k2.metric("HH acumuladas", f"{df_tf['HH_Acumuladas'].sum():,.1f}"); k3.metric("Subfases trabajadas", df_tf.loc[df_tf["HH_Semana"] > 0, "Subfase"].nunique())
                df_tf = df_tf.drop(columns=["HH_Meta", "Saldo_HH", "Consumo_Pct"])
                st.dataframe(df_tf, use_container_width=True, hide_index=True)
                st.caption("Incluye lo que espera validación.")
                st.download_button("⬇️ Descargar tareo faseado (CSV)", data=df_tf.to_csv(index=False).encode("utf-8-sig"), file_name=f"tareo_faseado_{proy_op.replace(' ', '_')}_{dom_s}.csv", mime="text/csv", key="dl_tf")
        with tab_per:
            df_tt = D.tareo_trabajadores(t_th, t_th["Personal_Obra"], proy_op, dom_s, p_obra)
            st.markdown(f"**Semana del {dom_s - timedelta(days=6):%d/%m/%Y} al {dom_s:%d/%m/%Y}**")
            if df_tt.empty: st.info("Sin horas por obrero en esa semana.")
            else:
                st.dataframe(df_tt.drop(columns=["Categoria"]).rename(columns={"HH_Asistencia": "HH asistencia", "Por_Repartir": "Por repartir", "HH_Total": "HH tareadas"}), use_container_width=True, hide_index=True)
                st.caption("Las HH de asistencia son las que van a la planilla. «Por repartir» son las que todavía no tienen actividad.")
                st.download_button("⬇️ Descargar horas para planilla (CSV)", data=df_tt.to_csv(index=False).encode("utf-8-sig"), file_name=f"horas_planilla_{proy_op.replace(' ', '_')}_{dom_s}.csv", mime="text/csv", key="dl_tt")

    # ---------------- PRODUCTIVIDAD (ISP) ----------------
    elif pagina == "prod_isp":
        st.markdown("### 📐 Informe Semanal de Productividad (ISP) del personal de casa")
        proy_op = resolver_proyecto()
        t_i = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        tab_inf, tab_par, tab_rat = st.tabs(["📐 Ganadas contra invertidas", "🔎 Detalle por partida", "🎯 Ratios meta y venta"])
        with tab_inf:
            f_isp = st.date_input("Corte", value=D.hoy(), max_value=D.hoy(), key="isp_corte")
            df_i, r_i = D.isp_subfases(t_i, proy_op, f_isp)
            st.markdown("**HH ganadas** = metrado aprobado que el reporte de avance marca in house × ratio. **HH invertidas** = tareo aprobado de la misma subfase.")
            if df_i.empty: st.info("Aún no hay tareo aprobado ni avance in house aprobado en esta obra.")
            else:
                k1, k2, k3, k4 = st.columns(4)
                for c_m, et_m, v_m in ((k1, "HH ganadas", r_i["ganadas"]), (k2, "HH invertidas", r_i["invertidas"])): c_m.metric(et_m, "—" if v_m is None else f"{v_m:,.1f}")
                for c_m, et_m, v_m in ((k3, "meta", r_i["hh_ganadas"]), (k4, "venta", r_i["hh_ganadas_venta"])): c_m.metric(f"Contra {et_m}" if v_m is None else f"{'Gana' if v_m >= 0 else 'Pierde'} vs. {et_m}", "—" if v_m is None else f"{abs(v_m):,.1f}")
                if r_i["sin_ejecutor"]: st.warning(f"{cuantos(r_i['sin_ejecutor'], 'reporte')} de avance no dicen quién lo ejecutó y no dan HH ganadas.")
                if r_i["sin_ratio"]: st.warning(f"Falta el ratio de {cuantos(len(r_i['sin_ratio']), 'partida')} con avance in house ({', '.join(r_i['sin_ratio'][:6])}). Lo registra Oficina Técnica en la pestaña Ratios.")
                if r_i["sin_tareo"]: st.warning(f"Hay avance in house sin tareo aprobado en la subfase {', '.join(r_i['sin_tareo'][:6])}. Falta su tareo, validarlo, o lo hizo un SC.")
                etq_i = {r["Subfase"]: f"{r['Subfase']} {r['Nombre']}".strip() for r in df_i.to_dict(orient="records")}
                con_gp = df_i[df_i["HH_GP"].notna()].sort_values("HH_GP")
                if not con_gp.empty:
                    render_barras_par(f"HH por subfase, acumulado al {f_isp:%d/%m/%Y}" + (" (las 10 que más pierden)" if len(con_gp) > 10 else ""), [(etq_i[r["Subfase"]], r["HH_Ganadas"], r["HH_Invertidas"]) for r in con_gp.head(10).to_dict(orient="records")])
                    st.markdown("#### Evolución por semana")
                    e1, e2 = st.columns([2, 1])
                    ver_s = e1.selectbox("Ver", [""] + sorted(con_gp["Subfase"]), format_func=lambda s: etq_i.get(s, "Toda la obra"), key="isp_ver")
                    modo_s = e2.radio("Mostrar", ["Por semana", "Acumulado"], horizontal=True, key="isp_modo")
                    df_cv = D.isp_curva(t_i, proy_op, [ver_s] if ver_s else list(con_gp["Subfase"]), f_isp)
                    grafico_hh_semanas(df_cv, modo_s == "Acumulado")
                    with st.expander("Ver los datos por semana"): st.dataframe(df_cv.rename(columns=NOMBRES_ISP), use_container_width=True, hide_index=True)
                st.markdown("#### Por subfase")
                vista_i = df_i.assign(Subfase=[etq_i[s] for s in df_i["Subfase"]])[["Subfase", "HH_Ganadas", "HH_Invertidas", "HH_GP", "Estado", "Indice", "HH_GP_Venta", "HH_Ganadas_Venta", "Ganadas_Semana", "Invertidas_Semana", "IP_Real", "IP_Meta", "IP_Venta", "Con_SC"]].rename(columns=NOMBRES_ISP)
                st.dataframe(vista_i, use_container_width=True, hide_index=True, placeholder="—")
                st.caption("Índice = ganadas ÷ invertidas: mayor que 1 es ganancia. En meta: gana contra la meta. Sobre meta: pierde contra la meta. Sobre presupuesto: pierde también contra la venta.")
                df_ap = D.horas_sin_avance(t_i, proy_op, f_isp)
                if not df_ap.empty:
                    st.markdown(f"#### Horas de casa sin avance in house: {r_i['hh_sin_avance']:,.1f} HH")
                    st.dataframe(df_ap if ve_montos else df_ap.drop(columns=["Costo"]), use_container_width=True, hide_index=True)
                    st.caption("Son apoyo a un subcontrato o avance que falta reportar. Las pagas igual: su costo suma al RO, pero no entran en la comparación de arriba.")
                st.download_button("⬇️ Descargar ISP (CSV)", data=vista_i.to_csv(index=False).encode("utf-8-sig"), file_name=f"ISP_{proy_op.replace(' ', '_')}_{f_isp}.csv", mime="text/csv", key="dl_isp")
        with tab_par:
            df_i2 = D.isp(t_i, proy_op, f_isp)
            if df_i2.empty: st.info("Sin partidas con tareo aprobado.")
            else:
                al_frente = ["Subfase", "Item", "Partida", "Unidad", "Metrado_Acum", "HH_Acum", "IP_Acum", "IP_Meta", "HH_GP_Acum", "IP_Venta", "HH_GP_Venta", "Estado"]
                st.dataframe(df_i2[al_frente + [c_ for c_ in df_i2.columns if c_ not in al_frente]], use_container_width=True, hide_index=True)
                st.caption("IP = HH ÷ metrado in house (menor es mejor). HH proyectadas = lo invertido más el saldo de metrado al IP actual; solo sale en partidas que hasta hoy hizo casa por completo.")
                nom_i = dict(zip(df_i2["Item"], df_i2["Partida"]))
                it = st.selectbox("Partida", list(nom_i), format_func=lambda i: f"{i} · {nom_i[i]}", key="isp_item")
                df_s, ipm = D.isp_semanas(t_i, proy_op, it), df_i2.set_index("Item").loc[it, "IP_Meta"]
                render_barras_svg(f"IP por semana (HH por unidad){'' if pd.isna(ipm) else f' · meta {ipm:g}'}", [(f"Semana al {r['Semana_al']:%d/%m/%Y}", r["IP_Semana"]) for _, r in df_s.iterrows() if pd.notna(r["IP_Semana"])], color=COLORES["azul"])
                st.dataframe(df_s, use_container_width=True, hide_index=True)
        with tab_rat:
            st.markdown("**Oficina Técnica** registra aquí las HH por unidad de cada partida: el ratio de la meta y el de la venta. Con ellos, el avance in house se convierte en HH ganadas.")
            df_p = D.avance_partidas(t_i, proy_op)
            if df_p.empty: st.info("Esta obra no tiene partidas cargadas.")
            else:
                act = D.ratios_hh(t_i, proy_op)
                rs_r = D.del_proyecto(t_i["RS_Campo"], proy_op)
                in_house = {str(i).strip() for i, e in zip(D.columna(rs_r, "Codigo_Partida"), D.columna(rs_r, "Ejecuta")) if D.es_casa(e)} if not rs_r.empty else set()
                r1, r2 = st.columns([1.4, 2])
                fase_r = r1.selectbox("Fase", ["Con avance in house o con ratio"] + sorted(df_p["Fase"].unique()), key="rat_fase")
                busca = D.norm(r2.text_input("Buscar partida", key="rat_busca")).replace("_", " ")
                v = df_p[df_p["Item"].isin(in_house | set(act))] if fase_r.startswith("Con avance") else df_p[df_p["Fase"] == fase_r]
                if busca: v = (df_p if fase_r.startswith("Con avance") else v)[lambda x: x["Partida"].map(lambda n: busca in D.norm(n).replace("_", " "))]
                if v.empty: st.caption("Todavía no hay partidas con avance in house ni con ratio. Elige una fase o busca la partida.")
                else:
                    ref = [D.ip_referencia(n, u) for n, u in zip(v["Partida"], v["Unidad"])]
                    base_r = pd.DataFrame({"Subfase": v["Subfase"], "Item": v["Item"], "Partida": v["Partida"], "Unidad": v["Unidad"], "Metrado": v["Metrado"], "IP_Meta": [D.num(act.get(i, {}).get("IP_Meta")) or None for i in v["Item"]], "IP_Venta": [D.num(act.get(i, {}).get("IP_Venta")) or None for i in v["Item"]],
                                           "Fuente": [str(act.get(i, {}).get("Fuente", "") or "") for i in v["Item"]], "Referencia": [f"{a:g} ({b})" if a else "" for a, b in ref]}).reset_index(drop=True)
                    base_r[["IP_Meta", "IP_Venta"]] = base_r[["IP_Meta", "IP_Venta"]].astype(float)
                    puede_r = es_pmo or rol_norm == "oficina_tecnica"
                    ed_r = rejilla(base_r, {"IP_Meta": ("Ratio meta (HH/und)", "", False), "IP_Venta": ("Ratio venta (HH/und)", "", False)}, key=f"rat_ed_{fase_r}_{busca}_{n_reg}", use_container_width=True, hide_index=True, disabled=["Subfase", "Item", "Partida", "Unidad", "Metrado", "Referencia"] if puede_r else True,
                                          column_config={"Referencia": st.column_config.TextColumn("Referencia publicada", help="Rendimientos que citan a CAPECO, con encofrado de madera. Solo orientan: no entran al cálculo.")})
                    st.caption("La referencia es de rendimientos publicados y solo orienta. Para dejar de controlar una partida, borra su ratio meta.")
                    if not puede_r: st.caption("Los ratios los cambia Oficina Técnica o la PMO.")
                    if puede_r and st.button("Guardar ratios", type="primary", key="btn_ratios"):
                        nuevos_r = {**{i: {"Item": i, "Partida": x.get("Partida"), "Unidad": x.get("Unidad"), "IP_Meta": x.get("IP_Meta"), "IP_Venta": x.get("IP_Venta"), "Fuente": x.get("Fuente")} for i, x in act.items()}}
                        for x in ed_r.to_dict(orient="records"):
                            if D.num(x["IP_Meta"]) > 0: nuevos_r[x["Item"]] = {"Item": x["Item"], "Partida": x["Partida"], "Unidad": x["Unidad"], "IP_Meta": x["IP_Meta"], "IP_Venta": D.num(x["IP_Venta"]) or "", "Fuente": x["Fuente"] or "Oficina Técnica"}
                            else: nuevos_r.pop(x["Item"], None)
                        guardar_tabla_obra(libro, "Ratios_HH", proy_op, list(nuevos_r.values()), usuario_reg)
                        terminar(f"✅ Ratios de {proy_op} guardados: {cuantos(len(nuevos_r), 'partida')}.")

    # ---------------- VACIADOS DE CONCRETO ----------------
    elif pagina == "prod_concreto":
        st.markdown("### 🧱 Control de concreto")
        proy_op = resolver_proyecto()
        t_c = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        df_ins, ppto_c = D.del_proyecto(t_c["Insumos_Proyecto"], proy_op), D.desperdicio_ppto(t_c, proy_op)
        mezclas = {}  # una opción por resistencia: si un material está dos veces, queda el que tiene precio
        for r in sorted(df_ins.to_dict(orient="records"), key=lambda x: D.num(x.get("Meta_Unidad")) <= 0):
            if D.es_concreto(r["Material"]) and D.norm(r["Unidad"]).startswith("m3") and D.norm(r["Material"]) not in map(D.norm, mezclas.values()): mezclas[str(r["Codigo"]).strip().upper()] = r["Material"]
        ajusta = es_pmo or rol_norm == "oficina_tecnica"
        v_todos = D.tabla_vaciados(t_c, proy_op, D.APROBADOS + ["pendiente", "observado"])
        tabs_c = st.tabs(["🧱 Registrar vaciado", "📈 Resultados por etapa"] + (["⚙️ Desperdicio presupuestado"] if ajusta else []))
        with tabs_c[0]:
            b1, b2, b3 = st.columns(3)
            v_fecha = b1.date_input("Fecha de vaciado", value=D.hoy(), max_value=D.hoy(), key=f"vc_f_{proy_op}")
            v_etapa = b2.selectbox("Etapa", list(D.ETAPAS_CONCRETO), index=None, placeholder="Elige la etapa", key=f"vc_et_{proy_op}")
            ppto_e = ppto_c.get(v_etapa)
            b3.text_input("Desperdicio presupuestado", value="Elige la etapa" if not v_etapa else (f"{ppto_e:g} % del volumen del plano" if ppto_e is not None else "Falta: lo registra Oficina Técnica"), disabled=True, key=f"vc_ppto_{proy_op}_{v_etapa}_{ppto_e}")
            subs_c = D.subfases(t_c, proy_op); cim = D.subfase_cimentacion(subs_c)
            sub_c = elegir_subfase(t_c, proy_op, "vc_sub", valor=D.subfase_de_etapa(subs_c, v_etapa))
            es_cim = bool(cim) and sub_c["Subfase"] == cim
            if v_etapa == "Sótano" and cim and not es_cim: st.caption(f"La cimentación también va en Sótano: para esos vaciados cambia la subfase a **{cim} · {subs_c[cim]['Nombre']}**.")
            pc = {i: r for i, r in D.partidas_concreto(t_c, proy_op).items() if sub_c["Subfase"] and r["Subfase"] == sub_c["Subfase"]}
            it_c = st.selectbox("Partida de concreto", list(pc), format_func=lambda i: f"{i} · {pc[i]['Partida']}", key=f"vc_item_{proy_op}_{sub_c['Subfase']}", placeholder="Primero elige la subfase" if not sub_c["Subfase"] else "Esta subfase no tiene partida de concreto", disabled=not pc) or ""
            if it_c:
                x = pc[it_c]
                st.caption(f"Metrado del presupuesto {x['Metrado']:,.2f} m³ · Vaciado aprobado {x['Vaciado']:,.2f} m³ · Por validar {x['Por_Validar']:,.2f} m³ · Saldo {x['Metrado'] - x['Vaciado'] - x['Por_Validar']:,.2f} m³")
            elif sub_c["Subfase"]: st.info("Esta subfase no tiene una partida de concreto en el presupuesto. Puedes registrar el vaciado igual: queda en la subfase.")
            ejemplo = D.EJEMPLO_CIMENTACION if es_cim else D.EJEMPLO_ELEMENTO.get(v_etapa, D.EJEMPLO_ELEMENTO["Torre"])
            v_elem = D.limpiar_elemento(st.text_input("Elemento a vaciar", placeholder=f"Ej. {ejemplo}", key=f"vc_e_{n_reg}"))
            st.caption(f"Escríbelo siempre en este orden: TIPO Y CÓDIGO - NIVEL - EJE. Ejemplo: **{ejemplo}**")
            d1, d2 = st.columns(2)
            v_teo = d1.number_input("Volumen teórico, según plano (m³)", min_value=0.0, step=0.5, format="%.2f", key=f"vc_t_{n_reg}", help="Volumen del elemento medido en el plano, sin desperdicio.")
            nombre_p = D.norm(pc[it_c]["Partida"]) if it_c else ""
            idx_m = next((n for n, m_ in enumerate(mezclas.values()) if (x := "".join(ch for ch in D.norm(m_).split("kg")[0].split("=")[-1] if ch.isdigit())) and x in nombre_p), None)
            cod_m = d2.selectbox("Resistencia del concreto", list(mezclas) + ["OTRA"], index=idx_m, placeholder="Elige la resistencia", format_func=lambda c_: mezclas.get(c_, "Otra (escribir)"), key=f"vc_mez_{proy_op}_{sub_c['Subfase']}_{it_c}")
            mat_otra = st.text_input("Resistencia o tipo de concreto", placeholder="Ej. Concreto premezclado f'c=420 kg/cm²", key=f"vc_otra_{n_reg}") if cod_m == "OTRA" else ""
            st.markdown("**Guías de concreto de este elemento**")
            vacios = pd.DataFrame({"Guia": [""] * 4, "M3": pd.Series([None] * 4, dtype="float64")})
            ed_v = rejilla(vacios, {"M3": ("m³ de esta guía para el elemento", "Solo la parte del mixer que corresponde a este elemento.", False)}, key=f"vc_mx_{n_reg}", num_rows="dynamic", use_container_width=True, hide_index=True, column_config={"Guia": st.column_config.TextColumn("Número de guía")})
            mixers, err_m = D.revisar_mixers(ed_v.to_dict(orient="records"))
            v_rec = round(sum(x["M3"] for x in mixers), 3)
            st.caption((f"{cuantos(len(mixers), 'guía')}: {v_rec:,.2f} m³. " if mixers else "Una fila por guía. ") + "Si un mixer sirvió para varios elementos, repite su guía en cada uno con los m³ que le tocaron. Lo que sobró y se perdió va en el último elemento.")
            usadas = D.guias_usadas(t_c, proy_op)
            for x in mixers:
                if not (antes := usadas.get(D.norm(x["Guia"]))): continue
                suma = round(sum(m_ for _, m_ in antes) + x["M3"], 2)
                if suma > D.M3_MAX_MIXER: err_m.append(f"La guía {x['Guia']} sumaría {suma:g} m³ entre sus elementos y no entra en un mixer. Ya tiene: {', '.join(f'{e_} {m_:g} m³' for e_, m_ in antes)}.")
                else: st.info(f"La guía {x['Guia']} ya tiene {', '.join(f'{m_:g} m³ en {e_}' for e_, m_ in antes)}. Con este elemento suma {suma:g} m³.")
            for e_ in err_m: st.error(e_)
            desp = round(v_rec - v_teo, 3)
            pct = desp / v_teo * 100 if v_teo > 0 else None
            fuera = v_teo > 0 and v_rec > 0 and D.estado_desperdicio(round(pct, 1), ppto_e) in ("Sobre lo presupuestado", "Llegó menos que el plano")
            v_com = ""
            if fuera:
                st.warning(f"Las guías suman {abs(desp):,.2f} m³ {'más' if desp > 0 else 'menos'} que el plano. " + (f"Pasa del {ppto_e:g} % presupuestado: escribe la causa." if desp > 0 else "Revisa el volumen del plano o las guías y escribe la causa."))
                v_com = st.text_input("Causa de la diferencia", placeholder="Ej. Encofrado abierto, sobreexcavación o concreto perdido en la bomba", key=f"vc_c_{n_reg}")
            if it_c and v_teo > 0 and pc[it_c]["Vaciado"] + pc[it_c]["Por_Validar"] + v_teo > pc[it_c]["Metrado"] + 0.005: st.warning(f"Con este vaciado, la partida llega a {pc[it_c]['Vaciado'] + pc[it_c]['Por_Validar'] + v_teo:,.2f} m³ de plano y el presupuesto tiene {pc[it_c]['Metrado']:,.2f} m³. Revisa la partida o el volumen.")
            if st.button("Guardar vaciado", type="primary", key="btn_vaciado", disabled=bool(err_m)):
                if not v_etapa: st.warning("Elige la etapa.")
                elif not sub_c["Fase"]: st.warning("Elige la subfase.")
                elif es_cim and v_etapa != "Sótano": st.warning("La cimentación se registra en la etapa Sótano. Cambia la etapa o la subfase.")
                elif not v_elem: st.warning("Escribe el elemento a vaciar.")
                elif v_teo <= 0: st.warning("Ingresa el volumen teórico, según plano.")
                elif not cod_m: st.warning("Elige la resistencia del concreto.")
                elif cod_m == "OTRA" and not mat_otra.strip(): st.warning("Escribe la resistencia del concreto.")
                elif not mixers: st.warning("Ingresa el número de guía y sus m³.")
                elif fuera and not v_com.strip(): st.warning("Falta la causa de la diferencia entre el plano y las guías.")
                else:
                    agregar_registros(libro, "Concreto_Vaciados", [registro_nuevo({"Fecha": str(v_fecha), "Proyecto": proy_op, "Etapa": v_etapa, "Fase": sub_c["Fase"], "Subfase": sub_c["Subfase"], "Codigo_Partida": it_c, "Partida": pc[it_c]["Partida"] if it_c else "", "Elemento": v_elem, "Codigo": cod_m if cod_m != "OTRA" else "", "Material": mezclas.get(cod_m, mat_otra.strip()),
                                                                                   "M3_Teorico": v_teo, "M3_Recibido": v_rec, "M3_Reusado": "", "Costo_Unitario": "", "Guias": ", ".join(x["Guia"] for x in mixers), "Mixers": len(mixers), "Detalle_Mixers": D.mixers_a_texto(mixers), "Comentario": v_com}, usuario_reg)])
                    terminar(f"✅ Vaciado guardado: {v_elem}, {v_teo:,.2f} m³ del plano y {v_rec:,.2f} m³ en {cuantos(len(mixers), 'guía')}. Queda pendiente de validación.")
            st.caption("El concreto premezclado se registra solo aquí, no en almacén.")
        with tabs_c[1]:
            v_ok = D.tabla_vaciados(t_c, proy_op)
            if v_todos.empty: st.info("Aún no hay vaciados registrados en esta obra.")
            else:
                n_pv = len(v_todos) - len(v_ok)
                if n_pv: st.warning(f"⏳ {cuantos(n_pv, 'vaciado')} por validar. En las gráficas entran solo los aprobados.")
                sin_s = lambda x: (x if ve_montos else x.drop(columns=["Costo", "Perdida", "Precio", "Origen_Precio"], errors="ignore"))
                if not v_ok.empty:
                    r_et, r_mz = D.resumen_concreto(v_ok, ["Etapa"]), D.resumen_concreto(v_ok, ["Material"]).sort_values("M3_Teorico", ascending=False)
                    tot = D.resumen_concreto(v_ok.assign(Obra="Total de la obra"), ["Obra"]).iloc[0]
                    k1, k2, k3, k4 = st.columns(4)
                    k1.metric("Teórico m³", f"{tot['M3_Teorico']:,.1f}"); k2.metric("Consumido m³", f"{tot['M3_Recibido']:,.1f}"); k3.metric("Desperdicio m³", f"{tot['Desperdicio']:,.1f}"); k4.metric("Desperdicio %", f"{D.num(tot['Desperdicio_Pct']):.1f} %")
                    st.caption("Total de la obra: lo consumido según guías contra lo teórico según plano." + (f" Costo del desperdicio: S/ {tot['Perdida']:,.0f}." if ve_montos else ""))
                    modo_c = st.radio("Las líneas muestran", ["Desperdicio (%)", "Volumen (m³)"], horizontal=True, key="vc_modo")
                    orden = [e for e in list(D.ETAPAS_CONCRETO) + ["Sin etapa"] if e in set(v_ok["Etapa"])]
                    for e in orden:
                        r = r_et[r_et["Etapa"] == e].iloc[0]
                        st.markdown(f"#### {D.NOMBRE_ETAPA.get(e, e)}")
                        st.caption(f"{r['M3_Teorico']:,.1f} m³ del plano · {r['M3_Recibido']:,.1f} m³ de mixers · desperdicio {D.num(r['Desperdicio_Pct']):.1f} %" + ("" if pd.isna(r["Ppto_Pct"]) else f" contra {r['Ppto_Pct']:g} % presupuestado · {'⚠️ ' if r['Estado'] != 'Dentro de lo presupuestado' else ''}{r['Estado']}"))
                        grafico_concreto(D.curva_concreto(v_ok[v_ok["Etapa"] == e]), modo_c.startswith("Volumen"), None if pd.isna(r["Ppto_Pct"]) else float(r["Ppto_Pct"]))
                    st.markdown("#### Resistencia y total de la obra")
                    render_volumen_desperdicio("Volumen del plano y desperdicio por resistencia", [(str(r.get("Material") or r.get("Obra") or "Sin resistencia").replace("Concreto premezclado ", ""), r["M3_Teorico"], r["M3_Recibido"], r["Desperdicio"], D.num(r["Desperdicio_Pct"]), tt) for r, tt in [(q, False) for _, q in r_mz.iterrows()] + [(tot, True)]])
                    with st.expander("Ver los datos por etapa, fecha y resistencia"):
                        for df_x in (r_et, pd.concat([D.curva_concreto(v_ok[v_ok["Etapa"] == e]).assign(Etapa=e) for e in orden])[["Etapa", "_f", "Elementos", "M3_Teorico", "M3_Recibido", "Desperdicio", "Dia_Pct", "Acum_Pct"]].rename(columns={"_f": "Fecha"}), r_mz.drop(columns=["Ppto_Pct", "Estado"])):
                            st.dataframe(sin_s(df_x).drop(columns=["M3_Reusado"], errors="ignore").rename(columns=NOMBRES_VACIADOS), use_container_width=True, hide_index=True)
                st.markdown("#### Vaciados registrados")
                st.dataframe(tabla_visible(sin_s(v_todos)[::-1], ["Fecha", "Etapa", "Elemento", "M3_Teorico", "M3_Recibido", "Desperdicio", "Desperdicio_Pct", "Material", "Guias", "Estado_Validacion", "Comentario", "Subfase", "Partida", "Precio", "Origen_Precio", "Costo", "Perdida"]).rename(columns=NOMBRES_VACIADOS), use_container_width=True, hide_index=True)
                st.download_button("⬇️ Descargar vaciados (CSV)", data=sin_s(v_todos).drop(columns=["_f", "Historial", "Id_Registro"], errors="ignore").to_csv(index=False).encode("utf-8-sig"), file_name=f"concreto_{proy_op.replace(' ', '_')}.csv", mime="text/csv", key="dl_vc")
        if ajusta:
            with tabs_c[2]:
                st.markdown("El % que el presupuesto suma al volumen del plano en cada etapa. Está en el análisis de precios de las partidas de concreto: si pide 1.08 m³ por cada m³, es 8 %.")
                n_pp = {e: c_.number_input(f"{D.NOMBRE_ETAPA.get(e, e)} (%)", min_value=0.0, max_value=100.0, value=ppto_c.get(e), step=0.5, placeholder="Sin registrar", key=f"vc_pp_{proy_op}_{e}_{n_reg}") for c_, e in zip(st.columns(len(D.ETAPAS_CONCRETO)), D.ETAPAS_CONCRETO)}
                ref_p = D.precios_ref(t_c)
                base_p = pd.DataFrame([{"Codigo": c_, "Material": m_, "Precio_Meta": next((D.num(x) for x, k in zip(df_ins["Meta_Unidad"], df_ins["Codigo"].astype(str).str.strip().str.upper()) if k == c_), 0.0), "Precio_Vigente": ref_p[(proy_op.strip().upper(), c_)][0] if ref_p.get((proy_op.strip().upper(), c_), (0, ""))[1] == "Precio vigente" else None} for c_, m_ in mezclas.items()])
                if not base_p.empty:
                    base_p["Precio_Vigente"] = base_p["Precio_Vigente"].astype(float)
                    ed_p = rejilla(base_p, {"Precio_Vigente": ("Precio vigente por m³ sin IGV (S/)", "", True)}, key=f"vc_precios_{proy_op}_{n_reg}", use_container_width=True, hide_index=True, disabled=["Codigo", "Material", "Precio_Meta"], column_config={"Precio_Meta": st.column_config.NumberColumn("Precio meta (S/)", format="%.2f")})
                    st.caption("El precio vigente es el de tu proveedor. Mientras esté vacío, los vaciados se valorizan con el precio meta.")
                if st.button("Guardar desperdicio y precios", key="btn_vc_aj"):
                    guardar_parametros(libro, proy_op, {**{D.clave_desperdicio(e): "" if v is None else v for e, v in n_pp.items()}, **({f"PRECIO:{r['Codigo']}": D.num(r["Precio_Vigente"]) or "" for r in ed_p.to_dict(orient="records")} if not base_p.empty else {})}, usuario_reg)
                    terminar("✅ Desperdicio presupuestado y precios del concreto guardados.")

    # ---------------- PERSONAL Y PLANILLA ----------------
    elif pagina == "plan_personal":
        st.markdown("### 👷 Personal y planilla de casa")
        proy_op = resolver_proyecto()
        if not (es_pmo or es_residencia or rol_norm in ("oficina_tecnica", "administracion")): st.error("⛔ Esta pantalla es del Residente, Oficina Técnica, Administración y la PMO."); st.stop()
        t_pl = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Personal_Obra", "Asistencia_Obra"]))
        p_obra, df_per, df_plan = D.parametros(t_pl, proy_op), D.del_proyecto(t_pl["Personal_Obra"], proy_op), D.del_proyecto(t_pl["Planilla_Semanal"], proy_op)
        nuevo_pl = registro_aprobado if es_pmo else registro_nuevo
        cola_pl = "" if es_pmo else " Queda pendiente de validación por la PMO."
        t1, t2, t3, t4 = st.tabs(["👷 Personal de la obra", "💵 Planilla de la semana", "🧑‍💼 Planilla de staff", "⚙️ Costo por HH y jornada"])
        with t1:
            st.markdown("Lista de obreros en **planilla propia**. Puedes pegarla desde Excel. No hace falta DNI: el código identifica a cada uno en el tareo.")
            base_o = pd.DataFrame([{"Codigo": str(r.get("Codigo", "")), "Trabajador": str(r.get("Trabajador", "")), "Categoria": str(r.get("Categoria", "")), "Cuadrilla": str(r.get("Cuadrilla", "") or ""), "Costo_HH": D.num(r.get("Costo_HH")) or None, "Activo": D.es_si(r.get("Activo", "Sí"))} for r in df_per.to_dict(orient="records")], columns=["Codigo", "Trabajador", "Categoria", "Cuadrilla", "Costo_HH", "Activo"])
            base_o = base_o.astype({"Codigo": "string", "Trabajador": "string", "Categoria": "string", "Cuadrilla": "string", "Costo_HH": "float64", "Activo": "bool"})
            ed_o = rejilla(base_o, {"Costo_HH": ("Costo por HH (S/)", "Costo total para la empresa. Vacío = el de su categoría.", False)}, key=f"per_ed_{proy_op}_{n_reg}", num_rows="dynamic", use_container_width=True, hide_index=True,
                                  column_config={"Codigo": st.column_config.TextColumn("Código", help="Si lo dejas vacío, la app le pone uno."), "Trabajador": st.column_config.TextColumn("Trabajador", required=True), "Categoria": st.column_config.SelectboxColumn("Categoría", options=D.CATEGORIAS, required=True), "Activo": st.column_config.CheckboxColumn("Activo", default=True)})
            st.caption("Cuando alguien se retira, desmarca Activo en vez de borrarlo: así sus horas anteriores conservan su nombre.")
            if st.button("Guardar personal", type="primary", key="btn_personal"):
                filas_o = [r for r in ed_o.to_dict(orient="records") if pd.notna(r["Trabajador"]) and str(r["Trabajador"]).strip()]
                usados, sig, lista_o = {str(r["Codigo"]).strip().upper() for r in filas_o if pd.notna(r["Codigo"]) and str(r["Codigo"]).strip()}, 1, []
                for r in filas_o:
                    cod_o = str(r["Codigo"]).strip().upper() if pd.notna(r["Codigo"]) else ""
                    if not cod_o:
                        while f"T{sig:03d}" in usados: sig += 1
                        cod_o = f"T{sig:03d}"; usados.add(cod_o)
                    lista_o.append({"Codigo": cod_o, "Trabajador": str(r["Trabajador"]).strip(), "Categoria": r["Categoria"], "Cuadrilla": "" if pd.isna(r["Cuadrilla"]) else str(r["Cuadrilla"]).strip(), "Costo_HH": D.num(r["Costo_HH"]) or "", "Activo": "No" if r["Activo"] is False else "Sí"})
                repes = sorted({x["Codigo"] for x in lista_o if [y["Codigo"] for y in lista_o].count(x["Codigo"]) > 1})
                if repes: st.error(f"Hay códigos repetidos: {', '.join(repes)}.")
                elif any(c_ in x["Codigo"] for x in lista_o for c_ in ";="): st.error("El código no puede llevar los signos ; ni =.")
                elif any(x["Categoria"] not in D.CATEGORIAS for x in lista_o): st.error("Elige la categoría de cada trabajador: " + ", ".join(D.CATEGORIAS) + ".")
                else:
                    guardar_tabla_obra(libro, "Personal_Obra", proy_op, lista_o, usuario_reg)
                    terminar(f"✅ Personal de {proy_op} guardado: {cuantos(sum(x['Activo'] == 'Sí' for x in lista_o), 'trabajador', 'es')} en actividad.")
        with t2:
            dom_n = D.domingo(st.date_input("Semana que contiene el día", value=D.hoy() - timedelta(days=7), max_value=D.hoy(), key="pl_sem"))
            st.markdown(f"**Semana del {dom_n - timedelta(days=6):%d/%m/%Y} al {dom_n:%d/%m/%Y}.** Escribe lo que costó **cada obrero**. Al aprobarse, ese pago reemplaza al costo estimado y va a las subfases donde trabajó, según sus horas.")
            ya = df_plan[(df_plan["Fecha"].map(D.a_fecha) == dom_n) & (D.columna(df_plan, "Tipo").map(D.norm) != "staff") & ~D.estado_validacion(df_plan).str.lower().isin(["rechazado", "anulado"])] if not df_plan.empty else df_plan
            th_s, _ = D.costo_tareo(D.con_pendientes({**t_pl, "Planilla_Semanal": pd.DataFrame()}), proy_op)
            th_s = th_s[th_s["_dom"] == dom_n] if not th_s.empty else th_s
            if not ya.empty:
                st.dataframe(tabla_visible(ya, ["Trabajador", "Categoria", "HH_Pagadas", "Costo_Total", "Fecha_Pago", "Estado", "Estado_Validacion"]), use_container_width=True, hide_index=True)
                tot_pl, tot_hh = D.cnum(ya, "Costo_Total").sum(), float(th_s["_hh"].sum()) if not th_s.empty else 0.0
                st.info(f"Planilla de la semana: S/ {tot_pl:,.2f}. " + (f"Sobre {tot_hh:,.1f} HH tareadas, cada HH costó S/ {tot_pl / tot_hh:,.2f}." if tot_hh else "No hay tareo en esa semana: el costo irá sin fase hasta que se registre."))
            else:
                df_o, costo_o = D.tareo_trabajadores(t_pl, t_pl["Personal_Obra"], proy_op, dom_n, p_obra), D.costos_persona(t_pl["Personal_Obra"], proy_op, p_obra)
                hh_o = {r["Codigo"]: r for r in df_o.to_dict(orient="records")} if not df_o.empty else {}
                gente = {str(r["Codigo"]).strip(): r for r in df_per.to_dict(orient="records") if D.es_si(r.get("Activo", "Sí")) or str(r["Codigo"]).strip() in hh_o} if not df_per.empty else {}
                gente.update({k: {"Trabajador": k, "Categoria": ""} for k in hh_o if k not in gente})
                if gente:
                    base_n = pd.DataFrame([{"Codigo": k, "Obrero": str(q["Trabajador"]), "Categoria": str(q["Categoria"]), "HH_Asistencia": D.num(hh_o.get(k, {}).get("HH_Asistencia")), "HH_Tareadas": D.num(hh_o.get(k, {}).get("HH_Total")), "Costo_Estimado": round(D.num(hh_o.get(k, {}).get("HH_Total")) * costo_o.get(k, 0.0), 2), "Costo_Total": None} for k, q in gente.items()]).astype({"Costo_Total": "float64"})
                    st.caption("Puedes pegar la columna del costo desde Excel: los obreros salen en el orden de su código.")
                else:
                    st.info("Sin lista de obreros se registra el total de la semana y se reparte entre todas las horas tareadas.")
                    base_n = pd.DataFrame([{"Codigo": "", "Obrero": "Total de la semana", "Categoria": "", "HH_Asistencia": 0.0, "HH_Tareadas": round(float(th_s["_hh"].sum()), 1) if not th_s.empty else 0.0, "Costo_Estimado": round(float(th_s["_costo"].sum()), 2) if not th_s.empty else 0.0, "Costo_Total": None}]).astype({"Costo_Total": "float64"})
                ed_n = rejilla(base_n, {"Costo_Total": ("Costo total (S/)", "Remuneración más aportes, leyes sociales y provisiones.", True)}, key=f"pl_ed_{proy_op}_{dom_n}_{n_reg}", use_container_width=True, hide_index=True, disabled=["Codigo", "Obrero", "Categoria", "HH_Asistencia", "HH_Tareadas", "Costo_Estimado"],
                               column_config={"Obrero": st.column_config.TextColumn("Obrero", pinned=True), "Codigo": "Código", "Categoria": "Categoría", "HH_Asistencia": "HH asistencia", "HH_Tareadas": "HH tareadas", "Costo_Estimado": st.column_config.NumberColumn("Costo estimado (S/)", format="%.2f")})
                n1, n2 = st.columns(2)
                pago_n, est_n = n1.date_input("Fecha de pago", value=dom_n + timedelta(days=6), key=f"pl_pago_{dom_n}"), n2.selectbox("Estado", ["PAGADO", "POR PAGAR"], key="pl_est")
                if st.button("Guardar planilla de la semana", type="primary", key="btn_planilla"):
                    filas_n = [r for r in ed_n.to_dict(orient="records") if D.num(r["Costo_Total"]) > 0]
                    sin_costo = [r["Obrero"] for r in ed_n.to_dict(orient="records") if D.num(r["HH_Tareadas"]) > 0 and D.num(r["Costo_Total"]) <= 0]
                    if not filas_n: st.warning("Ingresa el costo total de cada obrero.")
                    elif sin_costo: st.warning(f"Falta el costo de {', '.join(sin_costo[:8])}{'…' if len(sin_costo) > 8 else ''}: tiene horas tareadas en esa semana. La planilla debe ir completa.")
                    else:
                        agregar_registros(libro, "Planilla_Semanal", [nuevo_pl({"Fecha": str(dom_n), "Proyecto": proy_op, "Tipo": "Obreros", "Codigo": r["Codigo"], "Trabajador": r["Obrero"] if r["Codigo"] else "", "Categoria": r["Categoria"], "Fase": "", "Trabajadores": 1 if r["Codigo"] else "", "HH_Pagadas": D.num(r["HH_Asistencia"]) or D.num(r["HH_Tareadas"]) or "", "Costo_Total": D.num(r["Costo_Total"]), "Fecha_Pago": str(pago_n), "Estado": est_n}, usuario_reg) for r in filas_n])
                        terminar(f"✅ Planilla de la semana guardada: S/ {sum(D.num(r['Costo_Total']) for r in filas_n):,.2f}.{cola_pl}")
        with t3:
            meta_s = D.del_proyecto(t_pl["Meta_Subfase"], proy_op)
            fases_ci = sorted(set(meta_s.loc[meta_s["Tipo"].astype(str).str.upper() == "CI", "Fase"].astype(str))) if not meta_s.empty else []
            if not fases_ci: st.info("Esta obra no tiene fases de gastos generales cargadas.")
            else:
                with st.form(f"form_staff_{n_reg}"):
                    s1, s2, s3 = st.columns(3)
                    s_mes, s_fase, s_car = s1.date_input("Fecha de pago", value=D.hoy(), max_value=D.hoy()), s2.selectbox("Fase", fases_ci), s3.text_input("Cargo", placeholder="Ej. Residente de obra")
                    s4, s5 = st.columns(2)
                    s_cos, s_com = s4.number_input("Costo total del mes (S/)", min_value=0.0, step=100.0), s5.text_input("Comentario")
                    if st.form_submit_button("Guardar staff"):
                        if s_cos <= 0 or not s_car.strip(): st.warning("Ingresa el cargo y su costo total.")
                        else:
                            agregar_registros(libro, "Planilla_Semanal", [nuevo_pl({"Fecha": str(s_mes), "Proyecto": proy_op, "Tipo": "Staff", "Categoria": s_car.strip(), "Fase": s_fase, "Costo_Total": s_cos, "Fecha_Pago": str(s_mes), "Estado": "PAGADO", "Comentario": s_com}, usuario_reg)])
                            terminar(f"✅ Staff registrado.{cola_pl}")
                staff = df_plan[D.columna(df_plan, "Tipo").map(D.norm) == "staff"] if not df_plan.empty else df_plan
                if not staff.empty: st.dataframe(tabla_visible(staff.tail(40), ["Fecha", "Fase", "Categoria", "Costo_Total", "Comentario", "Estado_Validacion"]), use_container_width=True, hide_index=True)
        with t4:
            st.markdown("Sirven para estimar el costo hasta que se carga la planilla de la semana. Los valores iniciales son una propuesta: cámbialos por los de tu planilla.")
            with st.form(f"form_hh_{proy_op}_{n_reg}"):
                h1, h2, h3 = st.columns(3)
                nv = {"COSTO_HH_OPERARIO": h1.number_input("Operario (S/ por HH)", min_value=0.0, value=D.num(p_obra["COSTO_HH_OPERARIO"]), step=0.5), "COSTO_HH_OFICIAL": h2.number_input("Oficial (S/ por HH)", min_value=0.0, value=D.num(p_obra["COSTO_HH_OFICIAL"]), step=0.5), "COSTO_HH_PEON": h3.number_input("Peón (S/ por HH)", min_value=0.0, value=D.num(p_obra["COSTO_HH_PEON"]), step=0.5)}
                h4, h5 = st.columns(2)
                nv.update({"JORNADA_LV": h4.number_input("Jornada de lunes a viernes (h)", min_value=0.0, max_value=12.0, value=D.num(p_obra["JORNADA_LV"]), step=0.5), "JORNADA_SAB": h5.number_input("Jornada del sábado (h)", min_value=0.0, max_value=12.0, value=D.num(p_obra["JORNADA_SAB"]), step=0.5)})
                if st.form_submit_button("Guardar costos y jornada"):
                    guardar_parametros(libro, proy_op, nv, usuario_reg)
                    terminar("✅ Costos por HH y jornada guardados.")

    # ---------------- LOGÍSTICA: PANEL ----------------
    elif pagina == "log_panel":
        st.markdown("### 📊 Panel Logística — Stocks, Costo Real y Resultado por Fase")
        proy_analisis = proyecto_global if proyecto_global in lista_todos_proyectos else st.selectbox("Proyecto", lista_todos_proyectos or ["Obra General"], index=idx_obra, key="panel_proy_sel")
        df_ro = calcular_ro_fases(libro, proy_analisis)
        if df_ro.empty: st.warning(f"`{proy_analisis}` no tiene fases cargadas. La PMO las carga con el formato PP en 'Cargar formatos SEM-PMO'.")
        else:
            fase_analisis = st.selectbox("Filtrar por Fase del plan vigente", ["Todas las fases (Consolidado)"] + df_ro["Fase"].astype(str).tolist(), key="panel_fase_sel")
            df_ro_v = df_ro if fase_analisis == "Todas las fases (Consolidado)" else df_ro[df_ro["Fase"].astype(str) == fase_analisis]
            meta_tot, venta_tot, costo_tot = df_ro_v["Meta"].sum(), df_ro_v["Venta"].sum(), df_ro_v["Costo_Real"].sum()
            t_log = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Insumos_Proyecto", "Inventario_Stock"]))
            df_stock = D.tabla_stock(t_log, proy_analisis)
            stock_val, criticos = (df_stock["Valorizado"].sum(), int((df_stock["Estado"] != "OK").sum())) if not df_stock.empty else (0.0, 0)
            ro_tot = venta_tot - costo_tot
            st.markdown(f'<div class="alm-kpi-grid"><div class="alm-kpi"><div class="alm-kpi-label">Costo Real Aprobado</div><div class="alm-kpi-val">S/ {costo_tot:,.2f}</div><div class="alm-kpi-sub">{f"{costo_tot / meta_tot * 100:.1f}% de la meta" if meta_tot > 0 else "Sin meta cargada"}</div></div><div class="alm-kpi"><div class="alm-kpi-label">Presupuesto Meta</div><div class="alm-kpi-val">S/ {meta_tot:,.2f}</div><div class="alm-kpi-sub">Sin IGV</div></div><div class="alm-kpi"><div class="alm-kpi-label">Resultado Operativo</div><div class="alm-kpi-val">{f"{ro_tot / venta_tot * 100:.1f}%" if venta_tot > 0 else "—"}</div><div class="alm-kpi-sub">{f"S/ {ro_tot:,.2f}" if venta_tot > 0 else "Falta cargar el presupuesto de venta"}</div></div><div class="alm-kpi"><div class="alm-kpi-label">Stock Valorizado</div><div class="alm-kpi-val">S/ {stock_val:,.2f}</div><div class="alm-kpi-sub">{criticos} materiales por revisar</div></div></div>', unsafe_allow_html=True)
            cg1, cg2 = st.columns(2)
            with cg1: render_barras_svg("🎯 Meta por Fase (S/)", [(str(r["Fase"]), float(r["Meta"])) for _, r in df_ro_v.sort_values("Meta", ascending=False).head(10).iterrows()], color=COLORES["verde"])
            with cg2: render_barras_svg("💸 Costo Real por Fase (S/)", [(str(r["Fase"]), float(r["Costo_Real"])) for _, r in df_ro_v.sort_values("Costo_Real", ascending=False).iterrows() if r["Costo_Real"] > 0], color=COLORES["azul"])
            cg3, cg4 = st.columns(2)
            with cg3: render_barras_svg("📦 Stock por Categoría (S/)", [(str(k) or "Sin categoría", float(v)) for k, v in df_stock.groupby("Categoria")["Valorizado"].sum().sort_values(ascending=False).items()] if not df_stock.empty else [], color=COLORES["azul"])
            with cg4:
                df_cs_p = D.del_proyecto(t_log["CS_Compras"], proy_analisis)
                render_barras_svg("📌 Requerimientos por Estado", list(df_cs_p["Estado"].astype(str).value_counts().to_dict().items()) if not df_cs_p.empty else [], color=COLORES["ambar"])
            st.dataframe(df_ro.drop(columns=["Orden"]), use_container_width=True, hide_index=True)
            df_plan = D.del_proyecto(t_log["Plan_Compras"], proy_analisis)
            if not df_plan.empty:
                df_plan["_f"] = df_plan["Fecha_Limite"].map(D.a_fecha)
                hechas = set(D.columna(D.solo_aprobados(df_cs_p), "Compra_Plan").astype(str)) if not df_cs_p.empty else set()
                prox = df_plan[df_plan["_f"].notna() & ~df_plan["Codigo"].isin(hechas)].sort_values("_f")
                prox = prox[prox["_f"] <= D.hoy() + timedelta(days=30)]
                st.markdown(f"#### 🛒 Compras del plan con fecha límite hasta el {D.hoy() + timedelta(days=30):%d/%m/%Y} y sin compra aprobada ({len(prox)})")
                if len(prox): st.dataframe(tabla_visible(prox, ["Codigo", "Compra", "Recurso", "Meta", "Primera_Necesidad", "Fecha_Limite", "Se_Registra_En"]), use_container_width=True, hide_index=True)

    # ---------------- LOGÍSTICA: COMPRAS ----------------
    elif pagina == "log_compras":
        st.markdown("### 📝 Requerimientos y Compras")
        proy_op = resolver_proyecto()
        t_cs = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        sub_cs = elegir_subfase(t_cs, proy_op, "cs_sub")
        df_plan = D.del_proyecto(t_cs["Plan_Compras"], proy_op)
        plan = {r["Codigo"]: r for r in df_plan.to_dict(orient="records")} if not df_plan.empty else {}
        cod_plan = st.selectbox("Compra o servicio del plan", ["Fuera del plan"] + list(plan), format_func=lambda c: c if c not in plan else f"{c} · {plan[c]['Compra']}" + (f" (meta S/ {D.num(plan[c]['Meta']):,.0f})" if ve_montos else ""), key=f"cs_plan_{proy_op}")
        pl = plan.get(cod_plan, {})
        a_almacen = str(pl.get("Se_Registra_En", "")).lower().startswith("kardex")
        with st.form(f"form_cs_{proy_op}_{cod_plan}_{n_reg}"):
            c1, c2, c3 = st.columns(3)
            c_fecha, c_cod, c_est = c1.date_input("Fecha", value=D.hoy(), max_value=D.hoy()), c2.text_input("Código Requerimiento", placeholder="Ej. REQ-001"), c3.selectbox("Estado", ["Pendiente", "Cotizado", "Aprobado", "Comprado", "Recibido"])
            c4, c5, c6 = st.columns([2.2, 1.2, 1.2])
            c_desc = c4.text_input("Descripción del material o servicio", value=str(pl.get("Compra", "")))
            recursos = ["MAT", "SC", "EQ", "MO"]
            c_rec = c5.selectbox("Recurso", recursos, index=recursos.index(pl["Recurso"]) if pl.get("Recurso") in recursos else 0, format_func=lambda r: dict(D.RECURSOS)[r])
            c_dest = c6.selectbox("Destino", ["Almacén", "Directo a obra", "Control de concreto"], index=2 if D.es_concreto(pl.get("Compra")) else (0 if a_almacen or not pl else 1))
            c7, c8, c9, c10 = st.columns(4)
            c_cant, c_unid = c7.number_input("Cantidad", min_value=0.0, value=1.0, step=1.0), c8.selectbox("Unidad", UNIDADES, index=UNIDADES.index("und"))
            c_mp, c_mr = c9.number_input("Monto presupuestado sin IGV (S/)", min_value=0.0, value=0.0, step=100.0), c10.number_input("Monto real sin IGV (S/)", min_value=0.0, value=0.0, step=100.0)
            c11, c12 = st.columns(2)
            c_prov, c_coment = c11.text_input("Proveedor"), c12.text_input("Comentario")
            st.caption("Lo comprado para almacén pasa a costo cuando sale en el kardex; lo directo a obra, cuando la compra está Comprada o Recibida y aprobada por la PMO; el concreto premezclado, con cada vaciado.")
            if st.form_submit_button("Guardar Registro"):
                if not sub_cs["Fase"]: st.warning("Elige la subfase.")
                elif not c_desc.strip(): st.warning("Ingresa la descripción.")
                elif c_est in ("Comprado", "Recibido") and c_mr <= 0: st.warning("Una compra hecha necesita su monto real sin IGV.")
                else:
                    agregar_registro(libro, "CS_Compras", registro_nuevo({"Fecha": str(c_fecha), "Proyecto": proy_op, "Fase": sub_cs["Fase"], "Subfase": sub_cs["Subfase"], "Codigo_Req": c_cod or f"REQ-{D.ahora():%y%m%d%H%M%S}", "Descripcion": c_desc, "Categoria": dict(D.RECURSOS)[c_rec], "Cantidad": c_cant, "Unidad": c_unid, "Monto_Presupuestado": c_mp, "Monto_Real": c_mr, "Estado": c_est, "Proveedor": c_prov, "Comentario": c_coment, "Compra_Plan": cod_plan if pl else "", "Recurso": c_rec, "Destino": c_dest}, usuario_reg))
                    terminar("✅ Requerimiento guardado. Queda pendiente de validación por la PMO.")
        df_cs = D.del_proyecto(t_cs["CS_Compras"], proy_op)
        if df_cs.empty: st.info("Sin compras registradas en esta obra.")
        else:
            st.dataframe(tabla_visible(D.con_subfase(df_cs.tail(30), t_cs, proy_op), ["Fecha", "Fase", "Subfase", "Codigo_Req", "Descripcion", "Recurso", "Destino", "Cantidad", "Unidad", "Estado", "Monto_Presupuestado", "Monto_Real", "Proveedor", "Estado_Validacion"]), use_container_width=True, hide_index=True)
            abiertas = {str(r["Codigo_Req"]) + f" · {r.get('Descripcion', '')} ({r.get('Estado', '')})": {**r, "_Fila": n} for n, r in df_cs.to_dict(orient="index").items() if str(r.get("Estado", "")).strip() in ("Pendiente", "Cotizado", "Aprobado") and D.norm(r.get("Estado_Validacion")) not in ("rechazado", "anulado")}
            if abiertas:
                with st.expander("Actualizar el estado de un requerimiento"):
                    sel_r = abiertas[st.selectbox("Requerimiento", list(abiertas), key="cs_act_sel")]
                    u1, u2, u3 = st.columns(3)
                    u_est, u_mr, u_prov = u1.selectbox("Nuevo estado", ["Cotizado", "Aprobado", "Comprado", "Recibido"], key="cs_act_est"), u2.number_input("Monto real sin IGV (S/)", min_value=0.0, value=D.num(sel_r.get("Monto_Real")), key=f"cs_act_mr_{sel_r['_Fila']}"), u3.text_input("Proveedor", value=str(sel_r.get("Proveedor", "") or ""), key=f"cs_act_pr_{sel_r['_Fila']}")
                    if st.button("Actualizar requerimiento", key="btn_cs_act"):
                        if u_est in ("Comprado", "Recibido") and u_mr <= 0: st.warning("Una compra hecha necesita su monto real sin IGV.")
                        else:
                            try: cambiar_registros(libro, "CS_Compras", [(sel_r, {"Estado": u_est, "Monto_Real": u_mr, "Proveedor": u_prov, "Estado_Validacion": "Pendiente", "Historial": D.sumar_historial(sel_r, f"Pasó a {u_est}", usuario_reg)})])
                            except ValueError as e: st.error(str(e))
                            else: terminar(f"✅ Requerimiento en estado {u_est}. Vuelve a quedar pendiente de validación.")

    # ---------------- LOGÍSTICA: STOCK ----------------
    elif pagina == "log_stock":
        st.markdown("### 📦 Inventario y Stock")
        st.markdown("El stock es el conteo registrado más las entradas y menos las salidas **aprobadas**. Para corregirlo, registra un *Ajuste* en Ingresos y salidas.")
        proy_op = proyecto_global if proyecto_global in lista_todos_proyectos else None
        t_st = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        df_st = D.tabla_stock(t_st, proy_op)
        if df_st.empty: st.info("Aún no hay stock. Se forma con las entradas del kardex cuando Residencia las aprueba.")
        else:
            c1, c2, c3 = st.columns(3)
            c1.metric("Materiales con movimiento", len(df_st)); c2.metric("Por revisar", int((df_st["Estado"] != "OK").sum()))
            if ve_montos: c3.metric("Stock valorizado", f"S/ {df_st['Valorizado'].sum():,.2f}")
            st.dataframe(tabla_visible(df_st if ve_montos else df_st.drop(columns=["Costo_Promedio", "Costo_Unitario", "Valorizado"], errors="ignore")), use_container_width=True, hide_index=True)
        df_ins = t_st["Insumos_Proyecto"] if not proy_op else D.del_proyecto(t_st["Insumos_Proyecto"], proy_op)
        if not df_ins.empty:
            st.markdown("#### Consumo contra el presupuesto")
            df_ins = df_ins.assign(Cantidad=D.cnum(df_ins, "Metrado"), Meta=D.cnum(df_ins, "Meta_Total"))
            g = df_ins.groupby(["Proyecto", "Codigo", "Material", "Unidad"], as_index=False)[["Cantidad", "Meta"]].sum()
            sal = {}
            for p in {str(x).strip() for x in df_ins["Proyecto"]}:
                for (_, c), q in D.consumo_materiales(t_st, p).items(): sal[(p.upper(), c)] = sal.get((p.upper(), c), 0.0) + q
            g["Consumido"] = [sal.get((str(p).strip().upper(), str(c).strip().upper()), 0.0) for p, c in zip(g["Proyecto"], g["Codigo"])]
            g["Saldo"] = g["Cantidad"] - g["Consumido"]
            st.dataframe(tabla_visible(sin_meta(g.sort_values("Meta", ascending=False))), use_container_width=True, hide_index=True)

    # ---------------- LOGÍSTICA: INGRESOS Y SALIDAS (KARDEX) ----------------
    elif pagina == "log_kardex":
        st.markdown("### 🔄 Ingresos y salidas de almacén")
        proy_op = resolver_proyecto()
        t_kx = leer_tablas(libro, tuple(D.HOJAS_TABLERO))
        df_ins, df_st, df_mov = D.del_proyecto(t_kx["Insumos_Proyecto"], proy_op), D.tabla_stock(t_kx, proy_op), D.del_proyecto(t_kx["CS_Movimientos"], proy_op)
        hay = D.stock_disponible(t_kx, proy_op)
        extras = st.session_state.setdefault("kx_extras", {}).setdefault(proy_op, {})
        # Catálogo: presupuesto, lo que ya se movió y lo agregado a mano. El premezclado va en Control de concreto.
        cat, con_sc = {}, st.session_state.get(f"kx_sc_{proy_op}", False)
        for r in (df_ins.to_dict(orient="records") if not df_ins.empty else []) + (df_mov.to_dict(orient="records") if not df_mov.empty else []) + (df_st.to_dict(orient="records") if not df_st.empty else []):
            c_ = str(r.get("Codigo", "")).strip().upper()
            if c_ and c_ != "VARIOS" and not D.es_concreto(r.get("Material")) and (con_sc or D.norm(r.get("Suministra")) != "subcontratista"): cat.setdefault(c_, {"Material": str(r.get("Material", "")), "Unidad": str(r.get("Unidad", ""))})
        cat.update({k: v for k, v in extras.items() if k not in cat})
        etq_m = {f"{c_} · {v['Material']} ({v['Unidad']})": c_ for c_, v in sorted(cat.items())}
        pone_precio = es_pmo or es_logistica or rol_norm in ("oficina_tecnica", "administracion")
        tabs_k = st.tabs(["📥 Ingreso", "📤 Salida a obra", "↩️ Devolución y ajuste", "📒 Movimientos"] + (["💲 Precios"] if pone_precio else []))

        with tabs_k[0]:
            i1, i2, i3, i4 = st.columns([1, 1.2, 1.6, 1.8])
            g_fecha, g_doc, g_prov = i1.date_input("Fecha", value=D.hoy(), max_value=D.hoy(), key=f"in_f_{n_reg}"), i2.text_input("Guía o factura", key=f"in_d_{n_reg}"), i3.text_input("Proveedor", key=f"in_p_{n_reg}")
            df_oc = D.del_proyecto(t_kx["CS_Compras"], proy_op)
            ocs = {str(r["Codigo_Req"]): r for r in df_oc.to_dict(orient="records") if D.norm(r.get("Estado")) in ("aprobado", "comprado", "recibido") and D.norm(r.get("Destino")).startswith("almacen")} if not df_oc.empty else {}
            g_oc = i4.selectbox("Compra que se recibe", [""] + list(ocs), format_func=lambda c_: f"{c_} · {ocs[c_].get('Descripcion', '')}" if c_ else "Sin compra asociada", key=f"in_o_{n_reg}")
            ed_in = rejilla(pd.DataFrame({"Material": pd.Series([None] * 4, dtype="object"), "Cantidad": pd.Series([None] * 4, dtype="float64"), "Precio": pd.Series([None] * 4, dtype="float64")}), {"Cantidad": ("Cantidad", "", False), "Precio": ("Precio unitario sin IGV (S/)", "Si la guía no lo trae, déjalo vacío: lo completa Logística o la PMO en Precios.", True)}, key=f"in_ed_{proy_op}_{len(extras)}_{con_sc}_{n_reg}", num_rows="dynamic", use_container_width=True, hide_index=True,
                                   column_config={"Material": st.column_config.SelectboxColumn("Material", options=list(etq_m), width="large")})
            st.caption("Abre la celda Material y escribe parte del nombre para buscarlo. Para agregar más líneas, usa la última fila.")
            with st.expander("¿El material no está en la lista?"):
                st.checkbox("Mostrar también los materiales que, según el presupuesto, pone el subcontratista", key=f"kx_sc_{proy_op}")
                x1, x2, x3, x4 = st.columns([1, 2.4, 1, 1])
                n_cod, n_mat, n_und = x1.text_input("Código", key=f"nx_c_{len(extras)}"), x2.text_input("Descripción", key=f"nx_m_{len(extras)}"), x3.selectbox("Unidad", UNIDADES, key=f"nx_u_{len(extras)}")
                x4.markdown('<div style="height:28px"></div>', unsafe_allow_html=True)
                if x4.button("Agregar", key="btn_nx", use_container_width=True):
                    if not n_mat.strip(): st.warning("Escribe la descripción.")
                    elif D.es_concreto(n_mat): st.warning("El concreto premezclado se registra en Control de concreto.")
                    else:
                        cod_n = n_cod.strip().upper() or f"MX-{sum(k.startswith('MX-') for k in cat) + 1:03d}"
                        if cod_n in cat: st.warning(f"El código {cod_n} ya existe: {cat[cod_n]['Material']}.")
                        else: extras[cod_n] = {"Material": n_mat.strip(), "Unidad": n_und}; st.rerun()
            if st.button("Registrar ingreso", type="primary", key="btn_ingreso"):
                lin = [(etq_m[r["Material"]], D.num(r["Cantidad"]), D.num(r["Precio"])) for r in ed_in.to_dict(orient="records") if r["Material"] in etq_m]
                if not g_doc.strip(): st.warning("Ingresa la guía o factura.")
                elif not lin or any(q <= 0 for _, q, _ in lin): st.warning("Elige al menos un material y su cantidad.")
                else:
                    agregar_registros(libro, "CS_Movimientos", [registro_nuevo({"Fecha": f"{g_fecha} {D.ahora():%H:%M}", "Proyecto": proy_op, "Fase": "", "Codigo": c_, "Material": cat[c_]["Material"], "Tipo_Movimiento": "Entrada", "Cantidad": q, "Unidad": cat[c_]["Unidad"], "Costo_Unitario": u or "", "Costo_Total": round(q * u, 2) if u else "", "Proyecto_Destino": proy_op, "Documento_Ref": g_doc.strip(),
                                                                                      "Responsable": str(nombre_actual), "Proveedor": g_prov, "Codigo_Req": g_oc}, usuario_reg) for c_, q, u in lin])
                    sin_p = sum(u <= 0 for _, _, u in lin)
                    terminar(f"✅ Ingreso {g_doc.strip()} registrado: {cuantos(len(lin), 'material', 'es')}." + (f" {cuantos(sin_p, 'material', 'es')} sin precio por completar." if sin_p else "") + " Residencia lo valida.")

        with tabs_k[1]:
            con_stock = {k: c_ for k, c_ in etq_m.items() if hay.get(c_, 0) > 0}
            if not con_stock: st.info("No hay materiales con stock para entregar. Registra primero el ingreso.")
            else:
                s1, s2, s3, s4 = st.columns([1, 1, 1.6, 1.6])
                n_vale = 1 + (D.columna(df_mov, "Documento_Ref").astype(str).str.match(r"^V-\d+").pipe(lambda m_: df_mov.loc[m_, "Documento_Ref"].astype(str).str.extract(r"^V-(\d+)")[0].astype(int).max()) if not df_mov.empty and D.columna(df_mov, "Documento_Ref").astype(str).str.match(r"^V-\d+").any() else 0)
                v_fecha, v_vale = s1.date_input("Fecha", value=D.hoy(), max_value=D.hoy(), key=f"sa_f_{n_reg}"), s2.text_input("Vale", value=f"V-{int(n_vale):04d}", key=f"sa_v_{proy_op}_{n_reg}")
                sub_k = elegir_subfase(t_kx, proy_op, "sa_sub", s3, titulo="Subfase que lo usa"); v_fase = sub_k["Fase"]
                df_pk = D.avance_partidas(t_kx, proy_op)
                pk = {r["Item"]: r["Partida"] for r in df_pk[df_pk["Subfase"] == sub_k["Subfase"]].to_dict(orient="records")} if not df_pk.empty and sub_k["Subfase"] else {}
                v_item = s4.selectbox("Partida (opcional)", [""] + list(pk), format_func=lambda i: f"{i} · {pk[i]}" if i else "Toda la subfase", key=f"sa_item_{proy_op}_{sub_k['Subfase']}")
                v_quien = st.text_input("Quién retira el material", key=f"sa_q_{n_reg}")
                etq_s = {f"{k} — hay {hay[c_]:g}": c_ for k, c_ in con_stock.items()}
                ed_sa = rejilla(pd.DataFrame({"Material": pd.Series([None] * 4, dtype="object"), "Cantidad": pd.Series([None] * 4, dtype="float64")}), {"Cantidad": ("Cantidad", "", False)}, key=f"sa_ed_{proy_op}_{n_reg}", num_rows="dynamic", use_container_width=True, hide_index=True,
                                       column_config={"Material": st.column_config.SelectboxColumn("Material y stock disponible", options=list(etq_s), width="large")})
                st.caption("El costo sale solo: es el precio promedio del almacén. La salida pasa al RO de la fase cuando Residencia la aprueba.")
                if st.button("Registrar salida", type="primary", key="btn_salida"):
                    lin, pide = [(etq_s[r["Material"]], D.num(r["Cantidad"])) for r in ed_sa.to_dict(orient="records") if r["Material"] in etq_s], {}
                    for c_, q in lin: pide[c_] = pide.get(c_, 0.0) + q
                    falta = [f"{cat[c_]['Material']}: pides {q:g} y hay {hay[c_]:g} {cat[c_]['Unidad']}" for c_, q in pide.items() if q > hay[c_] + 1e-9]
                    if not v_fase: st.warning("Elige la subfase que usa el material.")
                    elif not lin or any(q <= 0 for _, q in lin): st.warning("Elige al menos un material y su cantidad.")
                    elif not v_vale.strip() or not v_quien.strip(): st.warning("Ingresa el número de vale y quién retira.")
                    elif falta: st.error("No alcanza el stock. " + "; ".join(falta) + ".")
                    else:
                        agregar_registros(libro, "CS_Movimientos", [registro_nuevo({"Fecha": f"{v_fecha} {D.ahora():%H:%M}", "Proyecto": proy_op, "Fase": v_fase, "Subfase": sub_k["Subfase"], "Codigo": c_, "Material": cat[c_]["Material"], "Tipo_Movimiento": "Salida", "Cantidad": q, "Unidad": cat[c_]["Unidad"], "Costo_Unitario": "", "Costo_Total": "", "Proyecto_Destino": proy_op, "Documento_Ref": v_vale.strip(),
                                                                                          "Responsable": v_quien.strip(), "Codigo_Partida": v_item, "Partida": pk.get(v_item, "")}, usuario_reg) for c_, q in pide.items()])
                        previsto = {}
                        for f_, c_, q in zip(df_ins["Fase"], df_ins["Codigo"], D.cnum(df_ins, "Metrado")) if not df_ins.empty else []:
                            if str(f_) == v_fase: previsto[str(c_).strip().upper()] = previsto.get(str(c_).strip().upper(), 0.0) + q
                        usado = D.consumo_materiales(D.con_pendientes(t_kx), proy_op)
                        pasa = [f"{cat[c_]['Material']} ({(usado.get((v_fase, c_), 0) + q):g} de {previsto[c_]:g} {cat[c_]['Unidad']})" for c_, q in pide.items() if previsto.get(c_, 0) > 0 and usado.get((v_fase, c_), 0) + q > previsto[c_]]
                        terminar(f"✅ Salida {v_vale.strip()} registrada: {cuantos(len(pide), 'material', 'es')} para {sub_k['Subfase'] or v_fase}. Residencia la valida." + (f" ⚠️ Pasa lo previsto en el presupuesto de la fase: {'; '.join(pasa)}." if pasa else ""))

        with tabs_k[2]:
            m_tipo = st.radio("Movimiento", ["Devolución", "Ajuste"], horizontal=True, key="dv_tipo", help="Devolución: material que vuelve de obra al almacén. Ajuste: el stock queda en la cantidad contada.")
            with st.form(f"form_dv_{proy_op}_{m_tipo}_{n_reg}"):
                m1, m2, m3 = st.columns([2.4, 1, 1])
                d_mat, d_cant, d_fecha = m1.selectbox("Material", [""] + list(etq_m), format_func=lambda k: k or "Elige el material"), m2.number_input("Cantidad que vuelve" if m_tipo == "Devolución" else "Cantidad contada", min_value=0.0), m3.date_input("Fecha", value=D.hoy(), max_value=D.hoy())
                m4, m5 = st.columns(2)
                sub_d, d_obs = elegir_subfase(t_kx, proy_op, f"dv_sub_{n_reg}", m4, titulo="Subfase que lo devuelve") if m_tipo == "Devolución" else {"Subfase": "", "Fase": ""}, m5.text_input("Motivo")
                if st.form_submit_button("Registrar"):
                    if not d_mat: st.warning("Elige el material.")
                    elif m_tipo == "Devolución" and not sub_d["Fase"]: st.warning("Elige la subfase que lo devuelve.")
                    elif d_cant <= 0 and m_tipo == "Devolución": st.warning("Ingresa la cantidad.")
                    elif not d_obs.strip(): st.warning("Escribe el motivo.")
                    else:
                        c_ = etq_m[d_mat]
                        agregar_registros(libro, "CS_Movimientos", [registro_nuevo({"Fecha": f"{d_fecha} {D.ahora():%H:%M}", "Proyecto": proy_op, "Fase": sub_d["Fase"], "Subfase": sub_d["Subfase"], "Codigo": c_, "Material": cat[c_]["Material"], "Tipo_Movimiento": m_tipo, "Cantidad": d_cant, "Unidad": cat[c_]["Unidad"], "Costo_Unitario": "", "Costo_Total": "", "Proyecto_Destino": proy_op, "Responsable": str(nombre_actual), "Observacion": d_obs}, usuario_reg)])
                        terminar(f"✅ {m_tipo} registrada. Residencia la valida." if m_tipo == "Devolución" else "✅ Ajuste registrado. Residencia lo valida.")

        with tabs_k[3]:
            if df_mov.empty: st.info("Sin movimientos registrados en esta obra.")
            else:
                f1, f2 = st.columns(2)
                tipo_f, est_f = f1.selectbox("Tipo", ["Todos", "Entrada", "Salida", "Devolución", "Ajuste"], key="kx_tf"), f2.selectbox("Estado", ["Todos", "Pendiente", "Aprobado", "Observado", "Rechazado"], key="kx_ef")
                vm = df_mov[((D.columna(df_mov, "Tipo_Movimiento").astype(str) == tipo_f) | (tipo_f == "Todos")) & ((D.estado_validacion(df_mov) == est_f) | (est_f == "Todos"))]
                cols_m = ["Fecha", "Tipo_Movimiento", "Documento_Ref", "Codigo", "Material", "Cantidad", "Unidad", "Fase", "Subfase", "Partida", "Responsable", "Proveedor"] + (["Costo_Unitario", "Costo_Total"] if ve_montos else []) + ["Estado_Validacion", "Comentario_Validacion"]
                vm = D.con_subfase(vm, t_kx, proy_op)
                st.dataframe(tabla_visible(vm[::-1].head(200), cols_m), use_container_width=True, hide_index=True)
                st.download_button("⬇️ Descargar kardex (CSV)", data=vm[[c_ for c_ in cols_m if c_ in vm.columns]].to_csv(index=False).encode("utf-8-sig"), file_name=f"kardex_{proy_op.replace(' ', '_')}.csv", mime="text/csv", key="dl_kx")

        if pone_precio:
            with tabs_k[4]:
                ent = D.solo_aprobados(D.del_proyecto(D.con_pendientes(t_kx)["CS_Movimientos"], proy_op))
                if not ent.empty: ent = ent[D.columna(ent, "Tipo_Movimiento").map(D.norm).str.contains("entrada") & (D.cnum(ent, "Costo_Unitario") <= 0)]
                cods = sorted({str(c_).strip().upper() for c_ in D.columna(ent, "Codigo")}) if not ent.empty else []
                ref_p, P_ = D.precios_ref(t_kx), proy_op.strip().upper()
                if not cods: st.success("Todos los ingresos tienen precio.")
                else:
                    sin_pr = sum(ref_p.get((P_, c_), (0, ""))[1] != "Precio vigente" for c_ in cods)
                    if sin_pr: st.markdown(f"**{cuantos(sin_pr, 'material', 'es')}** sin precio de compra. Mientras no lo pongas, sus salidas pasan al RO con el precio meta.")
                    else: st.markdown("Todos tienen su precio de compra. Puedes corregirlo aquí.")
                    meta_u = {str(c_).strip().upper(): D.num(u) for c_, u in zip(df_ins["Codigo"], df_ins["Meta_Unidad"])} if not df_ins.empty else {}
                    base_v = pd.DataFrame([{"Codigo": c_, "Material": cat.get(c_, {}).get("Material", ""), "Unidad": cat.get(c_, {}).get("Unidad", ""), **({"Precio_Meta": meta_u.get(c_)} if ve_montos else {}), "Precio_Vigente": ref_p[(P_, c_)][0] if ref_p.get((P_, c_), (0, ""))[1] == "Precio vigente" else None} for c_ in cods])
                    base_v["Precio_Vigente"] = base_v["Precio_Vigente"].astype(float)
                    ed_v = rejilla(base_v, {"Precio_Vigente": ("Precio de compra sin IGV (S/)", "", True)}, key=f"kx_pr_{proy_op}_{n_reg}", use_container_width=True, hide_index=True, disabled=["Codigo", "Material", "Unidad", "Precio_Meta"])
                    if st.button("Guardar precios", type="primary", key="btn_precios"):
                        guardar_parametros(libro, proy_op, {f"PRECIO:{r['Codigo']}": D.num(r["Precio_Vigente"]) or "" for r in ed_v.to_dict(orient="records")}, usuario_reg)
                        terminar("✅ Precios guardados. El costo de esas salidas ya usa el precio de compra.")

    # ---------------- RESULTADO OPERATIVO (RO) ----------------
    elif pagina == "ro_obra":
        st.markdown("### 📈 Resultado Operativo (RO)")
        if not (es_pmo or es_residencia or rol_norm == "oficina_tecnica"): st.error("⛔ Esta pantalla es del Residente, Oficina Técnica, la PMO y Gerencia."); st.stop()
        proy_op = resolver_proyecto()
        f_ro = st.date_input("Corte", value=D.hoy(), max_value=D.hoy(), key="ro_corte")
        t_ro, tb_ro = leer_tablas(libro, tuple(D.HOJAS_TABLERO)), datos_tablero(libro, f_ro)
        ro = D.resultado_operativo(t_ro, proy_op, tb_ro, f_ro)
        if not ro: st.warning(f"`{proy_op}` no tiene presupuesto meta cargado.")
        else:
            k, s_ = ro["kpi"], lambda v: "—" if v is None else f"S/ {v:,.0f}"
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Meta vigente", s_(k["meta_vigente"])); r2.metric(f"Costo real aprobado ({k.get('costo_real', 0.0) / k['meta_vigente'] * 100:.1f} % de la meta)", s_(k.get("costo_real", 0.0)))
            r3.metric("Costo proyectado", s_(k["eac"])); r4.metric("Variación contra la meta", s_(k["meta_vigente"] - k["eac"]), "ahorro" if k["meta_vigente"] >= k["eac"] else "-sobrecosto")
            num_ro = lambda df, pct=(): df.style.format({c_: (lambda v, q=c_: "" if pd.isna(v) else (f"{v:,.2f}" if q == "CPI" else (f"{v:.1f}" if q in pct else f"{v:,.0f}"))) for c_ in df.columns if pd.api.types.is_numeric_dtype(df[c_])})
            st.markdown("#### De dónde viene el costo"); st.dataframe(num_ro(ro["origen"]), use_container_width=True, hide_index=True)
            if ro["origen"]["Por_Validar"].abs().sum() > 1: st.warning(f"⏳ Hay S/ {ro['origen']['Por_Validar'].sum():,.0f} registrados que todavía no se validan y no están en el resultado.")
            st.markdown("#### Por recurso"); st.dataframe(num_ro(ro["resumen"]), use_container_width=True, hide_index=True, height=38 + 35 * len(ro["resumen"]))
            notas = ["Variación positiva es ahorro. Las valorizaciones de subcontratos vienen del formato SC sin fecha: se muestran en el acumulado anterior."]
            if not k.get("venta"): notas.append("Falta el presupuesto de venta: por eso no hay margen ni resultado pendiente.")
            if ro["traslado"] > 1: notas.append(f"S/ {ro['traslado']:,.0f} de la meta de subcontratos se muestran como mano de obra propia, por la parte que el avance aprobado marca in house.")
            st.caption(" ".join(notas))
            st.markdown("#### Por fase"); st.dataframe(num_ro(ro["fases"], ("Avance_Pct",)), use_container_width=True, hide_index=True)
            st.download_button("⬇️ Descargar RO (CSV)", data=(ro["resumen"].to_csv(index=False) + "\n" + ro["fases"].to_csv(index=False) + "\n" + ro["origen"].to_csv(index=False)).encode("utf-8-sig"), file_name=f"RO_{proy_op.replace(' ', '_')}_{f_ro}.csv", mime="text/csv", key="dl_ro")
            for a in [x for x in tb_ro["avisos"] if x.startswith(k["nombre"] + ":")]: st.caption("⚠️ " + a)

    # ---------------- FLUJO DE CAJA ----------------
    elif pagina == "flujo_caja" and es_pmo:
        st.markdown("### 💵 Flujo de Caja")
        proy_op = resolver_proyecto()
        t_fc, tb_fc = leer_tablas(libro, tuple(D.HOJAS_TABLERO)), datos_tablero(libro, D.hoy())
        p_obra = D.parametros(t_fc, proy_op)
        k = next((x for x in tb_fc["datos"]["kpis"] if x["nombre"].strip().lower() == proy_op.strip().lower()), {})
        fl, dt = ([x for x in tb_fc["datos"][q] if x["proyecto"] == k.get("proyecto")] for q in ("flujo", "flujo_detalle"))
        fin_f = next((n for n in range(len(fl) - 1, -1, -1) if abs(fl[n]["entra"]) >= 1 or abs(fl[n]["sale"]) >= 1), -1)
        fl = fl[:fin_f + 1]
        f1_, f2_, f3_ = st.tabs(["📊 Flujo mensual", "💰 Registrar caja", "⚙️ Condiciones"])
        MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"]
        nm = lambda m_: f"{MES[int(m_[5:7]) - 1]}-{m_[2:4]}"
        with f1_:
            if not fl: st.info("Esta obra no tiene meta ni línea base cargadas: no se puede proyectar su caja.")
            else:
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Entra en total", f"S/ {sum(x['entra'] for x in fl):,.0f}"); c2.metric("Sale en total", f"S/ {sum(x['sale'] for x in fl):,.0f}")
                c3.metric("Saldo al mes actual", f"S/ {k.get('caja_corte', 0.0):,.0f}"); c4.metric("Mayor necesidad de caja" + (f" ({nm(k['mes_exposicion'])})" if k.get("mes_exposicion") else ""), f"S/ {-k.get('exposicion_max', 0.0) or 0:,.0f}")
                for a in [x for x in tb_fc["avisos"] if x.startswith(k["nombre"] + ":") and ("flujo" in x or "avance" in x)]: st.warning(a)
                g1, g2 = st.columns(2)
                with g1: render_barras_svg("💸 Lo que hay que pagar cada mes (S/)", [(nm(x["mes"]) + ("" if x["tipo"] == "Real" else " · proyectado"), x["sale"]) for x in fl if x["sale"] >= 1], color=COLORES["rojo"], dec=0)
                with g2: render_barras_svg("🕳️ Dinero que falta acumulado (S/)", [(nm(x["mes"]), -x["saldo"]) for x in fl if x["saldo"] < 0], color=COLORES["ambar"], dec=0)
                orden = [c_ for c_ in D.CONCEPTOS_CAJA if any(x["concepto"] == c_ for x in dt)]
                val = {(x["concepto"], x["mes"]): x["monto"] for x in dt}
                tabla_f = [{"Concepto": c_, **{nm(x["mes"]): val.get((c_, x["mes"]), 0.0) for x in fl}, "Total": sum(val.get((c_, x["mes"]), 0.0) for x in fl)} for c_ in orden]
                for etq, q in (("FLUJO DEL MES", "flujo"), ("SALDO ACUMULADO", "saldo")): tabla_f.append({"Concepto": etq, **{nm(x["mes"]): x[q] for x in fl}, "Total": sum(x["flujo"] for x in fl) if q == "flujo" else fl[-1]["saldo"]})
                df_fl = pd.DataFrame(tabla_f)
                st.dataframe(df_fl.style.format({c_: lambda v: f"{round(v):,}" for c_ in df_fl.columns if c_ != "Concepto"}), use_container_width=True, hide_index=True, column_config={"Concepto": st.column_config.TextColumn("Concepto", pinned=True)}, height=52 + 35 * len(df_fl))
                st.caption("Hasta el mes actual se usa la caja registrada o, si no hay, el costo aprobado en su fecha de pago. Después, lo que falta gastar de la meta según la línea base y los plazos de pago. Compras, subcontratos y gastos generales llevan IGV; la planilla no.")
                st.download_button("⬇️ Descargar flujo de caja (CSV)", data=df_fl.to_csv(index=False).encode("utf-8-sig"), file_name=f"flujo_caja_{proy_op.replace(' ', '_')}.csv", mime="text/csv", key="dl_fc")
        with f2_:
            tp_c = st.radio("Tipo", ["Sale", "Entra"], horizontal=True, key="fc_tipo", format_func=lambda x: "Pago (sale)" if x == "Sale" else "Ingreso (entra)")
            with st.form(f"form_fc_{tp_c}_{n_reg}"):
                a1, a2, a3 = st.columns(3)
                x_f, x_c, x_m = a1.date_input("Fecha", value=D.hoy(), max_value=D.hoy() if tp_c == "Sale" else None), a2.selectbox("Concepto", D.CAJA_SALE if tp_c == "Sale" else ["Aportes y desembolsos"] + D.CAJA_ENTRA[:3]), a3.number_input("Monto con IGV (S/)", min_value=0.0, step=100.0)
                a4, a5 = st.columns(2)
                x_d, x_o = a4.text_input("Documento"), a5.text_input("Comentario")
                st.caption("Registra el total pagado por concepto en el mes: reemplaza a lo estimado, y lo que falte pasa al mes siguiente." if tp_c == "Sale" else "Un aporte o desembolso con fecha futura queda como programado y ya cuenta en la proyección.")
                if st.form_submit_button("Guardar movimiento de caja"):
                    if x_m <= 0: st.warning("Ingresa el monto.")
                    elif x_f > D.hoy() and x_c != "Aportes y desembolsos": st.warning("Solo los aportes y desembolsos se pueden programar a futuro.")
                    else:
                        agregar_registros(libro, "Flujo_Movimientos", [registro_aprobado({"Fecha": str(x_f), "Proyecto": proy_op, "Tipo": tp_c, "Concepto": x_c, "Monto": x_m, "Documento": x_d, "Comentario": x_o}, usuario_reg)])
                        terminar("✅ Movimiento de caja guardado.")
            df_mc = D.del_proyecto(t_fc["Flujo_Movimientos"], proy_op)
            if df_mc.empty: st.info("Sin movimientos de caja registrados: los meses pasados se estiman con el costo aprobado.")
            else: st.dataframe(tabla_visible(df_mc[::-1].head(100), ["Fecha", "Tipo", "Concepto", "Monto", "Documento", "Comentario", "Registrado_Por"]), use_container_width=True, hide_index=True)
        with f3_:
            with st.form(f"form_cond_{proy_op}_{n_reg}"):
                pn, nv = lambda q: D.num(p_obra[q]), {}
                st.markdown("**Plazos de pago (días)**")
                a = st.columns(4)
                nv["DIAS_MAT"], nv["DIAS_SC"], nv["DIAS_GG"], nv["CAJA_INICIAL"] = a[0].number_input("Materiales", 0, 180, int(pn("DIAS_MAT")), 5), a[1].number_input("Subcontratos y equipos", 0, 180, int(pn("DIAS_SC")), 5), a[2].number_input("Gastos generales", 0, 180, int(pn("DIAS_GG")), 5), a[3].number_input("Caja inicial (S/)", value=pn("CAJA_INICIAL"), step=1000.0)
                st.markdown("**Cobro de la venta** (se usa cuando la obra tenga su presupuesto de venta)")
                a = st.columns(4)
                nv["ADELANTO_PCT"], f_adel, nv["TRAMO1_PCT"], nv["TRAMO1_DIAS"] = a[0].number_input("Adelanto (%)", 0.0, 50.0, pn("ADELANTO_PCT"), 1.0), a[1].date_input("Fecha del adelanto", value=D.a_fecha(p_obra["FECHA_ADELANTO"])), a[2].number_input("Primer tramo (%)", 0.0, 100.0, pn("TRAMO1_PCT"), 5.0), a[3].number_input("Primer tramo (días)", 0, 180, int(pn("TRAMO1_DIAS")), 5)
                a = st.columns(4)
                nv["TRAMO2_DIAS"], nv["GARANTIA_PCT"], nv["GARANTIA_MESES"], nv["DETRACCION_PCT"] = a[0].number_input("Segundo tramo (días)", 0, 180, int(pn("TRAMO2_DIAS")), 5), a[1].number_input("Fondo de garantía (%)", 0.0, 20.0, pn("GARANTIA_PCT"), 1.0), a[2].number_input("Meses para devolverlo", 0, 24, int(pn("GARANTIA_MESES")), 1), a[3].number_input("Detracción (%)", 0.0, 15.0, pn("DETRACCION_PCT"), 1.0)
                a = st.columns(4)
                nv["FACTORING"], nv["FACTORING_COSTO"] = "SÍ" if a[0].checkbox("Cobrar con factoring", value=D.es_si(p_obra["FACTORING"])) else "NO", a[1].number_input("Factoring (% al mes)", 0.0, 10.0, pn("FACTORING_COSTO"), 0.1)
                nv["GARANTIA_FIANZA"], nv["FIEL_PCT"] = "SÍ" if a[2].checkbox("Fondo de garantía con carta fianza", value=D.es_si(p_obra["GARANTIA_FIANZA"])) else "NO", a[3].number_input("Carta de fiel cumplimiento (%)", 0.0, 30.0, pn("FIEL_PCT"), 1.0)
                if st.form_submit_button("Guardar condiciones"):
                    guardar_parametros(libro, proy_op, {**nv, "FECHA_ADELANTO": str(f_adel) if f_adel else ""}, usuario_reg)
                    terminar("✅ Condiciones del flujo de caja guardadas.")

    # ---------------- LOGÍSTICA: RECEPCIÓN ----------------
    elif pagina == "log_recepcion":
        st.markdown("### ✅ Recepción y Control de Calidad")
        proy_op = resolver_proyecto()
        t_re = leer_tablas(libro, ("CS_Recepciones", "CS_Compras", "Meta_Subfase", "Partidas_Proyecto"))
        df_cs, df_rec = D.del_proyecto(t_re["CS_Compras"], proy_op), D.del_proyecto(t_re["CS_Recepciones"], proy_op)
        reqs = {str(r["Codigo_Req"]): r for r in df_cs.to_dict(orient="records")} if not df_cs.empty else {}
        r_req = st.selectbox("Requerimiento", ["Sin requerimiento"] + list(reqs), format_func=lambda c: c if c not in reqs else f"{c} · {reqs[c].get('Descripcion', '')}", key=f"re_req_{proy_op}")
        rq = reqs.get(r_req, {})
        sub_re = elegir_subfase(t_re, proy_op, "re_sub", valor=str(rq.get("Subfase", "") or "").strip())
        with st.form(f"form_recepcion_{proy_op}_{r_req}_{n_reg}"):
            r1, r2 = st.columns(2)
            r_fecha, r_guia = r1.date_input("Fecha Recepción", value=D.hoy(), max_value=D.hoy()), r2.text_input("Guía / Factura")
            r4, r5, r6, r7 = st.columns([2.2, 1.2, 1.2, 1.2])
            r_mat, r_ped, r_rec, r_conf = r4.text_input("Material / Descripción", value=str(rq.get("Descripcion", ""))), r5.number_input("Cant. Pedida", min_value=0.0, value=D.num(rq.get("Cantidad")), step=1.0), r6.number_input("Cant. Recibida", min_value=0.0, value=0.0, step=1.0), r7.selectbox("Conformidad", ["Conforme", "Observado", "Rechazado"])
            r8, r9 = st.columns(2)
            r_resp, r_obs = r8.text_input("Responsable", value=str(nombre_actual)), r9.text_input("Observación")
            if st.form_submit_button("Guardar Recepción"):
                if not sub_re["Fase"]: st.warning("Elige la subfase.")
                elif not r_mat.strip(): st.warning("Ingresa el material recibido.")
                elif not r_guia.strip(): st.warning("Ingresa la guía o factura.")
                elif r_conf != "Conforme" and not r_obs.strip(): st.warning("Explica en Observación por qué no es conforme.")
                else:
                    agregar_registro(libro, "CS_Recepciones", registro_nuevo({"Fecha": str(r_fecha), "Proyecto": proy_op, "Fase": sub_re["Fase"], "Subfase": sub_re["Subfase"], "Codigo_Req": r_req if rq else "", "Material": r_mat, "Cant_Pedida": r_ped, "Cant_Recibida": r_rec, "Conformidad": r_conf, "Guia_Factura": r_guia, "Responsable": r_resp, "Observacion": r_obs}, usuario_reg))
                    terminar("✅ Recepción registrada. Queda pendiente de validación. Recuerda registrar la entrada en el kardex.")
        if df_rec.empty: st.info("Sin recepciones registradas en esta obra.")
        else: st.dataframe(tabla_visible(D.con_subfase(df_rec.tail(30), t_re, proy_op)), use_container_width=True, hide_index=True)

    # ---------------- LOGÍSTICA: REPORTES ----------------
    elif pagina == "log_reportes":
        st.markdown("### 📑 Reportes y Exportación (CSV / Excel)")
        proy_op = proyecto_global if proyecto_global in lista_todos_proyectos else st.selectbox("Proyecto", lista_todos_proyectos or ["Obra General"], index=idx_obra, key="rep_proy_sel")
        t_rep = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["CS_Recepciones", "Insumos_Proyecto", "Inventario_Stock"]))
        REPORTES = {"1. Meta y costo real por fase": lambda: calcular_ro_fases(libro, proy_op), "2. Requerimientos y Compras (CS)": lambda: D.del_proyecto(t_rep["CS_Compras"], proy_op), "3. Inventario y Stock Valorizado": lambda: D.tabla_stock(t_rep, proy_op), "4. Movimientos / Kardex": lambda: D.del_proyecto(t_rep["CS_Movimientos"], proy_op),
                    "5. Recepciones y Calidad": lambda: D.del_proyecto(t_rep["CS_Recepciones"], proy_op), "6. Insumos del presupuesto": lambda: D.del_proyecto(t_rep["Insumos_Proyecto"], proy_op), "7. Plan de compras": lambda: D.del_proyecto(t_rep["Plan_Compras"], proy_op), "8. Paquetes de subcontratos": lambda: D.del_proyecto(t_rep["Paquetes_SC"], proy_op)}
        tipo_reporte = st.selectbox("Selecciona el reporte a descargar", list(REPORTES))
        df_exp = REPORTES[tipo_reporte]()
        if df_exp.empty: st.info("No hay datos disponibles para el reporte seleccionado.")
        else:
            st.dataframe(tabla_visible(df_exp), use_container_width=True, hide_index=True)
            st.download_button("⬇️ Descargar reporte en CSV (Excel compatible)", data=df_exp.to_csv(index=False).encode("utf-8-sig"), file_name=f"reporte_{tipo_reporte[:1]}_{proy_op.replace(' ', '_')}.csv", mime="text/csv", use_container_width=True)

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
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": hoja_destino, "Modo": modo, "Filas": filas_proc, "Estado": "OK"})
                        st.cache_data.clear()
                        st.success(f"✅ Carga completada: {filas_proc} filas en `{hoja_destino}`.")
                    except Exception as e: st.error(f"Error procesando archivo: {e}")
        df_logs = leer_tabla(libro, "ETL_Logs")
        if not df_logs.empty:
            st.markdown("#### Bitácora reciente de cargas")
            st.dataframe(df_logs.tail(15), use_container_width=True)

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
