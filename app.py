import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import date, timedelta
import json
import base64
import io
from PIL import Image
import streamlit.components.v1 as components

# =========================================================================
# CONFIGURACIÓN INICIAL Y ESTILOS (CSS)
# =========================================================================
st.set_page_config(
    page_title="INTEGRA PMO | SEMBRA",
    layout="wide",
    page_icon="🏗️",
    initial_sidebar_state="expanded"
)

DOMINIO_CORREO = "@sembra.com"
CORREO_SOPORTE = "sistemas@sembra.com"
TITULO_SISTEMA = "GESTIÓN DE EJECUCIÓN DE OBRAS"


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


def login_dm_css():
    st.markdown("""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        /* Ocultar sidebar y controles durante el login */
        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none !important;
        }

        /* Fondo azul corporativo con cuadrícula sutil */
        [data-testid="stAppViewContainer"] {
            background: radial-gradient(circle at 50% 35%, #17458f 0%, #0d2b61 55%, #091d42 100%) !important;
            font-family: 'Inter', sans-serif !important;
        }
        [data-testid="stAppViewContainer"]::before {
            content: "";
            position: fixed;
            inset: 0;
            background-image:
                linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
                linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
            background-size: 64px 64px;
            mask-image: radial-gradient(circle at center, black 30%, transparent 85%);
            pointer-events: none;
            z-index: 0;
        }

        /* Centrar y limitar el ancho del contenedor */
        .block-container {
            max-width: 430px !important;
            margin: 0 auto !important;
            padding-top: 6vh !important;
            padding-bottom: 2rem !important;
            padding-left: 1rem !important;
            padding-right: 1rem !important;
            position: relative;
            z-index: 1;
        }

        /* Encabezado / Logo Sembra */
        .dm-header {
            text-align: center;
            margin-bottom: 24px;
        }
        .dm-logo-box {
            display: flex;
            justify-content: center;
            align-items: center;
            margin-bottom: 10px;
        }
        .dm-logo-img {
            height: 62px !important;
            width: auto !important;
            max-width: 230px !important;
            object-fit: contain !important;
            /* Ya no necesita filtros porque el PNG se genera transparente y blanco desde Python */
        }
        .dm-logo-fallback {
            font-size: 40px;
            font-weight: 800;
            letter-spacing: 2px;
            color: #ffffff;
        }
        .dm-system-title {
            font-size: 11.5px;
            font-weight: 600;
            letter-spacing: 2.2px;
            color: rgba(255, 255, 255, 0.75);
            text-transform: uppercase;
        }

        /* Tarjeta Glassmorphism */
        div[data-testid="stForm"] {
            background: rgba(34, 72, 136, 0.42) !important;
            border: 1px solid rgba(255, 255, 255, 0.16) !important;
            border-top: 1px solid rgba(255, 255, 255, 0.16) !important;
            border-radius: 16px !important;
            padding: 30px 28px 22px !important;
            backdrop-filter: blur(14px);
            -webkit-backdrop-filter: blur(14px);
            box-shadow: 0 20px 45px rgba(0, 0, 0, 0.35) !important;
        }

        /* Textos internos de la tarjeta */
        .dm-card-title {
            text-align: center;
            font-size: 18px;
            font-weight: 700;
            color: #ffffff;
            margin-bottom: 4px;
        }
        .dm-card-subtitle {
            text-align: center;
            font-size: 12.5px;
            color: rgba(255, 255, 255, 0.68);
            margin-bottom: 18px;
        }
        .dm-divider-text {
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 14px;
            color: rgba(255, 255, 255, 0.58);
            font-size: 10.5px;
            font-weight: 600;
            letter-spacing: 1.6px;
            text-transform: uppercase;
        }
        .dm-divider-text::before,
        .dm-divider-text::after {
            content: "";
            flex: 1;
            height: 1px;
            background: rgba(255, 255, 255, 0.14);
        }

        /* Inputs (compatible con versiones nuevas y antiguas de Streamlit) */
        [data-testid="stForm"] [data-testid="stTextInputRootElement"],
        [data-testid="stForm"] [data-baseweb="input"] {
            background-color: rgba(255, 255, 255, 0.10) !important;
            background: rgba(255, 255, 255, 0.10) !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            border-radius: 9px !important;
            box-shadow: none !important;
            overflow: hidden !important;
        }

        [data-testid="stForm"] [data-testid="stTextInputRootElement"] > div,
        [data-testid="stForm"] [data-baseweb="base-input"],
        [data-testid="stForm"] [data-baseweb="input"] > div,
        [data-testid="stForm"] input {
            background-color: transparent !important;
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }

        [data-testid="stForm"] input {
            font-size: 14px !important;
            padding: 11px 14px !important;
            caret-color: #ffffff !important;
        }

        [data-testid="stForm"] input::placeholder {
            color: rgba(255, 255, 255, 0.65) !important;
            -webkit-text-fill-color: rgba(255, 255, 255, 0.65) !important;
        }

        [data-testid="stForm"] [data-testid="stTextInputRootElement"]:focus-within,
        [data-testid="stForm"] [data-baseweb="input"]:focus-within {
            border-color: #38bdf8 !important;
            box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.25) !important;
        }

        /* Icono del ojo en contraseña */
        [data-testid="stForm"] [data-testid="stTextInputRootElement"] button {
            background: transparent !important;
            background-color: transparent !important;
            border: none !important;
            box-shadow: none !important;
            color: rgba(255, 255, 255, 0.75) !important;
        }

        /* Botón Ingresar */
        [data-testid="stFormSubmitButton"] > button,
        [data-testid="stForm"] .stFormSubmitButton > button,
        [data-testid="stForm"] button[kind="formSubmit"],
        [data-testid="stForm"] button[kind="secondaryFormSubmit"],
        [data-testid="stForm"] button[kind="primaryFormSubmit"] {
            width: 100% !important;
            background: linear-gradient(180deg, #0b84f3 0%, #006ee0 100%) !important;
            background-color: #0b84f3 !important;
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
            font-weight: 700 !important;
            font-size: 14.5px !important;
            border: none !important;
            border-radius: 9px !important;
            padding: 11px !important;
            margin-top: 6px !important;
            box-shadow: 0 4px 14px rgba(0, 110, 224, 0.35) !important;
            transition: all 0.2s ease !important;
        }

        [data-testid="stFormSubmitButton"] > button *,
        [data-testid="stForm"] .stFormSubmitButton > button * {
            color: #ffffff !important;
            -webkit-text-fill-color: #ffffff !important;
        }

        [data-testid="stFormSubmitButton"] > button:hover,
        [data-testid="stForm"] button[kind="formSubmit"]:hover,
        [data-testid="stForm"] button[kind="secondaryFormSubmit"]:hover {
            background: linear-gradient(180deg, #1b8ef7 0%, #0078f0 100%) !important;
            background-color: #1b8ef7 !important;
            transform: translateY(-1px);
        }

        /* Alertas de error oscuras */
        [data-testid="stForm"] [data-testid="stAlert"] {
            background: rgba(239, 68, 68, 0.2) !important;
            color: #fecaca !important;
            border: 1px solid rgba(239, 68, 68, 0.45) !important;
            border-radius: 8px !important;
        }

        /* Enlaces inferiores dentro de la tarjeta */
        .dm-forgot-wrap {
            text-align: center;
            margin-top: 16px;
            margin-bottom: 18px;
        }
        .dm-forgot-wrap a {
            color: rgba(255, 255, 255, 0.78);
            font-size: 12.5px;
            text-decoration: none;
        }
        .dm-forgot-wrap a:hover {
            color: #ffffff;
        }
        .dm-card-footer {
            border-top: 1px solid rgba(255, 255, 255, 0.12);
            padding-top: 14px;
            text-align: center;
            font-size: 12px;
            color: rgba(255, 255, 255, 0.68);
        }
        .dm-card-footer a {
            color: rgba(255, 255, 255, 0.88);
            text-decoration: none;
            font-weight: 500;
        }
    </style>
    """, unsafe_allow_html=True)


