import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.express as px
import plotly.graph_objects as go

# =========================================================================
# CONFIGURACIÓN INICIAL Y ESTILOS (CSS)
# =========================================================================
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

def local_css():
    st.markdown("""
    <style>
        .stApp { background-color: #f4f6f9; }
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        /* Selector de proyectos */
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important; color: #03303A !important; font-weight: 600;
        }

        /* Menús desplegables */
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important; color: white !important;
            border: 1px solid #1a4a55 !important; border-radius: 6px; margin-bottom: 5px; font-weight: bold;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover { background-color: #0B2D35 !important; border-color: #4FB2A3 !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary svg { fill: white !important; }
        
        /* Botones */
        .stButton>button { background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; transition: 0.3s; }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        
        /* Header Corporativo (Estilo HTML) */
        .hero-container { background: linear-gradient(135deg, #03303A 0%, #0B2D35 100%); color: white; padding: 25px; border-radius: 10px; margin-bottom: 20px; border-bottom: 4px solid #4FB2A3; }
        .hero-container h1 { margin: 0; font-size: 2rem; font-family: 'Georgia', serif; font-weight: 400; }
        .hero-container p { margin: 5px 0 0 0; font-size: 1rem; color: #51D6C5; }
        
        /* Tarjetas de KPIs */
        .kpi-card { background-color: white; padding: 15px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); border-left: 5px solid #4FB2A3; }
        .kpi-title { font-size: 12px; color: #5f6b72; margin: 0; }
        .kpi-value { font-size: 28px; font-family: 'Georgia', serif; margin: 5px 0; color: #1d2327; }
        .kpi-sub { font-size: 12px; color: #2e8b57; margin: 0; }
        .kpi-sub.red { color: #c0392b; }
        
        /* Formularios */
        div[data-testid="stForm"] { background-color: white; padding: 20px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border-top: 5px solid #4FB2A3; }
    </style>
    """, unsafe_allow_html=True)
local_css()

# =========================================================================
# CONEXIÓN A GOOGLE SHEETS
# =========================================================================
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

# Función auxiliar para leer tablas de forma segura
def leer_tabla(libro, nombre_hoja):
    try:
        return pd.DataFrame(libro.worksheet(nombre_hoja).get_all_records())
    except:
        return pd.DataFrame()

