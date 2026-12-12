import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.express as px

# Configuración básica
st.set_page_config(page_title="Tablero PMO - INTEGRA", layout="wide", page_icon="🏗️")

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

    # --- BARRA LATERAL: SELECCIÓN DE ROL ---
    st.sidebar.header("Control de Accesos")
    rol = st.sidebar.selectbox(
        "Selecciona tu rol:",
        ["PMO (Tablero Ejecutivo)", "Logística (Compras CS)", "Ingeniero de Campo (RS)", "Tareador (TH)"]
    )

    # --- VISTA 1: PMO (DASHBOARD EJECUTIVO) ---
    if rol == "PMO (Tablero Ejecutivo)":
        
        st.markdown("""
        <div style="background-color:#03303A; padding:20px; border-radius:10px; color:white; margin-bottom:20px;">
            <h1 style="margin:0; font-family: Georgia, serif;">Tablero Ejecutivo PMO</h1>
            <p style="margin:0; color:#51D6C5;">Resumen de la cartera y control de productividad</p>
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
            
            # (Gráfico de burbujas omitido por brevedad, puedes mantener el anterior)
            st.info("Gráfico de semáforo de proyectos (En construcción)")

        with tab_costos:
            st.subheader("Resumen de Compras y Servicios")
            df_compras = pd.DataFrame(libro.worksheet("Registro_CS").get_all_records())
            if not df_compras.empty:
                df_compras['Total_con_IGV'] = pd.to_numeric(df_compras['Total_con_IGV'], errors='coerce')
                st.metric("Total Ejecutado (S/)", f"S/ {df_compras['Total_con_IGV'].sum():,.2f}")
                st.dataframe(df_compras[['Fecha_Doc', 'Proveedor', 'Subfase', 'Total_con_IGV', 'Estado_Pago']], use_container_width=True)

        with tab_avance:
            st.subheader("Avance Físico Diario")
            df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())
            if not df_rs.empty:
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                # Sumar metrados por partida
                metrados = df_rs.groupby('Partida_Detalle')['Metrado_Ejecutado'].sum().reset_index()
                fig = px.bar(metrados, x='Partida_Detalle', y='Metrado_Ejecutado', title='Metrado Ejecutado Acumulado')
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(df_rs, use_container_width=True)

        with tab_isp:
            st.subheader("Índice de Productividad (ISP)")
            st.write("El ISP se calcula cruzando las Horas Hombre del Tareo (TH) y el Metrado del Reporte Semanal (RS).")
            
            df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())
            df_th = pd.DataFrame(libro.worksheet("Registro_TH").get_all_records())

            if not df_rs.empty and not df_th.empty:
                # Convertir a números
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                df_th['Total_HH'] = pd.to_numeric(df_th['Total_HH'], errors='coerce')

                # Agrupar metrados y HH por Subfase
                metrados_sf = df_rs.groupby('Subfase')['Metrado_Ejecutado'].sum().reset_index()
                hh_sf = df_th.groupby('Subfase')['Total_HH'].sum().reset_index()

                # Cruzar tablas (Merge)
                df_isp = pd.merge(metrados_sf, hh_sf, on='Subfase', how='inner')
                
                # Calcular el ISP (HH / Metrado)
                df_isp['ISP (HH/und)'] = df_isp['Total_HH'] / df_isp['Metrado_Ejecutado']

                st.write("**Resultados por Subfase:**")
                st.dataframe(df_isp, use_container_width=True)

                # Gráfico de ISP
                fig_isp = px.bar(
                    df_isp, x='Subfase', y='ISP (HH/und)', 
                    title='ISP por Subfase (Menor es mejor)',
                    color='ISP (HH/und)', color_continuous_scale='RdYlGn_r'
                )
                st.plotly_chart(fig_isp, use_container_width=True)
            else:
                st.info("Faltan datos en el RS o en el TH para calcular el ISP.")

    # --- VISTA 2: LOGÍSTICA (CS) ---
    elif rol == "Logística (Compras CS)":
        # (Mismo código de Compras de antes)
        st.header("🧾 Registro de Compras y Servicios (CS)")
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        fases = pd.DataFrame(libro.worksheet("Plan_Fases").get_all_records())
        hoja_cs = libro.worksheet("Registro_CS")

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

        if st.button("💾 Registrar Documento", type="primary"):
            if proveedor and nro_doc and monto_sin_igv > 0:
                codigo_completo = subfase_seleccionada.split(" - ")[0]
                igv = monto_sin_igv * 0.18 if afecto_igv == "SI" else 0.0
                total_con_igv = monto_sin_igv + igv
                detraccion = monto_sin_igv * (porc_detraccion / 100)
                fecha_vencimiento = fecha_doc + timedelta(days=dias_credito)
                estado_pago = "PAGADO" if fecha_pago else ("VENCIDO" if fecha_vencimiento < date.today() else "POR PAGAR")
                recurso_corto = recurso.split(" ")[0]
                
                nueva_fila = [len(pd.DataFrame(hoja_cs.get_all_records())) + 1, str(fecha_doc), tipo_doc, nro_doc, ruc, proveedor, f"{tipo_gasto} - {codigo_completo}", tipo_gasto, codigo_completo, recurso_corto, str(monto_sin_igv), afecto_igv, str(igv), str(total_con_igv), str(detraccion), estado_pago, observaciones]
                hoja_cs.append_row(nueva_fila)
                st.success(f"✅ Documento {nro_doc} guardado.")
            else:
                st.error("Llena los campos obligatorios.")

    # --- VISTA 3: INGENIERO DE CAMPO (RS) ---
    elif rol == "Ingeniero de Campo (RS)":
        st.header("📝 Reporte Diario de Avance (RS)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        fases = pd.DataFrame(libro.worksheet("Plan_Fases").get_all_records())
        hoja_rs = libro.worksheet("Registro_RS")

        st.subheader("1. Ubicación de la Partida")
        col1, col2 = st.columns(2)
        with col1:
            fecha_reporte = st.date_input("Fecha del reporte", date.today())
            proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
        with col2:
            prefijo_proyecto = proyectos[proyectos["Nombre_Proyecto"] == proyecto_sel]["Prefijo"].values[0]
            fases['Opcion_Visible'] = prefijo_proyecto.astype(str) + "." + fases['Codigo_Subfase'].astype(str) + " - " + fases['Descripcion'].astype(str)
            subfase_seleccionada = st.selectbox("Subfase (Plan de Fases)", fases['Opcion_Visible'].tolist())

        st.subheader("2. Detalle del Avance")
        col3, col4, col5 = st.columns(3)
        with col3:
            partida_detalle = st.text_input("Partida específica (Ej: Vaciado Losa Nivel 3)")
            metrado = st.number_input("Metrado Ejecutado", min_value=0.0, step=1.0)
        with col4:
            unidad = st.selectbox("Unidad", ["m3", "m2", "ml", "und", "glb", "kg"])
        with col5:
            clima = st.selectbox("Clima", ["Bueno", "Lluvia", "Frío extremo", "Calor extremo"])
            obs_campo = st.text_input("Observaciones (Opcional)")

        if st.button("💾 Guardar Reporte Diario", type="primary", use_container_width=True):
            if partida_detalle and metrado > 0:
                codigo_subfase = subfase_seleccionada.split(" - ")[0]
                nueva_fila = [str(fecha_reporte), proyecto_sel, codigo_subfase, partida_detalle, str(metrado), unidad, clima, obs_campo]
                hoja_rs.append_row(nueva_fila)
                st.success(f"✅ Avance de '{partida_detalle}' guardado correctamente.")
            else:
                st.error("Por favor, ingresa la partida y un metrado mayor a 0.")

    # --- VISTA 4: TAREADOR (TH) ---
    elif rol == "Tareador (TH)":
        st.header("⏱️ Tareo Diario (Horas Hombre)")
        
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        fases = pd.DataFrame(libro.worksheet("Plan_Fases").get_all_records())
        hoja_th = libro.worksheet("Registro_TH")

        st.subheader("1. Ubicación de la Subfase")
        col1, col2 = st.columns(2)
        with col1:
            fecha_tareo = st.date_input("Fecha del Tareo", date.today())
            proyecto_sel = st.selectbox("Proyecto", proyectos["Nombre_Proyecto"].tolist())
        with col2:
            prefijo_proyecto = proyectos[proyectos["Nombre_Proyecto"] == proyecto_sel]["Prefijo"].values[0]
            fases['Opcion_Visible'] = prefijo_proyecto.astype(str) + "." + fases['Codigo_Subfase'].astype(str) + " - " + fases['Descripcion'].astype(str)
            subfase_seleccionada = st.selectbox("Subfase (Plan de Fases)", fases['Opcion_Visible'].tolist())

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
            codigo_subfase = subfase_seleccionada.split(" - ")[0]
            nueva_fila = [
                str(fecha_tareo), proyecto_sel, codigo_subfase, 
                str(num_personas), str(horas_efectivas), str(total_hh), obs_tareo
            ]
            hoja_th.append_row(nueva_fila)
            st.success(f"✅ Tareo guardado. Se registraron {total_hh} HH en la subfase {codigo_subfase}.")

except Exception as e:
    st.error(f"Error de conexión: {e}")
    st.info("Asegúrate de tener creadas las pestañas Registro_RS y Registro_TH con los encabezados correctos.")
