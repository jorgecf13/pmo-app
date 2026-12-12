import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials

# 1. Configuración básica de la página
st.set_page_config(page_title="Reporte PMO", layout="wide")
st.title("📊 Dashboard de Control de Proyectos (PMO)")

# 2. Conectar con Google Sheets usando los Secretos de Streamlit
# (Aquí Streamlit leerá las credenciales que configuraremos en su nube)
try:
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    )
    gc = gspread.authorize(creds)

    # ID de tu hoja (el mismo que usaste en Colab)
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8'
    
    # Leer los datos
    sh = gc.open_by_key(sheet_id)
    worksheet = sh.sheet1
    data = worksheet.get_all_records()
    df = pd.DataFrame(data)

    # 3. Mostrar los datos en la pantalla
    st.subheader("Datos actuales de la cartera")
    st.dataframe(df, use_container_width=True)

    # 4. (Opcional) Una pequeña métrica rápida
    if not df.empty:
        st.write("---")
        st.write("**Métricas Rápidas**")
        
        # Verificamos si la columna SPI existe antes de calcular
        if 'SPI' in df.columns:
            # Convertimos la columna a números por si acaso
            df['SPI'] = pd.to_numeric(df['SPI'], errors='coerce')
            promedio_spi = df['SPI'].mean()
            st.metric(label="SPI Promedio de la Cartera", value=f"{promedio_spi:.2f}")

except Exception as e:
    st.error(f"Error al conectar con Google Sheets: {e}")
    st.info("Asegúrate de haber configurado los 'Secrets' en Streamlit Cloud.")