import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date
import plotly.express as px
import plotly.graph_objects as go

# =========================================================================
# CONFIGURACIÓN INICIAL Y ESTILOS
# =========================================================================
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

def local_css():
    st.markdown("""
    <style>
        .stApp { background-color: #f4f6f9; }
        
        /* Barra Lateral Oscura */
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        /* Selector de proyectos legible */
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important;
            color: #03303A !important;
            font-weight: 600;
        }

        /* Expanders del menú */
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
        
        /* Contenedores y Tarjetas */
        .hero-container { background: linear-gradient(135deg, #03303A 0%, #0B2D35 100%); color: white; padding: 40px; border-radius: 15px; margin-bottom: 30px; box-shadow: 0 10px 20px rgba(0,0,0,0.15); }
        .hero-container h1 { margin: 0; font-size: 2.5rem; font-family: 'Georgia', serif; }
        .hero-container p { margin: 10px 0 0 0; font-size: 1.2rem; color: #51D6C5; }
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
    # REEMPLAZA AQUÍ CON TU ID DE SHEET SI CAMBIA
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

try:
    libro = conectar_google()
    
    # Cargar Maestros Globales
    df_proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
    lista_todos_proyectos = df_proyectos["Nombre_Proyecto"].tolist() if not df_proyectos.empty else []
    
    # Cargar Usuarios
    try:
        df_usuarios = pd.DataFrame(libro.worksheet("Usuarios_Roles").get_all_records())
    except:
        df_usuarios = pd.DataFrame(columns=["Email", "Nombre", "Rol", "Proyecto_Asignado"])

    # =========================================================================
    # SISTEMA DE LOGIN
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
        st.stop()

    # =========================================================================
    # APP AUTENTICADA (VARIABLES DE SESIÓN)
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
    
    # Lógica del Selector de Proyecto (Dinámico)
    if rol_actual in ["Gerencia", "PMO"]:
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
    else:
        match = [p for p in lista_todos_proyectos if p.strip().lower() == proyecto_asignado.strip().lower()]
        opciones_selector = [match[0]] if match else ["⚠️ Sin Proyecto Asignado"]

    proyecto_global = st.sidebar.selectbox("🌐 Vista de Proyecto:", opciones_selector)
    st.sidebar.markdown("---")

    if "pagina_actual" not in st.session_state:
        st.session_state.pagina_actual = "Home"

    # --- MENÚ LATERAL ---
    if st.sidebar.button("🏠 Inicio / Tablero", use_container_width=True):
        st.session_state.pagina_actual = "Home"

    def menu_boton(label, key, target_page):
        if st.button(label, key=key, use_container_width=True):
            st.session_state.pagina_actual = target_page

    if rol_actual in ["Gerencia", "PMO"]:
        with st.sidebar.expander("📅 Planeamiento"):
            menu_boton("Cronograma y Curvas S", "btn_cron", "plan_cronograma")
            menu_boton("Control PPC", "btn_ppc", "lp_ppc")
        with st.sidebar.expander("💰 Costos"):
            menu_boton("Resultado Operativo (RO)", "btn_ro", "cost_ro")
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
        st.session_state.pagina_actual = "Home" # Reset page on logout
        st.rerun()

    # =========================================================================
    # RENDERIZADO DE VISTAS
    # =========================================================================
    pagina = st.session_state.pagina_actual
    es_portafolio = (proyecto_global == "📊 Portafolio Global (Todos)")

    # --- 1. HOME / TABLERO ---
    if pagina == "Home":
        st.markdown(f"<div class='hero-container'><h1>Hola, {nombre_actual.split()[0]}</h1><p>Estás viendo: <b>{proyecto_global}</b></p></div>", unsafe_allow_html=True)
        
        if "⚠️" in proyecto_global:
            st.error("⚠️ Tu usuario no tiene un proyecto válido asignado. Pide a la PMO que verifique la hoja 'Usuarios_Roles'.")
            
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
            # Resumen de un solo proyecto
            st.subheader(f"Resumen del Proyecto: {proyecto_global}")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Avance Físico", "77%", "2%")
            col2.metric("CPI (Costo)", "0.97", "-0.03", delta_color="inverse")
            col3.metric("SPI (Plazo)", "0.93", "-0.07", delta_color="inverse")
            col4.metric("Margen R.O.", "15.3%", "-0.7 pt", delta_color="inverse")
            st.info("Aquí se cargarían los gráficos de Curva S específicos de esta obra.")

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
                    # Bloqueado al proyecto del usuario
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
                        from datetime import timedelta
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
        
        tab_pres, tab_fases, tab_crono = st.tabs(["1. Presupuesto (PP-001)", "2. Plan de Fases (PF-001)", "3. Cronograma (RS-001)"])
        
        # 5.1 Carga Presupuesto
        with tab_pres:
            st.subheader("Cargar Presupuesto Venta y Meta")
            file_pres = st.file_uploader("Sube el archivo INT-PC-PP-001 (.xlsx)", type=["xlsx"], key="file_pres")
            if file_pres is not None:
                if st.button("💾 Procesar y Guardar Presupuesto", key="btn_save_pres"):
                    with st.spinner("Extrayendo itemizado del Excel..."):
                        try:
                            df_pres = pd.read_excel(file_pres, sheet_name="Presupuesto", skiprows=8)
                            df_pres = df_pres.dropna(subset=['Ítem S10'])
                            
                            # Seleccionar columnas según formato INTEGRA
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
                            # Opcional: hoja_partidas.clear() si quieres borrar lo anterior
                            filas = df_clean.values.tolist()
                            hoja_partidas.append_rows(filas, value_input_option="USER_ENTERED")
                            
                            st.success(f"✅ Se cargaron {len(filas)} partidas exitosamente para el proyecto {proyecto_global}.")
                        except Exception as e:
                            st.error(f"Error procesando el archivo: {e}")

        # 5.2 Carga Plan de Fases
        with tab_fases:
            st.subheader("Cargar Plan de Fases")
            file_fases = st.file_uploader("Sube el archivo INT-PC-PF-001 (.xlsx)", type=["xlsx"], key="file_fases")
            if file_fases is not None:
                if st.button("💾 Procesar y Guardar Fases", key="btn_save_fases"):
                    with st.spinner("Extrayendo Plan de Fases..."):
                        try:
                            df_fases = pd.read_excel(file_fases, sheet_name="Plan de fases", skiprows=7)
                            df_fases = df_fases.dropna(subset=['Subfase'])
                            
                            df_clean_fases = pd.DataFrame({
                                'Codigo_Subfase': df_fases['Subfase'].astype(str),
                                'Descripcion': df_fases['Descripción de subfase'].astype(str)
                            })
                            
                            hoja_fases = libro.worksheet("Maestro_Fases")
                            # hoja_fases.clear()
                            hoja_fases.append_rows(df_clean_fases.values.tolist(), value_input_option="USER_ENTERED")
                            
                            st.success(f"✅ Se cargaron {len(df_clean_fases)} subfases exitosamente.")
                        except Exception as e:
                            st.error(f"Error procesando el archivo: {e}")

        # 5.3 Carga Cronograma
        with tab_crono:
            st.subheader("Cargar Cronograma Base y Meta")
            file_rs = st.file_uploader("Sube el archivo INT-PC-RS-001 (.xlsx)", type=["xlsx"], key="file_rs")
            if file_rs is not None:
                if st.button("💾 Procesar y Guardar Cronograma", key="btn_save_crono"):
                    with st.spinner("Extrayendo fechas programadas..."):
                        try:
                            df_lb = pd.read_excel(file_rs, sheet_name="Programado LB", skiprows=10)
                            df_lb = df_lb.dropna(subset=['Código completo'])
                            
                            df_crono = pd.DataFrame({
                                'ID_Partida': df_lb['Código completo'].astype(str), 
                                'Fecha_Inicio_LB': pd.to_datetime(df_lb['Inicio LB'], errors='coerce'),
                                'Fecha_Fin_LB': pd.to_datetime(df_lb['Fin LB'], errors='coerce')
                            })
                            df_crono = df_crono.dropna(subset=['Fecha_Inicio_LB', 'Fecha_Fin_LB'])
                            
                            hoja_crono = libro.worksheet("Cronograma")
                            # hoja_crono.clear()
                            df_crono['Fecha_Inicio_LB'] = df_crono['Fecha_Inicio_LB'].dt.strftime('%Y-%m-%d')
                            df_crono['Fecha_Fin_LB'] = df_crono['Fecha_Fin_LB'].dt.strftime('%Y-%m-%d')
                            hoja_crono.append_rows(df_crono.values.tolist(), value_input_option="USER_ENTERED")
                            
                            st.success(f"✅ Se cargaron {len(df_crono)} partidas con fechas programadas.")
                        except Exception as e:
                            st.error(f"Error procesando el cronograma: {e}.")

    # --- 6. PMO: CRONOGRAMA Y PPC (Placeholder para completar) ---
    elif pagina == "plan_cronograma":
        st.header(f"📅 Control de Avance y PPC")
        if es_portafolio:
            st.info("Selecciona un proyecto específico en la barra lateral para ver su Curva S.")
        else:
            st.success(f"Mostrando Curvas para: {proyecto_global}")
            st.info("En el siguiente paso, cruzaremos la tabla 'Registro_RS' con 'Cronograma' para dibujar esto.")

    elif pagina == "cost_ro":
        st.header(f"📊 Resultado Operativo")
        st.info("Módulo en construcción.")

    else:
        st.info("Módulo no encontrado.")

except Exception as e:
    st.error(f"Error de conexión o datos: {e}")
    st.info("Revisa que las pestañas en Google Sheets existan y las credenciales sean correctas.")
