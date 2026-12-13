import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.graph_objects as go
import plotly.express as px
import json
import streamlit.components.v1 as components

# =========================================================================
# CONFIGURACIÓN INICIAL Y ESTILOS (CSS)
# =========================================================================
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

def local_css():
    st.markdown("""
    <style>
        .stApp { background-color: #f3f6f6; }
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        /* Selector de proyectos legible */
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important; color: #03303A !important; font-weight: 600;
        }
        
        /* Menús desplegables (Expanders) */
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
        
        /* Formularios y Tarjetas */
        div[data-testid="stForm"] { background-color: white; padding: 20px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border-top: 5px solid #4FB2A3; }
        
        /* Header (Hero) */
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
    # REEMPLAZA AQUÍ CON TU ID DE SHEET
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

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
    # SISTEMA DE LOGIN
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
    # APP AUTENTICADA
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
    st.sidebar.markdown("---")

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

    if st.sidebar.button("🏠 Inicio / Tablero", use_container_width=True):
        st.session_state.pagina_actual = "Home"

    def menu_boton(label, key, target_page):
        if st.button(label, key=key, use_container_width=True):
            st.session_state.pagina_actual = target_page

    # --- MENÚS POR ROL ---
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

    # --- 1. HOME / DASHBOARD (HTML D3.js Incrustado) ---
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
                
                # Reemplazos para inyectar los datos de Python en el HTML
                html_final = html_content.replace("d3.json('datos_tablero_pmo.json')", f"Promise.resolve({json_string})")
                html_final = html_final.replace('d3.json("datos_tablero_pmo.json")', f"Promise.resolve({json_string})")
                html_final = html_final.replace("fetch('datos_tablero_pmo.json')", f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")
                html_final = html_final.replace('fetch("datos_tablero_pmo.json")', f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})")
                
                inyeccion = f"<script>window.datos_pmo = {json_string};</script>"
                html_final = html_final.replace("</head>", f"{inyeccion}</head>")

                components.html(html_final, height=1600, scrolling=True)
                
            except FileNotFoundError:
                st.error(f"No se encontró el archivo '{nombre_archivo_html}' en el repositorio. Asegúrate de subirlo a GitHub.")
            except Exception as e:
                st.error(f"Error al cargar el Tablero: {e}")

    # --- 2. CAMPO: REPORTE DIARIO (RS) ---
    elif pagina == "plan_rs":
        st.header("📝 Reporte Diario de Avance (RS)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        
        try:
            partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            hoja_rs = libro.worksheet("Registro_RS")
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
                        causa = st.selectbox("Causa de No Cumplimiento", ["", "Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Clima", "Equipos"])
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
        except Exception as e:
            st.error(f"Error al cargar datos: {e}")

    # --- 3. CAMPO: TAREO (TH) ---
    elif pagina == "plan_th":
        st.header("⏱️ Tareo Diario (Horas Hombre)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        
        try:
            partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            hoja_th = libro.worksheet("Registro_TH")
            partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_global]
            
            if partidas_proyecto.empty:
                st.warning("No hay partidas cargadas para este proyecto.")
            else:
                with st.form("form_th_campo", clear_on_submit=True):
                    col1, col2 = st.columns(2)
                    with col1:
                        fecha_tareo = st.date_input("Fecha del Tareo", date.today())
                        partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                        partida_sel = st.selectbox("Actividad", partidas_proyecto['Opcion'].tolist())
                    with col2:
                        num_personas = st.number_input("N° de Personas", min_value=1, step=1)
                        horas_efectivas = st.number_input("Horas Efectivas (por persona)", min_value=0.5, step=0.5, value=8.5)
                        total_hh = num_personas * horas_efectivas
                        st.info(f"Total HH calculadas: **{total_hh}**")
                        obs = st.text_input("Observaciones (Opcional)")
                    
                    submit = st.form_submit_button("💾 Guardar Tareo")
                    
                    if submit:
                        datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                        id_partida = datos_partida['ID_Partida']
                        
                        nueva_fila = [str(fecha_tareo), proyecto_global, id_partida, str(num_personas), str(horas_efectivas), str(total_hh), obs]
                        hoja_th.append_row(nueva_fila)
                        st.success(f"✅ Tareo guardado. Se registraron {total_hh} HH.")
                        st.balloons()
        except Exception as e:
            st.error(f"Error al cargar datos: {e}")

    # --- 4. LOGÍSTICA: COMPRAS (CS) ---
    elif pagina == "log_cs":
        st.header("🧾 Registro de Compras y Servicios (CS)")
        st.write(f"Proyecto Activo: **{proyecto_global}**")
        
        try:
            hoja_cs = libro.worksheet("Registro_CS")
            
            with st.form("form_cs_log", clear_on_submit=True):
                st.subheader("1. Datos del Documento")
                col1, col2, col3 = st.columns(3)
                with col1:
                    fecha_doc = st.date_input("Fecha del documento", date.today())
                    tipo_doc = st.selectbox("Tipo de documento", ["FACTURA", "RECIBO", "NOTA DE CRÉDITO"])
                    nro_doc = st.text_input("N° de documento")
                with col2:
                    ruc = st.text_input("RUC")
                    proveedor = st.text_input("Proveedor")
                    st.text_input("Proyecto", value=proyecto_global, disabled=True)
                with col3:
                    tipo_gasto = st.selectbox("Tipo de gasto", ["Servicio", "Concreto premezclado", "Alquiler de equipo", "Material directo"])
                    subfase = st.text_input("Subfase (Código)")
                    recurso = st.selectbox("Recurso", ["SC (Servicios)", "MAT (Material)", "EQ (Equipo)"])

                st.subheader("2. Montos y Condiciones")
                col4, col5, col6 = st.columns(3)
                with col4:
                    monto_sin_igv = st.number_input("Monto sin IGV (S/)", min_value=0.0, step=100.0)
                    afecto_igv = st.radio("Afecto a IGV (18%)", ["SI", "NO"])
                with col5:
                    porc_detraccion = st.number_input("% Detracción", min_value=0.0, max_value=100.0, step=1.0)
                    dias_credito = st.number_input("Días de crédito", min_value=0, step=1)
                with col6:
                    fecha_pago = st.date_input("Fecha de pago (opcional)", value=None)
                    observaciones = st.text_input("Observaciones")

                submit_cs = st.form_submit_button("💾 Registrar Documento")
                
                if submit_cs:
                    if proveedor and nro_doc and monto_sin_igv > 0:
                        igv = monto_sin_igv * 0.18 if afecto_igv == "SI" else 0.0
                        total_con_igv = monto_sin_igv + igv
                        detraccion = monto_sin_igv * (porc_detraccion / 100)
                        fecha_vencimiento = fecha_doc + timedelta(days=dias_credito)
                        estado_pago = "PAGADO" if fecha_pago else ("VENCIDO" if fecha_vencimiento < date.today() else "POR PAGAR")
                        recurso_corto = recurso.split(" ")[0]
                        
                        nueva_fila = [
                            len(pd.DataFrame(hoja_cs.get_all_records())) + 1, 
                            str(fecha_doc), tipo_doc, nro_doc, ruc, proveedor, 
                            f"{tipo_gasto} - {subfase}", tipo_gasto, subfase, 
                            recurso_corto, str(monto_sin_igv), afecto_igv, str(igv), 
                            str(total_con_igv), str(detraccion), estado_pago, observaciones
                        ]
                        hoja_cs.append_row(nueva_fila)
                        st.success(f"✅ Documento {nro_doc} guardado.")
                        st.balloons()
                    else:
                        st.error("Llena los campos obligatorios (Proveedor, Nro Doc, Monto).")
        except Exception as e:
            st.error(f"Error al guardar: {e}")

    # --- 5. ADMINISTRACIÓN: CARGA MASIVA (ETL) ---
    elif pagina == "admin_carga":
        st.header("⚙️ Administración y Carga de Datos Maestros")
        st.write("Sube los archivos Excel institucionales para actualizar la base de datos de la plataforma.")
        
        if es_portafolio:
            st.warning("⚠️ Debes seleccionar un proyecto ESPECÍFICO en la barra lateral izquierda antes de subir datos maestros.")
            st.stop()

        tab_pres, tab_fases, tab_crono = st.tabs(["1. Presupuesto (PP-001)", "2. Plan de Fases (PF-001)", "3. Cronograma (RS-001)"])
        
        with tab_pres:
            st.subheader(f"Cargar Presupuesto para: {proyecto_global}")
            file_pres = st.file_uploader("Sube el archivo INT-PC-PP-001 (.xlsx)", type=["xlsx"], key="file_pres")
            if file_pres is not None:
                if st.button("💾 Procesar y Guardar Presupuesto", key="btn_save_pres"):
                    with st.spinner("Extrayendo itemizado del Excel..."):
                        try:
                            df_pres = pd.read_excel(file_pres, sheet_name="Presupuesto", skiprows=8)
                            df_pres.columns = df_pres.columns.astype(str).str.strip()
                            df_pres = df_pres.dropna(subset=['Ítem S10'])
                            
                            df_clean = pd.DataFrame({
                                'ID_Partida': df_pres['Ítem S10'].astype(str),
                                'Proyecto': proyecto_global, 
                                'Codigo_Subfase': df_pres['Subfase'].astype(str),
                                'Descripcion': df_pres['Descripción de la partida'].astype(str),
                                'Unidad': df_pres['Und'].astype(str),
                                'Metrado_Total': pd.to_numeric(df_pres['Metrado'], errors='coerce').fillna(0),
                                'Precio_Unitario': pd.to_numeric(df_pres['P.U. venta (S/)'], errors='coerce').fillna(0),
                                'Metrado_Meta': pd.to_numeric(df_pres['Metrado'], errors='coerce').fillna(0), 
                                'Precio_Meta': pd.to_numeric(df_pres['P.U. meta (S/)'], errors='coerce').fillna(0)
                            })
                            
                            hoja_partidas = libro.worksheet("Maestro_Partidas")
                            filas = df_clean.values.tolist()
                            hoja_partidas.append_rows(filas, value_input_option="USER_ENTERED")
                            
                            st.success(f"✅ Se cargaron {len(filas)} partidas exitosamente para el proyecto {proyecto_global}.")
                        except Exception as e:
                            st.error(f"Error procesando el archivo: {e}")

        with tab_fases:
            st.subheader("Cargar Plan de Fases")
            file_fases = st.file_uploader("Sube el archivo INT-PC-PF-001 (.xlsx)", type=["xlsx"], key="file_fases")
            if file_fases is not None:
                if st.button("💾 Procesar y Guardar Fases", key="btn_save_fases"):
                    with st.spinner("Extrayendo Plan de Fases..."):
                        try:
                            xls = pd.ExcelFile(file_fases)
                            hoja_correcta = next((s for s in xls.sheet_names if "fases" in s.lower()), None)
                            
                            if not hoja_correcta:
                                st.error("No se encontró ninguna pestaña con la palabra 'fases' en el Excel.")
                            else:
                                df_fases = pd.read_excel(file_fases, sheet_name=hoja_correcta, skiprows=7)
                                df_fases.columns = df_fases.columns.astype(str).str.strip()
                                df_fases = df_fases.dropna(subset=['Subfase'])
                                
                                df_clean_fases = pd.DataFrame({
                                    'Codigo_Subfase': df_fases['Subfase'].astype(str),
                                    'Descripcion': df_fases['Descripción de subfase'].astype(str)
                                })
                                
                                hoja_fases = libro.worksheet("Maestro_Fases")
                                hoja_fases.append_rows(df_clean_fases.values.tolist(), value_input_option="USER_ENTERED")
                                
                                st.success(f"✅ Se cargaron {len(df_clean_fases)} subfases exitosamente.")
                        except Exception as e:
                            st.error(f"Error procesando el archivo: {e}")

        with tab_crono:
            st.subheader("Cargar Cronograma Base y Meta")
            file_rs = st.file_uploader("Sube el archivo INT-PC-RS-001 (.xlsx)", type=["xlsx"], key="file_rs")
            if file_rs is not None:
                if st.button("💾 Procesar y Guardar Cronograma", key="btn_save_crono"):
                    with st.spinner("Extrayendo fechas programadas..."):
                        try:
                            xls_rs = pd.ExcelFile(file_rs)
                            hoja_lb = next((s for s in xls_rs.sheet_names if "programado lb" in s.lower()), None)
                            
                            if not hoja_lb:
                                st.error("No se encontró la hoja 'Programado LB' en el Excel.")
                            else:
                                df_lb = pd.read_excel(file_rs, sheet_name=hoja_lb, skiprows=10)
                                df_lb.columns = df_lb.columns.astype(str).str.strip()
                                
                                col_id = next((c for c in df_lb.columns if "completo" in c.lower()), None)
                                col_inicio = next((c for c in df_lb.columns if "inicio" in c.lower()), None)
                                col_fin = next((c for c in df_lb.columns if "fin" in c.lower()), None)
                                
                                if not all([col_id, col_inicio, col_fin]):
                                    st.error(f"No se encontraron las columnas necesarias. Columnas disponibles: {list(df_lb.columns)}")
                                else:
                                    df_crono = pd.DataFrame({
                                        'ID_Partida': df_lb[col_id].astype(str), 
                                        'Fecha_Inicio_LB': pd.to_datetime(df_lb[col_inicio], errors='coerce'),
                                        'Fecha_Fin_LB': pd.to_datetime(df_lb[col_fin], errors='coerce')
                                    })
                                    df_crono = df_crono.dropna(subset=['ID_Partida', 'Fecha_Inicio_LB', 'Fecha_Fin_LB'])
                                    
                                    hoja_crono = libro.worksheet("Cronograma")
                                    df_crono['Fecha_Inicio_LB'] = df_crono['Fecha_Inicio_LB'].dt.strftime('%Y-%m-%d')
                                    df_crono['Fecha_Fin_LB'] = df_crono['Fecha_Fin_LB'].dt.strftime('%Y-%m-%d')
                                    hoja_crono.append_rows(df_crono.values.tolist(), value_input_option="USER_ENTERED")
                                    
                                    st.success(f"✅ Se cargaron {len(df_crono)} partidas con fechas programadas.")
                        except Exception as e:
                            st.error(f"Error procesando el cronograma: {e}")

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
