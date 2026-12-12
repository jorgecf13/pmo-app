import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date
import plotly.express as px
import plotly.graph_objects as go

# Configuración de página
st.set_page_config(page_title="INTEGRA PMO System", layout="wide", page_icon="🏗️")

# --- INYECCIÓN DE CSS PERSONALIZADO ---
def local_css():
    st.markdown("""
    <style>
        /* Fondo general */
        .stApp { background-color: #f4f6f9; }
        
        /* Barra lateral */
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        /* ARREGLO: Selector de proyectos en la barra lateral (Texto oscuro sobre fondo blanco) */
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important;
            color: #03303A !important;
            border-radius: 6px;
            font-weight: 600;
        }
        
        /* Botones generales */
        .stButton>button { 
            background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; transition: 0.3s;
        }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        
        /* Estilo para los botones dentro de los expanders (submenús) */
        [data-testid="stSidebar"] div[data-testid="stExpander"] button {
            width: 100%;
            text-align: left;
            background-color: transparent;
            color: #C9D6D8 !important;
            border: none;
            border-bottom: 1px solid #1a4a55;
            border-radius: 0;
            padding: 8px 10px;
            font-weight: normal;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] button:hover {
            background-color: #4FB2A3;
            color: white !important;
        }

        /* Pestañas */
        .stTabs [data-baseweb="tab-list"] { gap: 24px; background-color: white; padding: 10px 20px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .stTabs [data-baseweb="tab"] { height: 50px; white-space: pre-wrap; font-weight: 600; color: #03303A; }
        .stTabs [aria-selected="true"] { background-color: #e6f4f1; color: #4FB2A3 !important; border-bottom: 3px solid #4FB2A3; }
        
        /* Hero Section (Mensaje de Bienvenida) */
        .hero-container {
            background: linear-gradient(135deg, #03303A 0%, #0B2D35 100%);
            color: white;
            padding: 40px;
            border-radius: 15px;
            margin-bottom: 30px;
            box-shadow: 0 10px 20px rgba(0,0,0,0.15);
            position: relative;
            overflow: hidden;
        }
        .hero-container::before {
            content: "🏗️";
            position: absolute;
            font-size: 180px;
            opacity: 0.05;
            top: -30px;
            right: 20px;
        }
        .hero-container h1 { margin: 0; font-size: 2.8rem; font-family: 'Georgia', serif; font-weight: 400; }
        .hero-container p { margin: 10px 0 0 0; font-size: 1.2rem; color: #51D6C5; }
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
    lista_proyectos = ["🌐 Todos los Proyectos"] + (df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else [])

    # --- INICIALIZACIÓN DEL ESTADO DE NAVEGACIÓN ---
    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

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
    st.sidebar.subheader("Menú Principal")
    
    # Botón Home
    if st.sidebar.button("🏠 Inicio / Portafolio", use_container_width=True):
        st.session_state.pagina_actual = "Home"

    # Función auxiliar para crear botones de menú
    def menu_boton(label, key, target_page):
        if st.button(label, key=key, use_container_width=True):
            st.session_state.pagina_actual = target_page

    # Módulos (Expanders)
    with st.sidebar.expander("📅 Planeamiento"):
        menu_boton("Cronograma y Curvas S", "btn_cron", "plan_cronograma")
        menu_boton("Seguimiento Semanal (RS)", "btn_rs", "plan_rs")

    with st.sidebar.expander("✅ Last Planner"):
        menu_boton("Programación 4 Semanas", "btn_prog", "lp_prog")
        menu_boton("Reporte de Campo (PPC)", "btn_ppc", "lp_ppc")
        menu_boton("Restricciones", "btn_rest", "lp_restricciones")
        menu_boton("Productividad (ISP)", "btn_isp", "lp_isp")

    with st.sidebar.expander("💰 Costos"):
        menu_boton("Presupuestos", "btn_pres", "cost_presupuestos")
        menu_boton("Resultado Operativo (RO)", "btn_ro", "cost_ro")
        menu_boton("Flujo de Caja", "btn_flujo", "cost_flujo")

    with st.sidebar.expander("📄 Contratos"):
        menu_boton("Subcontratos", "btn_sub", "cont_subcontratos")
        menu_boton("Control de Cambios", "btn_camb", "cont_cambios")

    with st.sidebar.expander("📦 Almacén"):
        menu_boton("Kardex Valorizado", "btn_kardex", "alm_kardex")

    with st.sidebar.expander("⚙️ Administración"):
        menu_boton("Carga Masiva de Itemizado", "btn_carga", "admin_carga")

    st.sidebar.markdown("---")
    st.sidebar.caption("INTEGRA Consultoría & Construcción")

    # =========================================================================
    # LÓGICA DE RENDERIZADO DE MÓDULOS
    # =========================================================================
    
    pagina = st.session_state.pagina_actual

    # --- VISTA: HOME / TABLERO DE PORTAFOLIO (Sin proyecto seleccionado) ---
    if pagina == "Home":
        # Mensaje de Bienvenida Temático
        st.markdown(f"""
        <div class="hero-container">
            <h1>Bienvenido al Sistema PMO</h1>
            <p>Plataforma Integral de Control de Proyectos - INTEGRA</p>
        </div>
        """, unsafe_allow_html=True)
        
        st.subheader("Resumen del Portafolio Global")
        st.write("A continuación se muestra el estado de todas las obras. Seleccione un proyecto en el menú lateral para ver los detalles específicos.")
        
        # KPIs Globales
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Proyectos Activos", len(lista_proyectos) - 1)
        col2.metric("CPI Promedio", "0.98", "-0.02", delta_color="inverse")
        col3.metric("SPI Promedio", "0.94", "-0.05", delta_color="inverse")
        col4.metric("PPC Global", "71%", "-4%", delta_color="inverse")

        st.markdown("<br>", unsafe_allow_html=True)
        
        # Gráfico de Semáforo Global
        tab_resumen, tab_curva = st.tabs(["📊 Semáforo de Proyectos", "📈 Curva S Global"])
        
        with tab_resumen:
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
            fig.update_traces(textposition='top center')
            st.plotly_chart(fig, use_container_width=True)

    # --- VISTA: CRONOGRAMA ---
    elif pagina == "plan_cronograma":
        if proyecto_global == "🌐 Todos los Proyectos":
            st.warning("⚠️ Selecciona un proyecto específico en el menú lateral para ver su cronograma.")
        else:
            st.header(f"📅 Cronograma y Curvas S - {proyecto_global}")
            fechas = pd.date_range(start="2026-01-01", periods=10, freq="M")
            df_curva = pd.DataFrame({"Fecha": fechas, "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100], "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]})
            fig = px.line(df_curva, x="Fecha", y=["Planificado", "Real"], title="Curva S - Avance Físico")
            fig.update_traces(line=dict(width=4))
            st.plotly_chart(fig, use_container_width=True)

    # --- VISTA: SEGUIMIENTO SEMANAL (RS) ---
    elif pagina == "plan_rs":
        st.header(f"📝 Seguimiento de Avance (RS) - {proyecto_global}")
        st.info("Formulario de Reporte Semanal que ya teníamos implementado iría aquí.")
        
    # --- VISTA: KARDEX (Ejemplo de módulo seleccionado) ---
    elif pagina == "alm_kardex":
        st.header(f"📦 Kardex Valorizado - {proyecto_global}")
        st.write("Control de ingresos y salidas de materiales, valorizado a costo real.")
        st.info("Aquí iría la tabla interactiva con el Kardex.")

    # --- OTRAS VISTAS (Placeholders) ---
    elif pagina == "lp_ppc":
        st.header(f"✅ PPC y Causas - {proyecto_global}")
        st.info("Análisis del Porcentaje de Plan Cumplido y Pareto.")

    elif pagina == "cost_ro":
        st.header(f"📊 Resultado Operativo (RO) - {proyecto_global}")
        st.info("Análisis de rentabilidad y márgenes con Gráfico de Cascada (Waterfall).")

    elif pagina == "admin_carga":
        st.header("⚙️ Carga Masiva de Itemizado")
        st.info("Aquí iría el uploader de Excel que hicimos anteriormente.")

    # Si la página no coincide con nada (por seguridad)
    else:
        st.info("Módulo en construcción. Selecciona otra opción en el menú lateral.")

except Exception as e:
    st.error(f"Error de conexión: {e}")
