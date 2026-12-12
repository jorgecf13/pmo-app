import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.express as px

# Configuración de página
st.set_page_config(page_title="Sistema PMO INTEGRA", layout="wide", page_icon="🏗️")

# --- CONEXIÓN A GOOGLE SHEETS ---
@st.cache_resource
def conectar_google():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    )
    gc = gspread.authorize(creds)
    # REEMPLAZA ESTO CON TU ID DE SHEET
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

try:
    libro = conectar_google()

    # --- BARRA LATERAL: SELECCIÓN DE ROL ---
    st.sidebar.image("https://cdn-icons-png.flaticon.com/512/2622/2622768.png", width=80)
    st.sidebar.header("Control de Accesos")
    rol = st.sidebar.selectbox(
        "Selecciona tu rol:",
        [
            "PMO (Tablero Ejecutivo)", 
            "PMO (Cargar Itemizado)", 
            "Logística (Compras CS)", 
            "Ingeniero de Campo (RS)", 
            "Tareador (TH)"
        ]
    )
    st.sidebar.info(f"Conectado como: **{rol}**")

    # =========================================================================
    # 1. VISTA: PMO (DASHBOARD Y TABLERO)
    # =========================================================================
    if rol == "PMO (Tablero Ejecutivo)":
        st.markdown("""
        <div style="background-color:#03303A; padding:20px; border-radius:10px; color:white; margin-bottom:20px;">
            <h1 style="margin:0; font-family: Georgia, serif;">Tablero Ejecutivo PMO</h1>
            <p style="margin:0; color:#51D6C5;">Resumen de la cartera, costos y control de productividad</p>
        </div>
        """, unsafe_allow_html=True)

        tab_cartera, tab_costos, tab_avance, tab_isp = st.tabs(["📊 Cartera", "💰 Costos (CS)", "📈 Avance (RS)", "⚙️ Productividad (ISP)"])

        with tab_cartera:
            st.subheader("Indicadores Clave (KPIs)")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("CPI Cartera", "0.98", "-0.02")
            col2.metric("SPI Cartera", "0.94", "-0.05")
            col3.metric("PPC Global", "71%", "-4%")
            col4.metric("Margen R.O.", "-0,4 pt", "-1.2 pt", delta_color="inverse")
            st.info("Los KPIs mostrados arriba son simulados. Los gráficos de abajo usan datos reales.")

        with tab_costos:
            st.subheader("Resumen de Compras y Servicios")
            df_compras = pd.DataFrame(libro.worksheet("Registro_CS").get_all_records())
            if not df_compras.empty:
                df_compras['Total_con_IGV'] = pd.to_numeric(df_compras['Total_con_IGV'], errors='coerce')
                st.metric("Total Ejecutado (S/)", f"S/ {df_compras['Total_con_IGV'].sum():,.2f}")
                st.dataframe(df_compras[['Fecha_Doc', 'Proveedor', 'Subfase', 'Total_con_IGV', 'Estado_Pago']], use_container_width=True)
            else:
                st.info("No hay compras registradas.")

        with tab_avance:
            st.subheader("Curva de Avance de Metrados")
            df_partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())

            if not df_partidas.empty and not df_rs.empty:
                df_partidas['Metrado_Total'] = pd.to_numeric(df_partidas['Metrado_Total'], errors='coerce')
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')

                ejecutado = df_rs.groupby('ID_Partida')['Metrado_Ejecutado'].sum().reset_index()
                df_control = pd.merge(df_partidas, ejecutado, on='ID_Partida', how='left').fillna(0)
                df_control['% Avance'] = (df_control['Metrado_Ejecutado'] / df_control['Metrado_Total']) * 100

                fig = px.bar(df_control, x='Descripcion', y=['Metrado_Total', 'Metrado_Ejecutado'], barmode='group', title='Metrado Total vs Ejecutado')
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(
                    df_control[['Descripcion', 'Unidad', 'Metrado_Total', 'Metrado_Ejecutado', '% Avance']],
                    column_config={"% Avance": st.column_config.ProgressColumn("% Avance", format="%.1f%%", min_value=0, max_value=100)}, 
                    use_container_width=True
                )

        with tab_isp:
            st.subheader("Índice de Productividad (ISP)")
            st.write("Calculado cruzando Horas Hombre (TH) y Metrado Ejecutado (RS) por Partida.")
            df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())
            df_th = pd.DataFrame(libro.worksheet("Registro_TH").get_all_records())

            if not df_rs.empty and not df_th.empty:
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                df_th['Total_HH'] = pd.to_numeric(df_th['Total_HH'], errors='coerce')

                metrados = df_rs.groupby('ID_Partida')['Metrado_Ejecutado'].sum().reset_index()
                hh = df_th.groupby('ID_Partida')['Total_HH'].sum().reset_index()

                df_isp = pd.merge(metrados, hh, on='ID_Partida', how='inner')
                df_isp['ISP (HH/und)'] = df_isp['Total_HH'] / df_isp['Metrado_Ejecutado']

                st.dataframe(df_isp, use_container_width=True)
                fig_isp = px.bar(df_isp, x='ID_Partida', y='ISP (HH/und)', title='ISP por Partida (Menor es mejor)', color='ISP (HH/und)', color_continuous_scale='RdYlGn_r')
                st.plotly_chart(fig_isp, use_container_width=True)
            else:
                st.info("Faltan datos en RS o TH para calcular el ISP.")

    # =========================================================================
    # 2. VISTA: PMO (CARGA MASIVA DE ITEMIZADO)
    # =========================================================================
    elif rol == "PMO (Cargar Itemizado)":
        st.header("📤 Carga Masiva de Itemizado de Partidas")
        st.write("Sube un Excel con las columnas: ID_Partida, Proyecto, Codigo_Subfase, Descripcion, Unidad, Metrado_Total, Precio_Unitario.")
        
        archivo_excel = st.file_uploader("Sube tu archivo Excel (.xlsx)", type=["xlsx"])
        
        if archivo_excel is not None:
            # Limpieza de columnas vacías generadas por Excel
            df_excel = pd.read_excel(archivo_excel, usecols=lambda x: not str(x).startswith('Unnamed'))
            st.write("**Vista previa:**")
            st.dataframe(df_excel.head(10))
            
            if st.button("🚀 Guardar en Base de Datos"):
                hoja_partidas = libro.worksheet("Maestro_Partidas")
                df_excel = df_excel.fillna("").astype(str)
                filas = df_excel.values.tolist()
                
                if filas:
                    with st.spinner('Cargando datos a Google Sheets en lote...'):
                        hoja_partidas.append_rows(filas, value_input_option="USER_ENTERED")
                    st.success(f"✅ Se han cargado {len(filas)} partidas exitosamente.")
                else:
                    st.warning("El archivo no contiene filas válidas.")

    # =========================================================================
    # 3. VISTA: LOGÍSTICA (COMPRAS Y SERVICIOS CS)
    # =========================================================================
    elif rol == "Logística (Compras CS)":
        st.header("🧾 Registro de Compras y Servicios (CS)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        fases = pd.DataFrame(libro.worksheet("Plan_Fases").get_all_records())
        hoja_cs = libro.worksheet("Registro_CS")

        st.subheader("1. Datos del Documento")
        col1, col2, col3 = st.columns(3)
        with col1:
            fecha_doc = st.date_input("Fecha del documento", date.today())
            tipo_doc = st.selectbox("Tipo de documento", ["FACTURA", "RECIBO", "NOTA DE CRÉDITO"])
            nro_doc = st.text_input("N° de documento (ej. F001-3000)")
        with col2:
            ruc = st.text_input("RUC")
            proveedor = st.text_input("Proveedor")
            proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
        with col3:
            tipo_gasto = st.selectbox("Tipo de gasto", ["Servicio", "Concreto premezclado", "Alquiler de equipo", "Material directo"])
            
            # Prefijo dinámico
            prefijo_proyecto = proyectos[proyectos["Nombre_Proyecto"] == proyecto_sel]["Prefijo"].values[0]
            fases['Opcion_Visible'] = prefijo_proyecto.astype(str) + "." + fases['Codigo_Subfase'].astype(str) + " - " + fases['Descripcion'].astype(str)
            subfase_seleccionada = st.selectbox("Subfase (Plan de Fases)", fases['Opcion_Visible'].tolist())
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

        if st.button("💾 Registrar Documento", type="primary", use_container_width=True):
            if proveedor and nro_doc and monto_sin_igv > 0:
                codigo_completo = subfase_seleccionada.split(" - ")[0]
                
                # Cálculos automáticos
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
                st.success(f"✅ Documento {nro_doc} guardado.")
            else:
                st.error("Llena los campos obligatorios.")

    # =========================================================================
    # 4. VISTA: INGENIERO DE CAMPO (REPORTE SEMANAL RS)
    # =========================================================================
    elif rol == "Ingeniero de Campo (RS)":
        st.header("📝 Reporte Diario de Avance (RS)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        hoja_rs = libro.worksheet("Registro_RS")

        st.subheader("1. Identificación de la Partida")
        col1, col2 = st.columns(2)
        with col1:
            fecha_reporte = st.date_input("Fecha del reporte", date.today())
            proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
        
        with col2:
            partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_sel]
            
            if partidas_proyecto.empty:
                st.warning("No hay partidas registradas para este proyecto. Pide a la PMO que cargue el itemizado.")
                datos_partida = None
            else:
                partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                partida_sel = st.selectbox("Partida de Control", partidas_proyecto['Opcion'].tolist())
                
                datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                metrado_total = float(datos_partida['Metrado_Total'])
                unidad = datos_partida['Unidad']

                # Historial de avance
                df_hist = pd.DataFrame(hoja_rs.get_all_records())
                if not df_hist.empty:
                    df_hist['Metrado_Ejecutado'] = pd.to_numeric(df_hist['Metrado_Ejecutado'], errors='coerce')
                    ejecutado_actual = df_hist[df_hist['ID_Partida'] == datos_partida['ID_Partida']]['Metrado_Ejecutado'].sum()
                else:
                    ejecutado_actual = 0

                # Barra de progreso visual
                st.write(f"**Metrado Meta:** {metrado_total} {unidad} | **Ejecutado:** {ejecutado_actual} {unidad}")
                progreso_actual = min(ejecutado_actual / metrado_total, 1.0) if metrado_total > 0 else 0
                st.progress(progreso_actual)

        if datos_partida is not None:
            st.subheader("2. Registro de Ejecución")
            col3, col4 = st.columns(2)
            with col3:
                metrado = st.number_input(f"Metrado Ejecutado Hoy ({unidad})", min_value=0.0, step=1.0)
            with col4:
                clima = st.selectbox("Clima", ["Bueno", "Lluvia", "Frío extremo", "Calor extremo"])
                obs_campo = st.text_input("Observaciones (Opcional)")

            if st.button("💾 Guardar Reporte Diario", type="primary", use_container_width=True):
                if metrado > 0:
                    nueva_fila = [str(fecha_reporte), proyecto_sel, datos_partida['ID_Partida'], str(metrado), clima, obs_campo]
                    hoja_rs.append_row(nueva_fila)
                    st.success(f"✅ Avance registrado: {(metrado/metrado_total)*100:.1f}% de la partida hoy.")
                else:
                    st.error("El metrado debe ser mayor a 0.")

    # =========================================================================
    # 5. VISTA: TAREADOR (HORAS HOMBRE TH)
    # =========================================================================
    elif rol == "Tareador (TH)":
        st.header("⏱️ Tareo Diario (Horas Hombre)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        hoja_th = libro.worksheet("Registro_TH")

        st.subheader("1. Ubicación de la Partida")
        col1, col2 = st.columns(2)
        with col1:
            fecha_tareo = st.date_input("Fecha del Tareo", date.today())
            proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
        with col2:
            partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_sel]
            if not partidas_proyecto.empty:
                partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                partida_sel = st.selectbox("Partida de Control", partidas_proyecto['Opcion'].tolist())
                datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]

        st.subheader("2. Detalle de Horas Hombre")
        col3, col4, col5 = st.columns(3)
        with col3:
            num_personas = st.number_input("N° de Personas", min_value=1, step=1)
            horas_efectivas = st.number_input("Horas Efectivas (por persona)", min_value=0.5, step=0.5, value=8.5)
        with col4:
            total_hh = num_personas * horas_efectivas
            st.info(f"Total HH calculadas: {total_hh}")
        with col5:
            obs_tareo = st.text_input("Observaciones (Opcional)")

        if st.button("💾 Guardar Tareo Diario", type="primary", use_container_width=True):
            if not partidas_proyecto.empty:
                nueva_fila = [str(fecha_tareo), proyecto_sel, datos_partida['ID_Partida'], str(num_personas), str(horas_efectivas), str(total_hh), obs_tareo]
                hoja_th.append_row(nueva_fila)
                st.success(f"✅ Tareo guardado. Se registraron {total_hh} HH.")
            else:
                st.error("Selecciona una partida válida.")

except Exception as e:
    st.error(f"Error de conexión o datos: {e}")
    st.info("Revisa que las pestañas en Google Sheets tengan los nombres y encabezados exactos.")
