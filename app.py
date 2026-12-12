import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
import plotly.express as px

# Configuración básica
st.set_page_config(page_title="PMO App", layout="wide")
st.title("🏗️ Sistema de Control PMO")

# --- CONEXIÓN A GOOGLE SHEETS ---
@st.cache_data(ttl=60) # Guarda en caché por 60 segundos para que no lea tan seguido
def cargar_datos():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    )
    gc = gspread.authorize(creds)
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8'
    sh = gc.open_by_key(sheet_id)
    worksheet = sh.sheet1
    return worksheet, pd.DataFrame(worksheet.get_all_records())

try:
    worksheet, df = cargar_datos()

    # --- CREAR PESTAÑAS ---
    tab_dashboard, tab_registro = st.tabs(["📊 Dashboard PMO", "📝 Registrar Avance (Capataz)"])

    # --- PESTAÑA 1: DASHBOARD PMO ---
    with tab_dashboard:
        st.subheader("Resumen de la Cartera")
        
        if not df.empty:
            # Convertir columnas a números para los gráficos
            df['SPI'] = pd.to_numeric(df['SPI'], errors='coerce')
            
            # Métrica destacada
            col1, col2 = st.columns(2)
            with col1:
                st.metric(label="SPI Promedio de la Cartera", value=f"{df['SPI'].mean():.2f}")
            
            st.divider()

            # Gráfico de Barras (SPI por Proyecto)
            fig = px.bar(
                df, x='PROYECTO', y='SPI', 
                title='Índice de Desempeño (SPI) por Proyecto',
                color='SPI',
                color_continuous_scale=['red', 'yellow', 'green'], # Semáforo
                range_color=[0.8, 1.1] # Ajusta la escala del color
            )
            st.plotly_chart(fig, use_container_width=True)

            # Tabla de datos
            st.write("**Base de Datos Actual:**")
            st.dataframe(df, use_container_width=True)
        else:
            st.info("La base de datos está vacía.")

    # --- PESTAÑA 2: REGISTRO CAPATAZ ---
    with tab_registro:
        st.subheader("Ingreso de Reporte Diario")
        st.write("Completa los datos desde la obra:")
        
        # Formulario (no se recarga hasta que se envía)
        with st.form("formulario_reporte", clear_on_submit=True):
            col_form1, col_form2 = st.columns(2)
            with col_form1:
                nuevo_id = st.text_input("ID del Proyecto (ej. P03)")
                nuevo_proyecto = st.text_input("Nombre del Proyecto")
            with col_form2:
                nueva_fecha = st.date_input("Fecha del reporte")
                nuevo_avance = st.text_input("Avance (ej. 15%)")
                nuevo_spi = st.number_input("SPI actual", min_value=0.0, max_value=2.0, value=1.0, step=0.01)
            
            # Botón de envío
            enviado = st.form_submit_button("💾 Guardar en Base de Datos")
            
            if enviado:
                if nuevo_id and nuevo_proyecto:
                    # Agregar nueva fila al Google Sheet
                    nueva_fila = [nuevo_id, nuevo_proyecto, str(nueva_fecha), nuevo_avance, str(nuevo_spi)]
                    worksheet.append_row(nueva_fila)
                    st.success(f"✅ ¡Reporte de {nuevo_proyecto} guardado con éxito!")
                    st.info("Ve a la pestaña 'Dashboard PMO' y actualiza la página (F5) para ver los cambios.")
                else:
                    st.error("Por favor, llena el ID y el Nombre del Proyecto.")

except Exception as e:
    st.error(f"Error de conexión: {e}")
