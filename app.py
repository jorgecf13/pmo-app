import re
import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
from urllib.parse import quote
import base64, html, io, hashlib, uuid
import altair as alt
from PIL import Image
import streamlit.components.v1 as components
import pmo_datos as D
import pmo_ingenieria as I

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
    "CS_Movimientos": ["Fecha", "Proyecto", "Fase", "Codigo", "Material", "Tipo_Movimiento", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total", "Proyecto_Destino", "Documento_Ref", "Responsable", "Observacion", "Registrado_Por"] + D.COLS_REGISTRO + ["Proveedor", "Codigo_Req", "Codigo_Partida", "Partida", "Subfase", "Cant_Guia", "Conformidad", "Subcontratista", "Descontar_SC"] + D.COLS_MONEDA,
    "CS_Recepciones": ["Fecha", "Proyecto", "Fase", "Codigo_Req", "Material", "Cant_Pedida", "Cant_Recibida", "Conformidad", "Guia_Factura", "Responsable", "Observacion", "Registrado_Por"] + D.COLS_REGISTRO + ["Subfase"],
    "ETL_Logs": ["Fecha_Hora", "Usuario", "Hoja", "Modo", "Filas", "Estado"],
    "Config_Reportes": D.COLS_CONFIG,
    "Cumplimiento_Reportes": ["Fecha", "Email", "Codigo", "Proyecto", "Motivo", "Fecha_Hora"],
    "Cierres_Mensuales": D.COLS_CIERRE,
    **D.TABLAS_FORMATOS, **D.TABLAS_CONTROL, **I.TABLAS,
}

HOJAS_CANDIDATAS_FASES = ["Fases_Proyecto", "Maestro_Fases", "Plan_Fases", "Fases", "Planificacion_Fases", "EDT_Fases", "Cronograma_Fases"]
COLUMNAS_FASES = ["Proyecto", "Fase", "Orden", "Peso_Pct", "Presupuesto_Fase", "Ingreso_Fase", "Avance_Plan", "Avance_Real", "Responsable", "Estado"]
ROLES_CAMPO = ["produccion", "capataz"]
# Los módulos de la app: el mismo orden y los mismos nombres para todos. De aquí salen el menú de cada persona, lo que puede abrir y la pantalla «Módulos y accesos».
# Cada pantalla: (clave, nombre, quiénes registran o aprueban ahí, quiénes solo la ven). La PMO y Gerencia entran a todo.
MODULOS = {
    "INICIO": [
        ("Home", "🏠 Tablero ejecutivo", "", ""),
        ("mi_obra", "🏗️ Mi obra", "", "residencia"),
        ("mis_tareas", "📌 Mis tareas", "*", ""),
        ("prod_validacion", "✅ Validar registros", "produccion residencia", "")],
    "GESTIÓN DE INGENIERÍA Y VALOR": [
        ("ing_panel", "📐 Panel de Ingeniería", "", "proyectos coordinador arquitecto especialista presupuestos"),
        ("ing_valor", "💡 Ingeniería de valor", "proyectos coordinador arquitecto especialista presupuestos", ""),
        ("ing_recepcion", "📥 Anteproyecto aprobado", "proyectos coordinador presupuestos", "arquitecto especialista"),
        ("ing_plan", "🗂️ Ingenierías y entregables", "proyectos coordinador arquitecto especialista", "presupuestos"),
        ("ing_compat", "🧩 Compatibilización", "proyectos coordinador arquitecto especialista", "presupuestos"),
        ("ing_construct", "🛠️ Constructibilidad", "proyectos coordinador arquitecto especialista presupuestos", "")],
    "CAMPO": [
        ("plan_th", "⏱️ Tareo faseado (TH)", "capataz produccion residencia administracion", ""),
        ("plan_rs", "📝 Reporte diario de avance", "capataz produccion residencia", ""),
        ("prod_concreto", "🧱 Control de concreto", "capataz produccion residencia oficina_tecnica", ""),
        ("prod_restricciones", "⚠️ Restricciones", "capataz produccion residencia oficina_tecnica proyectos ssoma", "")],
    "AVANCE Y PRODUCTIVIDAD": [
        ("prod_panel", "📊 Panel de Producción", "", "capataz produccion residencia oficina_tecnica proyectos ssoma"),
        ("prod_avance", "📈 Avance y SPI", "oficina_tecnica", "capataz produccion residencia proyectos"),
        ("prod_isp", "📐 Productividad (ISP)", "oficina_tecnica", "produccion residencia"),
        ("prod_reportes", "📑 Reportes de Campo", "", "capataz produccion residencia oficina_tecnica")],
    "OFICINA TÉCNICA": [
        ("ot_contratos", "📑 Contratos de SC", "oficina_tecnica", ""),
        ("ot_valorizaciones", "💼 Valorizaciones de SC", "oficina_tecnica", "residencia administracion"),
        ("ot_log", "📒 Cambios y RFI", "oficina_tecnica residencia proyectos", "")],
    "ALMACÉN Y COMPRAS": [
        ("log_panel", "📊 Panel Logística", "", "logistica almacen oficina_tecnica"),
        ("log_pedidos", "🧺 Pedidos de material", "capataz produccion residencia", "logistica almacen administracion"),
        ("log_compras", "📝 Requerimientos y Compras", "logistica almacen administracion", ""),
        ("log_kardex", "🔄 Ingresos y salidas", "almacen logistica administracion", ""),
        ("log_stock", "📦 Inventario y Stock", "", "almacen logistica residencia oficina_tecnica administracion"),
        ("log_reportes", "📑 Reportes y Exportación", "", "logistica almacen oficina_tecnica")],
    "ADMINISTRACIÓN": [
        ("plan_personal", "👷 Personal y planilla", "administracion residencia oficina_tecnica", "")],
    "COSTO Y CAJA": [
        ("ro_obra", "📈 Resultado Operativo (RO)", "", "residencia oficina_tecnica"),
        ("flujo_caja", "💵 Flujo de Caja", "", "")],
    "CONFIGURACIÓN": [
        ("accesos", "👥 Módulos y accesos", "", ""),
        ("carga_formatos", "📂 Cargar formatos SEM-PMO", "", ""),
        ("recordatorios", "🔔 Recordatorios", "", ""),
        ("carga_insumos", "📥 Carga de Insumos y Fases", "logistica", ""),
        ("admin_carga", "🗄️ Carga de Excel (ETL)", "", "")],
}
# Con qué pantalla abre cada función, y cómo se llama.
INICIO_ROL = {"pmo": "Home", "gerencia": "Home", "residencia": "mi_obra", "produccion": "prod_panel", "capataz": "prod_panel", "oficina_tecnica": "ot_valorizaciones", "administracion": "plan_personal", "logistica": "log_panel", "almacen": "log_kardex", "proyectos": "prod_panel", "ssoma": "prod_panel", "coordinador": "ing_panel", "arquitecto": "ing_plan", "especialista": "ing_plan", "presupuestos": "ing_valor"}
NOMBRE_ROL = {"pmo": "PMO y Gerencia", "residencia": "Residente", "produccion": "Producción", "capataz": "Capataz", "oficina_tecnica": "Oficina Técnica", "administracion": "Administración", "logistica": "Logística", "almacen": "Almacén", "proyectos": "Proyectos", "coordinador": "Coordinador", "arquitecto": "Arquitecto", "especialista": "Especialista", "presupuestos": "Presupuestos", "ssoma": "SSOMA"}
SOLO_VE = ("Home", "mi_obra", "ing_panel", "prod_panel", "prod_reportes", "log_panel", "log_stock", "log_reportes", "accesos")  # aquí nadie registra, tampoco la PMO

def accesos_rol(rol_norm):
    """{pantalla: «registra», «aprueba» o «ve»} de esa función, en el orden del menú."""
    out = {}
    for pantallas in MODULOS.values() if rol_norm in INICIO_ROL else ():
        for clave, _, registra, ve in pantallas:
            if rol_norm in ("pmo", "gerencia"): out[clave] = "ve" if clave in SOLO_VE else "registra"
            elif registra == "*" or rol_norm in registra.split(): out[clave] = "registra"
            elif rol_norm in ve.split(): out[clave] = "ve"
            if clave == "prod_validacion" and clave in out: out[clave] = "aprueba"
    return out
# Funciones que no ven los montos del presupuesto meta.
SIN_MONTOS = ROLES_CAMPO + ["proyectos", "ssoma", "almacen", "coordinador", "arquitecto", "especialista"]
UNIDADES = ["m2", "m3", "ml", "und", "kg", "tn", "bol", "gln", "glb", "pto", "mes", "cja", "rll", "pqt", "par", "jgo", "lt"]

# Registros que pasan por validación: nombre, columnas que se muestran y campos que el autor puede corregir.
VALIDABLES = {
    "RS_Campo": ("📝 Avance (RS)", ["Fecha", "Proyecto", "Codigo_Partida", "Partida", "Etapa", "Metrado_Real", "Unidad", "Ejecuta", "Subcontratista", "Al_Aprobar", "Piso_Sector", "Subfase", "Metrado_Plan", "Cumplio", "Causa", "Registrado_Por"], ["Etapa", "Metrado_Plan", "Metrado_Real", "Ejecuta", "Subcontratista", "Piso_Sector", "Causa", "Comentario"]),
    "TH_Tareo": ("⏱️ Tareo (TH)", ["Fecha", "Proyecto", "Subfase", "Codigo_Partida", "Partida", "HH_Real", "HH_Extra", "Obreros", "Comentario", "Registrado_Por"], ["HH_Real", "Comentario"]),
    "Concreto_Vaciados": ("🧱 Concreto", ["Fecha", "Proyecto", "Etapa", "Elemento", "M3_Teorico", "M3_Recibido", "Material", "Guias", "Subfase", "Partida", "Comentario", "Registrado_Por"], ["Elemento", "M3_Teorico", "M3_Recibido", "Guias", "Comentario"]),
    "CS_Compras": ("🧾 Compras", ["Fecha", "Proyecto", "Fase", "Subfase", "Codigo_Req", "Descripcion", "Cantidad", "Unidad", "Monto_Presupuestado", "Monto_Real", "Estado", "Proveedor", "Registrado_Por"], ["Cantidad", "Monto_Real", "Proveedor", "Comentario"]),
    "Pedidos_Material": ("🧺 Pedidos", ["Fecha", "Proyecto", "Pedido", "Material", "Cantidad", "Unidad", "Para_Cuando", "Subfase", "Partida", "Comentario", "Registrado_Por"], ["Cantidad", "Para_Cuando", "Comentario"]),
    "CS_Movimientos": ("🔄 Ingresos y salidas", ["Fecha", "Proyecto", "Tipo_Movimiento", "Documento_Ref", "Material", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total", "Cant_Guia", "Conformidad", "Subfase", "Partida", "Subcontratista", "Descontar_SC", "Responsable", "Proveedor", "Observacion", "Registrado_Por"], ["Cantidad", "Costo_Unitario", "Documento_Ref", "Observacion"]),
    "CS_Recepciones": ("✅ Recepciones", ["Fecha", "Proyecto", "Fase", "Subfase", "Codigo_Req", "Material", "Cant_Pedida", "Cant_Recibida", "Conformidad", "Guia_Factura", "Registrado_Por"], ["Cant_Recibida", "Guia_Factura", "Observacion"]),
    "Planilla_Semanal": ("👷 Planilla", ["Fecha", "Proyecto", "Tipo", "Trabajador", "Categoria", "Fase", "Trabajadores", "HH_Pagadas", "Costo_Total", "Fecha_Pago", "Estado", "Registrado_Por"], ["Trabajadores", "HH_Pagadas", "Costo_Total", "Comentario"]),
    "Flujo_Movimientos": ("💵 Caja", ["Fecha", "Proyecto", "Tipo", "Concepto", "Monto", "Documento", "Comentario", "Registrado_Por"], ["Monto", "Documento", "Comentario"]),
    "SC_Valorizaciones": ("💼 Valorizaciones SC", ["Conforme", "Fecha", "Proyecto", "Subcontratista", "Contrato", "Numero", "Corte", "Bruto", "Amortizacion", "Materiales", "Otros", "Motivo_Otros", "IGV", "Fondo", "Neto", "Comentario", "Registrado_Por"], ["Comentario"]),
    "Log_OT": ("📒 Adicionales y OC", ["Fecha", "Proyecto", "Numero", "Tipo", "Asunto", "Subcontratista", "Contrato", "Monto", "Plazo_Dias", "Origen", "Documento", "Comentario", "Registrado_Por"], ["Asunto", "Monto", "Plazo_Dias", "Comentario"]),
}
HOJAS_RESTRICCION = ("Restricciones_Produccion", "Meta_Subfase", "Partidas_Proyecto", "Contratos_SC", "RS_Campo", "Usuarios_Roles", "Cumplimiento_Reportes")
ICONO_REST = {"Por confirmar": "🟣", "Vencida": "🔴", "Vence en 7 días": "🟠", "En plazo": "🔵", "Sin fecha": "⚪", "Anulada": "⚫"}
NOMBRES_CONCRETO = {"M3_Teorico": "m³ plano", "M3_Recibido": "m³ mixers", "M3_Reusado": "m³ aprovechado"}
NOMBRES_VACIADOS = {**NOMBRES_CONCRETO, "Material": "Resistencia", "Desperdicio": "Desperdicio (m³)", "Desperdicio_Pct": "Desperdicio (%)", "Ppto_Pct": "Presupuestado (%)", "Precio": "Precio (S/ por m³)", "Origen_Precio": "Origen del precio", "Costo": "Costo (S/)", "Perdida": "Costo del desperdicio (S/)", "Guias": "Guías", "Estado_Validacion": "Validación", "Comentario": "Causa de la diferencia",
                    "Dia_Pct": "Desperdicio del día (%)", "Acum_Pct": "Desperdicio acumulado (%)"}
NOMBRES_RS = {"Codigo_Partida": "Ítem", "Metrado_Real": "Ejecutado", "Unidad": "Und", "Ejecuta": "In house o SC", "Subcontratista": "Nombre del SC", "Estado_Validacion": "Estado", "Piso_Sector": "Elemento o sector", "Metrado_Plan": "Programado", "Cumplio": "Cumplió", "Comentario_Validacion": "Observación", "Registrado_Por": "Registró", "Al_Aprobar": "Avance al aprobar (%)"}
NOMBRES_AVANCE = {"Avance_Real": "Avance (%)", "Avance_Plan": "Plan (%)", "Meta": "Presupuesto (S/)", "Valor_Plan": "Planificado (S/)", "Valor_Ganado": "Ganado (S/)", "PU_Meta": "P.U. (S/)", "Unidad": "Und", "Aprobado": "Ejecutado", "De_Valorizacion": "De valorizaciones", "Por_Validar": "Por validar", "Plan_Pct": "Plan (%)", "Real_Pct": "Avance (%)"}
NOMBRES_KX = {"Tipo_Movimiento": "Movimiento", "Documento_Ref": "Guía o vale", "Costo_Unitario": "Costo unitario (S/)", "Costo_Total": "Costo total (S/)", "Costo_ME": "Costo unitario (US$)", "Tipo_Cambio": "Tipo de cambio", "Cant_Guia": "Según guía", "Conformidad": "Cómo llegó", "Subcontratista": "Entregado a SC", "Descontar_SC": "Se le descuenta", "Responsable": "Retira o recibe", "Observacion": "Observación", "Registrado_Por": "Registró", "Estado_Validacion": "Validación", "Comentario_Validacion": "Lo que observó quien valida", "Codigo": "Código", "Codigo_Req": "Pedido o compra"}
NOMBRES_ALM = {"Situacion": "Situación", "Stock": "En almacén", "Ult_Ingreso": "Último ingreso", "Dias": "Alcanza (días)", "Uso_Semanal": "Uso por semana", "Por_Validar": "Por validar", "Codigo": "Código", "Costo_Promedio": "Costo promedio (S/)", "Valorizado": "Valor (S/)", "Ppto": "Presupuesto", "Usado_Pct": "Usado (%)", "Ppto_SC": "Lo pone el SC", "Meta": "Meta (S/)", "A_Descontar": "Para descontar", "Monto_Descontar": "Para descontar (S/)", "Lo_Pone": "Según el presupuesto lo pone",
               "En_Almacen": "En almacén", "Falta_Comprar": "Hay que comprar", "En_Compra": "Ya se compra", "Para_Cuando": "Para cuándo", "Item": "Partida", "Pidio": "Pidió", "Inicial": "Había (S/)", "Ingresos": "Ingresó (S/)", "Consumido": "Consumido, en el RO (S/)", "A_Descontar_S": "Entregado a SC para descontar (S/)", "Ajustes": "Ajustes por conteo (S/)", "Previsto": "Gasto previsto (S/)"}
NOMBRES_VAL = {"Conforme": "Conformidad del Residente", "SC": "Subcontratista", "N_Val": "Valorizaciones", "Vigente": "Vigente (S/)", "Valorizado": "Valorizado (S/)", "Avance_Pct": "Avance (%)", "Falta": "Ejecutado sin valorizar (S/)", "Saldo": "Saldo (S/)", "Por_Aprobar": "Por aprobar (S/)", "Por_Amortizar": "Adelanto por amortizar (S/)", "Fondo_Retenido": "Fondo retenido (S/)", "Material": "Material por descontar (S/)", "Item": "Ítem", "Unidad": "Und", "A_Valorizar": "Metrado", "PU": "P.U. (S/)", "Peso_Pct": "Peso (%)", "Monto": "Monto (S/)",
               "Bruto": "Valorizado (S/)", "Amortizacion": "Adelanto (S/)", "Materiales": "Material (S/)", "Otros": "Otros descuentos (S/)", "Motivo_Otros": "Motivo", "IGV": "IGV (S/)", "Fondo": "Fondo de garantía (S/)", "Neto": "Neto a pagar (S/)", "Numero": "N°", "Registrado_Por": "Registró", "Comentario_Validacion": "Observación"}
NOMBRES_LOG = {"Numero": "Número", "SC": "Subcontratista", "Monto": "Monto (S/)", "Plazo_Dias": "Plazo (días)", "Dirigido_A": "Responde", "Fecha_Limite": "Se necesita el", "Dias": "Días", "Origen": "Viene de", "Item": "Partida", "Registrado_Por": "Registró"}
NOMBRES_DE = {"RS_Campo": NOMBRES_RS, "CS_Movimientos": NOMBRES_KX, "SC_Valorizaciones": NOMBRES_VAL, "Log_OT": NOMBRES_LOG}
ICONO_REPORTE = {"Aprobado": "🟢", "Por validar": "🟣", "Observado": "✏️", "Sin reporte": "🔴", "Falta hoy": "🔵", "Sin actividad": "⚪", "No toca": "➖"}
ICONO_VAL = {"pendiente": "🟣", "observado": "✏️", "aprobado": "🟢", "rechazado": "⚫", "anulado": "⚫"}
ICONO_LOG = {"En evaluación": "🟣", "Observado": "✏️", "Aprobado": "🟢", "Rechazado": "⚫", "Anulado": "⚫", "Abierto": "🔵", "Vencido": "🔴", "Respondido": "🟢"}
DESTINOS_RFI = ["Proyectos", "Arquitectura", "Estructuras", "Instalaciones eléctricas", "Instalaciones sanitarias", "Gas y mecánicas", "Gerencia"]
ICONO_STOCK = {"Revisar": "⚫", "Agotado": "🔴", "Urgente": "🔴", "Por pedir": "🟠", "Alcanza": "🟢", "Sin uso reciente": "⚪", "Sin stock": "⚪"}
ICONO_PEDIDO = {"Por validar": "🟣", "Observado": "✏️", "Por atender": "🔵", "Atendido en parte": "🟠", "Atendido": "🟢", "Rechazado": "⚫"}
CONTRASTE_AVISO = {"Falta el vaciado": "no hay vaciados de esta partida ese día en Control de concreto.", "No coincide": "el avance del día suma {Registrado:,.2f} m³ y el volumen teórico de sus vaciados, {Teorico:,.2f} m³. Revisa cuál es el correcto."}
CAMPOS_NUMERICOS = ["Metrado_Plan", "Metrado_Real", "HH_Plan", "HH_Real", "Costo_HH", "Cantidad", "Monto_Real", "Costo_Unitario", "Cant_Recibida", "M3_Teorico", "M3_Recibido", "M3_Reusado", "Trabajadores", "HH_Pagadas", "Costo_Total", "Monto", "Plazo_Dias"]
# Lo que se elige en el reporte de avance: solo lo marcado in house da HH ganadas en el ISP.
EJECUTA = {"Subcontrato": "Subcontratista (SC)", "In house": "In house (personal de casa)"}
NOMBRES_ISP = {"HH_Ganadas": "HH ganadas", "HH_Invertidas": "HH invertidas", "HH_GP": "Gana (+) o pierde (−)", "Indice": "Índice", "HH_GP_Venta": "Contra la venta", "HH_Ganadas_Venta": "HH ganadas (venta)", "Ganadas_Semana": "Ganadas, semana", "Invertidas_Semana": "Invertidas, semana", "IP_Real": "IP real", "IP_Meta": "IP meta", "IP_Venta": "IP venta", "Con_SC": "También hubo SC",
               "Semana_al": "Semana al", "Ganadas_Acum": "Ganadas, acumulado", "Invertidas_Acum": "Invertidas, acumulado", "Indice_Acum": "Índice acumulado"}
CAUSAS = ["Ninguna", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipo", "Permisos", "Subcontrata", "Otro"]

normalizar_texto = D.norm

def normalizar_rol(rol): return I.funcion(rol)

def convertir_numero_seguro(valor, defecto=0.0): return D.num(valor, defecto)

def cuantos(n, palabra, sufijo="s"): return f"{n} {palabra}{'' if n == 1 else sufijo}"

def mostrar_alm(df, nombres, **opciones):
    """Tabla de almacén: miles con coma, soles con dos decimales y celdas vacías en blanco."""
    v = df.rename(columns=nombres)
    es_n = [c for c in v.columns if pd.api.types.is_numeric_dtype(v[c])]
    es_f = [c for c in v.columns if pd.api.types.is_datetime64_any_dtype(v[c])]  # quedan como fecha, para que se ordenen bien
    for c in v.columns:
        if c not in es_n + es_f: v[c] = ["" if x is None or x != x else str(x) for x in v[c]]
    return st.dataframe(v.style.format({**{c: (lambda x: "" if pd.isna(x) else f"{x:%d/%m/%Y}") for c in es_f}, **{c: (lambda x, q=c: "" if pd.isna(x) else (f"{x:,.2f}" if q.endswith(("(S/)", "(US$)")) else (f"{x:.3f}" if q == "Tipo de cambio" else D.cant(x)))) for c in es_n}}), use_container_width=True, hide_index=True, placeholder="", **opciones)

def detalle_valorizacion(v):
    return pd.DataFrame([{"Item": str(d.get("i")).removeprefix(D.PROPIA), "Partida": d.get("p"), "Etapa": d.get("e"), "Unidad": d.get("u"), "A_Valorizar": D.num(d.get("m")), "PU": D.num(d.get("pu")), "Peso_Pct": D.num(d.get("w")), "Monto": D.num(d.get("t"))} for d in v["Detalle"]], columns=["Item", "Partida", "Etapa", "Unidad", "A_Valorizar", "PU", "Peso_Pct", "Monto"])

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

        [class*="st-key-tarjeta_"] { background: var(--tarjeta); border: 1px solid var(--linea); border-radius: 14px; padding: 18px; margin-bottom: 12px; }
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
    class ConReintento(gspread.HTTPClient):
        def request(self, method, *a, **k):
            pedir = super().request
            return D.reintentar(lambda: pedir(method, *a, **k), str(method).lower() == "get")
    gc = gspread.authorize(creds, http_client=ConReintento)
    gc.set_timeout((15, 185))  # Google corta a los 180 s: sin límite, una conexión muerta dejaría la app esperando para siempre
    return gc.open_by_key(SHEET_ID)

# Estas se cambian a mano en Google o las escribe el script de recordatorios: se releen cada 3 minutos.
# Las demás las escribe la app, que las relee al guardar; por si alguien las toca a mano, también cada 10 minutos o con «Actualizar Datos».
HOJAS_A_MANO = ("Maestro_Proyectos", "Usuarios_Roles", "Config_Reportes", "Cumplimiento_Reportes", "Avisos_WhatsApp")

@st.cache_resource(show_spinner=False)
def hojas_leidas(): return D.HojasLeidas(vida=600, cortas=HOJAS_A_MANO, vida_corta=180)

@st.cache_resource(show_spinner=False)
def memoria_tablero(): return D.MemoriaTablero(cortes=3)

def leer_tabla(_libro, nombre_hoja, exigir=False):
    # Con exigir=True, un corte de Google se avisa en vez de pasar por hoja vacía.
    def leer():
        try: return pd.DataFrame(hojas_leidas().objeto(nombre_hoja, lambda: _libro.worksheet(nombre_hoja)).get_all_records())
        except Exception as e:
            if D.es_pasajero(e): raise
            return pd.DataFrame()
    try: return hojas_leidas().una(nombre_hoja, leer)
    except Exception:
        if exigir: raise
        return pd.DataFrame()

def pedir_hojas(H, _libro, hojas, frescas=()):
    # Lee varias hojas en una sola petición, porque Google limita las lecturas por minuto. Las que aún no existen salen vacías.
    def leer(pedir):
        r = _libro.values_batch_get([f"'{h}'" for h in pedir], params={"valueRenderOption": "UNFORMATTED_VALUE", "dateTimeRenderOption": "FORMATTED_STRING"})
        return {h: D.valores_a_tabla(v.get("values", [])) for h, v in zip(pedir, r.get("valueRanges", []))}
    H.asegurar(hojas, lambda: [ws.title for ws in _libro.worksheets()], leer, frescas)

def leer_tablas(_libro, hojas, frescas=()):
    # «frescas» son las que se piden otra vez a Google justo antes de guardar, por si alguien las cambió a mano. Lo que guarda la app ya está al día.
    H = hojas_leidas(); pedir_hojas(H, _libro, hojas, frescas)
    return H.tablas(hojas)

def escribir(ws, accion, *a, **k):
    # Toda escritura pasa por aquí: la hoja queda marcada para volver a leerla, también si Google responde con error, porque pudo haber escrito.
    try: return getattr(ws, accion)(*a, **k)
    finally: hojas_leidas().marcar(ws.title)

def obtener_o_crear_hoja(_libro, nombre_hoja, columnas_defecto=None):
    try: return _libro.worksheet(nombre_hoja)
    except gspread.WorksheetNotFound:
        try: ws = _libro.add_worksheet(title=nombre_hoja, rows=1000, cols=max(10, len(columnas_defecto or [])))
        finally: hojas_leidas().marcar(nombre_hoja, nueva=True)
        cols = columnas_defecto or HOJAS_REQUERIDAS.get(nombre_hoja, [])
        if cols: escribir(ws, "append_row", cols)
        return ws

def asegurar_columnas_hoja(_libro, nombre_hoja, columnas_requeridas, para_agregar=False):
    # para_agregar: basta con ubicar la hoja una vez. Para reescribirla completa se ubica de nuevo, porque importa su tamaño.
    ws, encabezados_actuales = None, []
    if para_agregar:
        try: ws = hojas_leidas().objeto(nombre_hoja, lambda: obtener_o_crear_hoja(_libro, nombre_hoja, columnas_requeridas)); encabezados_actuales = ws.row_values(1)
        except Exception as e:
            if D.codigo_error(e) != 400: raise
            ws = None; hojas_leidas().objetos.pop(nombre_hoja, None)  # la hoja se renombró o se volvió a crear en Google
    if ws is None or not encabezados_actuales or any(c not in encabezados_actuales for c in columnas_requeridas):
        ws = obtener_o_crear_hoja(_libro, nombre_hoja, columnas_requeridas)
        encabezados_actuales = ws.row_values(1)
    if not encabezados_actuales:
        escribir(ws, "append_row", columnas_requeridas)
        return ws, columnas_requeridas
    faltantes = [c for c in columnas_requeridas if c not in encabezados_actuales]
    if faltantes:
        nuevos = encabezados_actuales + faltantes
        if ws.col_count < len(nuevos): escribir(ws, "resize", cols=len(nuevos))
        escribir(ws, "update", values=[nuevos], range_name="A1")
        return ws, nuevos
    return ws, encabezados_actuales

def agregar_registro(_libro, nombre_hoja, registro_dict):
    ws, encabezados = asegurar_columnas_hoja(_libro, nombre_hoja, HOJAS_REQUERIDAS.get(nombre_hoja, list(registro_dict.keys())), para_agregar=True)
    escribir(ws, "append_row", fila_a_texto(registro_dict, encabezados))

def agregar_registros(_libro, nombre_hoja, registros):
    # Varias filas en una sola petición: entran todas o ninguna.
    ws, encabezados = asegurar_columnas_hoja(_libro, nombre_hoja, HOJAS_REQUERIDAS[nombre_hoja], para_agregar=True)
    escribir(ws, "append_rows", [fila_a_texto(r, encabezados) for r in registros])

def guardar_tabla_obra(libro, hoja, proyecto, filas, usuario):
    # Listas que se guardan completas por obra (personal, ratios, parámetros). Las demás obras no se tocan.
    ws, enc = asegurar_columnas_hoja(libro, hoja, HOJAS_REQUERIDAS[hoja])
    marca = {"Proyecto": proyecto, "Actualizado_Por": usuario, "Fecha": D.ahora().strftime("%Y-%m-%d %H:%M")}
    reemplazar_filas_proyecto(ws, enc, [proyecto], [fila_a_texto({**f, **marca}, enc) for f in filas])

def guardar_parametros(libro, proyecto, valores, usuario):
    # Se relee la hoja al guardar, para no perder lo que otra persona haya cambiado. Un valor vacío borra ese parámetro.
    ws, enc = asegurar_columnas_hoja(libro, "Parametros_Obra", HOJAS_REQUERIDAS["Parametros_Obra"], para_agregar=True)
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

def registros_almacen(t, regs, usuario, directo=False):
    # Ingresos, vales y devoluciones cuentan al registrarse: el papel firmado y el pedido ya validado son su control.
    # Solo espera a la PMO lo que se sale de lo normal: un conteo con diferencia o un costo muy distinto al de referencia.
    return [x if D.motivo_revision(t, r) and not directo else {**x, "Estado_Validacion": "Aprobado"} for r in regs for x in [registro_nuevo(r, usuario)]]

def cambiar_registros(_libro, nombre_hoja, cambios):
    """cambios = [(registro leído, {columna: valor nuevo})]. Se escribe todo en una petición; si algo no coincide, no se cambia nada."""
    ws, enc = asegurar_columnas_hoja(_libro, nombre_hoja, HOJAS_REQUERIDAS[nombre_hoja], para_agregar=True)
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
    if peticiones: escribir(ws, "batch_update", peticiones, value_input_option="RAW")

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
        escribir(ws, "resize", rows=max(ws.row_count, alto), cols=max(ws.col_count, ancho))
    escribir(ws, "update", values=completa, range_name="A1", value_input_option=value_input_option)

def hoja_con_proyecto(ws, encabezados, proyectos, filas_nuevas):
    # Cambia solo las filas de los proyectos indicados y conserva las demás tal como están en la hoja. Devuelve cómo queda la hoja y cómo estaba.
    previos = ws.get_all_values(value_render_option="UNFORMATTED_VALUE", date_time_render_option="FORMATTED_STRING")
    col_proy = _buscar_columna(encabezados, ["Proyecto", "Nombre_Proyecto", "Obra"])
    if not col_proy: raise ValueError(f"La hoja `{ws.title}` no tiene columna de Proyecto. No se cambió nada.")
    i_proy, objetivo = encabezados.index(col_proy), {str(p).strip().lower() for p in proyectos}
    conservar = [f for f in previos[1:] if any(str(c).strip() for c in f) and str(f[i_proy] if len(f) > i_proy else "").strip().lower() not in objetivo]
    return [encabezados] + conservar + filas_nuevas, previos

def reemplazar_filas_proyecto(ws, encabezados, proyectos, filas_nuevas):
    matriz, previos = hoja_con_proyecto(ws, encabezados, proyectos, filas_nuevas)
    escribir_hoja_completa(ws, matriz, previos=previos)

def escribir_hojas_juntas(libro, hojas, celdas=()):
    """hojas = [(hoja, cómo queda, cómo estaba)]; celdas = [(hoja, fila, columna, valor)] de otra hoja. Van en una sola petición: si Google la rechaza, no cambia nada."""
    datos = [{"range": f"'{ws.title}'!{gspread.utils.rowcol_to_a1(f, c)}", "values": [[v]]} for ws, f, c, v in celdas]
    for ws, matriz, previos in hojas:
        alto, ancho = max(len(matriz), len(previos)), max(len(f) for f in matriz + previos)
        if ws.row_count < alto or ws.col_count < ancho: escribir(ws, "resize", rows=max(ws.row_count, alto), cols=max(ws.col_count, ancho))
        datos.append({"range": f"'{ws.title}'!A1:{gspread.utils.rowcol_to_a1(alto, ancho)}", "values": [list(f) + [""] * (ancho - len(f)) for f in matriz] + [[""] * ancho for _ in range(alto - len(matriz))]})
    try: libro.values_batch_update({"valueInputOption": "RAW", "data": datos})
    finally:
        for titulo in {ws.title for ws, *_ in [*hojas, *celdas]}: hojas_leidas().marcar(titulo)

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
    return INICIO_ROL.get(rol_norm)

@st.cache_data(ttl=900, max_entries=20, show_spinner="Leyendo el Excel…")
def leer_contrato_sc(contenido, partidas, detalle, hojas=None, mapa=None):
    return D.leer_contrato(contenido, partidas, detalle, hojas, mapa)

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

def obtener_plan_fases(_libro):
    # Se arma otra vez cuando la app escribe en una hoja de fases, cada 10 minutos o con «Actualizar Datos».
    fases = {normalizar_texto(h) for h in HOJAS_CANDIDATAS_FASES}
    return armar_plan_fases(_libro, hojas_leidas().marca(lambda h: normalizar_texto(h) in fases))

@st.cache_data(ttl=600, max_entries=3)
def armar_plan_fases(_libro, marca):
    hoja_detectada = detectar_hoja_fases(_libro)
    if not hoja_detectada: return pd.DataFrame(), None
    df_raw = leer_tabla(_libro, hoja_detectada, exigir=True)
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
    # El margen de cada fase es su meta menos su costo proyectado. Restar el costo de hoy a la venta completa daría una ganancia falsa.
    kp = next((x for x in datos_tablero(libro, D.hoy())["datos"]["kpis"] if x["nombre"].strip().lower() == str(proyecto).strip().lower()), {})
    var = {(f"{x['fase']}. {x['descripcion']}" if x["fase"] != "—" else x["descripcion"]): (x["eac"], x["variacion"]) for x in datos_tablero(libro, D.hoy())["datos"]["fases"] if x["proyecto"] == kp.get("proyecto")}
    out["Costo_Proyectado"], out["Margen_Meta"] = ([var.get(str(f), (None, None))[n] for f in out["Fase"]] for n in (0, 1))
    out["Semaforo"] = ["Sin costo" if c <= 0 else ("Rojo" if m <= 0 or c > m * 1.05 else ("Ámbar" if c > m else "Verde")) for c, m in zip(out["Costo_Real"], out["Meta"])]
    return out

@st.cache_data(ttl=3600, max_entries=6, show_spinner="Calculando…")
def calcular_tablero(_tablas, corte, version, dia): return D.construir_tablero(_tablas, corte, memoria=memoria_tablero())

def tablero_y_firma(_libro, corte):
    # La firma cambia cuando cambia algo de lo que se dibuja: el contenido de una hoja, el día o la hora de la última lectura.
    H = hojas_leidas(); pedir_hojas(H, _libro, tuple(D.HOJAS_TABLERO))
    tablas, version, leido = H.foto(tuple(D.HOJAS_TABLERO))
    return {**calcular_tablero(tablas, corte, version, D.hoy()), "actualizado": leido}, (version, leido, D.hoy())

def datos_tablero(_libro, corte): return tablero_y_firma(_libro, corte)[0]

@st.cache_data(ttl=900, max_entries=12, show_spinner="Armando los gráficos…")
def armar_html(_tablero, firma, corte, proyecto, vista):
    with open("Tablero_plantilla.html", encoding="utf-8") as f: plantilla = f.read()
    return D.html_tablero(plantilla if vista else plantilla.replace("max-width:1280px", "max-width:100%"), _tablero, proyecto, vista)

def preparar_tablero(_libro, proyecto, corte):
    tablero, firma = tablero_y_firma(_libro, corte)
    return armar_html(tablero, firma, corte, proyecto, None), tablero["avisos"]

def preparar_vista(_libro, proyecto, corte, vista): return armar_html(*tablero_y_firma(_libro, corte), corte, proyecto, vista)

def mostrar_vista(libro, proyecto, corte, vista, alto):
    """Una sección del tablero dentro de su pantalla, con los mismos gráficos. El marco se ajusta solo a su contenido; «alto» es con lo que empieza."""
    components.html(preparar_vista(libro, proyecto, corte, vista), height=alto, scrolling=True)

ICONO_FALTA = {"Falta": "🔴", "Revisar": "🟠", "Todavía no": "⚪", "Listo": "🟢"}

def mostrar_faltantes(t, proyecto, tablero, corte, sirve):
    """Lo que falta para que la caja o el RO de la obra sean reales, quién lo da y dónde."""
    df = D.que_falta(t, proyecto, tablero, corte)
    df = df[df["Sirve_Para"].str.contains(sirve)]
    n = df["Estado"].value_counts().to_dict(); faltan, revisar = n.get("Falta", 0), n.get("Revisar", 0)
    que = "esta caja" if sirve == "Caja" else "este RO"
    titulo = f"🟢 {que.capitalize()} tiene todos sus datos" if not faltan + revisar else f"{'🔴' if faltan else '🟠'} Para que {que} sea real: " + " y ".join(x for x in ((f"faltan {faltan} datos" if faltan > 1 else "falta 1 dato") if faltan else "", f"hay {revisar} por revisar" if revisar else "") if x)
    with st.expander(titulo):
        listos, df = df[df["Estado"] == "Listo"], df[df["Estado"] != "Listo"]
        df, e_ = df.assign(_o=df["Estado"].map({e: i for i, e in enumerate(ICONO_FALTA)})).sort_values("_o", kind="stable"), lambda v: html.escape(str(v))
        celda = "padding:7px 10px;border:0;border-bottom:1px solid #dde3e5;vertical-align:top;text-align:left"
        filas = "".join(f"<tr><td style='{celda};white-space:nowrap'>{ICONO_FALTA[x['Estado']]} {e_(x['Estado'])}</td><td style='{celda};font-weight:600'>{e_(x['Dato'])}</td><td style='{celda}'>{e_(x['Detalle'])}</td><td style='{celda}'>{e_(x['Quien'])}</td><td style='{celda}'>{e_(x['Donde'])}</td></tr>" for x in df.to_dict("records"))
        if filas: st.markdown("<div style='overflow-x:auto'><table style='width:100%;border-collapse:collapse;font-size:13.5px'><tr>" + "".join(f"<th style='{celda};color:#5f6b72;font-weight:600'>{c_}</th>" for c_ in ("Estado", "Dato", "Cómo está hoy", "Quién lo da", "Dónde se registra")) + f"</tr>{filas}</table></div>", unsafe_allow_html=True)
        if len(listos): st.caption("🟢 Ya está: " + "; ".join(f"{a_[0].lower()}{a_[1:]}" if not a_[:2].isupper() else a_ for a_ in listos["Dato"]) + ".")

def mostrar_termino(m, k, pct_desde, ve_contratos):
    """Cómo se llega al margen al término: lo ya ejecutado, lo que falta con su precio real y los imprevistos. Verde es ahorro frente a la meta; rojo, sobrecosto. El cuadro por contrato solo lo ve quien entra a «Contratos de SC»."""
    s_, im = lambda v: f"{v:,.0f}", m["imprevistos"]
    tono = lambda v: "#14716a" if v >= 0.5 else ("#b8322a" if v <= -0.5 else "#5f6b72")
    con_signo = lambda v: f"{v:+,.0f}" if abs(v) >= 0.5 else "0"
    soles = lambda v: f"{'-' if v <= -0.5 else ''}S/ {abs(v):,.0f}"
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Costo real a hoy", f"S/ {s_(m['costo_real'])}"); c2.metric("Falta gastar", f"S/ {s_(m['eac'] - m['costo_real'] - im['Total'])}", help="A precio de contrato, de última compra, de gasto mensual o de tendencia. Lo que todavía no tiene precio real va a precio meta.")
    c3.metric("Imprevistos", f"S/ {s_(im['Total'])}"); c4.metric("Margen al término", soles(m["margen"]), help="Meta vigente menos el costo proyectado. Positivo es ahorro.")
    filas = [("Ya ejecutado", None, None, m["ejecutado"], "Lo ejecutado a precio meta menos lo que costó" + (f". Incluye S/ {s_(m['por_registrar'])} por registrar" if m["por_registrar"] > 1 else ""))]
    porque = {"Contratos firmados": "Precio de cada contrato contra la meta de lo mismo", "Metrado contratado de más": "Metrado que los contratos tienen sobre el presupuesto", "Adicionales de SC aprobados": "Aprobados y todavía sin valorizar", "Materiales a precio de compra": "Lo último que se pagó contra el precio meta", "Staff al gasto mensual": "Promedio de los tres últimos meses por los meses que faltan", "Tendencia de la obra": f"Fases con {pct_desde:g} % de avance o más: siguen gastando como hasta hoy", "Sin contrato ni precio real": "Se queda a precio meta hasta contratar o comprar"}
    filas += [(x["Paso"], x["Meta"], x["Real"], x["Meta"] - x["Real"], porque[x["Paso"]]) for x in m["pasos"] if abs(x["Meta"]) >= 0.5 or abs(x["Real"]) >= 0.5]
    detalle = [x for x in (f"{im['Pct']:g} % de S/ {s_(im['Base'])} sin precio real" if im["Pct"] > 0 else "", f"{cuantos(im['N'], 'riesgo')} por S/ {s_(im['Riesgos'])}" if im["N"] else "", f"S/ {s_(im['En_Evaluacion'])} de adicionales de SC en evaluación" if im["En_Evaluacion"] > 0 else "") if x]
    filas.append(("Imprevistos", None, im["Total"], -im["Total"], " + ".join(detalle) or "Sin definir: la PMO pone el porcentaje y los riesgos más abajo"))
    z = "padding:7px 10px;border:0;border-bottom:1px solid #dde3e5;vertical-align:top"; n = z + ";text-align:right;white-space:nowrap"
    cuerpo = "".join(f"<tr><td style='{z};font-weight:600'>{a}</td><td style='{n}'>{'' if b is None else s_(b)}</td><td style='{n}'>{'' if c is None else s_(c)}</td><td style='{n};font-weight:600;color:{tono(d)}'>{con_signo(d)}</td><td style='{z};color:#5f6b72'>{html.escape(e)}</td></tr>" for a, b, c, d, e in filas)
    pie = z + ";font-weight:700;border-top:2px solid #0e4a52;border-bottom:0"
    cuerpo += f"<tr><td style='{pie}'>Margen al término</td><td style='{pie};text-align:right'>{s_(m['saldo_meta'])}</td><td style='{pie};text-align:right'>{s_(m['eac'] - m['costo_real'])}</td><td style='{pie};text-align:right;color:{tono(m['margen'])}'>{con_signo(m['margen'])}</td><td style='{pie};font-weight:400;color:#5f6b72'>{m['margen'] / m['meta'] * 100 if m['meta'] else 0:+.2f} % de la meta vigente, S/ {s_(m['meta'])}</td></tr>"
    st.markdown("<div style='overflow-x:auto'><table style='width:100%;border-collapse:collapse;font-size:13.5px'><tr>" + "".join(f"<th style='{z};color:#5f6b72;font-weight:600;text-align:{a}'>{c}</th>" for c, a in (("Paso", "left"), ("Falta a precio meta", "right"), ("A precio real", "right"), ("Efecto en el margen", "right"), ("De dónde sale", "left"))) + f"</tr>{cuerpo}</table></div>", unsafe_allow_html=True)
    otros = f"Si todo lo que falta costara la meta, el margen sería {soles(m['ejecutado'])}."
    if k.get("ro_tend") is not None: otros += f" Si todo siguiera gastando como hasta hoy, {soles(k['ro_tend'])}" + (f"; con menos de {pct_desde:g} % de avance solo orienta." if (k.get("avance_real") or 0) < pct_desde / 100 else ".")
    if m["con_precio"] is not None: otros = f"**El {m['con_precio'] * 100:.0f} % de lo que falta ya tiene precio real; el resto todavía es la meta.** " + otros
    st.caption(otros)
    for a in m["avisos"]: st.warning("🔎 " + a)
    if m["contratos"] and ve_contratos:
        with st.expander("📑 Cada contrato contra su meta"):
            df_c = pd.DataFrame(D.resumen_compra_sc(m["contratos"])).assign(Todo_Costo=lambda x: ["Sí" if v else "No" for v in x["Todo_Costo"]])
            mostrar_alm(df_c[["SC", "Contrato", "Meta", "Contratado", "Diferencia", "Exceso", "Sin_Meta", "Todo_Costo"]], {"SC": "Subcontratista", "Contrato": "Contrato", "Meta": "Meta de lo contratado (S/)", "Contratado": "Contratado (S/)", "Diferencia": "Diferencia (S/)", "Exceso": "Metrado de más (S/)", "Sin_Meta": "Costos aparte (S/)", "Todo_Costo": "Incluye material"})
            st.caption("Diferencia positiva es ahorro. «Costos aparte» son los renglones que no miden una partida, como movilización, seguros o personal del SC: también explican la diferencia.")
    if m["materiales"]:
        with st.expander("📦 Precio de compra contra precio meta"):
            df_t = pd.DataFrame(m["materiales"]).assign(Dif=lambda x: (x["Precio"] / x["Meta_Unidad"] - 1) * 100, Efecto=lambda x: x["Meta_Total"] - x["Real_Total"], Fase=lambda x: [str(v)[:2] for v in x["Fase"]], Fecha=lambda x: [f"{v:%d/%m/%Y}" if v else "" for v in x["Fecha"]])
            mostrar_alm(df_t[["Fase", "Material", "Unidad", "Meta_Unidad", "Precio", "Dif", "Fecha", "De", "Meta_Total", "Efecto"]], {"Fase": "Fase", "Material": "Material", "Unidad": "Und", "Meta_Unidad": "Precio meta (S/)", "Precio": "Precio real (S/)", "Dif": "Diferencia (%)", "Fecha": "Fecha", "De": "De dónde sale", "Meta_Total": "Meta del material (S/)", "Efecto": "Efecto si se compra todo a ese precio (S/)"})

def guardar_cierre(libro, fin_mes, usuario):
    nuevas = D.filas_cierre(datos_tablero(libro, fin_mes), fin_mes, usuario)
    if not nuevas: raise ValueError("Ningún proyecto tiene meta cargada todavía.")
    ws, enc = asegurar_columnas_hoja(libro, "Cierres_Mensuales", HOJAS_REQUERIDAS["Cierres_Mensuales"])
    previos = ws.get_all_values()
    i_p, i_c = enc.index("Proyecto"), enc.index("Cierre")
    claves = {(r["Proyecto"].strip().lower(), r["Cierre"]) for r in nuevas}
    conservar = [f for f in previos[1:] if any(str(c).strip() for c in f) and (str(f[i_p]).strip().lower(), str(f[i_c]).strip()) not in claves]
    escribir_hoja_completa(ws, [enc] + conservar + [fila_a_texto(r, enc) for r in nuevas], previos=previos)
    return len(nuevas)

@st.cache_data(ttl=900, max_entries=4, show_spinner="Leyendo el log…")
def leer_log(contenido): return D.leer_log_almacen(contenido)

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
    actuales = leer_tablas(libro, tuple(destino), ("Insumos_Proyecto",) if "Insumos_Proyecto" in destino else ())
    resumen, bitacora, ahora = [], [], D.ahora().strftime("%Y-%m-%d %H:%M:%S")
    for hoja, por_proy in destino.items():
        for nombre in [n for n, f in por_proy.items() if not f and hoja not in ("Cambios_Alcance", "Contratos_SC")]:
            if not D.del_proyecto(actuales.get(hoja), nombre).empty: resumen.append(f"⚠️ {hoja}: el formato de {nombre} está vacío y la base ya tiene datos; se conservaron.")
            por_proy.pop(nombre)
        if not por_proy: continue
        real = (detectar_hoja_fases(libro) or hoja) if hoja == "Fases_Proyecto" else hoja
        columnas = COLUMNAS_FASES if hoja == "Fases_Proyecto" else HOJAS_REQUERIDAS[hoja]
        ws_d, enc_d = asegurar_columnas_hoja(libro, real, columnas)
        if hoja == "Insumos_Proyecto": por_proy = {n: D.conservar_agregados(actuales, n, f) for n, f in por_proy.items()}
        filas = [fila_a_texto(f, enc_d) for lista in por_proy.values() for f in lista]
        reemplazar_filas_proyecto(ws_d, enc_d, list(por_proy), filas)
        resumen.append(f"✅ {real}: {len(filas)} filas de {', '.join(por_proy)}.")
        bitacora.append({"Fecha_Hora": ahora, "Usuario": usuario, "Hoja": real, "Modo": "Formatos SEM-PMO: " + ", ".join(por_proy), "Filas": len(filas), "Estado": "OK"})
    if bitacora:
        ws_l, enc_l = asegurar_columnas_hoja(libro, "ETL_Logs", HOJAS_REQUERIDAS["ETL_Logs"])
        escribir(ws_l, "append_rows", [fila_a_texto(b, enc_l) for b in bitacora])
    if nuevos: resumen.insert(0, f"✅ Proyectos agregados al maestro: {', '.join(nuevos)}.")
    for k, obra in {D.clave_obra(r["proyecto"]): r["proyecto"] for r in leidos}.items():
        nombre = por_nombre[k]["Nombre_Proyecto"]
        if nombre.strip().lower() != obra.strip().lower(): resumen.append(f"ℹ️ {obra} se guardó como «{nombre}», que es como figura en Maestro_Proyectos.")
    return resumen

def guardar_partidas(libro, proyecto, nuevas, elegidas, usuario, conserva_fechas=False):
    """Deja las partidas de la obra como en el presupuesto y pasa lo registrado a la que le toca. Sin lista nueva solo mueve registros. Todo va en una petición: entra completo o no cambia nada."""
    t = leer_tablas(libro, D.HOJAS_PARTIDAS, D.HOJAS_PARTIDAS)
    rep = D.repartir_partidas(t, proyecto, nuevas, elegidas, usuario, conserva_fechas)
    if rep["Faltan"]: raise ValueError(f"mientras revisabas entraron {cuantos(len(rep['Faltan']), 'registro')} en partidas que se separan. Ya salen en la lista: elige su partida y vuelve a guardar")
    hojas, celdas, abiertas = [], [], {}
    for hoja, filas in rep["Hojas"].items():
        ws, enc = asegurar_columnas_hoja(libro, hoja, HOJAS_REQUERIDAS[hoja])
        hojas.append((ws, *hoja_con_proyecto(ws, enc, [proyecto], [fila_a_texto({**f, "Proyecto": proyecto}, enc) for f in filas])))
    for hoja, fila, valores, reg in rep["Celdas"]:
        if hoja not in abiertas: ws, enc = asegurar_columnas_hoja(libro, hoja, HOJAS_REQUERIDAS[hoja]); abiertas[hoja] = (ws, enc, ws.get_all_values())
        ws, enc, hay = abiertas[hoja]; esta = dict(zip(enc, hay[fila - 1])) if fila <= len(hay) else {}
        if any(str(esta.get(c, "")).strip() != str(reg.get(c, "") if reg.get(c) is not None else "").strip() for c in ("Proyecto", "Id_Registro", "Codigo_Partida", "Contrato", "Item") if c in enc): raise ValueError(f"un registro de `{hoja}` cambió de lugar. Pulsa «Actualizar Datos» y vuelve a intentarlo")
        celdas += [(ws, fila, enc.index(c) + 1, v) for c, v in valores.items()]
    escribir_hojas_juntas(libro, hojas, celdas)
    agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": usuario, "Hoja": ", ".join([*rep["Hojas"], *abiertas]), "Modo": f"Partidas de {proyecto} como en el presupuesto: {len(rep['Separadas'])} sumadas se separaron, {len(elegidas)} registros pasaron a la suya", "Filas": sum(map(len, rep["Hojas"].values())) + len(rep["Celdas"]), "Estado": "OK"})
    return rep

def elegir_partidas(t, proyecto, sep, regs, clave):
    """Una tabla por cada partida sumada que tiene registros, para decir a cuál del presupuesto pasa cada uno. Devuelve {registro: partida}."""
    elegidas, por, nom = {}, {}, D.partidas_obra(t, proyecto)
    for r in regs: por.setdefault(r["Item"], []).append(r)
    for i, suyos in sorted(por.items(), key=lambda q: D.orden_item(q[0])):
        et = {f"{p['Item']} {p['Partida']} · {D.cant(p['Metrado'])} {p['Unidad']}": p["Item"] for p in sep[i]}; de = {v: k for k, v in et.items()}
        st.markdown(f"**{i} {re.sub(r' *[(][0-9]+ partidas[)]$', '', nom.get(i, {}).get('Partida', ''))}** · juntaba {len(et)} partidas · {cuantos(len(suyos), 'registro')}")
        todos = st.selectbox("Pasar todos a", list(et), index=None, placeholder="Opcional: elige una y se llenan todos", key=f"{clave}_t_{i}") if len(suyos) > 3 else None
        base = pd.DataFrame([{"Registro": f"{r['Tipo']} {r['Fecha']:%d/%m/%Y}" if r["Fecha"] else r["Tipo"], "Detalle": r["Detalle"], "Cantidad": f"{D.cant(r['Cantidad'])} {r['Unidad']}".strip() if r["Cantidad"] else "", "Pasa": todos or de.get(r["Propuesta"]), "Por": "" if todos else r["Por_Que"]} for r in suyos]).astype({"Pasa": "string"})
        ed = st.data_editor(base, key=f"{clave}_e_{i}_{todos}_{len(suyos)}", hide_index=True, use_container_width=True, disabled=["Registro", "Detalle", "Cantidad", "Por"], column_config={
            "Registro": st.column_config.TextColumn(width=150), "Detalle": st.column_config.TextColumn("Qué dice", width=210), "Cantidad": st.column_config.TextColumn(width=85), "Pasa": st.column_config.SelectboxColumn("Pasa a esta partida", options=list(et), width=400), "Por": st.column_config.TextColumn("Propuesta", width=125, help="Por qué la app propone esa partida. Vacío: no hay una clara y la eliges tú.")})
        elegidas.update({r["Clave"]: et[v] for r, v in zip(suyos, ed["Pasa"]) if isinstance(v, str) and v in et})
    return elegidas

def separar_partidas(libro, t, proyecto, r, usuario):
    """Las partidas de una obra que estaban sumadas, de vuelta a como están en el presupuesto: qué cambia, a dónde va lo registrado y el botón para guardar."""
    antes, guarda = D.del_proyecto(t["Partidas_Proyecto"], proyecto), r["conserva_fechas"]
    nuevas = D.con_fechas_de_app(t, proyecto, r["tablas"]["Partidas_Proyecto"]) if guarda else r["tablas"]["Partidas_Proyecto"]
    sep, regs = D.registros_sumados(t, proyecto, nuevas)
    st.markdown(f"#### 🧩 {proyecto}: cada partida como en el presupuesto")
    st.markdown(f"Hoy la app tiene {cuantos(len(sep), 'partida')} que {'junta' if len(sep) == 1 else 'juntan'} varias del presupuesto y {'suma' if len(sep) == 1 else 'suman'} sus metrados. Con este archivo cada una va por separado. **Ningún registro de obra se borra ni cambia su cantidad.**")
    elegidas = {}
    if regs:
        st.markdown(f"Hay {cuantos(len(regs), 'registro')} en esas partidas. Revisa a cuál pasa cada uno; donde la app encontró una clara, ya la propone.")
        elegidas = elegir_partidas(t, proyecto, sep, regs, f"sep_{D.norm(proyecto)}")
    else: st.success("Ningún registro de obra está en las partidas que se separan: nada que revisar.")
    queda = D.con_reparto(t, proyecto, D.repartir_partidas(t, proyecto, r["tablas"]["Partidas_Proyecto"], elegidas, usuario, guarda))
    ap = [D.avance_partidas(x, proyecto) for x in (t, queda)]; pct = lambda a, c: f"{a[c].sum() / a['Total_Meta'].sum():.2%}" if a["Total_Meta"].sum() else "—"
    fechas = lambda a: (min((f for f in a["Inicio_LB"] if f), default=None), max((f for f in a["Fin_LB"] if f), default=None))
    st.dataframe(pd.DataFrame([{"Partidas": n_, "Cantidad": f"{len(a):,}", "Presupuesto (S/)": f"{a['Total_Meta'].sum():,.2f}", "Avance real": pct(a, "Valor_Ganado"), "Avance planificado": pct(a, "Valor_Plan"), "Con avance": f"{int((a['Acumulado'] > 0).sum())}", "Planificado": " al ".join(f"{f:%d/%m/%Y}" for f in fechas(a) if f)} for n_, a in zip(("Como están", "Como quedan"), ap)]), use_container_width=True, hide_index=True)
    eran = {str(i).strip(): (a, b) for i, a, b in zip(antes["Item"], antes["Inicio_LB"].map(D.a_fecha), antes["Fin_LB"].map(D.a_fecha))}
    mueve = sum((D.a_fecha(p["Inicio_LB"]), D.a_fecha(p["Fin_LB"])) != (eran.get(p["Item"]) or eran.get(p["Item"].rsplit(".", 1)[0])) for p in nuevas)
    st.caption("Las fechas de las partidas no cambian." if not mueve else f"Cambian las fechas de {mueve:,} partidas: quedan las de este archivo." if mueve > 1 else "Cambian las fechas de una partida: quedan las de este archivo.")
    if abs(ap[0]["Total_Meta"].sum() - ap[1]["Total_Meta"].sum()) > 1: st.warning("El presupuesto del archivo no es el mismo que tiene la app. Revísalo antes de guardar.")
    sale = {str(i).strip() for i in antes["Item"]} - {p["Item"] for p in nuevas} - set(sep)
    if sale: st.warning(f"El archivo no trae {cuantos(len(sale), 'partida')} que la app sí tiene: {', '.join(sorted(sale, key=D.orden_item)[:12])}.")
    nacen = {p["Item"] for h in sep.values() for p in h}
    pasa = [f"{x['Item']} {x['Nombre']}: {D.cant(x['Acumulado'])} de {D.cant(x['Metrado'])} {x['Unidad']}" for x in ap[1].to_dict(orient="records") if x["Item"] in nacen and x["Acumulado"] > x["Metrado"] * 1.001]
    if pasa: st.warning("Con lo que elegiste, estas pasan del metrado de su presupuesto: " + "; ".join(pasa[:8]) + ("…" if len(pasa) > 8 else ".") + " Revisa si algún registro va en otra.")
    faltan = len(regs) - len(elegidas)
    if faltan: st.info(f"Falta elegir la partida de {cuantos(faltan, 'registro')}.")
    if st.button(f"💾 Guardar las partidas de {proyecto}", type="primary", key=f"btn_sep_{D.norm(proyecto)}", disabled=bool(faltan or sale)):
        try:
            with st.spinner("Guardando en Google Sheets…"): guardar_partidas(libro, proyecto, r["tablas"]["Partidas_Proyecto"], elegidas, usuario, guarda)
        except Exception as e: st.error(f"No se guardó nada: {e}.")
        else: return f"✅ {proyecto}: {len(nuevas):,} partidas, una por una como en el presupuesto." + (f" {cuantos(len(regs), 'registro')} de obra {'pasó' if len(regs) == 1 else 'pasaron'} a la suya." if regs else "")

def guardar_fechas_obra(libro, proyecto, inicio, fin, mover, usuario):
    """Fechas contractuales de la obra y, con «mover», el planificado corrido a esa fecha de inicio. Todo entra junto o no entra nada."""
    t = leer_tablas(libro, ("Maestro_Proyectos", "Partidas_Proyecto", "Curva_S", "Paquetes_SC", "Plan_Compras"), ("Partidas_Proyecto", "Curva_S", "Paquetes_SC", "Plan_Compras"))
    nuevas, r, error = D.mover_linea_base(t, proyecto, inicio) if mover else ({}, {}, "")
    if error: raise ValueError(error)
    ws, enc = asegurar_columnas_hoja(libro, "Maestro_Proyectos", HOJAS_REQUERIDAS["Maestro_Proyectos"])
    i_n = enc.index("Nombre_Proyecto")
    suyas = [n for n, f in enumerate(ws.get_all_values(), 1) if n > 1 and len(f) > i_n and str(f[i_n]).strip().lower() == proyecto.strip().lower()]
    if len(suyas) != 1: raise ValueError(f"«{proyecto}» no está una sola vez en Maestro_Proyectos. No se cambió nada")
    hojas = []
    for hoja, filas in nuevas.items():
        ws_h, enc_h = asegurar_columnas_hoja(libro, hoja, HOJAS_REQUERIDAS[hoja])
        hojas.append((ws_h, *hoja_con_proyecto(ws_h, enc_h, [proyecto], [fila_a_texto(f, enc_h) for f in filas])))
    escribir_hojas_juntas(libro, hojas, [(ws, suyas[0], enc.index(c) + 1, v.isoformat()) for c, v in (("Inicio", inicio), ("Fin", fin))])
    plan = f"; planificado del {r['Inicio_Antes']} al {r['Fin_Antes']} pasa a {r['Inicio']} al {r['Fin']}" if r else ""
    agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": usuario, "Hoja": "Maestro_Proyectos" + "".join(f", {h}" for h in nuevas), "Modo": f"Fechas de {proyecto}: contrato del {inicio} al {fin}{plan}", "Filas": 1 + sum(len(f) for f in nuevas.values()), "Estado": "OK"})
    return r

def guardar_celulares(libro, celulares):
    # Solo se toca la columna Celular: el resto de Usuarios_Roles queda como está.
    ws, enc = asegurar_columnas_hoja(libro, "Usuarios_Roles", ["Celular"])
    col_mail = next((i for i, c in enumerate(enc) if normalizar_texto(c) in ("email", "correo")), None)
    if col_mail is None: raise ValueError("Usuarios_Roles no tiene columna Email. No se cambió nada.")
    pet = []
    for n, f in enumerate(ws.get_all_values()[1:], 2):
        mail = str(f[col_mail]).strip().lower() if col_mail < len(f) else ""
        if mail in celulares: pet.append({"range": gspread.utils.rowcol_to_a1(n, enc.index("Celular") + 1), "values": [[celulares[mail]]]})
    if pet: escribir(ws, "batch_update", pet, value_input_option="RAW")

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
        y=alt.Y("Valor:Q", title=eje, scale=alt.Scale(zero=True), axis=alt.Axis(tickCount=5, **EJES_GRAFICO)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=list(series), range=[c for _, c in series.values()]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
        tooltip=["Fecha", "Serie", alt.Tooltip("Valor:Q", title=eje, format=",.1f"), "Elementos"])
    if ppto is not None and not volumen:
        ref = alt.Chart(pd.DataFrame({"Valor": [ppto], "Texto": [f"Presupuestado {ppto:g} %"]}))
        g = g + ref.mark_rule(strokeDash=[6, 4], strokeWidth=2, color=COLORES["texto"]).encode(y="Valor:Q") + ref.mark_text(align="left", dy=-8, color=COLORES["texto"], fontSize=11).encode(y="Valor:Q", x=alt.value(6), text="Texto:N")
    st.altair_chart(g.properties(height=260, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def eje_fechas(dias, titulo="Semana al"):
    """Eje de fechas con marcas en las semanas medidas, unas nueve como máximo."""
    f = sorted(set(dias)); paso = max(1, -(-len(f) // 9))
    return alt.X("Dia:T", title=titulo, axis=alt.Axis(format="%d/%m/%y" if (f[-1] - f[0]).days > 300 else "%d/%m", values=[alt.DateTime(year=x.year, month=x.month, date=x.day) for x in f[::-1][::paso]], labelAngle=0, labelOverlap=True, **{**EJES_GRAFICO, "grid": False}))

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

def grafico_material(df, unidad):
    """Ingresos y salidas de un material, acumulados por semana: la distancia entre las dos líneas es lo que queda en el almacén."""
    d = pd.DataFrame([{"Dia": pd.Timestamp(r["Semana_al"]), "Serie": s, "Valor": r[s], "Queda": r["Ingresos"] - r["Salidas"]} for r in df.to_dict(orient="records") for s in ("Ingresos", "Salidas")])
    g = alt.Chart(d).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70, filled=True)).encode(
        x=eje_fechas(d["Dia"]), y=alt.Y("Valor:Q", title=f"{unidad} acumulados", scale=alt.Scale(domainMin=0), axis=alt.Axis(tickCount=5, format=",.0f", **EJES_GRAFICO)),
        color=alt.Color("Serie:N", scale=alt.Scale(domain=["Ingresos", "Salidas"], range=[C_PLANO, C_MIXERS]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
        tooltip=[alt.Tooltip("Dia:T", title="Semana al", format="%d/%m/%Y"), "Serie", alt.Tooltip("Valor:Q", title="Acumulado", format=",.2f"), alt.Tooltip("Queda:Q", title="Ingresos menos salidas", format=",.2f")])
    st.altair_chart(g.properties(height=280, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def mes_corto(f): return f"{['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic'][f.month - 1]}-{f:%y}"

def grafico_stock_mes(df):
    """Valor del almacén al cierre de cada mes: lo comprado que todavía no se usa."""
    d = pd.DataFrame([{"Mes": mes_corto(r["Mes"]), "Valor": r["Previsto"], "Ingresos": r["Ingresos"], "Consumido": r["Consumido"]} for r in df.to_dict(orient="records")])
    g = alt.Chart(d).mark_line(strokeWidth=2, color=C_DESP_DIA, point=alt.OverlayMarkDef(size=75, filled=True, color=C_DESP_DIA)).encode(
        x=alt.X("Mes:O", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelOverlap=True, **{**EJES_GRAFICO, "grid": False})), y=alt.Y("Valor:Q", title="Gasto previsto al cierre (S/)", scale=alt.Scale(domainMin=0), axis=alt.Axis(tickCount=5, format=",.0f", **EJES_GRAFICO)),
        tooltip=["Mes", alt.Tooltip("Valor:Q", title="Gasto previsto (S/)", format=",.0f"), alt.Tooltip("Ingresos:Q", title="Ingresó (S/)", format=",.0f"), alt.Tooltip("Consumido:Q", title="Consumido (S/)", format=",.0f")])
    st.altair_chart(g.properties(height=240, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def grafico_spi(df):
    """SPI acumulado de cada semana, con la referencia de 1."""
    d = pd.DataFrame([{"Dia": pd.Timestamp(r["Fecha"]), "SPI": r["SPI"]} for r in df.to_dict(orient="records")])
    g = alt.Chart(d).mark_line(strokeWidth=2, color=C_DESP_DIA, point=alt.OverlayMarkDef(size=60 if len(d) <= 40 else 25, filled=True, color=C_DESP_DIA)).encode(
        x=eje_fechas(d["Dia"]), y=alt.Y("SPI:Q", title="SPI", scale=alt.Scale(domain=[0, max(1.2, float(d["SPI"].max()) * 1.05)]), axis=alt.Axis(tickCount=5, format=".2f", **EJES_GRAFICO)),
        tooltip=[alt.Tooltip("Dia:T", title="Al", format="%d/%m/%Y"), alt.Tooltip("SPI:Q", format=".2f")])
    ref = alt.Chart(pd.DataFrame({"SPI": [1.0], "Texto": ["1.00 = según plan"]}))
    g = g + ref.mark_rule(strokeDash=[6, 4], strokeWidth=2, color=COLORES["texto"]).encode(y="SPI:Q") + ref.mark_text(align="left", dy=-8, color=COLORES["texto"], fontSize=11).encode(y="SPI:Q", x=alt.value(6), text="Texto:N")
    st.altair_chart(g.properties(height=230, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

# ---------- Oficina Técnica: contratos, cambios y RFI. Los mismos colores en sus pantallas, en el panel de la obra y en el tablero ----------
C_VAL, C_APROBAR, C_SIN_VAL, C_RESTO, C_EJEC, C_MAS, C_MENOS = "#0f8a6a", "#7a62d6", "#d4550f", "#dfe6e7", "#1f7fd1", "#d4550f", "#1f7fd1"
C_ESTADO = ("#0f8a6a", "#d99a00", "#b8322a", "#9aa8ad")  # cerrado, en curso, vencido, rechazado
C_ESPERA = ("#1f7fd1", "#d99a00", "#b8322a")  # de hoy, 1 o 2 días, 3 días o más
PLURAL_LOG = {"Adicional": "Adicionales", "Deductivo": "Deductivos", "Orden de cambio": "Órdenes de cambio", "RFI": "RFI"}

def leyenda_html(series): return '<div style="font-size:12px;color:var(--suave);margin-bottom:14px;">' + "".join(f'<span style="display:inline-flex;align-items:center;gap:6px;margin-right:16px;"><span style="width:10px;height:10px;border-radius:3px;background:{c};"></span>{html.escape(n)}</span>' for n, c in series) + "</div>" if series else ""

def tarjeta_grafico(titulo, series, cuerpo, nota=""):
    st.markdown(f'<div style="background:var(--tarjeta);border:1px solid var(--linea);border-radius:14px;padding:18px;margin-bottom:12px;"><div style="font-size:13.5px;font-weight:800;color:var(--texto);margin-bottom:8px;">{titulo}</div>{leyenda_html(series)}{cuerpo}' + (f'<div style="font-size:11.5px;color:var(--suave);">{html.escape(nota)}</div>' if nota else "") + "</div>", unsafe_allow_html=True)

def fila_grafico(nombre, valor, detalle, barra, ayuda=""):
    return (f'<div title="{html.escape(ayuda or nombre, quote=True)}" style="margin-bottom:14px;"><div style="display:flex;justify-content:space-between;gap:8px;font-size:12.5px;color:var(--texto);font-weight:600;"><span>{html.escape(nombre)}</span><span style="white-space:nowrap;font-variant-numeric:tabular-nums;">{html.escape(valor)}</span></div>'
            + (f'<div style="font-size:11.5px;color:var(--suave);margin-bottom:4px;">{html.escape(detalle)}</div>' if detalle else "") + barra + "</div>")

def tramos_html(tramos, tope):
    """Barra de tramos: [(valor, color, texto de adentro)]."""
    return '<div style="display:flex;gap:2px;margin-top:4px;">' + "".join(f'<div style="width:{v / tope * 100:.2f}%;min-width:{22 if t else 3}px;box-sizing:border-box;height:{18 if t else 14}px;line-height:18px;text-align:center;font-size:11.5px;font-weight:700;color:{"#1d2327" if c in (C_ESTADO[1], C_ESTADO[3], C_RESTO) else "#ffffff"};background:{c};border-radius:2px;">{t}</div>' for v, c, t in tramos if v > 0) + "</div>"

def render_estado_contratos(filas, tope_filas=10):
    cuerpo = ""
    for r in filas[:tope_filas]:
        tope = max(r["Vigente"], r["Valorizado"] + r["Por_Aprobar"] + r["Sin_Valorizar"]) or 1; base = r["Vigente"] or tope
        partes = [("valorizado", r["Valorizado"], C_VAL), ("por aprobar", r["Por_Aprobar"], C_APROBAR), ("sin valorizar", r["Sin_Valorizar"], C_SIN_VAL), ("falta ejecutar", r["Por_Ejecutar"], C_RESTO)]
        detalle = " · ".join(f"{v / base * 100:.1f} % {n}" for n, v, _ in partes if v > 0) + (f" · ⚠️ pasa del contrato en S/ {r['Excede']:,.0f}" if r["Excede"] > 1 else "")
        cuerpo += fila_grafico(f"{r['SC']} · {r['Contrato']}", f"S/ {r['Vigente']:,.0f}", detalle, tramos_html([(v, c, "") for _, v, c in partes], tope), f"{r['SC']} · {r['Contrato']}: " + ", ".join(f"{n} S/ {v:,.0f}" for n, v, _ in partes))
    tarjeta_grafico("📑 Estado de cada contrato", [("Valorizado", C_VAL), ("Por aprobar", C_APROBAR), ("Ejecutado sin valorizar", C_SIN_VAL), ("Falta ejecutar", C_RESTO)] if filas else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">Todavía no hay contratos con monto.</div>', f"Los {tope_filas} de mayor monto, de {len(filas)}." if len(filas) > tope_filas else "")

def render_estado_log(filas, montos):
    tope, cuerpo = max((sum(r["N"]) for r in filas), default=1), ""
    for r in filas:
        nombres = ["aprobado", "en evaluación", "vencido", "rechazado"] if r["Tipo"] != "RFI" else ["respondido", "en plazo", "vencido", ""]
        partes = [(n, c, m, nom) for n, c, m, nom in zip(r["N"], C_ESTADO, r["Monto"], nombres) if n]
        cuerpo += fila_grafico(PLURAL_LOG[r["Tipo"]], str(sum(r["N"])), " · ".join((f"{n} {nom}" if nom.startswith("en ") else cuantos(n, nom)) + (f" (S/ {m:,.0f})" if montos and m else "") for n, _, m, nom in partes), tramos_html([(n, c, str(n)) for n, c, *_ in partes], tope))
    tarjeta_grafico("🚦 Estado de cambios y RFI", list(zip(D.ESTADOS_LOG, C_ESTADO)) if filas else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">Todavía no hay nada registrado.</div>')

def render_incidencia(filas, tope_filas=8):
    """Barras a los dos lados del cero: a la derecha lo que suma al contrato y a la izquierda lo que resta, en % de su monto original."""
    p = lambda r, c: r[c] / r["Monto"] * 100
    tope, cuerpo = max((max(p(r, "Adicional") + p(r, "Adicional_Eval"), p(r, "Deductivo") + p(r, "Deductivo_Eval")) for r in filas), default=1) or 1, ""
    lado = lambda a, b, color, izq: f'<div style="flex:1;display:flex;gap:2px;justify-content:{"flex-end" if izq else "flex-start"};">' + "".join(f'<div style="width:{v / tope * 100:.2f}%;min-width:3px;height:14px;background:{color};opacity:{o};border-radius:2px;"></div>' for v, o in (((b, .45), (a, 1)) if izq else ((a, 1), (b, .45))) if v > 0) + "</div>"
    for r in filas[:tope_filas]:
        det = " · ".join(f"{s} S/ {r[c]:,.0f} {n}" for c, s, n in (("Adicional", "+", "aprobado"), ("Adicional_Eval", "+", "en evaluación"), ("Deductivo", "−", "aprobado"), ("Deductivo_Eval", "−", "en evaluación")) if r[c] > 0)
        neto = p(r, "Adicional") - p(r, "Deductivo")
        cuerpo += fila_grafico(f"{r['SC']} · {r['Contrato']}", f"{'−' if neto <= -.05 else '+' if neto >= .05 else ''}{abs(neto):.1f} %", det, f'<div style="display:flex;margin-top:4px;">{lado(p(r, "Deductivo"), p(r, "Deductivo_Eval"), C_MENOS, True)}<div style="width:2px;background:#8b979c;margin:-2px 2px;"></div>{lado(p(r, "Adicional"), p(r, "Adicional_Eval"), C_MAS, False)}</div>')
    tarjeta_grafico("⚖️ Cuánto cambió cada contrato", [("Deductivo (resta)", C_MENOS), ("Adicional (suma)", C_MAS)] if filas else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">Ningún contrato tiene adicionales ni deductivos.</div>', "El % es lo aprobado sobre el monto original. El tramo claro espera aprobación." if filas else "")

def render_rfi_espera(filas, tope_filas=8):
    tope = max((r["Dias"] for r in filas), default=1) or 1
    cuerpo = "".join(fila_grafico(f"{'🔴' if r['Vencido'] else '🟡'} {r['Numero']} · {r['Dirigido_A'] or 'Sin destinatario'}", f"{cuantos(r['Dias'], 'día')}{', vencido' if r['Vencido'] else ''}", r["Asunto"], tramos_html([(max(r["Dias"], .01), C_ESTADO[2 if r["Vencido"] else 1], "")], tope), f"{r['Numero']}: {r['Asunto']}" + (f". Límite {r['Fecha_Limite']:%d/%m/%Y}" if r["Fecha_Limite"] else "")) for r in filas[:tope_filas])
    tarjeta_grafico("⏳ RFI que esperan respuesta", [("En plazo", C_ESTADO[1]), ("Vencido", C_ESTADO[2])] if filas else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">✅ No hay RFI sin responder.</div>', f"Los {tope_filas} más antiguos, de {len(filas)}." if len(filas) > tope_filas else "")

def grafico_ot(clave, titulo, filas, series, eje, f, vacio):
    """Dos líneas acumuladas con marcadores, dentro de una tarjeta como las demás. series = {columna: (nombre, color)}."""
    with st.container(key=f"tarjeta_{clave}"):
        st.markdown(f'<div style="font-size:13.5px;font-weight:800;color:var(--texto);margin-bottom:4px;">{titulo}</div>' + ("" if filas else f'<div style="font-size:12.5px;color:var(--suave);padding:6px 0 16px;">{vacio}</div>'), unsafe_allow_html=True)
        if not filas: return
        d = pd.DataFrame([{"Dia": pd.Timestamp(r["Fecha"]), "Serie": n, "Valor": r[c]} for r in filas for c, (n, _) in series.items()])
        g = alt.Chart(d).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70, filled=True)).encode(
            x=eje_fechas(d["Dia"], "Corte al"), y=alt.Y("Valor:Q", title=eje, scale=alt.Scale(domainMin=0), axis=alt.Axis(tickCount=4, tickMinStep=1, format=f, **EJES_GRAFICO)),
            color=alt.Color("Serie:N", scale=alt.Scale(domain=[n for n, _ in series.values()], range=[c for _, c in series.values()]), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
            tooltip=[alt.Tooltip("Dia:T", title="Al", format="%d/%m/%Y"), "Serie", alt.Tooltip("Valor:Q", title=eje, format=f)])
        st.altair_chart(g.properties(height=230, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def grafico_valorizado(filas): grafico_ot("valorizado", "📈 Ejecutado contra valorizado", filas, {"Ejecutado": ("Ejecutado", C_EJEC), "Valorizado": ("Valorizado y aprobado", C_VAL)}, "S/ acumulados, sin IGV", ",.0f", "Aparece cuando un SC con contrato y precios tenga avance aprobado.")
def grafico_rfi(filas): grafico_ot("rfi", "💬 RFI enviados y respondidos", filas, {"Enviados": ("Enviados", C_MIXERS), "Respondidos": ("Respondidos", C_PLANO)}, "RFI acumulados", ",.0f", "Aparece con el primer RFI.")

def dibujar_ot(g, montos):
    """Los gráficos de Oficina Técnica en el panel de la obra. Quien no ve montos solo ve cambios y RFI."""
    if montos:
        a, b = st.columns(2)
        with a: render_estado_contratos(g["contratos"])
        with b: grafico_valorizado(g["curva"])
    dibujar_log(g, montos)

def dibujar_log(g, montos):
    a, b = st.columns(2)
    with a:
        render_estado_log(g["estado"], montos)
        if montos: render_incidencia(g["incidencia"])
    with b:
        render_rfi_espera(g["espera"])
        grafico_rfi(g["rfi"])

# ---------- Ingeniería: los mismos colores de estado que Oficina Técnica ----------
ICONO_ING = {"No iniciado": "⚪", "En desarrollo": "🟡", "En revisión": "🟣", "Observado": "✏️", "Aprobado": "🟢", "Cerrado": "🔒", "Vencido": "🔴", "Pendiente": "⚪", "Recibido": "🟢", "No aplica": "➖", "Aprobada": "🟢", "Observada": "✏️", "Reemplazada": "⚫", "Vigente": "🟢",
             "Identificada": "⚪", "En evaluación": "🟡", "Pendiente de validación técnica": "🟣", "Pendiente de aprobación": "🟠", "En implementación": "🔵", "Implementada": "✅", "Verificada": "☑️", "Rechazada": "⚫",
             "Abierta": "⚪", "Asignada": "🟡", "Resuelta": "🟢", "Cerrada": "🔒", "Por resolver": "⚪", "Por validar": "🟣", "Validada": "🟢", "Incorporada": "✅", "Descartada": "⚫", "Crítica": "🔴", "Alta": "🟠", "Media": "🟡", "Baja": "⚪"}
PASOS_INTER = {"resolver": "Enviar solución", "aceptar": "Aceptar solución", "devolver": "Devolver", "verificar": "Ya está en los planos", "cerrar": "Cerrar", "reabrir": "Volver a abrir"}
PASOS_CONS = {"validar": "Validar técnicamente", "devolver": "Devolver", "incorporar": "Ya está en los planos", "descartar": "Descartar", "reabrir": "Volver a abrir"}
C_NIVEL = ("#0f8a6a", "#1f7fd1", "#d99a00")  # implementado, aprobado y en evaluación: los mismos en todos los gráficos de valor
PASOS_VALOR = {"economica": "Validar costos", "tecnica": "Validar técnicamente", "aprobar": "Aprobar", "observar": "Devolver con observación", "rechazar": "Rechazar", "iniciar": "Empezar a implementar", "implementar": "Ya está en los planos", "verificar": "Comprobar el ahorro", "reabrir": "Devolver a evaluación"}
ICONO_ETAPA = {"Sin anteproyecto": "⚪", "Recepción con pendientes": "🟠", "Por planificar": "🔵", "Ingeniería en desarrollo": "🟡", "Ingeniería aprobada": "🟢"}

def con_icono(estado): return f"{ICONO_ING.get(estado, '⚪')} {estado}"

def render_estado_ing(esps):
    """Una barra por especialidad: cuántos de sus entregables están en cada estado. Todas ocupan el mismo ancho para comparar proporciones."""
    colores, cuerpo = (C_ESTADO[0], C_ESTADO[1], C_ESTADO[2], C_ESTADO[3]), ""
    for e in esps:
        n = e["Entregables"]; det = " · ".join(f"{k} {nom}" for k, nom in zip(e["Grupos"], ("aprobados" if e["Grupos"][0] != 1 else "aprobado", "en curso", "observados o vencidos" if e["Grupos"][2] != 1 else "observado o vencido", "sin iniciar")) if k)
        cuerpo += fila_grafico(e["Especialidad"], f"{e['Avance']:.0f} %", det or "Sin entregables", tramos_html([(k, c, str(k)) for k, c in zip(e["Grupos"], colores)], n) if n else "", f"{e['Especialidad']}: {cuantos(n, 'entregable')}, avance {e['Avance']:.1f} %")
    tarjeta_grafico("📐 Avance por especialidad", list(zip(I.GRUPOS, colores)) if esps else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">Todavía no hay especialidades.</div>', "Las barras cuentan entregables; el % es su avance." if esps else "")

def render_alertas_ing(filas, tope_filas=8):
    def linea(a):
        if a["Dias"] > 0: cuando = cuantos(a["Dias"], "día") + (" tarde" if a["Nivel"] == 2 else "")
        elif a["Detalle"].startswith("Vence el"): cuando = "hoy" if a["Dias"] == 0 else "en " + cuantos(-a["Dias"], "día")
        else: cuando = ""
        det = html.escape(a["Detalle"] + (" · " + a["Responsable"] if a["Responsable"] else ""))
        return (f'<div style="display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-top:1px solid var(--linea);"><div style="min-width:0;"><div style="font-size:12.5px;font-weight:600;color:var(--texto);">{"🔴" if a["Nivel"] == 2 else "🟡"} {html.escape(a["Titulo"])}</div>'
                   f'<div style="font-size:11.5px;color:var(--suave);">{det}</div></div><div style="white-space:nowrap;font-size:12px;font-weight:600;color:var(--texto);">{cuando}</div></div>')
    cuerpo = "".join(map(linea, filas[:tope_filas])); resto = filas[tope_filas:]
    if resto: cuerpo += f'<details><summary style="cursor:pointer;padding:8px 0;border-top:1px solid var(--linea);font-size:12.5px;font-weight:600;color:var(--texto);">Ver {"las otras " + str(len(resto)) if len(resto) > 1 else "la que falta"}</summary>{"".join(map(linea, resto))}</details>'
    tarjeta_grafico(f"🔔 Lo que pide atención ({len(filas)})", [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">✅ Nada vencido, observado ni por vencer en los próximos días.</div>', "")
def grafico_entregables(filas): grafico_ot("entregables", "📈 Entregables comprometidos y aprobados", filas, {"Comprometidos": ("Comprometidos", C_PLANO), "Aprobados": ("Aprobados", C_MIXERS)}, "Entregables acumulados", ",.0f", "Aparece cuando los entregables tengan fecha comprometida.")

def grafico_cronograma(filas, corte):
    """Una barra por fila, del inicio a la fecha comprometida, con el color de su situación. El rombo es la fecha en que se aprobó."""
    d = pd.DataFrame([{"Nombre": f["Nombre"], "Inicio": pd.Timestamp(f["Inicio"] or f["Comprometida"] - timedelta(days=1)), "Fin": pd.Timestamp(f["Comprometida"]), "Real": pd.Timestamp(f["Fecha_Real"]) if f["Fecha_Real"] else pd.NaT, "Estado": I.GRUPOS[f["Grupo"]], "Detalle": f["Estado"], "Avance": f["Avance"], "Responsable": f["Responsable"] or "Sin responsable"} for f in filas])
    y = alt.Y("Nombre:N", sort=None, title=None, axis=alt.Axis(labelLimit=290, labelColor=COLORES["texto"], domain=False, ticks=False))
    eje = alt.Axis(format="%d/%m/%y", labelOverlap=True, tickCount=8, **EJES_GRAFICO)
    ayuda = ["Nombre", "Detalle", "Responsable", alt.Tooltip("Inicio:T", format="%d/%m/%Y"), alt.Tooltip("Fin:T", title="Comprometida", format="%d/%m/%Y"), alt.Tooltip("Real:T", title="Aprobado", format="%d/%m/%Y"), alt.Tooltip("Avance:Q", title="Avance (%)", format=".0f")]
    g = alt.Chart(d).mark_bar(cornerRadius=4, height=14).encode(y=y, x=alt.X("Inicio:T", title=None, axis=eje), x2="Fin:T", tooltip=ayuda, color=alt.Color("Estado:N", scale=alt.Scale(domain=I.GRUPOS, range=list(C_ESTADO)), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"], labelLimit=260, offset=18, columns=2)))
    if d["Real"].notna().any(): g += alt.Chart(d[d["Real"].notna()]).mark_point(shape="diamond", size=90, filled=True, color=COLORES["texto"], stroke="#ffffff", strokeWidth=1, opacity=1).encode(y=y, x="Real:T", tooltip=ayuda)
    hoy = alt.Chart(pd.DataFrame({"Hoy": [pd.Timestamp(corte)], "Texto": ["Hoy"]}))
    g += hoy.mark_rule(strokeWidth=2, strokeDash=[5, 4], color=COLORES["texto"]).encode(x="Hoy:T") + hoy.mark_text(baseline="bottom", dy=-4, color=COLORES["texto"], fontSize=11, fontWeight="bold").encode(x="Hoy:T", y=alt.value(0), text="Texto:N")
    st.altair_chart(g.properties(height=28 * len(d) + 90, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)

def metricas_valor(z):
    """Nuestro aporte en cuatro números: de cuánto parte el ratio, en cuánto va, hasta dónde puede bajar y cuánto es en soles."""
    k, s, est = st.columns(4), lambda x: f"S/ {x:,.2f}", z["Origen"] == "Estimado"
    if not z["Hay_Ratio"]:  # todavía sin ratio de partida: el aporte ya se puede ver, en soles y por m²
        k[0].metric("Ahorro logrado, por m²", s(z["M2"][0] + z["M2"][1]), help="Lo aprobado y lo implementado, entre el área construida."); k[1].metric("Ahorro logrado", f"S/ {z['Firme']:,.0f}"); k[2].metric("En evaluación, por m²", s(z["M2"][2]), help="Es potencial: todavía no cuenta."); k[3].metric("En evaluación", f"S/ {z['Ahorro'][2]:,.0f}"); return
    k[0].metric("Ratio estimado, por m²" if est else "Ratio de partida, por m²", s(z["Partida"]), help="Estimado mientras no haya presupuesto. " + z["Sustento"] if est else "El presupuesto de partida entre el área construida.")
    k[1].metric("Va quedando en, por m²", s(z["Hoy"]), delta=f"{z['Hoy'] - z['Partida']:,.2f} ({(z['Hoy'] / z['Partida'] - 1) * 100:.2f} %)" if z["Firme"] else None, delta_color="inverse", help="Con los ahorros aprobados y los implementados.")
    k[2].metric("Podría llegar a, por m²", s(z["Podria"]), delta=f"{z['Podria'] - z['Hoy']:,.2f} más" if z["Ahorro"][2] else None, delta_color="inverse", help="Si se aprueba todo lo que hoy está en evaluación. Es potencial: todavía no cuenta.")
    k[3].metric("Ahorro logrado", f"S/ {z['Firme']:,.0f}", help="Suma de lo que ya está en los planos y lo aprobado que falta incorporar.")
    st.caption(f"Implementado, ya en los planos: S/ {z['Ahorro'][0]:,.0f} · Aprobado por implementar: S/ {z['Ahorro'][1]:,.0f} · En evaluación: S/ {z['Ahorro'][2]:,.0f}. Montos en {z['Base'][0].lower()}{z['Base'][1:]}, sobre {z['Area']:,.2f} m² construidos.")
    if est: st.caption(f"📌 El ratio de partida es **estimado**: {z['Sustento']}. Se reemplaza cuando haya presupuesto; el ahorro en soles no cambia.")
    elif z["Incluido"]: st.caption(f"El presupuesto recibido, S/ {z['Presupuesto']:,.0f}, ya traía descontado S/ {z['Incluido']:,.0f} de {', '.join(z['Dentro'])}: se suma de vuelta al punto de partida para no contarlo dos veces." + (f" El estimado inicial era S/ {z['Estimado']:,.2f} por m²." if z["Estimado"] else ""))
    elif z["Estimado"]: st.caption(f"El estimado inicial era S/ {z['Estimado']:,.2f} por m².")

def grafico_ratio(filas, partida, estimado=False):
    """Cuánto le vamos bajando al ratio: parte de cero y sube en escalón cada vez que se aprueba o se implementa una propuesta."""
    nombres, colores = ["Aprobado", "Implementado"], [C_NIVEL[1], C_NIVEL[0]]
    with st.container(key="tarjeta_ratio"):
        st.markdown('<div style="font-size:13.5px;font-weight:800;color:var(--texto);margin-bottom:4px;">📉 Cuánto le vamos bajando al ratio</div>', unsafe_allow_html=True)
        d = pd.DataFrame([{"Dia": pd.Timestamp(r["Fecha"]), "Serie": n, "Valor": round(partida - r[c], 4), "Queda": r[c]} for r in filas for c, n in zip(("Aprobado", "Implementado"), nombres)])
        marcas, sep = [], max(1, (d["Dia"].max() - d["Dia"].min()).days * 0.11)  # fechas del eje que caben sin encimarse, desde la última
        for f in sorted(set(d["Dia"]), reverse=True):
            if not marcas or (marcas[-1] - f).days >= sep: marcas.append(f)
        alto, bajo, hoy = float(d["Valor"].max()), min(0.0, float(d["Valor"].min())), filas[-1]["Aprobado"]
        y = alt.Y("Valor:Q", title="S/ por m² que bajó", scale=alt.Scale(domain=[bajo * 1.15, max(alto * 1.25, 1.0)], nice=False), axis=alt.Axis(tickCount=5, format=",.0f" if alto - bajo > 8 else ",.1f", **EJES_GRAFICO))
        g = alt.Chart(d).mark_line(strokeWidth=2, interpolate="step-after", point=alt.OverlayMarkDef(size=70, filled=True)).encode(x=eje_fechas(marcas, "Fecha"), y=y, color=alt.Color("Serie:N", scale=alt.Scale(domain=nombres, range=colores), legend=alt.Legend(orient="top", title=None, labelColor=COLORES["texto"])),
            tooltip=[alt.Tooltip("Dia:T", title="Al", format="%d/%m/%Y"), "Serie", alt.Tooltip("Valor:Q", title="Bajó, S/ por m²", format=",.2f"), alt.Tooltip("Queda:Q", title="Va quedando en, S/ por m²", format=",.2f")])
        if partida - hoy >= 0.005: g += alt.Chart(pd.DataFrame({"Valor": [partida - hoy], "Texto": [f"{partida - hoy:,.2f} menos"]})).mark_text(align="right", baseline="bottom", dy=-8, fontSize=11.5, fontWeight="bold", color=COLORES["texto"]).encode(y=y, x=alt.value("width"), text="Texto:N")
        st.altair_chart(g.properties(height=250, background="transparent").configure_view(strokeWidth=0), use_container_width=True, theme=None)
        st.caption(f"El cero es el ratio de partida{' estimado' if estimado else ''}: S/ {partida:,.2f} por m². Hoy va quedando en S/ {hoy:,.2f}.")
def render_valor_especialidad(filas):
    tope, cuerpo = max((sum(f["M2"]) for f in filas), default=1) or 1, ""
    for f in filas:
        det = " · ".join(f"S/ {m:,.0f} {n}" for m, n in zip(f["Montos"], ("implementado", "aprobado", "en evaluación")) if m)
        cuerpo += fila_grafico(f["Especialidad"], f"{sum(f['M2']):,.2f} por m²", det, tramos_html([(max(0, v), c, "") for v, c in zip(f["M2"], C_NIVEL)], tope), f"{f['Especialidad']}: {det}")
    tarjeta_grafico("🧩 De dónde sale la baja, en S/ por m²", list(zip(I.NIVELES, C_NIVEL)) if filas else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">Aparece con la primera propuesta que tenga costos.</div>')

C_REVISION = {"V": ("#0f8a6a", "#1f7fd1", "#5f7179", "#dfe6e7"), "C": ("#0f8a6a", "#b8322a", "#5f7179", "#dfe6e7")}  # lo que falta revisar va en claro
def render_grupos(titulo, filas, nombres, vacio, nota="", colores=C_ESTADO, valor=None):
    """Barras de cuántos hay en cada situación. filas = [(nombre, [cuántos por situación], detalle)]; todas a la misma escala, con los colores de estado."""
    tope, cuerpo = max((sum(g) for _, g, _ in filas), default=1) or 1, ""
    for nom, g, det in filas: cuerpo += fila_grafico(nom, valor(g) if valor else str(sum(g)), det, tramos_html([(n, c, str(n)) for n, c in zip(g, colores)], tope), f"{nom}: " + ", ".join(f"{n} {x.lower()}" for n, x in zip(g, nombres) if n))
    tarjeta_grafico(titulo, list(zip(nombres, colores)) if filas else [], cuerpo or f'<div style="font-size:12.5px;color:var(--suave);">{vacio}</div>', nota)

def boton_excel(df, titulo, archivo, hoja, key, antes=None):
    """antes = {hoja: tabla} que van delante de la principal, por ejemplo un resumen."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for h, x in {**(antes or {}), hoja: df}.items():
            x.to_excel(writer, index=False, sheet_name=h)
            for col in writer.sheets[h].columns: writer.sheets[h].column_dimensions[col[0].column_letter].width = min(50, max(len(str(c.value if c.value is not None else "")) for c in col) + 3)
    st.download_button(titulo, data=buf.getvalue(), file_name=archivo, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=key)

def grafico_hh_semanas(df, acumulado=False):
    """HH ganadas e invertidas de cada semana, en columnas, o su acumulado, en líneas."""
    y, cols = ("HH acumuladas", ("Ganadas_Acum", "Invertidas_Acum")) if acumulado else ("HH de la semana", ("Ganadas_Semana", "Invertidas_Semana"))
    d = pd.DataFrame([{"Semana al": f"{r['Semana_al']:%d/%m/%y}", "Serie": s, y: r[c]} for r in df.to_dict(orient="records") for s, c in zip(("HH ganadas", "HH invertidas"), cols)])
    aire = max(0.3, 1 - 50 * len(df) / 900)  # columnas de unos 24 px, haya pocas o muchas semanas
    ejes = EJES_GRAFICO
    base = alt.Chart(d).encode(
        x=alt.X("Semana al:O", sort=None, scale=alt.Scale(paddingInner=aire, paddingOuter=0.3), axis=alt.Axis(labelAngle=0, labelOverlap=True, **{**ejes, "grid": False})), y=alt.Y(f"{y}:Q", scale=alt.Scale(zero=True), axis=alt.Axis(tickCount=5, format=",.0f", **ejes)),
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

def filas_altas(nombres, caben=32):
    """Filas más altas si algún nombre de partida no cabe en una línea: lo que distingue a una de otra suele estar al final («… en columnas doble altura»)."""
    return {"row_height": 66, "height": min(560, 54 + 66 * len(nombres))} if any(len(str(n)) > caben for n in nombres) else {}  # con 64 o menos Streamlit no parte el texto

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
    else: escribir(ws_dest, "append_rows", filas)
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
    es_ot = es_pmo or rol_norm == "oficina_tecnica"
    puede_validar = es_pmo or rol_norm in D.NIVEL
    ve_montos = rol_norm not in SIN_MONTOS
    ve_costos = ve_montos or rol_norm == "almacen"  # el almacén registra los costos de compra, así que los ve; los montos de la meta, no
    def sin_precio_meta(t):
        # Para quien no ve la meta, el almacén se valoriza solo con precios de compra.
        ins = t.get("Insumos_Proyecto")
        return t if ve_montos or ins is None or ins.empty else {**t, "Insumos_Proyecto": ins.assign(**{c: 0 for c in ("Ppto_Unitario_Base", "Ppto_Base", "Meta_Unidad", "Meta_Total") if c in ins.columns})}
    sin_meta = lambda df: df if ve_montos else df.drop(columns=["Meta", "Total_Meta", "PU_Meta", "Valor_Plan", "Valor_Ganado"], errors="ignore")
    # Quien tiene una obra asignada trabaja solo en ella; «Portafolio» abre todas.
    obra_usuario = next((p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()), None)
    ve_todas = es_pmo or (obra_usuario is None and D.norm(proyecto_asignado) in ("portafolio", "todas", "todos", "todas_las_obras"))

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = pagina_inicial_por_rol(rol_norm) or "mis_tareas"
    mis_paginas = accesos_rol(rol_norm)
    # Ingeniería es solo para proyectos nuevos: manda el Estado de Maestro_Proyectos. Quien no tiene ninguno no ve el módulo.
    estado_obra = {p["nombre"]: p["estado"] for p in D.lista_proyectos(df_proyectos)}
    obras_ing = [p for p in lista_todos_proyectos if I.es_nuevo(estado_obra.get(p.strip(), "")) and (ve_todas or p == obra_usuario)]
    if not obras_ing and not es_pmo and not INICIO_ROL.get(rol_norm, "").startswith("ing_"): mis_paginas = {c: a for c, a in mis_paginas.items() if not c.startswith("ing_")}
    if st.session_state.pagina_actual not in mis_paginas: st.session_state.pagina_actual = pagina_inicial_por_rol(rol_norm) or "mis_tareas"  # nadie abre una pantalla que no es de su función

    # ---------------- SIDEBAR ----------------
    st.sidebar.markdown(f'<div class="sb-logo-wrap"><img src="data:image/png;base64,{logo_b64}" class="sb-logo" alt="Sembra"></div>' if logo_b64 else '<div class="sb-logo-wrap"><span style="font-size:20px;font-weight:800;color:#fff;">SEMBRA</span></div>', unsafe_allow_html=True)
    st.sidebar.markdown(f'<div class="sb-section-label">Aplicativos</div><div class="sb-pills"><div class="sb-pill {"active" if es_pmo or rol_norm in I.ROLES.values() else ""}">PMO</div><div class="sb-pill {"active" if not es_pmo and rol_norm not in ("logistica", "almacen", *I.ROLES.values()) else ""}">OBRA</div><div class="sb-pill {"active" if rol_norm in ("logistica", "almacen") else ""}">LOG</div></div><div class="sb-user-card"><div class="sb-user-name">👤 {nombre_actual}</div><div class="sb-user-role">Rol: {rol_actual}</div></div>', unsafe_allow_html=True)

    en_ing = st.session_state.pagina_actual.startswith("ing_")
    def elegir_vista(opciones):
        """Ingeniería lista solo proyectos nuevos y el resto de la app, todos: cada grupo recuerda la obra que se eligió ahí."""
        k, vistas = "vista_ing" if en_ing else "vista_obra", st.session_state.setdefault("vistas", {})
        if k not in st.session_state: st.session_state[k] = vistas.get(k, vistas.get("vista_obra"))
        if st.session_state[k] not in opciones: st.session_state[k] = opciones[0]
        vistas[k] = st.sidebar.selectbox("Vista de Proyecto", opciones, key=k)
        return vistas[k]
    if es_pmo:
        proyecto_global = elegir_vista(["📊 Portafolio Global (Todos)"] + (obras_ing if en_ing else lista_todos_proyectos))
    elif ve_todas and rol_norm in ("logistica", "almacen"):
        proyecto_global = st.sidebar.selectbox("Obra / Centro de Costo", ["📦 Todas las Obras"] + (lista_todos_proyectos or ["Obra General"]))
    elif ve_todas:
        proyecto_global = elegir_vista((obras_ing if en_ing else lista_todos_proyectos) or ["Sin proyectos nuevos" if en_ing else "Obra General"])
    else:
        proyecto_global = st.sidebar.selectbox("Vista de Proyecto", [obra_usuario or proyecto_asignado or "Obra General"])
        if not obra_usuario: st.sidebar.warning("Tu obra asignada no está en la lista de proyectos. Avisa a la PMO.")

    if st.sidebar.button("🔄 Actualizar Datos", use_container_width=True):
        hojas_leidas().olvidar(); st.cache_data.clear()
        st.session_state.pop("re_firma", None)
        st.session_state.n_ing = st.session_state.get("n_ing", 0) + 1
        st.rerun()

    st.sidebar.markdown('<div class="sb-section-label">Navegación</div>', unsafe_allow_html=True)
    def menu_boton(label, key, target_page):
        if st.sidebar.button(label, key=key, use_container_width=True, type="primary" if st.session_state.pagina_actual == target_page else "secondary"):
            st.session_state.pagina_actual = target_page
            st.rerun()

    # El menú sale de MODULOS: cada quien ve solo los módulos y opciones de su función, siempre en el mismo orden.
    for modulo, pantallas in MODULOS.items():
        suyas_m = [(c, n) for c, n, *_ in pantallas if c in mis_paginas]
        if not suyas_m: continue
        with st.sidebar if modulo == "INICIO" else st.sidebar.expander(modulo, expanded=not es_pmo or any(c == st.session_state.pagina_actual for c, _ in suyas_m)):
            for clave_m, nombre_m in suyas_m: menu_boton(nombre_m, f"btn_{clave_m}", clave_m)
    if st.sidebar.button("Cerrar Sesión", use_container_width=True):
        del st.session_state.usuario
        for k in ("vistas", "vista_obra", "vista_ing"): st.session_state.pop(k, None)  # la obra elegida es de cada persona
        st.session_state.pagina_actual = "Home"
        st.rerun()

    # ---------------- TOPBAR ----------------
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")
    iniciales = "".join([p[0].upper() for p in nombre_actual.split()[:2]]) if nombre_actual else "US"
    mapa_titulos = {
        "Home": ("Tablero Ejecutivo", "Control de cartera inmobiliaria y avance de obras"),
        "mi_obra": ("Mi obra", "Cómo va, qué espera tu aprobación y qué hay que atender"),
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
        "ot_contratos": ("Contratos de SC", "Las partidas, el metrado y el precio que se acordó con cada subcontratista"),
        "accesos": ("Módulos y accesos", "Qué opciones tiene cada función y qué ve cada persona"),
        "ot_valorizaciones": ("Valorizaciones de SC", "Lo aprobado en el avance, al precio del contrato, menos lo que ya se valorizó"),
        "ot_log": ("Cambios y RFI", "Log de adicionales, deductivos, órdenes de cambio y consultas"),
        "ing_panel": ("Panel de Ingeniería", "Nuestro aporte en el ratio por m², avance de cada especialidad y lo que pide atención"),
        "ing_valor": ("Ingeniería de valor", "De cuánto parte el ratio por m², cuánto lo vamos bajando y en cuánto va quedando"),
        "ing_recepcion": ("Anteproyecto aprobado", "Lo que se recibió ya aprobado y con qué documentos: la línea base de la ingeniería"),
        "ing_compat": ("Compatibilización", "Choques entre los planos de cada especialidad, quién los resuelve y para cuándo"),
        "ing_construct": ("Constructibilidad", "Lo que conviene cambiar en los planos antes de que se construya"),
        "ing_plan": ("Ingenierías y entregables", "Quién desarrolla cada especialidad, para cuándo y en qué versión va"),
        "ro_obra": ("Resultado Operativo (RO)", "Costo real de tareo, almacén, concreto, compras y subcontratos contra la meta"),
        "flujo_caja": ("Flujo de Caja", "Lo que entra y sale cada mes, y cuánto dinero falta"),
        "log_panel": ("Panel Logística", "Stock, costo real aprobado y resultado por fase"),
        "log_compras": ("Requerimientos y Compras", "Registro y seguimiento de pedidos asociados a proyecto y fase"),
        "log_pedidos": ("Pedidos de material", "Campo pide, el Residente valida y almacén atiende"),
        "log_stock": ("Inventario y Stock", "Qué hay, para cuántos días alcanza y cuánto del presupuesto ya se usó"),
        "log_kardex": ("Ingresos y salidas", "Lo que llega con su costo y lo que se entrega con vale, por subfase"),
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

    def catalogo_obra(t, proy): return D.catalogo_almacen(t, proy, con_sc=st.session_state.get(f"kx_sc_{proy}", False))

    def lista_fresca(t, *hojas):
        # Antes de dar un código nuevo se relee la lista: otra persona pudo agregar materiales mientras tanto.
        pide = ("Insumos_Proyecto",) + hojas
        return {**t, **leer_tablas(libro, pide, pide)}

    def casilla_sc(proy): st.checkbox("Mostrar también en la lista los materiales que, según el presupuesto, pone el subcontratista", key=f"kx_sc_{proy}")

    def formulario_material(t, cat, proy, casilla=True):
        """Agrega un material a la lista de la obra: queda guardado y lo ven todos, en ingresos, pedidos, salidas y conteos."""
        with st.expander("➕ ¿El material no está en la lista? Agrégalo aquí"):
            if casilla: casilla_sc(proy)
            n_nx = st.session_state.get("n_nx", 0)
            x1, x2, x3, x4 = st.columns([2.4, 1, 1, 1.2], vertical_alignment="bottom")
            n_mat, n_und, n_cod = x1.text_input("Descripción, con su medida", placeholder="Ej. Disco de corte para metal de 4 1/2\"", key=f"nx_m_{proy}_{n_nx}"), x2.selectbox("Unidad", UNIDADES, index=None, placeholder="Elige", key=f"nx_u_{proy}_{n_nx}"), x3.text_input("Código (opcional)", key=f"nx_c_{proy}_{n_nx}")
            if n_mat.strip() and (par_m := D.material_parecido(n_mat, cat)): st.warning(f"Se parece a «{cat[par_m]['Material']}» ({par_m}). Si es el mismo, elígelo de la lista.")
            if x4.button("Agregar a la lista", key="btn_nx", use_container_width=True):
                cods_n, altas_n, err_n, _ = D.alta_materiales(lista_fresca(t), proy, [{"Material": n_mat, "Unidad": n_und, "Codigo": n_cod}], usuario_reg)
                if err_n: st.warning(err_n[0])
                elif not altas_n: st.warning(f"Ya está en la lista con el código {cods_n[0]}." + ("" if cods_n[0] in cat else " Según el presupuesto lo pone el subcontratista: marca la casilla para verlo."))
                else:
                    agregar_registros(libro, "Insumos_Proyecto", altas_n)
                    st.session_state.setdefault("recien", set()).add(cods_n[0])  # para que salga en el conteo aunque todavía no tenga stock
                    st.session_state.update(n_nx=n_nx + 1, aviso_carga=f"✅ «{altas_n[0]['Material']}» ya está en la lista de {proy} con el código {cods_n[0]}.")
                    st.rerun()

    def rejilla_lista(key, filas, listas, numeros, textos, orden, minimo=5):
        """Tabla para llenar con listas en cada fila. listas = {columna: {código: etiqueta}}; numeros, como en rejilla(); textos = {columna: (título, ancho)}.
        Si una lista cambia a mitad del llenado, lo escrito se conserva. Devuelve las filas con los códigos elegidos."""
        firma = hash((tuple(orden), tuple(v[0] for v in numeros.values()), tuple((c, tuple(v.items())) for c, v in listas.items())))
        s = st.session_state.setdefault("rejillas", {}).setdefault(key, {"firma": firma, "base": filas, "n": 0, "ult": filas})
        if s["firma"] != firma: s.update(firma=firma, base=s["ult"], n=s["n"] + 1)
        b = s["base"] + [{}] * max(0, minimo - len(s["base"]))
        df = pd.DataFrame([{c: (listas[c].get(r.get(c)) if c in listas else r.get(c)) for c in orden} for r in b], columns=orden)
        for c in orden: df[c] = df[c].astype("float64" if c in numeros else "string")
        cfg = {c: st.column_config.SelectboxColumn(tit, options=list(listas[c].values()), width=w) if c in listas else st.column_config.TextColumn(tit, width=w) for c, (tit, w) in textos.items()}
        ed, inv = rejilla(df, numeros, key=f"rl_{key}_{s['n']}", num_rows="dynamic", placeholder="", use_container_width=True, hide_index=True, column_config=cfg), {c: {e: k for k, e in v.items()} for c, v in listas.items()}
        x = [{c: (inv[c].get(v) if c in inv else v) for c, v in r.items()} for r in ed.astype(object).where(ed.notna(), None).to_dict(orient="records")]
        s["ult"] = [r for r in x if any(v is not None for v in r.values())]
        return x

    def rejilla_materiales(t, proy, key, etiquetas, filas=()):
        """Material, cantidad, subfase y partida, una fila por material. La subfase común solo vale para las filas que no tienen la suya."""
        subs, noms = D.subfases(t, proy), D.nombres_partidas(t, proy)
        es, ep = {k: f"{k} · {v['Nombre']}" for k, v in subs.items()}, {i: f"{i} · {n}" for i, n in noms.items()}
        comun = st.selectbox("Si todo va a la misma subfase, elígela aquí (opcional)", list(es), index=None, format_func=es.get, placeholder="O elígela en cada fila", key=f"rm_{key}") if es else None
        x = rejilla_lista(key, list(filas), {"Codigo": etiquetas, **({"Subfase": es} if es else {}), **({"Item": ep} if ep else {})}, {"Cantidad": ("Cantidad", "", False, 100)},
                          {"Codigo": ("Material", 330), **({"Subfase": ("Subfase que lo usa", 230)} if es else {}), **({"Item": ("Partida (opcional)", 250)} if ep else {})}, ["Codigo", "Cantidad"] + (["Subfase"] if es else []) + (["Item"] if ep else []))
        st.caption("Una fila por material: abre la celda y escribe parte del nombre para buscarlo. Si eliges la partida, la app pone su subfase.")
        return [{**r, "Subfase": r.get("Subfase") or (comun if r.get("Codigo") or r.get("Cantidad") else None)} for r in x]

    # El aviso se guarda en sesión porque st.rerun() borra lo que se muestra justo antes.
    # Tiene un lugar fijo: si apareciera y desapareciera, las pestañas volverían a la primera.
    lugar_aviso = st.empty()
    if st.session_state.get("aviso_carga"): lugar_aviso.success(st.session_state.pop("aviso_carga"))

    def terminar(mensaje):
        # No hace falta borrar lo leído: cada escritura ya marcó su hoja y solo esa se vuelve a pedir.
        st.session_state.aviso_carga = mensaje
        st.session_state.n_reg = st.session_state.get("n_reg", 0) + 1
        st.session_state.rejillas = {}
        st.rerun()

    def nombre_contrato(c): return f"{c['SC'] or 'Sin nombre'} · {c['Contrato']}" + (f" · {c['Alcance']}" if c["Alcance"] else "")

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

    # ---------------- MI OBRA (RESIDENCIA) ----------------
    elif pagina == "mi_obra":
        st.markdown("### 🏗️ Mi obra")
        if not (es_pmo or es_residencia): st.error("⛔ Esta pantalla es del Residente, la PMO y Gerencia."); st.stop()
        proy_op = resolver_proyecto()
        t_mo, tb_mo = leer_tablas(libro, tuple(dict.fromkeys(D.HOJAS_TABLERO + D.HOJAS_TAREAS))), datos_tablero(libro, D.hoy())
        k = next((x for x in tb_mo["datos"]["kpis"] if x["nombre"].strip().lower() == proy_op.strip().lower()), {})
        def ir_a(texto, destino, clave, donde=st, **op):
            if donde.button(texto, key=clave, use_container_width=True, **op): st.session_state.pagina_actual = destino; st.rerun()
        if k.get("tiene_datos") != "Sí": st.info("Esta obra todavía no tiene su presupuesto cargado: sin él no hay avance ni margen que mostrar.")
        else:
            real, plan, spi, ppc = k.get("avance_real"), k.get("avance_plan") or 0.0, k.get("spi"), k.get("ppc")
            semaforo = lambda v, verde, ambar: COLORES["texto"] if v is None else COLORES["verde" if v >= verde else ("ambar" if v >= ambar else "rojo")]
            soles = lambda v: "—" if v is None else f"{'-' if v < -0.5 else ''}S/ {abs(v):,.0f}"
            tarjetas = [("Avance real", "—" if real is None else f"{real * 100:.1f} %", f"Línea base a hoy: {plan * 100:.1f} %", semaforo(None if real is None else (real - plan) * 100, 0, -5)),
                        ("SPI", "—" if spi is None else f"{spi:.2f}", "1.00 es según plan", semaforo(spi, 1, 0.9)),
                        ("PPC", "—" if ppc is None else f"{ppc * 100:.0f} %", "De lo programado, lo que se cumplió", semaforo(ppc, 0.75, 0.6)),
                        ("Margen a la fecha", soles(k.get("ro_ac")), "Respecto a la meta" + (f": {k['ro_ac_pct'] * 100:.1f} % de lo ejecutado" if k.get("ro_ac_pct") is not None else ""), semaforo(k.get("ro_ac"), -0.5, -0.5))]
            st.markdown('<div class="alm-kpi-grid">' + "".join(f'<div class="alm-kpi"><div class="alm-kpi-label">{a}</div><div class="alm-kpi-val" style="color:{c};">{v}</div><div class="alm-kpi-sub">{s}</div></div>' for a, v, s, c in tarjetas) + "</div>", unsafe_allow_html=True)
        espera_mo = D.por_aprobar(t_mo, proy_op, nivel=None if es_pmo else rol_norm)
        c_esp, c_rep = st.columns(2)
        with c_esp:
            tope, cuerpo = max((x["N"] for x in espera_mo.values()), default=1), ""
            for h, x in sorted(espera_mo.items(), key=lambda q: -q[1]["Dias"]):
                viejo = ("de hoy" if x["N"] == 1 else "todos de hoy") if not x["Dias"] else f"{'espera' if x['N'] == 1 else 'el más antiguo espera'} hace {cuantos(x['Dias'], 'día')}"
                cuerpo += fila_grafico(VALIDABLES[h][0] + (", dar conformidad" if h in D.CONFORMIDAD else ""), str(x["N"]), viejo, tramos_html([(n, c, str(n)) for n, c in zip(x["Espera"], C_ESPERA)], tope), f"{VALIDABLES[h][0]}: " + ", ".join(f"{n} {e.lower()}" for n, e in zip(x["Espera"], D.ESPERA) if n))
            tarjeta_grafico("✅ Esperan tu aprobación" if not es_pmo else "✅ Esperan a Residencia", list(zip(D.ESPERA, C_ESPERA)) if espera_mo else [], cuerpo or '<div style="font-size:12.5px;color:var(--suave);">Nada espera aprobación.</div>')
            if espera_mo:
                ef = D.efecto_aprobar(t_mo, proy_op)
                partes_ef = ([f"el avance sube {ef['Puntos']:.2f} puntos (S/ {ef['Valor_Ganado']:,.0f} de valor ganado)"] if ef["Valor_Ganado"] > 0.5 else []) + ([f"entran S/ {ef['Costo']:,.0f} de costo al RO"] if abs(ef["Costo"]) > 0.5 else [])
                if partes_ef: st.caption("Al aprobar todo, " + " y ".join(partes_ef) + ".")
                ir_a("Validar ahora", "prod_validacion", "mo_validar", type="primary")
        with c_rep:
            dias_mo, rep_mo = D.reportes_semana(t_mo, proy_op)
            celda = "padding:7px 4px;border:0;border-bottom:1px solid var(--linea);text-align:center;font-size:13px"
            cab = "".join(f"<th style='{celda};color:var(--suave);font-weight:600'>{'Hoy' if d == D.hoy() else f'{D.DIAS_SEMANA[d.weekday()]} {d.day}'}</th>" for d in dias_mo)
            filas_mo = "".join(f"<tr><td style='{celda};text-align:left;font-weight:600'>{x['Reporte']}</td>" + "".join(f"<td style='{celda}' title='{x['Reporte']}, {d:%d/%m}: {e}{f' ({n})' if n else ''}'>{ICONO_REPORTE[e]}</td>" for d, (e, n) in zip(dias_mo, x["Dias"])) + "</tr>" for x in rep_mo)
            vistos_mo = [e for e in ICONO_REPORTE if any(e == y for x in rep_mo for y, _ in x["Dias"])]
            ley = " &nbsp; ".join(f"{ICONO_REPORTE[e]} {e}" for e in vistos_mo)
            tarjeta_grafico("🗓️ Reportes de los últimos 6 días de trabajo", [], f"<table style='width:100%;border-collapse:collapse;margin-bottom:10px'><tr><th style='{celda}'></th>{cab}</tr>{filas_mo}</table><div style='font-size:12px;color:var(--suave);line-height:1.8'>{ley}</div>" if rep_mo else '<div style="font-size:12.5px;color:var(--suave);">No hay reportes diarios activos en Recordatorios.</div>')
        pend_mo = D.por_atender(t_mo, proy_op, tb_mo)
        st.markdown(f"#### Para atender en la obra ({len(pend_mo)})")
        if not pend_mo: st.success("Nada vencido ni por vencer.")
        for n_m, x in enumerate(pend_mo):
            c1, c2 = st.columns([5.3, 1.2], vertical_alignment="center")
            c1.markdown(f"{'🔴' if x['Nivel'] == 'Urgente' else '🟠'} **{x['Tema']}**  \n{x['Detalle']}")
            ir_a("Ver", x["Pagina"], f"mo_ver_{n_m}", c2)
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
            if x["Estado"] != "Cumplido" and PAGINA_TAREA.get(x["Codigo"]) in mis_paginas and c2.button("Ir a registrar" if x["Codigo"] in D.HOJA_REPORTE else "Ir", key=f"ir_{x['Codigo']}", use_container_width=True):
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
            titulo_reg = (r.get("Elemento") if h == "Concreto_Vaciados" else "") or r.get("Asunto") or (f"{r.get('Subcontratista')} N° {r.get('Numero')}" if h == "SC_Valorizaciones" else "") or r.get("Partida") or r.get("Material") or r.get("Descripcion") or r.get("Categoria") or ""
            if h == "RS_Campo" and isinstance(r.get("Etapa"), str) and r["Etapa"]: titulo_reg += f" · {r['Etapa']}"
            with st.expander(f"{VALIDABLES[h][0]} · {r.get('Fecha', '')} · {r.get('Proyecto', '')} · {titulo_reg}", expanded=len(observados) == 1):
                st.warning(f"**{r.get('Validado_Por', '')}** observó: {r.get('Comentario_Validacion', '') or 'sin comentario'}")
                if h == "SC_Valorizaciones": st.caption("Para cambiar metrados o descuentos, anúlala aquí y vuelve a prepararla en Valorizaciones de SC.")
                with st.form(f"corregir_{h}_{r['_Fila']}"):
                    det_th = D.detalle_a_dict(r.get("Detalle")) if h == "TH_Tareo" else {}
                    det_mx = D.texto_a_mixers(r.get("Detalle_Mixers")) if h == "Concreto_Vaciados" else []
                    eta_c = [e for e, _ in D.etapas_partida(t_eta, r.get("Proyecto")).get(str(r.get("Codigo_Partida", "")).strip(), {}).values()] if h == "RS_Campo" else []
                    es_ing = h == "CS_Movimientos" and "entrada" in D.norm(r.get("Tipo_Movimiento"))
                    campos_f = [c for c in VALIDABLES[h][2] if not (h == "CS_Movimientos" and c == "Costo_Unitario" and not es_ing) and not (h == "RS_Campo" and c == "Etapa" and not eta_c) and not (det_th and c == "HH_Real") and not (det_mx and c in ("M3_Recibido", "Guias"))]
                    if det_mx: ed_mx = rejilla(pd.DataFrame(det_mx)[["Guia", "M3"]], {"M3": ("m³ de esta guía para el elemento", "", False)}, key=f"mix_{r['_Fila']}", num_rows="dynamic", hide_index=True, use_container_width=True, column_config={"Guia": "Número de guía"})
                    if det_th:
                        quien_th = {str(q["Codigo"]).strip(): q for q in D.del_proyecto(aux_th["Personal_Obra"], r.get("Proyecto")).to_dict(orient="records")}
                        ed_th = rejilla(pd.DataFrame([{"Código": k, "Trabajador": str(quien_th.get(k, {}).get("Trabajador", "")), "Horas": float(v)} for k, v in det_th.items()]), {"Horas": ("Horas", "", False)}, key=f"det_{r['_Fila']}", hide_index=True, use_container_width=True, disabled=["Código", "Trabajador"])
                    nuevos, cols_f, tit_f = {}, [c for k in range(0, len(campos_f), 4) for c in st.columns(4 if len(campos_f) > 4 else len(campos_f))], {**NOMBRES_CONCRETO, **NOMBRES_DE.get(h, {}), "Para_Cuando": "Para cuándo"}
                    for col_f, campo in zip(cols_f, campos_f):
                        if campo == "Ejecuta": nuevos[campo] = col_f.selectbox("¿Quién lo ejecutó?", list(EJECUTA), index=int(D.es_casa(r.get("Ejecuta"))), format_func=EJECUTA.get, key=f"c_{h}_{r['_Fila']}_{campo}")
                        elif campo == "Etapa" and h == "RS_Campo": nuevos[campo] = col_f.selectbox("Etapa", eta_c, index=next((k for k, x in enumerate(eta_c) if D.norm(x) == D.norm(r.get(campo))), None), placeholder="Partida completa", key=f"c_{h}_{r['_Fila']}_{campo}") or ""
                        elif campo == "Subcontratista":
                            scs = D.subcontratistas(t_val, r.get("Proyecto"), [r.get(campo)])
                            nuevos[campo] = col_f.selectbox("Nombre del SC", scs, index=next((k for k, x in enumerate(scs) if D.norm(x) == D.norm(r.get(campo))), None), placeholder="Elige o escribe", accept_new_options=True, key=f"c_{h}_{r['_Fila']}_{campo}") or ""
                        elif campo == "Para_Cuando": nuevos[campo] = str(col_f.date_input("Para cuándo", value=D.a_fecha(r.get(campo)) or D.hoy(), key=f"c_{h}_{r['_Fila']}_{campo}"))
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
                    elif reenviar and not anular and es_ing and nuevos["Costo_Unitario"] <= 0: st.error("El costo unitario es obligatorio: con él sale el material al RO.")
                    elif reenviar and not anular and h == "Log_OT" and r.get("Tipo") in ("Adicional", "Deductivo") and nuevos["Monto"] <= 0: st.error("Escribe el monto.")
                    elif reenviar and not anular and h in ("CS_Movimientos", "Pedidos_Material") and nuevos["Cantidad"] <= 0 and "ajuste" not in D.norm(r.get("Tipo_Movimiento")): st.error("Escribe la cantidad.")
                    elif reenviar:
                        if det_th: nuevos.update(D.corregir_tareo(r, dict(zip(ed_th["Código"], ed_th["Horas"])), D.parametros(aux_th, r.get("Proyecto")), D.costos_persona(aux_th["Personal_Obra"], r.get("Proyecto"), D.parametros(aux_th, r.get("Proyecto")))))
                        if det_mx: nuevos.update({"M3_Recibido": round(sum(x["M3"] for x in mix_c), 3), "Guias": ", ".join(x["Guia"] for x in mix_c), "Mixers": len(mix_c), "Detalle_Mixers": D.mixers_a_texto(mix_c)})
                        if h == "Concreto_Vaciados": nuevos["Elemento"] = D.limpiar_elemento(nuevos["Elemento"])
                        if es_ing:
                            nuevos["Costo_Total"] = round(nuevos["Cantidad"] * nuevos["Costo_Unitario"], 2)
                            if D.en_dolares(r) and D.num(r.get("Tipo_Cambio")) > 0: nuevos["Costo_ME"] = round(nuevos["Costo_Unitario"] / D.num(r["Tipo_Cambio"]), 4)
                            if D.num(r.get("Cant_Guia")) > 0 and r.get("Conformidad") != "Dañado": nuevos["Conformidad"] = D.conformidad(nuevos["Cantidad"], D.num(r.get("Cant_Guia")))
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
        st.markdown("Sube los formatos de tus carpetas, de una o varias obras a la vez: **PF** plan de fases, **PP** presupuesto meta, **RS** reporte semanal o partidas del presupuesto, **SC** subcontratos, **CS** compras y **KX** kardex. La app reconoce cada uno y su obra. Volver a subir un formato reemplaza solo los datos de esa obra.")
        archivos_f = st.file_uploader("Formatos (.xlsx)", type=["xlsx"], accept_multiple_files=True, key=f"up_formatos_{st.session_state.get('n_formatos', 0)}")
        leidos, errores_f, vistos = [], [], {}
        if not archivos_f: st.session_state.sep_hechas = []
        for a in [x for x in archivos_f or [] if x.name not in st.session_state.sep_hechas]:  # las obras ya separadas de esta tanda no se vuelven a ofrecer
            try:
                r = leer_formato(a.getvalue(), a.name)
                if (r["tipo"], r["proyecto"]) in vistos: errores_f.append(f"«{a.name}» repite el formato {r['tipo']} de {r['proyecto']} («{vistos[(r['tipo'], r['proyecto'])]}»). Deja solo uno.")
                else: vistos[(r["tipo"], r["proyecto"])] = a.name; leidos.append(r)
            except Exception as e: errores_f.append(str(e))
        t_sep = leer_tablas(libro, tuple(dict.fromkeys(D.HOJAS_TABLERO + list(D.HOJAS_PARTIDAS)))); part_f = t_sep["Partidas_Proyecto"]
        obras_f, separan = {D.clave_obra(p): p for p in D.columna(part_f, "Proyecto").astype(str).unique()} if not part_f.empty else {}, []; fuera_f = []
        for r in [x for x in leidos if x["tipo"] == "RS" and D.clave_obra(x["proyecto"]) in obras_f]:
            de_app = obras_f[D.clave_obra(r["proyecto"])]; suyas = D.del_proyecto(part_f, de_app).to_dict(orient="records")
            if x := D.partidas_separadas([p["Item"] for p in r["tablas"]["Partidas_Proyecto"]], suyas): fuera_f.append(r); errores_f.append(f"«{r['archivo']}» trae {cuantos(len(x), 'partida')} que {'junta' if len(x) == 1 else 'juntan'} varias del presupuesto, y la app ya tiene las de {de_app} una por una. Usa el archivo SEM-PMO-RS-002 de la obra.")
            elif D.partidas_separadas([str(p["Item"]).strip() for p in suyas], r["tablas"]["Partidas_Proyecto"]): separan.append((de_app, r))
        leidos = [r for r in leidos if not any(r is x for x in fuera_f + [x for _, x in separan])]
        # si la obra ya está en la app, el RS-002 que dice conservar sus fechas no las cambia, ni su curva
        leidos = [{**r, "tablas": {"Partidas_Proyecto": D.con_fechas_de_app(t_sep, obras_f[D.clave_obra(r["proyecto"])], r["tablas"]["Partidas_Proyecto"]), "Partidas_Detalle": r["tablas"]["Partidas_Detalle"]}} if r.get("conserva_fechas") and D.clave_obra(r["proyecto"]) in obras_f else r for r in leidos]
        for e in errores_f: st.error(e)
        for de_app, r in separan if not errores_f else []:
            if hecho := separar_partidas(libro, t_sep, de_app, r, usuario_reg):
                if len(separan) == 1 and not leidos: st.session_state.n_formatos = st.session_state.get("n_formatos", 0) + 1
                else: st.session_state.sep_hechas.append(r["archivo"])
                terminar(hecho)
        for de_app in [p for p in obras_f.values() if p not in [x for x, _ in separan]]:
            sep_h, regs_h = D.registros_sumados(t_sep, de_app)
            if not regs_h: continue
            st.warning(f"{de_app}: {cuantos(len(regs_h), 'registro')} {'tiene' if len(regs_h) == 1 else 'tienen'} una partida que ya se separó y por eso no {'suma' if len(regs_h) == 1 else 'suman'}. Elige la suya.")
            eleg_h = elegir_partidas(t_sep, de_app, sep_h, regs_h, f"tarde_{D.norm(de_app)}")
            if st.button(f"💾 Guardar esos registros de {de_app}", key=f"btn_tarde_{D.norm(de_app)}", disabled=len(eleg_h) < len(regs_h)):
                try: guardar_partidas(libro, de_app, None, eleg_h, usuario_reg)
                except Exception as e: st.error(f"No se guardó nada: {e}.")
                else: terminar(f"✅ {de_app}: {cuantos(len(regs_h), 'registro')} en su partida.")
        if leidos:
            st.dataframe(pd.DataFrame([{"Formato": r["tipo"], "Obra": r["proyecto"], "Contenido": (f"{len(r['proyectos'])} proyectos" if r["proyectos"] else ", ".join(f"{k}: {len(v)}" for k, v in r["tablas"].items())), "Meta (S/)": D.meta_de(r), "Archivo": r["archivo"]} for r in leidos]), use_container_width=True, hide_index=True)
            for r in leidos:
                de_app = obras_f.get(D.clave_obra(r["proyecto"]))
                a_, b_ = min((x for x in map(D.a_fecha, (p["Inicio_LB"] for p in r["tablas"].get("Partidas_Proyecto", []))) if x), default=None), min((x for x in D.del_proyecto(part_f, de_app)["Inicio_LB"].map(D.a_fecha) if x), default=None) if de_app else None
                if a_ and b_ and a_ != b_: st.warning(f"«{r['archivo']}» trae el planificado desde el {a_:%d/%m/%Y} y en la app empieza el {b_:%d/%m/%Y}. Al guardarlo vuelven las fechas del archivo: después córrelo otra vez en «Fechas de la obra».")
            if not errores_f and st.button(f"💾 Guardar {cuantos(len(leidos), 'formato')} en la base", key="btn_formatos"):
                try:
                    with st.spinner("Guardando en Google Sheets…"): resumen_f = guardar_formatos(libro, leidos, usuario_reg)
                except Exception as e: st.error(f"La carga se detuvo: {e}. Lo que ya se guardó queda bien; vuelve a pulsar Guardar para completar.")
                else:
                    st.session_state.n_formatos = st.session_state.get("n_formatos", 0) + 1
                    terminar("  \n".join(resumen_f))

        st.markdown("#### 📅 Fechas de la obra")
        st.markdown("Las fechas del contrato y, si la obra empezó en otra fecha, su mismo planificado corrido a ese día: cada partida conserva su duración y su lugar en la secuencia, de lunes a sábado. También se corren la curva S y las fechas de paquetes y compras.")
        t_fo = leer_tablas(libro, ("Maestro_Proyectos", "Partidas_Proyecto", "Curva_S", "Paquetes_SC", "Plan_Compras"))
        obras_fo = {p["nombre"]: p for p in D.lista_proyectos(t_fo["Maestro_Proyectos"])}
        proy_fo = st.selectbox("Obra", list(obras_fo), key="fo_proy")
        if proy_fo:
            ficha_fo, part_fo = obras_fo[proy_fo], D.del_proyecto(t_fo["Partidas_Proyecto"], proy_fo)
            lb_i, lb_f = ([x for x in part_fo[c_].map(D.a_fecha) if x] if not part_fo.empty else [] for c_ in ("Inicio_LB", "Fin_LB"))
            f1, f2 = st.columns(2)
            ini_fo = f1.date_input("Inicio contractual", value=D.a_fecha(ficha_fo["inicio"]) or min(lb_i, default=None), key=f"fo_ini_{proy_fo}_{n_reg}")
            fin_fo = f2.date_input("Término contractual", value=D.a_fecha(ficha_fo["fin"]) or max(lb_f, default=None), key=f"fo_fin_{proy_fo}_{n_reg}")
            mover_fo = bool(lb_i) and st.checkbox("Correr el planificado a la fecha de inicio", value=True, key=f"fo_mov_{proy_fo}")
            if ini_fo and fin_fo:
                filas_fo, r_fo, err_fo = D.mover_linea_base(t_fo, proy_fo, ini_fo) if mover_fo else ({}, {}, "")
                if fin_fo <= ini_fo: err_fo = "El término debe ser posterior al inicio."
                if err_fo: st.error(err_fo)
                elif r_fo and r_fo["Dias"]:
                    st.dataframe(pd.DataFrame([{"Planificado": n_, "Inicio": f"{a_:%d/%m/%Y}", "Fin": f"{b_:%d/%m/%Y}", "Avance planificado a hoy": f"{p_:.1%}"} for n_, a_, b_, p_ in (("Como está", r_fo["Inicio_Antes"], r_fo["Fin_Antes"], r_fo["Plan_Hoy_Antes"]), ("Como queda", r_fo["Inicio"], r_fo["Fin"], r_fo["Plan_Hoy"]))]), use_container_width=True, hide_index=True)
                    st.caption("Cambian " + ", ".join(cuantos(len(filas_fo[h_]), n_) for h_, n_ in (("Partidas_Proyecto", "partida"), ("Curva_S", "semana"), ("Paquetes_SC", "paquete"), ("Plan_Compras", "compra")) if h_ in filas_fo) + ".")
                fin_plan = r_fo.get("Fin") or max(lb_f, default=None)
                if not err_fo and fin_plan:
                    holgura = (fin_fo - fin_plan).days
                    (st.info if holgura >= 0 else st.warning)(f"El planificado termina el {fin_plan:%d/%m/%Y}, {cuantos(abs(holgura), 'día')} {'antes' if holgura >= 0 else 'después'} del término contractual." if holgura else "El planificado termina el mismo día que el contrato.")
                igual_fo = (ini_fo, fin_fo) == (D.a_fecha(ficha_fo["inicio"]), D.a_fecha(ficha_fo["fin"])) and not r_fo.get("Dias")
                if not err_fo and st.button(f"💾 Guardar las fechas de {proy_fo}", key="btn_fechas", disabled=igual_fo):
                    try:
                        with st.spinner("Guardando en Google Sheets…"): r_g = guardar_fechas_obra(libro, proy_fo, ini_fo, fin_fo, mover_fo, usuario_reg)
                    except Exception as e: st.error(f"No se guardó: {e}.")
                    else: terminar(f"✅ {proy_fo}: contrato del {ini_fo:%d/%m/%Y} al {fin_fo:%d/%m/%Y}." + (f" El planificado va del {r_g['Inicio']:%d/%m/%Y} al {r_g['Fin']:%d/%m/%Y}." if r_g else ""))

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
                    escribir(ws_ac, "append_rows", [fila_a_texto(registro_nuevo(r, usuario_reg), enc_ac) for r in regs_ac])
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
                        lista_ins = df_proc.to_dict(orient="records")
                        if modo_ins == "Reemplazar insumos del proyecto seleccionado": lista_ins = D.conservar_agregados(leer_tablas(libro, ("Insumos_Proyecto",), ("Insumos_Proyecto",)), proy_ins_sel, lista_ins)
                        filas_ins = [fila_a_texto(r, encabezados_ins) for r in lista_ins]
                        if modo_ins == "Reemplazar insumos del proyecto seleccionado": reemplazar_filas_proyecto(ws_ins, encabezados_ins, [proy_ins_sel], filas_ins)
                        else: escribir(ws_ins, "append_rows", filas_ins)
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": "Insumos_Proyecto", "Modo": modo_ins, "Filas": len(df_proc), "Estado": "OK"})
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
        tab_pr, tab_ot = st.tabs(["🏗️ Producción", "💼 Contratos, cambios y RFI" if ve_montos else "📒 Cambios y RFI"])
        with tab_ot: dibujar_ot(D.graficos_ot(t_prod, proy_prod), ve_montos)
        with tab_pr:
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
        t_val = leer_tablas(libro, tuple(D.HOJAS_TAREAS + ["Partidas_Proyecto", "Etapas_Partida", "Insumos_Proyecto", "Inventario_Stock", "Parametros_Obra", "Meta_Subfase", "Personal_Obra", "Asistencia_Obra", "Contratos_SC", "SC_Contratos", "SC_Precios", "Cambios_Alcance"]))
        en_proy, regla_v = lambda r: proy_val == "Todos" or str(r.get("Proyecto", "")).strip().lower() == proy_val.strip().lower(), D.quien_valida(D.usuarios(t_val["Usuarios_Roles"]))
        pend = {h: [{**r, "Valida": regla_v(h, r.get("Registrado_Por"), r.get("Proyecto"), D.conforme(r))} for r in registros_de(t_val, h, ["pendiente"]) if en_proy(r)] for h in VALIDABLES}
        for r in pend["SC_Valorizaciones"]: r["Conforme"] = f"✅ {str(r.get('Fecha_Conforme'))[:10]} · {r['Conforme_Por']}" if D.conforme(r) else ("⏳ Falta" if r["Valida"] == "residencia" else "Obra sin Residente")
        if es_pmo: st.caption("La PMO puede validar todo. La columna «Valida» dice a quién le toca: producción el tareo; residencia el avance, el concreto, los pedidos de material y la conformidad de cada valorización de SC; la PMO aprueba esas valorizaciones, los adicionales, los deductivos y las órdenes de cambio. De almacén solo llegan los conteos con diferencia y los ingresos con un costo fuera de lo usual.")
        else:
            propios = [r["Valida"] for rs in pend.values() for r in rs if str(r.get("Registrado_Por", "")).strip().lower() == usuario_reg]
            pend = {h: [r for r in rs if r["Valida"] == rol_norm] for h, rs in pend.items()}
            if propios: st.info(f"Tienes {cuantos(len(propios), 'registro')} sin validar: lo hace {' o '.join(D.NOMBRE_NIVEL[x] for x in D.NIVEL if x in propios)}.")
        hojas_val = sorted([h for h in VALIDABLES if pend[h] or (h != "CS_Recepciones" and (es_pmo or rol_norm in (D.VALIDADOR[h], D.CONFORMIDAD.get(h))))], key=lambda h: not pend[h])  # primero lo que espera
        saldos, contra_v = {}, {}
        for p in {r["Proyecto"] for r in pend["RS_Campo"]}:
            df_av = D.avance_partidas(t_val, p)
            if not df_av.empty: saldos.update({(p, x["Item"], D.norm(x.get("Etapa", ""))): (x["Metrado"], x["Aprobado"], x["Unidad"]) for q in (df_av, D.renglones_avance(t_val, p)) for x in q.to_dict(orient="records")})
        stock_v = D.tabla_stock(t_val) if pend.get("CS_Movimientos") else pd.DataFrame()
        stock_d, uni_v = {(r["Proyecto"], r["Codigo"]): r["Stock"] for _, r in stock_v.iterrows()} if not stock_v.empty else {}, D.codigos_unicos(t_val)

        for tab_obj, h in zip(st.tabs([f"{VALIDABLES[h][0]} ({len(pend[h])})" for h in hojas_val]), hojas_val):
            with tab_obj:
                regs, da_conf = pend[h], not es_pmo and D.CONFORMIDAD.get(h) == rol_norm  # el Residente confirma el trabajo; el pago lo aprueba la PMO
                if da_conf: st.caption("Confirma que lo que cobra el SC está hecho en obra y con ese metrado. Con tu conformidad pasa a la PMO, que la aprueba para pago. Si algo no corresponde, obsérvala.")
                if not regs:
                    st.success("No hay registros pendientes.")
                    continue
                avisos_v, av_fila = [], {}
                avisa = lambda r, corto, largo, d=av_fila: d.setdefault(r["_Fila"], []).append((corto, largo))
                for r in regs:
                    if h == "RS_Campo":
                        et_r = r.get("Etapa") if isinstance(r.get("Etapa"), str) else ""
                        s = saldos.get((r["Proyecto"], str(r.get("Codigo_Partida", "")).strip(), D.norm(et_r)))
                        if s and s[0] > 0: r["Al_Aprobar"] = round((s[1] + D.num(r.get("Metrado_Real"))) / s[0] * 100, 1)
                        if s and s[1] + D.num(r.get("Metrado_Real")) > s[0] * 1.001: avisa(r, "Pasa del presupuesto", f"{r.get('Partida')}{f' · {et_r}' if et_r else ''} pasaría a {s[1] + D.num(r.get('Metrado_Real')):,.2f} {s[2]}, más que los {s[0]:,.2f} del presupuesto. Si es un mayor metrado, regístralo como adicional en «Cambios y RFI».")
                        if not s: avisa(r, "Etapa que no es de la partida" if et_r else "Sin partida", f"{r.get('Partida') or 'Registro'} del {r.get('Fecha')}: {f'la etapa «{et_r}» no está en esa partida' if et_r else 'no tiene partida del presupuesto'}; al aprobarla cuenta para el PPC, pero no para el avance.")
                    if h == "RS_Campo" and r.get("Comentario") != D.COMENTARIO_ACUM and (f_c := D.a_fecha(r.get("Fecha"))):
                        if (r["Proyecto"], f_c) not in contra_v: contra_v[(r["Proyecto"], f_c)] = {c["Item"]: c for c in D.contraste_concreto(t_val, r["Proyecto"], f_c)}
                        c = contra_v[(r["Proyecto"], f_c)].get(str(r.get("Codigo_Partida", "")).strip(), {})
                        if c.get("Contraste") in CONTRASTE_AVISO: avisa(r, "Sin vaciado ese día" if c["Contraste"] == "Falta el vaciado" else "No coincide con el vaciado", f"{f_c:%d/%m}, {c['Item']} {c['Partida']}: {CONTRASTE_AVISO[c['Contraste']].format(**c)}")
                    if h == "CS_Movimientos" and "salida" in str(r.get("Tipo_Movimiento", "")).lower():
                        k_v = (str(r.get("Proyecto", "")).strip().upper(), str(r.get("Codigo", "")).strip().upper()); hay = stock_d.get((k_v[0], uni_v.get(k_v, k_v[1])), 0.0)
                        if D.num(r.get("Cantidad")) > hay: avisa(r, "Más que el stock", f"Salen {D.cant(r.get('Cantidad'))} de {r.get('Material')} y el stock aprobado es {D.cant(hay)}. Aprueba primero su ingreso.")
                    if h == "CS_Movimientos" and "entrada" in str(r.get("Tipo_Movimiento", "")).lower():
                        if D.num(r.get("Costo_Unitario")) <= 0: avisa(r, "Sin costo", f"{r.get('Material')} ingresa sin costo. Obsérvalo para que lo completen; si lo apruebas así, sale al RO con el precio meta.")
                        elif a_c := D.aviso_costo(t_val, r): avisa(r, "Costo fuera de lo usual", a_c)
                        if str(r.get("Conformidad") or "").strip() in ("Faltó", "Sobró", "Dañado"): avisa(r, f"{str(r['Conformidad']).strip()}, según la guía", f"{r.get('Material')}, la guía {r.get('Documento_Ref')} trae {D.cant(r.get('Cant_Guia'))} y se recibieron {D.cant(r.get('Cantidad'))} {r.get('Unidad')} ({str(r['Conformidad']).lower()}). {r.get('Observacion') or ''}".strip())
                    if h == "Concreto_Vaciados" and D.num(r.get("M3_Teorico")) > 0:
                        pct_v, ppto_v = (D.num(r.get("M3_Recibido")) - D.num(r.get("M3_Reusado"))) / D.num(r.get("M3_Teorico")) * 100 - 100, D.desperdicio_ppto(t_val, r.get("Proyecto")).get(str(r.get("Etapa") or "").strip())
                        if (est_v := D.estado_desperdicio(round(pct_v, 1), ppto_v)) in ("Sobre lo presupuestado", "Llegó menos que el plano"): avisa(r, "Desperdicio alto" if est_v.startswith("Sobre") else "Menos que el plano", f"{r.get('Elemento')} tiene {pct_v:.1f} % de desperdicio{f' y lo presupuestado es {ppto_v:g} %' if est_v.startswith('Sobre') else ': los mixers suman menos que el plano'}. Causa: {r.get('Comentario') or 'sin causa'}.")
                if h == "Pedidos_Material":
                    for p in {r["Proyecto"] for r in regs}:
                        pp_v, us_v = D.ppto_materiales(t_val, p), D.uso_con_pedidos(t_val, p)
                        for r in (r for r in regs if r["Proyecto"] == p):
                            k_v = (str(p).strip().upper(), str(r.get("Codigo", "")).strip().upper()); k_v = (str(r.get("Fase") or "").strip(), uni_v.get(k_v, k_v[1]))
                            a_c = D.aviso_pedido(r.get("Material"), r.get("Unidad"), us_v.get(k_v, 0.0), pp_v.get(k_v, [0.0, 0.0]))
                            if a_c: avisa(r, "Pasa del presupuesto" if pp_v.get(k_v, [0.0])[0] > 0 else "No está en el presupuesto", f"Pedido {r.get('Pedido')}: {a_c}")
                if h == "SC_Valorizaciones":
                    for r in regs:
                        for a in D.revisar_valorizacion(t_val, r): avisa(r, "Revisar valorización", f"{r.get('Subcontratista')}, N° {r.get('Numero')}: {a}")
                if h == "Log_OT":
                    for r in (r for r in regs if r.get("Contrato") and r.get("Tipo") in ("Adicional", "Deductivo")):
                        if c_l := D.contratos_sc(t_val, r["Proyecto"]).get(D.norm(r["Contrato"])): avisa(r, "Cambia el contrato", f"{r.get('Numero')}: al aprobarlo, el contrato {c_l['Contrato']} de {c_l['SC']} pasa de S/ {c_l['Vigente']:,.2f} a S/ {c_l['Vigente'] + D.num(r.get('Monto')) * (1 if r['Tipo'] == 'Adicional' else -1):,.2f}.")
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
                por_marcar, ver_v = h != "TH_Tareo", "Todos"
                if por_marcar and 0 < len(av_fila) < len(regs):
                    ver_v = st.segmented_control("Mostrar", ["Todos", "Sin avisos", "Con avisos"], default="Todos", key=f"ver_{h}_{n_reg}", format_func=lambda x, n=len(av_fila), m=len(regs): f"{x} ({ {'Todos': m, 'Con avisos': n}.get(x, m - n)})") or "Todos"
                    if ver_v != "Todos": regs = [r for r in regs if (r["_Fila"] in av_fila) == (ver_v == "Con avisos")]
                for r in regs: r["Aviso"] = "⚠️ " + " · ".join(dict.fromkeys(c for c, _ in av_fila[r["_Fila"]])) if r["_Fila"] in av_fila else "Sin avisos"
                tab_v = tabla_visible(D.con_subfase(pd.DataFrame(regs), t_val).replace({"Tipo_Movimiento": {"Entrada": "Ingreso", "Ajuste": "Conteo"}}), ["Aviso" if por_marcar else "_Fila"] + [c for c in VALIDABLES[h][1] if (proy_val == "Todos" or c != "Proyecto" or not por_marcar) and (c != "Conforme" or es_pmo)] + (["Valida"] if es_pmo else [])).rename(columns={"_Fila": "Fila", **NOMBRES_CONCRETO, **NOMBRES_DE.get(h, {}), "Para_Cuando": "Para cuándo"})
                # La clave lleva los registros que se ven: si la lista cambia, lo marcado se borra y nunca pasa a otra fila.
                marcar = {"on_select": "rerun", "selection_mode": "multi-row", "key": f"tab_{h}_{n_reg}_{hash(tuple((r['_Fila'], str(r.get('Id_Registro'))) for r in regs))}"} if por_marcar else {}
                if por_marcar: st.caption("Marca la casilla de cada fila que quieras validar; la de arriba las marca todas.")
                if h in ("SC_Valorizaciones", "Log_OT"): marcado = mostrar_alm(tab_v.assign(**{c: pd.to_numeric(tab_v[c], errors="coerce") for c in tab_v.columns if c.endswith("(S/)") or c == "Plazo (días)"}), {}, **marcar)
                else: marcado = st.dataframe(tab_v, use_container_width=True, hide_index=True, **marcar)
                if h == "SC_Valorizaciones":
                    for v in (v for p in {r["Proyecto"] for r in regs} for v in D.valorizaciones(t_val, p) if v["_Estado"].lower() == "pendiente" and v["_Fila"] in {r["_Fila"] for r in regs}):
                        with st.expander(f"Ver las partidas de {v.get('Subcontratista')}, N° {v['Numero']}", expanded=da_conf and len(regs) == 1): mostrar_alm(detalle_valorizacion(v), NOMBRES_VAL)
                for a in avisos_v: st.warning(a)
                por_fila = {r["_Fila"]: r for r in regs}
                textos_av = [x for r in regs for _, x in av_fila.get(r["_Fila"], [])]
                if textos_av:
                    with st.expander(f"⚠️ Ver el detalle {'del aviso' if len(textos_av) == 1 else f'de los {len(textos_av)} avisos'}"): st.markdown("\n".join(f"- {x}" for x in textos_av))
                etiqueta = lambda n, m=por_fila: f"Fila {n} · {m[n].get('Fecha', '')} · {(m[n].get('Elemento') if 'M3_Teorico' in m[n] else '') or (f"{m[n].get('Numero')} {m[n]['Asunto']}" if m[n].get('Asunto') else '') or (f"{m[n]['Subcontratista']} N° {m[n].get('Numero')}" if 'Neto' in m[n] else '') or m[n].get('Partida') or m[n].get('Material') or m[n].get('Descripcion') or m[n].get('Categoria') or ''}{' · ' + str(m[n].get('Categoria')) if m[n].get('Partida') and m[n].get('Categoria') else ''}{' · ' + m[n]['Etapa'] if 'Metrado_Real' in m[n] and isinstance(m[n].get('Etapa'), str) and m[n]['Etapa'] else ''} · {m[n].get('Registrado_Por', '')}"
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
                todos_v = not por_marcar and st.checkbox(f"Seleccionar {'el único registro' if len(regs) == 1 else f'los {len(regs)}'}", key=f"todos_{h}_{n_reg}")
                if por_marcar:
                    elegidas = [regs[i]["_Fila"] for i in marcado.selection.rows if i < len(regs)]
                    con_av = sum(n in av_fila for n in elegidas)
                    if elegidas: st.info(f"{cuantos(len(elegidas), 'registro')} {'marcado' if len(elegidas) == 1 else 'marcados'}" + (f", {con_av} con aviso: revísalo antes de aprobar." if con_av else ", sin avisos."))
                else: elegidas = list(por_fila) if todos_v else st.multiselect("Registros a validar", list(por_fila), format_func=etiqueta, key=f"sel_val_{h}_{n_reg}", placeholder="Elige uno o varios")
                if len(elegidas) == 1 and str(por_fila[elegidas[0]].get("Historial", "")).strip(): st.caption("Historial: " + str(por_fila[elegidas[0]]["Historial"]).replace(" | ", "  →  "))
                comentario = st.text_input("Comentario (obligatorio para observar o rechazar)", key=f"com_val_{h}_{n_reg}")
                for col_b, texto_b, estado_b in zip(st.columns(3), ["✅ Dar conformidad" if da_conf else "✅ Aprobar", "✏️ Observar", "❌ Rechazar"], ["Aprobado", "Observado", "Rechazado"]):
                    if col_b.button(texto_b, key=f"{estado_b}_{h}", use_container_width=True):
                        if not elegidas: st.warning("Marca al menos un registro." if por_marcar else "Selecciona al menos un registro.")
                        elif estado_b != "Aprobado" and not comentario.strip(): st.warning("Escribe el comentario: es lo que leerá el autor.")
                        elif estado_b == "Aprobado" and not da_conf and (sin_conf := [por_fila[n] for n in elegidas if h in D.CONFORMIDAD and por_fila[n]["Valida"] == D.CONFORMIDAD[h]]):
                            quienes = "; ".join(f"{r.get('Subcontratista')} N° {r.get('Numero')}" for r in sin_conf)
                            st.warning(f"Falta la conformidad del Residente en {quienes}. Puedes observarla o rechazarla, pero no aprobarla todavía.")
                        elif estado_b == "Aprobado" and da_conf:
                            try: cambiar_registros(libro, h, [(por_fila[n], {"Estado_Validacion": str(por_fila[n].get("Estado_Validacion") or ""), "Conforme_Por": usuario_reg, "Fecha_Conforme": D.ahora().strftime("%Y-%m-%d %H:%M"), "Historial": D.sumar_historial(por_fila[n], "Conformidad", usuario_reg, comentario.strip())}) for n in elegidas])
                            except Exception as e: st.error(f"No se guardó la conformidad: {e}")
                            else: terminar("✅ Conformidad dada. Ahora la aprueba la PMO." if len(elegidas) == 1 else f"✅ Conformidad dada a {len(elegidas)} valorizaciones. Ahora las aprueba la PMO.")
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
                ed_a = rejilla(base_a, numeros, key=f"av_ed_{st.session_state.n_av}", **filas_altas(base_a["Partida"]), use_container_width=True, hide_index=True, placeholder="", disabled=["Item", "Partida", "Etapa", "Und", "Ppto", "Acum", "Pct", "Saldo", "Subfase"],
                               column_config={"Item": texto("Ítem", 82 if any(r["Item"].count(".") > 2 for r in vista) else 58, pinned=True), "Partida": texto("Partida", 210 if con_et else 240, pinned=True), "Etapa": texto("Etapa", 118, pinned=True, help="Esta partida se ejecuta por partes: registra cada una en su fila. Vacío: la partida va completa."), "Und": texto("Und", 42), "Ppto": texto("Presupuesto", 82, help="Metrado de la partida en el presupuesto."), "Acum": texto("Ejecutado", 78, help="Lo ya registrado a la fecha, aprobado o por validar."), "Pct": st.column_config.ProgressColumn("Avance", format="%.0f %%", min_value=0, max_value=100, width=95, color=C_PLANO, help="Ejecutado ÷ presupuesto, contando lo que está por validar."), "Saldo": texto("Saldo", 72, help="Lo que falta para llegar al metrado del presupuesto."), "Subfase": texto("Subfase", 200, help="La que tiene la partida en el plan de fases. Es solo referencia."), "Quien": st.column_config.SelectboxColumn("In house o SC", options=list(EJECUTA), width=130, help="Lo que marques in house da las HH ganadas del ISP. Si una parte la hizo casa y otra un SC, guarda una y luego registra la otra."),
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
                t_rs = leer_tablas(libro, tuple(D.HOJAS_TABLERO), frescas=("RS_Campo",))  # lo último de la hoja, por si otra persona registró mientras tanto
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
                    df_cur = df_vg if hasta == "Toda la obra" else df_vg[df_vg["Fecha"] <= D.hoy()]
                    if df_cur.empty: st.info("Hasta hoy no hay plan ni avance que graficar. Elige «Toda la obra» para ver la curva planificada.")  # obra o subfase que todavía no empieza
                    else: grafico_avance(df_cur, en_soles)
                    df_spi = df_vg[df_vg["SPI"].notna()]
                    if not df_spi.empty:
                        st.markdown("#### SPI por semana")
                        grafico_spi(df_spi)
                    with st.expander("Ver los datos de las gráficas"): st.dataframe(sin_meta(df_vg).rename(columns=NOMBRES_AVANCE), use_container_width=True, hide_index=True, placeholder="")
                marca = {"En plan": "✅ ", "Atraso leve": "🟡 ", "Atrasada": "🔴 "}
                cfg_v = {"Avance (%)": st.column_config.NumberColumn(format="%.1f"), "Plan (%)": st.column_config.NumberColumn(format="%.1f"), "SPI": st.column_config.NumberColumn(format="%.2f"), **{c: st.column_config.NumberColumn(format="localized") for c in ("Presupuesto (S/)", "Planificado (S/)", "Ganado (S/)", "P.U. (S/)", "Metrado", "Ejecutado", "De valorizaciones", "Por validar")}}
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
                if (df_ap["De_Valorizacion"] > 0).any(): st.caption("«De valorizaciones» es la parte de lo ejecutado que sale de lo valorizado y aprobado a los SC y que campo no reportó. Si campo la reporta después con su fecha, no se suma dos veces.")
                df_ap = df_ap.assign(Estado=[marca.get(D.estado_spi(x), "") + D.estado_spi(x) for x in df_ap["SPI"]])
                st.dataframe(sin_meta(df_ap[["Item", "Partida", "Unidad", "Metrado", "Aprobado", *(["De_Valorizacion"] if (df_ap["De_Valorizacion"] > 0).any() else []), "Por_Validar", "Avance_Real", "Avance_Plan", "SPI", "Estado", *(["Etapas"] if et_av else []), "PU_Meta", "Valor_Ganado", "Subfase"]].round({"Valor_Ganado": 0})).rename(columns=NOMBRES_AVANCE), use_container_width=True, hide_index=True, placeholder="", **filas_altas(df_ap["Partida"]), column_config={**cfg_v, "Item": st.column_config.TextColumn("Ítem", width=82, pinned=True), "Partida": st.column_config.TextColumn(width=240, pinned=True), "Etapas": st.column_config.TextColumn("Avance de cada etapa", width=330)})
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
                    st.dataframe((df_sc if ve_montos else df_pub).drop(columns=quita).rename(columns=nom_sc), use_container_width=True, hide_index=True, **filas_altas(df_sc["Partida"]), column_config={**m2, "Partida": st.column_config.TextColumn(width=240), "Etapa": st.column_config.TextColumn(width=145)})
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
                        filas_e, mal_e, avi_e = D.aplicar_etapas(leer_tablas(libro, tuple(D.HOJAS_TABLERO), frescas=("Etapas_Partida", "RS_Campo")), proy_av, items_e, lista_e if poner else [])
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
                t_rest = leer_tablas(libro, HOJAS_RESTRICCION, frescas=("Restricciones_Produccion",))  # lo último de la hoja, por si alguien avisó mientras tanto que levantó la suya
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

    # ---------------- PANEL DE ALMACÉN: el de quien no ve la meta ----------------
    elif pagina == "log_panel" and not ve_montos:
        st.markdown("### 📊 Panel de almacén")
        proy_op = resolver_proyecto()
        t_pa = sin_precio_meta(leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Pedidos_Material"])))
        df_ex, df_pe, df_vm, df_cs_p = D.existencias(t_pa, proy_op), D.pedidos(t_pa, proy_op), D.stock_mensual(t_pa, proy_op), D.del_proyecto(t_pa["CS_Compras"], proy_op)
        ult = df_vm.iloc[-1] if not df_vm.empty else {"Ingresos": 0.0, "Consumido": 0.0}
        por_pedir = df_ex[df_ex["Situacion"].isin(D.SIT_PEDIR)] if not df_ex.empty else df_ex
        n_at = int(df_pe["Estado"].isin(["Por atender", "Atendido en parte"]).sum()) if not df_pe.empty else 0
        tarj = [("Valor del almacén", f"S/ {df_ex['Valorizado'].sum() if not df_ex.empty else 0:,.2f}", cuantos(int((df_ex["Stock"] > 0).sum()) if not df_ex.empty else 0, "material", "es") + " con stock"), ("Ingresó este mes", f"S/ {ult['Ingresos']:,.2f}", "Sin IGV"), ("Salió este mes", f"S/ {ult['Consumido']:,.2f}", "Ya está en el costo de la obra"), ("Por atender", cuantos(n_at, "línea") + " de pedido", cuantos(len(por_pedir), "material", "es") + " por pedir")]
        st.markdown('<div class="alm-kpi-grid">' + "".join(f'<div class="alm-kpi"><div class="alm-kpi-label">{a}</div><div class="alm-kpi-val">{v}</div><div class="alm-kpi-sub">{s}</div></div>' for a, v, s in tarj) + "</div>", unsafe_allow_html=True)
        cg1, cg2 = st.columns(2)
        with cg1: render_barras_svg("📦 Los 10 materiales de mayor valor en almacén (S/)", [(html.escape(str(r["Material"])), float(r["Valorizado"])) for r in df_ex.sort_values("Valorizado", ascending=False).head(10).to_dict(orient="records") if r["Valorizado"] > 0] if not df_ex.empty else [], color=COLORES["azul"])
        with cg2: render_barras_svg("📌 Requerimientos por estado", list(df_cs_p["Estado"].astype(str).value_counts().to_dict().items()) if not df_cs_p.empty else [], color=COLORES["ambar"], dec=0)
        if not df_vm.empty: st.markdown("#### Valor del almacén al cierre de cada mes"); grafico_stock_mes(df_vm)
        st.markdown(f"#### Hay que pedir ({len(por_pedir)})")
        if len(por_pedir): mostrar_alm(por_pedir.assign(Situacion=[f"{ICONO_STOCK[x]} {x}" for x in por_pedir["Situacion"]])[["Situacion", "Material", "Stock", "Unidad", "Dias", "Uso_Semanal", "Codigo"]], NOMBRES_ALM)
        else: st.success("Ningún material por pedir.")
        df_plan = D.del_proyecto(t_pa["Plan_Compras"], proy_op)
        if not df_plan.empty:
            df_plan["_f"] = df_plan["Fecha_Limite"].map(D.a_fecha)
            prox = df_plan[df_plan["_f"].notna() & ~df_plan["Codigo"].isin(set(D.columna(D.solo_aprobados(df_cs_p), "Compra_Plan").astype(str)) if not df_cs_p.empty else set())].sort_values("_f")
            prox = prox[prox["_f"] <= D.hoy() + timedelta(days=30)]
            st.markdown(f"#### 🛒 Compras del plan con fecha límite hasta el {D.hoy() + timedelta(days=30):%d/%m/%Y} ({len(prox)})")
            if len(prox): st.dataframe(tabla_visible(prox, ["Codigo", "Compra", "Primera_Necesidad", "Fecha_Limite", "Se_Registra_En"]), use_container_width=True, hide_index=True)

    # ---------------- LOGÍSTICA: PANEL ----------------
    elif pagina == "log_panel":
        st.markdown("### 📊 Panel Logística — Stocks, Costo Real y Resultado por Fase")
        proy_analisis = proyecto_global if proyecto_global in lista_todos_proyectos else st.selectbox("Proyecto", lista_todos_proyectos or ["Obra General"], index=idx_obra, key="panel_proy_sel")
        df_ro = calcular_ro_fases(libro, proy_analisis)
        if df_ro.empty: st.warning(f"`{proy_analisis}` no tiene fases cargadas. La PMO las carga con el formato PP en 'Cargar formatos SEM-PMO'.")
        else:
            fase_analisis = st.selectbox("Filtrar por Fase del plan vigente", ["Todas las fases (Consolidado)"] + df_ro["Fase"].astype(str).tolist(), key="panel_fase_sel")
            df_ro_v = df_ro if fase_analisis == "Todas las fases (Consolidado)" else df_ro[df_ro["Fase"].astype(str) == fase_analisis]
            meta_tot, costo_tot, ro_tot = df_ro_v["Meta"].sum(), df_ro_v["Costo_Real"].sum(), pd.to_numeric(df_ro_v["Margen_Meta"], errors="coerce").sum()
            t_log = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Insumos_Proyecto", "Inventario_Stock"]))
            df_stock = D.tabla_stock(t_log, proy_analisis)
            stock_val, criticos = (df_stock["Valorizado"].sum(), int((df_stock["Estado"] != "OK").sum())) if not df_stock.empty else (0.0, 0)
            st.markdown(f'<div class="alm-kpi-grid"><div class="alm-kpi"><div class="alm-kpi-label">Costo Real Aprobado</div><div class="alm-kpi-val">S/ {costo_tot:,.2f}</div><div class="alm-kpi-sub">{f"{costo_tot / meta_tot * 100:.1f}% de la meta" if meta_tot > 0 else "Sin meta cargada"}</div></div><div class="alm-kpi"><div class="alm-kpi-label">Presupuesto Meta</div><div class="alm-kpi-val">S/ {meta_tot:,.2f}</div><div class="alm-kpi-sub">Sin IGV</div></div><div class="alm-kpi"><div class="alm-kpi-label">Margen al término, respecto a la meta</div><div class="alm-kpi-val">{"-" if ro_tot < 0 else ""}S/ {abs(ro_tot):,.2f}</div><div class="alm-kpi-sub">{f"{ro_tot / meta_tot * 100:.1f}% de la meta" if meta_tot > 0 else "Sin meta cargada"}</div></div><div class="alm-kpi"><div class="alm-kpi-label">Stock Valorizado</div><div class="alm-kpi-val">S/ {stock_val:,.2f}</div><div class="alm-kpi-sub">{criticos} materiales por revisar</div></div></div>', unsafe_allow_html=True)
            cg1, cg2 = st.columns(2)
            with cg1: render_barras_svg("🎯 Meta por Fase (S/)", [(str(r["Fase"]), float(r["Meta"])) for _, r in df_ro_v.sort_values("Meta", ascending=False).head(10).iterrows()], color=COLORES["verde"])
            with cg2: render_barras_svg("💸 Costo Real por Fase (S/)", [(str(r["Fase"]), float(r["Costo_Real"])) for _, r in df_ro_v.sort_values("Costo_Real", ascending=False).iterrows() if r["Costo_Real"] > 0], color=COLORES["azul"])
            cg3, cg4 = st.columns(2)
            with cg3: render_barras_svg("📦 Stock por Categoría (S/)", [(str(k) or "Sin categoría", float(v)) for k, v in df_stock.groupby("Categoria")["Valorizado"].sum().sort_values(ascending=False).items()] if not df_stock.empty else [], color=COLORES["azul"])
            with cg4:
                df_cs_p = D.del_proyecto(t_log["CS_Compras"], proy_analisis)
                render_barras_svg("📌 Requerimientos por Estado", list(df_cs_p["Estado"].astype(str).value_counts().to_dict().items()) if not df_cs_p.empty else [], color=COLORES["ambar"])
            st.dataframe(df_ro.drop(columns=["Orden"]).rename(columns={"Costo_Real": "Costo real", "Costo_Proyectado": "Costo proyectado", "Margen_Meta": "Margen respecto a la meta"}), use_container_width=True, hide_index=True)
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
        t_cs = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Pedidos_Material"]))
        df_pc = D.pedidos(t_cs, proy_op)
        lin_c = {f"{r['Pedido']}-{r['Linea']}": r for r in df_pc.to_dict(orient="records") if r["Falta_Comprar"] > 0 and not r["En_Compra"]} if not df_pc.empty else {}
        ped_c = st.selectbox(f"Pedido de campo que se compra ({len(lin_c)} por comprar)", [""] + list(lin_c), format_func=lambda c: f"{c} · {lin_c[c]['Material']}, {D.cant(lin_c[c]['Falta_Comprar'])} {lin_c[c]['Unidad']}" + (f", para el {lin_c[c]['Para_Cuando']:%d/%m}" if lin_c[c]["Para_Cuando"] else "") if c else "No viene de un pedido", key=f"cs_ped_{proy_op}_{n_reg}")
        lc = lin_c.get(ped_c, {})
        sub_cs = elegir_subfase(t_cs, proy_op, f"cs_sub_{ped_c}", valor=lc.get("Subfase", ""))
        df_plan = D.del_proyecto(t_cs["Plan_Compras"], proy_op)
        plan = {r["Codigo"]: r for r in df_plan.to_dict(orient="records")} if not df_plan.empty else {}
        cod_plan = st.selectbox("Compra o servicio del plan", ["Fuera del plan"] + list(plan), format_func=lambda c: c if c not in plan else f"{c} · {plan[c]['Compra']}" + (f" (meta S/ {D.num(plan[c]['Meta']):,.0f})" if ve_montos else ""), key=f"cs_plan_{proy_op}")
        pl = plan.get(cod_plan, {})
        a_almacen = str(pl.get("Se_Registra_En", "")).lower().startswith("kardex")
        with st.form(f"form_cs_{proy_op}_{cod_plan}_{ped_c}_{n_reg}"):
            c1, c2, c3 = st.columns(3)
            c_fecha, c_cod, c_est = c1.date_input("Fecha", value=D.hoy(), max_value=D.hoy()), c2.text_input("Código Requerimiento", value=ped_c, placeholder="Ej. REQ-001", disabled=bool(lc), help="El de un pedido no se cambia: con él la app sabe que ya se está comprando." if lc else None), c3.selectbox("Estado", ["Pendiente", "Cotizado", "Aprobado", "Comprado", "Recibido"])
            c4, c5, c6 = st.columns([2.2, 1.2, 1.2])
            c_desc = c4.text_input("Descripción del material o servicio", value=str(lc.get("Material") or pl.get("Compra", "")))
            recursos = ["MAT", "SC", "EQ", "MO"]
            c_rec = c5.selectbox("Recurso", recursos, index=recursos.index(pl["Recurso"]) if pl.get("Recurso") in recursos else 0, format_func=lambda r: dict(D.RECURSOS)[r])
            c_dest = c6.selectbox("Destino", ["Almacén", "Directo a obra", "Control de concreto"], index=0 if lc else (2 if D.es_concreto(pl.get("Compra")) else (0 if a_almacen or not pl else 1)))
            c7, c8, *c9, c10 = st.columns(4 if ve_montos else 3)
            und_c = UNIDADES + ([lc["Unidad"]] if lc.get("Unidad") and lc["Unidad"] not in UNIDADES else [])
            c_cant, c_unid = c7.number_input("Cantidad", min_value=0.0, value=float(lc.get("Falta_Comprar") or 1.0), step=1.0), c8.selectbox("Unidad", und_c, index=und_c.index(lc.get("Unidad") or "und"))
            c_mp, c_mr = c9[0].number_input("Monto presupuestado sin IGV (S/)", min_value=0.0, value=0.0, step=100.0) if c9 else "", c10.number_input("Monto real sin IGV (S/)", min_value=0.0, value=0.0, step=100.0)
            c11, c12 = st.columns(2)
            c_prov, c_coment = c11.text_input("Proveedor"), c12.text_input("Comentario")
            st.caption("Lo comprado para almacén pasa a costo cuando sale en el kardex; lo directo a obra, cuando la compra está Comprada o Recibida y aprobada por la PMO; el concreto premezclado, con cada vaciado.")
            if st.form_submit_button("Guardar Registro"):
                if not sub_cs["Fase"]: st.warning("Elige la subfase.")
                elif not c_desc.strip(): st.warning("Ingresa la descripción.")
                elif c_est in ("Comprado", "Recibido") and c_mr <= 0: st.warning("Una compra hecha necesita su monto real sin IGV.")
                else:
                    agregar_registro(libro, "CS_Compras", registro_nuevo({"Fecha": str(c_fecha), "Proyecto": proy_op, "Fase": sub_cs["Fase"], "Subfase": sub_cs["Subfase"], "Codigo_Req": ped_c or c_cod or f"REQ-{D.ahora():%y%m%d%H%M%S}", "Descripcion": c_desc, "Categoria": dict(D.RECURSOS)[c_rec], "Cantidad": c_cant, "Unidad": c_unid, "Monto_Presupuestado": c_mp, "Monto_Real": c_mr, "Estado": c_est, "Proveedor": c_prov, "Comentario": c_coment, "Compra_Plan": cod_plan if pl else "", "Recurso": c_rec, "Destino": c_dest}, usuario_reg))
                    terminar("✅ Requerimiento guardado. Queda pendiente de validación por la PMO.")
        df_cs = D.del_proyecto(t_cs["CS_Compras"], proy_op)
        if df_cs.empty: st.info("Sin compras registradas en esta obra.")
        else:
            st.dataframe(tabla_visible(D.con_subfase(df_cs.tail(30), t_cs, proy_op), ["Fecha", "Fase", "Subfase", "Codigo_Req", "Descripcion", "Recurso", "Destino", "Cantidad", "Unidad", "Estado"] + (["Monto_Presupuestado"] if ve_montos else []) + ["Monto_Real", "Proveedor", "Estado_Validacion"]), use_container_width=True, hide_index=True)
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

    # ---------------- ALMACÉN: STOCK, CONSUMO, ENTREGAS A SC Y VALOR MENSUAL ----------------
    elif pagina == "log_stock":
        st.markdown("### 📦 Inventario y Stock")
        proy_op = resolver_proyecto()
        t_st = sin_precio_meta(leer_tablas(libro, tuple(D.HOJAS_TABLERO)))
        df_ex = D.existencias(t_st, proy_op)
        ing_st = {}  # {código: [(fecha, cantidad)]}, lo aprobado y lo que espera validación
        for m_ in D._movs(t_st, proy_op):
            if m_["_t"] == "entrada" and m_["_f"] and m_["_f"] <= D.hoy(): ing_st.setdefault(m_["_c"], []).append((m_["_f"], m_["_q"]))
        tabs_s = st.tabs(["📦 Stock", "📈 Ingresos y salidas", "🎯 Contra el presupuesto", "🤝 Entregado a SC"] + (["💰 Valor por mes"] if ve_costos else []))
        with tabs_s[0]:
            if df_ex.empty: st.info("Aún no hay stock. Se forma con los ingresos o con el primer conteo físico, en Ingresos y salidas.")
            else:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Materiales con stock", int((df_ex["Stock"] > 0).sum())); m2.metric("Hay que pedir", int(df_ex["Situacion"].isin(D.SIT_PEDIR).sum())); m3.metric("Con movimientos por validar", int((df_ex["Por_Validar"] != 0).sum()))
                if ve_costos: m4.metric("Valor del almacén", f"S/ {df_ex['Valorizado'].sum():,.0f}")
                ver_s = st.radio("Mostrar", ["Todos", "Los que hay que pedir", "Con stock"], horizontal=True, key="st_ver", label_visibility="collapsed")
                v_s = df_ex if ver_s == "Todos" else df_ex[df_ex["Situacion"].isin(D.SIT_PEDIR) if ver_s != "Con stock" else df_ex["Stock"] > 0]
                v_s = v_s.assign(Situacion=[f"{ICONO_STOCK[x]} {x}" for x in v_s["Situacion"]], Ult_Ingreso=pd.to_datetime([max(ing_st[c_])[0] if c_ in ing_st else None for c_ in v_s["Codigo"]]))
                if v_s.empty: st.success("Ningún material por pedir.")
                else: mostrar_alm(v_s[["Situacion", "Material", "Stock", "Unidad", "Ult_Ingreso", "Dias", "Uso_Semanal", "Por_Validar", "Codigo"] + (["Costo_Promedio", "Valorizado"] if ve_costos else [])], NOMBRES_ALM)
                st.caption(f"Incluye lo que todavía espera validación, porque ya está en el almacén o en obra. El uso por semana sale de las últimas {D.SEMANAS_USO} semanas. 🔴 alcanza para {D.DIAS_URGENTE} días o menos; 🟠 para {D.DIAS_PEDIR} días o menos. Si un material entró varias veces se ve la última fecha; las demás están en la pestaña Ingresos y salidas.")
        with tabs_s[1]:
            et_g = {} if df_ex.empty else {r["Codigo"]: f"{r['Codigo']} · {r['Material']} ({r['Unidad']})" for r in df_ex.to_dict(orient="records")}
            if not et_g: st.info("Sin movimientos registrados en esta obra.")
            else:
                c_g = st.selectbox("Material", list(et_g), format_func=et_g.get, key=f"st_mat_{proy_op}")
                df_g = D.movimiento_semanal(t_st, proy_op, c_g)
                if df_g.empty: st.info("Este material solo tiene conteos: todavía no hay ingresos ni salidas.")
                else:
                    grafico_material(df_g, next(r["Unidad"] for r in df_ex.to_dict(orient="records") if r["Codigo"] == c_g))
                    st.caption("Acumulado por semana. La distancia entre las dos líneas es lo que debería quedar en el almacén, sin contar los ajustes por conteo.")
                    if c_g in ing_st: mostrar_alm(pd.DataFrame([{"Fecha de ingreso": pd.Timestamp(f_), "Cantidad": q_, "Unidad": next(r["Unidad"] for r in df_ex.to_dict(orient="records") if r["Codigo"] == c_g)} for f_, q_ in sorted(ing_st[c_g], reverse=True)]), NOMBRES_ALM)
                    with st.expander("Ver los datos"): st.dataframe(df_g.assign(Semana_al=[f"{x:%d/%m/%Y}" for x in df_g["Semana_al"]]).rename(columns={"Semana_al": "Semana al"}), use_container_width=True, hide_index=True)
        with tabs_s[2]:
            por_f = st.checkbox("Separar por fase", key="st_fase")
            df_u = D.uso_contra_ppto(t_st, proy_op, por_f)
            if df_u.empty: st.info("Esta obra no tiene insumos del presupuesto cargados.")
            else:
                pasan = df_u[(df_u["Saldo"] < 0) & (df_u["Ppto"] > 0)]
                if len(pasan): st.warning(f"{cuantos(len(pasan), 'material', 'es')} por encima del presupuesto: " + "; ".join(f"{r['Material']}{' en ' + r['Fase'] if por_f else ''} ({D.cant(r['Usado'])} de {D.cant(r['Ppto'])} {r['Unidad']})" for r in pasan.head(5).to_dict(orient="records")) + ".")
                mostrar_alm(df_u[(["Fase"] if por_f else []) + ["Material", "Unidad", "Ppto", "Usado", "Saldo", "Usado_Pct", "Ppto_SC", "Codigo"] + (["Meta"] if ve_montos else [])], NOMBRES_ALM)
                st.caption("Lo usado son las salidas menos las devoluciones y, en el concreto premezclado, los m³ de los vaciados. «Lo pone el SC» es la cantidad que, según el presupuesto, no compra SEMBRA.")
        with tabs_s[3]:
            c1, c2 = st.columns([1, 2.4])
            f_sc = c1.date_input("Corte", value=D.hoy(), max_value=D.hoy(), key="st_sc_f")
            df_e = D.entregas_sc(t_st, proy_op, f_sc)
            if df_e.empty: st.info("Todavía no hay material entregado a subcontratistas.")
            else:
                sc_e = c2.selectbox("Subcontratista", ["Todos"] + list(dict.fromkeys(df_e["SC"])), key=f"st_sc_{proy_op}")
                v_e = df_e if sc_e == "Todos" else df_e[df_e["SC"] == sc_e]
                if ve_costos: st.metric("Falta descontar en su valorización", f"S/ {D.descuento_pendiente(t_st, proy_op, f_sc, set(v_e['SC'])):,.2f}")
                cols_e = ["SC", "Material", "Unidad", "Entregado", "A_Descontar"] + (["Monto_Descontar"] if ve_costos else []) + ["Por_Validar", "Lo_Pone"]
                mostrar_alm(v_e[cols_e], NOMBRES_ALM)
                st.caption("Entregado es lo aprobado, menos lo que devolvió. Solo lo marcado «se descuenta» tiene monto: no entra como costo de materiales en el RO, porque se recupera al valorizar al SC.")
                st.download_button("⬇️ Descargar (CSV)", data=v_e[cols_e].rename(columns=NOMBRES_ALM).to_csv(index=False).encode("utf-8-sig"), file_name=f"entregado_sc_{proy_op.replace(' ', '_')}_{f_sc}.csv", mime="text/csv", key="dl_esc")
        if ve_costos:
            with tabs_s[4]:
                df_vm = D.stock_mensual(t_st, proy_op)
                if df_vm.empty: st.info("Todavía no hay ingresos aprobados para valorizar.")
                else:
                    ult = df_vm.iloc[-1]
                    m1, m2, m3 = st.columns(3)
                    m1.metric(f"Gasto previsto, {mes_corto(ult['Mes'])}", f"S/ {ult['Previsto']:,.0f}"); m2.metric("Comprado en el mes", f"S/ {ult['Ingresos']:,.0f}"); m3.metric("Consumido en el mes (ya está en el RO)", f"S/ {ult['Consumido']:,.0f}")
                    grafico_stock_mes(df_vm)
                    mostrar_alm(df_vm.assign(Mes=[mes_corto(x) for x in df_vm["Mes"]], Cierre=[f"{x:%d/%m/%Y}" for x in df_vm["Cierre"]]), {**NOMBRES_ALM, "A_Descontar": NOMBRES_ALM["A_Descontar_S"]})
                    st.caption("El gasto previsto es lo que quedó en el almacén al cierre: ya está comprado y todavía no se usa. Se muestra aparte del costo real para no contar dos veces el mismo material. Solo suma lo aprobado, sin IGV.")
                    mes_v = st.selectbox("Ver de qué materiales se compone", list(df_vm["Mes"])[::-1], format_func=mes_corto, key=f"st_mes_{proy_op}")
                    det_v = D.stock_al(t_st, proy_op, df_vm.set_index("Mes").at[mes_v, "Cierre"], False)
                    det_v = det_v[det_v["Stock"] != 0].sort_values("Valorizado", ascending=False)
                    mostrar_alm(det_v[["Material", "Stock", "Unidad", "Costo_Promedio", "Valorizado"]], NOMBRES_ALM)

    # ---------------- PEDIDOS DE MATERIAL ----------------
    elif pagina == "log_pedidos":
        st.markdown("### 🧺 Pedidos de material")
        proy_op = resolver_proyecto()
        t_pe = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Pedidos_Material"]))
        df_pe, puede_pedir = D.pedidos(t_pe, proy_op), es_campo or es_residencia or es_pmo
        tabs_p = st.tabs((["📝 Pedir"] if puede_pedir else []) + ["📋 Seguimiento"])
        if puede_pedir:
            with tabs_p[0]:
                cat = catalogo_obra(t_pe, proy_op)
                p1, p2, p3 = st.columns([1, 1, 2.6])
                p_fecha, p_para, p_com = D.hoy(), p1.date_input("¿Para cuándo se necesita?", value=D.hoy() + timedelta(days=1), min_value=D.hoy(), key=f"pe_f_{n_reg}"), p3.text_input("Comentario (opcional)", key=f"pe_c_{n_reg}")
                p2.text_input("Pedido", value=D.siguiente_pedido(t_pe, proy_op), disabled=True, key=f"pe_n_{proy_op}_{n_reg}")
                hay_p = D.stock_disponible(t_pe, proy_op)
                filas_p = rejilla_materiales(t_pe, proy_op, f"pe_{proy_op}_{n_reg}", {c: f"{c} · {v['Material']} ({v['Unidad']})" + (f", hay {D.cant(hay_p[c])}" if hay_p.get(c, 0) > 0 else "") for c, v in cat.items()})
                formulario_material(t_pe, cat, proy_op)
                regs_p, err_p, avi_p = D.armar_pedido(t_pe, proy_op, {"Fecha": p_fecha, "Para_Cuando": p_para, "Comentario": p_com}, filas_p, cat, D.partidas_obra(t_pe, proy_op))
                for a in avi_p: st.warning(a)
                if st.button("Enviar pedido", type="primary", key="btn_pedido"):
                    if err_p: st.error("  \n".join(err_p))
                    else:
                        agregar_registros(libro, "Pedidos_Material", [registro_nuevo(r, usuario_reg) for r in regs_p])
                        terminar(f"✅ Pedido {regs_p[0]['Pedido']} enviado: {cuantos(len(regs_p), 'material', 'es')}. {'La PMO' if es_residencia else 'El Residente'} lo valida y después lo atiende almacén.")
        with tabs_p[-1]:
            if df_pe.empty: st.info("Todavía no hay pedidos en esta obra.")
            else:
                abiertos = df_pe["Estado"].isin(["Por validar", "Observado", "Por atender", "Atendido en parte"])
                tarde = abiertos & df_pe["Para_Cuando"].map(lambda f_: f_ is not None and f_ < D.hoy())
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Por validar", int((df_pe["Estado"] == "Por validar").sum())); m2.metric("Por atender", int(df_pe["Estado"].isin(["Por atender", "Atendido en parte"]).sum())); m3.metric("Hay que comprar", int((df_pe["Falta_Comprar"] > 0).sum())); m4.metric("Fuera de fecha", int(tarde.sum()))
                ver_p = st.radio("Mostrar", ["Abiertos", "Hay que comprar", "Todos"], horizontal=True, key="pe_ver", label_visibility="collapsed")
                v_p = df_pe.assign(Estado=[f"{'🔴' if x else ICONO_PEDIDO[e]} {e}" for x, e in zip(tarde, df_pe["Estado"])], Para_Cuando=[f"{f_:%d/%m/%Y}" if f_ else "" for f_ in df_pe["Para_Cuando"]])
                v_p = v_p[abiertos if ver_p == "Abiertos" else (df_pe["Falta_Comprar"] > 0 if ver_p != "Todos" else abiertos | ~abiertos)][::-1]
                nom_p, par_p = D.nombres_subfase(t_pe, proy_op), D.nombres_partidas(t_pe, proy_op)
                v_p = v_p.assign(Subfase=[f"{s} {nom_p.get(s, '')}".strip() for s in v_p["Subfase"]], Item=[f"{i} {par_p.get(i, '')}".strip() for i in v_p["Item"]])
                if v_p.empty: st.success("Nada pendiente.")
                else: mostrar_alm(v_p[["Pedido", "Estado", "Para_Cuando", "Material", "Cantidad", "Unidad", "Entregado", "En_Almacen", "Falta_Comprar", "En_Compra", "Subfase", "Item", "Pidio", "Comentario", "Observacion"]], {**NOMBRES_ALM, "Observacion": "Lo que observó quien valida"})
                st.caption("🔴 pasó la fecha en que se necesitaba. «En almacén» es lo que se puede entregar hoy: si dos pedidos quieren lo mismo, se reserva para el que lo necesita antes.")

    # ---------------- LOGÍSTICA: INGRESOS Y SALIDAS (KARDEX) ----------------
    elif pagina == "log_kardex":
        st.markdown("### 🔄 Ingresos y salidas de almacén")
        proy_op = resolver_proyecto()
        t_kx = leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["Personal_Obra", "Pedidos_Material"]))
        df_ins, df_mov = D.del_proyecto(t_kx["Insumos_Proyecto"], proy_op), D.del_proyecto(t_kx["CS_Movimientos"], proy_op)
        hay, partidas_k = D.stock_disponible(t_kx, proy_op), D.partidas_obra(t_kx, proy_op)
        cat = catalogo_obra(t_kx, proy_op)
        nombre_m = lambda c_: f"{c_} · {cat[c_]['Material']} ({cat[c_]['Unidad']})"
        sin_costo = []  # ingresos antiguos, de antes de que el costo fuera obligatorio
        if es_pmo or es_logistica or rol_norm in ("oficina_tecnica", "administracion", "almacen"):
            ent = D.solo_aprobados(D.del_proyecto(D.con_pendientes(t_kx)["CS_Movimientos"], proy_op))
            if not ent.empty: sin_costo = sorted({str(c_).strip().upper() for c_ in D.columna(ent, "Codigo")[D.columna(ent, "Tipo_Movimiento").map(D.norm).str.contains("entrada") & (D.cnum(ent, "Costo_Unitario") <= 0)]})
        puede_tc = es_pmo or es_logistica or rol_norm in ("oficina_tecnica", "administracion")
        usd_k = D.compras_dolares(t_kx, proy_op) if puede_tc or rol_norm == "almacen" else []
        sol_k = D.compras_dolares(t_kx, proy_op, en_soles=True) if puede_tc else []
        hay_usd = bool(usd_k or sol_k)
        tabs_k = st.tabs(["📥 Ingreso", "📤 Salida a obra", "↩️ Devolución", "🔢 Conteo físico", "📒 Movimientos", "📄 Cargar log de Excel"] + (["💵 Compras en dólares"] if hay_usd else []) + (["💲 Precios que faltan"] if sin_costo else []))

        with tabs_k[0]:
            i1, i2, i3, i4 = st.columns([1, 1.2, 1.6, 1.8])
            g_fecha, g_doc = i1.date_input("Fecha en que llegó", value=D.hoy(), max_value=D.hoy(), key=f"in_f_{proy_op}"), i2.text_input("Guía o factura", key=f"in_d_{n_reg}")
            g_prov = i3.selectbox("Proveedor", D.proveedores(t_kx, proy_op), index=None, placeholder="Elige o escribe uno nuevo", accept_new_options=True, key=f"in_p_{proy_op}_{n_reg}")
            df_oc = D.del_proyecto(t_kx["CS_Compras"], proy_op)
            ocs = {str(r["Codigo_Req"]): r for r in df_oc.to_dict(orient="records") if D.norm(r.get("Estado")) in ("aprobado", "comprado", "recibido") and D.norm(r.get("Destino")).startswith("almacen")} if not df_oc.empty else {}
            g_oc = i4.selectbox("Compra que se recibe (opcional)", [""] + list(ocs), format_func=lambda c_: f"{c_} · {ocs[c_].get('Descripcion', '')}, {D.cant(ocs[c_].get('Cantidad'))} {ocs[c_].get('Unidad', '')}" if c_ else "Sin compra asociada", key=f"in_o_{proy_op}_{n_reg}")
            m1, m2, m3 = st.columns([1.5, 1.5, 2.6])
            con_igv = m1.radio("Los costos que vas a escribir están", ["Sin IGV", "Con IGV"], horizontal=True, key=f"in_igv_{n_reg}", help="Si la factura trae el precio con IGV, marca «Con IGV» y la app lo descuenta.") == "Con IGV"
            en_usd = m2.radio("Moneda de la factura", ["Soles", "Dólares"], horizontal=True, key=f"in_mon_{n_reg}", help="El acero suele facturarse en dólares. La app guarda el precio original y lo pasa a soles.") == "Dólares"
            tc_in = D.num(m3.number_input("Tipo de cambio de la factura (S/ por US$) *", min_value=0.0, value=None, step=0.001, format="%.3f", placeholder="Ej. 3.475", key=f"in_tc_{n_reg}", help="El de venta que publica la SUNAT para la fecha de la factura. No uses uno fijo para todas.")) if en_usd else 0.0
            filas_in = rejilla_lista(f"in_{proy_op}_{n_reg}", [], {"Codigo": {c_: nombre_m(c_) for c_ in cat}, "Und_Nuevo": {u_: u_ for u_ in UNIDADES}, "Conformidad": {x: x for x in D.ESTADOS_RECIBO}}, {"Cant_Guia": ("Según guía", "Si lo dejas vacío, se toma lo recibido.", False, 95), "Recibido": ("Recibido", "Solo lo que quedó bueno y entra al almacén.", False, 95), "Costo": (f"Costo unitario ({'US$' if en_usd else 'S/'}) *", "Obligatorio. Con este costo sale el material al RO.", True, 145)},
                                      {"Codigo": ("Material de la lista", 290), "Nuevo": ("O escribe uno nuevo", 230), "Und_Nuevo": ("Su unidad", 95), "Conformidad": ("Estado", 110), "Observacion": ("Observación", 190)}, ["Codigo", "Nuevo", "Und_Nuevo", "Recibido", "Costo", "Cant_Guia", "Conformidad", "Observacion"])
            def armar_in(t_):
                f_, c_, altas_, e1_, avi_ = D.con_materiales_nuevos(t_, proy_op, filas_in, cat, usuario_reg)
                regs_, e2_ = D.armar_ingreso(proy_op, {"Fecha": g_fecha, "Documento": g_doc, "Proveedor": g_prov, "Compra": g_oc, "Responsable": str(nombre_actual), "Moneda": D.DOLARES if en_usd else D.SOLES, "Tipo_Cambio": tc_in}, f_, c_, D.num(D.parametros(t_kx, proy_op)["IGV_PCT"]) if con_igv else 0.0)
                return regs_, altas_, e1_ + [x for x in e2_ if not e1_ or "elige el material" not in x], avi_
            regs_in, altas_in, err_in, avi_in = armar_in(t_kx)
            tot_in = sum(D.num(f_.get("Recibido")) * D.num(f_.get("Costo")) for f_ in filas_in) / ((1 + D.num(D.parametros(t_kx, proy_op)["IGV_PCT"]) / 100) if con_igv else 1)
            st.caption((f"**Total del ingreso: US\\$ {tot_in:,.2f}" + (f" × {tc_in:.3f} = S/ {tot_in * tc_in:,.2f}" if tc_in else "") if en_usd else f"**Total del ingreso: S/ {tot_in:,.2f}") + " sin IGV.** Una fila por material. El costo unitario es obligatorio. Si no pones el estado, la app compara lo recibido con la guía.")
            st.caption("¿No está en la lista? Escríbelo en «O escribe uno nuevo», con su medida y su unidad. Al registrar el ingreso queda en la lista de la obra, para todos.")
            casilla_sc(proy_op)
            for a in avi_in: st.warning(a)
            antes_in = D.ingreso_repetido(t_kx, proy_op, g_doc, g_prov)
            sigue_in = st.checkbox(f"La {g_doc.strip()} de {g_prov} ya se registró el {antes_in:%d/%m/%Y}. Es la misma y faltaba agregar estos materiales.", key=f"in_rep_{n_reg}") if antes_in else True
            if st.button("Registrar ingreso", type="primary", key="btn_ingreso"):
                if err_in: st.error("  \n".join(err_in))
                elif not sigue_in: st.warning("Ese documento ya está registrado. Marca la casilla si solo faltaba agregar materiales.")
                else:
                    if altas_in: regs_in, altas_in, err_in, _ = armar_in(lista_fresca(t_kx))
                    if err_in: st.error("  \n".join(err_in))
                    else:
                        if altas_in: agregar_registros(libro, "Insumos_Proyecto", altas_in)
                        regs_in = registros_almacen(t_kx, regs_in, usuario_reg, es_pmo); agregar_registros(libro, "CS_Movimientos", regs_in)
                        caro_in = [r["Material"] for r in regs_in if r["Estado_Validacion"] == "Pendiente"]
                        dif_in = [f"{r['Material']} ({r['Conformidad'].lower()})" for r in regs_in if r["Conformidad"] != "Conforme"]
                        terminar(f"✅ Ingreso {g_doc.strip()} registrado: {cuantos(len(regs_in), 'material', 'es')}, S/ {sum(r['Costo_Total'] for r in regs_in):,.2f} sin IGV. Ya está en el stock." + (" Se agregó a la lista: " + ", ".join(f"{a['Material']} ({a['Codigo']})" for a in altas_in) + "." if altas_in else "") + (f" ⚠️ Revisa el costo de {', '.join(caro_in)}: se sale de lo usual. Pasa al RO cuando la PMO lo confirme." if caro_in else "") + (f" ⚠️ Con diferencia: {', '.join(dif_in)}." if dif_in else ""))

        with tabs_k[1]:
            con_stock = [c_ for c_ in cat if hay.get(c_, 0) > 0]
            if not con_stock: st.info("No hay materiales con stock para entregar. Registra primero el ingreso o el primer conteo.")
            else:
                df_pe = D.pedidos(t_kx, proy_op)
                df_pe = df_pe[df_pe["Estado"].isin(["Por atender", "Atendido en parte"])] if not df_pe.empty else df_pe
                det_pe = {p: g for p, g in df_pe.groupby("Pedido", sort=False)} if not df_pe.empty else {}
                s1, s2, s3 = st.columns([1, 1.1, 2.6])
                v_fecha, v_vale = s1.date_input("Fecha del vale", value=D.hoy(), max_value=D.hoy(), key=f"sa_f_{proy_op}"), s2.text_input("N° del vale de papel", placeholder="Ej. 0125", key=f"sa_v_{proy_op}_{n_reg}")
                v_ped = s3.selectbox("Pedido que se atiende (opcional)", [""] + list(det_pe), format_func=lambda p: f"{p} · {cuantos(len(det_pe[p]), 'material', 'es')} · {', '.join(det_pe[p]['Material'])[:70]}" if p else "Sin pedido", key=f"sa_pe_{proy_op}_{n_reg}")
                r1, r2, r3 = st.columns([1.5, 1.7, 1.5])
                a_sc = r1.radio("Se entrega a", ["Personal de casa", "Subcontratista"], horizontal=True, key=f"sa_a_{n_reg}") == "Subcontratista"
                v_sc = r2.selectbox("Nombre del SC", D.subcontratistas(t_kx, proy_op), index=None, placeholder="Elige o escribe uno nuevo", accept_new_options=True, key=f"sa_sc_{proy_op}_{n_reg}") if a_sc else ""
                v_des = r3.radio("¿Se le descuenta?", ["No", "Sí"], horizontal=True, key=f"sa_d_{n_reg}", help="Sí: su valor se junta en Inventario y Stock, pestaña Entregado a SC, para descontarlo en su valorización.") == "Sí" if a_sc else False
                if v_sc and (par_s := D.sc_parecido(v_sc, D.subcontratistas(t_kx, proy_op))): st.warning(f"⚠️ «{v_sc}» se parece a **{par_s}**, que ya está registrado. Si es el mismo, elígelo de la lista.")
                gente = D.del_proyecto(t_kx["Personal_Obra"], proy_op)
                v_quien = (r3 if not a_sc else r2).selectbox("Quién retira" + (" (opcional)" if a_sc else ""), sorted({str(x).strip() for x, a in zip(gente["Trabajador"], D.columna(gente, "Activo")) if str(x).strip() and D.norm(a) != "no"}) if not gente.empty else [], index=None, placeholder="Elige o escribe el nombre", accept_new_options=True, key=f"sa_q_{proy_op}_{a_sc}_{n_reg}")
                base_sa = [{"Codigo": r["Codigo"], "Cantidad": r["En_Almacen"], "Subfase": r["Subfase"], "Item": r["Item"]} for r in det_pe[v_ped].to_dict(orient="records") if r["En_Almacen"] > 0] if v_ped else []
                filas_sa = rejilla_materiales(t_kx, proy_op, f"sa_{proy_op}_{v_ped}_{n_reg}", {c_: f"{nombre_m(c_)}, hay {D.cant(hay[c_])}" for c_ in con_stock}, base_sa)
                if v_ped and (det_pe[v_ped]["Falta_Comprar"] > 0).any(): st.info("De ese pedido no alcanza: " + "; ".join(f"{r['Material']}, faltan {D.cant(r['Falta_Comprar'])} {r['Unidad']}" for r in det_pe[v_ped].to_dict(orient="records") if r["Falta_Comprar"] > 0) + ". Queda pendiente.")
                regs_sa, err_sa, avi_sa = D.armar_salida(t_kx, proy_op, {"Fecha": v_fecha, "Vale": v_vale, "A_SC": a_sc, "SC": v_sc, "Retira": v_quien, "Descontar": v_des, "Pedido": v_ped}, filas_sa, cat, partidas_k)
                for a in avi_sa: st.warning(a)
                antes_sa = D.vale_registrado(t_kx, proy_op, v_vale); dia_v = f" el {antes_sa['Fecha']:%d/%m/%Y}" if antes_sa and antes_sa["Fecha"] else ""
                sigue_sa = st.checkbox(f"El vale {v_vale.strip()} ya se registró{dia_v} con {cuantos(antes_sa['Materiales'], 'material', 'es')}. Es el mismo y faltaba agregar estos.", key=f"sa_rep_{n_reg}") if antes_sa else True
                if st.button("Registrar salida", type="primary", key="btn_salida"):
                    if err_sa: st.error("  \n".join(err_sa))
                    elif not sigue_sa: st.warning("Ese número de vale ya está registrado. Marca la casilla si solo faltaba agregar materiales.")
                    else:
                        agregar_registros(libro, "CS_Movimientos", registros_almacen(t_kx, regs_sa, usuario_reg, es_pmo))
                        terminar(f"✅ Vale {v_vale.strip()} registrado: {cuantos(len({r['Codigo'] for r in regs_sa}), 'material', 'es')}{f' para {v_sc}' if a_sc else ''}. Ya salió del stock." + (" ⚠️ " + " ".join(avi_sa) if avi_sa else ""))
                faltan_v = D.vales_faltantes(t_kx, proy_op)
                if faltan_v: st.warning(f"Faltan pasar {cuantos(len(faltan_v), 'vale')} del talonario: {', '.join(str(x) for x in faltan_v[-15:])}. Si alguno se anuló, guárdalo en papel.")

        with tabs_k[2]:
            neto_d = {k: v for k, v in D.entregado_neto(t_kx, proy_op).items() if v[0] > 1e-9 and k[0] in cat}
            if not neto_d: st.info("Todavía no se ha entregado material que pueda volver.")
            else:
                d1, d2, d3, d4 = st.columns([1, 1.6, 1.7, 1])
                d_fecha, d_sc = d1.date_input("Fecha", value=D.hoy(), max_value=D.hoy(), key=f"dv_f_{proy_op}"), d2.radio("Devuelve", ["Personal de casa", "Subcontratista"], horizontal=True, key=f"dv_a_{n_reg}") == "Subcontratista"
                sc_d = [x for x in D.subcontratistas(t_kx, proy_op) if D.norm(x) in {k[2] for k in neto_d}]
                d_nom, d_doc = d3.selectbox("Nombre del SC", sc_d, index=None, placeholder="Los que recibieron material", key=f"dv_s_{proy_op}_{n_reg}") if d_sc else "", d4.text_input("Documento (opcional)", key=f"dv_d_{n_reg}")
                del_q = {k: v[0] for k, v in neto_d.items() if k[2] == D.norm(d_nom or "")} if not d_sc or d_nom else {}
                if d_sc and not d_nom: st.info("Elige el subcontratista que devuelve." if sc_d else "Ningún subcontratista tiene material por devolver.")
                elif not del_q: st.info("No hay material entregado por devolver.")
                else:
                    sel_d = st.multiselect("Material que vuelve", sorted({k[0] for k in del_q}), format_func=nombre_m, placeholder="Elige uno o varios", key=f"dv_m_{proy_op}_{D.norm(d_nom or '')}_{n_reg}")
                    if sel_d:
                        nom_d = D.nombres_subfase(t_kx, proy_op)
                        base_d = pd.DataFrame([{"_c": k[0], "_s": k[1], "Material": cat[k[0]]["Material"], "Subfase": f"{k[1]} {nom_d.get(k[1], '')}".strip(), "Unidad": cat[k[0]]["Unidad"], "Entregado": D.cant(q), "Vuelve": None, "Motivo": None} for k, q in sorted(del_q.items()) if k[0] in sel_d])
                        base_d["Vuelve"], base_d["Motivo"] = base_d["Vuelve"].astype("float64"), base_d["Motivo"].astype("string")
                        ed_d = rejilla(base_d, {"Vuelve": ("Vuelve al almacén", "", False)}, key=f"dv_ed_{proy_op}_{D.norm(d_nom or '')}_{'_'.join(sel_d)}_{n_reg}", placeholder="", use_container_width=True, hide_index=True, disabled=["Material", "Subfase", "Unidad", "Entregado"], column_config={"_c": None, "_s": None, "Entregado": "Entregado y no devuelto", "Motivo": st.column_config.TextColumn("Motivo", width="medium")})
                        filas_d = [{"Codigo": r["_c"], "Subfase": r["_s"], "Cantidad": r["Vuelve"], "Motivo": r["Motivo"]} for r in ed_d.astype(object).where(ed_d.notna(), None).to_dict(orient="records") if D.num(r["Vuelve"]) > 0]
                        if st.button("Registrar devolución", type="primary", key="btn_dev"):
                            regs_d, err_d = D.armar_devolucion(t_kx, proy_op, {"Fecha": d_fecha, "Vale": d_doc, "A_SC": d_sc, "SC": d_nom, "Quien": str(nombre_actual)}, filas_d, cat)
                            if err_d: st.error("Escribe cuánto vuelve de cada material." if not filas_d else "  \n".join(err_d))
                            else:
                                agregar_registros(libro, "CS_Movimientos", registros_almacen(t_kx, regs_d, usuario_reg, es_pmo))
                                terminar(f"✅ Devolución registrada: {cuantos(len(filas_d), 'material', 'es')}. Ya volvió al stock.")

        with tabs_k[3]:
            q1, q2 = st.columns([1, 2.6], vertical_alignment="bottom")
            f_ct = q1.date_input("Fecha del conteo", value=D.hoy(), max_value=D.hoy(), key=f"ct_f_{proy_op}")
            st_ct = D.stock_al(t_kx, proy_op, f_ct); en_app = {} if st_ct.empty else {c_: s for c_, s in zip(st_ct["Codigo"], st_ct["Stock"]) if c_ in cat}
            todos_ct = q2.checkbox("Mostrar todos los materiales de la obra (para el primer inventario)", value=not en_app, key=f"ct_t_{proy_op}_{bool(en_app)}")
            cods_ct = list(cat) if todos_ct else sorted(set(en_app) | (st.session_state.get("recien", set()) & set(cat)), key=lambda c_: cat[c_]["Material"])
            formulario_material(t_kx, cat, proy_op, casilla=False)
            if not cods_ct: st.info("No hay materiales por contar.")
            else:
                base_c = pd.DataFrame([{"Codigo": c_, "Material": cat[c_]["Material"], "Unidad": cat[c_]["Unidad"], "App": D.cant(en_app.get(c_, 0.0)), "Contado": None, "Motivo": None} for c_ in cods_ct])
                base_c["Contado"], base_c["Motivo"] = base_c["Contado"].astype("float64"), base_c["Motivo"].astype("string")
                ed_c = rejilla(base_c, {"Contado": ("Contado", "Déjalo vacío si no lo contaste.", False)}, key=f"ct_ed_{proy_op}_{f_ct}_{todos_ct}_{n_reg}", placeholder="", use_container_width=True, hide_index=True, disabled=["Codigo", "Material", "Unidad", "App"], column_config={"Codigo": st.column_config.TextColumn("Código", width="small"), "Material": st.column_config.TextColumn("Material", width="large"), "App": "Según la app", "Motivo": st.column_config.SelectboxColumn("Motivo de la diferencia", options=D.MOTIVOS_CONTEO, width="medium")})
                filas_c = ed_c.astype(object).where(ed_c.notna(), None).to_dict(orient="records")
                st.caption(f"Se compara con el stock al cierre del {f_ct:%d/%m/%Y}. Solo se registra lo que no coincide, y el stock queda en lo contado {'al guardarlo' if es_pmo else 'cuando la PMO lo aprueba'}.")
                if st.button("Registrar conteo", type="primary", key="btn_conteo"):
                    regs_c, err_c, igual_c = D.armar_conteo(t_kx, proy_op, f_ct, filas_c, cat, str(nombre_actual))
                    if err_c: st.error("  \n".join(err_c))
                    elif not regs_c: st.success(f"{cuantos(igual_c, 'material', 'es')} contados y todos coinciden con la app. No hay nada que corregir.")
                    else:
                        agregar_registros(libro, "CS_Movimientos", registros_almacen(t_kx, regs_c, usuario_reg, es_pmo))
                        terminar(f"✅ Conteo registrado: {cuantos(len(regs_c), 'diferencia')}{f' y {igual_c} que coinciden' if igual_c else ''}. {'El stock ya quedó en lo contado' if es_pmo else 'El stock cambia cuando la PMO lo apruebe'}.")

        with tabs_k[4]:
            if df_mov.empty: st.info("Sin movimientos registrados en esta obra.")
            else:
                f1, f2, f3 = st.columns([1, 1, 2])
                tipo_f, est_f, bus_f = f1.selectbox("Movimiento", ["Todos", "Entrada", "Salida", "Devolución", "Ajuste"], format_func=lambda x: {"Entrada": "Ingreso", "Ajuste": "Conteo"}.get(x, x), key="kx_tf"), f2.selectbox("Estado", ["Todos", "Pendiente", "Aprobado", "Observado", "Rechazado"], key="kx_ef"), f3.text_input("Buscar", placeholder="Material, guía, vale, proveedor o SC", key="kx_bus")
                vm = df_mov[((D.columna(df_mov, "Tipo_Movimiento").astype(str) == tipo_f) | (tipo_f == "Todos")) & ((D.estado_validacion(df_mov) == est_f) | (est_f == "Todos"))]
                if bus_f.strip() and len(vm): vm = vm[[D.norm(bus_f) in D.norm(" ".join(str(r.get(c_) or "") for c_ in ("Codigo", "Material", "Documento_Ref", "Proveedor", "Subcontratista", "Responsable"))) for r in vm.to_dict(orient="records")]]
                cols_m = ["Fecha", "Tipo_Movimiento", "Estado_Validacion", "Documento_Ref", "Material", "Cantidad", "Unidad", "Costo_Unitario", "Costo_Total"] + (["Costo_ME", "Tipo_Cambio"] if usd_k else []) + ["Subfase", "Partida", "Proveedor", "Subcontratista", "Descontar_SC", "Responsable", "Conformidad", "Observacion", "Comentario_Validacion", "Codigo"]
                vm = D.con_subfase(vm, t_kx, proy_op)
                if vm.empty: st.info("Ningún movimiento con ese filtro.")
                else:
                    vm = vm.assign(Tipo_Movimiento=vm["Tipo_Movimiento"].replace({"Entrada": "Ingreso", "Ajuste": "Conteo"}), Fecha=[str(x)[:10] for x in vm["Fecha"]]).sort_values("Fecha", ascending=False, kind="stable")
                    v_m = vm.head(200)[[c_ for c_ in cols_m if c_ in vm.columns]]
                    mostrar_alm(v_m.assign(**{c_: [D.num(x) if str(x).strip() not in ("", "nan", "None") else float("nan") for x in v_m[c_]] for c_ in ("Cantidad", "Costo_Unitario", "Costo_Total", "Costo_ME", "Tipo_Cambio") if c_ in v_m}), NOMBRES_KX)
                    if len(vm) > 200: st.caption(f"Se ven los últimos 200 de {len(vm)}. La descarga los trae todos.")
                    st.download_button("⬇️ Descargar kardex (CSV)", data=vm[[c_ for c_ in cols_m if c_ in vm.columns]].rename(columns=NOMBRES_KX).to_csv(index=False).encode("utf-8-sig"), file_name=f"kardex_{proy_op.replace(' ', '_')}.csv", mime="text/csv", key="dl_kx")
                mios = {n: r for n, r in df_mov.to_dict(orient="index").items() if (es_pmo or str(r.get("Registrado_Por") or "").strip().lower() == usuario_reg) and D.norm(r.get("Estado_Validacion")) not in ("rechazado", "anulado") and str(r.get("Id_Registro") or "").strip()}
                if mios:
                    with st.expander("✏️ Anular un movimiento mal registrado"):
                        tipo_an = {"Entrada": "Ingreso", "Ajuste": "Conteo"}
                        def nombre_an(n): r = mios[n]; return f"{str(r.get('Fecha'))[:10]} · {tipo_an.get(str(r.get('Tipo_Movimiento')), r.get('Tipo_Movimiento'))} {r.get('Documento_Ref') or ''} · {r.get('Material')}, {D.cant(r.get('Cantidad'))} {r.get('Unidad')}"
                        a1, a2 = st.columns([2.2, 1.5])
                        n_an = a1.selectbox("Movimiento", sorted(mios, key=lambda n: (str(mios[n].get("Fecha"))[:10], n), reverse=True)[:200], index=None, placeholder="Busca por guía, vale o material", format_func=nombre_an, key=f"an_m_{proy_op}_{n_reg}")
                        por_an = a2.text_input("Motivo", placeholder="Ej. el vale decía 12 y se puso 120", key=f"an_p_{proy_op}_{n_reg}")
                        st.caption("Deja de contar en el stock y en el RO, y queda en su historial. Después regístralo de nuevo, bien escrito." + ("" if es_pmo else " Solo aparecen los que registraste tú."))
                        if st.button("Anular movimiento", key="btn_anular_kx"):
                            no_va = "Elige el movimiento." if n_an is None else ("Escribe el motivo." if not por_an.strip() else D.impide_anular(t_kx, proy_op, n_an))
                            if no_va: st.error(no_va)
                            else:
                                try: cambiar_registros(libro, "CS_Movimientos", [({**mios[n_an], "_Fila": n_an}, {"Estado_Validacion": "Anulado", "Comentario_Validacion": por_an.strip(), "Historial": D.sumar_historial(mios[n_an], "Anulado", usuario_reg, por_an.strip())})])
                                except ValueError as e: st.error(str(e))
                                else: terminar("✅ Movimiento anulado. Si corresponde, regístralo de nuevo.")

        with tabs_k[5]:
            st.markdown("Sube el Excel donde la obra viene llevando su log de materiales. La app reconoce las columnas por su título, **salta lo que ya está cargado** y muestra todo antes de guardar. Puedes volver a subirlo cada vez que el log avance.")
            arch_l, hojas_l, quedan_l, van_l = st.file_uploader("Log de almacén (.xlsx)", type=["xlsx"], key=f"lg_up_{proy_op}_{st.session_state.get('n_lg', 0)}"), {}, [], []
            if arch_l is not None:
                try: hojas_l, quedan_l = leer_log(arch_l.getvalue())
                except Exception as e: st.error(f"No se pudo leer el archivo: {e}")
                else:
                    if not hojas_l and not quedan_l: st.warning("No se encontró ninguna hoja con fecha, descripción, cantidad y precio.")
            t_l = D.TablasObra(t_kx) if arch_l is not None else None
            if hojas_l:
                sel_l = st.multiselect("Hojas con ingresos de almacén", list(hojas_l), default=[h for h in hojas_l if D.es_hoja_ingresos(h)], key=f"lg_h_{proy_op}_{arch_l.name}", help="Deja fuera servicios, alquileres y concreto premezclado: no son ingresos de almacén.")
                base_l = [f for h in sel_l for f in hojas_l[h]]
                cruce_l, nuevos_l = D.cruzar_log(t_l, proy_op, base_l)
                if nuevos_l:
                    st.markdown(f"##### Materiales que no están en la lista ({len(nuevos_l)})")
                    st.caption("Se agregarán con este nombre. Corrígelo si hace falta: si ya existe, escribe su nombre o su código; si dos filas son el mismo material, ponles el mismo nombre; y si no es de almacén, escribe «No va».")
                    df_nl = pd.DataFrame(nuevos_l)[["Clave", "En_Log", "Material", "Unidad", "Veces", "Total", "Parecido"]]
                    ed_l = st.data_editor(df_nl, key=f"lg_ed_{proy_op}_{arch_l.name}_{len(nuevos_l)}_{n_reg}", use_container_width=True, hide_index=True, disabled=["En_Log", "Veces", "Total", "Parecido"], column_config={"Clave": None, "En_Log": st.column_config.TextColumn("Como está en el log", width="medium"), "Material": st.column_config.TextColumn("Nombre en la app", width="medium", required=True), "Unidad": st.column_config.SelectboxColumn("Unidad", options=list(dict.fromkeys(UNIDADES + list(df_nl["Unidad"]))), required=True, width="small"), "Total": st.column_config.NumberColumn("Total (S/)", format="%.2f"), "Parecido": "Se parece a"})
                    cruce_l, _ = D.cruzar_log(t_l, proy_op, base_l, {r["Clave"]: (r["Material"], r["Unidad"]) for r in ed_l.to_dict(orient="records")})
                van_l = [f for f in cruce_l if f["Situacion"] == "Por cargar"]
                df_l = pd.DataFrame(cruce_l)
                if len(df_l):
                    st.markdown("##### Cuadre con el log (S/ sin IGV)")
                    cua_l = df_l.pivot_table(index="Hoja", columns="Situacion", values="Total", aggfunc="sum", fill_value=0.0, sort=False).reindex(columns=[x for x in ("Por cargar", "Ya cargado", "Por corregir", "Aparte") if x in set(df_l["Situacion"])])
                    cua_l.insert(0, "Total del log", cua_l.sum(axis=1)); cua_l.insert(0, "Filas", df_l.groupby("Hoja", sort=False).size())
                    if len(cua_l) > 1: cua_l.loc["Todo"] = cua_l.sum()
                    st.dataframe(cua_l.reset_index().style.format({c_: "{:,.0f}" if c_ == "Filas" else "{:,.2f}" for c_ in cua_l.columns}), use_container_width=True, hide_index=True)
                    nom_l = {"Documento": "Factura o guía", "Nombre": "Material en la app", "Material": "En el log", "Costo": "Costo unitario (S/)", "Total": "Total (S/)", "Nota": "Qué revisar"}
                    mal_l, duda_l = df_l[df_l["Situacion"] == "Por corregir"], df_l[(df_l["Situacion"] == "Por cargar") & (df_l["Nota"] != "")]
                    if len(mal_l):
                        st.error(f"{cuantos(len(mal_l), 'fila')} no se {'puede' if len(mal_l) == 1 else 'pueden'} cargar hasta corregir{'la' if len(mal_l) == 1 else 'las'} en el Excel. Lo demás sí.")
                        mostrar_alm(mal_l[["Hoja", "Fila", "Documento", "Material", "Nota"]], nom_l)
                    if len(duda_l):
                        with st.expander(f"Se cargan, pero conviene confirmarlas ({len(duda_l)})"): mostrar_alm(duda_l[["Hoja", "Fila", "Documento", "Material", "Cantidad", "Total", "Nota"]], nom_l)
                    with st.expander(f"Ver las {len(df_l)} filas"): mostrar_alm(df_l.assign(Fecha=[f"{x:%d/%m/%Y}" if x else "" for x in df_l["Fecha"]])[["Hoja", "Fila", "Situacion", "Fecha", "Documento", "Proveedor", "Codigo", "Nombre", "Cantidad", "Unidad", "Costo", "Total", "Material", "Nota"]], {**nom_l, "Situacion": "Situación", "Codigo": "Código"})
                    otro_l = df_l[(df_l["Situacion"] == "Ya cargado") & (df_l["Nota"] != "")]
                    if len(otro_l):
                        with st.expander(f"Ya están en la app, pero con otro costo ({len(otro_l)})"):
                            st.caption("No se cargan otra vez. Si el costo del log es el correcto, anula el ingreso en Movimientos y vuelve a subir el log.")
                            mostrar_alm(otro_l[["Hoja", "Fila", "Documento", "Material", "Cantidad", "Total", "Nota"]], nom_l)
                    usd_l = D.completar_dolares(cruce_l, usuario_reg)
                    if usd_l:
                        st.info(f"💵 {cuantos(len(usd_l), 'ingreso')} de los que ya están en la app {'se compró' if len(usd_l) == 1 else 'se compraron'} en dólares: US\\$ {sum(r['_q'] * c_['Costo_ME'] for r, c_ in usd_l):,.2f}. Agrega ese dato para ver las dos monedas. El costo en soles no cambia.")
                        if st.button(f"Agregar los dólares a {cuantos(len(usd_l), 'ingreso')}", key="btn_log_usd"):
                            try: cambiar_registros(libro, "CS_Movimientos", usd_l)
                            except ValueError as e: st.error(str(e))
                            else: terminar(f"✅ {cuantos(len(usd_l), 'ingreso')} con su precio en dólares y su tipo de cambio. Revísalos en «Compras en dólares».")
                if len(df_l) and not van_l and not len(mal_l): st.success("No hay ingresos por cargar: la app ya tiene todo lo del log.")
                if van_l and st.button(f"Cargar {cuantos(len(van_l), 'ingreso')} por S/ {sum(f['Total'] for f in van_l):,.2f}", type="primary", key="btn_log"):
                    t_f = D.TablasObra(lista_fresca(t_kx, "CS_Movimientos"))
                    corr_l = {r["Clave"]: (r["Material"], r["Unidad"]) for r in ed_l.to_dict(orient="records")} if nuevos_l else None
                    altas_l, regs_l, err_l = D.armar_ingresos_log(t_f, proy_op, D.cruzar_log(t_f, proy_op, base_l, corr_l)[0], usuario_reg, str(nombre_actual))
                    if err_l: st.error("  \n".join(err_l[:15]))
                    else:
                        with st.spinner("Guardando en Google Sheets…"):
                            if altas_l: agregar_registros(libro, "Insumos_Proyecto", altas_l)
                            regs_l = registros_almacen(t_f, regs_l, usuario_reg, es_pmo)
                            if regs_l: agregar_registros(libro, "CS_Movimientos", regs_l)
                        if not quedan_l: st.session_state.n_lg = st.session_state.get("n_lg", 0) + 1  # suelta el archivo: ya no hace falta
                        esp_l = sum(r["Estado_Validacion"] == "Pendiente" for r in regs_l)
                        terminar(f"✅ {cuantos(len(regs_l), 'ingreso')} del log por S/ {sum(r['Costo_Total'] for r in regs_l):,.2f} sin IGV." + (f" Se {'agregó' if len(altas_l) == 1 else 'agregaron'} a la lista {cuantos(len(altas_l), 'material', 'es')}." if altas_l else "") + (f" {cuantos(esp_l, 'ingreso')} con un costo fuera de lo usual {'espera' if esp_l == 1 else 'esperan'} a la PMO." if esp_l else ""))
            if quedan_l:
                st.markdown("##### Saldo de arranque")
                if van_l: st.info(f"El Excel trae lo que queda de {cuantos(len(quedan_l), 'material', 'es')}. Carga primero los ingresos y después aparece aquí el consumo.")
                else:
                    f_sal = st.date_input("Fecha en que se contó lo que queda", value=D.hoy(), max_value=D.hoy(), key=f"lg_f_{proy_op}")
                    regs_s, err_s, igual_s = D.armar_saldo(t_l, proy_op, f_sal, quedan_l, str(nombre_actual))
                    if err_s: st.error("  \n".join(err_s[:15]))
                    elif not regs_s: st.success(f"El stock de la app ya coincide con lo que queda ({cuantos(igual_s, 'material', 'es')}).")
                    else:
                        s_sal = D.stock_al(t_l, proy_op, f_sal); cp_s = dict(zip(s_sal["Codigo"], s_sal["Costo_Promedio"])); nom_s = D.nombres_subfase(t_l, proy_op)
                        df_s = pd.DataFrame([{"Subfase": f"{r['Subfase']} {nom_s.get(r['Subfase'], '')}".strip(), "Material": r["Material"], "Usado": r["Cantidad"], "Unidad": r["Unidad"], **({"Total": r["Cantidad"] * cp_s.get(r["Codigo"], 0.0)} if ve_costos else {})} for r in regs_s])
                        st.markdown(f"De {cuantos(len(regs_s), 'material', 'es')} ya se usó una parte. Al registrarlo, el stock queda en lo contado y ese consumo entra al RO el {f_sal:%d/%m/%Y}, en la subfase que dice el Excel.")
                        if ve_costos: mostrar_alm(df_s.groupby("Subfase", as_index=False).agg(Materiales=("Material", "size"), Total=("Total", "sum")), {"Total": "Pasa al RO (S/)"})
                        with st.expander("Ver material por material"): mostrar_alm(df_s, {"Total": "Costo (S/)"})
                        if st.button("Registrar el consumo", type="primary", key="btn_saldo"):
                            agregar_registros(libro, "CS_Movimientos", registros_almacen(t_l, regs_s, usuario_reg, es_pmo))
                            st.session_state.n_lg = st.session_state.get("n_lg", 0) + 1
                            terminar(f"✅ Consumo de {cuantos(len(regs_s), 'material', 'es')} registrado al {f_sal:%d/%m/%Y}. El stock quedó en lo contado: desde ahora lleva los ingresos y vales en la app.")

        if usd_k:
            with tabs_k[6]:
                tot_u, tot_s = sum(x["Dolares"] for x in usd_k), sum(x["Soles"] for x in usd_k)
                u1, u2, u3 = st.columns(3); u1.metric("Comprado en dólares", f"US$ {tot_u:,.2f}"); u2.metric("En soles", f"S/ {tot_s:,.2f}"); u3.metric("Tipo de cambio promedio", f"{tot_s / tot_u:.3f}" if tot_u else "-")
                st.markdown("Una fila por factura, sin IGV. El stock y el RO usan los soles. Si contabilidad registró la factura con otro tipo de cambio, corrígelo aquí y el costo se recalcula.")
                base_u = pd.DataFrame([{"Fecha": f"{x['Fecha']:%d/%m/%Y}" if x["Fecha"] else "", "Documento": x["Documento"], "Proveedor": x["Proveedor"], "Materiales": x["Materiales"], "Dolares": f"{x['Dolares']:,.2f}", "Tipo_Cambio": x["Tipo_Cambio"], "Soles": f"{x['Soles']:,.2f}"} for x in usd_k])
                ed_u = rejilla(base_u, {"Tipo_Cambio": ("Tipo de cambio", "El de venta que publica la SUNAT para la fecha de la factura.", False)}, key=f"kx_tc_{proy_op}_{n_reg}", use_container_width=True, hide_index=True, disabled=[c_ for c_ in base_u.columns if c_ != "Tipo_Cambio" or not puede_tc], column_config={"Documento": "Factura o guía", "Dolares": "Total (US$)", "Soles": "Total (S/)"})
                nuevo_u = {i: D.num(v) for i, v in enumerate(ed_u["Tipo_Cambio"]) if abs(D.num(v) - usd_k[i]["Tipo_Cambio"]) > 5e-5}
                camb_u, err_u = D.cambiar_tc(usd_k, nuevo_u, usuario_reg)
                if camb_u:
                    dif_u = sum(c_["Costo_Total"] - r["_q"] * D.num(r.get("Costo_Unitario")) for r, c_ in camb_u)
                    st.info(f"Con {'este tipo' if len(nuevo_u) == 1 else 'estos tipos'} de cambio, lo comprado en dólares pasa de S/ {tot_s:,.2f} a **S/ {tot_s + dif_u:,.2f}** ({dif_u:+,.2f}).")
                if puede_tc and st.button("Guardar tipos de cambio", type="primary", key="btn_tc"):
                    if err_u: st.error("  \n".join(err_u))
                    elif not camb_u: st.info("No cambiaste ningún tipo de cambio.")
                    else:
                        try: cambiar_registros(libro, "CS_Movimientos", camb_u)
                        except ValueError as e: st.error(str(e))
                        else: terminar(f"✅ Tipo de cambio corregido en {cuantos(len(nuevo_u), 'factura')}. El stock y el RO ya usan el nuevo costo.")

        if sol_k:
            with tabs_k[6]:
                st.markdown("##### Facturas en dólares que se registraron en soles")
                st.markdown("Elige las facturas y escribe el tipo de cambio con el que se pasaron a soles. Se guarda su precio en dólares; lo que costaron en soles no cambia.")
                w1, w2 = st.columns([3, 1])
                sel_w = w1.multiselect("Facturas", list(range(len(sol_k))), format_func=lambda i: f"{sol_k[i]['Documento']} · {sol_k[i]['Proveedor']} · S/ {sol_k[i]['Soles']:,.2f}", key=f"kx_sol_{proy_op}_{n_reg}", placeholder="Elige una o varias")
                tc_w = w2.number_input("Tipo de cambio", min_value=0.0, value=None, step=0.001, format="%.3f", key=f"kx_soltc_{proy_op}_{n_reg}", placeholder="3.475")
                van_w = [sol_k[i] for i in sel_w]; camb_w, err_w = D.pasar_a_dolares(van_w, tc_w, usuario_reg)
                if van_w and camb_w:
                    dol_w = {id(r): r["_q"] * c_["Costo_ME"] for r, c_ in camb_w}
                    mostrar_alm(pd.DataFrame([{"Documento": x["Documento"], "Proveedor": x["Proveedor"], "Materiales": x["Materiales"], "Soles": x["Soles"], "Dolares": sum(dol_w[id(r)] for r in x["Regs"])} for x in van_w]), {"Documento": "Factura o guía", "Soles": "Total (S/)", "Dolares": "Total (US$)"})
                    st.info(f"Son **US$ {sum(dol_w.values()):,.2f}** a {tc_w:g}: S/ {sum(x['Soles'] for x in van_w):,.2f}, igual que ahora.")
                if st.button("Guardar su precio en dólares", type="primary", key="btn_sol", disabled=not van_w):
                    if err_w: st.error(err_w)
                    else:
                        try: cambiar_registros(libro, "CS_Movimientos", camb_w)
                        except ValueError as e: st.error(str(e))
                        else: terminar(f"✅ {cuantos(len(van_w), 'factura')} con su precio en dólares. El stock y el RO siguen con los mismos soles.")

        if sin_costo:
            with tabs_k[6 + hay_usd]:
                ref_p, P_ = D.precios_ref(t_kx), proy_op.strip().upper()
                st.markdown(f"**{cuantos(len(sin_costo), 'material', 'es')}** ingresaron sin costo antes de que fuera obligatorio. Mientras no pongas su precio, sus salidas pasan al RO con el precio meta.")
                meta_u = {str(c_).strip().upper(): D.num(u) for c_, u in zip(df_ins["Codigo"], df_ins["Meta_Unidad"])} if not df_ins.empty else {}
                base_v = pd.DataFrame([{"Codigo": c_, "Material": cat.get(c_, {}).get("Material", ""), "Unidad": cat.get(c_, {}).get("Unidad", ""), **({"Precio_Meta": meta_u.get(c_)} if ve_montos else {}), "Precio_Vigente": ref_p[(P_, c_)][0] if ref_p.get((P_, c_), (0, ""))[1] == "Precio vigente" else None} for c_ in sin_costo])
                base_v["Precio_Vigente"] = base_v["Precio_Vigente"].astype(float)
                ed_v = rejilla(base_v, {"Precio_Vigente": ("Precio de compra sin IGV (S/)", "", True)}, key=f"kx_pr_{proy_op}_{n_reg}", use_container_width=True, hide_index=True, disabled=["Codigo", "Material", "Unidad", "Precio_Meta"], column_config={"Precio_Meta": "Precio meta (S/)", "Codigo": "Código"})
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
            mostrar_faltantes(t_ro, proy_op, tb_ro, f_ro, "RO")
            num_ro = lambda df, pct=(): df.style.format({c_: (lambda v, q=c_: "" if pd.isna(v) else (f"{v:,.2f}" if q == "CPI" else (f"{v:.1f}" if q in pct else f"{v:,.0f}"))) for c_ in df.columns if pd.api.types.is_numeric_dtype(df[c_])})
            reg_ = k.get("por_registrar") or 0.0
            if ro["origen"]["Por_Validar"].abs().sum() > 1: st.warning(f"⏳ Hay S/ {ro['origen']['Por_Validar'].sum():,.0f} registrados que todavía no se validan y no están en el resultado.")
            bajo_ = tb_ro.get("costo_bajo", {}).get(k["nombre"], [])
            if reg_ > 1: st.info(f"🧾 Hay S/ {reg_:,.0f} de trabajo ejecutado sin ningún costo registrado. Se cuentan a precio meta para no mostrar un ahorro que no existe: cuando registres su costo, el margen se corrige solo.")
            if bajo_: st.warning(f"🔎 Parte de este margen puede no ser ahorro: en {cuantos(len(bajo_), 'recurso')} el costo registrado no llega ni a la mitad de lo ejecutado (S/ {sum(x[2] for x in bajo_):,.0f} de S/ {sum(x[3] for x in bajo_):,.0f}). Están en la lista de arriba, en «Costo de todo lo ejecutado».")
            p_ro, tm_ro = D.parametros(t_ro, proy_op), tb_ro.get("termino", {}).get(k["nombre"])
            if tm_ro:
                st.markdown("#### 🎯 Margen al término"); mostrar_termino(tm_ro, k, D.num(p_ro["TENDENCIA_DESDE_PCT"]), "ot_contratos" in accesos_rol(rol_norm))
                rg_ = D.riesgos(t_ro, proy_op)
                with st.expander("⚠️ Imprevistos y riesgos" + (f": {cuantos(len(rg_), 'anotado')}" if rg_ else "")):
                    df_rg = pd.DataFrame(rg_, columns=["N", "Riesgo", "Prob_Pct", "Impacto", "Estado"]).drop(columns="N").astype({"Riesgo": "string", "Estado": "string"})
                    if not es_pmo:
                        st.caption(f"Imprevistos: {D.num(p_ro['IMPREVISTOS_PCT']):g} % de lo que no tiene precio real. Los define la PMO.")
                        if rg_: mostrar_alm(df_rg, {"Riesgo": "Riesgo", "Prob_Pct": "Probabilidad (%)", "Impacto": "Costaría (S/)", "Estado": "Estado"})
                    else:
                        i1_, i2_ = st.columns(2)
                        pc_im = i1_.number_input("Imprevistos (%)", min_value=0.0, max_value=30.0, step=0.5, value=float(D.num(p_ro["IMPREVISTOS_PCT"])), key=f"ro_imp_{proy_op}_{n_reg}", help="Se aplica solo a lo que falta gastar sin contrato ni precio de compra. Baja solo a medida que se contrata.")
                        pc_te = i2_.number_input("Usar la tendencia desde este avance (%)", min_value=5.0, max_value=100.0, step=5.0, value=float(D.num(p_ro["TENDENCIA_DESDE_PCT"])), key=f"ro_ten_{proy_op}_{n_reg}", help="Avance que debe tener una fase para proyectarla con su propio rendimiento. Antes, el rendimiento cambia mucho de un mes a otro.")
                        st.caption(f"Cada 1 % son S/ {tm_ro['imprevistos']['Base'] / 100:,.0f}. Además, anota los riesgos que ya conoces: suma su costo por su probabilidad mientras estén abiertos. Si uno ocurre, márcalo «Ocurrió»: desde ahí cuenta su costo real.")
                        ed_rg = rejilla(df_rg, {"Prob_Pct": ("Probabilidad (%)", "De 1 a 100.", False), "Impacto": ("Costaría (S/)", "Sin IGV, si llega a ocurrir.", True)}, key=f"ro_rg_{proy_op}_{n_reg}", num_rows="dynamic", placeholder="", hide_index=True, use_container_width=True, column_config={"Riesgo": st.column_config.TextColumn("Riesgo", width="large"), "Estado": st.column_config.SelectboxColumn("Estado", options=D.ESTADOS_RIESGO, default=D.ESTADOS_RIESGO[0])})
                        if st.button("Guardar imprevistos y riesgos", type="primary", key="btn_ro_imp"):
                            val_rg, err_rg = D.riesgos_a_parametros(rg_, [{c_: ("" if pd.isna(v_) else v_) for c_, v_ in r.items()} for r in ed_rg.to_dict(orient="records")])
                            if err_rg:
                                for e_ in err_rg: st.warning(e_)
                            else:
                                guardar_parametros(libro, proy_op, {**val_rg, "IMPREVISTOS_PCT": pc_im, "TENDENCIA_DESDE_PCT": pc_te}, usuario_reg)
                                terminar("✅ Imprevistos y riesgos guardados. El margen al término ya los usa.")
            mostrar_vista(libro, proy_op, f_ro, "costos", 1900)
            if not ro["mensual"].empty:
                st.markdown("#### Margen mes a mes")
                df_m, corta_m = ro["mensual"], set(zip(ro["mensual"]["Mes"], ro["mensual"]["Tipo"]))
                partido = [(m_, "Real") in corta_m and (m_, "Proyectado") in corta_m for m_ in df_m["Mes"]]
                df_m = df_m.assign(Mes=[mes_corto(m_) + ((f" (al {f_ro.day})" if tp_ == "Real" else " (por hacer)") if pa_ else "") for m_, tp_, pa_ in zip(df_m["Mes"], df_m["Tipo"], partido)])
                NOMBRES_RO = {"Tipo": "Estado", "Ganado": "Ejecutado a precio meta", "Costo": "Costo", "Por_Registrar": "Costo por registrar", "Margen": "Margen del mes", "Margen_Pct": "Margen (%)", "Margen_Acum": "Margen acumulado", "Venta": "Venta del mes", "Utilidad": "Margen sobre la venta", "Utilidad_Pct": "Sobre la venta (%)", "Utilidad_Acum": "Sobre la venta, acumulado"}
                rojo = lambda v: "color:#b8322a;font-weight:600" if isinstance(v, (int, float)) and v < -0.5 else ""
                df_v = df_m.drop(columns=["Por_Registrar"] if reg_ <= 1 else []).rename(columns=NOMBRES_RO)
                st.dataframe(num_ro(df_v, ("Margen (%)", "Sobre la venta (%)")).map(rojo, subset=[c_ for c_ in ("Margen del mes", "Margen (%)", "Margen acumulado", "Margen sobre la venta", "Sobre la venta (%)", "Sobre la venta, acumulado") if c_ in df_v]), use_container_width=True, hide_index=True, column_config={"Mes": st.column_config.TextColumn("Mes", pinned=True)}, height=min(600, 38 + 35 * len(df_v)))
                st.caption("El margen del mes es lo ejecutado a precio meta menos lo que costó: positivo es ahorro. Los meses proyectados usan el precio real de lo que ya tiene contrato o compra, la meta para el resto y los imprevistos.")
            st.markdown("#### De dónde viene el costo"); st.dataframe(num_ro(ro["origen"].rename(columns={"Mes_Actual": "Este mes (S/)", "Acumulado": "Acumulado (S/)", "Por_Validar": "Por validar (S/)"})), use_container_width=True, hide_index=True)
            df_vm = D.stock_mensual(t_ro, proy_op, f_ro)
            if not df_vm.empty:
                ult_m = df_vm.iloc[-1]
                st.info(f"📦 **Gasto previsto en almacén al {f_ro:%d/%m/%Y}: S/ {ult_m['Previsto']:,.0f}.** Es material ya comprado y sin usar: entra al costo real cuando sale a obra. " + (f"Además hay S/ {q_sc:,.0f} entregados a SC que falta descontar en su valorización." if (q_sc := D.descuento_pendiente(t_ro, proy_op, f_ro)) > 1 else ""))
                if usd_ro := [x for x in D.compras_dolares(t_ro, proy_op) if x["Fecha"] and x["Fecha"] <= f_ro]:
                    u_, s_u = sum(x["Dolares"] for x in usd_ro), sum(x["Soles"] for x in usd_ro)
                    st.caption(f"💵 De lo comprado hasta esa fecha, US\\$ {u_:,.2f} fueron en dólares: S/ {s_u:,.2f}, a un tipo de cambio promedio de {s_u / u_:.3f}.")
                with st.expander("Ver el almacén mes a mes"): mostrar_alm(df_vm.assign(Mes=[mes_corto(x) for x in df_vm["Mes"]], Cierre=[f"{x:%d/%m/%Y}" for x in df_vm["Cierre"]]), {**NOMBRES_ALM, "A_Descontar": NOMBRES_ALM["A_Descontar_S"]})
            st.markdown("#### Por recurso"); st.dataframe(num_ro(ro["resumen"].rename(columns={c_: c_.replace("_", " ") for c_ in ro["resumen"].columns})), use_container_width=True, hide_index=True, height=38 + 35 * len(ro["resumen"]))
            notas = ["Variación positiva es ahorro. Las valorizaciones de SC aprobadas en la app entran con su fecha de corte y su valor antes de adelanto y fondo de garantía; las del formato SC no traen fecha y se muestran en el acumulado anterior."]
            if not k.get("venta"): notas.append("Falta la venta de la obra: por eso solo se mide el margen respecto a la meta. La PMO la pone en Flujo de caja, «Venta y plazos».")
            elif k.get("venta_de") != "Presupuesto de venta": notas.append("La venta es un total repartido igual que la meta: sirve para el margen de la obra, no para comparar el margen entre fases.")
            if ro["traslado"] > 1: notas.append(f"S/ {ro['traslado']:,.0f} de la meta de subcontratos se muestran como mano de obra propia, por la parte que el avance aprobado marca in house.")
            st.caption(" ".join(notas))
            st.download_button("⬇️ Descargar RO (CSV)", data=(ro["mensual"].to_csv(index=False) + "\n" + ro["resumen"].to_csv(index=False) + "\n" + ro["fases"].to_csv(index=False) + "\n" + ro["origen"].to_csv(index=False)).encode("utf-8-sig"), file_name=f"RO_{proy_op.replace(' ', '_')}_{f_ro}.csv", mime="text/csv", key="dl_ro")
            for a in [x for x in tb_ro["avisos"] if x.startswith(k["nombre"] + ":")]: st.caption("⚠️ " + a)
    # ---------------- OFICINA TECNICA: CONTRATOS DE SC ----------------
    elif pagina == "ot_contratos":
        st.markdown("### 📑 Contratos de SC")
        proy_op = resolver_proyecto()
        t_ot = leer_tablas(libro, tuple(D.HOJAS_TABLERO)); cts, (av_sc, _) = D.contratos_sc(t_ot, proy_op), D.resumen_sc(t_ot, proy_op)
        if cts:
            mostrar_alm(pd.DataFrame([{"SC": x["SC"], "Contrato": x["Contrato"], "Alcance": x["Alcance"], "N_Part": len(x["Partidas"]), "Vigente": x["Vigente"], "Avance_Pct": x["Avance_Pct"], "Origen": "App" if x["En_App"] else "Formato SC"} for x in cts.values()]), {**NOMBRES_VAL, "N_Part": "Partidas", "Avance_Pct": "Valorizado (%)"})
        k_c = st.selectbox("Contrato", [""] + list(cts), format_func=lambda k: nombre_contrato(cts[k]) + ("" if cts[k]["En_App"] else " (del formato SC)") if k else "➕ Nuevo contrato", key=f"ct_sel_{proy_op}_{n_reg}")
        c0 = cts.get(k_c) or {"Contrato": D.siguiente_contrato(t_ot, proy_op), "SC": "", "Alcance": "", "Paquete": "", "Fecha_Contrato": None, "Monto": 0.0, "Suma_Partidas": 0.0, "Adelanto_Pct": 0.0, "Fondo_Pct": 5.0, "Previo": 0.0, "Previo_Partidas": 0.0, "Estado": "Vigente", "Partidas": {}, "En_App": False}
        kk = f"{proy_op}_{k_c}_{n_reg}"
        if k_c and not c0["En_App"]: st.info("Este contrato viene del formato SC. Complétalo y guárdalo aquí para valorizarlo desde la app; lo que ya tenía valorizado se conserva.")
        dat_x = st.session_state.pop(f"ct_dat_{kk}", {})  # lo que decía el Excel del SC, para no escribirlo otra vez
        if dat_x.get("SC"): st.session_state[f"ct_scx_{kk}"] = st.session_state[f"ct_sc_{kk}"] = dat_x["SC"]
        for c, w in (("Adelanto_Pct", "ade"), ("Fondo_Pct", "fon")):
            if dat_x.get(c): st.session_state[f"ct_{w}_{kk}"] = min(100.0, float(dat_x[c]))
            st.session_state.setdefault(f"ct_{w}_{kk}", float(c0[c]))
        scs, paq = D.subcontratistas(t_ot, proy_op, [x for x in (c0["SC"], st.session_state.get(f"ct_scx_{kk}")) if x]), {str(r["Paquete"]): f"{r['Paquete']} · {r['Nombre']}" for r in D.del_proyecto(t_ot["Paquetes_SC"], proy_op).to_dict(orient="records")}
        f1, f2, f3 = st.columns([1, 2, 2])
        cod_c = f1.text_input("Código", value=c0["Contrato"], disabled=bool(k_c), key=f"ct_cod_{kk}")
        sc_c = f2.selectbox("Subcontratista", scs, index=scs.index(c0["SC"]) if c0["SC"] in scs else None, placeholder="Elige o escribe uno nuevo", accept_new_options=True, key=f"ct_sc_{kk}")
        if (par_c := D.sc_parecido(sc_c, D.subcontratistas(t_ot, proy_op))): st.warning(f"⚠️ «{sc_c}» se parece a **{par_c}**, que ya está registrado. Si es el mismo, elígelo de la lista: con otro nombre no se junta con su avance.")
        alc_c = f3.text_input("Alcance", value=c0["Alcance"], key=f"ct_alc_{kk}", placeholder="Ej. tarrajeo de muros interiores")
        g1, g2, g3, g4 = st.columns(4)
        paq_c = g1.selectbox("Paquete (opcional)", list(paq), index=list(paq).index(c0["Paquete"]) if c0["Paquete"] in paq else None, format_func=paq.get, placeholder="Elige", key=f"ct_paq_{kk}")
        fec_c = g2.date_input("Fecha del contrato (opcional)", value=c0["Fecha_Contrato"], key=f"ct_fec_{kk}")
        ade_c, fon_c = g3.number_input("Adelanto (%)", min_value=0.0, max_value=100.0, key=f"ct_ade_{kk}"), g4.number_input("Fondo de garantía (%)", min_value=0.0, max_value=100.0, key=f"ct_fon_{kk}")
        h1, h2, h3, h4 = st.columns(4)
        mon_c = h1.number_input("Monto sin IGV (S/)", min_value=0.0, value=float(c0["Monto"] if abs(c0["Monto"] - c0["Suma_Partidas"]) > 0.01 else 0.0), key=f"ct_mon_{kk}", help="Déjalo en 0 para usar la suma de las partidas.")
        pre_c = h2.number_input("Valorizado antes de usar la app (S/)", min_value=0.0, value=float(c0["Previo"] if abs(c0["Previo"] - c0["Previo_Partidas"]) > 0.01 else 0.0), key=f"ct_pre_{kk}", help="Déjalo en 0 para calcularlo con la columna «Ya valorizado antes».")
        BASE_FONDO = {"Con IGV": "Total a facturar, con IGV", "Sin IGV": "Valorizado, sin IGV"}
        bas_c = h4.selectbox("El fondo se retiene sobre", list(BASE_FONDO), index=int(bool(c0.get("Fondo_Sin_IGV"))), format_func=BASE_FONDO.get, key=f"ct_bas_{kk}", help="La regla es con IGV y ya descontado el adelanto. Elige sin IGV solo si el contrato firmado lo pide así.")
        st.caption("Si el contrato ya tenía valorizaciones antes de llevarlo en la app, pon en la tabla el metrado que ya se valorizó de cada partida. Suma en lo valorizado y en el RO, y no se vuelve a valorizar.")

        st.markdown("#### Partidas y precio del contrato")
        part_c = {r["Item"]: r for r in D.avance_partidas(t_ot, proy_op).to_dict(orient="records")}
        et_c, key_c, subs_c = {i: f"{i} · {r['Nombre']} ({r['Unidad']})" for i, r in part_c.items()}, f"ct_{kk}", D.subfases(t_ot, proy_op)
        if not part_c: st.warning(f"{proy_op} todavía no tiene su presupuesto en la app. Puedes guardar el contrato con las partidas del SC; cuando la PMO cargue el presupuesto, elige a qué partida corresponde cada una para que su costo entre al RO en su fase.")
        ya_c = [{"Cod": i.removeprefix(D.PROPIA), "Desc": p["Partida"], "Unidad": p["Unidad"], "Metrado": p["Metrado"], "PU": p["PU"], "Previo": p["Previo"] or None, "Item": p["Ppto"] or None} if p["Propia"] else {"Item": i, "Metrado": p["Metrado"], "PU": p["PU"], "Previo": p["Previo"] or None} for i, p in sorted(c0["Partidas"].items(), key=lambda x: (x[1]["Propia"], D.orden_item(x[0])))]
        en_tabla = st.session_state.get("rejillas", {}).get(key_c, {}).get("ult", ya_c)

        def con_clave(filas):
            """Cada fila con lo que la identifica: la partida del presupuesto, o el ítem y la descripción si es propia del SC."""
            x = {}
            for n, r in enumerate(filas):
                c = ("SC", D.norm(r.get("Cod")), D.norm(r.get("Desc"))) if r.get("Desc") else (r.get("Item") or f"_{n}",)
                while c in x: c = (*c, "otra")
                x[c] = dict(r)
            return x
        def poner_filas(nuevas, manda=("PU",), quitar=False):
            """Suma partidas a la tabla sin borrar lo escrito: si ya estaba, completa lo que falta y cambia solo las columnas de «manda»."""
            s = st.session_state["rejillas"][key_c]; x, y = con_clave(s["ult"]), con_clave(nuevas)
            if quitar: x = {c: r for c, r in x.items() if c in y}
            for c, r in y.items(): a = x.setdefault(c, {}); a.update({k: v for k, v in r.items() if v is not None and (k in manda or a.get(k) in (None, ""))})
            s.update(base=list(x.values()), ult=list(x.values()), n=s["n"] + 1); st.rerun()

        with st.expander("📥 Traer las partidas del Excel del SC", expanded=not en_tabla):
            st.caption("Su cotización, su contrato o la licitación LC-001 que devolvió lleno. La app busca sola la descripción, la unidad, el metrado y el precio, aunque los títulos vengan en dos filas.")
            arch_c = st.file_uploader("Archivo", type=["xlsx", "xlsm", "xls"], key=f"ct_up_{kk}", label_visibility="collapsed")
            leido, kx = None, f"{kk}_{arch_c.file_id}" if arch_c else ""
            if arch_c:
                cont_x, det_c = arch_c.getvalue(), D.del_proyecto(leer_tablas(libro, ("Partidas_Detalle",))["Partidas_Detalle"], proy_op).to_dict(orient="records")
                hojas_x, mapa_x, a_mano = st.session_state.get(f"ct_hj_{kx}"), None, st.session_state.get(f"ct_mano_{kx}", False)
                try: leido = None if a_mano else leer_contrato_sc(cont_x, part_c, det_c, hojas_x or None)
                except D.SinTitulos as e: st.warning(str(e)); a_mano = True
                except ValueError as e: st.error(str(e))
                if a_mano:
                    try: vis_x = D.vista_excel(cont_x)
                    except Exception: vis_x = {}
                    if vis_x:
                        hoja_x = st.selectbox("Hoja", list(vis_x), key=f"ct_mh_{kx}"); f_x = vis_x[hoja_x]; n_x = max((j + 1 for r in f_x for j, c in enumerate(r) if c), default=1); letra = lambda j: chr(65 + j)
                        st.dataframe(pd.DataFrame([r[:n_x] for r in f_x], columns=[letra(j) for j in range(n_x)], index=range(1, len(f_x) + 1)), use_container_width=True, height=240)
                        m_ini, *m_col = st.columns(6)
                        ini_x = m_ini.number_input("Primera partida, fila", min_value=1, max_value=max(1, len(f_x)), value=1, key=f"ct_mi_{kx}_{hoja_x}")
                        mapa_x = {"Fila": int(ini_x) - 1, **{k: col.selectbox(n, list(range(n_x)), index=None, format_func=letra, placeholder="Columna", key=f"ct_m{k}_{kx}_{hoja_x}") for col, (k, n) in zip(m_col, (("Cod", "Ítem"), ("Desc", "Descripción"), ("Unidad", "Unidad"), ("Metrado", "Metrado"), ("PU", "Precio unitario")))}}
                        if mapa_x["Desc"] is None or mapa_x["PU"] is None: st.caption("Elige por lo menos la descripción y el precio unitario.")
                        else:
                            try: leido = leer_contrato_sc(cont_x, part_c, det_c, [hoja_x], mapa_x)
                            except ValueError as e: st.error(str(e))
            if leido:
                con_h = {h["Hoja"]: h for h in leido["Hojas"] if h["N"]}
                if not a_mano and len(con_h) > 1:
                    st.session_state.setdefault(f"ct_hj_{kx}", leido["Usadas"])
                    st.multiselect("Hojas que entran", list(con_h), format_func=lambda h: f"{h} ({cuantos(con_h[h]['N'], 'partida')}, S/ {con_h[h]['Monto']:,.0f})", key=f"ct_hj_{kx}", placeholder="Elige al menos una")
                o1, o2, o3 = st.columns([1.2, 1.2, 1.6], vertical_alignment="center")
                st.session_state.setdefault(f"ct_igv_{kx}", leido["Con_IGV"])
                con_igv = o1.checkbox("Los precios incluyen IGV", key=f"ct_igv_{kx}")
                cambio = o2.number_input("Está en dólares: tipo de cambio (S/)", min_value=0.0, value=None, placeholder="Escríbelo", key=f"ct_tc_{kx}") if leido["Dolares"] else 1.0
                igv_c = D.num(D.parametros(t_ot, proy_op)["IGV_PCT"]); fx = (cambio or 0.0) / (1 + igv_c / 100 if con_igv else 1)
                leidas = [{**f, "PU": round(f["PU"] * fx, 4)} for f in leido["Filas"]]
                n_pro, n_pu, n_inc = sum(bool(f.get("Desc")) for f in leidas), sum(f["Metrado"] == 0 for f in leidas), sum(f["PU"] == 0 for f in leido["Filas"])
                if leidas and cambio:
                    st.success(f"**{cuantos(len(leidas), 'partida')} por S/ {sum(f['Metrado'] * f['PU'] for f in leidas):,.2f} sin IGV**: " + " y ".join(x for x in (f"{len(leidas) - n_pro} del presupuesto" if len(leidas) > n_pro else "", f"{n_pro} {'propia' if n_pro == 1 else 'propias'} del SC" if n_pro else "") if x) + ".")
                    notas = [f"{cuantos(n_pu, 'partida')} sin metrado: {'queda' if n_pu == 1 else 'quedan'} a precio unitario." if n_pu else "", f"{cuantos(n_inc, 'partida')} sin precio propio: {'va incluida' if n_inc == 1 else 'van incluidas'} en las demás." if n_inc else "", f"Los gastos generales y la utilidad ({leido['GG']:g} %) se repartieron en cada precio." if leido["GG"] else "", f"{cuantos(leido['Sin_Precio'], 'partida')} sin metrado ni precio no {'entra' if leido['Sin_Precio'] == 1 else 'entran'}." if leido["Sin_Precio"] else "", f"Cotizadas solo en parte: {', '.join(leido['En_Parte'][:6])}." if leido["En_Parte"] else ""]
                    if any(notas): st.caption(" ".join(x for x in notas if x))
                quitar_c = st.checkbox("Quitar de la tabla las partidas que no están en este Excel", key=f"ct_quit_{kx}") if en_tabla else False
                if st.button("Generar las partidas del contrato", type="primary", key=f"ct_upb_{kk}", disabled=not leidas or not cambio):
                    if not k_c: st.session_state[f"ct_dat_{kk}"] = leido["Datos"]
                    if n_pro: st.session_state[f"ct_owx_{kk}"] = True
                    st.session_state.aviso_carga = f"✅ {cuantos(len(leidas), 'partida')} en la tabla. Todavía no {'está guardada' if len(leidas) == 1 else 'están guardadas'}: revisa a qué partida del presupuesto {'corresponde' if len(leidas) == 1 else 'corresponde cada una'} y pulsa «Guardar contrato»."
                    poner_filas(leidas, ("PU", "Metrado", "Unidad"), quitar_c)
            if arch_c: st.checkbox("Señalar yo las columnas", key=f"ct_mano_{kx}", help="Úsalo si la app leyó mal el archivo.")

        a1, a2, a3 = st.columns([1.3, 1, 1], vertical_alignment="center")
        hay_p = any(r.get("Desc") for r in en_tabla)
        if st.session_state.pop(f"ct_owx_{kk}", False) or hay_p: st.session_state[f"ct_own_{kk}"] = True
        propias = a1.toggle("El SC tiene sus propias partidas", key=f"ct_own_{kk}", disabled=hay_p, help="Actívalo para escribir las partidas como están en el contrato del SC y decir a cuál del presupuesto corresponde cada una.")
        hueco = st.container()  # la tabla va debajo de los botones, pero ellos necesitan que ya exista
        nums_c = {"Metrado": ("Metrado", "El contratado." + (" Pon 0 si va a precio unitario, sin metrado fijo." if propias else ""), True, 85), "PU": ("P.U. (S/)", "El del contrato, sin IGV; no el de la meta." + (" Pon 0 si está incluida en otra." if propias else ""), True, 90), "Previo": ("Ya valorizado antes", "Metrado valorizado antes de usar la app. Déjalo vacío si el contrato es nuevo.", True, 140)}
        with hueco:
            if propias:
                filas_c = rejilla_lista(key_c, ya_c, {"Item": et_c}, nums_c, {"Cod": ("Ítem", 55), "Desc": ("Partida del SC", 235), "Unidad": ("Und", 60), "Item": ("Partida del presupuesto", 235)}, ["Cod", "Desc", "Unidad", "Metrado", "PU", "Item", "Previo"])
                st.caption("«Partida del presupuesto» dice a cuál corresponde cada una: con eso su costo entra al RO en su fase. Si la partida es la misma del presupuesto, deja vacía la del SC.")
                if k_c:
                    sa, cod_ = D.suma_avance(t_ot, proy_op), lambda x: ", ".join(i.removeprefix(D.PROPIA) for i in sorted(x, key=D.orden_item)) or "ninguna"
                    de_ = lambda como: [i for i, p in c0["Partidas"].items() if p["PU"] > 0 and sa.get((k_c, i), ("",))[0] == como]
                    st.caption(f"**Cómo suma al avance de la obra lo que se valorice** (ítems del contrato guardado). Por su metrado, porque se mide igual que en el presupuesto: {cod_(de_('metrado'))}. Por el monto valorizado, porque la unidad es otra: {cod_(de_('monto'))}. No suman, son solo costo: {cod_(de_(''))}.")
            else: filas_c = rejilla_lista(key_c, ya_c, {"Item": et_c}, nums_c, {"Item": ("Partida del presupuesto", 430)}, ["Item", "Metrado", "PU", "Previo"])
        with a2.popover("➕ Agregar una subfase completa", use_container_width=True, disabled=not subs_c):
            sub_c = st.multiselect("Subfases", list(subs_c), format_func=lambda s: f"{s} · {subs_c[s]['Nombre']}", key=f"ct_sub_{kk}", placeholder="Elige una o varias")
            if st.button("Agregar sus partidas", key=f"ct_subb_{kk}", disabled=not sub_c): poner_filas([{"Item": i, "Metrado": r["Metrado"]} for i, r in part_c.items() if str(r["Subfase"]).strip() in sub_c])
        suyas = [] if av_sc.empty or not sc_c else [i for i in dict.fromkeys(av_sc.loc[[D.norm(s) == D.norm(sc_c) for s in av_sc["SC"]], "Item"]) if i not in {r.get("Item") for r in filas_c}]
        if a3.button(f"📈 Agregar las que ya ejecutó ({len(suyas)})", key=f"ct_av_{kk}", disabled=not suyas, use_container_width=True): poner_filas([{"Item": i, "Metrado": part_c[i]["Metrado"]} for i in suyas])
        cab_c = {"Contrato": cod_c.strip().upper(), "SC": sc_c, "Monto": mon_c}
        st.markdown(f"**Suma de las partidas: S/ {sum(D.num(f.get('Metrado')) * D.num(f.get('PU')) for f in filas_c):,.2f}** sin IGV")
        if st.button("Guardar contrato", type="primary", key="btn_ct"):
            t_f = leer_tablas(libro, tuple(D.HOJAS_TABLERO), frescas=("SC_Contratos", "SC_Precios", "SC_Valorizaciones")); limpias, err_c, avi_c = D.revisar_contrato(t_f, proy_op, cab_c, filas_c, cts[k_c]["Contrato"] if k_c else None)
            if err_c:
                for e in err_c[:6]: st.error(e)
            else:
                otros_de = lambda h: [r for r in D.del_proyecto(t_f[h], proy_op).to_dict(orient="records") if D.norm(r.get("Contrato")) != D.norm(cab_c["Contrato"])]
                guardar_tabla_obra(libro, "SC_Precios", proy_op, otros_de("SC_Precios") + [{"Contrato": cab_c["Contrato"], **p} for p in limpias], usuario_reg)
                guardar_tabla_obra(libro, "SC_Contratos", proy_op, otros_de("SC_Contratos") + [{"Contrato": cab_c["Contrato"], "Subcontratista": str(sc_c).strip(), "Alcance": alc_c.strip(), "Paquete": paq_c or "", "Fecha_Contrato": str(fec_c or ""), "Monto": mon_c or "", "Adelanto_Pct": ade_c, "Fondo_Pct": fon_c, "Fondo_Base": bas_c, "Valorizado_Previo": pre_c, "Estado": "Vigente"}], usuario_reg)
                terminar(f"✅ Contrato {cab_c['Contrato']} de {sc_c} guardado con {cuantos(len(limpias), 'partida')}. " + " ".join(avi_c))

    # ---------------- MODULOS Y ACCESOS ----------------
    elif pagina == "accesos":
        st.markdown("### 👥 Módulos y accesos")
        st.caption("✏️ registra o configura · ✅ aprueba · 👁️ solo ve · vacío: no le aparece en su menú y no puede abrirla. Cada persona ve únicamente la obra que tiene asignada; «Portafolio» abre todas. Ingeniería solo le aparece a quien tiene un proyecto nuevo, que todavía no está en ejecución.")
        signo, acc = {"registra": "✏️", "aprueba": "✅", "ve": "👁️"}, {r: accesos_rol(r) for r in NOMBRE_ROL}
        n_r, cel = len(NOMBRE_ROL), 'style="text-align:center;padding:5px 4px;border-top:1px solid #e3eaea"'
        cab_a = "".join(f'<th style="text-align:center;padding:8px 4px;font-weight:600;min-width:{76 if n_r > 10 else 60}px">{n}</th>' for n in NOMBRE_ROL.values())
        cuerpo_a = "".join(f'<tr><td colspan="{n_r + 1}" style="background:#e3f1ee;font-weight:700;padding:6px 10px;letter-spacing:.4px">{m}</td></tr>' + "".join(f'<tr><td style="padding:5px 10px;border-top:1px solid #e3eaea">{n}</td>' + "".join(f"<td {cel}>{signo.get(acc[r].get(c), '')}</td>" for r in NOMBRE_ROL) + "</tr>" for c, n, *_ in ps) for m, ps in MODULOS.items())
        cuerpo_a += f'<tr><td colspan="{n_r + 1}" style="background:#e3f1ee;font-weight:700;padding:6px 10px;letter-spacing:.4px">MONTOS</td></tr><tr><td style="padding:5px 10px;border-top:1px solid #e3eaea">💰 Ve la meta y los precios</td>' + "".join(f"<td {cel}>{'' if r in SIN_MONTOS else '👁️'}</td>" for r in NOMBRE_ROL) + "</tr>"
        st.markdown(f'<div style="overflow-x:auto;background:#fff;border:1px solid #dbe4e4;border-radius:10px;margin-bottom:12px"><table style="width:100%;border-collapse:collapse;font-size:12.5px;margin:0"><thead><tr><th style="text-align:left;padding:8px 10px;font-weight:600">Opción</th>{cab_a}</tr></thead><tbody>{cuerpo_a}</tbody></table></div>', unsafe_allow_html=True)
        st.caption("El Residente valida avance, concreto y pedidos, y da la conformidad de las valorizaciones. Producción valida el tareo. La PMO aprueba lo demás.")
        st.markdown("#### Qué ve cada persona")
        us_a = D.usuarios(leer_tablas(libro, ("Usuarios_Roles",))["Usuarios_Roles"])
        filas_u = []
        for u in us_a:
            r_u = normalizar_rol(u["rol"]); a_u = accesos_rol(r_u); mods = [m.capitalize() for m, ps in MODULOS.items() if any(c in a_u for c, *_ in ps)]
            filas_u.append({"Nombre": u["nombre"] or "Sin nombre", "Rol": u["rol"], "Obra": u["proyecto"], "Módulos": ", ".join(mods) if a_u else "⚠️ No entra: su rol no está en la lista", "Opciones": len(a_u), "Montos": "Sí" if a_u and r_u not in SIN_MONTOS else "No"})
        if filas_u: st.dataframe(pd.DataFrame(filas_u).sort_values(["Obra", "Rol", "Nombre"]), use_container_width=True, hide_index=True, column_config={"Módulos": st.column_config.TextColumn(width=420)})
        else: st.info("No hay personas en la hoja Usuarios_Roles.")

    # ---------------- GESTIÓN DE INGENIERÍA Y VALOR ----------------
    elif pagina in ("ing_panel", "ing_valor", "ing_recepcion", "ing_plan", "ing_compat", "ing_construct"):
        t_in, hoy_in = leer_tablas(libro, tuple(I.HOJAS)), D.hoy()
        puede_ing = lambda accion: I.puede(rol_actual, accion)
        st.markdown({"ing_panel": "### 📐 Panel de Ingeniería", "ing_valor": "### 💡 Ingeniería de valor", "ing_recepcion": "### 📥 Anteproyecto aprobado", "ing_plan": "### 🗂️ Ingenierías y entregables", "ing_compat": "### 🧩 Compatibilización", "ing_construct": "### 🛠️ Constructibilidad"}[pagina])
        sin_estado = [p.strip() for p in lista_todos_proyectos if not estado_obra.get(p.strip())] if es_pmo else []
        if sin_estado: st.warning(f"Sin estado en Maestro_Proyectos: {', '.join(sin_estado)}. Escribe «Por iniciar» en los que sean nuevos para que aparezcan aquí.", icon="⚠️")
        if not obras_ing:
            st.info(f"{proyecto_global} ya está en ejecución: este módulo es solo para proyectos nuevos." if estado_obra.get(proyecto_global.strip()) else "No hay proyectos nuevos. Aparecen aquí los que tengan el estado «Por iniciar» en Maestro_Proyectos."); st.stop()
        if pagina == "ing_panel" and (es_portafolio or (ve_todas and not es_pmo)) and len(obras_ing) > 1:
            zs = [I.resumen(t_in, p, hoy_in) for p in obras_ing]
            if ve_montos:
                st.markdown("#### Nuestro aporte por proyecto")
                st.dataframe(pd.DataFrame([{"Proyecto": z["Proyecto"], "Ratio de partida": v["Partida"], "Sale de": {"Presupuesto": "Presupuesto", "Estimado": "📌 Estimado"}.get(v["Origen"], ""), "Va quedando en": v["Hoy"], "Baja (%)": v["Baja_Pct"] if v["Hay_Ratio"] else None, "Ahorro logrado (S/)": v["Firme"] or None, "Ya implementado (S/)": v["Ahorro"][0] or None, "En evaluación (S/)": v["Ahorro"][2] or None, "Podría llegar a": v["Podria"], "Propuestas": sum(p["Nivel"] < 3 for p in v["Props"]) or None} for z in zs for v in [z["Valor"]]]).style.format({c: lambda x: "" if pd.isna(x) else f"{x:,.2f}" for c in ("Ratio de partida", "Va quedando en", "Baja (%)", "Podría llegar a")} | {c: lambda x: "" if pd.isna(x) else f"{x:,.0f}" for c in ("Ahorro logrado (S/)", "Ya implementado (S/)", "En evaluación (S/)", "Propuestas")}),
                             use_container_width=True, hide_index=True, placeholder="", column_config={"Ratio de partida": st.column_config.Column(help="S/ por m² construido."), "Sale de": st.column_config.Column(help="Estimado mientras el proyecto no tenga presupuesto."), "Va quedando en": st.column_config.Column(help="S/ por m² con lo aprobado y lo implementado."), "Podría llegar a": st.column_config.Column(help="S/ por m² si se aprueba lo que está en evaluación.")})
            st.markdown("#### Avance de las ingenierías" if ve_montos else "#### Proyectos nuevos")
            st.dataframe(pd.DataFrame([{"Proyecto": z["Proyecto"], "Etapa": f"{ICONO_ETAPA[z['Etapa']]} {z['Etapa']}", "Avance": z["Avance"] if z["Entregables"] else None, "Aprobados": f"{z['Aprobados']} de {z['Entregables']}" if z["Entregables"] else "", "En revisión": z["En_Revision"] or None, "Observados": z["Observados"] or None, "Vencidos": z["Vencidos"] or None, "Interferencias": sum(r["Por_Resolver"] for r in z["Inter"]) or None, "Críticas": sum(r["Critica"] for r in z["Inter"]) or None,
                                        "Documentos": f"{z['Recepcion']['Recibidos']} de {z['Recepcion']['Obligatorios']}" if z["Recepcion"]["Vigente"] else "", "Próxima entrega": f"{I.f_corta(z['Proximo']['Comprometida'])} · {z['Proximo']['Codigo']} {z['Proximo']['Entregable']}" if z["Proximo"] else ""} for z in zs]),
                         use_container_width=True, hide_index=True, placeholder="", column_config={"Avance": st.column_config.ProgressColumn("Avance", format="%.0f %%", min_value=0, max_value=100, width=120), "Documentos": st.column_config.TextColumn("Documentos", width=90, help="Obligatorios del anteproyecto que ya se recibieron."), "Interferencias": st.column_config.Column(help="Por resolver, entre planos de dos especialidades."), "Críticas": st.column_config.Column(help="Interferencias críticas por resolver."), "Próxima entrega": st.column_config.TextColumn(width=280)})
        proy_op = proyecto_global if proyecto_global in obras_ing else st.selectbox("Proyecto", obras_ing, index=next((n for n, p in enumerate(obras_ing) if I.vigente(t_in, p)), 0), key="sel_proyecto_ing")
        firma_in = f"{proy_op}_{n_reg}_{st.session_state.get('n_ing', 0)}"  # cambia al guardar y al actualizar: las tablas vuelven a lo último de la hoja
        lista_in = lambda titulo, op, w=None, **k: st.column_config.SelectboxColumn(titulo, options=op, width=w, **k)
        fecha_in = lambda titulo, w=138, **k: st.column_config.DateColumn(titulo, width=w, format="DD/MM/YYYY", **k)
        a_filas = lambda ed: ed.astype(object).where(ed.notna(), None).to_dict(orient="records")
        con_lista = lambda op, valores: op + [v for v in dict.fromkeys(valores) if v and v not in op]

        def guardar_ing(armar, mensaje):
            """armar(t) → (partes, errores, avisos). Se arma otra vez con lo último de la hoja: primero los cambios, que se niegan si otra persona ya tocó el registro, y después lo nuevo."""
            partes, err, avi = armar(leer_tablas(libro, tuple(I.HOJAS), frescas=tuple(I.HOJAS)))
            if err:
                for e in err: st.error(e)
                return
            if not partes: st.info("No hay cambios por guardar."); return
            try:
                for h, _, cam in partes:
                    if cam: cambiar_registros(libro, h, cam)
            except ValueError as e: st.error(str(e)); return
            for h, nue, _ in partes:
                if nue: agregar_registros(libro, h, nue)
            agregar_registros(libro, "ING_Auditoria", I.auditar(proy_op, partes, usuario_reg, rol_actual))
            terminar(" ".join([f"✅ {mensaje}"] + avi))

        def ir_ing(texto, destino, clave):
            if destino in mis_paginas and st.button(texto, key=clave, type="primary"): st.session_state.pagina_actual = destino; st.rerun()

        def tabla_historial(hs, clave):
            hs = [h for h in hs if ve_montos or h["Campo"] not in I.MONTOS]
            if not hs: st.info("Aquí queda cada cambio: quién lo hizo, cuándo y qué decía antes."); return
            b_h = D.norm(st.text_input("Buscar", key=f"ing_hb_{clave}", placeholder="Código, especialidad, persona o dato"))
            df_h = pd.DataFrame([{"Fecha y hora": h["Fecha_Hora"], "Qué": h["Que"], "Cuál": h["Clave"], "Dato": h["Campo"], "Antes": h["Antes"], "Después": h["Despues"], "Quién": h["Usuario"], "Rol": h["Rol"]} for h in hs if b_h in D.norm(" ".join(h[c] for c in ("Que", "Clave", "Campo", "Antes", "Despues", "Usuario")))])
            if df_h.empty: st.caption("Nada con esa búsqueda.")
            else: st.dataframe(df_h, hide_index=True, use_container_width=True, placeholder=""); boton_excel(df_h, "⬇️ Descargar historial (Excel)", f"Historial_ingenieria_{D.norm(proy_op)}_{hoy_in}.xlsx", "Historial", f"dl_ing_h_{clave}")

        z_in = I.resumen(t_in, proy_op, hoy_in); rec, ents, esps, z_v = z_in["Recepcion"], z_in["Ents"], z_in["Esps"], z_in["Valor"]; vig = rec["Vigente"]

        def bloque_ratio():
            """Lo primero que se ve: el ratio por m² y nuestro aporte."""
            if not ve_montos: return
            if not z_v["Hay_Ratio"]:
                st.info("Todavía no hay presupuesto. Mientras tanto se puede partir de un **ratio estimado por m²**, tomado de un proyecto parecido: se escribe en «Anteproyecto aprobado»."); ir_ing("Poner el ratio estimado", "ing_recepcion", "ing_ir_ppto")
                if z_v["Posible"] or z_v["Firme"]: metricas_valor(z_v); render_valor_especialidad(z_v["Por_Especialidad"])
                return
            metricas_valor(z_v); a, b = st.columns(2)
            with a: grafico_ratio(I.evolucion_ratio(t_in, proy_op, hoy_in, z_v), z_v["Partida"], z_v["Origen"] == "Estimado")
            with b: render_valor_especialidad(z_v["Por_Especialidad"])
        def ver_inter(ic):
            a, b = st.columns(2)
            with a: render_grupos("🚦 Por severidad", [(f"{con_icono(s)}", [sum(r["Severidad"] == s and r["Grupo"] == g for r in ic) for g in range(4)], "") for s in I.SEVERIDADES if any(r["Severidad"] == s for r in ic)], I.GRUPOS_X, "Todavía no hay interferencias.")
            with b:
                cr = I.cruces(ic); render_grupos("🔀 Entre qué especialidades hay más choques", [(c["Entre"], c["Grupos"], "") for c in cr[:6]], I.GRUPOS_X, "Todavía no hay interferencias.", f"Los 6 cruces con más por resolver, de {len(cr)}." if len(cr) > 6 else "")

        def atender(cola, clave, titulo, cuerpo, etiquetas, dar, hecho, principal, tope=20):
            """Lo que esta persona puede mover ahora, uno por uno. etiquetas = {paso: texto del botón}; dar(t, código, paso, datos) → partes."""
            if not cola: st.success("No tienes nada por atender aquí."); return
            for r, ps in cola[:tope]:
                k_ = lambda s: f"ing_{clave}_{s}_{r['Id_Registro']}_{firma_in}"
                with st.expander(titulo(r)):
                    cuerpo(r); d_a = {}
                    if "resolver" in ps: d_a["Solucion"] = st.text_area("Cómo se resuelve y qué planos cambian", value=r["Solucion"], key=k_("so"), height=80, placeholder="Ej. bajar la tubería de desagüe 15 cm entre los ejes B y C; cambian IS-04 e IS-05")
                    if {"resolver", "verificar", "incorporar"} & set(ps): d_a["Evidencia"] = st.text_input("Enlace del croquis o plano propuesto, si hay" if "resolver" in ps else "Enlace del plano corregido", key=k_("ev"), placeholder="https:// …")
                    if {"devolver", "descartar", "reabrir"} & set(ps): d_a["Nota"] = st.text_input("Observación o motivo", key=k_("no"), placeholder=f"Obligatorio para {' o '.join({'devolver': 'devolver', 'descartar': 'descartar', 'reabrir': 'volver a abrir'}[p] for p in ps if p in ('devolver', 'descartar', 'reabrir'))}")
                    for col, paso in zip(st.columns(max(4, len(ps))), ps):
                        if col.button(etiquetas[paso], key=k_(paso), type="primary" if paso in principal else "secondary", use_container_width=True): guardar_ing(lambda t, c=r["Codigo"], paso=paso, d_a=d_a: dar(t, c, paso, d_a), f"{r['Codigo']}: {hecho[paso]}.")
            if len(cola) > tope: st.caption(f"Se ven las {tope} primeras de {len(cola)}: las demás aparecen al atender estas.")

        def bloque_checklist(lista):
            """Lo que conviene revisar en todo edificio, por especialidad o por tema. Se responde en la misma fila y se guarda todo junto. Sin la recepción del anteproyecto solo se lee."""
            L, es_v, llena = I.LISTAS[lista], lista == "V", bool(vig) and puede_ing("proponer"); pts = st.session_state.setdefault("ing_base", {}).setdefault(f"rev{lista}_{firma_in}", I.revision(t_in, proy_op, lista)); grupos = I.por_grupo(pts, lista); n_g = lambda g: sum(p["Grupo"] == g for p in pts)
            st.caption(("Optimizaciones usuales en edificios de vivienda. Ninguna cambia el anteproyecto aprobado." if es_v else "Lo que conviene comprobar en los planos antes de construir.") + ("" if not vig else " Al marcar **Aplica** se crea la propuesta y sigue su camino: costos, validación y ratio por m²." if es_v else " Al marcar **No cumple** se crea la observación con su recomendación, lista para validar."))
            if vig:
                k = st.columns(4); k[0].metric("Puntos revisados", f"{len(pts) - n_g(3)} de {len(pts)}")
                for c, g, tit in zip(k[1:], (0, 1, 2), ("Ya son propuesta", "Ya vienen así", "No aplican") if es_v else ("Cumplen", "No cumplen", "No aplican")): c.metric(tit, n_g(g))
                a, b = st.columns(2)
                with a: render_grupos("☑️ Avance por especialidad" if es_v else "☑️ Avance por tema", [(g["Nombre"], g["Grupos"], "") for g in grupos], L["Grupos"], "", "", C_REVISION[lista], lambda g: f"{sum(g[:3])} de {sum(g)}")
                with b:
                    foco = list({(p["Especialidad"], p["Elemento"]): p for p in reversed(pts) if p["Grupo"] == 3 and p["Impacto"] == "Alto" and not any(o["Grupo"] == 0 and o["Elemento"] == p["Elemento"] for o in pts)}.values())[::-1] if es_v else [p for p in pts if p["Grupo"] == 1]
                    lineas = "".join(f'<div style="padding:7px 0;border-top:1px solid var(--linea);"><div style="font-size:12.5px;font-weight:600;color:var(--texto);">{html.escape(p["Elemento"])}</div><div style="font-size:11.5px;color:var(--suave);">{html.escape(p["Especialidad"] + (" · " + p["Sustento"] if es_v else f" · {p["Vinculo"]} {p["Situacion"].lower()}"))}</div></div>' for p in foco[:7])
                    tarjeta_grafico("🎯 Por dónde empezar" if es_v else "🔧 Lo que no cumple", [], lineas or f'<div style="font-size:12.5px;color:var(--suave);">{"✅ Ya se revisó todo lo de mayor impacto." if es_v else "✅ Nada marcado como «No cumple»."}</div>', f"Los primeros 7 de {len(foco)}." if len(foco) > 7 else "")
            cab = {"Estado": "¿Aplica?", "Punto": "Qué optimizar", "Detalle": "Cómo viene hoy, o por qué no", "Creada": "Propuesta", "Impacto": "Impacto", "Sustento": "De dónde sale el ahorro", "Cuidado": "Qué cuidar", "Norma": "Norma", "Codigo": "Código"} if es_v else {"Estado": "¿Cumple?", "Punto": "Qué comprobar", "Detalle": "Qué pasa, o por qué no aplica", "Creada": "Observación", "Sustento": "Qué recomendar si no cumple", "Especialidad": "Especialidad", "Codigo": "Código"}
            ancho = {"Codigo": 92, "Punto": 310, "Estado": 118, "Detalle": 235, "Creada": 130, "Sustento": 250, "Cuidado": 290, "Norma": 110, "Impacto": 82, "Especialidad": 150}; editadas = []
            if not vig: cab = {c: n for c, n in cab.items() if c not in ("Estado", "Detalle", "Creada")}
            tabla_r = lambda ps: pd.DataFrame([{**{c: p.get(c) or None for c in cab}, "Punto": f"{p['Elemento']}: {p['Revisar'][0].lower() + p['Revisar'][1:]}", "Creada": f"{p['Vinculo']} · {p['Situacion']}" if p["Vinculo"] else None} for p in ps], columns=list(cab)).astype("string")
            cfg_r = {c: (lista_in(n, [I.SIN_REVISAR] + L["Opciones"], ancho[c], required=True) if c == "Estado" else st.column_config.TextColumn(n, width=ancho[c])) for c, n in cab.items()}
            for n, g in enumerate(grupos):
                falta = g["Grupos"][3]; tot = len(g["Puntos"])
                with st.expander(f"{'✅' if not falta else ('🟡' if falta < tot else '⚪')} {g['Nombre']} · {tot - falta} de {tot} revisados" if vig else f"{g['Nombre']} · {tot} puntos", expanded=n == 0):
                    d_r, alto = tabla_r(g["Puntos"]), 74 * tot + 40
                    if llena: editadas += a_filas(st.data_editor(d_r, key=f"ing_rev{lista}_{n}_{firma_in}", hide_index=True, use_container_width=True, placeholder="", row_height=74, height=alto, disabled=[c for c in cab if c not in ("Estado", "Detalle")], column_config=cfg_r))
                    else: st.dataframe(d_r, hide_index=True, use_container_width=True, placeholder="", row_height=74, height=alto, column_config=cfg_r)
            if llena:
                st.caption("Si marcas varias del mismo elemento se toman como alternativas y solo suma una. El impacto es orientativo; el ahorro real sale del costo de cada propuesta." if es_v else "Lo que se corrige en los planos pasa solo a «Cumple».")
                if st.button("Guardar checklist", type="primary", key=f"btn_ing_rev{lista}"): guardar_ing(lambda t: I.armar_revision(t, proy_op, lista, editadas, pts, usuario_reg, rol_actual, nombre_actual), "Checklist guardado.")
            boton_excel(pd.DataFrame([{("Especialidad" if es_v else "Tema"): p[L["Agrupa"]], **({} if es_v else {"Especialidad": p["Especialidad"]}), "Código": p["Codigo"], "Elemento": p["Elemento"], cab["Punto"]: p["Revisar"], cab["Sustento"]: p["Sustento"], **({"Qué cuidar": p["Cuidado"], "Norma": p["Norma"], "Impacto": p["Impacto"]} if es_v else {}), **({cab["Estado"]: p["Estado"], cab["Detalle"]: p["Detalle"], cab["Creada"]: f"{p['Vinculo']} {p['Situacion']}".strip(), "Revisó": p["Revisado_Por"], "Fecha": I.f_corta(p["Fecha"])} if vig else {})} for p in pts]), "⬇️ Descargar checklist (Excel)", f"{'Checklist_valor' if es_v else 'Checklist_constructibilidad'}_{D.norm(proy_op)}_{hoy_in}.xlsx", "Checklist", f"dl_ing_rev{lista}")
            if llena:
                with st.expander("➕ Agregar un punto que no está en la lista"):
                    q = lambda c: f"ing_ra{lista}_{c}_{firma_in}"; cs = st.columns(2 if es_v else 3); d_n = {} if es_v else {"Tema": cs[0].selectbox("Tema", con_lista(list(I.TEMAS), []), index=None, placeholder="Elige", key=q("te"))}
                    d_n["Especialidad"] = cs[-2].selectbox("Especialidad", esp_x, index=None, placeholder="Elige", key=q("es")); d_n["Elemento"] = cs[-1].text_input("Elemento", key=q("el"), placeholder="Ej. Jardineras de terraza")
                    cs = st.columns(3 if es_v else 2); d_n["Revisar"] = cs[0].text_area(cab["Punto"], key=q("re"), height=80); d_n["Sustento"] = cs[1].text_area(cab["Sustento"], key=q("su"), height=80)
                    if es_v: d_n["Cuidado"] = cs[2].text_area("Qué cuidar", key=q("cu"), height=80)
                    st.caption("Queda en la lista de todos los proyectos nuevos.")
                    if st.button("Agregar a la lista", key=f"btn_ing_ra{lista}"): guardar_ing(lambda t: I.agregar_punto(t, proy_op, lista, d_n, usuario_reg, rol_actual), "Punto agregado al checklist.")
                    propios = {p["Codigo"]: p for p in pts if p["Propio"]}
                    if propios and puede_ing("cerrar"):
                        c1, c2 = st.columns([3, 1], vertical_alignment="bottom"); c_q = c1.selectbox("Quitar uno que agregó el equipo", list(propios), index=None, placeholder="Elige", format_func=lambda c: f"{c} · {propios[c]['Elemento']}", key=q("qu"))
                        if c2.button("Quitar", key=f"btn_ing_rq{lista}", disabled=not c_q, use_container_width=True): guardar_ing(lambda t: I.quitar_punto(t, lista, c_q, rol_actual), "Punto quitado de la lista.")

        esp_x = con_lista([e["Especialidad"] for e in esps] or list(I.ESPECIALIDADES), []); filtro = lambda col, tit, todos, op, clave: col.selectbox(tit, [todos] + op, key=f"ing_f_{clave}_{proy_op}")
        if pagina == "ing_panel":
            st.markdown(f"#### {proy_op} · {ICONO_ETAPA[z_in['Etapa']]} {z_in['Etapa']}")
            if not vig: st.info("Este proyecto todavía no tiene registrada la recepción de su anteproyecto aprobado. Ahí empieza el control de la ingeniería."); ir_ing("Registrar la recepción" if puede_ing("recibir") else "Ver la recepción", "ing_recepcion", "ing_ir_rec")
            elif not ents:
                bloque_ratio()
                st.info(f"El anteproyecto {vig['Version']} se recibió el {I.f_corta(vig['Fecha_Recepcion'])}. Falta planificar {'los entregables de cada especialidad' if esps else 'las especialidades y sus entregables'}."); ir_ing("Planificar la ingeniería" if puede_ing("planificar") else "Ver ingenierías y entregables", "ing_plan", "ing_ir_plan")
                if rec["Estado"] != "Completa": render_alertas_ing(I.alertas(t_in, proy_op, hoy_in, z_in))
            else:
                if ve_montos: bloque_ratio(); st.markdown("#### Ingenierías")
                k = st.columns(5)
                k[0].metric("Avance de ingeniería", f"{z_in['Avance']:.0f} %", help="Promedio de las especialidades según su peso. Un entregable aprobado cuenta 100 %."); k[1].metric("Entregables aprobados", f"{z_in['Aprobados']} de {z_in['Entregables']}")
                k[2].metric("En revisión", z_in["En_Revision"]); k[3].metric("Observados", z_in["Observados"]); k[4].metric("Vencidos", z_in["Vencidos"], help="Su fecha comprometida ya pasó y no están aprobados.")
                a, b = st.columns(2)
                with a: render_estado_ing(esps)
                with b: render_alertas_ing(I.alertas(t_in, proy_op, hoy_in, z_in)); grafico_entregables(I.curva(ents, hoy_in))
                if z_in["Inter"] or z_in["Cons"]:
                    st.markdown("#### Compatibilización y constructibilidad"); ic, co = z_in["Inter"], z_in["Cons"]; k = st.columns(5)
                    k[0].metric("Interferencias por resolver", sum(r["Por_Resolver"] for r in ic)); k[1].metric("Críticas", sum(r["Critica"] for r in ic)); k[2].metric("Vencidas", sum(r["Vencida"] for r in ic) + sum(r["Vencida"] for r in co), help="Interferencias y observaciones de constructibilidad que pasaron su fecha límite.")
                    k[3].metric("Resueltas", f"{sum(not r['Por_Resolver'] for r in ic)} de {len(ic)}", help="Interferencias con solución aceptada."); k[4].metric("Constructibilidad pendiente", sum(r["Pendiente"] for r in co), help="Observaciones sin recomendación o por validar.")
                    ver_inter(ic); ir_ing("Ver compatibilización", "ing_compat", "ing_ir_ic")

        elif pagina == "ing_recepcion":
            recibe = puede_ing("recibir")
            if not vig and not recibe: st.info("Todavía no se registra la recepción del anteproyecto de este proyecto."); st.stop()
            if vig:
                k = st.columns(4)
                k[0].metric("Versión aprobada", vig["Version"]); k[1].metric("Recibido el", I.f_corta(vig["Fecha_Recepcion"])); k[2].metric("Área construida", f"{D.num(vig['Area_Construida']):,.2f} m²"); k[3].metric("Documentos obligatorios", f"{rec['Recibidos']} de {rec['Obligatorios']}")
                if rec["Estado"] == "Completa": st.success("Recepción completa. El anteproyecto llegó aprobado y cerrado: es la línea base de la ingeniería y del ratio de partida.")
                else: st.warning("La recepción tiene pendientes." + (f" Falta: {', '.join(rec['Faltan'])}." if rec["Faltan"] else "") + (f" Observado: {', '.join(rec['Observados'])}." if rec["Observados"] else ""), icon="⚠️")
            elif recibe: st.info("Registra aquí el anteproyecto que ya fue aprobado. La app no diseña ni aprueba anteproyectos: parte de lo que se recibe.")
            tb = st.tabs(["📄 Lo que se recibió", "☑️ Documentos"] if vig else ["📄 Registrar la recepción"])

            def ficha(v, clave):
                """Datos de la recepción. Ya registrada, lo que tiene dato solo lo corrigen la PMO y Gerencia; los demás completan lo vacío."""
                x, q = v or {}, lambda c: f"ing_{clave}_{c}_{firma_in}"; fijo = lambda c: bool(x.get(c)) and not puede_ing("cerrar")
                c1, c2, c3 = st.columns(3)
                cod = next((str(r.get("ID_Proyecto") or "") for r in df_proyectos.to_dict(orient="records") if str(r.get("Nombre_Proyecto")).strip() == proy_op.strip()), "")
                d = {"Version": c1.text_input("Versión aprobada", value=x.get("Version", ""), key=q("v"), placeholder="Ej. V1 o Rev. 02", disabled=fijo("Version")), "Fecha_Recepcion": c2.date_input("Fecha de recepción", value=D.a_fecha(x["Fecha_Recepcion"]) if v else hoy_in, max_value=hoy_in, key=q("f"), format="DD/MM/YYYY", disabled=fijo("Fecha_Recepcion")), "Entregado_Por": c3.text_input("Quién lo entrega", value=x.get("Entregado_Por", ""), key=q("e"), placeholder="Persona o estudio de arquitectura", disabled=fijo("Entregado_Por"))}
                c1, c2, c3, c4 = st.columns(4)
                c1.text_input("Código del proyecto", value=cod or "Sin código", disabled=True, key=q("cod"))
                d["Area_Construida"] = c2.number_input("Área construida (m²)", min_value=0.0, value=D.num(x.get("Area_Construida")), step=10.0, key=q("ac"), disabled=fijo("Area_Construida")); d["Area_Util"] = c3.number_input("Área útil (m²)", min_value=0.0, value=D.num(x.get("Area_Util")), step=10.0, key=q("au"), disabled=fijo("Area_Util")); d["Niveles"] = c4.number_input("Número de niveles", min_value=0, value=int(D.num(x.get("Niveles"))), key=q("n"), disabled=fijo("Niveles"), help="Cuenta también los sótanos y la azotea, si tiene área techada.")
                if ve_montos:
                    c1, c2, c3, c4 = st.columns([1, 1.5, 1, 1.5])
                    d["Ratio_Estimado"] = c1.number_input("Ratio estimado (S/ por m²)", min_value=0.0, value=D.num(x.get("Ratio_Estimado")), step=10.0, key=q("re"), disabled=fijo("Ratio_Estimado"), help="Mientras no haya presupuesto. Se toma el de un proyecto parecido, por m² construido."); d["Sustento_Ratio"] = c2.text_input("De dónde sale el estimado", value=x.get("Sustento_Ratio", ""), key=q("sr"), disabled=fijo("Sustento_Ratio"), placeholder="Ej. el mayor de los proyectos en ejecución, diciembre 2026")
                    d["Presupuesto_Objetivo"] = c3.number_input("Presupuesto de partida (S/)", min_value=0.0, value=D.num(x.get("Presupuesto_Objetivo")), step=1000.0, key=q("p"), disabled=fijo("Presupuesto_Objetivo"), help="Déjalo en 0 hasta que la ingeniería permita presupuestar. Desde que lo pongas, el ratio deja de ser estimado.")
                    d["Base_Presupuesto"] = c4.selectbox("Esos montos están en", I.BASES, index=I.BASES.index(x["Base_Presupuesto"]) if x.get("Base_Presupuesto") in I.BASES else 0, key=q("b"), disabled=fijo("Presupuesto_Objetivo"), help="Los costos de cada propuesta de valor van en esta misma base, para que el ratio sea comparable.")
                    hechas = [p["Codigo"] for p in z_v["Props"] if p["Nivel"] == 0]
                    if d["Presupuesto_Objetivo"] > 0 and hechas:
                        d["Ya_Descontado"] = st.multiselect("¿Qué ahorros ya vienen descontados en ese presupuesto?", hechas, default=[c for c in (I.codigos_en(x.get("Ya_Descontado")) if D.num(x.get("Presupuesto_Objetivo")) else hechas) if c in hechas], format_func=lambda c: next(f"{c} · {p['Elemento']}" for p in z_v["Props"] if p["Codigo"] == c), key=q("yd"), disabled=fijo("Presupuesto_Objetivo"), help="Son los cambios que ya están en los planos. Si el presupuesto se hizo con esos planos, su ahorro ya está adentro: la app lo suma de vuelta al punto de partida para no contarlo dos veces.")
                d["Enlace"] = st.text_input("Enlace a los planos aprobados", value=x.get("Enlace", ""), key=q("l"), disabled=fijo("Enlace"), placeholder="https:// … carpeta 02_ALCANCE / 02_Planos_Vigentes")
                c1, c2, c3 = st.columns(3)
                for col, c, tit, ej in ((c1, "Restricciones_Tecnicas", "Restricciones técnicas", "Ej. napa freática, colindantes, línea de media tensión"), (c2, "Condicionantes", "Condicionantes normativos", "Ej. altura máxima, retiro, estacionamientos"), (c3, "Observaciones", "Observaciones de recepción", "Ej. falta firmar la lámina A-05")): d[c] = col.text_area(tit, value=x.get(c, ""), key=q(c), height=110, disabled=fijo(c), placeholder=ej)
                if ve_montos and d["Area_Construida"] > 0:
                    if d["Presupuesto_Objetivo"] > 0: mas_p = sum(p["Suma"] for p in z_v["Props"] if p["Codigo"] in d.get("Ya_Descontado", [])); st.caption(f"Ratio de partida: **S/ {(d['Presupuesto_Objetivo'] + mas_p) / d['Area_Construida']:,.2f} por m²** construido" + (f", con S/ {mas_p:,.0f} sumados de vuelta." if mas_p else "."))
                    elif d["Ratio_Estimado"] > 0: st.caption(f"Con {d['Area_Construida']:,.2f} m², ese ratio equivale a **S/ {d['Ratio_Estimado'] * d['Area_Construida']:,.0f}**.")
                return d

            with tb[0]:
                if not vig:
                    d_f = ficha(None, "ficha")
                    st.caption("Al registrarlo queda cerrado como línea base. Después solo se completa lo que falte.")
                    if st.button("Registrar recepción", type="primary", key="btn_ing_rec"): guardar_ing(lambda t: I.armar_ficha(t, proy_op, d_f, usuario_reg, rol_actual), "Recepción registrada. Ahora marca qué documentos llegaron.")
                else:
                    st.markdown(f"**Entregó:** {vig['Entregado_Por']} · **Área útil:** " + (f"{D.num(vig['Area_Util']):,.2f} m²" if vig["Area_Util"] else "sin dato") + f" · **Niveles:** {vig['Niveles'] or 'sin dato'}")
                    if ve_montos:
                        en_b, parte = f"en {z_v['Base'][0].lower()}{z_v['Base'][1:]}", z_v["Partida"] or 0.0  # sin ratio ni presupuesto todavía no hay partida
                        st.markdown({"Presupuesto": f"**Presupuesto de partida:** S/ {z_v['Presupuesto']:,.2f}, {en_b} · **Ratio de partida:** S/ {parte:,.2f} por m²" + (f", con S/ {z_v['Incluido']:,.0f} sumados de vuelta de {', '.join(z_v['Dentro'])}" if z_v["Incluido"] else ""),
                                     "Estimado": f"**Ratio de partida estimado:** S/ {parte:,.2f} por m², {en_b} · **Sale de:** {z_v['Sustento']}  \nEl presupuesto se completa aquí mismo cuando haya ingeniería para presupuestar."}.get(z_v["Origen"], "**Ratio de partida:** falta. Mientras no haya presupuesto, escribe un ratio estimado por m²."))
                    for c, tit in (("Restricciones_Tecnicas", "Restricciones técnicas"), ("Condicionantes", "Condicionantes normativos"), ("Observaciones", "Observaciones de recepción")):
                        if vig[c]: st.markdown(f"**{tit}:** " + vig[c].replace("\n", "  \n"))
                    if vig["Enlace"]: st.link_button("Abrir los planos aprobados", vig["Enlace"])
                    if recibe:
                        with st.expander("✏️ Completar o corregir un dato" if puede_ing("cerrar") else "✏️ Completar lo que falta", expanded=ve_montos and not z_v["Hay_Ratio"]):
                            d_f = ficha(vig, "ficha")
                            if st.button("Guardar", type="primary", key="btn_ing_rec"): guardar_ing(lambda t: I.armar_ficha(t, proy_op, d_f, usuario_reg, rol_actual), "Datos guardados.")
            if vig:
                with tb[1]:
                    docs = rec["Docs"]; base_d = st.session_state.setdefault("ing_base", {}).setdefault(f"docs_{firma_in}", docs)
                    cols_d = ["Codigo", "Documento", "Obligatorio", "Estado", "Version", "Fecha", "Enlace", "Observacion"]
                    df_d = pd.DataFrame([{**{c: r[c] or None for c in cols_d}, "Obligatorio": D.es_si(r["Obligatorio"]), "Fecha": D.a_fecha(r["Fecha"])} for r in base_d], columns=cols_d)
                    for c in cols_d: df_d[c] = pd.to_datetime(df_d[c]) if c == "Fecha" else df_d[c].astype("bool" if c == "Obligatorio" else "string")
                    cfg_d = {"Codigo": st.column_config.TextColumn("Código", width=75), "Documento": st.column_config.TextColumn("Documento", width=300), "Obligatorio": st.column_config.CheckboxColumn("Obligatorio", width=112, default=False), "Estado": lista_in("Estado", I.EST_DOC, 105, default="Pendiente"), "Version": st.column_config.TextColumn("Versión", width=80), "Fecha": fecha_in("Recibido el", 125, help="Vacío: se toma la fecha de hoy al marcarlo como recibido."), "Enlace": st.column_config.LinkColumn("Enlace", width=170), "Observacion": st.column_config.TextColumn("Observación", width=240)}
                    if recibe:
                        ed_d = a_filas(st.data_editor(df_d, key=f"ing_docs_{firma_in}", num_rows="dynamic", placeholder="", hide_index=True, use_container_width=True, disabled=["Codigo"], column_config=cfg_d))
                        st.caption("La lista es una base: agrega, quita o cambia lo que este proyecto necesite, y marca cuáles son obligatorios. La app guarda el enlace al archivo, no el archivo.")
                        if st.button("Guardar documentos", type="primary", key="btn_ing_docs"): guardar_ing(lambda t: I.armar_lista(t, proy_op, ed_d, base_d), "Documentos guardados.")
                    else: st.dataframe(df_d, hide_index=True, use_container_width=True, placeholder="", column_config=cfg_d)

        elif pagina == "ing_valor":
            if not vig: st.info("Para responder el checklist y ver cuánto baja el ratio, primero se registra la recepción del anteproyecto aprobado. Mientras tanto, aquí está la lista completa."); ir_ing("Ir a la recepción", "ing_recepcion", "ing_ir_rec3"); st.markdown("##### ☑️ Checklist"); bloque_checklist("V"); st.stop()
            props, costea = z_v["Props"], puede_ing("costear"); por_cod = {p["Codigo"]: p for p in props}; ahorro_p = lambda p: p["Suma"] if p["Nivel"] < 2 else p["Neto"]; decide_v = puede_ing("revisar") or costea; nom_p = lambda c: f"{c} · {por_cod[c]['Elemento']}"
            if not ve_montos:
                k = st.columns(4); n_e = lambda *es: sum(p["Estado"] in es for p in props)
                k[0].metric("Propuestas", sum(p["Nivel"] < 3 for p in props)); k[1].metric("Por validar o decidir", n_e(*I.ABIERTAS_V)); k[2].metric("Aprobadas", n_e("Aprobada", "En implementación")); k[3].metric("Implementadas", n_e("Implementada", "Verificada"))
            nombres_v = ["📉 Cómo va quedando", "☑️ Checklist"] + (["💡 Proponer o corregir"] if puede_ing("proponer") else []) + (["✅ Validar y decidir"] if decide_v else []) + ["🧾 Historial"]
            tv = dict(zip(nombres_v, st.tabs(nombres_v)))
            with tv["☑️ Checklist"]: bloque_checklist("V")
            with tv["📉 Cómo va quedando"]:
                bloque_ratio()
                if not props: st.info("Todavía no hay propuestas. Empieza por el «Checklist», o registra una en «Proponer o corregir»: qué elemento se analiza, cómo venía y qué se propone.")
                else:
                    f1, f2, f3 = st.columns(3)
                    q_e = f1.selectbox("Especialidad", ["Todas"] + sorted({p["Especialidad"] for p in props}, key=D.norm), key=f"ing_vfe_{proy_op}"); q_s = f2.selectbox("Estado", ["Todos"] + [e for e in I.EST_VALOR if any(p["Estado"] == e for p in props)], key=f"ing_vfs_{proy_op}"); q_r = f3.selectbox("Responsable", ["Todos"] + sorted({p["Responsable"] for p in props if p["Responsable"]}, key=D.norm), key=f"ing_vfr_{proy_op}")
                    ver = [p for p in props if q_e in ("Todas", p["Especialidad"]) and q_s in ("Todos", p["Estado"]) and q_r in ("Todos", p["Responsable"])]
                    if not ver: st.caption("Nada con ese filtro.")
                    else:
                        df_v = pd.DataFrame([{"Estado": con_icono(p["Estado"]), "Código": p["Codigo"], "Especialidad": p["Especialidad"], "Elemento": p["Elemento"], "Como venía": p["Solucion_Original"], "Lo que proponemos": p["Solucion_Propuesta"],
                                              **({n: v if p["Costeada"] else None for n, v in (("Costo original (S/)", D.num(p["Costo_Original"])), ("Costo alternativo (S/)", D.num(p["Costo_Alternativo"])), ("Implementarlo (S/)", D.num(p["Costo_Implementacion"])), ("Ahorro neto (S/)", ahorro_p(p)), ("Ahorro (%)", p["Pct"]), ("Baja por m² (S/)", round(ahorro_p(p) / z_v["Area"], 2) if z_v["Area"] else None))} if ve_montos else {}),
                                              "¿Suma?": "Rechazada" if p["Nivel"] == 3 else (f"No: alternativa de {p['En_Lugar_De']}" if p["En_Lugar_De"] else ("Sí" if p["Costeada"] else "Falta el costo")), "Plazo (días)": int(D.num(p["Impacto_Plazo"])) or None, "Calidad": p["Impacto_Calidad"], "Responsable": p["Responsable"]} for p in ver])
                        num_v = [c for c in df_v.columns if c.endswith("(S/)")]
                        st.dataframe(df_v.style.format({c: lambda x: "" if pd.isna(x) else f"{x:,.2f}" for c in num_v} | {c: lambda x: "" if pd.isna(x) else f"{x:g}" for c in ("Ahorro (%)", "Plazo (días)") if c in df_v.columns}), hide_index=True, use_container_width=True, placeholder="", column_config={"Como venía": st.column_config.Column(width=200), "Lo que proponemos": st.column_config.Column(width=200), "Plazo (días)": st.column_config.Column(help="Negativo: se gana tiempo.")})
                        st.caption("Lo rechazado no cuenta. Si dos propuestas resuelven lo mismo, solo suma una.")
                        boton_excel(df_v.assign(Estado=[p["Estado"] for p in ver]), "⬇️ Descargar propuestas (Excel)", f"Ingenieria_de_valor_{D.norm(proy_op)}_{hoy_in}.xlsx", "Ingeniería de valor", "dl_ing_v")
            if "💡 Proponer o corregir" in tv:
                with tv["💡 Proponer o corregir"]:
                    abiertas = [p["Codigo"] for p in props if p["Estado"] in I.ABIERTAS_V and (puede_ing("planificar") or costea or I.mia(p, usuario_reg, nombre_actual))]
                    c_p = st.selectbox("Qué vas a registrar", ["Nueva propuesta"] + abiertas, format_func=lambda c: c if c == "Nueva propuesta" else f"Corregir {nom_p(c)}", key=f"ing_vp_{firma_in}"); nueva_p = c_p == "Nueva propuesta"
                    x = {} if nueva_p else st.session_state.setdefault("ing_base", {}).setdefault(f"val_{c_p}_{firma_in}", por_cod[c_p]); q = lambda c: f"ing_vx_{c}_{c_p}_{firma_in}"
                    if x.get("Observacion"): st.warning(f"Lo observado: {x['Observacion']}", icon="✏️")
                    op_e = con_lista([e["Especialidad"] for e in esps] or list(I.ESPECIALIDADES), [x.get("Especialidad")]); op_r = con_lista(I.personas(t_in, proy_op), [x.get("Responsable")]); op_a = [""] + [p["Codigo"] for p in props if p["Codigo"] != c_p and p["Nivel"] < 3]
                    c1, c2, c3 = st.columns(3); d_p = {"Especialidad": c1.selectbox("Especialidad", op_e, index=op_e.index(x["Especialidad"]) if x else None, placeholder="Elige", key=q("es")), "Elemento": c2.text_input("Elemento que se analiza", value=x.get("Elemento", ""), key=q("el"), placeholder="Ej. Losas de los pisos 2 al 17"), "Responsable": c3.selectbox("Responsable", op_r, index=op_r.index(x["Responsable"]) if x.get("Responsable") else None, placeholder="Quién la sustenta", key=q("re"))}
                    c1, c2 = st.columns(2); d_p["Solucion_Original"] = c1.text_area("Cómo venía en el anteproyecto", value=x.get("Solucion_Original", ""), key=q("so"), height=90, placeholder="Ej. losa maciza de 20 cm"); d_p["Solucion_Propuesta"] = c2.text_area("Qué proponemos", value=x.get("Solucion_Propuesta", ""), key=q("sp"), height=90, placeholder="Ej. losa aligerada con bloque de poliestireno, de 20 cm")
                    c1, c2, c3 = st.columns(3); d_p["Justificacion"] = c1.text_area("Por qué conviene", value=x.get("Justificacion", ""), key=q("ju"), height=90); d_p["Riesgos"] = c2.text_area("Riesgos", value=x.get("Riesgos", ""), key=q("ri"), height=90); d_p["Impacto_Normativo"] = c3.text_area("Qué norma toca", value=x.get("Impacto_Normativo", ""), key=q("no"), height=90, placeholder="Qué hay que verificar y con quién")
                    c1, c2, c3, c4 = st.columns(4); d_p["Impacto_Plazo"] = c1.number_input("Impacto en plazo (días)", value=int(D.num(x.get("Impacto_Plazo"))), step=1, key=q("pl"), help="Negativo si se gana tiempo."); d_p["Impacto_Calidad"] = c2.selectbox("Impacto en calidad", I.CALIDAD, index=I.CALIDAD.index(x["Impacto_Calidad"]) if x.get("Impacto_Calidad") in I.CALIDAD else 0, key=q("ca"))
                    d_p["Alternativa_De"] = c3.selectbox("¿Es alternativa de otra?", con_lista(op_a, [x.get("Alternativa_De")]), index=con_lista(op_a, [x.get("Alternativa_De")]).index(x.get("Alternativa_De") or ""), format_func=lambda c: nom_p(c) if c in por_cod else "No", key=q("al"), help="Si las dos resuelven lo mismo, solo una se puede aprobar y solo una suma."); d_p["Evidencia"] = c4.text_input("Enlace de sustento", value=x.get("Evidencia", ""), key=q("ev"), placeholder="https:// …")
                    if costea:
                        c1, c2, c3 = st.columns(3); val = lambda c: D.num(x[c]) if x.get(c) else None
                        for col, c, tit, ay in ((c1, "Costo_Original", "Costo original (S/)", "Lo que cuesta como venía."), (c2, "Costo_Alternativo", "Costo alternativo (S/)", "Lo que cuesta como se propone. Si el elemento se elimina, pon 0."), (c3, "Costo_Implementacion", "Costo de implementarlo (S/)", "Rediseño, trámites o pruebas que solo existen por este cambio. Se descuenta del ahorro.")): d_p[c] = col.number_input(tit, min_value=0.0, value=val(c), step=100.0, key=q(c), help=ay, placeholder="Sin dato")
                        if D.num(d_p["Costo_Original"]) > 0 and d_p["Costo_Alternativo"] is not None:
                            a_p = I.ahorro_de({c: d_p[c] or 0 for c in I.COSTOS}); st.markdown(f"**{'Ahorro neto' if a_p['Neto'] >= 0 else 'Sobrecosto'}: S/ {abs(a_p['Neto']):,.2f}** ({abs(a_p['Pct']):.1f} % del original)" + (f" · **{'baja' if a_p['Neto'] >= 0 else 'sube'} el ratio en S/ {abs(a_p['Neto']) / z_v['Area']:,.2f} por m²**" if z_v["Area"] else ""))
                        st.caption(f"Los tres costos van en la misma base que el ratio de partida: {z_v['Base'][0].lower()}{z_v['Base'][1:]}.")
                    else: st.caption("Los costos los pone el responsable de presupuestos o la PMO después de que la registres.")
                    if st.button("Registrar propuesta" if nueva_p else "Guardar cambios", type="primary", key="btn_ing_val"): guardar_ing(lambda t: I.armar_propuesta(t, proy_op, d_p, usuario_reg, rol_actual, nombre_actual, None if nueva_p else c_p, x or None), "Propuesta registrada." if nueva_p else f"{c_p} guardada.")
            if decide_v:
                with tv["✅ Validar y decidir"]:
                    cola = [(p, I.pasos(p, rol_actual, usuario_reg)) for p in props]; cola = sorted([(p, ps) for p, ps in cola if ps and p["Estado"] != "Rechazada"], key=lambda e: (["Pendiente de aprobación", "Pendiente de validación técnica", "En evaluación", "Implementada", "Aprobada", "En implementación", "Identificada"].index(e[0]["Estado"]), e[0]["Codigo"]))
                    rech = [p for p in props if p["Estado"] == "Rechazada" and I.pasos(p, rol_actual, usuario_reg)]
                    if not cola and not rech: st.success("No tienes propuestas por validar ni por decidir.")
                    for p, ps in cola + [(p, ["reabrir"]) for p in rech]:
                        c = p["Codigo"]; k_ = lambda s: f"ing_vd_{s}_{p['Id_Registro']}_{firma_in}"
                        with st.expander(f"{con_icono(p['Estado'])} · {c} · {p['Elemento']}" + (f" · S/ {ahorro_p(p):,.0f}" if ve_montos and p["Costeada"] else "")):
                            st.markdown(f"**{p['Especialidad']}** · la registró {p['Registrado_Por']}" + (f" · responde {p['Responsable']}" if p["Responsable"] else ""))
                            c1, c2 = st.columns(2); c1.markdown(f"**Cómo venía:** {p['Solucion_Original']}"); c2.markdown(f"**Qué proponemos:** {p['Solucion_Propuesta']}")
                            st.markdown(f"**Por qué:** {p['Justificacion']}" + "".join(f"  \n**{n}:** {p[k]}" for n, k in (("Riesgos", "Riesgos"), ("Norma", "Impacto_Normativo"), ("Observación", "Observacion")) if p[k]) + f"  \n**Calidad:** {p['Impacto_Calidad']} · **Plazo:** {int(D.num(p['Impacto_Plazo'])):+d} días" + (f" · [Ver sustento]({p['Evidencia']})" if p["Evidencia"] else ""))
                            if ve_montos and p["Costeada"]: st.markdown(f"S/ {D.num(p['Costo_Original']):,.2f} como venía − S/ {D.num(p['Costo_Alternativo']):,.2f} como se propone − S/ {D.num(p['Costo_Implementacion']):,.2f} de implementarlo = **S/ {p['Neto']:,.2f}** ({p['Pct']:.1f} %)" + (f" · **S/ {p['Neto'] / z_v['Area']:,.2f} por m²**" if z_v["Area"] else ""))
                            st.caption(f"Validación económica: {p['Valida_Economica'] or 'falta'} · Validación técnica: {p['Valida_Tecnica'] or 'falta'}" + (f" · No suma: es alternativa de {p['En_Lugar_De']}" if p["En_Lugar_De"] else ""))
                            d_d = {}
                            if "tecnica" in ps: d_d["Cumple"] = st.checkbox("Confirmo que cumple la norma, el RNE y la seguridad", key=k_("cu"))
                            if "implementar" in ps: c1, c2 = st.columns([1, 3]); d_d["Fecha"] = c1.date_input("En los planos desde el", value=hoy_in, max_value=hoy_in, key=k_("fe"), format="DD/MM/YYYY"); d_d["Evidencia"] = c2.text_input("Enlace de la evidencia", value=p["Evidencia"], key=k_("ev"), placeholder="https:// … plano aprobado o documento")
                            if "verificar" in ps and ve_montos: d_d["Comprobado"] = st.number_input("Ahorro comprobado (S/)", value=float(p["Neto"]), step=100.0, key=k_("co"), help="El que resulta con el metrado de los planos finales. Reemplaza al calculado en el ratio.")
                            if {"observar", "rechazar", "reabrir", "aprobar"} & set(ps): d_d["Nota"] = st.text_input("Observación o motivo", key=k_("no"), placeholder="Obligatorio para devolver o rechazar")
                            cols_b = st.columns(max(4, len(ps)))
                            for col, paso in zip(cols_b, ps):
                                if col.button(PASOS_VALOR[paso], key=k_(paso), type="secondary" if paso in ("observar", "rechazar", "reabrir") else "primary", use_container_width=True): guardar_ing(lambda t, c=c, paso=paso, d_d=d_d: I.dar_paso(t, proy_op, c, paso, usuario_reg, rol_actual, d_d), f"{c}: " + {"economica": "costos validados", "tecnica": "validada técnicamente", "aprobar": "aprobada", "observar": "devuelta con observación", "rechazar": "rechazada", "iniciar": "en implementación", "implementar": "implementada", "verificar": "ahorro comprobado", "reabrir": "de vuelta en evaluación"}[paso] + ".")
            with tv["🧾 Historial"]: tabla_historial([h for h in I.historial(t_in, proy_op) if h["Que"] == "Propuesta de valor" or (h["Que"] == "Checklist" and h["Clave"].startswith("V-"))], "valor")

        elif pagina == "ing_compat":
            if not vig: st.info("Primero se registra la recepción del anteproyecto aprobado."); ir_ing("Ir a la recepción", "ing_recepcion", "ing_ir_rec4"); st.stop()
            ics, dirige = z_in["Inter"], puede_ing("planificar"); cola = [(r, ps) for r in ics for ps in [I.pasos_inter(r, rol_actual, usuario_reg, nombre_actual)] if ps and r["Estado"] != "Cerrada"]; cerradas = [r for r in ics if r["Estado"] == "Cerrada"]
            nombres_c = ["📊 Cómo va"] + (["➕ Registrar o corregir"] if puede_ing("avanzar") else []) + (["✅ Resolver y cerrar"] if puede_ing("avanzar") else []) + ["🧾 Historial"]; tc = dict(zip(nombres_c, st.tabs(nombres_c)))
            with tc["📊 Cómo va"]:
                if not ics: st.info("Todavía no hay interferencias. Se registran al cruzar los planos de dos especialidades, en «Registrar o corregir».")
                else:
                    k = st.columns(5); k[0].metric("Por resolver", sum(r["Por_Resolver"] for r in ics)); k[1].metric("Críticas", sum(r["Critica"] for r in ics), help="Críticas que siguen sin solución aceptada."); k[2].metric("Vencidas", sum(r["Vencida"] for r in ics), help="Pasaron su fecha límite sin solución aceptada.")
                    k[3].metric("Por comprobar en planos", sum(r["Estado"] == "Resuelta" for r in ics), help="La solución se aceptó y falta ver el plano corregido."); k[4].metric("Resueltas", f"{sum(not r['Por_Resolver'] for r in ics)} de {len(ics)}")
                    ver_inter(ics)
                    grafico_ot("interferencias", "📈 Detectadas y resueltas", I.curva_interferencias(ics, hoy_in), {"Detectadas": ("Detectadas", C_PLANO), "Resueltas": ("Resueltas", C_MIXERS)}, "Interferencias acumuladas", ",.0f", "Aparece con la primera interferencia.")
                    f = st.columns(4); q_e = filtro(f[0], "Especialidad", "Todas", sorted({e for r in ics for e in (r["Especialidad_Origen"], r["Especialidad_Afectada"])}, key=D.norm), "ic_e"); q_v = filtro(f[1], "Severidad", "Todas", [s for s in I.SEVERIDADES if any(r["Severidad"] == s for r in ics)], "ic_v"); q_s = filtro(f[2], "Estado", "Todos", [e for e in I.EST_INTER if any(r["Estado"] == e for r in ics)], "ic_s"); q_r = filtro(f[3], "Responsable", "Todos", sorted({r["Responsable"] for r in ics if r["Responsable"]}, key=D.norm), "ic_r")
                    ver = [r for r in ics if q_e in ("Todas", r["Especialidad_Origen"], r["Especialidad_Afectada"]) and q_v in ("Todas", r["Severidad"]) and q_s in ("Todos", r["Estado"]) and q_r in ("Todos", r["Responsable"])]
                    if not ver: st.caption("Nada con ese filtro.")
                    else:
                        df_i = pd.DataFrame([{"Estado": con_icono(r["Estado"]), "Código": r["Codigo"], "Severidad": con_icono(r["Severidad"]), "Entre": r["Entre"], "Ubicación": r["Ubicacion"], "Qué pasa": r["Descripcion"], "Responsable": r["Responsable"], "Límite": I.f_corta(r["Limite"]), "Plazo": r["Situacion"], "Solución": r["Solucion"], "Plano": r["Plano"], "Referencia BIM": r["Modelo_BIM"], "Imagen o croquis": r["Evidencia"] or None, "Plano corregido": r["Plano_Corregido"] or None, "Detectada": I.f_corta(r["Detectada"])} for r in ver])
                        st.dataframe(df_i, hide_index=True, use_container_width=True, placeholder="", column_config={"Entre": st.column_config.Column(width=250), "Ubicación": st.column_config.Column(width=170), "Qué pasa": st.column_config.Column(width=260), "Solución": st.column_config.Column(width=220), **{c: st.column_config.LinkColumn(c, display_text="Abrir", width=115) for c in ("Imagen o croquis", "Plano corregido")}})
                        boton_excel(df_i.assign(Estado=[r["Estado"] for r in ver], Severidad=[r["Severidad"] for r in ver]), "⬇️ Descargar interferencias (Excel)", f"Interferencias_{D.norm(proy_op)}_{hoy_in}.xlsx", "Interferencias", "dl_ing_ic")
            if "➕ Registrar o corregir" in tc:
                with tc["➕ Registrar o corregir"]:
                    st.caption("Una fila por cada choque que salga de la revisión." + (" Al poner responsable y fecha límite queda asignada." if dirige else " El responsable y la fecha límite los pone quien dirige la ingeniería."))
                    base_i = st.session_state.setdefault("ing_base", {}).setdefault(f"ic_{firma_in}", sorted((r for r in ics if r["Por_Resolver"] and (dirige or r["Registrado_Por"].lower() == usuario_reg.lower())), key=lambda r: r["Codigo"]))
                    cols_i = ["Codigo", "Severidad", "Especialidad_Origen", "Especialidad_Afectada", "Ubicacion", "Descripcion", "Responsable", "Limite", "Plano", "Modelo_BIM", "Evidencia"]; op_i = con_lista(esp_x, [e for r in base_i for e in (r["Especialidad_Origen"], r["Especialidad_Afectada"])])
                    df_i = pd.DataFrame([{**{c: r[c] or None for c in cols_i}, "Limite": r["Limite_Dia"] if "Limite_Dia" in r else D.a_fecha(r["Limite"])} for r in base_i], columns=cols_i)
                    for c in cols_i: df_i[c] = pd.to_datetime(df_i[c]) if c == "Limite" else df_i[c].astype("string")
                    ed_i = a_filas(st.data_editor(df_i, key=f"ing_ic_{firma_in}", num_rows="dynamic", placeholder="", hide_index=True, use_container_width=True, disabled=["Codigo"] + ([] if dirige else ["Responsable", "Limite"]), column_config={
                        "Codigo": st.column_config.TextColumn("Código", width=70), "Severidad": lista_in("Severidad", I.SEVERIDADES, 95, help="Crítica: impide seguir con el diseño o cambia algo que ya se aprobó."), "Especialidad_Origen": lista_in("Especialidad", op_i, 165), "Especialidad_Afectada": lista_in("Choca con", op_i, 165), "Ubicacion": st.column_config.TextColumn("Ubicación", width=170, help="Piso y ejes. Ej. Sótano 2, ejes B-C / 4"), "Descripcion": st.column_config.TextColumn("Qué pasa", width=260),
                        "Responsable": lista_in("Responsable", con_lista(I.personas(t_in, proy_op), [r["Responsable"] for r in base_i]), 160), "Limite": fecha_in("Fecha límite", 125), "Plano": st.column_config.TextColumn("Plano", width=120, help="Códigos de los planos que se cruzaron."), "Modelo_BIM": st.column_config.TextColumn("Referencia BIM", width=135, help="Vista o número del choque en el modelo, si se trabaja en BIM."), "Evidencia": st.column_config.LinkColumn("Imagen o croquis", width=150)}))
                    st.caption("Las que ya tienen solución aceptada no salen aquí. Si quitas una fila deja de contar, pero queda en el historial.")
                    if st.button("Guardar interferencias", type="primary", key="btn_ing_ic"): guardar_ing(lambda t: I.armar_interferencias(t, proy_op, ed_i, base_i, usuario_reg, rol_actual, nombre_actual), "Interferencias guardadas.")
                with tc["✅ Resolver y cerrar"]:
                    veri = [r["Codigo"] for r in ics if r["Estado"] == "Verificada"]
                    if puede_ing("cerrar") and len(veri) > 1:
                        c1, c2 = st.columns([3, 1], vertical_alignment="bottom"); cods = c1.multiselect("Ya comprobadas en los planos", veri, default=veri, key=f"ing_ic_lote_{firma_in}")
                        if c2.button(f"Cerrar {len(cods)}", type="primary", key="btn_ing_ic_lote", disabled=not cods, use_container_width=True): guardar_ing(lambda t: I.cerrar_interferencias(t, proy_op, cods, usuario_reg, rol_actual), "Interferencia cerrada." if len(cods) == 1 else f"{len(cods)} interferencias cerradas.")
                    def cuerpo_ic(r):
                        st.markdown(f"**{r['Entre']}** · {r['Ubicacion']}  \n{r['Descripcion']}" + (f"  \n**Solución enviada por {r['Enviada_Por']}:** {r['Solucion']}" if r["Solucion"] else "") + (f"  \n**Observación:** {r['Observacion']}" if r["Observacion"] else ""))
                        st.caption(" · ".join(x for x in (f"Responsable: {r['Responsable'] or 'sin asignar'}", f"Límite: {I.f_corta(r['Limite'])}" if r["Limite"] else "", r["Situacion"], f"Planos: {r['Plano']}" if r["Plano"] else "", f"BIM: {r['Modelo_BIM']}" if r["Modelo_BIM"] else "", f"[Imagen o croquis]({r['Evidencia']})" if r["Evidencia"] else "", f"[Solución]({r['Evidencia_Solucion']})" if r["Evidencia_Solucion"] else "", f"[Plano corregido]({r['Plano_Corregido']})" if r["Plano_Corregido"] else "") if x))
                    atender(cola, "ic", lambda r: f"{con_icono(r['Severidad'])} · {r['Codigo']} · {r['Entre']} · {r['Ubicacion']} · {r['Estado'].lower()}" + (f" · {r['Situacion'].lower()}" if r["Situacion"].startswith("Ven") else ""), cuerpo_ic, PASOS_INTER, lambda t, c, paso, d_a: I.paso_inter(t, proy_op, c, paso, usuario_reg, rol_actual, d_a, nombre_actual),
                            {"resolver": "solución enviada", "aceptar": "resuelta", "devolver": "devuelta al responsable", "verificar": "comprobada en los planos", "cerrar": "cerrada", "reabrir": "abierta otra vez"}, ("resolver", "aceptar", "verificar", "cerrar"))
                    if puede_ing("cerrar") and cerradas:
                        c_r = st.selectbox("Volver a abrir una cerrada", [""] + [r["Codigo"] for r in cerradas], format_func=lambda c: next((f"{c} · {r['Entre']} · {r['Ubicacion']}" for r in cerradas if r["Codigo"] == c), "Elige solo si el choque volvió a aparecer"), key=f"ing_ic_re_{firma_in}")
                        if c_r:
                            m_r = st.text_input("Por qué se vuelve a abrir", key=f"ing_ic_rm_{firma_in}")
                            if st.button(f"Volver a abrir {c_r}", key="btn_ing_ic_re"): guardar_ing(lambda t: I.paso_inter(t, proy_op, c_r, "reabrir", usuario_reg, rol_actual, {"Nota": m_r}, nombre_actual), f"{c_r}: abierta otra vez.")
            with tc["🧾 Historial"]: tabla_historial([h for h in I.historial(t_in, proy_op) if h["Que"] == "Interferencia"], "ic")

        elif pagina == "ing_construct":
            if not vig: st.info("Para responder el checklist, primero se registra la recepción del anteproyecto aprobado. Mientras tanto, aquí está la lista completa."); ir_ing("Ir a la recepción", "ing_recepcion", "ing_ir_rec5"); st.markdown("##### ☑️ Checklist"); bloque_checklist("C"); st.stop()
            cos, costea = z_in["Cons"], puede_ing("costear"); por_co = {r["Codigo"]: r for r in cos}; cola = [(r, ps) for r in cos for ps in [I.pasos_cons(r, rol_actual, usuario_reg)] if ps and r["Estado"] not in ("Incorporada", "Descartada")]
            nombres_o = ["📊 Cómo va", "☑️ Checklist"] + (["➕ Registrar o corregir"] if puede_ing("proponer") else []) + (["✅ Validar e incorporar"] if puede_ing("revisar") else []) + ["🧾 Historial"]; to = dict(zip(nombres_o, st.tabs(nombres_o)))
            with to["☑️ Checklist"]: bloque_checklist("C")
            with to["📊 Cómo va"]:
                if not cos: st.info("Todavía no hay observaciones. Salen del «Checklist» o se registran al revisar en los planos qué será difícil, lento o riesgoso de construir.")
                else:
                    vivas = [r for r in cos if r["Estado"] != "Descartada"]; n_o = lambda e: sum(r["Estado"] == e for r in cos)
                    k = st.columns(5); k[0].metric("Observaciones", len(vivas), help="Sin contar las descartadas."); k[1].metric("Sin recomendación", n_o("Por resolver")); k[2].metric("Por validar", n_o("Por validar")); k[3].metric("Por incorporar", n_o("Validada"), help="La recomendación se validó y falta llevarla a los planos."); k[4].metric("Ya en los planos", n_o("Incorporada"))
                    a, b = st.columns([1.2, 1]); pt = I.por_tema(cos)
                    with a: render_grupos("🛠️ Por tema", [(x["Tema"], x["Grupos"], "") for x in sorted(pt, key=lambda x: -x["Total"]) if x["Total"]], I.GRUPOS_C, "Todavía no hay observaciones.", (lambda s: "Sin observaciones en: " + ", ".join(s) + "." if s else "")([x["Tema"] for x in pt if not x["Total"]]))
                    with b:
                        firmes = [r for r in vivas if r["Estado"] in ("Validada", "Incorporada")]; pl, ec = sum(int(D.num(r["Impacto_Plazo"])) for r in firmes), sum(D.num(r["Impacto_Economico"]) for r in firmes)
                        cuerpo_i = fila_grafico("Plazo", (f"{abs(pl)} días {'menos' if pl < 0 else 'más'}" if pl else "Sin cambio"), "Suma de lo validado, sin ver cuáles van en paralelo", "") + (fila_grafico("Costo", (f"S/ {abs(ec):,.0f} {'menos' if ec < 0 else 'más'}" if ec else "Sin dato"), "Referencia: no mueve el ratio por m²", "") if ve_montos else "")
                        tarjeta_grafico("⚖️ Efecto de lo ya validado", [], cuerpo_i)
                    f = st.columns(4); q_t = filtro(f[0], "Tema", "Todos", [x["Tema"] for x in pt if any(r["Tema"] == x["Tema"] for r in cos)], "co_t"); q_e = filtro(f[1], "Especialidad", "Todas", sorted({r["Especialidad"] for r in cos}, key=D.norm), "co_e"); q_s = filtro(f[2], "Estado", "Todos", [e for e in I.EST_CONS if n_o(e)], "co_s"); q_r = filtro(f[3], "Responsable", "Todos", sorted({r["Responsable"] for r in cos if r["Responsable"]}, key=D.norm), "co_r")
                    ver = [r for r in cos if q_t in ("Todos", r["Tema"]) and q_e in ("Todas", r["Especialidad"]) and q_s in ("Todos", r["Estado"]) and q_r in ("Todos", r["Responsable"])]
                    if not ver: st.caption("Nada con ese filtro.")
                    else:
                        df_o = pd.DataFrame([{"Estado": con_icono(r["Estado"]), "Código": r["Codigo"], "Tema": r["Tema"], "Especialidad": r["Especialidad"], "Elemento": r["Elemento"], "Problema": r["Problema"], "Recomendación": r["Recomendacion"], "Plazo (días)": int(D.num(r["Impacto_Plazo"])) or None, **({"Costo (S/)": D.num(r["Impacto_Economico"]) if r["Impacto_Economico"] else None} if ve_montos else {}), "Responsable": r["Responsable"], "Límite": I.f_corta(r["Limite"]), "Situación": r["Situacion"], "Validó": r["Valida_Tecnica"], "Enlace": r["Evidencia"] or None} for r in ver])
                        st.dataframe(df_o.style.format({"Plazo (días)": lambda x: "" if pd.isna(x) else f"{x:+g}", "Costo (S/)": lambda x: "" if pd.isna(x) else f"{x:+,.2f}"} if ve_montos else {"Plazo (días)": lambda x: "" if pd.isna(x) else f"{x:+g}"}), hide_index=True, use_container_width=True, placeholder="", column_config={"Problema": st.column_config.Column(width=230), "Recomendación": st.column_config.Column(width=250), "Plazo (días)": st.column_config.Column(help="Negativo: se gana tiempo."), "Costo (S/)": st.column_config.Column(help="Negativo: ahorra. Es referencia."), "Enlace": st.column_config.LinkColumn("Enlace", display_text="Abrir", width=80)})
                        boton_excel(df_o.assign(Estado=[r["Estado"] for r in ver]), "⬇️ Descargar informe de constructibilidad (Excel)", f"Constructibilidad_{D.norm(proy_op)}_{hoy_in}.xlsx", "Observaciones", "dl_ing_co", antes={"Resumen por tema": pd.DataFrame([{"Tema": x["Tema"], **dict(zip(I.GRUPOS_C, x["Grupos"])), "Total": x["Total"]} for x in pt])})
            if "➕ Registrar o corregir" in to:
                with to["➕ Registrar o corregir"]:
                    abiertas = [r["Codigo"] for r in cos if r["Pendiente"] and (puede_ing("planificar") or costea or I.mia(r, usuario_reg, nombre_actual))]
                    c_o = st.selectbox("Qué vas a registrar", ["Nueva observación"] + abiertas, format_func=lambda c: c if c == "Nueva observación" else f"Corregir {c} · {por_co[c]['Elemento']}", key=f"ing_co_{firma_in}"); nueva_o = c_o == "Nueva observación"
                    x = {} if nueva_o else st.session_state.setdefault("ing_base", {}).setdefault(f"co_{c_o}_{firma_in}", por_co[c_o]); q = lambda c: f"ing_cx_{c}_{c_o}_{firma_in}"
                    if x.get("Observacion"): st.warning(f"Lo observado: {x['Observacion']}", icon="✏️")
                    op_t, op_e, op_r = con_lista(list(I.TEMAS), [x.get("Tema")]), con_lista(esp_x, [x.get("Especialidad")]), con_lista(I.personas(t_in, proy_op), [x.get("Responsable")]); pos = lambda op, v: op.index(v) if v else None
                    c1, c2, c3 = st.columns(3); d_o = {"Tema": c1.selectbox("Tema", op_t, index=pos(op_t, x.get("Tema")), placeholder="Elige", key=q("te")), "Especialidad": c2.selectbox("Especialidad", op_e, index=pos(op_e, x.get("Especialidad")), placeholder="Elige", key=q("es")), "Elemento": c3.text_input("Elemento", value=x.get("Elemento", ""), key=q("el"), placeholder="Ej. Cisterna del sótano 3")}
                    c1, c2 = st.columns(2); d_o["Problema"] = c1.text_area("Qué problema tiene para construirse", value=x.get("Problema", ""), key=q("pr"), height=95, placeholder="Ej. no hay acceso para el equipo de bombeo con la losa cerrada"); d_o["Recomendacion"] = c2.text_area("Qué se recomienda", value=x.get("Recomendacion", ""), key=q("rc"), height=95, placeholder="Ej. dejar una abertura de montaje de 2 x 2 m en la losa del sótano 2")
                    c1, c2, c3 = st.columns(3); d_o["Responsable"] = c1.selectbox("Responsable", op_r, index=pos(op_r, x.get("Responsable")), placeholder="Quién la resuelve", key=q("re")); d_o["Limite"] = c2.date_input("Fecha límite", value=D.a_fecha(x.get("Limite")), key=q("li"), format="DD/MM/YYYY"); d_o["Evidencia"] = c3.text_input("Enlace de sustento", value=x.get("Evidencia", ""), key=q("ev"), placeholder="https:// …")
                    c1, c2, _ = st.columns(3); d_o["Impacto_Plazo"] = c1.number_input("Impacto en plazo (días)", value=int(D.num(x.get("Impacto_Plazo"))), step=1, key=q("pl"), help="Negativo si se gana tiempo.")
                    if costea: d_o["Impacto_Economico"] = c2.number_input("Impacto económico (S/)", value=D.num(x["Impacto_Economico"]) if x.get("Impacto_Economico") else None, step=100.0, key=q("ie"), placeholder="Sin dato", help="Positivo si cuesta más, negativo si ahorra. Es referencia y no mueve el ratio: si es un ahorro, regístralo también en «Ingeniería de valor».")
                    if st.button("Registrar observación" if nueva_o else "Guardar cambios", type="primary", key="btn_ing_co"): guardar_ing(lambda t: I.armar_constructibilidad(t, proy_op, d_o, usuario_reg, rol_actual, nombre_actual, None if nueva_o else c_o, x or None), "Observación registrada." if nueva_o else f"{c_o} guardada.")
            if "✅ Validar e incorporar" in to:
                with to["✅ Validar e incorporar"]:
                    def cuerpo_co(r):
                        st.markdown(f"**{r['Tema']}** · {r['Especialidad']}  \n**Problema:** {r['Problema']}  \n**Recomendación:** {r['Recomendacion'] or 'todavía no tiene'}" + (f"  \n**Observación:** {r['Observacion']}" if r["Observacion"] else ""))
                        st.caption(" · ".join(x for x in (f"Registró: {r['Registrado_Por']}", f"Responsable: {r['Responsable'] or 'sin asignar'}", f"Límite: {I.f_corta(r['Limite'])}" if r["Limite"] else "", r["Situacion"], f"Plazo: {int(D.num(r['Impacto_Plazo'])):+d} días" if D.num(r["Impacto_Plazo"]) else "", f"Costo: S/ {D.num(r['Impacto_Economico']):+,.2f}" if ve_montos and r["Impacto_Economico"] else "", f"[Sustento]({r['Evidencia']})" if r["Evidencia"] else "") if x))
                    dar_co = lambda t, c, paso, d_a: I.paso_cons(t, proy_op, c, paso, usuario_reg, rol_actual, d_a); hecho_co = {"validar": "validada", "devolver": "devuelta con observación", "incorporar": "ya está en los planos", "descartar": "descartada", "reabrir": "abierta otra vez"}
                    tit_co = lambda r: f"{con_icono(r['Estado'])} · {r['Codigo']} · {r['Elemento']} · {r['Tema']}" + (f" · {r['Situacion'].lower()}" if r["Situacion"].startswith("Ven") else "")
                    atender(sorted(cola, key=lambda e: (["Por validar", "Validada", "Por resolver"].index(e[0]["Estado"]), e[0]["Codigo"])), "co", tit_co, cuerpo_co, PASOS_CONS, dar_co, hecho_co, ("validar", "incorporar"))
                    fin_o = [(r, ["reabrir"]) for r in cos if r["Estado"] in ("Incorporada", "Descartada") and puede_ing("cerrar")]
                    if fin_o:
                        st.markdown("##### Terminadas"); atender(fin_o, "cof", tit_co, cuerpo_co, PASOS_CONS, dar_co, hecho_co, ())
            with to["🧾 Historial"]: tabla_historial([h for h in I.historial(t_in, proy_op) if h["Que"] == "Constructibilidad" or (h["Que"] == "Checklist" and h["Clave"].startswith("C-"))], "co")

        else:
            if not vig: st.info("Primero se registra la recepción del anteproyecto aprobado: sin esa línea base no se planifica la ingeniería."); ir_ing("Ir a la recepción", "ing_recepcion", "ing_ir_rec2"); st.stop()
            dirige, avanza, gente = puede_ing("planificar"), puede_ing("avanzar"), I.personas(t_in, proy_op)
            esperan = I.por_revisar(t_in, proy_op, hoy_in)
            tb = st.tabs(["🗓️ Cronograma", "🧭 Especialidades", "📐 Entregables", "🔁 Versiones y revisión", "🧾 Historial"])
            with tb[0]:
                if not ents: st.info("El cronograma aparece cuando se registren los entregables." if esps else "Empieza por la pestaña «Especialidades»: quién desarrolla cada una y para cuándo.")
                else:
                    f1, f2, f3 = st.columns(3)
                    q_e = f1.selectbox("Especialidad", ["Todas"] + [e["Especialidad"] for e in esps], key=f"ing_fe_{proy_op}"); q_r = f2.selectbox("Responsable", ["Todos"] + sorted({e["Responsable"] for e in ents if e["Responsable"]}, key=D.norm), key=f"ing_fr_{proy_op}"); q_s = f3.selectbox("Estado", ["Todos"] + I.GRUPOS, key=f"ing_fs_{proy_op}")
                    ver = [e for e in ents if q_e in ("Todas", e["Especialidad"]) and q_r in ("Todos", e["Responsable"]) and q_s in ("Todos", I.GRUPOS[e["Grupo"]])]
                    por_esp = (q_e, q_r, q_s) == ("Todas", "Todos", "Todos")
                    barras = [{**e, "Nombre": f"{e['Especialidad']} · {e['Avance']:.0f} %", "Grupo": 0 if e["Estado"] in I.LISTOS else (2 if e["Vencidos"] or e["Observados"] else (3 if e["Estado"] == "No iniciado" else 1))} for e in esps] if por_esp else [{**e, "Nombre": f"{e['Codigo']} · {e['Entregable']}"} for e in ver]
                    con_f = [b for b in barras if b["Comprometida"]]
                    if con_f: grafico_cronograma(con_f, hoy_in); st.caption(("Una barra por especialidad; en rojo, la que tiene algo vencido u observado. Elige una para ver sus entregables." if por_esp else "Cada barra va del inicio a la fecha comprometida.") + (" El rombo es la fecha de aprobación." if any(b["Fecha_Real"] for b in con_f) else "") + (f" {cuantos(len(barras) - len(con_f), 'fila')} sin fecha comprometida no se dibuja{'n' if len(barras) - len(con_f) != 1 else ''}." if len(con_f) < len(barras) else ""))
                    elif ver: st.info("Pon la fecha comprometida para ver el cronograma.")
                    if not ver: st.caption("Nada con ese filtro.")
                    else:
                        df_e = pd.DataFrame([{"Estado": con_icono("Vencido" if e["Vencido"] and e["Estado"] != "Observado" else e["Estado"]), "Código": e["Codigo"], "Entregable": e["Entregable"], "Especialidad": e["Especialidad"], "Responsable": e["Responsable"], "Versión": e["Version"], "Avance (%)": e["Avance"], "Comprometida": I.f_corta(e["Comprometida"]), "Aprobado el": I.f_corta(e["Fecha_Real"]), "Días tarde": e["Atraso"] if e["Atraso"] > 0 else None, "Movida (días)": e["Reprogramado"] or None, "Observación": e["Observacion"]} for e in ver])
                        st.dataframe(df_e, hide_index=True, use_container_width=True, placeholder="", column_config={"Movida (días)": st.column_config.NumberColumn(help="Cuánto cambió la fecha comprometida desde la primera que se dio."), "Avance (%)": st.column_config.NumberColumn(format="%.0f")})
                        boton_excel(df_e.assign(Estado=[e["Estado"] for e in ver]), "⬇️ Descargar entregables (Excel)", f"Entregables_{D.norm(proy_op)}_{hoy_in}.xlsx", "Entregables", "dl_ing")
            with tb[1]:
                cols_s = ["Id_Registro", "Especialidad", "Responsable", "Proyectista", "Inicio", "Comprometida", "Peso", "Estado", "Avance", "Observaciones"]
                base_s = st.session_state.setdefault("ing_base", {}).setdefault(f"esp_{firma_in}", esps or ([{"Especialidad": n, "Peso": 1.0, "Inicio": None, "Comprometida": None} for n in I.ESPECIALIDADES] if dirige else []))
                df_s = pd.DataFrame([{**{c: r.get(c) for c in cols_s}, "Estado": con_icono(r["Estado"]) if r.get("Estado") else None} for r in base_s], columns=cols_s)
                for c in cols_s: df_s[c] = pd.to_datetime(df_s[c]) if c in ("Inicio", "Comprometida") else df_s[c].astype("float64" if c in ("Peso", "Avance") else "string")
                cfg_s = {"Id_Registro": None, "Especialidad": st.column_config.TextColumn("Especialidad", width=175, pinned=True), "Responsable": lista_in("Responsable", con_lista(gente, [r.get("Responsable") for r in base_s]), 155, help="Quien responde por ella dentro de SEMBRA. Sale de la hoja de usuarios."), "Proyectista": st.column_config.TextColumn("Proyectista asignado", width=165), "Inicio": fecha_in("Inicio"), "Comprometida": fecha_in("Comprometida"), "Estado": st.column_config.TextColumn("Estado", width=125), "Avance": st.column_config.NumberColumn("Avance (%)", width=88, format="%.0f"), "Observaciones": st.column_config.TextColumn("Observaciones", width=220)}
                if dirige:
                    ed_s = a_filas(rejilla(df_s, {"Peso": ("Peso", "Cuánto pesa en el avance total frente a las demás. Con 1 en todas, valen lo mismo.", False, 65)}, key=f"ing_esp_{firma_in}", column_config=cfg_s, num_rows="dynamic", placeholder="", hide_index=True, use_container_width=True, disabled=["Estado", "Avance"]))
                    st.caption(("Es una propuesta: quita las que no apliquen y agrega las tuyas. " if not esps else "") + "El estado y el avance los calcula la app con los entregables de cada especialidad.")
                    if st.button("Guardar especialidades", type="primary", key="btn_ing_esp"): guardar_ing(lambda t: I.armar_especialidades(t, proy_op, ed_s, base_s if esps else []), "Especialidades guardadas.")
                elif esps: st.dataframe(df_s, hide_index=True, use_container_width=True, placeholder="", column_config=cfg_s)
                else: st.info("Todavía no se definen las especialidades de este proyecto.")
            with tb[2]:
                suyas = [e for e in esps if dirige or not avanza or any(I.es_suyo(x, esps, nombre_actual) for x in ents if x["Especialidad"] == e["Especialidad"])]
                if not esps: st.info("Primero define las especialidades en la pestaña anterior.")
                elif not suyas: st.info("No tienes entregables a tu cargo en este proyecto. Te los asigna quien planifica la ingeniería.")
                else:
                    q_n = st.selectbox("Especialidad", [e["Especialidad"] for e in suyas], format_func=lambda n: next(f"{n} · {e['Aprobados']} de {e['Entregables']} aprobados" if e["Entregables"] else f"{n} · sin entregables" for e in suyas if e["Especialidad"] == n), key=f"ing_en_{proy_op}")
                    esp_n = next(e for e in suyas if e["Especialidad"] == q_n); de_n = [e for e in ents if e["Especialidad"] == q_n and (dirige or not avanza or I.es_suyo(e, esps, nombre_actual))]
                    base_n = st.session_state.setdefault("ing_base", {}).setdefault(f"ent_{q_n}_{firma_in}", de_n or (I.propuesta(q_n, esp_n) if dirige else []))
                    cols_n = ["Codigo", "Entregable", "Responsable", "Inicio", "Comprometida", "Avance", "Estado", "Version", "Observacion"]
                    df_n = pd.DataFrame([{**{c: r.get(c) or None for c in cols_n}, "Avance": r.get("Avance"), "Estado": con_icono(r["Estado"]) if r.get("Estado") else None} for r in base_n], columns=cols_n)
                    for c in cols_n: df_n[c] = pd.to_datetime(df_n[c]) if c in ("Inicio", "Comprometida") else df_n[c].astype("float64" if c == "Avance" else "string")
                    cfg_n = {"Codigo": st.column_config.TextColumn("Código", width=75, pinned=True), "Entregable": st.column_config.TextColumn("Entregable", width=260, pinned=True), "Responsable": lista_in("Responsable", con_lista(gente, [r.get("Responsable") for r in base_n]), 150), "Inicio": fecha_in("Inicio"), "Comprometida": fecha_in("Comprometida"), "Estado": st.column_config.TextColumn("Estado", width=125, help="Lo pone la app según el avance y la revisión de cada versión."), "Version": st.column_config.TextColumn("Versión", width=80), "Observacion": st.column_config.TextColumn("Lo observado", width=220)}
                    if avanza:
                        ed_n = a_filas(rejilla(df_n, {"Avance": ("Avance (%)", "De 0 a 99. El 100 % lo pone la aprobación.", False, 112)}, key=f"ing_ent_{q_n}_{firma_in}", column_config=cfg_n, num_rows="dynamic" if dirige else "fixed", placeholder="", hide_index=True, use_container_width=True, disabled=["Codigo", "Estado", "Version", "Observacion"] + ([] if dirige else ["Entregable", "Responsable", "Inicio", "Comprometida"])))
                        if dirige and not de_n: st.caption("Es una propuesta con lo típico de la especialidad: ajústala y guárdala. Mientras no la guardes, no existe.")
                        else: st.caption("El avance va de 0 a 99 %. Cuando esté listo, envía la versión en la pestaña «Versiones y revisión»: al aprobarse, cuenta 100 %.")
                        _, _, avi_n = I.armar_entregables(t_in, proy_op, q_n, ed_n, base_n if de_n else [], rol_actual, nombre_actual)
                        for x in avi_n: st.warning(x, icon="⚠️")
                        if st.button("Guardar entregables" if dirige else "Guardar mi avance", type="primary", key="btn_ing_ent"): guardar_ing(lambda t: (lambda r: (r[0], r[1], []))(I.armar_entregables(t, proy_op, q_n, ed_n, base_n if de_n else [], rol_actual, nombre_actual)), f"Entregables de {q_n} guardados." if dirige else "Avance guardado.")
                    elif de_n: st.dataframe(df_n, hide_index=True, use_container_width=True, placeholder="", column_config={**cfg_n, "Avance": st.column_config.NumberColumn("Avance (%)", format="%.0f")})
                    else: st.info("Esta especialidad todavía no tiene entregables.")
            with tb[3]:
                nom_e = {e["Codigo"]: f"{e['Codigo']} · {e['Entregable']}" for e in ents}
                if not ents: st.info("Aquí se envían y revisan las versiones cuando existan los entregables.")
                else:
                    if puede_ing("revisar"):
                        st.markdown(f"#### Esperan revisión ({len(esperan)})")
                        if not esperan: st.success("No hay versiones por revisar.")
                        for v in esperan:
                            with st.expander(f"🟣 {v['Codigo']} · {v['Entregable']} · {v['Version']} · {cuantos(v['Dias'], 'día')}", expanded=len(esperan) == 1):
                                st.markdown(f"{v['Especialidad']} · la envió **{v['Enviado_Por']}** el {I.f_corta(v['Fecha'])}" + (f" · {v['Comentario']}" if v["Comentario"] else ""))
                                if v["Enlace"]: st.link_button("Abrir el archivo", v["Enlace"])
                                else: st.caption("Se envió sin enlace al archivo.")
                                com_v = st.text_area("Observación", key=f"ing_rv_{v['Id_Registro']}_{n_reg}", height=80, placeholder="Obligatoria si la devuelves. Ej. falta el corte por la rampa del sótano 2")
                                b1, b2, _ = st.columns([1, 1, 2])
                                for col, dec, tit in ((b1, True, "Aprobar"), (b2, False, "Devolver con observación")):
                                    if col.button(tit, key=f"ing_rb{int(dec)}_{v['Id_Registro']}", type="primary" if dec else "secondary", use_container_width=True): guardar_ing(lambda t, v=v, dec=dec: I.revisar_version(t, proy_op, v["Codigo"], v["Version"], dec, com_v, usuario_reg, rol_actual), f"{v['Codigo']} {v['Version']} {'aprobada' if dec else 'devuelta con observación'}.")
                    env = [e for e in ents if e["Estado"] != "Cerrado" and (dirige or (avanza and I.es_suyo(e, esps, nombre_actual)))]
                    if env:
                        st.markdown("#### Enviar una versión")
                        c_v = st.selectbox("Entregable", [e["Codigo"] for e in env], index=None, format_func=nom_e.get, placeholder="Elige o escribe para buscar", key=f"ing_vc_{firma_in}")
                        if c_v:
                            vs, e_v = I.versiones(t_in, proy_op, c_v), next(e for e in env if e["Codigo"] == c_v)
                            if e_v["Estado"] == "Observado": st.warning(f"Lo observado: {e_v['Observacion']}", icon="✏️")
                            if e_v["Estado"] == "Aprobado": st.warning("Este entregable ya está aprobado. Si envías otra versión, vuelve a revisión hasta que se apruebe.", icon="⚠️")
                            c1, c2, c3 = st.columns([1, 1, 3])
                            d_v = {"Version": c1.text_input("Versión", value=I.sugerir_version(vs), key=f"ing_vv_{c_v}_{firma_in}"), "Fecha": c2.date_input("Fecha de entrega", value=hoy_in, max_value=hoy_in, key=f"ing_vf_{c_v}_{firma_in}", format="DD/MM/YYYY"), "Enlace": c3.text_input("Enlace al archivo", key=f"ing_vl_{c_v}_{firma_in}", placeholder="https:// … plano o carpeta en la nube")}
                            d_v["Comentario"] = st.text_input("Qué cambia en esta versión (opcional)", key=f"ing_vm_{c_v}_{firma_in}")
                            if st.button("Enviar a revisión", type="primary", key="btn_ing_ver"): guardar_ing(lambda t: I.enviar_version(t, proy_op, c_v, d_v, usuario_reg, rol_actual, nombre_actual), f"{c_v} {d_v['Version'].strip()} enviada a revisión.")
                    todas_v = [v for v in I.versiones(t_in, proy_op) if v["Codigo"] in nom_e]
                    if todas_v:
                        st.markdown("#### Versiones enviadas")
                        st.dataframe(pd.DataFrame([{"Estado": con_icono(v["Estado"]), "Entregable": nom_e[v["Codigo"]], "Versión": v["Version"], "Entregada el": I.f_corta(v["Fecha"]), "Archivo": v["Enlace"] or None, "Envió": v["Enviado_Por"], "Revisó": v["Revisado_Por"], "Revisada el": I.f_corta(v["Fecha_Revision"]), "Observación": v["Observacion"], "Qué cambió": v["Comentario"]} for v in sorted(todas_v, key=lambda v: (v["Fecha"], v["_Fila"]), reverse=True)]), hide_index=True, use_container_width=True, placeholder="", column_config={"Archivo": st.column_config.LinkColumn("Archivo", display_text="Abrir")})
                        st.caption("Vale solo la versión aprobada. Las reemplazadas quedan como antecedente.")
                    listos = [e["Codigo"] for e in ents if e["Estado"] == "Aprobado"]
                    if puede_ing("cerrar") and listos:
                        with st.expander(f"🔒 Cerrar entregables aprobados ({len(listos)})"):
                            st.caption("Cierra lo que ya no se va a tocar: después no se aceptan más versiones.")
                            c_c = st.multiselect("Entregables", listos, format_func=nom_e.get, key=f"ing_cc_{firma_in}", placeholder="Elige uno o varios")
                            if st.button("Cerrar los elegidos", key="btn_ing_cerrar", disabled=not c_c): guardar_ing(lambda t: I.cerrar(t, proy_op, c_c, rol_actual), f"{cuantos(len(c_c), 'entregable')} cerrado{'s' if len(c_c) != 1 else ''}.")
            with tb[4]:
                tabla_historial(I.historial(t_in, proy_op), "plan")

    # ---------------- OFICINA TÉCNICA: VALORIZACIONES DE SC ----------------
    elif pagina == "ot_valorizaciones":
        st.markdown("### 💼 Valorizaciones de SC")
        if not (es_ot or es_residencia or rol_norm == "administracion"): st.error("⛔ Esta pantalla es de Oficina Técnica, el Residente, Administración y la PMO."); st.stop()
        proy_op = resolver_proyecto()
        t_ot, regla_o = leer_tablas(libro, tuple(D.HOJAS_TABLERO)), D.quien_valida(D.usuarios(leer_tablas(libro, ("Usuarios_Roles",))["Usuarios_Roles"]))
        cts, nom_ct = D.contratos_sc(t_ot, proy_op), lambda k: nombre_contrato(cts[k])
        nombres_t = ["📋 Resumen por SC"] + (["🧮 Valorizar"] if es_ot else []) + ["🗂️ Valorizaciones hechas"]
        tb = dict(zip(nombres_t, st.tabs(nombres_t)))
        with tb["📋 Resumen por SC"]:
            av_sc, _ = D.resumen_sc(t_ot, proy_op)
            sin_ct = [] if av_sc.empty else [s for s in dict.fromkeys(av_sc["SC"]) if s != D.SIN_SC and D.norm(s) not in {D.norm(c["SC"]) for c in cts.values()}]
            if not cts: st.info("Todavía no hay contratos de SC en esta obra." + (" Regístralos en «Contratos de SC»." if es_ot else " Los registra Oficina Técnica."))
            else:
                falta_v = D.ejecutado_sin_valorizar(t_ot, proy_op)
                k1, k2, k3, k4 = st.columns(4); suma = lambda c: sum(x[c] for x in cts.values())
                k1.metric("Contratado vigente", f"S/ {suma('Vigente'):,.0f}"); k2.metric(f"Valorizado ({suma('Valorizado') / suma('Vigente') * 100 if suma('Vigente') else 0:.1f} %)", f"S/ {suma('Valorizado'):,.0f}")
                k3.metric("Ejecutado sin valorizar", f"S/ {sum(falta_v.values()):,.0f}"); k4.metric("Fondo de garantía retenido", f"S/ {suma('Fondo_Retenido'):,.0f}")
                g1, g2 = st.columns(2)
                with g1: render_estado_contratos(D.estado_contratos(t_ot, proy_op))
                with g2:
                    con_pu = [k for k, x in cts.items() if x["Partidas"]]
                    k_g = st.selectbox("Contrato del gráfico", [""] + con_pu, format_func=lambda k: nom_ct(k) if k else "Todos los contratos", key=f"gr_ct_{proy_op}", label_visibility="collapsed") if len(con_pu) > 1 else ""
                    grafico_valorizado(D.curva_valorizado(t_ot, proy_op, k_g or None))
                mostrar_alm(pd.DataFrame([{**{c: x[c] for c in ("SC", "Contrato", "Vigente", "Valorizado", "Avance_Pct")}, "Falta": falta_v[k], **{c: x[c] for c in ("Saldo", "Por_Aprobar", "Por_Amortizar", "Fondo_Retenido")}, "Material": D.material_por_descontar(t_ot, proy_op, x["SC"]), "N_Val": x["N_Val"], "Alcance": x["Alcance"]} for k, x in cts.items()]), NOMBRES_VAL)
                st.caption("Vigente = contrato + adicionales − deductivos aprobados. Valorizado suma solo lo aprobado por la PMO. «Ejecutado sin valorizar» es avance aprobado que todavía no entró en ninguna valorización. Todo sin IGV.")
            if sin_ct: st.warning(f"Con avance y sin contrato registrado: {', '.join(sin_ct)}.")

        if es_ot:
            with tb["🧮 Valorizar"]:
                if not cts: st.info("Primero registra el contrato y sus precios en «Contratos de SC».")
                else:
                    v1, v2, v3 = st.columns([2.6, 1, 0.8])
                    k_v = v1.selectbox("Contrato", list(cts), format_func=nom_ct, key=f"va_ct_{proy_op}")
                    corte_v, c_v = v2.date_input("Corte", value=D.hoy(), max_value=D.hoy(), key="va_corte"), cts[k_v]
                    vivas = [v for v in D.valorizaciones(t_ot, proy_op) if D.norm(v.get("Contrato")) == k_v and v["_Estado"].lower() not in ("rechazado", "anulado")]
                    abierta_v = next((v for v in vivas if v["_Estado"].lower() in ("pendiente", "observado")), None)
                    v3.text_input("Valorización N°", value=str(abierta_v["Numero"] if abierta_v else max([v["Numero"] for v in vivas], default=0) + 1), disabled=True)
                    lin, sin_p = D.lineas_valorizar(t_ot, proy_op, k_v, corte_v)
                    if sin_p: st.warning(f"{c_v['SC']} tiene avance en partidas sin precio en su contrato: {'; '.join(sin_p[:6])}{'…' if len(sin_p) > 6 else ''}. Agrégalas en «Contratos de SC».")
                    if abierta_v:
                        st.info(f"La valorización N° {abierta_v['Numero']} de {c_v['SC']} (corte {abierta_v['Corte']:%d/%m/%Y}, S/ {abierta_v['Bruto']:,.2f}) " + (f"está observada: «{abierta_v.get('Comentario_Validacion') or 'sin comentario'}». Anúlala en «Mis tareas» y vuelve a prepararla aquí." if abierta_v["_Estado"].lower() == "observado" else "espera la aprobación de la PMO. Cuando se cierre podrás preparar la siguiente."))
                    elif lin.empty: st.info("Este contrato no tiene avance aprobado a esa fecha." if c_v["Partidas"] else "A este contrato le faltan sus partidas y precios. Ponlos en «Contratos de SC».")
                    else:
                        for a in D.avisos_previo(c_v, lin)[:5] + D.avisos_compartidas(c_v, lin)[:3]: st.warning(a)
                        if (lin["Por_Validar"] > 0).any(): st.info(f"⏳ {cuantos(int((lin['Por_Validar'] > 0).sum()), 'partida')} con metrado que el Residente todavía no valida. Entrará en la siguiente.")
                        cols_v = ["Item", "Partida"] + (["Etapa"] if (lin["Etapa"] != "").any() else []) + ["Unidad", "Ejecutado", "Ya_Valorizado", "A_Valorizar", "PU", "Contratado"]
                        vis_v = lin.assign(Item=[i.removeprefix(D.PROPIA) for i in lin["Item"]], Ejecutado=pd.to_numeric(lin["Ejecutado"]), Etapa=[f"{w:g} % · {e}" if e else "" for e, w in zip(lin["Etapa"], lin["Peso_Pct"])])
                        ed_v = rejilla(vis_v[cols_v], {"A_Valorizar": ("A valorizar ✏️", "Sale lo que campo reportó y falta valorizar. En las partidas propias del SC puedes poner más, hasta lo contratado: al aprobarse suma al avance.", True, 115)}, key=f"va_ed_{proy_op}_{k_v}_{corte_v}_{n_reg}", hide_index=True, use_container_width=True, placeholder="", disabled=[c for c in cols_v if c != "A_Valorizar"],
                                       column_config={"Item": st.column_config.TextColumn("Ítem", width=70), "Partida": st.column_config.TextColumn(width=200), "Etapa": st.column_config.TextColumn("Peso y etapa", width=165), "Unidad": st.column_config.TextColumn("Und", width=45), **{c: st.column_config.NumberColumn(n, format="accounting", width=95) for c, n in (("Contratado", "Contratado"), ("Ejecutado", "Ejecutado"), ("Ya_Valorizado", "Ya valorizado"), ("PU", "P.U. (S/)"))}})
                        filas_v = [{**f, "A_Valorizar": a} for f, a in zip(lin.to_dict(orient="records"), ed_v["A_Valorizar"])]
                        if any(p["Propia"] and not p["Por_Avance"] and p["PU"] > 0 for p in c_v["Partidas"].values()): st.caption("Las partidas sin «Ejecutado» no se miden con el avance de obra: escribe tú lo que toca valorizar.")
                        if any(i.startswith(f"{D.TIPOS_LOG['Adicional']}-") for i in lin["Item"]): st.caption("Los adicionales se valorizan por parte: 1 es todo el adicional, 0.5 la mitad.")
                        disp_v = D.material_por_descontar(t_ot, proy_op, c_v["SC"], corte_v)
                        d1, d2, d3 = st.columns([1, 1, 2])
                        mat_v = d1.number_input("Material por descontar (S/)", min_value=0.0, value=float(disp_v), key=f"va_mat_{k_v}_{corte_v}_{n_reg}", help="Lo que almacén le entregó con «se le descuenta» y todavía no se le descontó.")
                        otr_v, mot_v = d2.number_input("Otros descuentos (S/)", min_value=0.0, value=0.0, key=f"va_otr_{k_v}_{n_reg}"), d3.text_input("Motivo de otros descuentos", key=f"va_mot_{k_v}_{n_reg}", placeholder="Ej. multa de SSOMA, reparación a su cargo")
                        com_v = st.text_input("Comentario (opcional)", key=f"va_com_{k_v}_{n_reg}")
                        monto_f = lambda f: round(D.num(f["A_Valorizar"]) * f["PU"] * f["Peso_Pct"] / 100, 2)
                        igv_v = D.num(D.parametros(t_ot, proy_op)["IGV_PCT"]); q = D.calcular_valorizacion(c_v, sum(monto_f(f) for f in filas_v), mat_v, otr_v, igv_v)
                        _, err_v, avi_v = D.armar_valorizacion(t_ot, proy_op, k_v, corte_v, filas_v, mat_v, otr_v, mot_v)
                        m1, m2 = st.columns([1.15, 1])
                        with m1:
                            st.markdown("#### Cuenta de la valorización")
                            cuenta = [("Valorizado", q["Bruto"]), (f"Amortización del adelanto ({c_v['Adelanto_Pct']:g} %)", -q["Amortizacion"]), ("Material entregado por SEMBRA", -q["Materiales"]), ("Otros descuentos", -q["Otros"]), (f"IGV ({igv_v:g} %)", q["IGV"]), ("Total a facturar", q["Base"] + q["IGV"]), (f"Fondo de garantía ({c_v['Fondo_Pct']:g} %, {'sin' if c_v.get('Fondo_Sin_IGV') else 'con'} IGV)", -q["Fondo"]), ("Neto a pagar", q["Neto"])]
                            st.dataframe(pd.DataFrame([{"Concepto": a, "Monto (S/)": b} for a, b in cuenta if b or a in ("Valorizado", "Neto a pagar")]).style.format({"Monto (S/)": "{:,.2f}"}).apply(lambda r: ["font-weight:700;background-color:#e3f1ee"] * 2 if r["Concepto"] == "Neto a pagar" else [""] * 2, axis=1), use_container_width=True, hide_index=True)
                        with m2:
                            st.markdown("#### Cómo queda el contrato")
                            tot_v = c_v["Valorizado"] + q["Bruto"]
                            st.dataframe(pd.DataFrame([{"Concepto": a, "Monto (S/)": b} for a, b in (("Contrato vigente", c_v["Vigente"]), ("Valorizado hasta la anterior", c_v["Valorizado"]), ("Valorizado con esta", tot_v), ("Saldo", c_v["Vigente"] - tot_v))]).style.format({"Monto (S/)": "{:,.2f}"}), use_container_width=True, hide_index=True)
                            if c_v["Vigente"] > 0: st.progress(min(1.0, max(0.0, tot_v / c_v["Vigente"])), text=f"{tot_v / c_v['Vigente'] * 100:.1f} % del contrato")
                        with st.expander("Ver el monto de cada partida"): mostrar_alm(pd.DataFrame([{**{c: f[c] for c in ("Item", "Partida", "Etapa", "Unidad", "A_Valorizar", "PU")}, "Item": f["Item"].removeprefix(D.PROPIA), "Monto": monto_f(f)} for f in filas_v if D.num(f["A_Valorizar"]) > 0], columns=["Item", "Partida", "Etapa", "Unidad", "A_Valorizar", "PU", "Monto"]), NOMBRES_VAL)
                        for a in avi_v: st.warning(a)
                        ya_ap = es_pmo and st.checkbox("Ya se aprobó y se facturó antes de usar la app", key=f"va_ya_{k_v}_{n_reg}", help="Para cargar las valorizaciones anteriores del contrato. Entra aprobada, sin pasar por la conformidad del Residente, y queda escrito en su historial.")
                        if st.button("Registrar como aprobada" if ya_ap else "Enviar a aprobación", type="primary", key="btn_va"):
                            # Se vuelve a leer, por si algo cambió mientras se preparaba.
                            reg_v, err_v, _ = D.armar_valorizacion(leer_tablas(libro, tuple(D.HOJAS_TABLERO), frescas=("SC_Valorizaciones", "SC_Contratos", "SC_Precios", "RS_Campo")), proy_op, k_v, corte_v, filas_v, mat_v, otr_v, mot_v, com_v)
                            if not err_v and ya_ap:
                                nota_ = "Aprobada y facturada antes de usar la app"
                                agregar_registro(libro, "SC_Valorizaciones", {**registro_aprobado(reg_v, usuario_reg), "Comentario_Validacion": nota_, "Historial": D.sumar_historial({}, "Registrada ya aprobada", usuario_reg, nota_)})
                                terminar(f"✅ Valorización N° {reg_v['Numero']} de {reg_v['Subcontratista']} registrada como ya aprobada: S/ {reg_v['Bruto']:,.2f}, neto a pagar S/ {reg_v['Neto']:,.2f}.")
                            elif not err_v:
                                agregar_registro(libro, "SC_Valorizaciones", registro_nuevo(reg_v, usuario_reg))
                                terminar(f"✅ Valorización N° {reg_v['Numero']} de {reg_v['Subcontratista']} enviada: S/ {reg_v['Bruto']:,.2f}, neto a pagar S/ {reg_v['Neto']:,.2f}. {'Primero le da conformidad el Residente y después la aprueba la PMO' if regla_o('SC_Valorizaciones', usuario_reg, proy_op) == 'residencia' else 'La aprueba la PMO'}.")
                        for e in err_v: (st.info if e.startswith("No hay nada") else st.error)(e)

        with tb["🗂️ Valorizaciones hechas"]:
            hechas = sorted(D.valorizaciones(t_ot, proy_op), key=lambda v: (str(v["Corte"] or ""), v["_Fila"]), reverse=True)
            if not hechas: st.info("Todavía no hay valorizaciones en esta obra.")
            else:
                def paso_v(v):  # en qué va: conformidad del Residente, aprobación de la PMO o ya cerrada
                    if v["_Estado"].lower() != "pendiente": return v["_Estado"]
                    return "Falta la conformidad del Residente" if regla_o("SC_Valorizaciones", v.get("Registrado_Por"), proy_op, D.conforme(v)) == "residencia" else "Falta que la PMO la apruebe"
                mostrar_alm(pd.DataFrame([{"Estado": f"{ICONO_VAL.get(v['_Estado'].lower(), '⚪')} {paso_v(v)}", "SC": v.get("Subcontratista"), "Contrato": v.get("Contrato"), "N_Val": v["Numero"], "Corte": f"{v['Corte']:%d/%m/%Y}" if v["Corte"] else "", **{c: v[c] for c in ("Bruto", "Amortizacion", "Materiales", "Otros", "IGV", "Fondo", "Neto")}, "Conforme": f"✅ {str(v.get('Fecha_Conforme'))[:10]} · {v['Conforme_Por']}" if D.conforme(v) else "", "Comentario_Validacion": v.get("Comentario_Validacion")} for v in hechas]), {**NOMBRES_VAL, "N_Val": "N°"})
                por_h = {v["_Fila"]: v for v in hechas}
                v_h = por_h[st.selectbox("Ver el detalle de", list(por_h), format_func=lambda n: f"{por_h[n].get('Subcontratista')} · {por_h[n].get('Contrato')} · N° {por_h[n]['Numero']} ({por_h[n]['_Estado'].lower()})", key=f"vh_{proy_op}_{n_reg}")]
                mostrar_alm(detalle_valorizacion(v_h), NOMBRES_VAL)
                if v_h["_Estado"].lower() in ("anulado", "rechazado"): st.caption("Esta valorización no cuenta: su metrado volvió a quedar por valorizar.")
                else: st.download_button("⬇️ Descargar para firmar (Excel)" if v_h["_Estado"].lower() in D.APROBADOS else "⬇️ Descargar borrador (Excel), falta aprobar", data=D.excel_valorizacion(t_ot, proy_op, v_h), file_name=f"Valorizacion_{v_h['Numero']}_{D.norm(v_h.get('Subcontratista'))}_{D.norm(proy_op)}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="dl_val")

    # ---------------- OFICINA TÉCNICA: ADICIONALES, DEDUCTIVOS, ÓRDENES DE CAMBIO Y RFI ----------------
    elif pagina == "ot_log":
        st.markdown("### 📒 Adicionales, deductivos, órdenes de cambio y RFI")
        puede_reg = es_ot or es_residencia
        if not (puede_reg or rol_norm == "proyectos"): st.error("⛔ Esta pantalla es de Oficina Técnica, el Residente, Proyectos y la PMO."); st.stop()
        proy_op = resolver_proyecto()
        t_ot = leer_tablas(libro, tuple(D.HOJAS_TABLERO)); lg = D.log_ot(t_ot, proy_op); z = D.resumen_log(lg)
        rfi_ab = [r for r in lg if r["Tipo"] == "RFI" and r["Estado"] in ("Abierto", "Vencido")]
        nombres_t = ["📊 Estado", "📋 Log"] + (["✍️ Registrar"] if puede_reg else []) + [f"💬 Responder RFI ({len(rfi_ab)})"]
        tb = st.tabs(nombres_t)
        with tb[0]:
            k = st.columns(5 if ve_montos else 2)
            if ve_montos:
                k[0].metric("Adicionales aprobados", f"S/ {z['Adicionales']:,.0f}"); k[1].metric("Deductivos aprobados", f"S/ {z['Deductivos']:,.0f}"); k[2].metric(f"En evaluación ({z['N_Evaluacion']})", f"S/ {z['En_Evaluacion']:,.0f}")
            k[-2].metric("Órdenes de cambio", z["OC"]); k[-1].metric("RFI sin responder" + (f" ({cuantos(z['RFI_Vencidos'], 'vencido')})" if z["RFI_Vencidos"] else ""), z["RFI_Abiertos"])
            if not lg: st.info("Todavía no hay nada registrado en esta obra.")
            else: dibujar_log(D.graficos_ot(t_ot, proy_op), ve_montos)
        with tb[1]:
            if not lg: st.info("Todavía no hay nada registrado en esta obra.")
            else:
                l1, l2, l3 = st.columns([3.1, 1.2, 1.3], vertical_alignment="bottom")
                tipo_l = l1.radio("Ver", ["Todos"] + list(D.TIPOS_LOG), horizontal=True, key="lg_tipo")
                solo_l, busca_l = l2.checkbox("Solo lo que falta cerrar", key="lg_ab"), D.norm(l3.text_input("Buscar", key="lg_b", placeholder="Asunto, SC o número"))
                ver = [r for r in lg if tipo_l in ("Todos", r["Tipo"]) and (not solo_l or r["Estado"] in ("En evaluación", "Observado", "Abierto", "Vencido")) and busca_l in D.norm(f"{r['Numero']} {r['Asunto']} {r['SC']} {r['Dirigido_A']}")]
                rfi_l, cam_l = any(r["Tipo"] == "RFI" for r in ver), any(r["Tipo"] != "RFI" for r in ver)
                f_l = lambda f: f"{f:%d/%m/%Y}" if f else ""
                df_l = pd.DataFrame([{"Estado": f"{ICONO_LOG.get(r['Estado'], '⚪')} {r['Estado']}", "Numero": r["Numero"], "Fecha": f_l(r["Fecha"]), "Asunto": r["Asunto"], "SC": r["SC"], **({"Monto": (-r["Monto"] if r["Tipo"] == "Deductivo" else r["Monto"]) if r["Monto"] else float("nan"), "Plazo_Dias": r["Plazo_Dias"] or float("nan")} if cam_l and ve_montos else {}),
                                      **({"Dirigido_A": r["Dirigido_A"], "Fecha_Limite": f_l(r["Fecha_Limite"]), "Dias": r["Dias"] if r["Dias"] is not None else float("nan"), "Respuesta": r["Respuesta"]} if rfi_l else {}), "Origen": r["Origen"], "Item": r["Item"], "Subfase": r["Subfase"], "Documento": r["Documento"], "Comentario": r["Comentario"]} for r in ver])
                if df_l.empty: st.caption("Nada con ese filtro.")
                else:
                    mostrar_alm(df_l, NOMBRES_LOG)
                    buf_l = io.BytesIO()
                    with pd.ExcelWriter(buf_l, engine="openpyxl") as writer:
                        df_l.assign(Estado=[r["Estado"] for r in ver]).rename(columns=NOMBRES_LOG).to_excel(writer, index=False, sheet_name="Log")
                        for col_x in writer.sheets["Log"].columns: writer.sheets["Log"].column_dimensions[col_x[0].column_letter].width = min(50, max(len(str(c.value if c.value is not None else "")) for c in col_x) + 3)
                    st.download_button("⬇️ Descargar log (Excel)", data=buf_l.getvalue(), file_name=f"Log_{D.norm(proy_op)}_{D.hoy()}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="dl_log")
                st.caption(("Los montos van sin IGV. Un adicional o deductivo aprobado cambia el monto de su contrato; la orden de cambio solo deja constancia y su costo entra con el adicional o deductivo que genere. " if ve_montos else "") + (f"Los RFI se responden en {z['Dias_Respuesta']:g} días en promedio. " if z["Dias_Respuesta"] is not None else "") + ("Lo que empieza con PP viene del control de cambios del presupuesto." if any(r["Origen"] == "Formato PP" for r in ver) else ""))
        if puede_reg:
            with tb[2]:
                tp = st.radio("¿Qué vas a registrar?", list(D.TIPOS_LOG), horizontal=True, key=f"lr_t_{n_reg}")
                es_rfi, cts, part_l = tp == "RFI", D.contratos_sc(t_ot, proy_op), D.nombres_partidas(t_ot, proy_op)
                r1, r2, r3 = st.columns([1, 1, 2])
                fec_l = r1.date_input("Fecha", value=D.hoy(), max_value=D.hoy(), key=f"lr_f_{n_reg}"); r2.text_input("Número", value=D.siguiente_log(t_ot, proy_op, tp), disabled=True)
                ori_l = r3.selectbox("Viene de (opcional)", [r["Numero"] for r in lg if r["_Fila"]], index=None, format_func=lambda n: f"{n} · {next(r['Asunto'] for r in lg if r['Numero'] == n)[:60]}", placeholder="Ej. el RFI que lo originó", key=f"lr_o_{tp}_{n_reg}")
                asu_l = st.text_input("Consulta" if es_rfi else "Asunto", key=f"lr_a_{tp}_{n_reg}", placeholder={"RFI": "Ej. ¿Qué nivel tiene la losa del sótano 2 en el eje C?", "Orden de cambio": "Ej. cambiar porcelanato 60×60 por 60×120 en lobby", "Deductivo": "Ej. se retira el tarrajeo del cuarto de bombas"}.get(tp, "Ej. muro adicional en el eje 4, piso 3"))
                if es_rfi:
                    s1, s2 = st.columns([2, 1])
                    dir_l = s1.selectbox("¿Quién tiene que responder?", DESTINOS_RFI, index=None, placeholder="Elige o escribe", accept_new_options=True, key=f"lr_d_{n_reg}")
                    lim_l, mon_l, pla_l = s2.date_input("Se necesita la respuesta el", value=fec_l + timedelta(days=D.DIAS_RFI), min_value=fec_l, key=f"lr_l_{fec_l}_{n_reg}"), 0.0, 0
                else:
                    s1, s2 = st.columns(2); dir_l, lim_l = "", None
                    mon_l = s1.number_input("Monto sin IGV (S/)" if tp != "Orden de cambio" else "Monto estimado sin IGV (S/), si lo hay", min_value=0.0, value=0.0, key=f"lr_m_{tp}_{n_reg}")
                    pla_l = s2.number_input("Días de plazo que cambia (opcional)", min_value=0, value=0, key=f"lr_p_{tp}_{n_reg}")
                u1, u2 = st.columns(2)
                con_l = u1.selectbox("Contrato de SC" + ("" if tp in ("Adicional", "Deductivo") else " (opcional)"), list(cts), index=None, format_func=lambda k: f"{cts[k]['SC']} · {cts[k]['Contrato']}", placeholder="Sin contrato", key=f"lr_c_{tp}_{n_reg}")
                par_l = u2.selectbox("Partida (opcional)", list(part_l), index=None, format_func=lambda i: f"{i} · {part_l[i]}", placeholder="Elige o escribe para buscar", key=f"lr_i_{tp}_{n_reg}")
                w1, w2 = st.columns(2)
                doc_l, com_l = w1.text_input("Documento o enlace (opcional)", key=f"lr_doc_{tp}_{n_reg}", placeholder="Ej. carta 045, plano E-12"), w2.text_input("Comentario (opcional)", key=f"lr_com_{tp}_{n_reg}")
                if tp in ("Adicional", "Deductivo"):
                    if con_l: st.caption(f"Si se aprueba, el contrato {cts[con_l]['Contrato']} pasa de S/ {cts[con_l]['Vigente']:,.2f} a S/ {cts[con_l]['Vigente'] + (mon_l if tp == 'Adicional' else -mon_l):,.2f}.")
                    else: st.caption("Sin contrato queda en el log, pero no cambia el monto de ningún SC.")
                if st.button("Registrar", type="primary", key="btn_lg"):
                    reg_l, err_l = D.armar_log(leer_tablas(libro, tuple(D.HOJAS_TABLERO), frescas=("Log_OT",)), proy_op, {"Tipo": tp, "Fecha": fec_l, "Asunto": asu_l, "Contrato": con_l, "Item": par_l, "Monto": mon_l, "Plazo_Dias": pla_l, "Dirigido_A": dir_l, "Fecha_Limite": lim_l, "Origen": ori_l, "Documento": doc_l, "Comentario": com_l})
                    if err_l:
                        for e in err_l: st.error(e)
                    else:
                        agregar_registro(libro, "Log_OT", {**registro_nuevo(reg_l, usuario_reg), **({"Estado_Validacion": "Aprobado"} if es_rfi else {})})  # un RFI es una consulta: no se aprueba, se responde
                        terminar(f"✅ {reg_l['Numero']} registrado. " + (f"Lo responde {reg_l['Dirigido_A']} hasta el {lim_l:%d/%m/%Y}." if es_rfi else "La PMO lo aprueba."))
        with tb[-1]:
            if not rfi_ab: st.success("No hay RFI sin responder.")
            crudos = {r["_Fila"]: r for r in registros_de(t_ot, "Log_OT")}
            for r in sorted(rfi_ab, key=lambda r: (r["Fecha_Limite"] or date.max, r["_Fila"])):
                with st.expander(f"{ICONO_LOG[r['Estado']]} {r['Numero']} · {r['Asunto']}", expanded=len(rfi_ab) == 1):
                    st.markdown(f"Para **{r['Dirigido_A']}** · se necesita el {r['Fecha_Limite']:%d/%m/%Y} · lleva {cuantos(r['Dias'], 'día')}" + (f" · partida {r['Item']}" if r["Item"] else "") + (f" · {r['Documento']}" if r["Documento"] else "") if r["Fecha_Limite"] else f"Para **{r['Dirigido_A']}** · lleva {cuantos(r['Dias'] or 0, 'día')}")
                    if r["Comentario"]: st.caption(r["Comentario"])
                    y1, y2 = st.columns([3, 1])
                    res_r, dia_r = y1.text_area("Respuesta", key=f"rf_r_{r['_Fila']}_{n_reg}", height=80), y2.date_input("Fecha de respuesta", value=D.hoy(), min_value=r["Fecha"] or D.hoy(), max_value=D.hoy(), key=f"rf_f_{r['_Fila']}_{n_reg}")
                    b1, b2, _ = st.columns([1, 1, 2])
                    ok_r, an_r = b1.button("Guardar respuesta", key=f"rf_b_{r['_Fila']}", type="primary", use_container_width=True), puede_reg and b2.button("Anular este RFI", key=f"rf_x_{r['_Fila']}", use_container_width=True)
                    if ok_r and not res_r.strip(): st.warning("Escribe la respuesta.")
                    elif ok_r or an_r:
                        reg_r = crudos[r["_Fila"]]
                        try: cambiar_registros(libro, "Log_OT", [(reg_r, {"Estado_Validacion": "Anulado" if an_r else reg_r["Estado_Validacion"], **({} if an_r else {"Respuesta": res_r.strip(), "Fecha_Respuesta": str(dia_r)}), "Historial": D.sumar_historial(reg_r, "Anulado" if an_r else "Respondido", usuario_reg)})])
                        except ValueError as e: st.error(str(e))
                        else: terminar(f"✅ {r['Numero']} {'anulado' if an_r else 'respondido'}.")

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
        mostrar_faltantes(t_fc, proy_op, tb_fc, D.hoy(), "Caja")
        f1_, f3_, f2_ = st.tabs(["📊 Cobros contra gastos", "⚙️ Venta y plazos", "💰 Registrar caja"])
        MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"]
        nm = lambda m_: f"{MES[int(m_[5:7]) - 1]}-{m_[2:4]}"
        with f1_:
            if not fl: st.info("Esta obra no tiene meta ni línea base cargadas: no se puede proyectar su caja.")
            else:
                if k.get("venta"): st.markdown(f"Venta de S/ {k['venta']:,.0f} sin IGV, que se cobra **{D.texto_cobro(p_obra)}**. Se cambia en «Venta y plazos».")
                else: st.warning("Esta obra todavía no tiene venta: por eso solo se ve lo que sale. Ponla en «Venta y plazos», con su plazo de cobro, y aquí se contrasta con el gasto.")
                for a in [x for x in tb_fc["avisos"] if x.startswith(k["nombre"] + ":") and "flujo de caja" in x]: st.caption("⚠️ " + a)
                mostrar_vista(libro, proy_op, D.hoy(), "caja", 1500)
                orden = [c_ for c_ in D.CONCEPTOS_CAJA if any(x["concepto"] == c_ for x in dt)]
                val = {(x["concepto"], x["mes"]): x["monto"] for x in dt}
                tabla_f = [{"Concepto": c_, **{nm(x["mes"]): val.get((c_, x["mes"]), 0.0) for x in fl}, "Total": sum(val.get((c_, x["mes"]), 0.0) for x in fl)} for c_ in orden]
                for etq, q in (("FLUJO DEL MES", "flujo"), ("SALDO ACUMULADO", "saldo")): tabla_f.append({"Concepto": etq, **{nm(x["mes"]): x[q] for x in fl}, "Total": sum(x["flujo"] for x in fl) if q == "flujo" else fl[-1]["saldo"]})
                df_fl = pd.DataFrame(tabla_f)
                st.markdown("#### Mes a mes, por concepto (S/)")
                st.dataframe(df_fl.style.format({c_: lambda v: f"{round(v):,}" for c_ in df_fl.columns if c_ != "Concepto"}), use_container_width=True, hide_index=True, column_config={"Concepto": st.column_config.TextColumn("Concepto", pinned=True)}, height=52 + 35 * len(df_fl))
                st.caption("Hasta el mes actual se usa la caja registrada o, si no hay, el costo aprobado en su fecha de pago. Después, lo que falta gastar según la línea base y los plazos de pago, a precio de contrato o de compra cuando ya lo hay y a precio meta en lo demás. Los imprevistos del RO no entran a la caja hasta que ocurren. El almacén se paga al comprar, no al usar. A los SC se les paga su adelanto al firmar, se les descuenta en cada valorización y el fondo de garantía se les devuelve al final. Compras, subcontratos y gastos generales llevan IGV; la planilla no.")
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
            pn, nv, kk = lambda q: D.num(p_obra[q]), {}, lambda q: f"cj_{q}_{proy_op}_{n_reg}"
            venta_v, _, _, venta_de = D.venta_obra(t_fc, proy_op); meta_v = D.num(k.get("meta_original"))
            st.markdown("#### 1. Cuánto es la venta")
            if not meta_v: st.info("Primero carga el presupuesto meta de esta obra.")
            elif venta_de == "Presupuesto de venta": st.success(f"S/ {venta_v:,.2f} sin IGV. Sale del presupuesto de venta por subfase que cargaste; aquí no se cambia.")
            else:
                a = st.columns([1.5, 1.2, 1.2, 1.2])
                como = a[0].radio("Cómo la defines", ["Monto", "Margen esperado"], index=1 if venta_de == "Margen esperado" else 0, key=kk("como"), help="Sirve mientras no haya presupuesto de venta por subfase. Cuando lo cargues, ese manda.")
                if como == "Monto": nv["VENTA_TOTAL"], nv["VENTA_MARGEN_PCT"] = a[1].number_input("Venta sin IGV (S/)", min_value=0.0, value=pn("VENTA_TOTAL"), step=10000.0, key=kk("vt")), ""
                else: nv["VENTA_TOTAL"], nv["VENTA_MARGEN_PCT"] = "", a[1].number_input("Margen esperado (% de la venta)", 0.0, 80.0, pn("VENTA_MARGEN_PCT"), 1.0, key=kk("vm"))
                v_n = nv["VENTA_TOTAL"] or (meta_v / (1 - nv["VENTA_MARGEN_PCT"] / 100) if nv["VENTA_MARGEN_PCT"] else 0.0)
                a[2].metric("Venta sin IGV", f"S/ {v_n:,.0f}" if v_n else "—"); a[3].metric("Margen contra la meta", f"{(v_n - meta_v) / v_n * 100:.1f} %" if v_n else "—", f"S/ {v_n - meta_v:,.0f}" if v_n else None, delta_color="normal")
                if v_n and v_n < meta_v: st.warning(f"Esa venta es menor que la meta (S/ {meta_v:,.0f}): la obra saldría con pérdida.")
            st.markdown("#### 2. A qué plazo se cobra")
            formas = ["Todo en un plazo", "En dos partes", "Con factoring"]
            fo = st.radio("Forma de cobro de cada valorización mensual", formas, index=2 if D.es_si(p_obra["FACTORING"]) else (1 if 0 < pn("TRAMO1_PCT") < 100 else 0), horizontal=True, key=kk("forma"))
            nv["FACTORING"], a = "SÍ" if fo == formas[2] else "NO", st.columns(4)
            if fo == formas[1]:
                nv["TRAMO1_PCT"] = a[0].number_input("Primera parte (%)", 1.0, 99.0, pn("TRAMO1_PCT") if 0 < pn("TRAMO1_PCT") < 100 else 50.0, 5.0, key=kk("t1p"))
                nv["TRAMO1_DIAS"], nv["TRAMO2_DIAS"] = a[1].number_input("Se cobra a (días)", 0, 180, int(pn("TRAMO1_DIAS")), 5, key=kk("t1d")), a[2].number_input("El resto, a (días)", 0, 180, int(pn("TRAMO2_DIAS")), 5, key=kk("t2d"))
            else:
                nv["TRAMO1_PCT"] = 100
                nv["TRAMO1_DIAS"] = a[0].number_input("Se cobra a (días)" if fo == formas[0] else "Plazo que asume el factoring (días)", 0, 180, int(pn("TRAMO1_DIAS")), 5, key=kk("t1d"), help="Días desde el fin de mes de la valorización hasta que el dinero entra. 0 es al contado.")
                if fo == formas[2]: nv["FACTORING_COSTO"] = a[1].number_input("Costo del factoring (% al mes)", 0.0, 10.0, pn("FACTORING_COSTO"), 0.1, key=kk("fac"))
            a = st.columns(4)
            nv["ADELANTO_PCT"], f_adel = a[0].number_input("Adelanto (% de la venta)", 0.0, 50.0, pn("ADELANTO_PCT"), 1.0, key=kk("ad")), a[1].date_input("Fecha del adelanto", value=D.a_fecha(p_obra["FECHA_ADELANTO"]), key=kk("fad"), help="Vacío: al inicio de la obra.")
            st.caption(f"Cada valorización mensual se cobra **{D.texto_cobro({**p_obra, **nv})}**" + (f", después de descontar el adelanto de {nv['ADELANTO_PCT']:g} %." if nv["ADELANTO_PCT"] else ". Sin adelanto."))
            st.markdown("#### 3. A qué plazo se paga")
            a = st.columns(4)
            nv["DIAS_MAT"], nv["DIAS_SC"], nv["DIAS_GG"], nv["CAJA_INICIAL"] = a[0].number_input("Materiales (días)", 0, 180, int(pn("DIAS_MAT")), 5, key=kk("dm")), a[1].number_input("Subcontratos y equipos (días)", 0, 180, int(pn("DIAS_SC")), 5, key=kk("ds")), a[2].number_input("Gastos generales (días)", 0, 180, int(pn("DIAS_GG")), 5, key=kk("dg")), a[3].number_input("Caja inicial (S/)", value=pn("CAJA_INICIAL"), step=1000.0, key=kk("ci"))
            st.caption("La planilla se paga el mismo mes. El adelanto y el fondo de garantía de cada SC salen de su contrato.")
            with st.expander(f"Garantía {pn('GARANTIA_PCT'):g} %, detracción {pn('DETRACCION_PCT'):g} % y carta de fiel cumplimiento {pn('FIEL_PCT'):g} %"):
                st.caption("Son los valores del formato FC-001. Si en esta obra no aplican, ponlos en 0.")
                a = st.columns(3)
                nv["GARANTIA_PCT"], nv["GARANTIA_MESES"], nv["DETRACCION_PCT"] = a[0].number_input("Fondo de garantía que nos retienen (%)", 0.0, 20.0, pn("GARANTIA_PCT"), 1.0, key=kk("gp")), a[1].number_input("Meses para devolver los fondos", 0, 24, int(pn("GARANTIA_MESES")), 1, key=kk("gm"), help="Vale para el fondo que nos retienen y para el que les retenemos a los SC."), a[2].number_input("Detracción (%)", 0.0, 15.0, pn("DETRACCION_PCT"), 1.0, key=kk("det"))
                a = st.columns(3)
                nv["FIEL_PCT"], nv["GARANTIA_FIANZA"] = a[0].number_input("Carta de fiel cumplimiento (%)", 0.0, 30.0, pn("FIEL_PCT"), 1.0, key=kk("fie")), "SÍ" if a[1].checkbox("Cambiar el fondo de garantía por carta fianza", value=D.es_si(p_obra["GARANTIA_FIANZA"]), key=kk("gf")) else "NO"
            if st.button("Guardar venta y plazos", type="primary", key="btn_venta_plazos"):
                guardar_parametros(libro, proy_op, {**nv, "FECHA_ADELANTO": str(f_adel) if f_adel else ""}, usuario_reg)
                terminar("✅ Venta y plazos guardados. La caja y el RO ya los usan.")
    # ---------------- LOGÍSTICA: REPORTES ----------------
    elif pagina == "log_reportes":
        st.markdown("### 📑 Reportes y Exportación (CSV / Excel)")
        proy_op = proyecto_global if proyecto_global in lista_todos_proyectos else st.selectbox("Proyecto", lista_todos_proyectos or ["Obra General"], index=idx_obra, key="rep_proy_sel")
        t_rep = sin_precio_meta(leer_tablas(libro, tuple(D.HOJAS_TABLERO + ["CS_Recepciones", "Pedidos_Material"])))
        REPORTES = {"1. Meta y costo real por fase": lambda: calcular_ro_fases(libro, proy_op), "2. Requerimientos y Compras (CS)": lambda: D.del_proyecto(t_rep["CS_Compras"], proy_op), "3. Inventario y Stock Valorizado": lambda: D.tabla_stock(t_rep, proy_op), "4. Movimientos / Kardex": lambda: D.del_proyecto(t_rep["CS_Movimientos"], proy_op),
                    "5. Ingresos con diferencias": lambda: (lambda x: x if x.empty else x[D.columna(x, "Conformidad").astype(str).str.strip().isin(["Faltó", "Sobró", "Dañado"])])(D.del_proyecto(t_rep["CS_Movimientos"], proy_op)), "6. Insumos del presupuesto": lambda: D.del_proyecto(t_rep["Insumos_Proyecto"], proy_op), "7. Plan de compras": lambda: D.del_proyecto(t_rep["Plan_Compras"], proy_op), "8. Paquetes de subcontratos": lambda: D.del_proyecto(t_rep["Paquetes_SC"], proy_op)}
        REPORTES["9. Pedidos de material"] = lambda: D.pedidos(t_rep, proy_op).drop(columns=["_Fila"], errors="ignore")
        if not D.del_proyecto(t_rep["CS_Recepciones"], proy_op).empty: REPORTES["R. Recepciones anteriores"] = lambda: D.del_proyecto(t_rep["CS_Recepciones"], proy_op)
        if not ve_montos: REPORTES = {k: f for k, f in REPORTES.items() if k[:2] not in ("1.", "8.")}  # son montos de la meta
        tipo_reporte = st.selectbox("Selecciona el reporte a descargar", list(REPORTES))
        df_exp = REPORTES[tipo_reporte]()
        if not ve_montos: df_exp = df_exp.drop(columns=["Monto_Presupuestado", "Ppto_Unitario_Base", "Ppto_Base", "Meta_Unidad", "Meta_Total", "Meta"], errors="ignore")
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
                            if not ws.row_values(1): escribir(ws, "append_row", encabezados)
                            escribir(ws, "append_rows", [[str(row.get(c, "")) if pd.notna(row.get(c, "")) else "" for c in encabezados] for _, row in df_subido.iterrows()])
                            filas_proc = len(df_subido)
                        agregar_registro(libro, "ETL_Logs", {"Fecha_Hora": D.ahora().strftime("%Y-%m-%d %H:%M:%S"), "Usuario": email_actual or nombre_actual, "Hoja": hoja_destino, "Modo": modo, "Filas": filas_proc, "Estado": "OK"})
                        st.success(f"✅ Carga completada: {filas_proc} filas en `{hoja_destino}`.")
                    except Exception as e: st.error(f"Error procesando archivo: {e}")
        df_logs = leer_tabla(libro, "ETL_Logs")
        if not df_logs.empty:
            st.markdown("#### Bitácora reciente de cargas")
            st.dataframe(df_logs.tail(15), use_container_width=True)

except Exception as e:
    if D.codigo_error(e) == 429: st.error("Google está recibiendo demasiadas consultas en este momento. Espera un minuto y vuelve a intentarlo. Si estabas guardando, revisa primero si tu registro ya aparece.")
    else: st.error(f"Error crítico en la app: {e}")
