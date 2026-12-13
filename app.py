import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import json
import streamlit.components.v1 as components

# =========================================================================
# CONFIGURACIÓN INICIAL Y ESTILOS (CSS)
# =========================================================================
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

def local_css():
    st.markdown("""
    <style>
        /* 1. QUITAR MÁRGENES DE STREAMLIT PARA QUE EL IFRAME OCUPE TODO */
        .block-container { padding: 0rem !important; max-width: 100% !important; }
        iframe { width: 100% !important; min-height: 100vh; border: none; }
        
        /* 2. ESTILOS DE LA BARRA LATERAL */
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important; color: #03303A !important; font-weight: 600;
        }
        
        /* 3. MENÚS DESPLEGABLES (EXPANDERS) */
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important; color: white !important;
            border: 1px solid #1a4a55 !important; border-radius: 6px; margin-bottom: 5px; font-weight: bold;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover { background-color: #0B2D35 !important; border-color: #4FB2A3 !important; }
        
        /* 4. BOTONES Y FORMULARIOS */
        .stButton>button { background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; transition: 0.3s; }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        div[data-testid="stForm"] { background-color: white; padding: 20px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border-top: 5px solid #4FB2A3; }
        
        /* 5. HEADER (HERO) */
        .pm-hero { background: linear-gradient(135deg, #03303A 0%, #0B2D35 100%); color: white; border-radius: 10px; padding: 20px 25px; border-bottom: 4px solid #4FB2A3; margin-bottom: 20px; }
        .pm-hero h1 { margin: 0; font-family: 'Georgia', serif; font-weight: 400; font-size: 24px; color: #fff; }
        .pm-hero p { margin: 5px 0 0 0; color: #51D6C5; font-size: 14px; }
    </style>
    """, unsafe_allow_html=True)
local_css()

# =========================================================================
# CONEXIÓN A GOOGLE SHEETS Y FUNCIONES AUXILIARES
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

# CACHÉ DE 5 MINUTOS: Evita que Google Sheets bloquee la app por exceso de lectura
@st.cache_data(ttl=300)
def leer_tabla(libro, nombre_hoja):
    try:
        return pd.DataFrame(libro.worksheet(nombre_hoja).get_all_records())
    except:
        return pd.DataFrame()

def generar_datos_dashboard(libro, proyecto, es_portafolio):
    df_partidas = leer_tabla(libro, "Maestro_Partidas")
    df_rs = leer_tabla(libro, "Registro_RS")
    
    if es_portafolio:
        df_burbujas = pd.DataFrame({
            'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
            'SPI': [0.93, 0.87, 0.98, 0.96], 'CPI': [0.97, 0.99, 1.01, 0.94],
            'Presupuesto': [19000, 22300, 14100, 28500]
        })
    else:
        df_burbujas = pd.DataFrame({'Proyecto': [proyecto], 'SPI': [0.94], 'CPI': [0.97], 'Presupuesto': [20000]})
    
    df_burbujas['Estado'] = df_burbujas.apply(lambda r: 'Verde' if r['SPI']>=0.95 and r['CPI']>=0.98 else ('Rojo' if r['SPI']<0.90 or r['CPI']<0.95 else 'Ámbar'), axis=1)
    
    fechas = pd.date_range(start="2026-01-01", periods=10, freq="ME")
    df_curva = pd.DataFrame({
        "Fecha": fechas.strftime('%Y-%m-%d'),
        "Planificado": [10, 25, 45, 65, 80, 90, 95, 98, 100, 100],
        "Real": [5, 20, 40, 55, 70, 80, 85, 90, None, None]
    })
    
    df_pareto = pd.DataFrame({
        'Causa': ['Materiales', 'Mano de obra', 'Frente no liberado', 'Diseño', 'Clima'],
        'Frecuencia': [12, 8, 5, 3, 1]
    })
    
    return df_burbujas, df_curva, df_pareto