def obtener_logo_base64(ruta="logo.png"):
    """
    Convierte logo.png (letras negras sobre fondo blanco) en un PNG blanco
    con fondo 100% transparente usando Pillow.
    """
    try:
        img = Image.open(ruta).convert("RGBA")
        r0, g0, b0, a0 = img.getpixel((0, 0))

        # Si el fondo es blanco/claro (no transparente), lo volvemos transparente y el logo blanco
        if a0 > 200 and r0 > 190 and g0 > 190 and b0 > 190:
            gray = img.convert("L")
            # Invertimos luminancia: negro (logo) -> alpha 255, blanco (fondo) -> alpha 0
            alpha = gray.point(lambda p: 255 - p)
            logo_blanco = Image.new("RGBA", img.size, (255, 255, 255, 0))
            logo_blanco.putalpha(alpha)
            img_out = logo_blanco
        else:
            # Si ya tiene fondo transparente, se usa tal cual
            img_out = img

        buffer = io.BytesIO()
        img_out.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

    except Exception:
        try:
            with open(ruta, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        except Exception:
            return ""


local_css()


# =========================================================================
# CONEXIÓN A GOOGLE SHEETS Y FUNCIONES AUXILIARES
# =========================================================================
@st.cache_resource
def conectar_google():
    creds_dict = st.secrets["gcp_service_account"]
    creds = Credentials.from_service_account_info(
        creds_dict,
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"
        ]
    )
    gc = gspread.authorize(creds)
    sheet_id = '1FDjwsTW5uP-XQNXdw5N8v8inn3WwWXM7uZYNBIof6u8'
    return gc.open_by_key(sheet_id)