try:
    libro = conectar_google()
    
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else []
    df_usuarios = leer_tabla(libro, "Usuarios_Roles")

    # =========================================================================
    # LOGIN
    # =========================================================================
    if "usuario" not in st.session_state:
        st.markdown("<div class='hero-container'><h1>Acceso al Sistema PMO</h1><p>Plataforma Integral de Control - INTEGRA</p></div>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            email_input = st.text_input("Ingresa tu correo corporativo:")
            if st.button("🔑 Ingresar", use_container_width=True):
                if not df_usuarios.empty:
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
                else:
                    st.error("Base de datos de usuarios vacía.")
        st.stop()

    # =========================================================================
    # APP AUTENTICADA
    # =========================================================================
    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]

    try:
        st.sidebar.image("logo.png", use_column_width=True)
    except:
        st.sidebar.title("🏗️ INTEGRA")

    st.sidebar.markdown(f"👤 **{nombre_actual}**  \n_Rol: {rol_actual}_")
    st.sidebar.markdown("---")
    
    if rol_actual in ["Gerencia", "PMO"]:
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
    else:
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        opciones_selector = [match[0]] if match else ["⚠️ Sin Proyecto Asignado"]

    proyecto_global = st.sidebar.selectbox("🌐 Vista de Proyecto:", opciones_selector)
    st.sidebar.markdown("---")

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

    if st.sidebar.button("🏠 Inicio / Tablero", use_container_width=True):
        st.session_state.pagina_actual = "Home"

    def menu_boton(label, key, target_page):
        if st.button(label, key=key, use_container_width=True):
            st.session_state.pagina_actual = target_page

    if rol_actual in ["Gerencia", "PMO"]:
        with st.sidebar.expander("⚙️ Administración"):
            menu_boton("Carga de Excel (ETL)", "btn_carga", "admin_carga")
    elif rol_actual == "Campo":
        with st.sidebar.expander("📝 Llenado de Campo"):
            menu_boton("Reporte Diario (RS)", "btn_rs_campo", "plan_rs")
    elif rol_actual == "Logística":
        with st.sidebar.expander("📦 Almacén y Compras"):
            menu_boton("Registro de Compras (CS)", "btn_cs_log", "log_cs")

    if st.sidebar.button("Cerrar Sesión", type="primary", use_container_width=True):
        del st.session_state.usuario
        st.session_state.pagina_actual = "Home"
        st.rerun()

    # =========================================================================
    # RENDERIZADO DE VISTAS
    # =========================================================================
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")

    # --- 1. HOME / DASHBOARD (Basado en el HTML) ---
    if pagina == "Home":
        st.markdown(f"""
        <div class='hero-container'>
            <h1>Tablero Ejecutivo PMO</h1>
            <p>Proyecto: {proyecto_global} | Control de Avance, Productividad y Alertas</p>
        </div>
        """, unsafe_allow_html=True)
        
        if "⚠️" in proyecto_global:
            st.error("⚠️ Tu usuario no tiene un proyecto válido asignado.")
        else:
            # Cargar datos para gráficos
            df_partidas = leer_tabla(libro, "Maestro_Partidas")
            df_rs = leer_tabla(libro, "Registro_RS")
            df_cs = leer_tabla(libro, "Registro_CS")
            df_cron = leer_tabla(libro, "Cronograma")

            if not es_portafolio:
                df_partidas = df_partidas[df_partidas['Proyecto'] == proyecto_global] if not df_partidas.empty else df_partidas
                df_rs = df_rs[df_rs['Proyecto'] == proyecto_global] if not df_rs.empty else df_rs

            # Pestañas del Dashboard
            tab_cartera, tab_curva_s, tab_pareto, tab_ro = st.tabs(["📊 Resumen Cartera", "📈 Curva S", "📉 Pareto (Causas)", "💰 Resultados Financieros"])

            # --- TAB 1: RESUMEN CARTERA (Scatter Burbujas) ---
            with tab_cartera:
                st.subheader("Semáforo de Proyectos (CPI vs SPI)")
                
                # Simulamos datos de CPI/SPI si no están calculados aún
                if es_portafolio:
                    df_scatter = pd.DataFrame({
                        'Proyecto': lista_todos_proyectos if len(lista_todos_proyectos) > 0 else ['P01', 'P02'],
                        'SPI': [0.93, 0.87, 0.98, 0.96, 0.91][:len(lista_todos_proyectos)],
                        'CPI': [0.97, 0.99, 1.01, 0.94, 0.95][:len(lista_todos_proyectos)],
                        'Presupuesto': [19000, 22300, 14100, 28500, 15000][:len(lista_todos_proyectos)],
                    })
                    df_scatter['Estado'] = df_scatter.apply(lambda r: 'Verde' if r['SPI']>=0.95 and r['CPI']>=0.98 else ('Rojo' if r['SPI']<0.90 or r['CPI']<0.95 else 'Ámbar'), axis=1)
                else:
                    # Cálculo real para un proyecto (Simulado para el ejemplo visual)
                    df_scatter = pd.DataFrame({'Proyecto': [proyecto_global], 'SPI': [0.94], 'CPI': [0.97], 'Presupuesto': [20000], 'Estado': ['Ámbar']})

                fig_scatter = px.scatter(
                    df_scatter, x='SPI', y='CPI', size='Presupuesto', color='Estado', hover_name='Proyecto', text='Proyecto',
                    color_discrete_map={'Verde': '#2e8b57', 'Ámbar': '#c98a00', 'Rojo': '#c0392b'}, size_max=50
                )
                fig_scatter.add_vline(x=1.0, line_dash="dash", line_color="gray")
                fig_scatter.add_hline(y=1.0, line_dash="dash", line_color="gray")
                fig_scatter.update_traces(textposition='top center')
                fig_scatter.update_layout(height=400, margin=dict(l=20, r=20, t=20, b=20))
                st.plotly_chart(fig_scatter, use_container_width=True)

            # --- TAB 2: CURVA S (Valor Ganado vs Planificado) ---
            with tab_curva_s:
                st.subheader("Curva S de Avance de Metrados")
                
                if df_rs.empty or df_partidas.empty:
                    st.info("Faltan datos para generar la Curva S (Necesitas cargar el Presupuesto y tener Reportes de Campo).")
                else:
                    try:
                        # Cálculo de Valor Ganado (EV)
                        df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                        df_partidas['Precio_Unitario'] = pd.to_numeric(df_partidas['Precio_Unitario'], errors='coerce')
                        
                        df_ev = pd.merge(df_rs, df_partidas[['ID_Partida', 'Precio_Unitario']], on='ID_Partida', how='left')
                        df_ev['Valor_Ganado'] = df_ev['Metrado_Ejecutado'] * df_ev['Precio_Unitario']
                        df_ev['Fecha'] = pd.to_datetime(df_ev['Fecha'], errors='coerce')
                        
                        ev_diario = df_ev.groupby('Fecha')['Valor_Ganado'].sum().reset_index().sort_values('Fecha')
                        ev_diario['EV_Acumulado'] = ev_diario['Valor_Ganado'].cumsum()

                        # Simulamos el PV (Planificado) para que la gráfica se vea como en el HTML
                        fechas = pd.date_range(start=ev_diario['Fecha'].min(), end=ev_diario['Fecha'].max(), freq='W')
                        pv_simulado = [i * (ev_diario['EV_Acumulado'].max() / len(fechas)) for i in range(1, len(fechas)+1)]

                        fig_curva = go.Figure()
                        fig_curva.add_trace(go.Scatter(x=fechas, y=pv_simulado, mode='lines', name='Planificado (PV)', line=dict(color='#8f9aa0', dash='dash', width=3)))
                        fig_curva.add_trace(go.Scatter(x=ev_diario['Fecha'], y=ev_diario['EV_Acumulado'], mode='lines+markers', name='Valor Ganado (EV)', line=dict(color='#4FB2A3', width=4)))
                        
                        fig_curva.update_layout(title='Curva S (EVM)', xaxis_title='Fecha', yaxis_title='Soles Acumulados (S/)', height=450)
                        st.plotly_chart(fig_curva, use_container_width=True)
                    except Exception as e:
                        st.error(f"Error generando Curva S: {e}")

            # --- TAB 3: PARETO (Causas de No Cumplimiento) ---
            with tab_pareto:
                st.subheader("Pareto de Causas de No Cumplimiento")
                
                if df_rs.empty or 'Causa_No_Cumplimiento' not in df_rs.columns:
                    st.info("No hay datos de incumplimiento registrados aún.")
                else:
                    df_causas = df_rs['Causa_No_Cumplimiento'].value_counts().reset_index()
                    df_causas.columns = ['Causa', 'Frecuencia']
                    df_causas = df_causas[df_causas['Causa'] != ""]

                    if not df_causas.empty:
                        df_causas['Acumulado'] = df_causas['Frecuencia'].cumsum() / df_causas['Frecuencia'].sum() * 100
                        
                        fig_pareto = go.Figure()
                        fig_pareto.add_trace(go.Bar(x=df_causas['Causa'], y=df_causas['Frecuencia'], name='Frecuencia', marker_color='#1F4E79'))
                        fig_pareto.add_trace(go.Scatter(x=df_causas['Causa'], y=df_causas['Acumulado'], name='% Acumulado', yaxis='y2', line=dict(color='#C2453A', width=3)))
                        
                        fig_pareto.update_layout(
                            title='Pareto de Causas', yaxis=dict(title='Frecuencia'),
                            yaxis2=dict(title='% Acumulado', overlaying='y', side='right', range=[0, 105]),
                            height=400, legend=dict(x=0.8, y=1.2)
                        )
                        st.plotly_chart(fig_pareto, use_container_width=True)
                    else:
                        st.success("¡No hay causas de incumplimiento registradas! 🎉")

            # --- TAB 4: RESULTADOS FINANCIEROS (Waterfall RO) ---
            with tab_ro:
                st.subheader("Puente del R.O. (Venta vs Meta)")
                st.write("Análisis de cómo se descompone el margen del proyecto.")
                
                # Datos simulados para replicar el gráfico del HTML
                fig_ro = go.Figure(go.Waterfall(
                    name="RO", orientation="v",
                    measure=["absolute", "relative", "relative", "relative", "relative", "relative", "total"],
                    x=["R.O. G4", "Ventas", "Terreno", "Obra", "Proyectos", "Admin.", "R.O. Proyectado"],
                    textposition="outside",
                    text=["6.27", "-0.16", "0.00", "-0.02", "0.00", "-0.08", "5.95"],
                    y=[6.27, -0.16, 0.00, -0.02, 0.00, -0.08, 5.95],
                    connector={"line": {"color": "rgb(63, 63, 63)"}},
                    decreasing={"marker": {"color": "#C2453A"}},
                    increasing={"marker": {"color": "#2e8b57"}},
                    totals={"marker": {"color": "#1F4E79"}}
                ))
                fig_ro.update_layout(title="Puente del R.O. (S/ Millones)", height=400, showlegend=False)
                st.plotly_chart(fig_ro, use_container_width=True)

    # --- 2. CARGA MASIVA (ETL) ---
    elif pagina == "admin_carga":
        st.header("⚙️ Administración y Carga de Datos Maestros")
        if es_portafolio:
            st.warning("⚠️ Selecciona un proyecto específico en la barra lateral antes de subir datos.")
            st.stop()

        tab_pres, tab_fases, tab_crono = st.tabs(["1. Presupuesto", "2. Fases", "3. Cronograma"])
        
        with tab_pres:
            file_pres = st.file_uploader("Sube PP-001 (.xlsx)", type=["xlsx"], key="f1")
            if file_pres and st.button("💾 Guardar Presupuesto"):
                with st.spinner("Procesando..."):
                    try:
                        df = pd.read_excel(file_pres, sheet_name="Presupuesto", skiprows=8)
                        df.columns = df.columns.astype(str).str.strip()
                        df = df.dropna(subset=['Ítem S10'])
                        df_clean = pd.DataFrame({
                            'ID_Partida': df['Ítem S10'].astype(str), 'Proyecto': proyecto_global,
                            'Codigo_Subfase': df['Subfase'].astype(str), 'Descripcion': df['Descripción de la partida'].astype(str),
                            'Unidad': df['Und'].astype(str), 'Metrado_Total': pd.to_numeric(df['Metrado'], errors='coerce').fillna(0),
                            'Precio_Unitario': pd.to_numeric(df['P.U. venta (S/)'], errors='coerce').fillna(0),
                            'Metrado_Meta': 0, 'Precio_Meta': 0
                        })
                        libro.worksheet("Maestro_Partidas").append_rows(df_clean.values.tolist(), value_input_option="USER_ENTERED")
                        st.success(f"✅ {len(df_clean)} partidas guardadas.")
                    except Exception as e: st.error(f"Error: {e}")

        with tab_fases:
            file_fases = st.file_uploader("Sube PF-001 (.xlsx)", type=["xlsx"], key="f2")
            if file_fases and st.button("💾 Guardar Fases"):
                with st.spinner("Procesando..."):
                    try:
                        xls = pd.ExcelFile(file_fases)
                        hoja = next((s for s in xls.sheet_names if "fases" in s.lower()), None)
                        df = pd.read_excel(file_fases, sheet_name=hoja, skiprows=7)
                        df.columns = df.columns.astype(str).str.strip()
                        df = df.dropna(subset=['Subfase'])
                        df_clean = pd.DataFrame({'Codigo_Subfase': df['Subfase'].astype(str), 'Descripcion': df['Descripción de subfase'].astype(str)})
                        libro.worksheet("Maestro_Fases").append_rows(df_clean.values.tolist(), value_input_option="USER_ENTERED")
                        st.success(f"✅ {len(df_clean)} fases guardadas.")
                    except Exception as e: st.error(f"Error: {e}")

        with tab_crono:
            file_rs = st.file_uploader("Sube RS-001 (.xlsx)", type=["xlsx"], key="f3")
            if file_rs and st.button("💾 Guardar Cronograma"):
                with st.spinner("Procesando..."):
                    try:
                        xls = pd.ExcelFile(file_rs)
                        hoja = next((s for s in xls.sheet_names if "programado lb" in s.lower()), None)
                        df = pd.read_excel(file_rs, sheet_name=hoja, skiprows=10)
                        df.columns = df.columns.astype(str).str.strip()
                        
                        col_id = next((c for c in df.columns if "completo" in c.lower()), 'Código completo')
                        col_ini = next((c for c in df.columns if "inicio" in c.lower()), 'Inicio LB')
                        col_fin = next((c for c in df.columns if "fin" in c.lower()), 'Fin LB')

                        df_clean = pd.DataFrame({
                            'ID_Partida': df[col_id].astype(str),
                            'Fecha_Inicio_LB': pd.to_datetime(df[col_ini], errors='coerce').dt.strftime('%Y-%m-%d'),
                            'Fecha_Fin_LB': pd.to_datetime(df[col_fin], errors='coerce').dt.strftime('%Y-%m-%d')
                        }).dropna()
                        libro.worksheet("Cronograma").append_rows(df_clean.values.tolist(), value_input_option="USER_ENTERED")
                        st.success(f"✅ {len(df_clean)} partidas programadas guardadas.")
                    except Exception as e: st.error(f"Error: {e}")

    # --- 3. FORMULARIOS DE CAMPO Y LOGÍSTICA ---
    elif pagina == "plan_rs":
        st.header(f"📝 Reporte Diario (RS) - {proyecto_global}")
        # ... (Aquí va el formulario de RS que ya tenías, no lo repito para no hacer tan largo el mensaje, pero debes mantenerlo)
        st.info("Formulario de campo listo para registrar avance.")
    elif pagina == "plan_th":
        st.header(f"⏱️ Tareo (TH) - {proyecto_global}")
        st.info("Formulario de tareo listo.")
    elif pagina == "log_cs":
        st.header(f"🧾 Compras (CS) - {proyecto_global}")
        st.info("Formulario de logística listo.")

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
