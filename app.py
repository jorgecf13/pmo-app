import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date
import plotly.express as px
import plotly.graph_objects as go

# Configuración de página
st.set_page_config(page_title="INTEGRA PMO System", layout="wide", page_icon="🏗️")

# --- INYECCIÓN DE CSS PERSONALIZADO (Mantenemos el look and feel del HTML) ---
def local_css():
    st.markdown("""
    <style>
        .stApp { background-color: #f4f6f9; }
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        .stButton>button { background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        .stTabs [data-baseweb="tab-list"] { gap: 24px; background-color: white; padding: 10px 20px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .stTabs [data-baseweb="tab"] { height: 50px; white-space: pre-wrap; font-weight: 600; color: #03303A; }
        .stTabs [aria-selected="true"] { background-color: #e6f4f1; color: #4FB2A3 !important; border-bottom: 3px solid #4FB2A3; }
        .metric-card { background-color: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); border-left: 5px solid #4FB2A3; }
    </style>
    """, unsafe_allow_html=True)
local_css()

# --- CONEXIÓN A GOOGLE SHEETS ---
@st.cache_resource
def conectar_google():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    )
    gc = gspread.authorize(creds)
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

try:
    libro = conectar_google()
    
    # Cargar Maestros Globales
    df_proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
    lista_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else ["Sin Proyectos"]

    # =========================================================================
    # BARRA LATERAL: SELECTOR GLOBAL Y MENÚ JERÁRQUICO
    # =========================================================================
    try:
        st.sidebar.image("Logotipo INTEGRA.png", use_column_width=True)
    except:
        st.sidebar.title("🏗️ INTEGRA")

    st.sidebar.markdown("---")
    
    # SELECTOR GLOBAL DE PROYECTO
    st.sidebar.subheader("🌐 Proyecto Activo")
    proyecto_global = st.sidebar.selectbox("Selecciona la Obra:", lista_proyectos)
    
    st.sidebar.markdown("---")
    
    # MENÚ DE MÓDULOS
    st.sidebar.subheader("Menú Principal")
    
    # Usamos un diccionario para organizar los módulos y submenús
    opciones_menu = {
        "1. PMO - Tablero Ejecutivo": "pmo_tablero",
        "2. Planeamiento": {
            "Cronograma y Curvas S": "plan_cronograma",
            "Seguimiento Semanal (RS)": "plan_rs"
        },
        "3. Last Planner": {
            "Programación 4 Semanas": "lp_prog",
            "Reporte de Campo (PPC y Causas)": "lp_ppc",
            "Restricciones": "lp_restricciones"
        },
        "4. Costos": {
            "Presupuestos (Base vs Meta)": "cost_presupuestos",
            "Resultado Operativo (RO)": "cost_ro",
            "Flujo de Caja": "cost_flujo"
        },
        "5. Contratos": {
            "Subcontratos": "cont_subcontratos",
            "Control de Cambios": "cont_cambios"
        },
        "6. Almacén": {
            "Kardex Valorizado": "alm_kardex"
        },
        "7. BIM": "bim_modelo",
        "8. Administración": "admin" # Para cargar itemizados, etc.
    }

    # Creamos la navegación. Si es un diccionario, muestra un submenú (radio button expandido)
    modulo_seleccionado = None
    for titulo, valor in opciones_menu.items():
        if isinstance(valor, dict):
            with st.sidebar.expander(titulo):
                sub_opcion = st.radio("", list(valor.keys()), key=titulo)
                modulo_seleccionado = valor[sub_opcion]
        else:
            if st.sidebar.button(titulo, use_container_width=True):
                modulo_seleccionado = valor

    st.sidebar.markdown("---")
    st.sidebar.caption("INTEGRA Consultoría & Construcción")
    st.sidebar.caption("Sistema de Control PMO v2.0")

    # =========================================================================
    # LÓGICA DE RENDERIZADO DE MÓDULOS
    # =========================================================================
    
    # --- 1. TABLERO EJECUTIVO (Basado en tu HTML) ---
    if modulo_seleccionado == "pmo_tablero":
        st.markdown(f"""
        <div style="background-color:#03303A; padding:20px; border-radius:10px; color:white; margin-bottom:20px; border-bottom: 4px solid #4FB2A3;">
            <h1 style="margin:0; font-family: Georgia, serif; font-weight: 400;">Tablero Ejecutivo PMO</h1>
            <p style="margin:5px 0 0 0; color:#51D6C5;">Proyecto: {proyecto_global}</p>
        </div>
        """, unsafe_allow_html=True)
        
        # KPIs Superiores (Simulados para el ejemplo)
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("CPI del Proyecto", "0.98", "-0.02", delta_color="inverse")
        col2.metric("SPI del Proyecto", "0.94", "-0.05", delta_color="inverse")
        col3.metric("PPC Semanal", "71%", "-4%", delta_color="inverse")
        col4.metric("Margen R.O.", "-0,4 pt", "-1.2 pt", delta_color="inverse")
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        tab_resumen, tab_curva, tab_pareto = st.tabs(["📊 Resumen de Cartera", "📈 Curva S (EVM)", "📉 Pareto de Causas"])
        
        with tab_resumen:
            st.subheader("Semáforo de Proyectos")
            # Simulación del gráfico de burbujas de tu HTML
            df_burbujas = pd.DataFrame({
                'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
                'SPI': [0.93, 0.87, 0.98, 0.96],
                'CPI': [0.97, 0.99, 1.01, 0.94],
                'Presupuesto': [19000, 22300, 14100, 28500],
                'Estado': ['Ámbar', 'Rojo', 'Verde', 'Rojo']
            })
            fig = px.scatter(df_burbujas, x='SPI', y='CPI', size='Presupuesto', color='Estado', hover_name='Proyecto', text='Proyecto',
                             color_discrete_map={'Verde': '#2e8b57', 'Ámbar': '#c98a00', 'Rojo': '#c0392b'}, size_max=50)
            fig.add_vline(x=1.0, line_dash="dash", line_color="gray")
            fig.add_hline(y=1.0, line_dash="dash", line_color="gray")
            st.plotly_chart(fig, use_container_width=True)

        with tab_curva:
            st.subheader("Curva S de Avance")
            st.info("Aquí iría el gráfico de área con el Planificado vs Ganado vs Costo Real.")
            # Aquí conectarías con la lógica real

        with tab_pareto:
            st.subheader("Pareto de No Cumplimiento")
            st.info("Aquí iría el gráfico de barras y línea acumulada de causas (Materiales, Clima, etc.).")

    # --- 2. PLANEAMIENTO ---
    elif modulo_seleccionado == "plan_cronograma":
        st.header(f"📅 Cronograma y Curvas S - {proyecto_global}")
        st.write("Aquí se cargaría el cronograma de MS Project/Primavera y se generaría la Curva S.")
        # Simulamos una curva S bonita
        fechas = pd.date_range(start="2026-01-01", periods=10, freq="M")
        df_curva = pd.DataFrame({"Fecha": fechas, "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100], "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]})
        fig = px.line(df_curva, x="Fecha", y=["Planificado", "Real"], title="Curva S - Avance Físico")
        fig.update_traces(line=dict(width=4))
        st.plotly_chart(fig, use_container_width=True)

    elif modulo_seleccionado == "plan_rs":
        st.header(f"📝 Seguimiento de Avance (Reporte Semanal) - {proyecto_global}")
        st.write("Formulario para registrar metrados ejecutados en obra.")
        st.info("El formulario de RS que ya teníamos implementado iría aquí.")

    # --- 3. LAST PLANNER ---
    elif modulo_seleccionado == "lp_prog":
        st.header(f"📅 Programación 4 Semanas - {proyecto_global}")
        st.write("Planificación intermedia (Lookahead).")
        st.info("Aquí se seleccionan las partidas a ejecutar en las próximas 4 semanas.")

    elif modulo_seleccionado == "lp_ppc":
        st.header(f"✅ PPC y Causas de Incumplimiento - {proyecto_global}")
        st.write("Análisis del Porcentaje de Plan Cumplido.")
        # Simulación de Pareto
        df_causas = pd.DataFrame({'Causa': ['Materiales', 'Mano de obra', 'Frente no liberado', 'Diseño', 'Clima'], 'Frecuencia': [15, 10, 8, 5, 2]})
        fig = px.bar(df_causas, x='Causa', y='Frecuencia', title="Pareto de Causas")
        st.plotly_chart(fig, use_container_width=True)

    elif modulo_seleccionado == "lp_restricciones":
        st.header(f"🚧 Gestión de Restricciones - {proyecto_global}")
        st.write("Registro de restricciones logísticas, de diseño o de equipos antes de programar.")

    # --- 4. COSTOS ---
    elif modulo_seleccionado == "cost_presupuestos":
        st.header(f"💰 Presupuestos - {proyecto_global}")
        st.write("Comparativa entre el Presupuesto Base (Venta) y el Presupuesto Meta.")

    elif modulo_seleccionado == "cost_ro":
        st.header(f"📊 Resultado Operativo (RO) - {proyecto_global}")
        st.write("Análisis de rentabilidad y márgenes.")
        st.info("Aquí iría el gráfico de cascada (Waterfall) que muestra cómo el Margen G4 se convierte en el Margen Proyectado.")

    elif modulo_seleccionado == "cost_flujo":
        st.header(f"💸 Flujo de Caja - {proyecto_global}")
        st.write("Proyección de ingresos y egresos, y exposición máxima de caja.")

    # --- 5. CONTRATOS ---
    elif modulo_seleccionado == "cont_subcontratos":
        st.header(f"📄 Subcontratos - {proyecto_global}")
        st.write("Control de valorizaciones de subcontratistas.")

    elif modulo_seleccionado == "cont_cambios":
        st.header(f"🔄 Control de Cambios - {proyecto_global}")
        st.write("Registro de adicionales y deductivos.")

    # --- 6. ALMACÉN ---
    elif modulo_seleccionado == "alm_kardex":
        st.header(f"📦 Kardex Valorizado - {proyecto_global}")
        st.write("Control de ingresos y salidas de materiales, valorizado a costo real.")

    # --- 7. BIM ---
    elif modulo_seleccionado == "bim_modelo":
        st.header(f"🏢 Modelo BIM 4D - {proyecto_global}")
        st.write("Visualización del modelo federado y avance físico por nivel/sector.")
        st.warning("La integración de un visor 3D (como Autodesk APS o Three.js) requiere un componente personalizado en Streamlit.")

    # --- 8. ADMINISTRACIÓN ---
    elif modulo_seleccionado == "admin":
        st.header("⚙️ Administración del Sistema")
        st.write("Carga de Itemizados, Maestros de Proyectos y configuración de usuarios.")
        st.info("La Carga Masiva de Excel que ya teníamos iría aquí.")

    # Si no se ha seleccionado nada (por el flujo de los botones)
    if modulo_seleccionado is None:
        st.info("👈 Por favor, selecciona un módulo en el menú lateral para comenzar.")

except Exception as e:
    st.error(f"Error de conexión: {e}")
    st.info("Revisa que las pestañas existan en Google Sheets.")