@st.cache_data(ttl=300)
def leer_tabla(_libro, nombre_hoja):
    try:
        return pd.DataFrame(_libro.worksheet(nombre_hoja).get_all_records())
    except:
        return pd.DataFrame()


def generar_datos_dashboard(_libro, proyecto, es_portafolio):
    df_burbujas = pd.DataFrame({
        'Proyecto': ['P01 Almare', 'P02 Mar Azul', 'P03 Lince', 'P04 Parque Real'],
        'SPI': [0.93, 0.87, 0.98, 0.96],
        'CPI': [0.97, 0.99, 1.01, 0.94],
        'Presupuesto': [19000, 22300, 14100, 28500]
    }) if es_portafolio else pd.DataFrame({
        'Proyecto': [proyecto], 'SPI': [0.94], 'CPI': [0.97], 'Presupuesto': [20000]
    })

    df_burbujas['Estado'] = df_burbujas.apply(
        lambda r: 'Verde' if r['SPI'] >= 0.95 and r['CPI'] >= 0.98
        else ('Rojo' if r['SPI'] < 0.90 or r['CPI'] < 0.95 else 'Ámbar'),
        axis=1
    )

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
    # LOGIN ESTILO SEMBRA
    # =========================================================================
    if "usuario" not in st.session_state:
        login_dm_css()

        logo_b64 = obtener_logo_base64("logo.png")
        if logo_b64:
            logo_html = f'<img src="data:image/png;base64,{logo_b64}" class="dm-logo-img" alt="Sembra">'
        else:
            logo_html = '<div class="dm-logo-fallback">SEMBRA</div>'

        st.markdown(f"""
            <div class="dm-header">
                <div class="dm-logo-box">
                    {logo_html}
                </div>
                <div class="dm-system-title">{TITULO_SISTEMA}</div>
            </div>
        """, unsafe_allow_html=True)

        with st.form("dm_login_form", clear_on_submit=False):
            st.markdown('<div class="dm-card-title">Bienvenido</div>', unsafe_allow_html=True)
            st.markdown('<div class="dm-card-subtitle">Inicia sesión para acceder a tus aplicativos</div>', unsafe_allow_html=True)
            st.markdown('<div class="dm-divider-text">Acceso de la Comunidad</div>', unsafe_allow_html=True)

            email_input = st.text_input(
                "Correo",
                placeholder=f"usuario{DOMINIO_CORREO}",
                label_visibility="collapsed"
            )
            password_input = st.text_input(
                "Contraseña",
                placeholder="Contraseña",
                type="password",
                label_visibility="collapsed"
            )

            ingresar = st.form_submit_button("Ingresar", use_container_width=True)

            if ingresar:
                correo_limpio = email_input.strip().lower()
                pass_limpio = password_input.strip()

                if not correo_limpio or not pass_limpio:
                    st.error("Por favor, ingresa tu correo y contraseña.")
                elif not correo_limpio.endswith(DOMINIO_CORREO):
                    st.error(f"Usa tu correo corporativo {DOMINIO_CORREO}.")
                elif df_usuarios.empty:
                    st.error("Base de datos de usuarios vacía.")
                else:
                    col_email = next(
                        (c for c in df_usuarios.columns if str(c).strip().lower() == "email"),
                        "Email"
                    )
                    user_data = df_usuarios[
                        df_usuarios[col_email].astype(str).str.strip().str.lower() == correo_limpio
                    ]

                    if user_data.empty:
                        st.error("Correo no registrado.")
                    else:
                        fila = user_data.iloc[0]

                        col_pass = next(
                            (
                                c for c in df_usuarios.columns
                                if str(c).strip().lower() in ["contraseña", "contrasena", "password", "clave"]
                            ),
                            None
                        )
                        pass_ok = True
                        if col_pass is not None:
                            pass_esperado = str(fila.get(col_pass, "")).strip()
                            if pass_esperado and pass_limpio != pass_esperado:
                                pass_ok = False

                        if not pass_ok:
                            st.error("Contraseña incorrecta.")
                        else:
                            proy_raw = fila.get('Proyecto_Asignado', '')
                            col_nombre = next(
                                (c for c in df_usuarios.columns if str(c).strip().lower() == "nombre"),
                                "Nombre"
                            )
                            col_rol = next(
                                (c for c in df_usuarios.columns if str(c).strip().lower() == "rol"),
                                "Rol"
                            )

                            st.session_state.usuario = {
                                "nombre": fila.get(col_nombre, correo_limpio),
                                "rol": fila.get(col_rol, "Campo"),
                                "proyecto_asignado": str(proy_raw).strip() if pd.notna(proy_raw) else ""
                            }
                            st.rerun()

            st.markdown(f"""
                <div class="dm-forgot-wrap">
                    <a href="mailto:{CORREO_SOPORTE}?subject=Recuperaci%C3%B3n%20de%20contrase%C3%B1a%20PMO">
                        ▸ ¿Olvidó su contraseña?
                    </a>
                </div>
                <div class="dm-card-footer">
                    ¿Problemas? <a href="mailto:{CORREO_SOPORTE}">{CORREO_SOPORTE}</a>
                </div>
            """, unsafe_allow_html=True)

        st.stop()

    # =========================================================================
    # APP AUTENTICADA Y BARRA LATERAL
    # =========================================================================
    rol_actual = st.session_state.usuario["rol"]
    nombre_actual = st.session_state.usuario["nombre"]
    proyecto_asignado = st.session_state.usuario["proyecto_asignado"]

    try:
        st.sidebar.image("logo.png", use_container_width=True)
    except:
        st.sidebar.markdown(
            "<h2 style='text-align: center; font-family: Georgia; letter-spacing: 5px;'>SEMBRA</h2>",
            unsafe_allow_html=True
        )

    st.sidebar.markdown(f"👤 **{nombre_actual}**  \n_Rol: {rol_actual}_")
    st.sidebar.markdown("---")

    if rol_actual in ["Gerencia", "PMO"]:
        opciones_selector = ["📊 Portafolio Global (Todos)"] + lista_todos_proyectos
    else:
        match = [
            p for p in lista_todos_proyectos
            if p.strip().lower() == proyecto_asignado.strip().lower()
        ]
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

    if pagina == "Home":
        if "⚠️" in proyecto_global:
            st.error("⚠️ Tu usuario no tiene un proyecto válido asignado.")
        else:
            df_burbujas, df_curva, df_pareto = generar_datos_dashboard(
                libro, proyecto_global, es_portafolio
            )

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

                html_content = html_content.replace("max-width:1280px", "max-width:100%")

                html_final = html_content.replace(
                    "d3.json('datos_tablero_pmo.json')",
                    f"Promise.resolve({json_string})"
                )
                html_final = html_final.replace(
                    'd3.json("datos_tablero_pmo.json")',
                    f"Promise.resolve({json_string})"
                )
                html_final = html_final.replace(
                    "fetch('datos_tablero_pmo.json')",
                    f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})"
                )
                html_final = html_final.replace(
                    'fetch("datos_tablero_pmo.json")',
                    f"Promise.resolve({{ json: () => Promise.resolve({json_string}) }})"
                )

                inyeccion = f"<script>window.datos_pmo = {json_string};</script>"
                html_final = html_final.replace("</head>", f"{inyeccion}</head>")

                components.html(html_final, height=1800, scrolling=True)

            except FileNotFoundError:
                st.error(f"No se encontró el archivo '{nombre_archivo_html}' en el repositorio.")
            except Exception as e:
                st.error(f"Error al cargar el Tablero: {e}")

    elif pagina == "plan_rs":
        pass
    elif pagina == "plan_th":
        pass
    elif pagina == "log_cs":
        pass
    elif pagina == "admin_carga":
        pass

except Exception as e:
    st.error(f"Error crítico en la app: {e}")
