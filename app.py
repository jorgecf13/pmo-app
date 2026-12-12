import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date
import plotly.express as px
import plotly.graph_objects as go

# Configuración de página
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

# --- INYECCIÓN DE CSS PERSONALIZADO ---
def local_css():
    st.markdown("""
    <style>
        .stApp { background-color: #f4f6f9; }
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        /* ARREGLO: Selector de proyectos en la barra lateral */
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important;
            color: #03303A !important;
            font-weight: 600;
        }

        /* ARREGLO: Expanders (Desplegables del menú) */
        [data-testid="stSidebar"] div[data-testid="stExpander"] details {
            background-color: transparent !important;
            border: none !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important;
            color: white !important;
            border: 1px solid #1a4a55 !important;
            border-radius: 6px;
            margin-bottom: 5px;
            font-weight: bold;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover {
            background-color: #0B2D35 !important;
            border-color: #4FB2A3 !important;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary svg {
            fill: white !important;
        }
        
        /* Botones */
        .stButton>button { background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        
        /* Hero Section */
        .hero-container {
            background: linear-gradient(135deg, #03303A 0%, #0B2D35 100%);
            color: white; padding: 40px; border-radius: 15px; margin-bottom: 30px; box-shadow: 0 10px 20px rgba(0,0,0,0.15);
        }
        .hero-container h1 { margin: 0; font-size: 2.5rem; font-family: 'Georgia', serif; }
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
    # Asegúrate de que este sea tu ID de Google Sheet
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

try:
    libro = conectar_google()
    
    # Cargar Maestros
    df_proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else []
    
    # Cargar Usuarios (Manejo de error si no existe la pestaña)
    try:
        df_usuarios = pd.DataFrame(libro.worksheet("Usuarios_Roles").get_all_records())
    except:
        df_usuarios = pd.DataFrame(columns=["Email", "Nombre", "Rol", "Proyecto_Asignado"])

    # =========================================================================
    # SISTEMA DE LOGIN (CONTROL DE ACCESO)
    # =========================================================================
    if "usuario" not in st.session_state:
        st.markdown("<div class='hero-container'><h1>Acceso al Sistema PMO</h1><p>Por favor, identifícate para continuar.</p></div>", unsafe_allow_html=True)
        
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            email_input = st.text_input("Ingresa tu correo corporativo:")
            if st.button("🔑 Ingresar", use_container_width=True):
                if not df_usuarios.empty:
                    # Buscar al usuario ignorando mayúsculas/minúsculas
                    user_data = df_usuarios[df_usuarios['Email'].str.lower() == email_input.strip().lower()]
                    
                    if not user_data.empty:
                        # Manejo seguro de valores nulos (NaN) para el proyecto
                        proy_raw = user_data.iloc[0].get('Proyecto_Asignado', '')
                        proy_limpio = str(proy_raw).strip() if pd.notna(proy_raw) else ""

                        st.session_state.usuario = {
                            "email": user_data.iloc[0]['Email'],
                            "nombre": user_data.iloc[0]['Nombre'],
                            "rol": user_data.iloc[0]['Rol'],
                            "proyecto_asignado": proy_limpio
                        }
                        st.rerun()
                    else:
                        st.error("Correo no registrado. Contacta al administrador de la PMO.")
                else:
                    st.error("La base de datos de usuarios está vacía.")
        st.stop() # Detiene la ejecución hasta que se loguee

    # =========================================================================
    # APP AUTENTICADA (A PARTIR DE AQUÍ SE MUESTRA LA APP)
    # =========================================================================
    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]

    # --- BARRA LATERAL ---
    try:
        st.sidebar.image("logo.png", use_column_width=True)
    except:
        st.sidebar.title("🏗️ INTEGRA")

    st.sidebar.markdown(f"👤 **{nombre_actual}**  \n_Rol: {rol_actual}_")
    st.sidebar.markdown("---")
    
    # --- LÓGICA DEL SELECTOR DE PROYECTOS (DINÁMICO) ---
    if rol_actual in ["Gerencia", "PMO"]:
        # Gerencia y PMO ven todo el portafolio
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
    else:
        # Buscamos coincidencias ignorando mayúsculas, espacios, etc.
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        
        if match:
            # Si lo encuentra, bloquea el selector a ese único proyecto
            opciones_selector = [match[0]]
        else:
            # Si no lo encuentra o está vacío, muestra una alerta
            opciones_selector = ["⚠️ Sin Proyecto Asignado (Revisar Excel)"]

    proyecto_global = st.sidebar.selectbox("🌐 Vista de Proyecto:", opciones_selector)
    st.sidebar.markdown("---")

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

    st.sidebar.subheader("Menú Principal")
    
    if st.sidebar.button("🏠 Inicio / Tablero", use_container_width=True):
        st.session_state.pagina_actual = "Home"

    def menu_boton(label, key, target_page):
        if st.button(label, key=key, use_container_width=True):
            st.session_state.pagina_actual = target_page

    # --- MENÚS SEGÚN ROL ---
    if rol_actual in ["Gerencia", "PMO"]:
        with st.sidebar.expander("📅 Planeamiento"):
            menu_boton("Cronograma y Curvas S", "btn_cron", "plan_cronograma")
            menu_boton("Seguimiento Semanal (RS)", "btn_rs", "plan_rs")
        with st.sidebar.expander("✅ Last Planner"):
            menu_boton("Programación 4 Semanas", "btn_prog", "lp_prog")
            menu_boton("Reporte de Campo (PPC)", "btn_ppc", "lp_ppc")
        with st.sidebar.expander("💰 Costos"):
            menu_boton("Presupuestos", "btn_pres", "cost_presupuestos")
            menu_boton("Resultado Operativo (RO)", "btn_ro", "cost_ro")
        with st.sidebar.expander("⚙️ Administración"):
            menu_boton("Usuarios y Carga", "btn_carga", "admin_carga")

    elif rol_actual == "Campo":
        with st.sidebar.expander("📝 Llenado de Campo"):
            menu_boton("Reporte Diario (RS)", "btn_rs_campo", "plan_rs")
            menu_boton("Tareo (TH)", "btn_th_campo", "plan_th")
            menu_boton("Restricciones", "btn_rest_campo", "lp_restricciones")

    elif rol_actual == "Logística":
        with st.sidebar.expander("📦 Almacén y Compras"):
            menu_boton("Kardex Valorizado", "btn_kardex_log", "alm_kardex")
            menu_boton("Registro de Compras (CS)", "btn_cs_log", "log_cs")

    st.sidebar.markdown("---")
    if st.sidebar.button("Cerrar Sesión", type="primary", use_container_width=True):
        del st.session_state.usuario
        st.rerun()

    # =========================================================================
    # RENDERIZADO DE VISTAS
    # =========================================================================
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")

    # --- VISTA: HOME ---
    if pagina == "Home":
        st.markdown(f"""
        <div class="hero-container">
            <h1>Hola, {nombre_actual.split()[0]}</h1>
            <p>Estás viendo: <b>{proyecto_global}</b></p>
        </div>
        """, unsafe_allow_html=True)
        
        # VALIDACIÓN: Si el proyecto no está asignado o hay error en el Excel
        if "⚠️" in proyecto_global:
            st.error("⚠️ Tu usuario no tiene un proyecto válido asignado. Pide a la PMO que verifique la hoja 'Usuarios_Roles' y escriba el nombre exacto del proyecto (respetando mayúsculas).")
            
        elif es_portafolio:
            st.subheader("Resumen del Portafolio Global")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Proyectos Activos", len(lista_todos_proyectos))
            col2.metric("CPI Promedio", "0.98", "-0.02", delta_color="inverse")
            col3.metric("SPI Promedio", "0.94", "-0.05", delta_color="inverse")
            col4.metric("PPC Global", "71%", "-4%", delta_color="inverse")

            st.markdown("<br>", unsafe_allow_html=True)
            
            # Gráfico de Burbujas Global
            df_burbujas = pd.DataFrame({
                'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
                'SPI': [0.93, 0.87, 0.98, 0.96], 'CPI': [0.97, 0.99, 1.01, 0.94],
                'Presupuesto': [19000, 22300, 14100, 28500], 'Estado': ['Ámbar', 'Rojo', 'Verde', 'Rojo']
            })
            fig = px.scatter(df_burbujas, x='SPI', y='CPI', size='Presupuesto', color='Estado', hover_name='Proyecto', text='Proyecto',
                             color_discrete_map={'Verde': '#2e8b57', 'Ámbar': '#c98a00', 'Rojo': '#c0392b'}, size_max=50)
            fig.add_vline(x=1.0, line_dash="dash", line_color="gray")
            fig.add_hline(y=1.0, line_dash="dash", line_color="gray")
            fig.update_traces(textposition='top center')
            st.plotly_chart(fig, use_container_width=True)
        
        else:
            # Resumen de un solo proyecto (para gerencia o campo)
            st.subheader(f"Resumen del Proyecto: {proyecto_global}")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Avance Físico", "77%", "2%")
            col2.metric("CPI (Costo)", "0.97", "-0.03", delta_color="inverse")
            col3.metric("SPI (Plazo)", "0.93", "-0.07", delta_color="inverse")
            col4.metric("Margen R.O.", "15.3%", "-0.7 pt", delta_color="inverse")
            st.info("Los datos mostrados son de ejemplo. Aquí se cargaría la información específica de esta obra desde sus módulos.")

    # --- VISTAS DE LLENADO (Campo / Logística) ---
    elif pagina == "plan_rs":
        st.header(f"📝 Reporte Diario de Avance (RS)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        st.info("Formulario de Reporte Semanal (RS) para ingenieros de campo.")
        
    elif pagina == "plan_th":
        st.header(f"⏱️ Tareo Diario (TH)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        st.info("Formulario de registro de Horas Hombre.")

    elif pagina == "alm_kardex":
        st.header(f"📦 Kardex Valorizado")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        st.info("Tabla de control de almacén (Ingresos y Salidas).")

    # --- OTRAS VISTAS (Placeholders) ---
    elif pagina == "plan_cronograma":
        st.header(f"📅 Cronograma y Curvas S")
        st.info(f"Mostrando Curva S para: {proyecto_global}")
        
    elif pagina == "cost_ro":
        st.header(f"📊 Resultado Operativo")
        st.info(f"Mostrando RO para: {proyecto_global}")

    else:
        st.info("Módulo en construcción o no tienes permisos para verlo.")

except Exception as e:
    st.error(f"Error de conexión o datos: {e}")
    st.info("Revisa que las pestañas en Google Sheets existan y que las credenciales sean correctas.")