try:
    libro = conectar_google()
    
    df_proyectos = leer_tabla(libro, "Maestro_Proyectos")
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else []
    df_usuarios = leer_tabla(libro, "Usuarios_Roles")

    # =========================================================================
    # LOGIN
    # =========================================================================
    if "usuario" not in st.session_state:
        st.markdown("<div class='pm-hero' style='margin-top: 50px; text-align:center;'><h1>Acceso al Sistema PMO</h1><p>Plataforma Integral de Control - INTEGRA</p></div>", unsafe_allow_html=True)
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
    # APP AUTENTICADA Y BARRA LATERAL
    # =========================================================================
    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]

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
    
    # BOTÓN DE ACTUALIZACIÓN FORZADA
    if st.sidebar.button("🔄 Actualizar Datos Ahora", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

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
            menu_boton("Tareo (TH)", "btn_th_campo", "plan_th")
    elif rol_actual == "Logística":
        with st.sidebar.expander("📦 Almacén y Compras"):
            menu_boton("Registro de Compras (CS)", "btn_cs_log", "log_cs")

    st.sidebar.markdown("---")
    if st.sidebar.button("Cerrar Sesión", type="primary", use_container_width=True):
        del st.session_state.usuario
        st.session_state.pagina_actual = "Home"
        st.rerun()

    # =========================================================================
    # RENDERIZADO DE VISTAS
    # =========================================================================
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")

    # --- 1. HOME / DASHBOARD (HTML D3.js PANTALLA COMPLETA) ---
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
                
                # --- MAGIA 1: HACER QUE EL HTML OCUPE EL 100% ---
                html_content = html_content.replace("max-width:1280px", "max-width:100%")
                
                # --- MAGIA 2: INYECTAR DATOS ---
                html_final = html_content.replace("d3.json('datos_tablero_pmo.json')", f"Promise.resolve({json_string})")
                html_final = html_final.replace('d3.json("datos_tablero_pmo.json")', f"Promise.resolve({json_string})")
                html_final = html_final.replace("fetch('datos_tablero_pmo.json')", f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")
                html_final = html_final.replace('fetch("datos_tablero_pmo.json")', f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")
                
                inyeccion = f"<script>window.datos_pmo = {json_string};</script>"
                html_final = html_final.replace("</head>", f"{inyeccion}</head>")

                # Renderizar a pantalla completa
                components.html(html_final, height=1800, scrolling=True)
                
            except FileNotFoundError:
                st.error(f"No se encontró el archivo '{nombre_archivo_html}' en el repositorio.")
            except Exception as e:
                st.error(f"Error al cargar el Tablero: {e}")

    # (Los demás módulos: RS, TH, CS y Admin se mantienen exactamente igual que en el código anterior)
    # --- 2. CAMPO: REPORTE DIARIO (RS) ---
    elif pagina == "plan_rs":
        st.header("📝 Reporte Diario de Avance (RS)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        try:
            partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            hoja_rs = libro.worksheet("Registro_RS")
            partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_global]
            
            if partidas_proyecto.empty:
                st.warning("No hay partidas cargadas.")
            else:
                with st.form("form_rs_campo", clear_on_submit=True):
                    col1, col2 = st.columns(2)
                    with col1:
                        fecha_reporte = st.date_input("Fecha", date.today())
                        partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                        partida_sel = st.selectbox("Actividad", partidas_proyecto['Opcion'].tolist())
                    with col2:
                        metrado = st.number_input("Metrado Ejecutado", min_value=0.0)
                        causa = st.selectbox("Causa (si aplica)", ["", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipos"])
                        obs = st.text_input("Observaciones")
                    
                    if st.form_submit_button("💾 Guardar"):
                        if metrado > 0 or causa != "":
                            datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                            hoja_rs.append_row([str(fecha_reporte), proyecto_global, datos_partida['ID_Partida'], str(metrado), causa, obs])
                            st.success("✅ Guardado.")
                            st.balloons()
        except Exception as e: st.error(f"Error: {e}")

    # --- 3. CAMPO: TAREO (TH) ---
    elif pagina == "plan_th":
        st.header("⏱️ Tareo Diario (HH)")
        try:
            partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            hoja_th = libro.worksheet("Registro_TH")
            partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_global]
            
            if not partidas_proyecto.empty:
                with st.form("form_th", clear_on_submit=True):
                    col1, col2 = st.columns(2)
                    with col1:
                        fecha_tareo = st.date_input("Fecha", date.today())
                        partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                        partida_sel = st.selectbox("Actividad", partidas_proyecto['Opcion'].tolist())
                    with col2:
                        num_personas = st.number_input("N° Personas", min_value=1)
                        horas_efectivas = st.number_input("Horas (por persona)", min_value=0.5, value=8.5)
                        total_hh = num_personas * horas_efectivas
                        st.info(f"Total: **{total_hh} HH**")
                    
                    if st.form_submit_button("💾 Guardar"):
                        datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                        hoja_th.append_row([str(fecha_tareo), proyecto_global, datos_partida['ID_Partida'], str(num_personas), str(horas_efectivas), str(total_hh), ""])
                        st.success(f"✅ {total_hh} HH guardadas.")
                        st.balloons()
        except Exception as e: st.error(f"Error: {e}")

    # --- 4. LOGÍSTICA (CS) ---
    elif pagina == "log_cs":
        st.header("🧾 Registro de Compras (CS)")
        try:
            hoja_cs = libro.worksheet("Registro_CS")
            with st.form("form_cs", clear_on_submit=True):
                st.subheader("1. Documento")
                col1, col2, col3 = st.columns(3)
                with col1:
                    fecha_doc = st.date_input("Fecha", date.today())
                    tipo_doc = st.selectbox("Tipo", ["FACTURA", "RECIBO", "NOTA DE CRÉDITO"])
                    nro_doc = st.text_input("N° Doc")
                with col2:
                    ruc = st.text_input("RUC")
                    proveedor = st.text_input("Proveedor")
                    st.text_input("Proyecto", value=proyecto_global, disabled=True)
                with col3:
                    tipo_gasto = st.selectbox("Gasto", ["Servicio", "Concreto", "Alquiler", "Material"])
                    subfase = st.text_input("Subfase")
                    recurso = st.selectbox("Recurso", ["SC", "MAT", "EQ"])

                st.subheader("2. Montos")
                col4, col5, col6 = st.columns(3)
                with col4:
                    monto_sin_igv = st.number_input("Monto sin IGV", min_value=0.0)
                    afecto_igv = st.radio("IGV", ["SI", "NO"])
                with col5:
                    porc_detraccion = st.number_input("% Detracción", min_value=0.0, max_value=100.0)
                    dias_credito = st.number_input("Días Crédito", min_value=0)
                with col6:
                    fecha_pago = st.date_input("Fecha Pago (opcional)", value=None)
                    observaciones = st.text_input("Obs.")

                if st.form_submit_button("💾 Registrar"):
                    if proveedor and nro_doc and monto_sin_igv > 0:
                        igv = monto_sin_igv * 0.18 if afecto_igv == "SI" else 0.0
                        total = monto_sin_igv + igv
                        detraccion = monto_sin_igv * (porc_detraccion / 100)
                        vencimiento = fecha_doc + timedelta(days=dias_credito)
                        estado = "PAGADO" if fecha_pago else ("VENCIDO" if vencimiento < date.today() else "POR PAGAR")
                        
                        hoja_cs.append_row([
                            len(hoja_cs.get_all_records()) + 1, str(fecha_doc), tipo_doc, nro_doc, ruc, proveedor, 
                            f"{tipo_gasto} - {subfase}", tipo_gasto, subfase, recurso, str(monto_sin_igv), 
                            afecto_igv, str(igv), str(total), str(detraccion), estado, observaciones
                        ])
                        st.success("✅ Guardado.")
                        st.balloons()
        except Exception as e: st.error(f"Error: {e}")

    # --- 5. ADMINISTRACIÓN (ETL) ---
    elif pagina == "admin_carga":
        st.header("⚙️ Carga de Datos Maestros")
        if es_portafolio:
            st.warning("⚠️ Selecciona un proyecto específico en la barra lateral.")
            st.stop()

        tab1, tab2, tab3 = st.tabs(["1. Presupuesto", "2. Fases", "3. Cronograma"])
        with tab1:
            f1 = st.file_uploader("Sube PP-001 (.xlsx)", type=["xlsx"], key="f1")
            if f1 and st.button("Guardar Presupuesto"):
                try:
                    df = pd.read_excel(f1, sheet_name="Presupuesto", skiprows=8)
                    df.columns = df.columns.astype(str).str.strip()
                    df = df.dropna(subset=['Ítem S10'])
                    df_clean = pd.DataFrame({
                        'ID_Partida': df['Ítem S10'].astype(str), 'Proyecto': proyecto_global,
                        'Codigo_Subfase': df['Subfase'].astype(str), 'Descripcion': df['Descripción de la partida'].astype(str),
                        'Unidad': df['Und'].astype(str), 'Metrado_Total': pd.to_numeric(df['Metrado'], errors='coerce').fillna(0),
                        'Precio_Unitario': pd.to_numeric(df['P.U. venta (S/)'], errors='coerce').fillna(0), 'Metrado_Meta': 0, 'Precio_Meta': 0
                    })
                    libro.worksheet("Maestro_Partidas").append_rows(df_clean.values.tolist(), value_input_option="USER_ENTERED")
                    st.success("✅ Guardado.")
                except Exception as e: st.error(f"Error: {e}")

except Exception as e:
    st.error(f"Error crítico: {e}")
