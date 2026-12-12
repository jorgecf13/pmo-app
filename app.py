import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

# --- CSS (Mantenemos el mismo de antes) ---
def local_css():
    st.markdown("""
    <style>
        .stApp { background-color: #f4f6f9; }
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        [data-testid="stSidebar"] div[data-baseweb="select"] > div { background-color: #ffffff !important; color: #03303A !important; font-weight: 600; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary { background-color: transparent !important; color: white !important; border: 1px solid #1a4a55 !important; border-radius: 6px; margin-bottom: 5px; font-weight: bold; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover { background-color: #0B2D35 !important; border-color: #4FB2A3 !important; }
        .stButton>button { background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; }
        .hero-container { background: linear-gradient(135deg, #03303A 0%, #0B2D35 100%); color: white; padding: 40px; border-radius: 15px; margin-bottom: 30px; }
        .hero-container h1 { margin: 0; font-size: 2.5rem; font-family: 'Georgia', serif; }
        .hero-container p { margin: 10px 0 0 0; font-size: 1.2rem; color: #51D6C5; }
    </style>
    """, unsafe_allow_html=True)
local_css()

@st.cache_resource
def conectar_google():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(creds_dict, scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"])
    gc = gspread.authorize(creds)
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

try:
    libro = conectar_google()
    df_proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else []
    df_usuarios = pd.DataFrame(libro.worksheet("Usuarios_Roles").get_all_records())

    # =========================================================================
    # LOGIN (Igual que antes, resumido)
    # =========================================================================
    if "usuario" not in st.session_state:
        st.markdown("<div class='hero-container'><h1>Acceso al Sistema PMO</h1></div>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            email_input = st.text_input("Ingresa tu correo corporativo:")
            if st.button("🔑 Ingresar", use_container_width=True):
                user_data = df_usuarios[df_usuarios['Email'].str.lower() == email_input.strip().lower()]
                if not user_data.empty:
                    proy_raw = user_data.iloc[0].get('Proyecto_Asignado', '')
                    st.session_state.usuario = {
                        "nombre": user_data.iloc[0]['Nombre'],
                        "rol": user_data.iloc[0]['Rol'],
                        "proyecto_asignado": str(proy_raw).strip() if pd.notna(proy_raw) else ""
                    }
                    st.rerun()
                else:
                    st.error("Correo no registrado.")
        st.stop()

    # =========================================================================
    # BARRA LATERAL
    # =========================================================================
    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]

    try:
        st.sidebar.image("Logotipo INTEGRA.png", use_column_width=True)
    except:
        st.sidebar.title("🏗️ INTEGRA")

    st.sidebar.markdown(f"👤 **{nombre_actual}**  \n_Rol: {rol_actual}_")
    
    if rol_actual in ["Gerencia", "PMO"]:
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
    else:
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        opciones_selector = [match[0]] if match else ["⚠️ Sin Proyecto Asignado"]

    proyecto_global = st.sidebar.selectbox("🌐 Vista de Proyecto:", opciones_selector)
    
    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

    if st.sidebar.button("🏠 Inicio / Tablero", use_container_width=True):
        st.session_state.pagina_actual = "Home"

    def menu_boton(label, key, target_page):
        if st.button(label, key=key, use_container_width=True):
            st.session_state.pagina_actual = target_page

    if rol_actual in ["Gerencia", "PMO"]:
        with st.sidebar.expander("📅 Planeamiento"):
            menu_boton("Curva S y PPC", "btn_cron", "plan_cronograma")
        with st.sidebar.expander("⚙️ Administración"):
            menu_boton("Carga de Itemizado", "btn_carga", "admin_carga")
    elif rol_actual == "Campo":
        with st.sidebar.expander("📝 Llenado de Campo"):
            menu_boton("Reporte Diario (RS)", "btn_rs_campo", "plan_rs")

    if st.sidebar.button("Cerrar Sesión", type="primary", use_container_width=True):
        del st.session_state.usuario
        st.rerun()

    # =========================================================================
    # VISTAS
    # =========================================================================
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")

    # --- HOME ---
    if pagina == "Home":
        st.markdown(f"<div class='hero-container'><h1>Hola, {nombre_actual.split()[0]}</h1><p>Estás viendo: <b>{proyecto_global}</b></p></div>", unsafe_allow_html=True)
        if "⚠️" in proyecto_global:
            st.error("Tu usuario no tiene un proyecto válido asignado.")
        elif es_portafolio:
            st.subheader("Resumen del Portafolio Global")
            st.info("Aquí se muestra el consolidado de todas las obras. Selecciona un proyecto para ver detalles.")
        else:
            st.subheader(f"Resumen del Proyecto: {proyecto_global}")
            st.info("Los datos mostrados aquí se actualizan con los reportes de campo.")

    # --- VISTA: REPORTE DIARIO (RS) - ROL CAMPO ---
    elif pagina == "plan_rs":
        st.header(f"📝 Reporte Diario de Avance (RS)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        
        partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        hoja_rs = libro.worksheet("Registro_RS")
        
        # Filtrar partidas del proyecto
        partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_global]
        
        if partidas_proyecto.empty:
            st.warning("No hay partidas cargadas para este proyecto. Contacta a la PMO.")
        else:
            with st.form("form_rs_campo", clear_on_submit=True):
                col1, col2 = st.columns(2)
                with col1:
                    fecha_reporte = st.date_input("Fecha del reporte", date.today())
                    partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                    partida_sel = st.selectbox("Actividad", partidas_proyecto['Opcion'].tolist())
                    
                with col2:
                    metrado = st.number_input("Metrado Ejecutado Hoy", min_value=0.0, step=1.0)
                    causa = st.selectbox("Causa de No Cumplimiento (si no se avanzó)", ["", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipos"])
                    obs = st.text_input("Observaciones (Opcional)")
                
                submit = st.form_submit_button("💾 Guardar Reporte")
                
                if submit:
                    if metrado > 0 or causa != "":
                        datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                        id_partida = datos_partida['ID_Partida']
                        
                        nueva_fila = [str(fecha_reporte), proyecto_global, id_partida, str(metrado), causa, obs]
                        hoja_rs.append_row(nueva_fila)
                        st.success("✅ Reporte guardado exitosamente.")
                        st.balloons()
                    else:
                        st.error("Debes ingresar un metrado o seleccionar una causa.")

    # --- VISTA: CURVA S Y PPC - ROL PMO/GERENCIA ---
    elif pagina == "plan_cronograma":
        st.header(f"📅 Control de Avance y PPC")
        
        if es_portafolio:
            st.info("Selecciona un proyecto específico en la barra lateral para ver su Curva S y PPC.")
        else:
            st.subheader(f"Análisis de Obra: {proyecto_global}")
            
            # Leer datos
            df_partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())
            
            if not df_rs.empty:
                # 1. Calcular Curva S (Valor Ganado)
                df_partidas['Precio_Unitario'] = pd.to_numeric(df_partidas['Precio_Unitario'], errors='coerce')
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                
                df_merge = pd.merge(df_rs, df_partidas[['ID_Partida', 'Precio_Unitario']], on='ID_Partida', how='left')
                df_merge['Valor_Ganado'] = df_merge['Metrado_Ejecutado'] * df_merge['Precio_Unitario']
                df_merge['Fecha'] = pd.to_datetime(df_merge['Fecha'], errors='coerce')
                
                df_curva = df_merge.groupby('Fecha')['Valor_Ganado'].sum().reset_index().sort_values('Fecha')
                df_curva['Acumulado'] = df_curva['Valor_Ganado'].cumsum()

                fig = go.Figure()
                fig.add_trace(go.Scatter(x=df_curva['Fecha'], y=df_curva['Acumulado'], mode='lines+markers', name='Valor Ganado (Real)', line=dict(color='#2e8b57', width=4)))
                fig.update_layout(title='Curva S - Valor Ganado Acumulado', xaxis_title='Fecha', yaxis_title='Soles (S/)')
                st.plotly_chart(fig, use_container_width=True)

                # 2. Calcular PPC y Pareto
                st.subheader("Last Planner System (PPC y Causas)")
                col1, col2 = st.columns(2)
                
                with col1:
                    df_causas = df_rs['Causa_No_Cumplimiento'].value_counts().reset_index()
                    df_causas.columns = ['Causa', 'Frecuencia']
                    df_causas = df_causas[df_causas['Causa'] != ""]
                    if not df_causas.empty:
                        fig_pareto = px.bar(df_causas, x='Causa', y='Frecuencia', title='Pareto de Causas', color_discrete_sequence=['#c0392b'])
                        st.plotly_chart(fig_pareto, use_container_width=True)
                    else:
                        st.info("No hay causas registradas.")
                
                with col2:
                    # Cálculo rápido del PPC (Simplificado: Tareas sin causa / Total tareas)
                    total_reportes = len(df_rs)
                    cumplidos = len(df_rs[(df_rs['Causa_No_Cumplimiento'] == "") & (df_rs['Metrado_Ejecutado'] > 0)])
                    ppc = (cumplidos / total_reportes * 100) if total_reportes > 0 else 0
                    
                    st.metric("PPC de la Obra", f"{ppc:.1f}%")
                    st.write("El PPC se calcula como el porcentaje de tareas reportadas con metrado ejecutado sin causas de incumplimiento.")
            else:
                st.info("Aún no hay reportes de campo para esta obra.")

except Exception as e:
    st.error(f"Error de conexión o datos: {e}")
