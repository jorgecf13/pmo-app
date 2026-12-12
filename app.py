import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date
import plotly.express as px

# Configuración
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
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8' 
    return gc.open_by_key(sheet_id)

try:
    libro = conectar_google()

    # --- BARRA LATERAL ---
    st.sidebar.header("Control de Accesos")
    rol = st.sidebar.selectbox(
        "Selecciona tu rol:",
        ["PMO (Tablero)", "PMO (Cargar Itemizado)", "Ingeniero de Campo (RS)", "Tareador (TH)"]
    )

    # --- VISTA 1: PMO (DASHBOARD VISUAL) ---
    if rol == "PMO (Tablero)":
        # ... (Mismo código del dashboard visual de la respuesta anterior) ...
        st.markdown("""
        <div style="background-color:#03303A; padding:20px; border-radius:10px; color:white; margin-bottom:20px;">
            <h1 style="margin:0; font-family: Georgia, serif;">Tablero Ejecutivo PMO</h1>
            <p style="margin:0; color:#51D6C5;">Control de Avance e ISP</p>
        </div>
        """, unsafe_allow_html=True)
        
        tab_avance, tab_isp = st.tabs(["📈 Control de Avance (RS)", "⚙️ Productividad (ISP)"])
        with tab_avance:
            df_partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
            df_rs = pd.DataFrame(libro.worksheet("Registro_RS").get_all_records())

            if not df_partidas.empty and not df_rs.empty:
                df_partidas['Metrado_Total'] = pd.to_numeric(df_partidas['Metrado_Total'], errors='coerce')
                df_rs['Metrado_Ejecutado'] = pd.to_numeric(df_rs['Metrado_Ejecutado'], errors='coerce')
                ejecutado = df_rs.groupby('ID_Partida')['Metrado_Ejecutado'].sum().reset_index()
                df_control = pd.merge(df_partidas, ejecutado, on='ID_Partida', how='left').fillna(0)
                df_control['% Avance'] = (df_control['Metrado_Ejecutado'] / df_control['Metrado_Total']) * 100

                st.subheader("Curva S de Avance de Metrados")
                fig = px.bar(df_control, x='Descripcion', y=['Metrado_Total', 'Metrado_Ejecutado'], barmode='group')
                st.plotly_chart(fig, use_container_width=True)

                st.subheader("Tabla de Control Visual")
                st.dataframe(df_control[['Descripcion', 'Unidad', 'Metrado_Total', 'Metrado_Ejecutado', '% Avance']],
                    column_config={"% Avance": st.column_config.ProgressColumn("% Avance", format="%.1f%%", min_value=0, max_value=100)}, use_container_width=True)

    # --- VISTA 2: PMO (CARGAR ITEMIZADO MASIVO) ---
    elif rol == "PMO (Cargar Itemizado)":
        st.header("📤 Carga Masiva de Itemizado de Partidas")
        st.write("Sube un Excel con las columnas: ID_Partida, Proyecto, Codigo_Subfase, Descripcion, Unidad, Metrado_Total, Precio_Unitario.")
        
        archivo_excel = st.file_uploader("Sube tu archivo Excel (.xlsx)", type=["xlsx"])
        
        if archivo_excel is not None:
            df_excel = pd.read_excel(archivo_excel)
            st.write("**Vista previa de los datos a cargar:**")
            st.dataframe(df_excel.head(10))
            
            if st.button("🚀 Guardar en Base de Datos"):
                # Convertir a lista de listas para Google Sheets
                hoja_partidas = libro.worksheet("Maestro_Partidas")
                
                # Preparar datos (asegurando que no haya nulos)
                df_excel = df_excel.fillna("")
                filas = df_excel.values.tolist()
                
                # Insertar en Google Sheets (esto puede demorar unos segundos si son muchas filas)
                with st.spinner('Cargando datos a Google Sheets...'):
                    for fila in filas:
                        hoja_partidas.append_row(fila)
                st.success(f"✅ Se han cargado {len(filas)} partidas exitosamente.")

    # --- VISTA 3: INGENIERO DE CAMPO (RS) ---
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
            # EL FILTRO MÁGICO: Solo muestra las partidas del proyecto seleccionado
            partidas_proyecto = partidas[partidas['Proyecto'] == proyecto_sel]
            
            if partidas_proyecto.empty:
                st.warning("No hay partidas registradas para este proyecto. Pídele a la PMO que cargue el itemizado.")
                datos_partida = None
            else:
                partidas_proyecto['Opcion'] = partidas_proyecto['Codigo_Subfase'].astype(str) + " | " + partidas_proyecto['Descripcion']
                partida_sel = st.selectbox("Partida de Control", partidas_proyecto['Opcion'].tolist())
                
                datos_partida = partidas_proyecto[partidas_proyecto['Opcion'] == partida_sel].iloc[0]
                metrado_total = float(datos_partida['Metrado_Total'])
                unidad = datos_partida['Unidad']

                # Calcular metrado acumulado actual
                df_hist = pd.DataFrame(hoja_rs.get_all_records())
                if not df_hist.empty:
                    df_hist['Metrado_Ejecutado'] = pd.to_numeric(df_hist['Metrado_Ejecutado'], errors='coerce')
                    ejecutado_actual = df_hist[df_hist['ID_Partida'] == datos_partida['ID_Partida']]['Metrado_Ejecutado'].sum()
                else:
                    ejecutado_actual = 0

                st.write(f"**Metrado Meta:** {metrado_total} {unidad} | **Ejecutado a la fecha:** {ejecutado_actual} {unidad}")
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
                    st.success(f"✅ Avance registrado. Has avanzado un {(metrado/metrado_total)*100:.1f}% de la partida hoy.")
                else:
                    st.error("El metrado debe ser mayor a 0.")

    # --- VISTA 4: TAREADOR (TH) ---
    elif rol == "Tareador (TH)":
        # ... (El mismo código de Tareador de la respuesta anterior, usa el filtro partidas_proyecto) ...
        st.header("⏱️ Tareo Diario (Horas Hombre)")
        proyectos = pd.DataFrame(libro.worksheet("Maestro_Proyectos").get_all_records())
        partidas = pd.DataFrame(libro.worksheet("Maestro_Partidas").get_all_records())
        hoja_th = libro.worksheet("Registro_TH")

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
            nueva_fila = [str(fecha_tareo), proyecto_sel, datos_partida['ID_Partida'], str(num_personas), str(horas_efectivas), str(total_hh), obs_tareo]
            hoja_th.append_row(nueva_fila)
            st.success(f"✅ Tareo guardado. Se registraron {total_hh} HH.")

except Exception as e:
    st.error(f"Error de conexión: {e}")
