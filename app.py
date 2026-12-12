import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import plotly.express as px

# Configuración básica
st.set_page_config(page_title="Sistema PMO INTEGRA", layout="wide", page_icon="🏗️")
st.title("🏗️ Sistema de Control PMO")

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
        ["PMO (Gerencia)", "Logística (Compras CS)"]
    )

    # --- VISTA 1: PMO (DASHBOARD) ---
    if rol == "PMO (Gerencia)":
        st.header("📊 Dashboard Ejecutivo - Compras y Servicios")
        
        hoja_cs = libro.worksheet("Registro_CS")
        df_compras = pd.DataFrame(hoja_cs.get_all_records())
        
        if not df_compras.empty:
            df_compras['Total_con_IGV'] = pd.to_numeric(df_compras['Total_con_IGV'], errors='coerce')
            
            col1, col2, col3 = st.columns(3)
            col1.metric("Total Compras (con IGV)", f"S/ {df_compras['Total_con_IGV'].sum():,.2f}")
            col2.metric("N° de Documentos", len(df_compras))
            
            fig = px.pie(df_compras, names='Recurso', values='Total_con_IGV', title='Distribución de Gastos por Recurso')
            st.plotly_chart(fig, use_container_width=True)
            
            st.dataframe(df_compras, use_container_width=True)
        else:
            st.info("Aún no hay compras registradas.")

    # --- VISTA 2: LOGÍSTICA (FORMULARIO CS) ---
    elif rol == "Logística (Compras CS)":
        st.header("🧾 Registro de Compras y Servicios (CS)")
        
        # Cargar datos maestros
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        fases = pd.DataFrame(libro.worksheet("Plan_Fases").get_all_records())
        hoja_cs = libro.worksheet("Registro_CS")

        with st.form("form_cs", clear_on_submit=True):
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
                
                # --- LÓGICA DE PREFIJO DINÁMICO ---
                # 1. Buscamos el prefijo del proyecto seleccionado
                prefijo_proyecto = proyectos[proyectos["Nombre_Proyecto"] == proyecto_sel]["Prefijo"].values[0]
                
                # 2. Creamos la lista de opciones agregando el prefijo delante del código de fase
                # Quedaría algo como: "01.07.02 - Coloc. concreto"
                fases['Opcion_Visible'] = prefijo_proyecto.astype(str) + "." + fases['Codigo_Subfase'].astype(str) + " - " + fases['Descripcion'].astype(str)
                lista_fases_amigable = fases['Opcion_Visible'].tolist()
                
                subfase_seleccionada = st.selectbox("Subfase (Plan de Fases)", lista_fases_amigable)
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
                    
                    # --- EXTRAER EL CÓDIGO COMPLETO DE LA SELECCIÓN ---
                    # Ejemplo: de "01.07.02 - Coloc. concreto" sacamos "01.07.02"
                    codigo_completo = subfase_seleccionada.split(" - ")[0]

                    # --- CÁLCULOS AUTOMÁTICOS ---
                    igv = monto_sin_igv * 0.18 if afecto_igv == "SI" else 0.0
                    total_con_igv = monto_sin_igv + igv
                    detraccion = monto_sin_igv * (porc_detraccion / 100)
                    
                    fecha_vencimiento = fecha_doc + timedelta(days=dias_credito)
                    
                    if fecha_pago:
                        estado_pago = "PAGADO"
                    elif fecha_vencimiento < date.today():
                        estado_pago = "VENCIDO"
                    else:
                        estado_pago = "POR PAGAR"

                    recurso_corto = recurso.split(" ")[0]
                    
                    # --- GUARDAR EN GOOGLE SHEETS ---
                    nueva_fila = [
                        len(df_compras) + 1, 
                        str(fecha_doc),
                        tipo_doc,
                        nro_doc,
                        ruc,
                        proveedor,
                        f"{tipo_gasto} - {codigo_completo}", 
                        tipo_gasto,
                        codigo_completo, # Guardamos el código completo (ej. 01.07.02)
                        recurso_corto,
                        str(monto_sin_igv),
                        afecto_igv,
                        str(igv),
                        str(total_con_igv),
                        str(detraccion),
                        estado_pago,
                        observaciones
                    ]
                    
                    hoja_cs.append_row(nueva_fila)
                    st.success(f"✅ Documento {nro_doc} guardado. Total: S/ {total_con_igv:,.2f}. Estado: {estado_pago}")
                else:
                    st.error("Por favor, llena los campos obligatorios.")

except Exception as e:
    st.error(f"Error de conexión: {e}")
    st.info("Verifica que las pestañas y encabezados estén correctos.")
