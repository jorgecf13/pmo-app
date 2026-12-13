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
st.set_page_config(page_title="INTEGRA PMO", layout="wide", page_icon="🏗️", initial_sidebar_state="expanded")

def local_css():
    st.markdown("""
    <style>
        /* 1. OCULTAR LA BARRA SUPERIOR NEGRA DE STREAMLIT */
        header[data-testid="stHeader"] { display: none !important; }
        #MainMenu { visibility: hidden; }
        footer { visibility: hidden; }
        
        /* 2. QUITAR MÁRGENES PARA PANTALLA COMPLETA */
        .block-container { 
            padding-top: 0rem !important; 
            padding-bottom: 0rem !important; 
            padding-left: 1rem !important;
            padding-right: 1rem !important;
            max-width: 100% !important; 
        }
        iframe { 
            width: 100% !important; 
            border: none; 
        }
        
        /* 3. ESTILOS DE LA BARRA LATERAL */
        [data-testid="stSidebar"] { background-color: #03303A; color: white; }
        [data-testid="stSidebar"] * { color: white !important; }
        
        [data-testid="stSidebar"] div[data-baseweb="select"] > div {
            background-color: #ffffff !important; color: #03303A !important; font-weight: 600;
        }
        
        /* 4. MENÚS DESPLEGABLES (EXPANDERS) */
        [data-testid="stSidebar"] div[data-testid="stExpander"] details { background-color: transparent !important; border: none !important; }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary {
            background-color: transparent !important; color: white !important;
            border: 1px solid #1a4a55 !important; border-radius: 6px; margin-bottom: 5px; font-weight: bold;
        }
        [data-testid="stSidebar"] div[data-testid="stExpander"] summary:hover { background-color: #0B2D35 !important; border-color: #4FB2A3 !important; }
        
        /* 5. BOTONES Y FORMULARIOS */
        .stButton>button { background-color: #4FB2A3; color: white; border-radius: 8px; border: none; font-weight: bold; transition: 0.3s; }
        .stButton>button:hover { background-color: #3a8a7d; color: white; }
        div[data-testid="stForm"] { background-color: white; padding: 20px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border-top: 5px solid #4FB2A3; }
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

# FIX: Usamos _libro (con guion bajo) para que Streamlit no intente hashearlo
@st.cache_data(ttl=300)
def leer_tabla(_libro, nombre_hoja):
    try:
        return pd.DataFrame(_libro.worksheet(nombre_hoja).get_all_records())
    except:
        return pd.DataFrame()

def generar_datos_dashboard(_libro, proyecto, es_portafolio):
    df_burbujas = pd.DataFrame({
        'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
        'SPI': [0.93, 0.87, 0.98, 0.96], 'CPI': [0.97, 0.99, 1.01, 0.94],
        'Presupuesto': [19000, 22300, 14100, 28500]
    }) if es_portafolio else pd.DataFrame({'Proyecto': [proyecto], 'SPI': [0.94], 'CPI': [0.97], 'Presupuesto': [20000]})
    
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
        st.markdown("<h1 style='text-align:center; color:#03303A; margin-top:50px;'>Acceso al Sistema PMO</h1>", unsafe_allow_html=True)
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
                
                # Magia 1: Forzar al HTML a ocupar el 100% del ancho
                html_content = html_content.replace("max-width:1280px", "max-width:100%")
                
                # Magia 2: Inyectar los datos de Python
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

    # (Los módulos de RS, TH, CS y Admin se mantienen igual)
    elif pagina == "plan_rs":
        # ... (Código de RS)
        pass
    elif pagina == "plan_th":
        # ... (Código de TH)
        pass
    elif pagina == "log_cs":
        # ... (Código de CS)
        pass
    elif pagina == "admin_carga":
        # ... (Código de Admin)
        pass

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
