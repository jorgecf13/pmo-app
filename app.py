import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.express as px
import plotly.graph_objects as go

# Configuración de página (Debe ser lo primero)
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️")

# --- INYECCIÓN DE CSS PERSONALIZADO ---
def local_css():
    st.markdown("""
    <style>
        /* Fondo general */
        .stApp {
            background-color: #f4f6f9;
        }
        
        /* Barra lateral */
        [data-testid="stSidebar"] {
            background-color: #03303A; /* Verde oscuro INTEGRA */
            color: white;
        }
        [data-testid="stSidebar"] * {
            color: white !important;
        }
        
        /* Botones principales */
        .stButton>button {
            background-color: #4FB2A3; /* Turquesa INTEGRA */
            color: white;
            border-radius: 8px;
            border: none;
            padding: 10px 24px;
            font-weight: bold;
            transition: 0.3s;
        }
        .stButton>button:hover {
            background-color: #3a8a7d;
            color: white;
        }
        
        /* Tarjetas (Contenedores con borde) */
        div[data-testid="stForm"] {
            background-color: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.05);
            border-top: 5px solid #4FB2A3;
        }
        
        /* Títulos de pestañas */
        .stTabs [data-baseweb="tab-list"] {
            gap: 24px;
            background-color: white;
            padding: 10px 20px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }
        .stTabs [data-baseweb="tab"] {
            height: 50px;
            white-space: pre-wrap;
            background-color: transparent;
            border-radius: 4px 4px 0px 0px;
            gap: 1px;
            padding-top: 10px;
            padding-bottom: 10px;
            font-weight: 600;
            color: #03303A;
        }
        .stTabs [aria-selected="true"] {
            background-color: #e6f4f1;
            color: #4FB2A3 !important;
            border-bottom: 3px solid #4FB2A3;
        }
        
        /* Ocultar marca de agua de Streamlit */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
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

    # --- BARRA LATERAL CORPORATIVA ---
    # Usamos st.image para cargar el logo. Si no tienes 'logo.png', mostrará un ícono genérico.
    try:
        st.sidebar.image("logo.png", use_column_width=True)
    except:
        st.sidebar.title("🏗️ INTEGRA")
    
    st.sidebar.markdown("---")
    st.sidebar.subheader("Menú Principal")
    
    # Usamos radio buttons en lugar de selectbox para que parezca un menú de app real
    rol = st.sidebar.radio(
        "Selecciona tu módulo:",
        [
            "📊 PMO - Tablero Ejecutivo", 
            "📤 PMO - Cargar Itemizado", 
            "📝 Campo - Reporte Diario (RS)", 
            "⏱️ Campo - Tareo (TH)", 
            "💰 Logística - Compras (CS)"
        ]
    )
    
    st.sidebar.markdown("---")
    st.sidebar.info("Desarrollado por la PMO - INTEGRA Consultoría & Construcción")

    # =========================================================================
    # 1. VISTA: PMO (TABLERO EJECUTIVO AVANZADO)
    # =========================================================================
    if rol == "📊 PMO - Tablero Ejecutivo":
        st.markdown("""
        <div style="background-color:#03303A; padding:25px; border-radius:12px; color:white; margin-bottom:30px; box-shadow: 0 4px 10px rgba(0,0,0,0.2);">
            <h1 style="margin:0; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; font-weight: 300;">Tablero Ejecutivo de Portafolio</h1>
            <p style="margin:5px 0 0 0; color:#51D6C5; font-size: 16px;">Control de Avance, Productividad y Alertas Tempranas</p>
        </div>
        """, unsafe_allow_html=True)

        df_partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())
        df_th = pd.DataFrame(libro.worksheet("Registro_TH").get_all_records())

        tab_resumen, tab_curva_s, tab_pareto, tab_isp = st.tabs(["📈 Resumen Cartera", "📊 Curva S", "📉 Pareto (Causas)", "⚙️ Productividad (ISP)"])

        with tab_resumen:
            st.subheader("Semáforo de Proyectos (CPI vs SPI)")
            df_burbujas = pd.DataFrame({
                'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
                'SPI': [0.93, 0.87, 0.98, 0.96],
                'CPI': [0.97, 0.99, 1.01, 0.94],
                'Presupuesto': [19000, 22300, 14100, 28500],
                'Estado': ['Ámbar', 'Rojo', 'Verde', 'Rojo']
            })
            
            fig_burbujas = px.scatter(
                df_burbujas, x='SPI', y='CPI', size='Presupuesto', color='Estado',
                hover_name='Proyecto', text='Proyecto',
                color_discrete_map={'Verde': '#2e8b57', 'Ámbar': '#c98a00', 'Rojo': '#c0392b'},
                size_max=45
            )
            fig_burbujas.add_vline(x=1.0, line_dash="dash", line_color="gray")
            fig_burbujas.add_hline(y=1.0, line_dash="dash", line_color="gray")
            fig_burbujas.update_traces(textposition='top center')
            st.plotly_chart(fig_burbujas, use_container_width=True)

        with tab_curva_s:
            st.subheader("Curva S de Avance Económico (Valor Ganado)")
            if not df_partidas.empty and not df_rs.empty and 'ID_Partida' in df_rs.columns:
                df_partidas['Precio_Unitario'] = pd.to_numeric(df_partidas['Precio_Unitario'], errors='coerce')
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                
                df_merge = pd.merge(df_rs, df_partidas[['ID_Partida', 'Precio_Unitario']], on='ID_Partida', how='left')
                df_merge['Valor_Ganado'] = df_merge['Metrado_Ejecutado'] * df_merge['Precio_Unitario']
                
                df_merge['Fecha'] = pd.to_datetime(df_merge['Fecha'], errors='coerce')
                df_curva = df_merge.groupby('Fecha')['Valor_Ganado'].sum().reset_index().sort_values('Fecha')
                df_curva['Acumulado'] = df_curva['Valor_Ganado'].cumsum()

                fig_curva = go.Figure()
                fig_curva.add_trace(go.Scatter(x=df_curva['Fecha'], y=df_curva['Acumulado'], mode='lines+markers', name='Valor Ganado (Real)', line=dict(color='#4FB2A3', width=4)))
                fig_curva.update_layout(title='Avance Económico en el Tiempo', xaxis_title='Fecha', yaxis_title='Soles Acumulados (S/)')
                st.plotly_chart(fig_curva, use_container_width=True)

        with tab_pareto:
            st.subheader("Pareto de Causas de No Cumplimiento")
            if not df_rs.empty and 'Causa_No_Cumplimiento' in df_rs.columns:
                df_causas = df_rs['Causa_No_Cumplimiento'].value_counts().reset_index()
                df_causas.columns = ['Causa', 'Frecuencia']
                df_causas = df_causas[df_causas['Causa'] != ""]

                if not df_causas.empty:
                    fig_pareto = go.Figure()
                    fig_pareto.add_trace(go.Bar(x=df_causas['Causa'], y=df_causas['Frecuencia'], name='Frecuencia', marker_color='#1F4E79'))
                    df_causas['Acumulado'] = df_causas['Frecuencia'].cumsum() / df_causas['Frecuencia'].sum() * 100
                    fig_pareto.add_trace(go.Scatter(x=df_causas['Causa'], y=df_causas['Acumulado'], name='% Acumulado', yaxis='y2', line=dict(color='#C2453A', width=3)))
                    fig_pareto.update_layout(yaxis=dict(title='Frecuencia'), yaxis2=dict(title='% Acumulado', overlaying='y', side='right', range=[0, 105]))
                    st.plotly_chart(fig_pareto, use_container_width=True)
                else:
                    st.info("Aún no se han registrado causas de no cumplimiento.")

        with tab_isp:
            st.subheader("Índice de Productividad (ISP)")
            if not df_rs.empty and not df_th.empty and 'ID_Partida' in df_rs.columns and 'ID_Partida' in df_th.columns:
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                df_th['Total_HH'] = pd.to_numeric(df_th['Total_HH'], errors='coerce')

                metrados = df_rs.groupby('ID_Partida')['Metrado_Ejecutado'].sum().reset_index()
                hh = df_th.groupby('ID_Partida')['Total_HH'].sum().reset_index()

                df_isp = pd.merge(metrados, hh, on='ID_Partida', how='inner')
                df_isp['ISP (HH/und)'] = df_isp['Total_HH'] / df_isp['Metrado_Ejecutado']
                df_isp = pd.merge(df_isp, df_partidas[['ID_Partida', 'Descripcion']], on='ID_Partida', how='left')

                fig_isp = px.bar(df_isp, x='Descripcion', y='ISP (HH/und)', title='ISP por Actividad', color='ISP (HH/und)', color_continuous_scale='RdYlGn_r')
                st.plotly_chart(fig_isp, use_container_width=True)
                st.dataframe(df_isp[['ID_Partida', 'Descripcion', 'Total_HH', 'Metrado_Ejecutado', 'ISP (HH/und)']], use_container_width=True)

    # =========================================================================
    # 2. VISTA: PMO (CARGA MASIVA)
    # =========================================================================
    elif rol == "📤 PMO - Cargar Itemizado":
        st.header("📤 Carga Masiva de Itemizado")
        
        with st.container():
            archivo_excel = st.file_uploader("Sube tu archivo Excel (.xlsx) con las columnas requeridas", type=["xlsx"])
            
            if archivo_excel is not None:
                df_excel = pd.read_excel(archivo_excel, usecols=lambda x: not str(x).startswith('Unnamed'))
                st.write("**Vista previa:**")
                st.dataframe(df_excel.head(5), use_container_width=True)
                
                if st.button("🚀 Guardar en Base de Datos", use_container_width=True):
                    hoja_partidas = libro.worksheet("Maestro_Partidas")
                    df_excel = df_excel.fillna("").astype(str)
                    filas = df_excel.values.tolist()
                    
                    if filas:
                        with st.spinner('Cargando datos a Google Sheets...'):
                            hoja_partidas.append_rows(filas, value_input_option="USER_ENTERED")
                        st.success(f"✅ Se han cargado {len(filas)} partidas exitosamente.")

    # =========================================================================
    # 3. VISTA: INGENIERO DE CAMPO (RS)
    # =========================================================================
    elif rol == "📝 Campo - Reporte Diario (RS)":
        st.header("📝 Reporte Diario de Avance")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        hoja_rs = libro.worksheet("Registro_RS")

        with st.container():
            col1, col2 = st.columns(2)
            with col1:
                fecha_reporte = st.date_input("Fecha del reporte", date.today())
                proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
            with col2:
                partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_sel]
                
                if partidas_proyecto.empty:
                    st.warning("No hay partidas registradas.")
                    datos_partida = None
                else:
                    partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                    partida_sel = st.selectbox("Actividad", partidas_proyecto['Opcion'].tolist())
                    
                    datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                    metrado_total = float(datos_partida['Metrado_Total'])
                    unidad = datos_partida['Unidad']

                    df_hist = pd.DataFrame(hoja_rs.get_all_records())
                    if not df_hist.empty and 'ID_Partida' in df_hist.columns:
                        df_hist['Metrado_Ejecutado'] = pd.to_numeric(df_hist['Metrado_Ejecutado'], errors='coerce')
                        ejecutado_actual = df_hist[df_hist['ID_Partida'] == datos_partida['ID_Partida']]['Metrado_Ejecutado'].sum()
                    else:
                        ejecutado_actual = 0

                    st.write(f"**Metrado Meta:** {metrado_total} {unidad} | **Ejecutado:** {ejecutado_actual} {unidad}")
                    progreso_actual = min(ejecutado_actual / metrado_total, 1.0) if metrado_total > 0 else 0
                    st.progress(progreso_actual)

        if datos_partida is not None:
            st.markdown("---")
            st.subheader("Registro de Ejecución Diaria")
            col3, col4 = st.columns(2)
            with col3:
                metrado = st.number_input(f"Metrado Ejecutado Hoy ({unidad})", min_value=0.0, step=1.0)
                clima = st.selectbox("Clima", ["Bueno", "Lluvia", "Frío extremo", "Calor extremo"])
            with col4:
                causa = st.selectbox("Causa de No Cumplimiento (si aplica)", ["", "Materiales", "Mano de obra", "Frente no liberado", "Diseño o interferencia", "Equipos", "Clima", "Subcontratista"])
                obs_campo = st.text_input("Observaciones")

            if st.button("💾 Guardar Reporte Diario", type="primary", use_container_width=True):
                if metrado > 0:
                    nueva_fila = [str(fecha_reporte), proyecto_sel, datos_partida['ID_Partida'], str(metrado), clima, causa, obs_campo]
                    hoja_rs.append_row(nueva_fila)
                    st.success(f"✅ Avance registrado exitosamente.")
                    st.balloons() # Un toque visual de confirmación
                else:
                    st.error("El metrado debe ser mayor a 0.")

    # =========================================================================
    # 4. VISTA: TAREADOR (TH)
    # =========================================================================
    elif rol == "⏱️ Campo - Tareo (TH)":
        st.header("⏱️ Tareo Diario (Horas Hombre)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        hoja_th = libro.worksheet("Registro_TH")

        with st.container():
            col1, col2 = st.columns(2)
            with col1:
                fecha_tareo = st.date_input("Fecha del Tareo", date.today())
                proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
            with col2:
                partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_sel]
                if not partidas_proyecto.empty:
                    partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                    partida_sel = st.selectbox("Actividad", partidas_proyecto['Opcion'].tolist())
                    datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]

        st.markdown("---")
        st.subheader("Detalle de Horas Hombre")
        col3, col4, col5 = st.columns(3)
        with col3:
            num_personas = st.number_input("N° de Personas", min_value=1, step=1)
            horas_efectivas = st.number_input("Horas Efectivas (por persona)", min_value=0.5, step=0.5, value=8.5)
        with col4:
            total_hh = num_personas * horas_efectivas
            st.info(f"Total HH calculadas: **{total_hh}**")
        with col5:
            obs_tareo = st.text_input("Observaciones")

        if st.button("💾 Guardar Tareo Diario", type="primary", use_container_width=True):
            if not partidas_proyecto.empty:
                nueva_fila = [str(fecha_tareo), proyecto_sel, datos_partida['ID_Partida'], str(num_personas), str(horas_efectivas), str(total_hh), obs_tareo]
                hoja_th.append_row(nueva_fila)
                st.success(f"✅ Tareo guardado. Se registraron {total_hh} HH.")
                st.balloons()

    # =========================================================================
    # 5. VISTA: LOGÍSTICA (CS)
    # =========================================================================
    elif rol == "💰 Logística - Compras (CS)":
        st.header("🧾 Registro de Compras y Servicios (CS)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        fases = pd.DataFrame(libro.worksheet("Plan_Fases").get_all_records())
        hoja_cs = libro.worksheet("Registro_CS")

        with st.container():
            st.subheader("1. Datos del Documento")
            col1, col2, col3 = st.columns(3)
            with col1:
                fecha_doc = st.date_input("Fecha del documento", date.today())
                tipo_doc = st.selectbox("Tipo de documento", ["FACTURA", "RECIBO", "NOTA DE CRÉDITO"])
                nro_doc = st.text_input("N° de documento")
            with col2:
                ruc = st.text_input("RUC")
                proveedor = st.text_input("Proveedor")
                proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
            with col3:
                tipo_gasto = st.selectbox("Tipo de gasto", ["Servicio", "Concreto premezclado", "Alquiler de equipo", "Material directo"])
                prefijo_proyecto = proyectos[proyectos["Nombre_Proyecto"] == proyecto_sel]["Prefijo"].values[0]
                fases['Opcion_Visible'] = prefijo_proyecto.astype(str) + "." + fases['Codigo_Subfase'].astype(str) + " - " + fases['Descripcion'].astype(str)
                subfase_seleccionada = st.selectbox("Subfase", fases['Opcion_Visible'].tolist())
                recurso = st.selectbox("Recurso", ["SC (Servicios)", "MAT (Material)", "EQ (Equipo)"])

        with st.container():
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

        if st.button("💾 Registrar Documento de Compra", type="primary", use_container_width=True):
            if proveedor and nro_doc and monto_sin_igv > 0:
                codigo_completo = subfase_seleccionada.split(" - ")[0]
                igv = monto_sin_igv * 0.18 if afecto_igv == "SI" else 0.0
                total_con_igv = monto_sin_igv + igv
                detraccion = monto_sin_igv * (porc_detraccion / 100)
                fecha_vencimiento = fecha_doc + timedelta(days=dias_credito)
                estado_pago = "PAGADO" if fecha_pago else ("VENCIDO" if fecha_vencimiento < date.today() else "POR PAGAR")
                recurso_corto = recurso.split(" ")[0]
                
                nueva_fila = [
                    len(pd.DataFrame(hoja_cs.get_all_records())) + 1, 
                    str(fecha_doc), tipo_doc, nro_doc, ruc, proveedor, 
                    f"{tipo_gasto} - {codigo_completo}", tipo_gasto, codigo_completo, 
                    recurso_corto, str(monto_sin_igv), afecto_igv, str(igv), 
                    str(total_con_igv), str(detraccion), estado_pago, observaciones
                ]
                hoja_cs.append_row(nueva_fila)
                st.success(f"✅ Documento {nro_doc} guardado correctamente.")
                st.balloons()
            else:
                st.error("Llena los campos obligatorios.")

except Exception as e:
    st.error(f"Error de conexión o datos: {e}")
