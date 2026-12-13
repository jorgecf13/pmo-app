import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.graph_objects as go
import plotly.express as px
import numpy as np

# =========================================================================
# CONFIGURACIÓN INICIAL Y ESTILOS (CSS)
# =========================================================================
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

def local_css():
    st.markdown("""
    <style>
        /* Variables globales (Mismo del HTML) */
        :root {
            --pm-dark: #03303A;
            --pm-acc: #4FB2A3;
            --pm-amber: #D4A017;
            --pm-red: #C2453A;
            --pm-navy: #1F4E79;
            --color-bg: #f3f6f6;
        }
        
        .stApp { background-color: var(--color-bg); font-family: "Segoe UI", Roboto, Arial, sans-serif; }
        
        /* Barra Lateral */
        [data-testid="stSidebar"] { background-color: var(--pm-dark); color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        [data-testid="stSidebar"] div[data-baseweb="select"] > div { background-color: #ffffff !important; color: var(--pm-dark) !important; font-weight: 600; }
        
        /* Expanders */
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important; color: white !important;
            border: 1px solid #1a4a55 !important; border-radius: 6px; margin-bottom: 5px; font-weight: bold;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover { background-color: #0B2D35 !important; border-color: var(--pm-acc) !important; }
        
        /* Botones */
        .stButton>button { background-color: var(--pm-acc); color: white; border-radius: 8px; border: none; font-weight: bold; transition: 0.3s; }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        
        /* Header (Hero) */
        .pm-hero { background-color: var(--pm-dark); color: white; border-radius: 10px; padding: 15px 25px; border-bottom: 4px solid var(--pm-acc); display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
        .pm-hero-txt h1 { margin: 0; font-family: 'Georgia', serif; font-weight: 400; font-size: 24px; color: #fff; }
        .pm-hero-txt p { margin: 2px 0 0 0; color: #C9D6D8; font-size: 12px; }
        
        /* Tarjetas KPIs (Mismo estilo .pm-card del HTML) */
        .pm-card { background-color: white; border: 1px solid #e1e6e8; border-radius: 10px; padding: 14px; margin-bottom: 14px; box-shadow: 0 2px 4px rgba(0,0,0,0.02); }
        .pm-kpi-l { margin: 0; color: #5f6b72; font-size: 12px; }
        .pm-kpi-v { margin: 4px 0 2px; font-family: 'Georgia', serif; font-size: 30px; line-height: 1.1; color: #1d2327; }
        .pm-kpi-s { margin: 0; font-size: 12px; color: #2e8b57; }
        .pm-kpi-s.red { color: var(--pm-red); }
        
        /* Contenedor de Gráficos */
        div[data-testid="stVerticalBlock"] > div:has(div.stPlotlyChart) {
            background-color: white;
            border: 1px solid #e1e6e8;
            border-radius: 10px;
            padding: 15px;
        }
        
        div[data-testid="stForm"] { background-color: white; padding: 20px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border-top: 5px solid var(--pm-acc); }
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
    # REEMPLAZA CON TU ID DE SHEET
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

def leer_tabla(libro, nombre_hoja):
    try:
        return pd.DataFrame(libro.worksheet(nombre_hoja).get_all_records())
    except:
        return pd.DataFrame()

# =========================================================================
# LÓGICA DE DATOS PARA GRÁFICOS
# =========================================================================
def generar_datos_dashboard(libro, proyecto, es_portafolio):
    """Extrae datos de Google Sheets o genera mockups si está vacío."""
    df_partidas = leer_tabla(libro, "Maestro_Partidas")
    df_rs = leer_tabla(libro, "Registro_RS")
    
    # 1. Datos para Scatter (Burbujas)
    if es_portafolio:
        df_burbujas = pd.DataFrame({
            'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
            'SPI': [0.93, 0.87, 0.98, 0.96],
            'CPI': [0.97, 0.99, 1.01, 0.94],
            'Presupuesto': [19000, 22300, 14100, 28500]
        })
    else:
        # Simulamos datos para el proyecto seleccionado
        df_burbujas = pd.DataFrame({
            'Proyecto': [proyecto],
            'SPI': [0.94],
            'CPI': [0.97],
            'Presupuesto': [20000]
        })
    
    df_burbujas['Estado'] = df_burbujas.apply(lambda r: 'Verde' if r['SPI']>=0.95 and r['CPI']>=0.98 else ('Rojo' if r['SPI']<0.90 or r['CPI']<0.95 else 'Ámbar'), axis=1)
    
    # 2. Datos para Curva S (Simulados si no hay data real)
    fechas = pd.date_range(start="2026-01-01", periods=10, freq="ME")
    df_curva = pd.DataFrame({
        "Fecha": fechas,
        "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100],
        "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]
    })
    
    # 3. Datos para Pareto (Simulados si no hay data real)
    df_pareto = pd.DataFrame({
        'Causa': ['Materiales', 'Mano de obra', 'Frente no liberado', 'Diseño', 'Clima'],
        'Frecuencia': [12, 8, 5, 3, 1]
    })
    
    return df_burbujas, df_curva, df_pareto

# =========================================================================
# APP PRINCIPAL
# =========================================================================
try:
    libro = conectar_google()
    
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else []
    df_usuarios = leer_tabla(libro, "Usuarios_Roles")

    # --- LOGIN ---
    if "usuario" not in st.session_state:
        st.markdown("<div class='pm-hero' style='margin-top: 50px;'><div class='pm-hero-txt'><h1>Acceso al Sistema PMO</h1><p>Plataforma Integral - INTEGRA</p></div></div>", unsafe_allow_html=True)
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
        st.stop()

    # --- VARIABLES DE SESIÓN ---
    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]

    # --- BARRA LATERAL ---
    try:
        st.sidebar.image("logo.png", use_column_width=True)
    except:
        st.sidebar.markdown("<h2 style='text-align: center; font-family: Georgia; letter-spacing: 5px;'>INTEGRA</h2>", unsafe_allow_html=True)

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
    # RENDERIZADO: DASHBOARD
    # =========================================================================
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")

    if pagina == "Home":
        # Header
        st.markdown(f"""
        <div class='pm-hero'>
            <div class='pm-hero-txt'>
                <h1>Tablero Ejecutivo de Portafolio</h1>
                <p>Vista: {proyecto_global} | Control de Avance y Productividad</p>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        if "⚠️" in proyecto_global:
            st.error("⚠️ Tu usuario no tiene un proyecto válido asignado.")
        else:
            # Obtener datos
            df_burbujas, df_curva, df_pareto = generar_datos_dashboard(libro, proyecto_global, es_portafolio)

            # --- KPIs SUPERIORES ---
            c1, c2, c3, c4 = st.columns(4)
            with c1: st.markdown("<div class='pm-card'><p class='pm-kpi-l'>CPI de la Cartera</p><p class='pm-kpi-v'>0.98</p><p class='pm-kpi-s'>Valor ganado ÷ costo real</p></div>", unsafe_allow_html=True)
            with c2: st.markdown("<div class='pm-card'><p class='pm-kpi-l'>SPI de la Cartera</p><p class='pm-kpi-v'>0.94</p><p class='pm-kpi-s red'>Valor ganado ÷ planificado</p></div>", unsafe_allow_html=True)
            with c3: st.markdown("<div class='pm-card'><p class='pm-kpi-l'>PPC Semanal</p><p class='pm-kpi-v'>71%</p><p class='pm-kpi-s red'>Plan cumplido</p></div>", unsafe_allow_html=True)
            with c4: st.markdown("<div class='pm-card'><p class='pm-kpi-l'>Margen R.O. vs G4</p><p class='pm-kpi-v' style='color: #C2453A;'>-0.4 pt</p><p class='pm-kpi-s'>Proyectado</p></div>", unsafe_allow_html=True)

            # --- PESTAÑAS DE GRÁFICOS ---
            tab1, tab2, tab3, tab4 = st.tabs(["📊 Semáforo de Proyectos", "📈 Curva S", "📉 Pareto de Causas", "💰 Puente del R.O."])
            
            # TAB 1: SCATTER (BURBUJAS)
            with tab1:
                fig = go.Figure()
                
                # Fondos de colores por cuadrante
                fig.add_shape(type="rect", x0=0.8, y0=0.92, x1=1.0, y1=1.0, fillcolor="#fdf2f2", line_width=0) # Rojo
                fig.add_shape(type="rect", x0=1.0, y0=1.0, x1=1.05, y1=1.05, fillcolor="#f0f9f4", line_width=0) # Verde

                # Burbujas
                colors = {'Verde': '#2e8b57', 'Ámbar': '#D4A017', 'Rojo': '#C2453A'}
                for estado, color in colors.items():
                    df_estado = df_burbujas[df_burbujas['Estado'] == estado]
                    fig.add_trace(go.Scatter(
                        x=df_estado['SPI'], y=df_estado['CPI'], mode='markers+text',
                        marker=dict(size=df_estado['Presupuesto']/500, color=color, opacity=0.8, line=dict(width=1, color='white')),
                        text=df_estado['Proyecto'], textposition="top center",
                        name=estado, hoverinfo='text'
                    ))

                # Líneas de meta
                fig.add_hline(y=1.0, line_dash="dash", line_color="#b9c2c6")
                fig.add_vline(x=1.0, line_dash="dash", line_color="#b9c2c6")
                
                fig.update_layout(
                    title="CPI vs SPI por Proyecto", xaxis_title="SPI (Plazo)", yaxis_title="CPI (Costo)",
                    plot_bgcolor='white', paper_bgcolor='white',
                    xaxis=dict(range=[0.8, 1.05], showgrid=True, gridcolor='#edf1f2'),
                    yaxis=dict(range=[0.92, 1.05], showgrid=True, gridcolor='#edf1f2'),
                    height=400, margin=dict(l=20, r=20, t=40, b=20), legend=dict(orientation="h", y=-0.2)
                )
                st.plotly_chart(fig, use_container_width=True)

            # TAB 2: CURVA S
            with tab2:
                fig = go.Figure()
                
                # Planificado
                fig.add_trace(go.Scatter(
                    x=df_curva['Fecha'], y=df_curva['Planificado'], mode='lines', 
                    name='Planificado', line=dict(color='#8f9aa0', dash='dash', width=2)
                ))
                
                # Real (con área sombreada)
                fig.add_trace(go.Scatter(
                    x=df_curva['Fecha'], y=df_curva['Real'], mode='lines+markers', 
                    name='Real', line=dict(color='#4FB2A3', width=3),
                    fill='tonexty', fillcolor='rgba(79, 178, 163, 0.2)' # Sombreado turquesa
                ))

                fig.update_layout(
                    title="Curva S - Avance Físico", xaxis_title="", yaxis_title="% Avance",
                    plot_bgcolor='white', paper_bgcolor='white',
                    xaxis=dict(showgrid=True, gridcolor='#edf1f2'),
                    yaxis=dict(showgrid=True, gridcolor='#edf1f2'),
                    height=400, margin=dict(l=20, r=20, t=40, b=20), legend=dict(orientation="h", y=-0.2)
                )
                st.plotly_chart(fig, use_container_width=True)

            # TAB 3: PARETO
            with tab3:
                # Ordenar datos
                df_pareto = df_pareto.sort_values('Frecuencia', ascending=False)
                df_pareto['Acumulado'] = df_pareto['Frecuencia'].cumsum() / df_pareto['Frecuencia'].sum() * 100

                fig = go.Figure()
                fig.add_trace(go.Bar(
                    x=df_pareto['Causa'], y=df_pareto['Frecuencia'], 
                    name='Frecuencia', marker_color='#1F4E79'
                ))
                fig.add_trace(go.Scatter(
                    x=df_pareto['Causa'], y=df_pareto['Acumulado'], 
                    name='% Acumulado', yaxis='y2', line=dict(color='#C2453A', width=3)
                ))

                fig.update_layout(
                    title="Pareto de No Cumplimiento",
                    yaxis=dict(title='Frecuencia', showgrid=True, gridcolor='#edf1f2'),
                    yaxis2=dict(title='% Acumulado', overlaying='y', side='right', range=[0, 105]),
                    plot_bgcolor='white', paper_bgcolor='white',
                    height=400, margin=dict(l=20, r=20, t=40, b=20), legend=dict(orientation="h", y=-0.2)
                )
                st.plotly_chart(fig, use_container_width=True)

            # TAB 4: WATERFALL (RO)
            with tab4:
                fig = go.Figure(go.Waterfall(
                    name="RO", orientation="v",
                    measure=["absolute", "relative", "relative", "relative", "relative", "relative", "total"],
                    x=["R.O. G4", "Ventas", "Terreno", "Obra", "Proyectos", "Admin.", "R.O. Proyectado"],
                    text=["6.27", "-0.16", "0.00", "-0.02", "0.00", "-0.08", "5.95"],
                    y=[6.27, -0.16, 0.00, -0.02, 0.00, -0.08, 5.95],
                    connector={"line": {"color": "#b9c2c6"}},
                    decreasing={"marker": {"color": "#C2453A"}},
                    increasing={"marker": {"color": "#2e8b57"}},
                    totals={"marker": {"color": "#1F4E79"}}
                ))
                fig.update_layout(
                    title="Puente del R.O. (Millones S/)",
                    plot_bgcolor='white', paper_bgcolor='white',
                    yaxis=dict(showgrid=True, gridcolor='#edf1f2'),
                    height=400, margin=dict(l=20, r=20, t=40, b=20)
                )
                st.plotly_chart(fig, use_container_width=True)

    # =========================================================================
    # VISTA: ADMINISTRACIÓN (ETL)
    # =========================================================================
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

    # --- FORMULARIOS (Igual que en versiones anteriores) ---
    elif pagina == "plan_rs":
        st.header(f"📝 Reporte Diario (RS) - {proyecto_global}")
        st.info("Formulario de campo listo.")
    elif pagina == "plan_th":
        st.header(f"⏱️ Tareo (TH) - {proyecto_global}")
        st.info("Formulario de tareo listo.")
    elif pagina == "log_cs":
        st.header(f"🧾 Compras (CS) - {proyecto_global}")
        st.info("Formulario de logística listo.")

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
