# Datos de la app PMO SEMBRA: lee los formatos SEM-PMO, arma el tablero y calcula las tareas del día.
# No usa Streamlit ni Google: recibe tablas y devuelve tablas, para poder probarlo por separado.
import io, json, math, pickle, random, re, threading, time, unicodedata
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache, wraps
from itertools import combinations

import pandas as pd

LIMA = timezone(timedelta(hours=-5))
APROBADOS = ["aprobado", "aprobada", "ok", "validado"]
COLS_VALIDACION = ["Estado_Validacion", "Validado_Por", "Fecha_Validacion", "Comentario_Validacion"]

# Hojas que se llenan al cargar los formatos SEM-PMO de cada proyecto.
TABLAS_FORMATOS = {
    "Meta_Subfase": ["Proyecto", "Fase", "Subfase", "Descripcion", "Tipo", "Meta_MO", "Meta_MAT", "Meta_EQ", "Meta_SC", "Cambio_MO", "Cambio_MAT", "Cambio_EQ", "Cambio_SC", "Venta", "Venta_Aprobada"],
    "Partidas_Proyecto": ["Proyecto", "Item", "Fase", "Subfase", "Capitulo", "Partida", "Unidad", "Metrado", "PU_Meta", "Total_Meta", "Inicio_LB", "Fin_LB", "Dias_Habiles"],
    "Partidas_Detalle": ["Proyecto", "Item", "Capitulo", "Partida", "Unidad", "Metrado"],  # qué partidas del presupuesto original junta cada partida de control
    "Curva_S": ["Proyecto", "Semana", "Fecha", "Plan_LB", "Plan_Meta"],
    "Paquetes_SC": ["Proyecto", "Paquete", "Nombre", "Se_Registra_En", "Meta_SC", "Modalidad", "Inicio_Obra", "Fecha_Limite", "Adjudicado", "Estado"],
    "Contratos_SC": ["Proyecto", "Contrato", "Subcontratista", "Subfase", "Alcance", "Paquete", "Vigente", "Valorizado", "Resultado_Compra", "Estado"],
    "Plan_Compras": ["Proyecto", "Codigo", "Compra", "Se_Registra_En", "Recurso", "Meta", "Primera_Necesidad", "Fecha_Limite", "Estado"],
    "Cambios_Alcance": ["Proyecto", "Numero", "Fecha", "Tipo", "Subfase", "Descripcion", "Meta_Total", "Venta_Solicitada", "Venta_Aprobada", "Estado"],
}
COLS_CIERRE = ["Proyecto", "Cierre", "Avance_Real", "Avance_Plan", "Venta_Ganada", "Costo_Real", "EAC", "Meta_Vigente", "Margen_Proyectado", "Pct_Margen", "CPI", "SPI", "Archivado_Por", "Fecha_Archivo"]
COLS_CONFIG = ["Codigo", "Reporte", "Rol_Responsable", "Frecuencia", "Dias", "Hora_Limite", "Aviso_Min", "Activo"]
# Propuesta inicial de horarios: se cambia en la app, página Recordatorios.
CONFIG_DEFECTO = [
    ["RS", "Reporte diario de avance", "produccion, capataz", "Diario", "L,M,X,J,V,S", "18:00", 60, "Sí"],
    ["TH", "Tareo de horas hombre", "produccion, capataz", "Diario", "L,M,X,J,V,S", "18:00", 60, "Sí"],
    ["KX", "Movimientos de almacén", "logistica", "Diario", "L,M,X,J,V,S", "17:30", 60, "Sí"],
    ["COR", "Corregir registros observados", "todos", "Diario", "L,M,X,J,V,S", "18:00", 60, "Sí"],
    ["VAL", "Validar registros pendientes", "produccion, residencia, pmo", "Diario", "L,M,X,J,V,S", "20:00", 60, "Sí"],
    ["RES", "Restricciones de la semana", "produccion", "Semanal", "V", "17:00", 120, "Sí"],
    ["CIE", "Cierre mensual del tablero", "pmo", "Mensual", "5", "18:00", 240, "Sí"],
]
HOJA_REPORTE = {"RS": ("RS_Campo", "Fecha"), "TH": ("TH_Tareo", "Fecha"), "KX": ("CS_Movimientos", "Fecha"), "RES": ("Restricciones_Produccion", "Fecha_Registro")}
COLS_REGISTRO = COLS_VALIDACION + ["Id_Registro", "Historial"]
# Quién valida cada hoja. Producción responde por la distribución del tareo en fases; Residencia, por el avance, el concreto y los pedidos.
# En almacén, los ingresos, los vales y las devoluciones cuentan al registrarse; a la PMO solo le llega lo que dice motivo_revision.
# Nadie valida lo suyo: sube al siguiente nivel. También sube si la obra no tiene a esa persona.
NIVEL = ["produccion", "residencia", "pmo"]
NOMBRE_NIVEL = {"produccion": "Producción", "residencia": "Residencia", "pmo": "la PMO"}
VALIDADOR = {"RS_Campo": "residencia", "TH_Tareo": "produccion", "Concreto_Vaciados": "residencia", "Pedidos_Material": "residencia", "SC_Valorizaciones": "pmo", "Log_OT": "pmo", "CS_Compras": "pmo", "CS_Movimientos": "pmo", "CS_Recepciones": "pmo", "Planilla_Semanal": "pmo", "Flujo_Movimientos": "pmo"}
CONFORMIDAD = {"SC_Valorizaciones": "residencia"}  # antes de que la PMO apruebe, esta función confirma que el trabajo está hecho
def conforme(r): return bool(_dato(r.get("Conforme_Por")))
# Hojas que se llenan en la app para el control de obra.
TABLAS_CONTROL = {
    "Parametros_Obra": ["Proyecto", "Clave", "Valor", "Actualizado_Por", "Fecha"],
    "Personal_Obra": ["Proyecto", "Codigo", "Trabajador", "Categoria", "Cuadrilla", "Costo_HH", "Activo", "Actualizado_Por", "Fecha"],
    "Asistencia_Obra": ["Fecha", "Proyecto", "Codigo", "Trabajador", "Estado", "HH_Dia", "Observacion", "Registrado_Por", "Id_Registro", "Historial"],
    "Ratios_HH": ["Proyecto", "Item", "Partida", "Unidad", "IP_Meta", "IP_Venta", "Fuente", "Actualizado_Por", "Fecha"],
    "Etapas_Partida": ["Proyecto", "Item", "Partida", "Etapa", "Peso_Pct", "Actualizado_Por", "Fecha"],
    "Planilla_Semanal": ["Fecha", "Proyecto", "Tipo", "Categoria", "Fase", "Trabajadores", "HH_Pagadas", "Costo_Total", "Fecha_Pago", "Estado", "Comentario", "Registrado_Por"] + COLS_REGISTRO + ["Codigo", "Trabajador"],
    "Concreto_Vaciados": ["Fecha", "Proyecto", "Etapa", "Fase", "Codigo_Partida", "Partida", "Elemento", "Sector", "Codigo", "Material", "M3_Teorico", "M3_Recibido", "M3_Reusado", "Costo_Unitario", "Proveedor", "Guias", "Comentario", "Registrado_Por"] + COLS_REGISTRO + ["Mixers", "Detalle_Mixers", "Subfase"],
    "Flujo_Movimientos": ["Fecha", "Proyecto", "Tipo", "Concepto", "Monto", "Documento", "Comentario", "Registrado_Por"] + COLS_REGISTRO,
    "Pedidos_Material": ["Fecha", "Proyecto", "Pedido", "Linea", "Fase", "Subfase", "Codigo_Partida", "Partida", "Codigo", "Material", "Unidad", "Cantidad", "Para_Cuando", "Comentario", "Registrado_Por"] + COLS_REGISTRO,
    "SC_Contratos": ["Proyecto", "Contrato", "Subcontratista", "Alcance", "Paquete", "Fecha_Contrato", "Monto", "Adelanto_Pct", "Fondo_Pct", "Valorizado_Previo", "Estado", "Actualizado_Por", "Fecha", "Fondo_Base"],
    "SC_Precios": ["Proyecto", "Contrato", "Item", "Partida", "Unidad", "Metrado", "PU", "Metrado_Previo", "Actualizado_Por", "Fecha", "Item_Ppto"],
    "SC_Valorizaciones": ["Fecha", "Proyecto", "Contrato", "Subcontratista", "Numero", "Corte", "Bruto", "Amortizacion", "Materiales", "Otros", "Motivo_Otros", "IGV", "Fondo", "Neto", "Detalle", "Comentario", "Registrado_Por"] + COLS_REGISTRO + ["Conforme_Por", "Fecha_Conforme"],
    "Log_OT": ["Fecha", "Proyecto", "Numero", "Tipo", "Asunto", "Contrato", "Subcontratista", "Codigo_Partida", "Partida", "Subfase", "Monto", "Plazo_Dias", "Dirigido_A", "Fecha_Limite", "Fecha_Respuesta", "Respuesta", "Origen", "Documento", "Comentario", "Registrado_Por"] + COLS_REGISTRO,
}
# Función de cada rol en la app. La clave es el rol como se escribe en Usuarios_Roles, sin tildes, puntos ni mayúsculas.
# Un rol que no está aquí vale por su propio nombre. Si cambias esta lista, cambia también la de Recordatorios_WhatsApp.gs.
FUNCION_ROL = {
    "residente": "residencia", "residente_de_obra": "residencia", "ing_residente": "residencia", "ingeniero_residente": "residencia",
    # Campo y producción son la misma función.
    "campo": "produccion", "ingeniero_de_campo": "produccion", "ing_de_campo": "produccion", "jefe_de_campo": "produccion",
    # El maestro y el tareador pasan la asistencia y el tareo, igual que un capataz.
    "maestro": "capataz", "maestro_de_obra": "capataz", "tareador": "capataz",
    "jefe_de_almacen": "almacen", "almacenero": "almacen",
    "administrador": "administracion", "administrador_de_obra": "administracion", "administracion_de_obra": "administracion",
    "jefe_de_oficina_tecnica": "oficina_tecnica", "jefe_de_ssoma": "ssoma", "jefe_de_proyectos": "proyectos",
}
REPORTA_COMO = {"almacen": "logistica", "produccion": "campo"}  # también le toca lo que en Recordatorios esté puesto con ese otro nombre
HOJAS_TABLERO = [h for h in TABLAS_FORMATOS if h != "Partidas_Detalle"] + ["Maestro_Proyectos", "RS_Campo", "TH_Tareo", "CS_Compras", "CS_Movimientos", "Cierres_Mensuales", "Parametros_Obra", "Ratios_HH", "Etapas_Partida", "Planilla_Semanal", "Concreto_Vaciados", "Flujo_Movimientos", "Insumos_Proyecto", "Inventario_Stock", "SC_Contratos", "SC_Precios", "SC_Valorizaciones", "Log_OT"]
HOJAS_TAREAS = ["Maestro_Proyectos", "Usuarios_Roles", "Config_Reportes", "Cumplimiento_Reportes", "Cierres_Mensuales", "Restricciones_Produccion"] + list(VALIDADOR)


# ---------------------------------------------------------------- utilidades
def ahora():
    # El servidor de Streamlit está en hora UTC: sin esto, desde las 7 p. m. la app escribía la fecha de mañana.
    return datetime.now(LIMA).replace(tzinfo=None)

def hoy(): return ahora().date()

@lru_cache(maxsize=50000)
def _norm(s): return unicodedata.normalize("NFKD", s.strip().lower()).encode("ascii", "ignore").decode("ascii").replace(" ", "_").replace("-", "_")

def norm(txt): return _norm(str(txt if txt is not None else ""))

def num(v, defecto=0.0):
    if v is None: return defecto
    if isinstance(v, bool): return float(v)
    if isinstance(v, (int, float)): return defecto if (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)
    t = str(v).replace("S/", "").replace(",", "").replace("%", "").strip()
    try: return float(t) if t else defecto
    except ValueError: return defecto

def a_fecha(v):
    if v is None or v == "": return None
    if isinstance(v, datetime): return v.date()
    if isinstance(v, date): return v
    if isinstance(v, (int, float)): return (date(1899, 12, 30) + timedelta(days=int(v))) if v > 1 else None
    return _fecha_texto(str(v).strip())

@lru_cache(maxsize=50000)
def _fecha_texto(t):
    for largo, f in ((10, "%Y-%m-%d"), (10, "%d/%m/%Y"), (10, "%d-%m-%Y")):
        try: return datetime.strptime(t[:largo], f).date()
        except ValueError: pass
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        try: return date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError: return None
    return None

def txt_fecha(v):
    f = a_fecha(v)
    return f.isoformat() if f else ""

def columna(df, nombre, defecto=""):
    return df[nombre] if nombre in df.columns else pd.Series([defecto] * len(df), index=df.index, dtype=object)

def cnum(df, nombre): return columna(df, nombre, 0).map(num).astype(float)

def estado_validacion(df):
    # Los registros anteriores a la validación tienen la celda vacía: cuentan como aprobados.
    e = columna(df, "Estado_Validacion").fillna("").astype(str).str.strip()
    return e.where(e != "", "Aprobado")

def solo_aprobados(df): return df if df.empty else df[estado_validacion(df).str.lower().isin(APROBADOS)].copy()

def del_proyecto(df, proyecto):
    if df is None: return pd.DataFrame()
    if df.attrs.get("obra") == _clave_proyecto(proyecto): x = df.copy(); x.attrs = {}; return x  # MemoriaTablero ya la separó
    if df.empty or "Proyecto" not in df.columns: return pd.DataFrame()
    return df[df["Proyecto"].astype(str).str.strip().str.lower() == _clave_proyecto(proyecto)].copy()

def _clave_proyecto(p): return str(p).strip().lower()

class TablasObra(dict):
    """Las tablas de una sola obra. Mientras se usa, recuerda lo que calculan las funciones marcadas con una_vez."""
    def __init__(self, *a): super().__init__(*a); self.memo = {}

def una_vez(copiar=True):
    """El tablero pide varias veces lo mismo de una obra (kardex, contratos, avance): con TablasObra se calcula una vez. Con tablas normales, lo que esa función pida por dentro también se calcula una sola vez.
    Cada quien recibe su copia, salvo con copiar=False, que es para lo que nadie modifica."""
    def marca(f):
        @wraps(f)
        def g(t, *a, **k):
            memo = getattr(t, "memo", None)
            if memo is None: return f(TablasObra(t) if isinstance(t, dict) else t, *a, **k)
            c = (f.__name__, a, tuple(sorted(k.items())))
            if c not in memo: x = f(t, *a, **k); memo[c] = pickle.dumps(x, protocol=5) if copiar else x
            return pickle.loads(memo[c]) if copiar else memo[c]
        return g
    return marca

def _iguales(a, b):
    """¿Las mismas filas con los mismos valores? El tipo de la columna no cuenta: cambia solo porque otra obra escribió un número donde los demás tienen texto."""
    if a is b: return True
    if a is None or b is None or a.shape != b.shape or list(a.columns) != list(b.columns) or not a.index.equals(b.index): return False
    pares = ((a.iloc[:, i], b.iloc[:, i]) for i in range(a.shape[1]))
    return all(x.equals(y) if x.dtype == y.dtype else x.astype(object).tolist() == y.astype(object).tolist() for x, y in pares)

class MemoriaTablero:
    """Lo ya calculado de cada obra. Una obra se rehace solo si cambió alguna de sus filas, su ficha o el día; las demás salen de aquí."""
    def __init__(self, cortes=2): self.hojas, self.hecho, self.cortes, self.calculadas, self.candado = {}, {}, cortes, 0, threading.RLock()

    def _separar(self, t):
        for h, df in t.items():
            if h in self.hojas and self.hojas[h][0] is df: continue
            if df is None or df.empty or "Proyecto" not in df.columns: self.hojas[h] = (df, None); continue
            clave, partes = df["Proyecto"].astype(str).str.strip().str.lower().reset_index(drop=True), {}
            for c, pos in clave.groupby(clave, sort=False).indices.items(): partes[c] = df.take(pos); partes[c].attrs = {"obra": c}
            self.hojas[h] = (df, partes)

    def _de_obra(self, t, obra):
        x = TablasObra()
        for h in t:
            df, partes = self.hojas[h]
            if partes is not None and obra not in partes: partes[obra] = df.iloc[:0].copy(); partes[obra].attrs = {"obra": obra}
            x[h] = df if partes is None else partes[obra]
        return x

    def obras(self, t, corte):
        with self.candado:
            self._separar(t); dia, out, vistas = hoy(), [], set()
            for p in lista_proyectos(t.get("Maestro_Proyectos")):
                k = (corte, p["proyecto"], p["nombre"]); vistas.add(k); x, v = self._de_obra(t, _clave_proyecto(p["nombre"])), self.hecho.pop(k, None)
                # Maestro_Proyectos no se compara: de ahí solo cuenta la ficha de la obra, que va en p.
                if v and v[0] == dia and v[1] == p and v[2].keys() == x.keys() and all(h == "Maestro_Proyectos" or _iguales(v[2][h], x[h]) for h in x): v = (dia, p, dict(x), v[3])
                else: v = (dia, dict(p), dict(x), pickle.dumps(_tablero_obra(x, p, corte), protocol=5)); self.calculadas += 1
                self.hecho[k] = v; out.append(pickle.loads(v[3]))
            ultimos = list(dict.fromkeys(k[0] for k in reversed(self.hecho)))[:self.cortes]  # solo se guardan los últimos cortes vistos
            for k in [k for k in self.hecho if k[0] not in ultimos or (k[0] == corte and k not in vistas)]: del self.hecho[k]
            return out

# ---------------------------------------------------------------- lo ya leído de Google, para no pedirlo otra vez
_COPIA_LIGERA = int(pd.__version__.split(".")[0]) >= 3  # desde pandas 3, cambiar una copia ligera no toca la original

def codigo_error(e):
    """El código con que respondió Google, o 0 si el error es de otra cosa."""
    c = getattr(e, "code", 0)
    if isinstance(c, int) and c > 0: return c
    c = getattr(getattr(e, "response", None), "status_code", 0)
    return c if isinstance(c, int) else 0

def es_pasajero(e):
    """Google saturado, caído un momento o sin conexión: vale la pena pedirlo otra vez."""
    return codigo_error(e) in (429, 500, 502, 503, 504) or getattr(e, "retryable", False) is True or (isinstance(e, OSError) and not isinstance(e, (PermissionError, FileNotFoundError)))

def reintentar(pedir, lectura, esperas=(1.5, 4, 10, 25), dormir=time.sleep):
    """Repite un pedido a Google que no salió. Lo que Google rechaza por exceso de consultas (429) nunca se aplicó y se repite siempre.
    Los demás fallos se repiten solo al leer: una escritura pudo haber entrado, y repetirla la duplicaría."""
    inicio = time.monotonic()
    for s in (*esperas, None):
        try: return pedir()
        except Exception as e:
            if s is None or time.monotonic() - inicio > 60 or not (codigo_error(e) == 429 or (lectura and es_pasajero(e))): raise
        dormir(s * random.uniform(0.8, 1.2))

class HojasLeidas:
    """Las hojas de la base ya leídas, para todos los usuarios. Una hoja se vuelve a pedir solo si la app la escribió, si cumplió su tiempo o si alguien pulsa «Actualizar Datos».
    «cortas» son las que alguien cambia a mano en Google: duran menos."""
    def __init__(self, vida=600, cortas=(), vida_corta=180):
        self.vida, self.vida_corta, self.cortas = vida, vida_corta, set(cortas)
        self.leidas, self.marcas, self.objetos, self.titulos, self.desde, self.version = {}, {}, {}, None, 0.0, time.time_ns()
        self.leyendo, self.anotando = threading.RLock(), threading.Lock()

    def marcar(self, hoja, nueva=False):
        """La app escribió en la hoja: lo leído antes de este momento ya no vale."""
        with self.anotando: self.marcas[hoja] = self.marcas.get(hoja, 0) + 1
        if nueva: self.titulos = None

    def marca(self, cuales):
        """Cambia cuando la app escribe en alguna de las hojas que cumplen la condición."""
        with self.anotando: return tuple(sorted((h, n) for h, n in self.marcas.items() if cuales(h))) + (self.desde,)

    def olvidar(self): self.desde, self.titulos, self.objetos = time.monotonic(), None, {}

    def _vale(self, k, hoja):
        x = self.leidas.get(k)
        return x is not None and x[2] == self.marcas.get(hoja, 0) and x[1] >= self.desde and time.monotonic() - x[1] < (self.vida_corta if hoja in self.cortas else self.vida)

    def _guardar(self, k, df, inicio, marca):
        x = self.leidas.get(k)
        if x is not None and _iguales(x[0], df): df, v = x[0], x[3]  # no cambió nada: lo calculado con ella sigue sirviendo
        else: self.version += 1; v = self.version
        self.leidas[k] = (df, inicio, marca, v, ahora())

    def asegurar(self, hojas, titulos, leer, frescas=()):
        """Deja listas las hojas pedidas. titulos() da los nombres que existen; leer(lista) las trae en una sola petición. Las «frescas» se piden siempre."""
        if not frescas and all(self._vale(h, h) for h in hojas): return
        with self.leyendo:  # si dos personas necesitan lo mismo, la segunda espera y aprovecha la lectura de la primera
            inicio, faltan = time.monotonic(), [h for h in dict.fromkeys(hojas) if h in frescas or not self._vale(h, h)]
            if not faltan: return
            marca, conocidos = {h: self.marcas.get(h, 0) for h in faltan}, self.titulos
            if conocidos is None or any(h not in conocidos for h in faltan): conocidos = None; self.titulos = set(titulos())
            pedir = lambda: [h for h in faltan if h in self.titulos]
            try: nuevas = leer(pedir()) if pedir() else {}
            except Exception as e:
                if conocidos is None or codigo_error(e) != 400: self.titulos = None; raise
                self.titulos = set(titulos()); nuevas = leer(pedir()) if pedir() else {}  # alguien borró o renombró una hoja en Google
            for h in faltan: self._guardar(h, nuevas[h] if h in nuevas else pd.DataFrame(), inicio, marca[h])

    def tablas(self, hojas): return {h: self.leidas[h][0].copy(deep=not _COPIA_LIGERA) for h in hojas}

    def foto(self, hojas):
        """Las tablas originales (solo para leer), un número por hoja que cambia cuando cambia su contenido y la hora de la última lectura."""
        x = {h: self.leidas[h] for h in hojas}
        return {h: v[0] for h, v in x.items()}, tuple(v[3] for v in x.values()), max((v[4] for h, v in x.items() if h not in self.cortas), default=ahora()).strftime("%d/%m/%Y %H:%M")

    def una(self, hoja, leer):
        """Una hoja leída a su manera, con las mismas reglas. Si leer() falla no se guarda nada."""
        k = (hoja, "registros")
        if not self._vale(k, hoja):
            with self.leyendo:
                if not self._vale(k, hoja): inicio, marca = time.monotonic(), self.marcas.get(hoja, 0); self._guardar(k, leer(), inicio, marca)
        return self.leidas[k][0].copy(deep=not _COPIA_LIGERA)

    def objeto(self, hoja, traer):
        """La hoja de Google (no sus datos), para agregarle filas o leerla sin preguntar otra vez dónde está."""
        x = self.objetos.get(hoja)
        if x is None or time.monotonic() - x[1] > self.vida: x = self.objetos[hoja] = (traer(), time.monotonic())
        return x[0]

def valores_a_tabla(valores):
    # Los códigos quedan como texto: get_all_records convertiría la subfase 07.10 en 7.1.
    if not valores or len(valores) < 2: return pd.DataFrame(columns=valores[0] if valores else [])
    enc = [str(c).strip() for c in valores[0]]
    con_datos = [(n, f) for n, f in enumerate(valores[1:], 2) if any(str(c).strip() for c in f)]
    # El índice de la tabla es el número de fila en la hoja de Google.
    df = pd.DataFrame([(list(f) + [""] * len(enc))[:len(enc)] for _, f in con_datos], columns=enc, index=[n for n, _ in con_datos])
    return df.loc[:, [c for c in dict.fromkeys(enc) if c]] if len(set(enc)) == len(enc) else df.loc[:, ~df.columns.duplicated()]


# ---------------------------------------------------------------- lectura de formatos SEM-PMO
def _filas(ws, max_col):
    return [list(f) for f in ws.iter_rows(min_row=1, max_col=max_col, values_only=True)]

def _tabla(ws, requeridas, max_col):
    filas = _filas(ws, max_col)
    for i, f in enumerate(filas[:16]):
        enc = [str(c).strip() if c is not None else "" for c in f]
        if all(r in enc for r in requeridas):
            pos = {}
            for j, c in enumerate(enc):
                if c and c not in pos: pos[c] = j
            return [{c: (g[j] if j < len(g) else None) for c, j in pos.items()} for g in filas[i + 1:]]
    raise ValueError(f"La hoja «{ws.title}» no tiene los encabezados esperados ({', '.join(requeridas)}).")

def _t(v): return re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""

def _titulo(t):
    t = _t(t)
    return t[:1].upper() + t[1:].lower() if t.isupper() and (" " in t or len(t) > 4) else t

def _codigo_subfase(v):
    if isinstance(v, (int, float)): return f"{v:05.2f}"
    return _t(v)

def _celda(filas, etiqueta, col):
    for f in filas:
        if len(f) > 1 and _t(f[1]).lower().startswith(etiqueta): return f[col] if len(f) > col else None
    return None

def leer_formato(contenido, nombre=""):
    """Reconoce un formato SEM-PMO y devuelve {tipo, proyecto, prefijo, tablas, proyectos}."""
    from openpyxl import load_workbook
    try: wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except Exception as e: raise ValueError(f"«{nombre}» no se pudo abrir como Excel: {e}")
    try:
        tipo = None
        for h in wb.sheetnames[:3]:
            for f in wb[h].iter_rows(min_row=1, max_row=5, max_col=40, values_only=True):
                for c in f:
                    m = re.match(r"^SEM-PMO-([A-Z]+)-\d+", _t(c))
                    if m and not tipo: tipo = m[1]
        if tipo not in ("PF", "PP", "RS", "SC", "CS", "KX"):
            raise ValueError(f"«{nombre}» no es uno de los formatos que lee la app (SEM-PMO-PF, PP, RS, SC, CS o KX).")
        if tipo == "PF":
            filas = _filas(wb["Plan de Fases"], 12)
            proyecto, prefijo = _t(filas[6][2]), _t(filas[6][6])
        else:
            filas = _filas(wb["Datos Proyecto"], 13)
            proyecto, prefijo = _t(_celda(filas, "proyecto", 6)), _t(_celda(filas, "código de proyecto", 6))
        if not proyecto: raise ValueError(f"«{nombre}» no tiene elegido el proyecto en la hoja Datos Proyecto.")
        prefijo = prefijo.zfill(2)
        res = {"tipo": tipo, "archivo": nombre, "proyecto": proyecto, "prefijo": prefijo, "tablas": {}, "proyectos": [], "conserva_fechas": tipo == "RS" and "app" in norm(_celda(filas, "fechas del planificado", 6))}
        hoja_fases = "Plan de Fases" if tipo == "PF" else "Plan de fases"
        fases = {}
        for r in _tabla(wb[hoja_fases], ["Fase", "Descripción de fase", "Subfase"], 12):
            if r.get("Subfase"): fases[_codigo_subfase(r["Subfase"])] = f"{_codigo_subfase(r['Subfase'])[:2]}. {_titulo(r['Descripción de fase'])}"
        fase_de = lambda s: fases.get(s, f"{s[:2]}. Sin fase" if s else "Sin fase")
        {"PF": _leer_pf, "PP": _leer_pp, "RS": _leer_rs, "SC": _leer_sc, "CS": _leer_cs, "KX": _leer_kx}[tipo](wb, res, proyecto, fase_de)
        return res
    except KeyError as e: raise ValueError(f"A «{nombre}» le falta la hoja {e}.")
    finally: wb.close()

def _leer_pf(wb, res, proyecto, fase_de):
    for r in _tabla(wb["Proyectos"], ["Proyecto", "Ubicación", "Estado"], 9):
        n, cod = _t(r.get("Proyecto")), _t(r.get("Código (prefijo)"))
        if not n or n.lower() == "disponible" or not cod: continue
        estado = _t(r.get("Estado")) or ("Por iniciar" if "iniciar" in _t(r.get("Observaciones")).lower() else "")
        cod = str(int(num(cod))).zfill(2)
        res["proyectos"].append({"ID_Proyecto": f"P-{cod}", "Nombre_Proyecto": n, "Prefijo": cod, "Ubicacion": _t(r.get("Ubicación")), "Estado": estado,
                                 "Inicio": txt_fecha(r.get("Inicio de obra")), "Fin": txt_fecha(r.get("Fin de obra"))})

def _leer_pp(wb, res, proyecto, fase_de):
    filas = _filas(wb["Exportar RO"], 25)
    enc = next((i for i, f in enumerate(filas[:16]) if _t(f[2]) == "Subfase" and _t(f[14]) == "Total"), None)
    if enc is None: raise ValueError("La hoja «Exportar RO» del presupuesto cambió de forma.")
    meta, fases = [], {}
    for f in filas[enc + 1:]:
        sub = _codigo_subfase(f[2])
        if not re.match(r"^\d\d\.\d\d$", sub): continue
        v = {"Proyecto": proyecto, "Fase": fase_de(sub), "Subfase": sub, "Descripcion": _t(f[3]), "Tipo": _t(f[4]),
             "Meta_MO": num(f[10]), "Meta_MAT": num(f[11]), "Meta_EQ": num(f[12]), "Meta_SC": num(f[13]),
             "Cambio_MO": num(f[19]), "Cambio_MAT": num(f[20]), "Cambio_EQ": num(f[21]), "Cambio_SC": num(f[22]), "Venta": num(f[9]), "Venta_Aprobada": num(f[24])}
        montos = [v[k] for k in v if k.startswith(("Meta_", "Cambio_", "Venta"))]
        if any(abs(x) > 0.004 for x in montos): meta.append({k: (round(x, 2) if isinstance(x, float) else x) for k, x in v.items()})
    res["tablas"]["Meta_Subfase"] = meta
    for v in meta:
        a = fases.setdefault(v["Fase"], [0.0, 0.0])
        a[0] += v["Meta_MO"] + v["Meta_MAT"] + v["Meta_EQ"] + v["Meta_SC"]; a[1] += v["Venta"]
    total = sum(a[0] for a in fases.values()) or 1
    res["tablas"]["Fases_Proyecto"] = [{"Proyecto": proyecto, "Fase": k, "Orden": i, "Peso_Pct": round(a[0] / total * 100, 2), "Presupuesto_Fase": round(a[0], 2), "Ingreso_Fase": round(a[1], 2),
                                        "Avance_Plan": 0, "Avance_Real": 0, "Responsable": "", "Estado": "Activa"} for i, (k, a) in enumerate(sorted(fases.items()), 1)]
    cambios = []
    for r in _tabla(wb["Control de cambios"], ["Tipo de cambio", "Subfase", "Estado"], 19):
        if not _t(r.get("Descripción")): continue
        cambios.append({"Proyecto": proyecto, "Numero": _t(r.get("N°")), "Fecha": txt_fecha(r.get("Fecha")), "Tipo": _t(r.get("Tipo de cambio")), "Subfase": _codigo_subfase(r.get("Subfase")), "Descripcion": _t(r.get("Descripción")),
                        "Meta_Total": round(num(r.get("Meta total (S/)")), 2), "Venta_Solicitada": round(num(r.get("Venta solicitada (S/)")), 2), "Venta_Aprobada": round(num(r.get("Venta aprobada (S/)")), 2), "Estado": _t(r.get("Estado"))})
    res["tablas"]["Cambios_Alcance"] = cambios

def _leer_rs(wb, res, proyecto, fase_de):
    partidas, capitulo = [], ""
    for r in _tabla(wb["Programado LB"], ["Nivel", "Ítem", "Descripción de la partida", "Metrado"], 21):
        nivel, desc = int(num(r.get("Nivel"))), _t(r.get("Descripción de la partida"))
        if nivel in (1, 2): capitulo = _titulo(desc)
        if nivel != 4 or not desc or not _t(r.get("Subfase")): continue
        sub = _codigo_subfase(r["Subfase"])
        partidas.append({"Proyecto": proyecto, "Item": _t(r.get("Ítem")), "Fase": fase_de(sub), "Subfase": sub, "Capitulo": capitulo, "Partida": _titulo(desc), "Unidad": _t(r.get("Und")),
                         "Metrado": round(num(r.get("Metrado")), 4), "PU_Meta": round(num(r.get("P.U. meta (S/)")), 6), "Total_Meta": round(num(r.get("Total (S/)")), 2),
                         "Inicio_LB": txt_fecha(r.get("Inicio LB")), "Fin_LB": txt_fecha(r.get("Fin LB")), "Dias_Habiles": int(num(r.get("Días hábiles")))})
    repetidos = {}
    for p in partidas:  # el ítem identifica la partida: si se repite, se distingue
        repetidos[p["Item"]] = repetidos.get(p["Item"], 0) + 1
        if repetidos[p["Item"]] > 1: p["Item"] += f"-{repetidos[p['Item']]}"
    res["tablas"]["Partidas_Proyecto"] = partidas
    if "Partidas agrupadas" in wb.sheetnames:
        hay = {p["Item"] for p in partidas}
        res["tablas"]["Partidas_Detalle"] = [{"Proyecto": proyecto, "Item": _t(r.get("Ítem del reporte")), "Capitulo": _t(r.get("Capítulo y grupo")), "Partida": _t(r.get("Descripción de la partida")), "Unidad": _t(r.get("Und")), "Metrado": round(num(r.get("Metrado")), 4)}
                                             for r in _tabla(wb["Partidas agrupadas"], ["Ítem del reporte", "Descripción de la partida", "Metrado"], 14) if _t(r.get("Ítem del reporte")) in hay]
    else: res["tablas"]["Partidas_Detalle"] = [{c: p[c] for c in TABLAS_FORMATOS["Partidas_Detalle"]} for p in partidas]
    if "Curva S" not in wb.sheetnames:  # el RS-002 trae solo las partidas: la curva sale de sus fechas
        res["tablas"]["Curva_S"] = curva_de(proyecto, partidas); return
    curva = []
    for r in _tabla(wb["Curva S"], ["Semana", "Fecha fin", "% LB acum."], 15):
        s, f = num(r.get("Semana"), -1), txt_fecha(r.get("Fecha fin"))
        if s < 1 or not f or r.get("% LB acum.") in (None, ""): continue
        curva.append({"Proyecto": proyecto, "Semana": int(s), "Fecha": f, "Plan_LB": round(num(r.get("% LB acum.")), 6), "Plan_Meta": round(num(r.get("% Meta acum.")), 6)})
        if curva[-1]["Plan_LB"] >= 0.999999 and curva[-1]["Plan_Meta"] >= 0.999999: break
    res["tablas"]["Curva_S"] = curva if any(c["Plan_LB"] > 0 for c in curva) else []

def _leer_sc(wb, res, proyecto, fase_de):
    paq = []
    for r in _tabla(wb["Paquetes"], ["Paquete", "Nombre del paquete", "Meta SC (S/)"], 17):
        if not re.match(r"^P[QL]", _t(r.get("Paquete"))): continue
        inicio = next((v for k, v in r.items() if k.startswith("Inicio en obra")), None)
        modalidad = next((v for k, v in r.items() if k.startswith("Modalidad")), "")
        paq.append({"Proyecto": proyecto, "Paquete": _t(r["Paquete"]), "Nombre": _t(r.get("Nombre del paquete")), "Se_Registra_En": _t(r.get("Se registra en")), "Meta_SC": round(num(r.get("Meta SC (S/)")), 2),
                    "Modalidad": _t(modalidad), "Inicio_Obra": txt_fecha(inicio), "Fecha_Limite": txt_fecha(r.get("Fecha límite para contratar")), "Adjudicado": round(num(r.get("Monto adjudicado (S/)")), 2), "Estado": _titulo(r.get("Estado"))})
    res["tablas"]["Paquetes_SC"] = [p for p in paq if p["Meta_SC"] > 0 or p["Adjudicado"] > 0]
    con = []
    for r in _tabla(wb["Contratos"], ["Contrato", "Subcontratista", "Monto vigente (S/)"], 29):
        if not _t(r.get("Contrato")) or not (_t(r.get("Subcontratista")) or num(r.get("Monto vigente (S/)"))): continue
        con.append({"Proyecto": proyecto, "Contrato": _t(r["Contrato"]), "Subcontratista": _t(r.get("Subcontratista")), "Subfase": _codigo_subfase(r.get("Subfase")), "Alcance": _t(r.get("Alcance")), "Paquete": _t(r.get("Paquete")),
                    "Vigente": round(num(r.get("Monto vigente (S/)")), 2), "Valorizado": round(num(r.get("Valorizado acumulado (S/)")), 2), "Resultado_Compra": round(num(r.get("Resultado de compra (S/)")), 2), "Estado": _t(r.get("Estado"))})
    res["tablas"]["Contratos_SC"] = con

def _leer_cs(wb, res, proyecto, fase_de):
    plan = []
    for r in _tabla(wb["Plan de compras"], ["Código", "Compra o servicio", "Se registra en", "Recurso"], 17):
        if not re.match(r"^(CP|SV)-", _t(r.get("Código"))): continue
        necesidad = next((v for k, v in r.items() if k.startswith("Primera necesidad")), None)
        plan.append({"Proyecto": proyecto, "Codigo": _t(r["Código"]), "Compra": _t(r.get("Compra o servicio")), "Se_Registra_En": _t(r.get("Se registra en")), "Recurso": _t(r.get("Recurso")), "Meta": round(num(r.get("Meta (S/ sin IGV)")), 2),
                     "Primera_Necesidad": txt_fecha(necesidad), "Fecha_Limite": txt_fecha(r.get("Fecha límite para pedir")), "Estado": _titulo(r.get("Estado"))})
    res["tablas"]["Plan_Compras"] = [p for p in plan if p["Meta"] > 0]

def _leer_kx(wb, res, proyecto, fase_de):
    mat = {}
    for r in _tabla(wb["Materiales"], ["Código", "Descripción", "Und"], 14):
        if _t(r.get("Código")): mat[_t(r["Código"])] = r
    acum = {}
    for r in _tabla(wb["Partidas por material"], ["Material", "Subfase", "Cantidad meta"], 16):
        cod, sub = _t(r.get("Material")), _codigo_subfase(r.get("Subfase"))
        if not cod or not sub: continue
        a = acum.setdefault((fase_de(sub), cod), [0.0, 0.0])
        a[0] += num(r.get("Cantidad meta")); a[1] += num(r.get("Meta (S/)"))
    fecha, ins = ahora().strftime("%Y-%m-%d %H:%M"), []
    for (fase, cod), (cant, meta) in sorted(acum.items()):
        m = mat.get(cod, {})
        pu = meta / cant if cant and meta else num(m.get("Precio referencial (S/ sin IGV)"))
        ins.append({"Proyecto": proyecto, "Fase": fase, "Codigo": cod, "Material": _t(m.get("Descripción")) or cod, "Categoria": _titulo(m.get("Clasificación")), "Unidad": _t(m.get("Und")), "Metrado": round(cant, 4),
                    "Ppto_Unitario_Base": round(pu, 4), "Ppto_Base": round(meta, 2), "Meta_Unidad": round(pu, 4), "Meta_Total": round(meta, 2), "Stock_Minimo": round(num(m.get("Stock mínimo")), 2),
                    "Registrado_Por": "SEM-PMO-KX-001", "Fecha_Carga": fecha, "Suministra": _t(m.get("Lo suministra")), "Compra_Plan": _t(m.get("Compra del plan"))})
    res["tablas"]["Insumos_Proyecto"] = ins


# ---------------------------------------------------------------- obra y almacén
COMENTARIO_ACUM = "Avance acumulado a la fecha"
SPI_VERDE, SPI_AMBAR = 0.95, 0.90  # las mismas bandas del tablero

def estado_spi(spi):
    if spi is None or (isinstance(spi, float) and math.isnan(spi)): return "Sin plan a la fecha"
    return "En plan" if spi >= SPI_VERDE else ("Atraso leve" if spi >= SPI_AMBAR else "Atrasada")

def plan_partida(ini, fin, corte):
    """Qué parte de la partida debería estar hecha a esa fecha, según su línea base."""
    return 0.0 if not ini or not fin or corte < ini else (1.0 if corte >= fin else ((corte - ini).days + 1) / ((fin - ini).days + 1))

def orden_item(i):
    """El orden del presupuesto: 2.9 va antes que 2.10."""
    return [int(x) for x in re.findall(r"\d+", str(i))]

def nombres_partidas(t, proyecto):
    """{item: nombre que se entiende solo}. Muchas partidas repiten nombre («Acero corrugado», «Instalaciones Eléctricas · (pto) (15 partidas)»): a esas se les antepone su capítulo."""
    p = [(str(r["Item"]).strip(), _t(r["Partida"]), _t(r["Capitulo"])) for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")]
    veces = {}
    for _, n, _c in p: veces[norm(n)] = veces.get(norm(n), 0) + 1
    def armar(n, c):
        grupo = re.match(r"^.+ · \([^)]*\) (\(\d+ partidas?\))$", n)
        return n if not c or not (grupo or veces[norm(n)] > 1) else f"{c} {grupo.group(1)}" if grupo else f"{c} · {n}"
    # Del capítulo basta la última parte («columnas» de «Concreto armado · columnas»), salvo que así vuelva a repetirse.
    corto, usado = {i: armar(n, (lambda c: c[:1].upper() + c[1:])(c.split(" · ")[-1])) for i, n, c in p}, {}
    for x in corto.values(): usado[norm(x)] = usado.get(norm(x), 0) + 1
    fin, igual, va = {i: corto[i] if usado[norm(corto[i])] == 1 else armar(n, c) for i, n, c in p}, {}, {}
    und = {str(r["Item"]).strip(): norm(r["Unidad"]) for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}
    for i, x in fin.items(): igual[(norm(x), und[i])] = igual.get((norm(x), und[i]), 0) + 1
    # Si el presupuesto trae dos partidas iguales en el mismo capítulo, se numeran para que nadie las confunda.
    for i, x in fin.items():
        k = (norm(x), und[i])
        if igual[k] > 1: va[k] = va.get(k, 0) + 1; fin[i] = f"{x} ({va[k]} de {igual[k]})"
    return fin

# Para partir de algo al definir las etapas. Los pesos son supuestos: Oficina Técnica los corrige antes de guardar.
PLANTILLAS_ETAPAS = {
    "Instalaciones: casco, húmedo y seco": [("Casco", 50), ("Acabado húmedo", 30), ("Acabado seco", 20)],
    "Pintura de pared": [("Imprimado y empaste", 45), ("Primera mano", 25), ("Segunda mano y retoques", 30)],
    "Pisos y enchapes": [("Colocado", 80), ("Fraguado", 10), ("Limpieza y entrega", 10)],
    "En blanco": [],
}

def etapas_partida(t, proyecto):
    """{item: {clave: (etapa, peso de 0 a 1)}} de las partidas que se ejecutan por partes. Los pesos de una partida siempre suman 1."""
    x, out = del_proyecto(t.get("Etapas_Partida"), proyecto), {}
    for r in x.to_dict(orient="records") if not x.empty else []:
        i, e, w = str(r["Item"]).strip(), _t(r["Etapa"]), num(r["Peso_Pct"])
        if i and e and w > 0: out.setdefault(i, {})[norm(e)] = (e, w)
    return {i: {k: (e, w / sum(v[1] for v in d.values())) for k, (e, w) in d.items()} for i, d in out.items()}

def texto_etapas(d): return " · ".join(f"{e} {round(w * 100, 1):g} %" for e, w in d.values())

def peso_registro(etapas, item, clave):
    """Cuánto vale un metrado registrado. Sin etapa cuenta completo; en una partida con etapas vale el peso de la suya."""
    d = etapas.get(item)
    return 1.0 if not d or not clave else d.get(clave, ("", 0.0))[1]

def hecho_partida(d, metrado, acum):
    """Qué parte de la partida se ganó, de 0 a 1. acum = {clave de etapa: metrado}; la clave vacía es lo registrado sin etapa, que cuenta como terminado en todas. Cada etapa llega como máximo al metrado del presupuesto."""
    if metrado <= 0: return 0.0
    if not d: return min(1.0, sum(acum.values()) / metrado)
    return sum(w * min(1.0, (acum.get("", 0.0) + acum.get(k, 0.0)) / metrado) for k, (_, w) in d.items())

def clave_etapas(rs): return columna(rs, "Etapa").fillna("").map(norm)

def _acumulado(t, proyecto):
    """{item: [aprobado por etapa, por validar por etapa, registros aprobados, cumplidos, programados]}"""
    acum, rs = {}, del_proyecto(t.get("RS_Campo"), proyecto)
    for i, e, m, c, k in zip(columna(rs, "Codigo_Partida").astype(str).str.strip(), estado_validacion(rs).str.lower(), cnum(rs, "Metrado_Real"), columna(rs, "Cumplio").map(norm), clave_etapas(rs)) if not rs.empty else ():
        a = acum.setdefault(i, [{}, {}, 0, 0, 0])
        if e in APROBADOS: a[0][k] = a[0].get(k, 0.0) + m; a[2] += 1; a[3] += c == "si"; a[4] += c in ("si", "no")
        elif e in ("pendiente", "observado"): a[1][k] = a[1].get(k, 0.0) + m
    for x in avance_valorizado(t, proyecto): a = acum.setdefault(x["Item"], [{}, {}, 0, 0, 0]); a[0][""] = a[0].get("", 0.0) + x["Metrado"]
    return acum

# Partidas del SC que son un costo suyo y no un trabajo que se pueda medir: valorizarlas no dice que la partida del presupuesto avanzó.
_GENERALES = ("moviliz", "examen", "sctr", "poliza", "vida_ley", "seguro", "gasto", "administrativ", "epp", "prevencion", "ssoma", "seguridad", "stand", "stan_by", "limpieza", "andamio")

def _mide_obra(p):
    u = _UND.get(_rotulo(p["Unidad"]), _rotulo(p["Unidad"]))
    return u not in ("h", "dia", "mes", "vez", "vje") and not (u in ("glb", "und", "") and any(x in norm(p["Partida"]) for x in _GENERALES))

@una_vez()
def suma_avance(t, proyecto):
    """Cuánto avanza la partida del presupuesto por cada unidad que se le valoriza a un SC: {(contrato, partida del contrato): (cómo suma, factor)}. La que no está no suma, es solo costo.
    Si alguna se mide como en el presupuesto, suman esas, por su metrado. Si ninguna, suman por monto: valorizado sobre contratado.
    Dos partidas del mismo contrato con igual metrado y distinto trabajo son pasos sobre lo mismo (instalar y tensar 25 anclajes): cada una suma según su precio. Si solo cambia el piso o el nivel, son tramos y se suman."""
    trabajo = lambda p: re.sub(r"[\d\W_]+", " ", norm(p["Partida"])).strip()
    met = {str(r["Item"]).strip(): num(r["Metrado"]) for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}
    grupos, out = {}, {}
    for k, c in contratos_sc(t, proyecto).items():
        for i, p in c["Partidas"].items():
            if p["PU"] > 0 and met.get(p["Ppto"], 0.0) > 0: grupos.setdefault(p["Ppto"], []).append((k, i, p))
    for ppto, g in grupos.items():
        igual = [(k, i, p) for k, i, p in g if p["Por_Avance"]]
        for k, i, p in igual:
            pasos = {}
            for q, _, z in igual:
                if q == k and z["Metrado"] == p["Metrado"] > 0: pasos.setdefault(trabajo(z), []).append(z["PU"])
            out[(k, i)] = ("metrado", p["PU"] / sum(sum(x) / len(x) for x in pasos.values()) if len(pasos) > 1 else 1.0)
        if igual: continue
        g = [(k, i, p) for k, i, p in g if p["Metrado"] > 0 and _mide_obra(p)]; total = sum(p["Metrado"] * p["PU"] for *_, p in g)
        out.update({(k, i): ("monto", p["PU"] * met[ppto] / total) for k, i, p in g})
    return out

@una_vez(copiar=False)
def _mismo_trabajo(t, proyecto):
    """{partida: las otras que salieron de la misma partida sumada y son del mismo trabajo}: encofrado de zapatas y encofrado de cimiento corrido, no excavación y eliminación."""
    g = {}
    for i, p in partidas_obra(t, proyecto).items():
        if i.count(".") >= 3: g.setdefault((_suma_de(i), norm(p["Partida"])[:5], norm(p["Unidad"])), []).append(i)
    return {i: [j for j in v if j != i] for v in g.values() if len(v) > 1 for i in v}

def _a_las_que_cubre(t, proyecto, filas, hecho):
    """Un contrato que junta partidas iguales se valoriza todo en una: lo que pasa del metrado de esa cuenta como avance de las otras del mismo trabajo y luego de las que cubre. Lo que campo ya reportó de ellas se descuenta."""
    cubre, met = {}, {str(r["Item"]).strip(): num(r["Metrado"]) for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}
    for r in compra_sc(t, proyecto):
        if len(r["Cubre"]) > 1:
            for j, w in r["Cubre"].items():
                if j != r["Ppto"]: d = cubre.setdefault((norm(r["Contrato"]), r["Ppto"]), {}); d[j] = d.get(j, 0.0) + w * met[j]
    igual = _mismo_trabajo(t, proyecto)
    if not cubre and not any(x["Item"] in igual for x in filas): return filas
    lleva, campo, out = dict(hecho), dict(hecho), []
    for x in sorted(filas, key=lambda x: x["Fecha"]):
        i = x["Item"]; sobra = x["Metrado"] - max(0.0, met.get(i, 0.0) - lleva.get(i, 0.0)); queda = x["Metrado"]
        for j, q in {**{j: met[j] for j in igual.get(i, ())}, **{j: q for j, q in cubre.get((norm(x["Contrato"]), i), {}).items() if j not in igual.get(i, ())}}.items():
            if sobra <= 1e-6: break
            ya = min(sobra, campo.get(j, 0.0)); campo[j] = campo.get(j, 0.0) - ya; a = min(sobra - ya, max(0.0, q - lleva.get(j, 0.0)))
            sobra -= ya + a; queda -= ya + a; lleva[j] = lleva.get(j, 0.0) + a
            if a > 1e-6: out.append({**x, "Item": j, "Metrado": round(a, 6)})
        lleva[i] = lleva.get(i, 0.0) + queda
        if queda > 1e-6: out.append({**x, "Metrado": round(queda, 6)})
    return out

@una_vez()
def avance_valorizado(t, proyecto):
    """Lo valorizado y aprobado a los SC que el reporte de avance todavía no tiene. Cuenta como ejecutado desde el corte de su valorización: [{Fecha, Item, SC, Contrato, Numero, Metrado}].
    Nunca suma dos veces: en cada corte se compara lo valorizado a ese SC con lo que ya se contó suyo, y solo entra la diferencia. Lo que campo registró sin decir de quién era también se descuenta."""
    vs = [v for v in valorizaciones(t, proyecto) if v["_Estado"].lower() in APROBADOS and v["Corte"]]
    if not vs: return []
    cts, factor, et, val = contratos_sc(t, proyecto), suma_avance(t, proyecto), etapas_partida(t, proyecto), {}
    for v in sorted(vs, key=lambda v: (v["Corte"], v["Numero"])):
        k = norm(v.get("Contrato")); c = cts.get(k)
        suma = {}
        for d in v["Detalle"] if c else ():
            p = c["Partidas"].get(str(d.get("i")))
            if p and (k, str(d.get("i"))) in factor: suma[p["Ppto"]] = suma.get(p["Ppto"], 0.0) + num(d.get("m")) * num(d.get("w") or 100) / 100 * factor[(k, str(d.get("i")))][1]
        for i, m in suma.items(): val.setdefault(i, []).append((v["Corte"], k, norm(c["SC"]), m, _dato(v.get("Fecha_Validacion")) or "9999", v["Numero"]))
    campo, hecho, rs = {}, {}, solo_aprobados(del_proyecto(t.get("RS_Campo"), proyecto))
    for f, i, m, e, sc, k, com, h in zip(columna(rs, "Fecha").map(a_fecha), columna(rs, "Codigo_Partida").astype(str).str.strip(), cnum(rs, "Metrado_Real"), columna(rs, "Ejecuta").map(_dato), columna(rs, "Subcontratista").map(_dato), clave_etapas(rs), columna(rs, "Comentario").map(_dato), columna(rs, "Historial").map(_dato)) if not rs.empty else ():
        # El avance acumulado se carga de una vez y con la fecha de ese día, pero incluye lo de antes: se descuenta también de los cortes anteriores, salvo que se cargara cuando la valorización ya estaba sumando.
        if m > 0: hecho[i] = hecho.get(i, 0.0) + m * peso_registro(et, i, k)
        if f and i in val and m > 0 and not es_casa(e): campo.setdefault(i, []).append((f, norm(sc), m * peso_registro(et, i, k), h[:16] if com == COMENTARIO_ACUM else None))
    out = []
    for i, x in val.items():
        antes = {}  # por SC: lo que ya se contó suyo sin que campo lo pusiera a su nombre
        tot, usado = {}, 0.0
        for corte, k, s, m, cuando, n in x:
            if s not in tot: tot[s] = sum(p["Previo"] * factor[(q, j)][1] for q, c in cts.items() if norm(c["SC"]) == s for j, p in c["Partidas"].items() if p["Ppto"] == i and (q, j) in factor)
            tot[s] += m
            falta = tot[s] - antes.get(s, 0.0) - sum(q for f, a, q, _ in campo.get(i, ()) if a == s and f <= corte)
            if falta <= 1e-6: continue
            toma = min(falta, max(0.0, sum(q for f, a, q, h in campo.get(i, ()) if not a and (f <= corte or (h is not None and h <= cuando))) - usado))
            usado += toma; antes[s] = antes.get(s, 0.0) + falta
            if falta - toma > 1e-6: out.append({"Fecha": corte, "Item": i, "SC": cts[k]["SC"], "Contrato": cts[k]["Contrato"], "Numero": n, "Metrado": round(falta - toma, 6)})
    return _a_las_que_cubre(t, proyecto, out, hecho)

def avance_aprobado(t, proyecto):
    """El avance que cuenta: lo que campo reportó y está aprobado, más lo valorizado a los SC que campo no reportó."""
    rs, x = solo_aprobados(del_proyecto(t.get("RS_Campo"), proyecto)), avance_valorizado(t, proyecto)
    if not x: return rs
    v = pd.DataFrame([{"Fecha": str(r["Fecha"]), "Codigo_Partida": r["Item"], "Metrado_Real": r["Metrado"], "Etapa": "", "Ejecuta": "Subcontrato", "Subcontratista": r["SC"], "Estado_Validacion": "Aprobado"} for r in x], dtype=object)
    return v if rs.empty else pd.concat([rs, v], ignore_index=True)

@una_vez()
def renglones_avance(t, proyecto):
    """Los renglones del reporte de avance: uno por partida, y en las que van por etapas uno por cada etapa, con su propio ejecutado y su saldo."""
    p, et, ac, filas = avance_partidas(t, proyecto), etapas_partida(t, proyecto), _acumulado(t, proyecto), []
    if p.empty: return p
    for r in p.to_dict(orient="records"):
        base = {**r, "Id": r["Item"], "Partida": r["Nombre"], "Etapa": "", "Peso": 1.0, "Acum_Partida": r["Acumulado"]}
        if r["Item"] not in et: filas.append(base); continue
        ap, pv = ac.get(r["Item"], [{}, {}])[:2]
        for k, (e, w) in et[r["Item"]].items():
            a, b, met = ap.get("", 0.0) + ap.get(k, 0.0), pv.get("", 0.0) + pv.get(k, 0.0), r["Metrado"]
            filas.append({**base, "Id": f"{r['Item']}|{k}", "Etapa": e, "Peso": w, "Aprobado": round(a, 4), "Por_Validar": round(b, 4), "Acumulado": round(a + b, 4), "Saldo": round(met - a - b, 4), "Acum_Pct": round((a + b) / met * 100, 1) if met > 0 else 0.0})
    return pd.DataFrame(filas)

def revisar_etapas(filas):
    """Las etapas escritas como [(nombre, peso)] y lo que falta corregir. Los pesos deben sumar 100."""
    lista, err = [], []
    for f in filas:
        e, w = _t(f.get("Etapa")) if f.get("Etapa") == f.get("Etapa") else "", num(f.get("Peso"))
        if e in ("", "None") and w <= 0: continue
        if e in ("", "None"): err.append(f"Falta el nombre de la etapa con peso {w:g} %."); continue
        if w <= 0: err.append(f"Falta el peso de «{e}»."); continue
        if norm(e) in {norm(x) for x, _ in lista}: err.append(f"«{e}» está dos veces."); continue
        lista.append((e, w))
    if len(lista) < 2 and not err: err.append("Escribe al menos dos etapas.")
    suma = sum(w for _, w in lista)
    if lista and not err and abs(suma - 100) > 0.01: err.append(f"Los pesos suman {suma:g} % y deben sumar 100 %.")
    return lista, err

def aplicar_etapas(t, proyecto, items, lista):
    """Pone esas etapas en las partidas elegidas, o se las quita si la lista va vacía. Una etapa que ya tiene avance no se puede quitar. Devuelve (todas las filas de la obra, errores, avisos)."""
    act, ac, claves = etapas_partida(t, proyecto), _acumulado(t, proyecto), {norm(e) for e, _ in lista}
    nom = nombres_partidas(t, proyecto)
    err, sin, nuevo = [], [], {i: list(d.values()) for i, d in act.items()}
    for i in items:
        usadas = {k for d in ac.get(i, [{}, {}])[:2] for k, m in d.items() if m > 0}
        fuera = [act.get(i, {}).get(k, (k, 0))[0] for k in sorted(usadas - claves - {""})]
        if fuera: err.append(f"{i} {nom.get(i, '')}: ya tiene avance en «{'», «'.join(fuera)}» y esa etapa no se puede quitar."); continue
        if lista and "" in usadas and i not in act: sin.append(i)
        if lista: nuevo[i] = [(e, w / 100) for e, w in lista]
        else: nuevo.pop(i, None)
    avisos = [f"Ya tenían avance sin etapa: {', '.join(sin[:8])}{' y otras' if len(sin) > 8 else ''}. Ese metrado cuenta como terminado en todas sus etapas; si no es así, corrígelo."] if sin else []
    return [{"Item": i, "Partida": nom.get(i, ""), "Etapa": e, "Peso_Pct": round(w * 100, 2)} for i in sorted(nuevo, key=orden_item) for e, w in nuevo[i]], err, avisos

@una_vez()
def avance_partidas(t, proyecto, corte=None):
    """Una fila por partida del presupuesto: metrado, lo aprobado, lo que espera validación y su avance contra la línea base.
    En las partidas con etapas, lo ejecutado es el equivalente: el metrado de cada etapa por su peso."""
    corte = corte or hoy()
    part = del_proyecto(t.get("Partidas_Proyecto"), proyecto)
    if part.empty: return pd.DataFrame()
    acum, et, nom, filas, de_val = _acumulado(t, proyecto), etapas_partida(t, proyecto), nombres_partidas(t, proyecto), [], {}
    for x in avance_valorizado(t, proyecto): de_val[x["Item"]] = de_val.get(x["Item"], 0.0) + x["Metrado"]
    for _, p in part.iterrows():
        i, met, ini, fin = str(p["Item"]).strip(), num(p["Metrado"]), a_fecha(p["Inicio_LB"]), a_fecha(p["Fin_LB"])
        a = acum.get(i, [{}, {}, 0, 0, 0])
        plan, tot, hecho = plan_partida(ini, fin, corte), num(p["Total_Meta"]), hecho_partida(et.get(i), met, a[0])
        a = [sum(m * peso_registro(et, i, k) for k, m in d.items()) for d in a[:2]] + a[2:]
        filas.append({"Item": i, "Fase": str(p["Fase"]), "Subfase": str(p.get("Subfase", "") or "").strip(), "Partida": p["Partida"], "Nombre": nom[i], "Capitulo": p["Capitulo"], "Unidad": p["Unidad"], "Metrado": met, "Aprobado": round(a[0], 4), "De_Valorizacion": round(de_val.get(i, 0.0), 4), "Por_Validar": round(a[1], 4), "Saldo": round(met - a[0] - a[1], 4),
                      "Avance_Plan": round(plan * 100, 1), "Avance_Real": round(hecho * 100, 1), "Total_Meta": tot, "Inicio_LB": ini, "Fin_LB": fin, "Registros": a[2], "Cumplidas": a[3], "Programadas": a[4],
                      "Capitulo_Ppto": f"{'.'.join(i.split('.')[:2])} {p['Capitulo']}".strip(), "Acumulado": round(a[0] + a[1], 4), "Acum_Pct": round((a[0] + a[1]) / met * 100, 1) if met > 0 else 0.0,
                      "PU_Meta": round(tot / met, 4) if met > 0 else 0.0, "Valor_Plan": round(plan * tot, 2), "Valor_Ganado": round(hecho * tot, 2), "SPI": round(hecho / plan, 3) if plan > 0.0005 else None})
    return pd.DataFrame(filas)

def avance_acumulado(df, partidas, proyecto, fecha):
    """Convierte la plantilla de avance acumulado en registros. Solo se registra lo que falta para llegar a lo escrito, así subirla dos veces no duplica."""
    if not {"Item", "Metrado_Acumulado"}.issubset(df.columns): raise ValueError("La plantilla debe tener las columnas Item y Metrado_Acumulado.")
    por_item, regs, errores = {r.get("Id", r["Item"]): r for r in partidas.to_dict(orient="records")}, [], []
    con_etapas = {i.split("|")[0] for i in por_item if "|" in i}
    for _, f in df.iterrows():
        item, v = _t(f["Item"]), f["Metrado_Acumulado"]
        if v is None or (isinstance(v, float) and math.isnan(v)) or _t(v) == "": continue
        et = f.get("Etapa"); et = "" if et is None or et != et else _t(et)
        p, q = por_item.get(f"{item}|{norm(et)}" if item in con_etapas else item), num(v, None)
        if p is None and item in con_etapas: errores.append(f"Ítem {item}: " + (f"no tiene la etapa «{et}»." if et else "esta partida va por etapas. Descarga la plantilla de nuevo y llena cada una.")); continue
        if p is None: errores.append(f"El ítem {item} no está en el presupuesto de {proyecto}."); continue
        if q is None or q < 0: errores.append(f"Ítem {item}: «{v}» no es un metrado."); continue
        falta = round(q - p["Aprobado"] - p["Por_Validar"], 4)
        if abs(falta) < 0.001: continue
        if falta < 0: errores.append(f"Ítem {item}: escribiste {q:g} y ya hay {p['Aprobado'] + p['Por_Validar']:g} registrado.")
        else:
            regs.append({"Fecha": str(fecha), "Semana": f"{fecha.isocalendar()[0]}-W{fecha.isocalendar()[1]:02d}", "Proyecto": proyecto, "Fase": p["Fase"], "Codigo_Partida": item, "Partida": p["Partida"], "Etapa": p.get("Etapa", ""), "Unidad": p["Unidad"], "Metrado_Plan": 0, "Metrado_Real": falta,
                         "Avance_Plan": p["Avance_Plan"], "Avance_Real": round(min(1.0, (p.get("Acum_Partida", q - falta) + falta * p.get("Peso", 1.0)) / p["Metrado"]) * 100, 1) if p["Metrado"] > 0 else "", "Cumplio": "No programado", "Comentario": COMENTARIO_ACUM})
    return regs, errores

def avance_fases(t, proyecto, corte=None, por="Fase"):
    """Avance por fase o por subfase, ponderado por la meta de cada partida. Sin partidas cargadas solo se puede medir el PPC."""
    p = avance_partidas(t, proyecto, corte)
    filas = []
    if not p.empty:
        for f, g in p.groupby(por):
            peso, vg, vp = (float(g[c].sum()) for c in ("Total_Meta", "Valor_Ganado", "Valor_Plan"))
            real, plan = (v / peso * 100 if peso > 0 else 0.0 for v in (vg, vp))
            spi = round(vg / vp, 3) if vp > 0 and plan > 0.05 else None
            filas.append({por: f, "Avance_Real": round(real, 1), "Avance_Plan": round(plan, 1), "Brecha_Pt": round(real - plan, 1), "Meta": round(peso, 2), "Registros": int(g["Registros"].sum()), "PPC_Pct": round(g["Cumplidas"].sum() / g["Programadas"].sum() * 100, 1) if g["Programadas"].sum() else None,
                          "SPI": spi, "Estado": estado_spi(spi), "Valor_Plan": round(vp, 2), "Valor_Ganado": round(vg, 2)})
        return pd.DataFrame(filas)
    rs = solo_aprobados(del_proyecto(t.get("RS_Campo"), proyecto))
    if rs.empty: return pd.DataFrame()
    for f, g in rs.groupby(columna(rs, por).astype(str)):
        x = calcular_ppc(g)
        filas.append({por: f, "Registros": len(g), "PPC_Pct": round(x * 100, 1) if x is not None else None})
    return pd.DataFrame(filas)

def valor_ganado(t, proyecto, corte=None, items=None):
    """Por semana: valor ganado (metrado aprobado o valorizado × P.U. meta, sin pasar del metrado de la partida) contra el planificado de la línea base, acumulados.
    Después de la fecha de corte solo va el plan. items limita el cálculo a esas partidas."""
    corte = corte or hoy()
    p = avance_partidas(t, proyecto, corte)
    if not p.empty and items is not None: p = p[p["Item"].isin(set(items))]
    total = float(p["Total_Meta"].sum()) if not p.empty else 0.0
    if total <= 0: return pd.DataFrame()
    x, dia = {r["Item"]: r for r in p.to_dict(orient="records") if r["Metrado"] > 0}, {}
    rs = avance_aprobado(t, proyecto)
    if not rs.empty:
        et, hecho = etapas_partida(t, proyecto), {}
        for f, i, m, k in sorted(((f, i, m, k) for f, i, m, k in zip(columna(rs, "Fecha").map(a_fecha), columna(rs, "Codigo_Partida").astype(str).str.strip(), cnum(rs, "Metrado_Real"), clave_etapas(rs)) if f and f <= corte and i in x), key=lambda e: e[0]):
            h = hecho.setdefault(i, {}); antes = hecho_partida(et.get(i), x[i]["Metrado"], h); h[k] = h.get(k, 0.0) + m
            dia[f] = dia.get(f, 0.0) + (hecho_partida(et.get(i), x[i]["Metrado"], h) - antes) * x[i]["Total_Meta"]
    lb = [(a_fecha(r["Inicio_LB"]), a_fecha(r["Fin_LB"]), r["Total_Meta"]) for r in x.values()]
    fechas = [f for a, b, _ in lb for f in (a, b) if f] + list(dia)
    if not fechas: return pd.DataFrame()
    filas, d, fin = [], domingo(min(fechas)), max(max(fechas), corte)
    while d - timedelta(days=6) <= fin:
        c = corte if d - timedelta(days=6) <= corte <= d else d  # la semana en curso se mide a la fecha de corte
        vp, vg = sum(plan_partida(a, b, c) * v for a, b, v in lb), sum(v for f, v in dia.items() if f <= c) if c <= corte else None
        filas.append({"Fecha": c, "Valor_Plan": round(vp, 2), "Valor_Ganado": None if vg is None else round(vg, 2), "Plan_Pct": round(vp / total * 100, 2), "Real_Pct": None if vg is None else round(vg / total * 100, 2), "SPI": round(vg / vp, 3) if vg is not None and vp / total > 0.0005 else None})
        d += timedelta(days=7)
    return pd.DataFrame(filas)

SIN_SC = "Sin nombre de SC"

def subcontratistas(t, proyecto, otros=()):
    """Los SC de la obra: los de sus contratos, los que ya salen en el reporte de avance y los que se acaban de agregar. Un mismo nombre escrito distinto sale una sola vez."""
    x = {}
    for h in ("Contratos_SC", "SC_Contratos", "RS_Campo", "CS_Movimientos"):
        for v in columna(del_proyecto(t.get(h), proyecto), "Subcontratista") if not del_proyecto(t.get(h), proyecto).empty else []:
            if _t(v) and _t(v).lower() != "nan": x.setdefault(norm(_t(v)), _t(v))
    for v in otros:
        if _t(v): x.setdefault(norm(_t(v)), _t(v))
    return sorted(x.values(), key=norm)

def sc_parecido(nombre, conocidos):
    """El SC ya registrado que seguramente se quiso elegir cuando se escribe un nombre a medias o sin el SAC. Vacío si ya existe tal cual o si no se parece a ninguno."""
    limpio = lambda x: {p for p in re.split(r"[^a-z0-9]+", norm(x)) if p and p not in ("sac", "saa", "srl", "eirl", "sa", "s", "a", "c", "r", "l", "e", "i", "de", "del", "la", "el", "y")}
    a = limpio(nombre)
    if not a or any(norm(x) == norm(nombre) for x in conocidos): return ""
    return next((x for x in conocidos if (b := limpio(x)) and (a <= b or b <= a)), "")

@una_vez()
def resumen_sc(t, proyecto, corte=None, anterior=None):
    """Lo que ejecutó cada SC, por partida, para valorizar: hasta el corte anterior, desde entonces hasta este corte y el acumulado. Solo suma lo aprobado; lo pendiente va aparte.
    Devuelve (resumen, detalle por fecha). El saldo es el de la partida, contando también lo que hicieron otros. Las partidas con etapas van en un renglón por etapa, porque cada una se valoriza con su peso."""
    corte, part = corte or hoy(), {r["Item"]: r for r in avance_partidas(t, proyecto, corte).to_dict(orient="records")}
    rs = del_proyecto(t.get("RS_Campo"), proyecto)
    if rs.empty or not part: return pd.DataFrame(), pd.DataFrame()
    x, total, det, nom, et = {}, {}, [], {norm(n): n for n in subcontratistas(t, proyecto)}, etapas_partida(t, proyecto)
    for f, i, m, e, q, sc, el, k in zip(columna(rs, "Fecha").map(a_fecha), columna(rs, "Codigo_Partida").astype(str).str.strip(), cnum(rs, "Metrado_Real"), estado_validacion(rs).str.lower(), columna(rs, "Ejecuta").fillna(""), columna(rs, "Subcontratista").fillna(""), columna(rs, "Piso_Sector").fillna(""), clave_etapas(rs)):
        if not f or f > corte or m <= 0 or i not in part or e not in APROBADOS + ["pendiente", "observado"]: continue
        ok, k = e in APROBADOS, k if i in et else ""
        if ok: total[(i, k)] = total.get((i, k), 0.0) + m
        if not str(q).strip() or es_casa(q): continue
        s = nom.get(norm(_t(sc)), SIN_SC); a = x.setdefault((s, i, k), [0.0, 0.0, 0.0])
        a[2 if not ok else (0 if anterior and f <= anterior else 1)] += m
        if not anterior or f > anterior: det.append({"SC": s, "Fecha": f, "Item": i, "Partida": part[i]["Nombre"], "Etapa": et.get(i, {}).get(k, ("",))[0], "Unidad": part[i]["Unidad"], "Metrado": round(m, 4), "Elemento": str(el), "Estado": "Aprobado" if ok else "Por validar"})
    for v in avance_valorizado(t, proyecto):  # lo que ya se valorizó sin reporte de campo también baja el saldo de la partida
        if v["Fecha"] <= corte: total[(v["Item"], "")] = total.get((v["Item"], ""), 0.0) + v["Metrado"]
    filas = []
    for (s, i, k), (ant, per, pv) in sorted(x.items(), key=lambda q: (q[0][0] == SIN_SC, norm(q[0][0]), orden_item(q[0][1]), list(et.get(q[0][1], {})).index(q[0][2]) if q[0][2] in et.get(q[0][1], {}) else -1)):
        p, w = part[i], peso_registro(et, i, k)
        filas.append({"SC": s, "Item": i, "Partida": p["Nombre"], "Etapa": et.get(i, {}).get(k, ("",))[0], "Peso_Pct": round(w * 100, 1), "Unidad": p["Unidad"], "Metrado": p["Metrado"], "Anterior": round(ant, 4), "Periodo": round(per, 4), "Acumulado": round(ant + per, 4), "Por_Validar": round(pv, 4), "Saldo": round(p["Metrado"] - total.get((i, k), 0.0) - (total.get((i, ""), 0.0) if k else 0.0), 4), "PU_Meta": p["PU_Meta"], "Periodo_Meta": round(per * w * p["PU_Meta"], 2)})
    d = pd.DataFrame(det)
    return pd.DataFrame(filas), d.sort_values(["SC", "Fecha", "Item"]).reset_index(drop=True) if len(d) else d

def leer_marcas(borrador, items, filas):
    """Pasa lo escrito en la rejilla al borrador. Una celda vacía puede llegar como None o como NaN; una fila sin nada escrito sale del borrador."""
    tx = lambda v: "" if v is None or v != v else _t(v)
    for i, x in zip(items, filas):
        m = {"Hoy": num(x.get("Hoy")), "Prog": num(x.get("Prog")), **{c: tx(x.get(c)) for c in ("Quien", "SC", "Causa", "Sector")}}
        if any(m.values()): borrador[i] = m
        else: borrador.pop(i, None)
    return borrador

def armar_avance(fecha, proyecto, marcas, partidas, responsable="", comentario=""):
    """marcas = {Id del renglón: {Hoy, Quien, SC, Sector, Prog, Causa}}, una por actividad; partidas son los renglones de avance. Poner el nombre de un SC ya dice que fue subcontrato. Devuelve (registros, errores, avisos). El aviso no impide guardar."""
    x, regs, errores, avisos, sin_quien, sin_sc = {} if partidas.empty else {r.get("Id", r["Item"]): r for r in partidas.to_dict(orient="records")}, [], [], [], [], []
    for clave, m in marcas.items():
        i = clave.split("|")[0]
        p, q, prog, ej = x.get(clave), num(m.get("Hoy")), num(m.get("Prog")), str(m.get("Quien") or "").strip()
        sc = _t(m.get("SC") or ""); ej = ej or ("Subcontrato" if sc else "")
        if p is None: errores.append(f"El renglón {clave.replace('|', ' ')} ya no existe: cambió el presupuesto o las etapas de la partida. Quítalo y vuelve a escribirlo."); continue
        etapa = p.get("Etapa", "")
        que, causa = f"{i} {p['Partida']}{f' · {etapa}' if etapa else ''}", str(m.get("Causa") or "").strip()
        if q <= 0 and prog <= 0: errores.append(f"{que}: falta el metrado ejecutado."); continue
        if q > 0 and not ej: sin_quien.append(que); continue
        if sc and es_casa(ej): errores.append(f"{que}: dice in house y también tiene el nombre de un SC. Deja solo uno."); continue
        if q > 0 and not sc and not es_casa(ej): sin_sc.append(que)
        if prog > 0 and q < prog and causa in ("", "Ninguna"): errores.append(f"{que}: se hizo menos de lo programado, elige la causa."); continue
        hecho = p["Aprobado"] + p["Por_Validar"] + q
        if q > 0 and hecho > p["Metrado"] * 1.001: avisos.append(f"{que}: pasa del presupuesto. Ya van {hecho - q:,.2f} de {p['Metrado']:,.2f} {p['Unidad']}, el saldo es {max(0.0, p['Metrado'] - hecho + q):,.2f} y escribiste {q:,.2f}. Lo que pasa no suma avance; si es un mayor metrado, va en el control de cambios.")
        regs.append({"Fecha": str(fecha), "Semana": f"{fecha.isocalendar()[0]}-W{fecha.isocalendar()[1]:02d}", "Proyecto": proyecto, "Fase": p["Fase"], "Subfase": p["Subfase"], "Frente": "", "Piso_Sector": str(m.get("Sector") or "").strip(), "Codigo_Partida": i, "Partida": p["Partida"], "Etapa": etapa, "Unidad": p["Unidad"],
                     "Metrado_Plan": prog, "Metrado_Real": q, "Avance_Plan": p["Avance_Plan"], "Avance_Real": round(min(1.0, (p.get("Acum_Partida", hecho - q) + q * p.get("Peso", 1.0)) / p["Metrado"]) * 100, 1) if p["Metrado"] > 0 else "", "Cumplio": "No programado" if prog <= 0 else ("Sí" if q >= prog else "No"),
                     "Causa": causa if prog > 0 and q < prog else "", "Cuadrilla": "", "Responsable": responsable, "Comentario": comentario, "Ejecuta": ej if q > 0 else "", "Subcontratista": sc if q > 0 else ""})
    varios = lambda v: "; ".join(v[:5]) + (f" y {len(v) - 5} más." if len(v) > 5 else ".")
    if sin_sc: avisos.append("Falta el nombre del SC en: " + varios(sin_sc) + " Puedes guardar igual, pero no saldrá en el resumen de ese SC.")
    if sin_quien: errores.append("Elige in house o SC en: " + varios(sin_quien))
    return regs, errores, avisos

def contraste_concreto(t, proyecto, fecha=None, sumar=None):
    """Los m³ de concreto del reporte de avance contra el volumen teórico de los vaciados de la misma partida. Solo contrasta: un vaciado nunca suma avance, y no se usa lo que llegó en los mixers.
    Con fecha compara ese día; sin fecha, lo acumulado. sumar = {item: m³ que se están registrando}. No cuenta el avance acumulado que se cargó de una vez, porque no tiene vaciados."""
    part = {str(r["Item"]).strip(): r["Partida"] for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records") if "concreto" in norm(r["Partida"]) and norm(r["Unidad"]) == "m3"}
    nom, reg, teo = nombres_partidas(t, proyecto), {i: m for i, m in (sumar or {}).items() if i in part}, {}
    for hoja, campo, a in (("RS_Campo", "Metrado_Real", reg), ("Concreto_Vaciados", "M3_Teorico", teo)):
        x = del_proyecto(t.get(hoja), proyecto)
        if x.empty: continue
        for i, f, m, e, c in zip(columna(x, "Codigo_Partida").astype(str).str.strip(), columna(x, "Fecha").map(a_fecha), cnum(x, campo), estado_validacion(x).str.lower(), columna(x, "Comentario").astype(str)):
            if i in part and m > 0 and (fecha is None or f == fecha) and e in APROBADOS + ["pendiente", "observado"] and not (hoja == "RS_Campo" and c == COMENTARIO_ACUM): a[i] = a.get(i, 0.0) + m
    filas = []
    for i in part:
        a, b = round(reg.get(i, 0.0), 2), round(teo.get(i, 0.0), 2)
        if a <= 0 and b <= 0: continue
        filas.append({"Item": i, "Partida": nom[i], "Registrado": a, "Teorico": b, "Diferencia": round(a - b, 2), "Contraste": "Falta el vaciado" if b <= 0 else ("Falta el avance" if a <= 0 else ("Coincide" if abs(a - b) <= 0.05 else "No coincide"))})
    return filas

# ---------------------------------------------------------------- restricciones: se cargan y se levantan en la reunión semanal de la obra
TIPOS_RESTRICCION = ["Materiales", "Mano de obra", "Frente no liberado", "Diseño", "Permisos", "Equipo", "Subcontrata", "Clima", "Otro"]
EJEMPLO_RESTRICCION = "FALTA APROBAR PLANO DE DETALLE - COLUMNAS C-01 A C-04 - PISO 3"
REUNION = "Reunión de restricciones"  # con este texto queda en Cumplimiento_Reportes la semana ya revisada, aunque no haya restricciones nuevas
ABIERTAS = ["Abierta", "Por confirmar"]
COL_RESTRICCION = {"Restriccion": "Descripcion", "Item": "Codigo_Partida", "Subfase": "Subfase", "Tipo": "Tipo_Restriccion", "Responsable": "Responsable_Liberacion", "Requerida": "Fecha_Compromiso", "Estado": "Estado", "Levantada_El": "Fecha_Levantamiento", "Sustento": "Sustento"}

def _dato(v): return "" if v is None or v != v else _t(v)

def _dia(v): return None if v is None or v != v else a_fecha(v)

def estado_restriccion(v):
    e = norm(v)
    return "Levantada" if e in ("levantada", "cerrada", "cerrado", "liberada") else "Anulada" if e.startswith("anulad") else "Por confirmar" if e == "por_confirmar" else "Abierta"

def restricciones(t, proyecto, corte=None):
    """Una fila por restricción de la obra, con su situación a la fecha."""
    corte, x = corte or hoy(), del_proyecto(t.get("Restricciones_Produccion"), proyecto)
    if x.empty: return pd.DataFrame()
    subs, nom, filas = subfases(t, proyecto), nombres_partidas(t, proyecto), []
    part = {str(r["Item"]).strip(): r for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}
    for n, r in x.to_dict(orient="index").items():
        item = _dato(r.get("Codigo_Partida")); p = part.get(item, {})
        sub = _dato(r.get("Subfase")) or _dato(p.get("Subfase"))
        pide, est = _dia(r.get("Fecha_Compromiso")), estado_restriccion(r.get("Estado"))
        lev = _dia(r.get("Fecha_Levantamiento")) if est in ("Levantada", "Por confirmar") else None
        dias = (pide - corte).days if pide else None
        if est == "Levantada": sit = "Levantada" if not pide or not lev else ("Levantada a tiempo" if lev <= pide else "Levantada tarde")
        elif est != "Abierta": sit = est
        else: sit = "Sin fecha" if dias is None else ("Vencida" if dias < 0 else ("Vence en 7 días" if dias <= 7 else "En plazo"))
        filas.append({"_Fila": n, "Registrada": _dia(r.get("Fecha_Registro")), "Fase": _dato(r.get("Fase")), "Subfase": sub, "Item": item, "Actividad": f"{item} {nom.get(item) or _dato(r.get('Partida'))}".strip() if item else (f"{sub} {subs.get(sub, {}).get('Nombre', '')}".strip() or _dato(r.get("Partida"))),
                      "Tipo": _dato(r.get("Tipo_Restriccion")), "Restriccion": _dato(r.get("Descripcion")), "Responsable": _dato(r.get("Responsable_Liberacion")), "Requerida": pide, "Inicio_LB": _dia(p.get("Inicio_LB")), "Estado": est, "Situacion": sit, "Dias": dias,
                      "Levantada_El": lev, "Sustento": _dato(r.get("Sustento")), "Registrado_Por": _dato(r.get("Registrado_Por")), "Reprogramada": len(re.findall(r"fecha del \d", str(r.get("Historial") or "")))})
    orden = {"Por confirmar": 0, "Vencida": 1, "Vence en 7 días": 2, "En plazo": 3, "Sin fecha": 4}
    return pd.DataFrame(sorted(filas, key=lambda f: (orden.get(f["Situacion"], 5), f["Requerida"] or date.max, f["_Fila"])))

def kpi_restricciones(r):
    """A tiempo: de las que ya debían estar libres, o ya se levantaron, cuántas se levantaron hasta su fecha."""
    if r is None or r.empty: return {"Abiertas": 0, "Vencidas": 0, "Por_Vencer": 0, "Por_Confirmar": 0, "Levantadas": 0, "A_Tiempo_Pct": None}
    s = r["Situacion"].value_counts(); n = lambda *k: int(sum(s.get(x, 0) for x in k))
    debidas = n("Levantada a tiempo", "Levantada tarde", "Vencida")
    return {"Abiertas": int(r["Estado"].isin(ABIERTAS).sum()), "Vencidas": n("Vencida"), "Por_Vencer": n("Vence en 7 días"), "Por_Confirmar": n("Por confirmar"), "Levantadas": int((r["Estado"] == "Levantada").sum()), "A_Tiempo_Pct": round(n("Levantada a tiempo") / debidas * 100, 1) if debidas else None}

def restricciones_semanas(r, corte=None):
    """Por semana, lo acumulado: cuántas restricciones se habían registrado y cuántas ya se habían levantado."""
    corte = corte or hoy()
    if r is None or r.empty: return pd.DataFrame()
    v = r[(r["Estado"] != "Anulada") & r["Registrada"].notna()]
    if v.empty: return pd.DataFrame()
    lev = [l or g for l, g, e in zip(v["Levantada_El"], v["Registrada"], v["Estado"]) if e == "Levantada"]
    f, fin, filas = domingo(min(v["Registrada"])), domingo(corte), []
    while f <= fin:
        a, b = sum(x <= f for x in v["Registrada"]), sum(x <= f for x in lev)
        filas.append({"Semana_al": f, "Registradas": a, "Levantadas": b, "Abiertas": a - b}); f += timedelta(days=7)
    return pd.DataFrame(filas)

def reunion_semana(t, proyecto, fecha):
    """La reunión de restricciones ya guardada en la semana de esa fecha: {Fecha, Email, Motivo}; None si falta."""
    x, lunes = del_proyecto(t.get("Cumplimiento_Reportes"), proyecto), fecha - timedelta(days=fecha.weekday())
    if x.empty: return None
    f = [{**r, "Fecha": _dia(r.get("Fecha"))} for r in x.to_dict(orient="records") if str(r.get("Motivo", "")).startswith(REUNION)]
    return max((r for r in f if r["Fecha"] and lunes <= r["Fecha"] <= lunes + timedelta(days=6)), key=lambda r: r["Fecha"], default=None)

def responsables(t, proyecto, otros=()):
    """A quién se le puede encargar una restricción: el personal de la obra, sus SC, los que ya tuvieron una y los que se acaban de agregar."""
    obra, x = str(proyecto).strip().lower(), {}
    r = del_proyecto(t.get("Restricciones_Produccion"), proyecto)
    gente = [u["nombre"] for u in usuarios(t.get("Usuarios_Roles")) if u["proyecto"].strip().lower() in (obra, "portafolio", "todas", "todos", "todas las obras")]
    for v in gente + subcontratistas(t, proyecto) + ([] if r.empty else list(columna(r, "Responsable_Liberacion"))) + list(otros):
        if _dato(v): x.setdefault(norm(_dato(v)), _dato(v))
    return sorted(x.values(), key=norm)

def armar_reunion(t, proyecto, fecha, filas, usuario):
    """Lee la tabla de la reunión: las filas sin _Fila son restricciones nuevas; las demás se comparan con lo guardado (_Estado es el que tenían al abrir la tabla).
    Devuelve (nuevas, cambios, errores, avisos); los cambios van tal cual a cambiar_registros."""
    subs, nom = subfases(t, proyecto), nombres_partidas(t, proyecto)
    part = {str(r["Item"]).strip(): r for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}
    crudo = del_proyecto(t.get("Restricciones_Produccion"), proyecto).to_dict(orient="index")
    r0 = restricciones(t, proyecto); antes = {} if r0.empty else {r["_Fila"]: r for r in r0.to_dict(orient="records")}
    abiertas = {(norm(limpiar_elemento(r["Restriccion"])), r["Subfase"]) for r in antes.values() if r["Estado"] in ABIERTAS}
    nuevas, cambios, errores, avisos = [], [], [], []
    for n, f in enumerate(filas, 1):
        fila = None if f.get("_Fila") is None or f["_Fila"] != f["_Fila"] else int(f["_Fila"])
        x = {c: (_dia if c in ("Requerida", "Levantada_El") else _dato)(f.get(c)) for c in COL_RESTRICCION}
        if fila is None and not any(x[c] for c in ("Restriccion", "Item", "Subfase", "Responsable", "Requerida")): continue
        v = antes.get(fila)
        if fila is not None and (v is None or (_dato(f.get("_Estado")) or v["Estado"]) != v["Estado"]): errores.append(f"«{x['Restriccion'][:60]}»: otra persona ya la cambió. Pulsa «Actualizar Datos»; lo nuevo que escribiste no se pierde."); continue
        if v: v = {**v, **{c: _dia(v[c]) for c in ("Requerida", "Levantada_El", "Registrada")}}
        x["Estado"] = x["Estado"] or "Abierta"
        if v is None or x["Restriccion"] != v["Restriccion"]: x["Restriccion"] = limpiar_elemento(x["Restriccion"])
        que = f"«{x['Restriccion'][:60]}»" if x["Restriccion"] else f"Fila {n}"
        # Con partida, la subfase es la de su partida.
        de_part = _dato(part.get(x["Item"], {}).get("Subfase"))
        if de_part and x["Subfase"] != de_part:
            if x["Subfase"] and (v is None or x["Subfase"] != v["Subfase"]): avisos.append(f"{que}: su partida es de la subfase {de_part} y queda en ella.")
            x["Subfase"] = de_part
        if v and x["Estado"] == "Abierta" and v["Estado"] != "Abierta": x["Levantada_El"] = None
        if x["Estado"] == "Levantada": x["Levantada_El"] = x["Levantada_El"] or fecha
        dif = [c for c in COL_RESTRICCION if v is None or x[c] != v[c]]
        if not dif: continue
        falta = [n_ for c, n_ in (("Restriccion", "la descripción"), ("Subfase", "la subfase o la partida"), ("Tipo", "el tipo"), ("Responsable", "el responsable"), ("Requerida", "la fecha en que debe estar libre")) if not x[c] and x["Estado"] != "Anulada" and (v is None or v[c]) and (c != "Subfase" or subs)]  # una obra por iniciar todavía no tiene subfases
        if falta: errores.append(f"{que}: falta {', '.join(falta)}."); continue
        if v is None and (norm(x["Restriccion"]), x["Subfase"]) in abiertas: errores.append(f"{que}: ya está abierta en la tabla. No la repitas; actualiza su fila."); continue
        if x["Levantada_El"]:
            if x["Estado"] in ("Abierta", "Anulada"): errores.append(f"{que}: tiene fecha de levantamiento pero sigue como {x['Estado']}. Cambia el estado o borra la fecha."); continue
            if x["Levantada_El"] > hoy(): errores.append(f"{que}: la fecha de levantamiento todavía no llega."); continue
            if v and v["Registrada"] and x["Levantada_El"] < v["Registrada"]: errores.append(f"{que}: figura levantada antes de registrarse ({v['Registrada']:%d/%m/%Y})."); continue
        ini = _dia(part.get(x["Item"], {}).get("Inicio_LB"))
        if x["Estado"] == "Abierta" and ini and x["Requerida"] and hoy() <= ini < x["Requerida"] and (v is None or {"Requerida", "Item"} & set(dif)): avisos.append(f"{que}: su partida empieza el {ini:%d/%m/%Y} según la línea base y quedaría libre recién el {x['Requerida']:%d/%m/%Y}.")
        fila_hoja = {COL_RESTRICCION[c]: "" if x[c] is None else str(x[c]) for c in dif}
        if {"Item", "Subfase"} & set(dif): fila_hoja.update({"Partida": nom.get(x["Item"], ""), "Fase": subs.get(x["Subfase"], {}).get("Fase", "")})
        if v is None:
            abiertas.add((norm(x["Restriccion"]), x["Subfase"]))
            nuevas.append({**fila_hoja, "Fecha_Registro": str(fecha), "Proyecto": proyecto, "Registrado_Por": usuario, "Historial": sumar_historial({}, "Registrada" if x["Estado"] == "Abierta" else "Registrada ya levantada", usuario)})
            continue
        pasos = {"Levantada": "Levantada", "Anulada": "Anulada", "Por confirmar": "Por confirmar", "Abierta": "Devuelta: sigue abierta" if v["Estado"] == "Por confirmar" else "Reabierta"}
        hecho = [pasos[x["Estado"]]] if "Estado" in dif else []
        if "Requerida" in dif: hecho.append(f"fecha del {v['Requerida']:%d/%m/%Y} al {x['Requerida']:%d/%m/%Y}" if v["Requerida"] and x["Requerida"] else "fecha puesta")
        if "Responsable" in dif: hecho.append(f"responsable de {v['Responsable'] or 'nadie'} a {x['Responsable'] or 'nadie'}")
        cambios.append(({**crudo[fila], "_Fila": fila}, {**fila_hoja, "Historial": sumar_historial(crudo[fila], "; ".join(hecho) or "Corregida", usuario)}))
    return nuevas, cambios, errores, avisos

def a_mi_cargo(t, nombre):
    """Las restricciones abiertas que esa persona debe levantar, en todas sus obras: [(registro de la hoja, fila de restricciones)]."""
    x, out = t.get("Restricciones_Produccion"), []
    if x is None or x.empty or not _dato(nombre): return out
    for obra in dict.fromkeys(columna(x, "Proyecto").astype(str).str.strip()):
        r = restricciones(t, obra)
        for f in ([] if r.empty else r.to_dict(orient="records")):
            if f["Estado"] in ABIERTAS and norm(f["Responsable"]) == norm(nombre): out.append(({**x.loc[f["_Fila"]].to_dict(), "_Fila": f["_Fila"]}, {**f, "Proyecto": obra}))
    return out

def levantar(registro, fecha, como, usuario, directo):
    """Lo que cambia cuando el responsable avisa que ya levantó su restricción. Si no lleva la reunión, queda por confirmar en ella."""
    return {"Estado": "Levantada" if directo else "Por confirmar", "Fecha_Levantamiento": str(fecha), "Sustento": _t(como), "Historial": sumar_historial(registro, "Levantada" if directo else "Avisó que la levantó", usuario, _t(como))}

def tabla_stock(t, proyecto=None):
    """Existencia por obra y material: el conteo registrado más los movimientos aprobados después."""
    uni = codigos_unicos(t)
    def clave(p, c): k = _clave_mat(p, c); return (k[0] or "SIN OBRA", uni.get(k, k[1]))
    filas, ref = {}, precios_ref(t)
    vacia = lambda k: {"Proyecto": k[0], "Codigo": k[1], "Material": "", "Categoria": "", "Unidad": "", "Stock": 0.0, "Stock_Minimo": 0.0, "Costo_Promedio": 0.0, "Ubicacion": ""}
    ins = t.get("Insumos_Proyecto")
    catalogo = {}
    if ins is not None and not ins.empty:
        for _, r in ins.iterrows():
            c = catalogo.setdefault(clave(r.get("Proyecto", ""), r.get("Codigo", "")), {"Material": r.get("Material", ""), "Categoria": r.get("Categoria", ""), "Unidad": r.get("Unidad", ""), "Stock_Minimo": 0.0, "Costo": 0.0})
            c["Stock_Minimo"] = max(c["Stock_Minimo"], num(r.get("Stock_Minimo"))); c["Costo"] = c["Costo"] or num(r.get("Meta_Unidad"))
    inv = t.get("Inventario_Stock")
    if inv is not None and not inv.empty:
        for _, r in inv.iterrows():
            k = clave(r.get("Proyecto", ""), r.get("Codigo", ""))
            x = filas.setdefault(k, vacia(k))
            x.update({c: r.get(c, "") or x[c] for c in ("Material", "Categoria", "Unidad", "Ubicacion")})
            x["Stock"], x["Stock_Minimo"], x["Costo_Promedio"] = num(r.get("Stock_Actual")), num(r.get("Stock_Minimo")), num(r.get("Costo_Unitario"))
    mov = t.get("CS_Movimientos")
    if mov is not None and not mov.empty:
        mov = solo_aprobados(mov)
        # Los movimientos anteriores a la validación no tienen Id_Registro y ya están dentro del conteo.
        mov = mov[columna(mov, "Id_Registro").astype(str).str.strip() != ""]
        for _, r in orden_kardex(mov).iterrows():
            k = clave(r.get("Proyecto", ""), r.get("Codigo", ""))
            x = filas.setdefault(k, {**vacia(k), "Material": r.get("Material", ""), "Unidad": r.get("Unidad", "")})
            q, cu, tipo = num(r.get("Cantidad")), num(r.get("Costo_Unitario")), norm(r.get("Tipo_Movimiento"))
            if "entrada" in tipo:
                cu = cu or ref.get(k, (0.0, ""))[0]
                if cu > 0: x["Costo_Promedio"] = (max(x["Stock"], 0) * x["Costo_Promedio"] + q * cu) / (max(x["Stock"], 0) + q) if q > 0 else x["Costo_Promedio"]
                x["Stock"] += q
            elif "devol" in tipo: x["Stock"] += q
            elif "salida" in tipo: x["Stock"] -= q
            elif "ajuste" in tipo: x["Stock"] = q
    out = []
    for k, x in sorted(filas.items()):
        if proyecto and k[0] != str(proyecto).strip().upper(): continue
        c = catalogo.get(k, {})
        for campo in ("Material", "Categoria", "Unidad"): x[campo] = x[campo] or c.get(campo, "")
        x["Stock_Minimo"], x["Costo_Promedio"] = x["Stock_Minimo"] or c.get("Stock_Minimo", 0.0), round(x["Costo_Promedio"] or ref.get(k, (0.0, ""))[0] or c.get("Costo", 0.0), 4)
        x["Stock"] = round(x["Stock"], 4); x["Valorizado"] = round(x["Stock"] * x["Costo_Promedio"], 2)
        x["Estado"] = "Revisar: salió más de lo que entró" if x["Stock"] < 0 else ("Agotado" if x["Stock"] == 0 else ("Stock bajo" if x["Stock"] <= x["Stock_Minimo"] else "OK"))
        out.append(x)
    return pd.DataFrame(out)

def sumar_historial(registro, accion, usuario, comentario=""):
    previo = str(registro.get("Historial", "") or "").strip()
    return (previo + " | " if previo else "") + f"{ahora():%Y-%m-%d %H:%M} {accion} por {usuario}" + (f": {comentario}" if comentario else "")


# ---------------------------------------------------------------- partidas que estaban sumadas
# Antes, una partida de la app podía juntar varias del presupuesto. Ahora van una por una: la sumada deja de existir y las suyas llevan su código más un número (2.06.02 pasa a ser 2.06.02.1 y 2.06.02.2).
# Lo que la obra registró en la sumada pasa a la partida que confirme la PMO. Nunca se borra un registro ni cambia su metrado, sus horas o su monto.
REGISTROS_PARTIDA = {  # hoja: (cómo se llama, qué cantidad lleva, su unidad si no está en el registro, dónde dice de qué trabajo es)
    "RS_Campo": ("Avance", "Metrado_Real", None, ("Piso_Sector", "Etapa", "Subcontratista", "Comentario")), "TH_Tareo": ("Tareo", "HH_Real", "HH", ("Comentario",)), "Concreto_Vaciados": ("Concreto", "M3_Teorico", "m3", ("Elemento", "Material", "Comentario")),
    "CS_Movimientos": ("Almacén", "Cantidad", None, ("Material", "Subcontratista", "Observacion")), "Pedidos_Material": ("Pedido", "Cantidad", None, ("Material", "Comentario")), "Log_OT": ("Cambio o RFI", "Monto", "S/", ("Numero", "Asunto", "Comentario")), "Restricciones_Produccion": ("Restricción", "", "", ("Descripcion",))}
HOJAS_PARTIDAS = tuple(REGISTROS_PARTIDA) + ("Partidas_Proyecto", "Partidas_Detalle", "Curva_S", "Ratios_HH", "Etapas_Partida", "SC_Contratos", "SC_Precios", "SC_Valorizaciones")

def _suma_de(item): return str(item).rsplit(".", 1)[0]  # el código de la partida sumada de la que salió

def partidas_separadas(codigos, lista):
    """{código que ya no está en la lista: [las partidas que salieron de él]}"""
    hay, hijas = {str(p["Item"]).strip() for p in lista}, {}
    for p in lista: hijas.setdefault(_suma_de(p["Item"]), []).append(p)
    return {i: hijas[i] for i in dict.fromkeys(codigos) if i and i not in hay and i in hijas}

def con_fechas_de_app(t, proyecto, nuevas):
    """Las partidas nuevas con las fechas que la obra ya tiene en la app: las suyas o las de la sumada de la que salen."""
    app = {str(p["Item"]).strip(): p for p in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}
    return [{**p, **({c: a.get(c) for c in ("Inicio_LB", "Fin_LB", "Dias_Habiles")} if (a := app.get(p["Item"]) or app.get(_suma_de(p["Item"]))) else {})} for p in nuevas]

def _proponer_partida(texto, metrado, hijas, contrato=False):
    """(código, por qué): la partida a la que se parece el registro, por las palabras y medidas que la distinguen de las otras. En los contratos, si nada la distingue, la de mayor monto. Vacío si no hay una clara."""
    claves = lambda s: {w[:5] if w.isalpha() else w for w in re.findall(r"[a-z]+|\d+(?:\.\d+)?", norm(s)) if (len(w) > 2 and w not in _COMUNES) or w[0].isdigit()}
    voc, s = {p["Item"]: claves(p["Partida"]) for p in hijas}, claves(texto); comun = set.intersection(*voc.values())
    punto = sorted(((sum(1 / sum(w in v for v in voc.values()) for w in s & (voc[i] - comun)), i) for i in voc), key=lambda x: -x[0])
    if len(punto) == 1 or punto[0][0] > punto[1][0] + 1e-9: return punto[0][1], "Por su nombre"
    quedan = [p for p in hijas if p["Item"] in {i for v, i in punto if v > punto[0][0] - 1e-9}]
    igual = [p["Item"] for p in quedan if metrado > 0 and abs(num(p["Metrado"]) - metrado) <= 0.005 * metrado]
    if len(igual) == 1: return igual[0], "Por su metrado"
    if not contrato: return "", ""
    if punto[0][0] > 0 and metrado > 0: return min(quedan, key=lambda p: abs(num(p["Metrado"]) - metrado))["Item"], "Nombre y metrado"
    return max(hijas, key=lambda p: num(p["Total_Meta"]))["Item"], "La de mayor monto"

def registros_sumados(t, proyecto, nuevas=None):
    """Los registros que están en una partida sumada que ya no va, con la partida que se propone para cada uno. Sin lista nueva, mira la que está en la app: así salen los que entraron tarde con un código anterior.
    Devuelve ({partida sumada: sus partidas}, [registros])."""
    lista, x = nuevas if nuevas is not None else del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records"), {h: del_proyecto(t.get(h), proyecto) for h in HOJAS_PARTIDAS}
    filas = lambda h: x[h].to_dict(orient="index").items() if not x[h].empty else ()
    app, hijas, regs = [str(r["Item"]).strip() for _, r in filas("Partidas_Proyecto")], {}, []
    hay = {str(p["Item"]).strip() for p in lista}
    for p in lista: hijas.setdefault(_suma_de(p["Item"]), []).append(p)
    def pon(hoja, n, r, item, que, fecha, detalle, cantidad, unidad, contrato=False, clave=""):
        if not item or item in hay or item not in hijas: return
        va, por = _proponer_partida(detalle, cantidad if contrato else 0.0, hijas[item], contrato)
        regs.append({"Clave": f"{hoja}|{_dato(r.get('Id_Registro')) or n}{clave}", "Hoja": hoja, "Fila": n, "Reg": r, "Item": item, "Tipo": que, "Fecha": fecha, "Detalle": detalle, "Cantidad": cantidad, "Unidad": unidad, "Propuesta": va, "Por_Que": por})
    for hoja, (que, campo, und, dice) in REGISTROS_PARTIDA.items():
        for n, r in filas(hoja):
            if hoja == "Log_OT" and _dato(r.get("Tipo")) == "RFI": continue  # un RFI es una consulta: no suma en ninguna partida, así que no se le pide una y queda como lo escribió la obra
            pon(hoja, n, r, _dato(r.get("Codigo_Partida")), que, a_fecha(r.get("Fecha") or r.get("Fecha_Registro")), " · ".join(v for v in (_dato(r.get(c)) for c in dice) if v), num(r.get(campo)) if campo else 0.0, _dato(r.get("Unidad")) if und is None else und)
    del_contrato = set()
    for n, r in filas("SC_Precios"):
        i = _dato(r.get("Item")); propia = i.startswith(PROPIA)
        if not propia: del_contrato.add((norm(_dato(r.get("Contrato"))), i))
        pon("SC_Precios", n, r, _dato(r.get("Item_Ppto")) if propia else i, f"Contrato {_dato(r.get('Contrato'))}", None, _dato(r.get("Partida")), num(r.get("Metrado")), _dato(r.get("Unidad")), True)
    for n, r in filas("SC_Valorizaciones"):  # las que se valorizaron con la partida del presupuesto siguen a la de su contrato; si el contrato ya no la tiene, se pregunta
        try: det = json.loads(r.get("Detalle") or "[]")
        except ValueError: det = []
        for i in dict.fromkeys(str(d.get("i")) for d in det):
            if (norm(_dato(r.get("Contrato"))), i) not in del_contrato: pon("SC_Valorizaciones", n, r, i, f"Valorización {_dato(r.get('Numero'))} de {_dato(r.get('Contrato'))}", a_fecha(r.get("Corte")), next((str(d.get("p") or "") for d in det if str(d.get("i")) == i), ""), sum(num(d.get("m")) for d in det if str(d.get("i")) == i), "", True, "|" + i)
    viejos = [i for i in dict.fromkeys(app + [r["Item"] for r in regs]) if i not in hay and i in hijas]
    return {i: hijas[i] for i in sorted(viejos, key=orden_item)}, regs

def repartir_partidas(t, proyecto, nuevas, elegidas, usuario="", conserva_fechas=False):
    """Lo que hay que escribir para dejar las partidas como en el presupuesto: {Hojas: {hoja: filas de la obra}, Celdas: [(hoja, fila, {columna: valor}, registro)], Faltan: registros sin partida elegida}.
    elegidas = {clave del registro: código nuevo}. Los ratios de HH y las etapas de una sumada pasan a todas las suyas."""
    lista = nuevas if nuevas is not None else del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")
    sep, regs = registros_sumados(t, proyecto, nuevas); part, celdas, faltan, del_contrato = {str(p["Item"]).strip(): p for p in lista}, [], [], {}
    for r in regs:
        va = elegidas.get(r["Clave"])
        if va not in {p["Item"] for p in sep[r["Item"]]}: faltan.append(r); continue
        x, p = r["Reg"], part[va]
        if r["Hoja"] == "SC_Valorizaciones": del_contrato[(norm(_dato(x.get("Contrato"))), r["Item"])] = va; continue
        if r["Hoja"] == "SC_Precios" and _dato(x.get("Item")).startswith(PROPIA): v = {"Item_Ppto": va}
        elif r["Hoja"] == "SC_Precios": v = {"Item": va, "Partida": p["Partida"]}; del_contrato[(norm(_dato(x.get("Contrato"))), r["Item"])] = va
        else: v = {"Codigo_Partida": va, "Partida": p["Partida"], "Historial": sumar_historial(x, "Pasó a su partida del presupuesto", usuario, f"estaba en {r['Item']}")}
        celdas.append((r["Hoja"], r["Fila"], v, x))
    vz = del_proyecto(t.get("SC_Valorizaciones"), proyecto)
    for n, r in vz.to_dict(orient="index").items() if not vz.empty and del_contrato else ():
        try: det = json.loads(r.get("Detalle") or "[]")
        except ValueError: continue
        k = norm(_dato(r.get("Contrato")))
        if not any((k, str(d.get("i"))) in del_contrato for d in det): continue
        nuevo = json.dumps([{**d, "i": del_contrato.get((k, str(d.get("i"))), d.get("i"))} for d in det], ensure_ascii=False, separators=(",", ":"))
        celdas.append(("SC_Valorizaciones", n, {"Detalle": nuevo, "Historial": sumar_historial(r, "Pasó a su partida del presupuesto", usuario)}, r))
    hojas = {}
    if nuevas is not None:
        if conserva_fechas: lista = con_fechas_de_app(t, proyecto, lista)
        hojas = {"Partidas_Proyecto": lista, "Partidas_Detalle": [{c: p[c] for c in TABLAS_FORMATOS["Partidas_Detalle"]} for p in lista]}
        if not conserva_fechas: hojas["Curva_S"] = curva_de(proyecto, lista)
    for h in ("Ratios_HH", "Etapas_Partida"):
        x = del_proyecto(t.get(h), proyecto); viejas = x.to_dict(orient="records") if not x.empty else []
        if any(_dato(r.get("Item")) in sep for r in viejas): hojas[h] = [f for r in viejas for f in ([{**r, "Item": p["Item"], "Partida": p["Partida"]} for p in sep[_dato(r.get("Item"))]] if _dato(r.get("Item")) in sep else [r])]
    return {"Hojas": hojas, "Celdas": celdas, "Faltan": faltan, "Separadas": sep}

def con_reparto(t, proyecto, rep):
    """Las tablas como quedarían con ese reparto, para compararlas antes de guardar."""
    n = dict(t)
    for h, filas in rep["Hojas"].items():
        x = t.get(h); otras = x[x["Proyecto"].astype(str).str.strip().str.lower() != _clave_proyecto(proyecto)] if x is not None and not x.empty else pd.DataFrame(columns=TABLAS_FORMATOS.get(h) or TABLAS_CONTROL[h])
        n[h] = pd.concat([otras, pd.DataFrame([{**f, "Proyecto": proyecto} for f in filas], dtype=object)], ignore_index=True)
    for h in {c[0] for c in rep["Celdas"]}:
        x = t[h].astype(object)
        for _, fila, v, _ in (c for c in rep["Celdas"] if c[0] == h):
            for c, z in v.items():
                if c not in x.columns: x[c] = ""
                x.at[fila, c] = z
        n[h] = x
    return n


# ---------------------------------------------------------------- control de obra: parámetros
CATEGORIAS = ["Capataz", "Operario", "Oficial", "Peón"]
DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
# Valores con los que arranca cada obra. Se cambian en la app y quedan guardados por obra en Parametros_Obra.
PARAM_DEFECTO = {
    "JORNADA_LV": 8.5, "JORNADA_SAB": 5.5, "COSTO_HH_OPERARIO": 28.0, "COSTO_HH_OFICIAL": 22.0, "COSTO_HH_PEON": 19.6,
    "IGV_PCT": 18.0, "CAJA_INICIAL": 0.0, "DIAS_MAT": 30, "DIAS_SC": 30, "DIAS_GG": 15,
    "VENTA_TOTAL": 0.0, "VENTA_MARGEN_PCT": 0.0,
    "ADELANTO_PCT": 0.0, "FECHA_ADELANTO": "", "TRAMO1_PCT": 100.0, "TRAMO1_DIAS": 30, "TRAMO2_DIAS": 60, "FACTORING": "NO", "FACTORING_COSTO": 1.5,
    "GARANTIA_PCT": 5.0, "GARANTIA_FIANZA": "NO", "GARANTIA_MESES": 3, "DETRACCION_PCT": 4.0, "FIEL_PCT": 10.0, "FIANZA_COMISION": 3.5, "FIANZA_ENCAJE": 5.0,
    "IMPREVISTOS_PCT": 0.0, "TENDENCIA_DESDE_PCT": 30.0,
}
# Rendimientos publicados que citan a CAPECO (encofrado de madera): solo orientan. No entran a ningún cálculo hasta que alguien guarda el ratio.
IP_REFERENCIA = [
    (("encofrado", "zapata"), "m2", 1.33, "1 operario + 1 oficial, 10 a 14 m²/día"), (("encofrado", "columna"), "m2", 1.60, "1 operario + 1 oficial, 8 a 12 m²/día"),
    (("encofrado", "viga"), "m2", 1.88, "1 operario + 1 oficial, 7 a 10 m²/día"), (("encofrado", "losa"), "m2", 1.92, "1 operario + 1 oficial + 1 peón, 10 a 15 m²/día"),
    (("encofrado", "escalera"), "m2", 2.67, "1 operario + 1 oficial, 5 a 7 m²/día"), (("acero",), "kg", 0.056, "1 operario + 1 oficial, 220 a 350 kg/día"),
    (("tarrajeo", "cielo"), "m2", 1.20, "1 operario + 0.5 peón, 8 a 12 m²/día"), (("tarrajeo", "exterior"), "m2", 1.00, "1 operario + 0.5 peón, 10 a 14 m²/día"), (("tarrajeo",), "m2", 0.80, "1 operario + 0.5 peón, 12 a 18 m²/día"),
]

def parametros(t, proyecto):
    p = dict(PARAM_DEFECTO)
    x = del_proyecto(t.get("Parametros_Obra"), proyecto)
    if not x.empty: p.update({str(k).strip().upper(): v for k, v in zip(columna(x, "Clave"), columna(x, "Valor")) if str(k).strip() and str(v).strip() != ""})
    return p

def es_si(v): return norm(v) in ("si", "x", "1", "true", "verdadero")

def costo_hh(p, categoria):
    # El capataz no tiene tarifa propia en la planilla de obreros: sin costo registrado vale como operario.
    return num(p.get("COSTO_HH_" + norm(categoria).upper())) or num(p.get("COSTO_HH_OPERARIO"))

def costos_persona(personal, proyecto, p):
    """Costo por HH de cada obrero: el de su ficha o, si no tiene, el de su categoría. Es un estimado hasta que se aprueba la planilla."""
    return {str(r["Codigo"]).strip(): num(r.get("Costo_HH")) or costo_hh(p, r.get("Categoria")) for r in del_proyecto(personal, proyecto).to_dict(orient="records")}

def costo_hh_medio(p): return round(sum(num(p[k]) for k in ("COSTO_HH_OPERARIO", "COSTO_HH_OFICIAL", "COSTO_HH_PEON")) / 3, 2)

def domingo(f): return f + timedelta(days=6 - f.weekday())

def jornada(p, f): return 0.0 if f.weekday() == 6 else num(p["JORNADA_SAB" if f.weekday() == 5 else "JORNADA_LV"])

def detalle_a_dict(txt):
    # «C01=8.5;C02=4»: las horas de cada persona dentro de un registro de tareo.
    return {k.strip(): num(v) for k, v in (x.split("=", 1) for x in str(txt or "").split(";") if "=" in x) if k.strip()}

def dict_a_detalle(d): return ";".join(f"{k}={v:g}" for k, v in d.items() if v > 0)

ETAPAS_CONCRETO = {"Muro anclado": "anclad", "Sótano": "sotano", "Torre": "torre"}  # etapa: cómo se reconoce en el nombre de la subfase
EJEMPLO_ELEMENTO = {"Muro anclado": "MURO M-05 - ANILLO 2 - EJE A", "Sótano": "PLACA PL-03 - SÓTANO 1 - EJE B", "Torre": "COLUMNA C-12 - PISO 3 - EJE 2"}
EJEMPLO_CIMENTACION = "ZAPATA Z-04 - CIMENTACIÓN - EJE C"
NOMBRE_ETAPA = {"Sótano": "Sótano, con cimentación"}  # la cimentación no es etapa aparte: se registra y se mide dentro de Sótano
M3_MAX_MIXER = 15

def clave_desperdicio(etapa): return f"DESPERDICIO:{norm(etapa).upper()}"

def desperdicio_ppto(t, proyecto):
    """% de desperdicio que trae el presupuesto en cada etapa. Solo las etapas que Oficina Técnica ya registró. {etapa: %}"""
    p = parametros(t, proyecto)
    return {e: num(p[clave_desperdicio(e)]) for e in ETAPAS_CONCRETO if str(p.get(clave_desperdicio(e), "")).strip() != ""}

def subfase_de_etapa(subs, etapa):
    """La subfase de concreto que corresponde a la etapa, para proponerla. Vacío si ninguna la nombra."""
    raiz = ETAPAS_CONCRETO.get(etapa)
    return next((s for s, d in subs.items() if raiz and raiz in norm(d["Nombre"]) and "concreto" in norm(d["Nombre"])), "")

def subfase_cimentacion(subs):
    """La subfase de concreto de la cimentación, que va en la etapa Sótano. Vacío si la obra no la tiene."""
    return next((s for s, d in subs.items() if "cimentac" in norm(d["Nombre"]) and "concreto" in norm(d["Nombre"])), "")

def limpiar_elemento(txt):
    """Un mismo elemento se escribe siempre igual: mayúsculas, un solo espacio y « - » entre tipo, nivel y eje."""
    x = re.sub(r"\s+", " ", str(txt or "")).strip().upper()
    return re.sub(r"\s+[-–—]\s*|\s*[-–—]\s+", " - ", x).strip(" -–—")

def guias_usadas(t, proyecto):
    """Lo que ya se repartió de cada guía de concreto. {guía: [(elemento, m³)]}"""
    v, out = del_proyecto(t.get("Concreto_Vaciados"), proyecto), {}
    if v.empty: return out
    for r in v[estado_validacion(v).str.lower().isin(APROBADOS + ["pendiente", "observado"])].to_dict(orient="records"):
        for x in texto_a_mixers(r.get("Detalle_Mixers")): out.setdefault(norm(x["Guia"]), []).append((str(r.get("Elemento") or "").strip() or "otro elemento", x["M3"]))
    return out

def mixers_a_texto(filas):
    """«T001-104 | 8 | 10:20; T001-105 | 7.5 | 10:55»: guía, m³ y hora de cada mixer de un vaciado."""
    limpio = lambda x: re.sub(r"[|;]", " ", "" if x is None or x != x else str(x)).strip()
    return "; ".join(f"{limpio(f['Guia'])} | {num(f['M3']):g} | {limpio(f.get('Hora'))}" for f in filas)

def texto_a_mixers(txt):
    partes = [[y.strip() for y in x.split("|")] for x in str(txt or "").split(";") if "|" in x]
    return [{"Guia": p[0], "M3": num(p[1]), "Hora": p[2] if len(p) > 2 else ""} for p in partes]

def revisar_mixers(filas):
    """Limpia la lista de mixers y devuelve (mixers válidos, errores)."""
    texto, buenos, errores = (lambda x: "" if x is None or x != x else str(x).strip()), [], []
    for n, f in enumerate(filas, 1):
        g, m, h = texto(f.get("Guia")), num(f.get("M3")), texto(f.get("Hora"))
        if not g and m <= 0 and not h: continue
        if not g: errores.append(f"Mixer {n}: falta la guía.")
        elif m <= 0: errores.append(f"Mixer {n} ({g}): falta el volumen.")
        elif m > M3_MAX_MIXER: errores.append(f"Mixer {n} ({g}): {m:g} m³ no entra en un mixer. Pon una fila por cada mixer.")
        elif norm(g) in [norm(b["Guia"]) for b in buenos]: errores.append(f"La guía {g} está dos veces.")
        else: buenos.append({"Guia": g, "M3": m, "Hora": h})
    return buenos, errores

def con_pendientes(t, estados=("pendiente", "observado")):
    """La misma base, pero contando como aprobado lo que espera validación. Sirve para mostrar cuánto falta entrar."""
    out = dict(t)
    for h in VALIDADOR:
        x = t.get(h)
        if x is None or x.empty: continue
        e = estado_validacion(x)
        out[h] = x.assign(Estado_Validacion=e.where(~e.str.lower().isin(list(estados)), "Aprobado"))
    return out


# ---------------------------------------------------------------- tareo de planilla propia
ESTADOS_ASISTENCIA = ["Asistió", "Falta", "Permiso", "Descanso médico", "Vacaciones", "Descanso"]

def asistencia_del_dia(t, proyecto, fecha):
    """{código: registro} de la asistencia confirmada ese día."""
    x = del_proyecto(t.get("Asistencia_Obra"), proyecto)
    if x.empty: return {}
    return {str(r["Codigo"]).strip(): {**r, "_Fila": n} for n, r in x.to_dict(orient="index").items() if a_fecha(r["Fecha"]) == fecha}

def armar_asistencia(fecha, proyecto, filas, previas=None):
    """filas = [{Codigo, Trabajador, Estado, HH_Dia, Observacion}]; previas = horas ya repartidas por persona. Devuelve (registros, errores)."""
    regs, errores, previas = [], [], previas or {}
    for f in filas:
        quien, estado = f["Trabajador"] or f["Codigo"], str(f.get("Estado") or "").strip()
        hh, ya = num(f.get("HH_Dia")) if estado == "Asistió" else 0.0, num(previas.get(f["Codigo"]))
        if estado not in ESTADOS_ASISTENCIA: errores.append(f"{quien}: elige si asistió.")
        elif estado == "Asistió" and hh <= 0: errores.append(f"{quien}: asistió, pero no tiene horas.")
        elif hh > 16: errores.append(f"{quien}: {hh:g} horas en un día es demasiado.")
        elif ya > hh + 0.001: errores.append(f"{quien}: ya tiene {ya:g} HH repartidas en el tareo de ese día. Corrige primero el tareo.")
        else: regs.append({"Fecha": str(fecha), "Proyecto": proyecto, "Codigo": f["Codigo"], "Trabajador": f["Trabajador"], "Estado": estado, "HH_Dia": round(hh, 2), "Observacion": "" if f.get("Observacion") is None or f["Observacion"] != f["Observacion"] else str(f["Observacion"]).strip()})
    return regs, errores

def por_repartir(t, proyecto, fecha):
    """Horas de la asistencia que todavía no están en ninguna actividad. {código: HH}"""
    ya = horas_del_dia(t, proyecto, fecha)
    falta = {k: round(num(r.get("HH_Dia")) - ya.get(k, 0.0), 2) for k, r in asistencia_del_dia(t, proyecto, fecha).items()}
    return {k: v for k, v in falta.items() if v > 0.01}

def exceso_de_asistencia(t, registro, detalle, nombres):
    """Al corregir un tareo: quién quedaría con más horas que las de su asistencia de ese día, contando sus otros registros."""
    p, f = registro.get("Proyecto"), a_fecha(registro.get("Fecha"))
    asis, ya, antes = asistencia_del_dia(t, p, f), horas_del_dia(t, p, f), detalle_a_dict(registro.get("Detalle"))
    total = {k: ya.get(k, 0.0) - antes.get(k, 0.0) + num(v) for k, v in detalle.items()}
    return [f"{nombres.get(k, k)}: quedaría con {h:g} HH ese día y su asistencia es de {num(asis[k].get('HH_Dia')):g}." for k, h in total.items() if k in asis and h > num(asis[k].get("HH_Dia")) + 0.001]

def nombres_subfase(t, proyecto):
    x = del_proyecto(t.get("Meta_Subfase"), proyecto)
    return {} if x.empty else {str(s).strip(): str(d).strip() for s, d in zip(x["Subfase"], columna(x, "Descripcion"))}

def subfases(t, proyecto):
    """Las subfases de la obra: la misma lista para todos y en todos los controles. {código: {Fase, Nombre}}"""
    out = {}
    for hoja, nom in (("Meta_Subfase", "Descripcion"), ("Partidas_Proyecto", "Partida")):
        x = del_proyecto(t.get(hoja), proyecto)
        if x.empty: continue
        for s, f, n in zip(x["Subfase"].astype(str).str.strip(), x["Fase"].astype(str), columna(x, nom).astype(str).str.strip()):
            if s and s not in out: out[s] = {"Fase": f, "Nombre": n}
    return dict(sorted(out.items()))

def con_subfase(df, t, proyecto=None):
    """La tabla con su subfase, código y nombre, junto a la fase. Los registros que no la guardaron toman la de su partida. Sin proyecto, cada fila usa el suyo."""
    if df is None or df.empty: return df
    if proyecto is None: return pd.concat([con_subfase(g, t, p) for p, g in df.groupby(columna(df, "Proyecto").astype(str), sort=False)]).loc[df.index]
    nom, pp = subfases(t, proyecto), del_proyecto(t.get("Partidas_Proyecto"), proyecto)
    sub = {} if pp.empty else dict(zip(pp["Item"].astype(str).str.strip(), pp["Subfase"].astype(str).str.strip()))
    cod = ["" if s is None or s != s else str(s).strip() for s in columna(df, "Subfase")]
    cod = [s or sub.get(str(i).strip(), "") for s, i in zip(cod, columna(df, "Codigo_Partida"))]
    v = df.drop(columns=["Subfase"], errors="ignore").copy()
    v.insert(list(v.columns).index("Fase") + 1 if "Fase" in v.columns else 0, "Subfase", [f"{s} {nom[s]['Nombre']}".strip() if s in nom else s for s in cod])
    return v

def actividades(t, proyecto):
    """Todo lo que puede recibir horas: las partidas del presupuesto, sean de casa o de subcontrato, y cada subfase de costo directo para lo que no tiene partida."""
    nom, out = nombres_subfase(t, proyecto), {}
    for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records"):
        i, s = str(r["Item"]).strip(), str(r.get("Subfase", "") or "").strip()
        out[i] = {"Item": i, "Partida": r["Partida"], "Unidad": r["Unidad"], "Fase": str(r["Fase"]), "Subfase": s, "Nombre_Subfase": nom.get(s, "")}
    m = del_proyecto(t.get("Meta_Subfase"), proyecto)
    if not m.empty:
        for r in m[m["Tipo"].astype(str).str.upper() != "CI"].to_dict(orient="records"):
            s = str(r["Subfase"]).strip()
            out["GEN|" + s] = {"Item": "", "Partida": f"{nom.get(s) or 'Trabajos'} (sin partida)", "Unidad": "", "Fase": str(r["Fase"]), "Subfase": s, "Nombre_Subfase": nom.get(s, "")}
    return out

def armar_tareo(fecha, proyecto, filas, partidas, p, previas=None, frente="", comentario="", asistencia=None):
    """Convierte la grilla del día en un registro por actividad, con su subfase y las horas de cada obrero en Detalle.
    filas = [{Codigo, Trabajador, Costo_HH, Horas: {actividad: HH}}]; previas = horas ya registradas ese día; asistencia = {código: HH del día}, el tope de cada uno."""
    previas, grupos, errores, tope = previas or {}, {}, [], jornada(p, fecha)
    for f in filas:
        horas = {k: num(v) for k, v in f["Horas"].items() if num(v) != 0}
        if not horas: continue
        persona, quien = f.get("Codigo"), f.get("Trabajador") or "Total del día"
        if any(v < 0 for v in horas.values()): errores.append(f"{quien}: hay horas negativas."); continue
        total, antes = sum(horas.values()), num(previas.get(persona)) if persona else 0.0
        if persona and asistencia is not None and total + antes > num(asistencia.get(persona)) + 0.001:
            errores.append(f"{quien}: repartes {total + antes:g} HH y su asistencia es de {num(asistencia.get(persona)):g}" + (f" (ya tenía {antes:g} repartidas)." if antes else ".")); continue
        if persona and total + antes > 16: errores.append(f"{quien}: suma {total + antes:g} horas en el día" + (f" (ya tenía {antes:g} registradas)." if antes else ".")); continue
        # Pasada la jornada son horas extra; se reparten entre las partidas en proporción a sus horas.
        extra = max(0.0, total + antes - tope) - max(0.0, antes - tope) if persona else 0.0
        for k, h in horas.items():
            g = grupos.setdefault(k, {"hh": 0.0, "extra": 0.0, "costo": 0.0, "det": {}})
            g["hh"] += h; g["extra"] += extra * h / total; g["costo"] += h * (num(f.get("Costo_HH")) or (costo_hh(p, f["Categoria"]) if f.get("Categoria") else costo_hh_medio(p)))
            if persona: g["det"][persona] = g["det"].get(persona, 0.0) + h
    orden = {k: i for i, k in enumerate(partidas)}
    regs = []
    for k, g in sorted(grupos.items(), key=lambda x: orden.get(x[0], 9999)):
        q = partidas[k]
        regs.append({"Fecha": str(fecha), "Proyecto": proyecto, "Fase": q["Fase"], "Subfase": str(q.get("Subfase", "") or ""), "Frente": frente, "Categoria": "", "HH_Plan": "", "HH_Real": round(g["hh"], 2), "Costo_HH": round(g["costo"] / g["hh"], 4),
                     "Comentario": comentario, "Codigo_Partida": q.get("Item", ""), "Partida": q["Partida"], "Unidad": q.get("Unidad", ""), "HH_Extra": round(g["extra"], 2), "Trabajadores": len(g["det"]) or "", "Detalle": dict_a_detalle(g["det"])})
    return regs, errores

def corregir_tareo(registro, detalle, p, costos):
    """Vuelve a calcular un registro de tareo cuando su autor corrige las horas de cada persona."""
    d = {k: num(v) for k, v in detalle.items() if num(v) > 0}
    hh = sum(d.values())
    c = sum(v * (num(costos.get(k)) or costo_hh(p, registro.get("Categoria"))) for k, v in d.items())
    return {"HH_Real": round(hh, 2), "HH_Extra": round(min(num(registro.get("HH_Extra")), hh), 2), "Costo_HH": round(c / hh, 4) if hh else 0, "Trabajadores": len(d), "Detalle": dict_a_detalle(d)}

def _tareo(t, proyecto, estados=None):
    th = del_proyecto(t.get("TH_Tareo"), proyecto)
    if th.empty: return th
    e = estado_validacion(th).str.lower()
    th = th[e.isin(estados or APROBADOS) & ~columna(th, "Categoria").map(norm).str.contains("subcontrat")].copy()
    th["_f"], th["_hh"], th["_c"], th["_i"] = columna(th, "Fecha").map(a_fecha), cnum(th, "HH_Real"), cnum(th, "Costo_HH"), columna(th, "Codigo_Partida").astype(str).str.strip()
    # Los tareos anteriores no guardaban la subfase: se toma la de su partida.
    pp = del_proyecto(t.get("Partidas_Proyecto"), proyecto)
    sub = {} if pp.empty else dict(zip(pp["Item"].astype(str).str.strip(), columna(pp, "Subfase").astype(str).str.strip()))
    th["_s"] = [str(s or "").strip() or sub.get(i, "") for s, i in zip(columna(th, "Subfase"), th["_i"])]
    return th[th["_f"].notna() & (th["_hh"] > 0)]

def horas_del_dia(t, proyecto, fecha):
    """Horas ya registradas ese día por persona, para no tarear dos veces a la misma."""
    th = _tareo(t, proyecto, APROBADOS + ["pendiente", "observado"])
    out = {}
    if th.empty: return out
    for d in columna(th[th["_f"] == fecha], "Detalle"):
        for k, v in detalle_a_dict(d).items(): out[k] = out.get(k, 0.0) + v
    return out

def costo_tareo(t, proyecto):
    """Costo de mano de obra propia de cada registro. Con la planilla de la semana aprobada, lo pagado a cada obrero se reparte entre las actividades donde trabajó, según sus horas; mientras tanto vale el costo por HH estimado.
    Un pago sin obrero (el total de la semana) se reparte entre las horas que no tienen pago propio.
    Devuelve (tareo con _costo y _tarifa, [(domingo, monto)] de lo pagado que no tiene horas en el tareo)."""
    th = _tareo(t, proyecto)
    pl = solo_aprobados(del_proyecto(t.get("Planilla_Semanal"), proyecto))
    suyo, general, sueltas = {}, {}, {}
    if not pl.empty:
        for f, tp, k, m in zip(columna(pl, "Fecha").map(a_fecha), columna(pl, "Tipo").map(norm), columna(pl, "Codigo").fillna("").astype(str).str.strip(), cnum(pl, "Costo_Total")):
            if not f or tp == "staff" or m <= 0: continue
            if k: suyo[(domingo(f), k)] = suyo.get((domingo(f), k), 0.0) + m
            else: general[domingo(f)] = general.get(domingo(f), 0.0) + m
    dets, hh, resto = [], {}, {}
    if not th.empty:
        th["_dom"] = th["_f"].map(domingo)
        dets = [detalle_a_dict(x) for x in columna(th, "Detalle")]
        for d, det in zip(th["_dom"], dets):
            for k, v in det.items(): hh[(d, k)] = hh.get((d, k), 0.0) + v
    tarifa = {x: m / hh[x] for x, m in suyo.items() if hh.get(x)}
    libres = [max(0.0, h - sum(v for k, v in det.items() if (d, k) in tarifa)) for d, h, det in zip(th["_dom"], th["_hh"], dets)] if dets else []
    for d, x in zip(th["_dom"] if dets else [], libres): resto[d] = resto.get(d, 0.0) + x
    for (d, k), m in suyo.items():
        if (d, k) not in tarifa: sueltas[d] = sueltas.get(d, 0.0) + m
    for d, m in general.items():
        if resto.get(d, 0.0) <= 0.001: sueltas[d] = sueltas.get(d, 0.0) + m
    if not th.empty:
        th["_costo"] = [sum(v * tarifa[(d, k)] for k, v in det.items() if (d, k) in tarifa) + x * (general[d] / resto[d] if general.get(d) and resto[d] > 0.001 else c) for d, det, x, c in zip(th["_dom"], dets, libres, th["_c"])]
        th["_tarifa"] = th["_costo"] / th["_hh"]
    return th, sorted(sueltas.items())

def tareo_faseado(t, proyecto, dom, incluir_pendientes=True):
    """Tareo de la semana por subfase, actividad y día, con sus HH meta, acumuladas y saldo (formato TH-001)."""
    th = _tareo(t, proyecto, APROBADOS + (["pendiente", "observado"] if incluir_pendientes else []))
    if th.empty: return pd.DataFrame()
    th = th[th["_f"] <= dom]
    ratios, met = ratios_hh(t, proyecto), {str(i).strip(): num(m) for i, m in zip(*[columna(del_proyecto(t.get("Partidas_Proyecto"), proyecto), c) for c in ("Item", "Metrado")])}
    lunes, filas, nom = dom - timedelta(days=6), [], nombres_subfase(t, proyecto)
    for (s, fase, i, part), g in th.groupby(["_s", columna(th, "Fase").astype(str), "_i", columna(th, "Partida").astype(str)]):
        dias = [float(g.loc[g["_f"] == lunes + timedelta(days=n), "_hh"].sum()) for n in range(7)]
        acum, meta = float(g["_hh"].sum()), num(ratios.get(i, {}).get("IP_Meta")) * met.get(i, 0.0)
        filas.append({"Subfase": f"{s} {nom.get(s, '')}".strip() or fase, "Item": i, "Partida": part or "Sin partida", "Und": str(g["Unidad"].iloc[-1]) if "Unidad" in g else "", "HH_Meta": round(meta, 1) if meta else None, "HH_Anterior": round(acum - sum(dias), 1), **{d: round(h, 1) for d, h in zip(DIAS_SEMANA, dias)},
                      "HH_Semana": round(sum(dias), 1), "HH_Acumuladas": round(acum, 1), "Saldo_HH": round(meta - acum, 1) if meta else None, "Consumo_Pct": round(acum / meta * 100, 1) if meta else None})
    return pd.DataFrame(filas)

def tareo_trabajadores(t, personal, proyecto, dom, p):
    """Horas de cada trabajador por día de la semana: la base de la planilla semanal."""
    th = _tareo(t, proyecto, APROBADOS + ["pendiente", "observado"])
    lunes, dias, asis = dom - timedelta(days=6), {}, {}
    if not th.empty:
        for f, d in zip(th["_f"], columna(th, "Detalle")):
            if not lunes <= f <= dom: continue
            for k, v in detalle_a_dict(d).items(): dias.setdefault(k, [0.0] * 7)[f.weekday()] += v
    a = del_proyecto(t.get("Asistencia_Obra"), proyecto)
    if not a.empty:
        for f, k, e, h in zip(a["Fecha"].map(a_fecha), a["Codigo"].astype(str).str.strip(), a["Estado"].astype(str).str.strip(), cnum(a, "HH_Dia")):
            if not f or not lunes <= f <= dom: continue
            x = asis.setdefault(k, [0.0, 0]); x[0] += h; x[1] += e == "Falta"; dias.setdefault(k, [0.0] * 7)
    quien = {str(r["Codigo"]).strip(): r for r in del_proyecto(personal, proyecto).to_dict(orient="records")}
    filas = []
    for k, h in sorted(dias.items()):
        extra = sum(max(0.0, x - jornada(p, lunes + timedelta(days=n))) for n, x in enumerate(h))
        q = quien.get(k, {})
        filas.append({"Codigo": k, "Trabajador": q.get("Trabajador", ""), "Categoria": q.get("Categoria", ""), **dict(zip(DIAS_SEMANA, h)), "HH_Total": round(sum(h), 2), "HH_Normales": round(sum(h) - extra, 2), "HH_Extra": round(extra, 2),
                      "HH_Asistencia": round(asis[k][0], 2) if k in asis else None, "Por_Repartir": round(max(0.0, asis[k][0] - sum(h)), 2) if k in asis else None, "Faltas": asis[k][1] if k in asis else None})
    return pd.DataFrame(filas)


# ---------------------------------------------------------------- ISP: productividad de la planilla propia
def ratios_hh(t, proyecto):
    x = del_proyecto(t.get("Ratios_HH"), proyecto)
    return {} if x.empty else {str(r["Item"]).strip(): r for r in x.to_dict(orient="records") if num(r.get("IP_Meta")) > 0}

def es_casa(v): return any(x in norm(v) for x in ("casa", "house"))

def _metrados(t, proyecto):
    """Avance aprobado como (fecha, partida, metrado, quién). En las partidas con etapas el metrado va multiplicado por el peso de la suya, porque el ratio de HH es de la partida completa. Quién lo ejecutó se elige en el reporte de avance: True in house, False subcontrato, None sin indicar."""
    rs = solo_aprobados(del_proyecto(t.get("RS_Campo"), proyecto))
    if rs.empty: return []
    et = etapas_partida(t, proyecto)
    return [(f, i, m * w, es_casa(e) if str(e or "").strip() else None) for f, i, m, e, w in ((f, i, m, e, peso_registro(et, i, k)) for f, i, m, e, k in zip(columna(rs, "Fecha").map(a_fecha), columna(rs, "Codigo_Partida").astype(str).str.strip(), cnum(rs, "Metrado_Real"), columna(rs, "Ejecuta").fillna(""), clave_etapas(rs))) if f and m * w > 0]

def ip_referencia(partida, unidad):
    n, u = norm(partida), norm(str(unidad).replace("²", "2").replace("³", "3"))
    return next(((ip, de) for claves, und, ip, de in IP_REFERENCIA if u == und and all(c in n for c in claves) and "desencofrado" not in n), (None, ""))

def isp_subfases(t, proyecto, corte=None):
    """ISP por subfase. HH ganadas (valor ganado) = metrado aprobado que el reporte de avance marca in house × ratio. HH invertidas = tareo aprobado de esa subfase.
    El resultado es ganadas − invertidas. Se compara solo donde hay ambas y ningún ratio falta. Devuelve (tabla, resumen)."""
    corte = corte or hoy(); lunes = domingo(corte) - timedelta(days=6)
    th, part, ratios, sub = _tareo(t, proyecto), {str(r["Item"]).strip(): r for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}, ratios_hh(t, proyecto), subfases(t, proyecto)
    x, sin_ratio, res = {}, set(), {"hh": 0.0, "hh_sin_subfase": 0.0, "sin_ejecutor": 0}
    def de(s): return x.setdefault(s, {"inv": 0.0, "inv_s": 0.0, "gan": 0.0, "gan_s": 0.0, "ven": 0.0, "met": 0.0, "met_s": 0.0, "und": set(), "sc": False, "falta": False, "falta_v": False})
    if not th.empty:
        for s, f, h in zip(th["_s"], th["_f"], th["_hh"]):
            if f > corte: continue
            res["hh"] += h
            if not s: res["hh_sin_subfase"] += h; continue
            a = de(s); a["inv"] += h; a["inv_s"] += h if f >= lunes else 0.0
    for f, i, m, casa in _metrados(t, proyecto):
        if f > corte or i not in part: continue
        a = de(str(part[i].get("Subfase", "") or "").strip()); res["sin_ejecutor"] += casa is None
        if not casa: a["sc"] = True; continue
        ipm, ipv = num(ratios.get(i, {}).get("IP_Meta")), num(ratios.get(i, {}).get("IP_Venta"))
        a["met"] += m; a["gan"] += m * ipm; a["ven"] += m * ipv; a["und"].add(norm(part[i]["Unidad"])); a["falta_v"] |= ipv <= 0
        if f >= lunes: a["met_s"] += m; a["gan_s"] += m * ipm
        if ipm <= 0: a["falta"] = True; sin_ratio.add(i)
    filas = []
    for s, a in sorted(x.items()):
        if not a["inv"] and not a["met"]: continue
        ok = a["inv"] > 0 and a["met"] > 0 and not a["falta"]; ok_v = ok and not a["falta_v"]
        una = a["met"] > 0 and len(a["und"]) == 1  # con una sola unidad la subfase también tiene su IP
        estado = ("En meta" if a["gan"] >= a["inv"] - 1e-6 else ("Sobre presupuesto" if ok_v and a["inv"] > a["ven"] + 1e-6 else "Sobre meta")) if ok else ("Sin avance in house" if a["met"] <= 0 else ("Falta ratio" if a["falta"] else "Falta tareo"))
        filas.append({"Subfase": s, "Nombre": sub.get(s, {}).get("Nombre", ""), "Fase": sub.get(s, {}).get("Fase", ""), "HH_Ganadas": round(a["gan"], 1) if a["met"] > 0 and not a["falta"] else None, "HH_Invertidas": round(a["inv"], 1), "HH_GP": round(a["gan"] - a["inv"], 1) if ok else None, "Indice": round(a["gan"] / a["inv"], 3) if ok else None,
                      "HH_Ganadas_Venta": round(a["ven"], 1) if a["met"] > 0 and not a["falta_v"] else None, "HH_GP_Venta": round(a["ven"] - a["inv"], 1) if ok_v else None, "Ganadas_Semana": round(a["gan_s"], 1) if a["met"] > 0 and not a["falta"] else None, "Invertidas_Semana": round(a["inv_s"], 1), "Estado": estado, "Con_SC": "Sí" if a["sc"] else "No",
                      "IP_Meta": round(a["gan"] / a["met"], 3) if una and not a["falta"] else None, "IP_Venta": round(a["ven"] / a["met"], 3) if una and not a["falta_v"] else None, "IP_Real": round(a["inv"] / a["met"], 3) if una and a["inv"] > 0 else None})
    df = pd.DataFrame(filas)
    con, con_v = (df[df[c].notna()] if len(df) else df for c in ("HH_GP", "HH_GP_Venta"))
    suma = lambda q, c: round(float(q[c].sum()), 1) if len(q) else None
    res.update({"ganadas": suma(con, "HH_Ganadas"), "invertidas": suma(con, "HH_Invertidas"), "hh_ganadas": suma(con, "HH_GP"), "hh_ganadas_venta": suma(con_v, "HH_GP_Venta"), "sin_ratio": sorted(sin_ratio),
                "hh_sin_avance": round(float(df.loc[df["Estado"] == "Sin avance in house", "HH_Invertidas"].sum()), 1) if len(df) else 0.0, "sin_tareo": df.loc[df["Estado"] == "Falta tareo", "Subfase"].tolist() if len(df) else []})
    res["indice"] = round(res["ganadas"] / res["invertidas"], 3) if res["invertidas"] else None
    res["hh"], res["hh_sin_subfase"] = round(res["hh"], 1), round(res["hh_sin_subfase"], 1)
    return df, res

def isp_curva(t, proyecto, subs, corte=None):
    """HH ganadas e invertidas de esas subfases, por semana y acumuladas."""
    corte, subs, s = corte or hoy(), set(subs), {}
    part, ratios, th = {str(r["Item"]).strip(): str(r.get("Subfase", "") or "").strip() for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}, ratios_hh(t, proyecto), _tareo(t, proyecto)
    if not th.empty:
        for k, f, h in zip(th["_s"], th["_f"], th["_hh"]):
            if k in subs and f <= corte: s.setdefault(domingo(f), [0.0, 0.0])[1] += h
    for f, i, m, casa in _metrados(t, proyecto):
        if casa and part.get(i) in subs and f <= corte: s.setdefault(domingo(f), [0.0, 0.0])[0] += m * num(ratios.get(i, {}).get("IP_Meta"))
    out, ga, ia = [], 0.0, 0.0
    d = min(s) if s else None
    while s and d <= max(s):  # las semanas sin registros también van, para que la curva no salte
        g, i = s.get(d, (0.0, 0.0)); ga += g; ia += i
        out.append({"Semana_al": d, "Ganadas_Semana": round(g, 1), "Invertidas_Semana": round(i, 1), "Ganadas_Acum": round(ga, 1), "Invertidas_Acum": round(ia, 1), "Indice_Acum": round(ga / ia, 3) if ia > 0 else None}); d += timedelta(days=7)
    return pd.DataFrame(out)

def isp(t, proyecto, corte=None):
    """El detalle del ISP por partida (formato ISP-001): IP = HH de casa ÷ metrado in house. Solo cuenta lo aprobado."""
    corte = corte or hoy()
    lunes, th = domingo(corte) - timedelta(days=6), _tareo(t, proyecto)
    if not th.empty: th = th[th["_f"] <= corte]
    if th.empty: return pd.DataFrame()
    part, met = {str(r["Item"]).strip(): r for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}, {}
    for f, i, m, casa in _metrados(t, proyecto):
        if f > corte: continue
        a = met.setdefault(i, [0.0, 0.0, 0.0]); a[2] += m
        if casa: a[0] += m; a[1] += m if f >= lunes else 0.0
    ratios, filas = ratios_hh(t, proyecto), []
    for i, g in th[th["_i"].isin(part)].groupby("_i"):
        q, r = part[i], ratios.get(i, {})
        hh, hs = float(g["_hh"].sum()), float(g.loc[g["_f"] >= lunes, "_hh"].sum())
        (m, ms, mt), ipm, ipv, total = met.get(i, [0.0, 0.0, 0.0]), num(r.get("IP_Meta")), num(r.get("IP_Venta")), num(q["Metrado"])
        ip = hh / m if m > 0 else None
        gp = m * ipm - hh if m > 0 and ipm > 0 else None
        gv = m * ipv - hh if m > 0 and ipv > 0 else None
        # Solo se proyecta lo que hasta hoy hizo casa por completo: si también hay subcontrato, no se sabe quién hará el saldo.
        todo_casa = m > 0 and mt - m < 1e-6
        estado = "Sin avance in house" if ip is None else ("Falta ratio" if ipm <= 0 else ("En meta" if ip <= ipm * 1.0001 else ("Sobre presupuesto" if ipv > 0 and ip > ipv * 1.0001 else "Sobre meta")))
        filas.append({"Subfase": str(q.get("Subfase", "") or "").strip(), "Item": i, "Partida": q["Partida"], "Unidad": q["Unidad"], "Metrado": total, "Metrado_Semana": round(ms, 2), "Metrado_Acum": round(m, 2), "Avance_Pct": round(min(1.0, mt / total) * 100, 1) if total > 0 else 0.0,
                      "IP_Venta": ipv or None, "IP_Meta": ipm or None, "IP_Semana": round(hs / ms, 3) if ms > 0 else None, "IP_Acum": round(ip, 3) if ip is not None else None, "HH_Semana": round(hs, 1), "HH_Acum": round(hh, 1),
                      "HH_GP_Semana": round(ms * ipm - hs, 1) if ms > 0 and ipm > 0 else None, "HH_GP_Acum": round(gp, 1) if gp is not None else None, "HH_GP_Venta": round(gv, 1) if gv is not None else None,
                      "HH_Proyectadas": round(hh + max(0.0, total - mt) * ip, 0) if todo_casa else None, "HH_Meta": round(total * ipm, 0) if todo_casa and ipm > 0 else None, "Estado": estado})
    return pd.DataFrame(filas)

def isp_semanas(t, proyecto, item):
    """HH, metrado in house e IP de una partida, semana a semana."""
    th = _tareo(t, proyecto)
    s = {}
    if not th.empty:
        for f, h in zip(th.loc[th["_i"] == item, "_f"], th.loc[th["_i"] == item, "_hh"]): s.setdefault(domingo(f), [0.0, 0.0])[0] += h
    for f, i, m, casa in _metrados(t, proyecto):
        if i == item and casa: s.setdefault(domingo(f), [0.0, 0.0])[1] += m
    out, hh, mt = [], 0.0, 0.0
    for d, (h, m) in sorted(s.items()):
        hh += h; mt += m
        out.append({"Semana_al": d, "HH": round(h, 1), "Metrado": round(m, 2), "IP_Semana": round(h / m, 3) if m > 0 and h > 0 else None, "IP_Acumulado": round(hh / mt, 3) if mt > 0 and hh > 0 else None})
    return pd.DataFrame(out)

def horas_sin_avance(t, proyecto, corte=None):
    """Horas y costo de casa en subfases sin avance in house: apoyo a un subcontrato o avance que falta reportar. Suman al RO, pero no dan HH ganadas."""
    corte = corte or hoy()
    df, _ = isp_subfases(t, proyecto, corte)
    if df.empty: return pd.DataFrame()
    sc = dict(zip(df["Subfase"], df["Con_SC"]))
    th, _ = costo_tareo(t, proyecto)
    th = th[(th["_f"] <= corte) & th["_s"].isin(df.loc[df["Estado"] == "Sin avance in house", "Subfase"])]
    if th.empty: return pd.DataFrame()
    nom = nombres_subfase(t, proyecto)
    return pd.DataFrame([{"Subfase": f"{s} {nom.get(s, '')}".strip(), "Item": i, "Partida": p, "HH": round(float(g["_hh"].sum()), 1), "Costo": round(float(g["_costo"].sum()), 2), "Desde": g["_f"].min(), "Hasta": g["_f"].max(), "Avance reportado": "Del subcontrato" if sc.get(s) == "Sí" else "Ninguno"} for (s, i, p), g in th.groupby(["_s", "_i", columna(th, "Partida").astype(str)])])

def traslado_casa(t, proyecto):
    """Meta que pasa de subcontratos a mano de obra propia. De cada partida con ratio pasa la parte que el avance aprobado marca in house. La meta total no cambia. {fase: S/}"""
    ratios, parte = ratios_hh(t, proyecto), {}
    for _, i, m, casa in _metrados(t, proyecto): a = parte.setdefault(i, [0.0, 0.0]); a[0] += m if casa else 0.0; a[1] += m
    part, meta = del_proyecto(t.get("Partidas_Proyecto"), proyecto), del_proyecto(t.get("Meta_Subfase"), proyecto)
    if not ratios or part.empty or meta.empty: return {}
    costo, pide = costo_hh_medio(parametros(t, proyecto)), {}
    for i, s, m in zip(part["Item"].astype(str).str.strip(), part["Subfase"].astype(str), cnum(part, "Metrado")):
        if i in ratios and parte.get(i, [0.0])[0] > 0: pide[s] = pide.get(s, 0.0) + num(ratios[i]["IP_Meta"]) * m * parte[i][0] / parte[i][1] * costo
    out = {}
    for s, f, mo, sc in zip(meta["Subfase"].astype(str), meta["Fase"].astype(str), cnum(meta, "Meta_MO") + cnum(meta, "Cambio_MO"), cnum(meta, "Meta_SC") + cnum(meta, "Cambio_SC")):
        x = min(max(0.0, pide.get(s, 0.0) - mo), max(0.0, sc))
        if x > 0.5: out[f] = out.get(f, 0.0) + x
    return out


# ---------------------------------------------------------------- almacén y concreto: a qué precio pasa al costo
def _clave_mat(p, c): return (str(p).strip().upper(), str(c).strip().upper())

@una_vez(copiar=False)
def precios_ref(t):
    """Precio de referencia de cada material: el vigente que fijó la PMO u Oficina Técnica o, si no hay, el del presupuesto meta."""
    ref, ins, pa = {}, t.get("Insumos_Proyecto"), t.get("Parametros_Obra")
    if ins is not None and not ins.empty:
        for p, c, v in zip(columna(ins, "Proyecto"), columna(ins, "Codigo"), cnum(ins, "Meta_Unidad")):
            if v > 0: ref.setdefault(_clave_mat(p, c), (v, "Precio meta"))
    if pa is not None and not pa.empty:
        for p, k, v in zip(columna(pa, "Proyecto"), columna(pa, "Clave").astype(str), columna(pa, "Valor")):
            if k.strip().upper().startswith("PRECIO:") and num(v) > 0: ref[_clave_mat(p, k.strip()[7:])] = (num(v), "Precio vigente")
    for (p, c), e in codigos_unicos(t).items():  # el mismo material con dos códigos tiene un solo precio
        x = [ref[k] for k in ((p, e), (p, c)) if k in ref]
        if x: ref[(p, e)] = ref[(p, c)] = next((v for v in x if v[1] == "Precio vigente"), x[0])
    return ref

def es_concreto(material):
    # El premezclado no pasa por almacén: se registra al vaciar, con su metrado teórico.
    n = norm(material)
    return "concreto" in n and "premez" in n

@una_vez(copiar=False)
def codigos_unicos(t):
    """Un mismo material puede tener dos códigos en el presupuesto: el que pone SEMBRA y el que pone el subcontratista. En almacén es uno solo. {(OBRA, código): código que manda}"""
    ins, g, out = t.get("Insumos_Proyecto"), {}, {}
    if ins is None or ins.empty: return out
    for p, c, m, u, s in zip(columna(ins, "Proyecto"), columna(ins, "Codigo"), columna(ins, "Material"), columna(ins, "Unidad"), columna(ins, "Suministra")):
        k = _clave_mat(p, c)
        if k[1] and norm(m): d = g.setdefault((k[0], norm(m), norm(u)), {}); d[k[1]] = d.get(k[1], True) and norm(s) == "subcontratista"
    for (p, _, _), d in g.items():
        if len(d) > 1: e = min(d, key=lambda c: (d[c], c)); out.update({(p, c): e for c in d if c != e})
    return out

def orden_kardex(mv):
    """Los vales se pasan del papel al final del día y la hora no dice qué fue primero: en una misma fecha entran los ingresos, luego las devoluciones y las salidas, y al cierre los ajustes."""
    tipo = columna(mv, "Tipo_Movimiento").map(norm)
    n = tipo.map(lambda x: 0 if "entrada" in x else (1 if "devol" in x else (3 if "ajuste" in x else 2)))
    f = columna(mv, "Fecha").astype(str)
    return mv.assign(_d=f.str[:10], _n=n, _h=f).sort_values(["_d", "_n", "_h"], kind="stable").drop(columns=["_d", "_n", "_h"])

@una_vez(copiar=False)
def _recorrer_kardex(t, proyecto):
    """Los movimientos aprobados, en orden y a costo promedio. Devuelve (valor inicial, [(fila, fecha, tipo, monto, origen del precio, cuánto cambió el valor del almacén)])."""
    ref, uni, P, stock, prom, out = precios_ref(t), codigos_unicos(t), str(proyecto).strip().upper(), {}, {}, []
    inv, mv = del_proyecto(t.get("Inventario_Stock"), proyecto), solo_aprobados(del_proyecto(t.get("CS_Movimientos"), proyecto))
    una = lambda c: uni.get((P, str(c).strip().upper()), str(c).strip().upper())
    pr = lambda k: ref.get((P, k), (0.0, "Sin precio"))
    vale = lambda k: stock.get(k, 0.0) * (prom.get(k) or pr(k)[0])
    if not inv.empty:
        for c, s, u in zip(columna(inv, "Codigo"), cnum(inv, "Stock_Actual"), cnum(inv, "Costo_Unitario")): stock[una(c)], prom[una(c)] = s, u
    inicial = sum(vale(k) for k in stock)
    for n, r in (orden_kardex(mv).iterrows() if not mv.empty else ()):
        k, tipo, q, cu = una(r.get("Codigo", "")), norm(r.get("Tipo_Movimiento")), num(r.get("Cantidad")), num(r.get("Costo_Unitario"))
        s, rf, antes, monto, de = stock.get(k, 0.0), pr(k), vale(k), 0.0, ""
        en_conteo = not str(r.get("Id_Registro", "") or "").strip()  # los movimientos anteriores a la validación ya están dentro del conteo
        if "entrada" in tipo:
            clase, cu = "entrada", cu or rf[0]; monto = q * cu
            if cu > 0 and q > 0 and not en_conteo: prom[k] = (max(s, 0) * prom.get(k, 0.0) + q * cu) / (max(s, 0) + q)
            if not en_conteo: stock[k] = s + q
        elif "ajuste" in tipo:
            clase = "ajuste"
            if not en_conteo: stock[k] = q
        elif "salida" in tipo or "devol" in tipo:
            clase, signo = ("salida", 1) if "salida" in tipo else ("devolucion", -1)
            if not en_conteo: stock[k] = s - signo * q
            if cu > 0: monto, de = signo * (num(r.get("Costo_Total")) or q * cu), "Precio registrado"
            elif prom.get(k): monto, de = signo * q * prom[k], "Promedio de almacén"
            else: monto, de = signo * q * rf[0], rf[1]
        else: continue
        out.append((n, a_fecha(r.get("Fecha")), clase, monto, de, vale(k) - antes))
    return inicial, out

def valorizar_kardex(t, proyecto):
    """Costo de cada salida y devolución aprobada: su propio precio, el promedio de almacén o, si nunca hubo precio, el de referencia. {fila: (monto, origen)}"""
    return {n: (monto, de) for n, _, clase, monto, de, _ in _recorrer_kardex(t, proyecto)[1] if clase in ("salida", "devolucion")}

def por_descontar(t, proyecto):
    """Filas del kardex entregadas a un SC con la opción de descontárselas: no son costo de materiales, porque se recuperan en su valorización."""
    mv = del_proyecto(t.get("CS_Movimientos"), proyecto)
    return set() if mv.empty else {n for n, d in zip(mv.index, columna(mv, "Descontar_SC")) if es_si(d)}

def stock_mensual(t, proyecto, hasta=None):
    """Valor del almacén mes a mes: lo que había, lo que entró, lo que salió y lo que quedó. Lo que queda al cierre está comprado y sin usar: es el gasto previsto del mes, aparte del consumo que ya está en el RO."""
    hasta, sale, m = hasta or hoy(), por_descontar(t, proyecto), {}
    valor, movs = _recorrer_kardex(t, proyecto)
    for n, f, clase, monto, _, cambio in movs:
        if not f or f > hasta: continue
        x = m.setdefault(_im(f), [0.0, 0.0, 0.0, 0.0]); x[3] += cambio
        if clase == "entrada": x[0] += monto
        elif clase != "ajuste": x[2 if n in sale else 1] += monto
    if not m: return pd.DataFrame()
    filas = []
    for i in range(min(m), _im(hasta) + 1):
        ent, con, des, cambio = m.get(i, [0.0] * 4)
        filas.append({"Mes": _ini_mes(i), "Cierre": min(_fin_mes(i), hasta), "Inicial": round(valor, 2), "Ingresos": round(ent, 2), "Consumido": round(con, 2), "A_Descontar": round(des, 2), "Ajustes": round(cambio - ent + con + des, 2) or 0.0, "Previsto": round(valor + cambio, 2)})
        valor += cambio
    return pd.DataFrame(filas)

def tabla_vaciados(t, proyecto, estados=None):
    """Vaciados de concreto con su desperdicio: recibido − teórico − lo que se aprovechó en otro elemento."""
    v = del_proyecto(t.get("Concreto_Vaciados"), proyecto)
    if v.empty: return pd.DataFrame()
    v = v[estado_validacion(v).str.lower().isin(estados or APROBADOS)].copy()
    if v.empty: return pd.DataFrame()
    ref, v = precios_ref(t), con_subfase(v, t, proyecto)
    for c in ("M3_Teorico", "M3_Recibido", "M3_Reusado", "Costo_Unitario"): v[c] = cnum(v, c)
    pr = [(u, "Precio registrado") if u > 0 else ref.get(_clave_mat(proyecto, c), (0.0, "Sin precio")) for u, c in zip(v["Costo_Unitario"], columna(v, "Codigo"))]
    v["_f"], v["Precio"], v["Origen_Precio"] = columna(v, "Fecha").map(a_fecha), [a for a, _ in pr], [b for _, b in pr]
    v["Desperdicio"] = (v["M3_Recibido"] - v["M3_Teorico"] - v["M3_Reusado"]).round(3)
    v["Desperdicio_Pct"] = [round(d / m * 100, 1) if m > 0 else None for d, m in zip(v["Desperdicio"], v["M3_Teorico"])]
    v["Costo"], v["Perdida"] = (v["M3_Recibido"] * v["Precio"]).round(2), (v["Desperdicio"] * v["Precio"]).round(2)
    ppto = desperdicio_ppto(t, proyecto)
    v["Etapa"] = [str(e or "").strip() or "Sin etapa" for e in columna(v, "Etapa")]
    v["Ppto_Pct"] = pd.Series([ppto.get(e) for e in v["Etapa"]], index=v.index, dtype=float)
    return v

def curva_concreto(v):
    """Cada fecha de vaciado: m³ del plano y de mixers, desperdicio del día y acumulado."""
    x = v[v["_f"].notna()]
    if x.empty: return pd.DataFrame()
    g = x.groupby("_f", as_index=False).agg(M3_Teorico=("M3_Teorico", "sum"), M3_Recibido=("M3_Recibido", "sum"), Desperdicio=("Desperdicio", "sum"), Elementos=("Elemento", lambda s: ", ".join(dict.fromkeys(map(str, s))))).sort_values("_f")
    pct = lambda d, m: [round(a / b * 100, 1) if b > 0 else None for a, b in zip(d, m)]
    g["Dia_Pct"], g["Acum_Pct"] = pct(g["Desperdicio"], g["M3_Teorico"]), pct(g["Desperdicio"].cumsum(), g["M3_Teorico"].cumsum())
    return g.reset_index(drop=True)

def partidas_concreto(t, proyecto):
    """Las partidas de concreto en m³ con su metrado del presupuesto y el volumen de plano ya vaciado, aprobado y por validar. {item: datos}"""
    a = avance_partidas(t, proyecto)
    if a.empty: return {}
    out = {r["Item"]: {**{k: r[k] for k in ("Item", "Partida", "Subfase", "Fase", "Unidad", "Metrado")}, "Vaciado": 0.0, "Por_Validar": 0.0} for r in a.to_dict(orient="records") if "concreto" in norm(r["Partida"]) and norm(r["Unidad"]) == "m3"}
    for campo, estados in (("Vaciado", APROBADOS), ("Por_Validar", ["pendiente", "observado"])):
        v = tabla_vaciados(t, proyecto, estados)
        if v.empty: continue
        for i, m in zip(columna(v, "Codigo_Partida").astype(str).str.strip(), v["M3_Teorico"]):
            if i in out: out[i][campo] = round(out[i][campo] + m, 3)
    return out

def estado_desperdicio(pct, ppto):
    nada = lambda x: x is None or (isinstance(x, float) and math.isnan(x))
    if nada(pct): return "Sin volumen del plano"
    if pct < -1: return "Llegó menos que el plano"
    if nada(ppto): return "Falta el % presupuestado"
    return "Dentro de lo presupuestado" if pct <= ppto + 1e-9 else "Sobre lo presupuestado"

def resumen_concreto(v, por):
    """Suma los vaciados por las columnas pedidas. El % presupuestado de cada grupo pesa las etapas por su volumen del plano; si a una le falta, el grupo queda sin él."""
    if v is None or v.empty: return pd.DataFrame()
    v = v.assign(_ppto=v["M3_Teorico"] * v["Ppto_Pct"] / 100, _falta=v["Ppto_Pct"].isna())
    g = v.groupby(por, as_index=False)[["M3_Teorico", "M3_Recibido", "M3_Reusado", "Desperdicio", "Costo", "Perdida", "_ppto", "_falta"]].sum()
    g.insert(len(por), "Vaciados", v.groupby(por).size().values)
    g["Desperdicio_Pct"] = [round(d / m * 100, 1) if m > 0 else None for d, m in zip(g["Desperdicio"], g["M3_Teorico"])]
    g["Ppto_Pct"] = pd.Series([round(p / m * 100, 1) if m > 0 and not f else None for p, m, f in zip(g["_ppto"], g["M3_Teorico"], g["_falta"])], index=g.index, dtype=float)
    g["Estado"] = [estado_desperdicio(a, b) for a, b in zip(g["Desperdicio_Pct"], g["Ppto_Pct"])]
    return g.drop(columns=["_ppto", "_falta"]).round(2)

def consumo_materiales(t, proyecto):
    """Lo que ya salió a obra por fase y material (salidas menos devoluciones, más los vaciados aprobados). {(fase, código): cantidad}"""
    out, mv, v = {}, solo_aprobados(del_proyecto(t.get("CS_Movimientos"), proyecto)), tabla_vaciados(t, proyecto)
    uni, P = codigos_unicos(t), str(proyecto).strip().upper()
    def suma(f, c, q): c = str(c).strip().upper(); k = (str(f).strip(), uni.get((P, c), c)); out[k] = out.get(k, 0.0) + q
    if not mv.empty:
        for f, c, tm, q in zip(columna(mv, "Fase"), columna(mv, "Codigo"), columna(mv, "Tipo_Movimiento").map(norm), cnum(mv, "Cantidad")):
            s = 1 if "salida" in tm else (-1 if "devol" in tm else 0)
            if s: suma(f, c, s * q)
    if not v.empty:
        for f, c, q in zip(columna(v, "Fase"), columna(v, "Codigo"), v["M3_Recibido"]): suma(f, c, q)
    return out

def stock_disponible(t, proyecto):
    """Stock aprobado más las entradas y menos las salidas que esperan validación: lo que de verdad hay para entregar. {código: cantidad}"""
    s = tabla_stock(con_pendientes(t), proyecto)
    return {} if s.empty else dict(zip(s["Codigo"], s["Stock"]))


# ---------------------------------------------------------------- almacén: ingreso, salida, devolución, conteo y pedidos
DIAS_URGENTE, DIAS_PEDIR, SEMANAS_USO = 3, 10, 4  # con cuántos días de material se avisa, y de cuántas semanas sale el uso promedio
ESTADOS_RECIBO = ["Conforme", "Faltó", "Sobró", "Dañado"]

SIT_PEDIR = ["Agotado", "Urgente", "Por pedir"]
MOTIVOS_CONTEO = ["Primer inventario", "Merma o rotura", "Vale que no se registró", "Ingreso que no se registró", "Error al digitar", "Pérdida o robo"]
AVISO_COSTO = 20  # % de diferencia con el precio de referencia desde el que un ingreso pasa por la PMO antes de entrar al RO

def cant(n): t = f"{num(n):,.2f}"; return t.rstrip("0").rstrip(".") if "." in t else t

def _cod(uni, proyecto, c): c = str(c or "").strip().upper(); return uni.get((str(proyecto).strip().upper(), c), c)

@una_vez()
def partidas_obra(t, proyecto):
    """{item: {Partida, Subfase, Fase, Unidad}}"""
    return {str(r["Item"]).strip(): {"Partida": _t(r["Partida"]), "Subfase": str(r["Subfase"]).strip(), "Fase": str(r["Fase"]), "Unidad": _t(r.get("Unidad"))} for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")}

def proveedores(t, proyecto):
    """Proveedores ya usados en la obra, cada uno una sola vez aunque se haya escrito distinto."""
    x = {}
    for h in ("CS_Movimientos", "CS_Compras"):
        d = del_proyecto(t.get(h), proyecto)
        for v in columna(d, "Proveedor") if not d.empty else []:
            if _dato(v): x.setdefault(norm(_dato(v)), _dato(v))
    return sorted(x.values(), key=norm)

def conformidad(recibido, guia): return "Conforme" if abs(recibido - guia) < 1e-9 else ("Faltó" if recibido < guia else "Sobró")

def aviso_costo(t, r):
    """Para quien valida un ingreso: su costo contra el precio de referencia de la obra."""
    k = _clave_mat(r.get("Proyecto"), r.get("Codigo")); k = (k[0], codigos_unicos(t).get(k, k[1])); ref, de = precios_ref(t).get(k, (0.0, "")); cu = num(r.get("Costo_Unitario"))
    if ref <= 0 or cu <= 0: return ""
    p = cu / ref * 100 - 100
    return f"{_t(r.get('Material'))} ingresa a S/ {cu:,.2f} y {'el precio de compra anterior' if 'vigente' in norm(de) else 'el precio meta'} es S/ {ref:,.2f} ({p:+.0f} %). Revisa la guía o el proveedor." if abs(p) > AVISO_COSTO else ""

def motivo_revision(t, r):
    """Por qué un movimiento de almacén tiene que pasar por la PMO: «conteo», «costo» o "" si cuenta al registrarse."""
    q = norm(r.get("Tipo_Movimiento"))
    return "conteo" if "ajuste" in q else ("costo" if "entrada" in q and aviso_costo(t, r) else "")

def impide_anular(t, proyecto, fila):
    """Qué quedaría descuadrado al quitar un movimiento de almacén, o "" si se puede."""
    mv = t.get("CS_Movimientos")
    if mv is None or fila not in mv.index: return "Ese movimiento ya no está en la hoja."
    r = mv.loc[fila]; sin = {**t, "CS_Movimientos": mv.assign(Estado_Validacion=estado_validacion(mv).where(mv.index != fila, "Anulado"))}
    c, q = _cod(codigos_unicos(t), proyecto, r.get("Codigo")), norm(r.get("Tipo_Movimiento"))
    queda, hoy_ = stock_disponible(sin, proyecto).get(c, 0.0), stock_disponible(t, proyecto).get(c, 0.0)
    if queda < -1e-9 and queda < hoy_: return f"Sin este movimiento el stock de {_t(r.get('Material'))} quedaría en {cant(queda)} {_t(r.get('Unidad'))}: ya salió material que entró con él. Anula primero esas salidas."
    if "salida" in q:
        k = (c, _dato(r.get("Subfase")), norm(_dato(r.get("Subcontratista"))))
        if entregado_neto(sin, proyecto).get(k, [0.0])[0] < -1e-9: return "Ya se devolvió material de este vale. Anula primero esa devolución."
    if ("salida" in q or "devol" in q) and _dato(r.get("Subcontratista")) and es_si(r.get("Descontar_SC")):
        sc = _dato(r.get("Subcontratista")); e = entregas_sc(sin, proyecto)
        debe = 0.0 if e.empty else e.loc[[norm(x) == norm(sc) for x in e["SC"]], "Monto_Descontar"].sum()
        ya = sum(v["Materiales"] for v in valorizaciones(t, proyecto) if norm(v.get("Subcontratista")) == norm(sc) and _vivo(v["_Estado"]))
        if ya > debe + 0.01: return f"Ese material ya se le descontó a {sc} en una valorización. Corrígelo con Oficina Técnica en la siguiente."
    return ""

def _movs(t, proyecto):
    """Movimientos que cuentan para lo que hay de verdad: lo aprobado y lo que espera validación. Lista de registros con su código único, su tipo y su fecha."""
    mv, uni = del_proyecto(t.get("CS_Movimientos"), proyecto), codigos_unicos(t)
    if mv.empty: return []
    e = estado_validacion(mv).str.lower()
    regs = mv[e.isin(APROBADOS + ["pendiente", "observado"])].to_dict(orient="index")
    clase = lambda x: next((k for k in ("entrada", "salida", "devol", "ajuste") if k in norm(x)), "")
    return [{**r, "_n": n, "_c": _cod(uni, proyecto, r.get("Codigo")), "_t": clase(r.get("Tipo_Movimiento")), "_f": a_fecha(r.get("Fecha")), "_q": num(r.get("Cantidad")), "_ok": e[n] in APROBADOS, "_sc": _dato(r.get("Subcontratista")), "_sub": _dato(r.get("Subfase"))} for n, r in regs.items()]

def ppto_materiales(t, proyecto):
    """Cantidades del presupuesto por fase y material. {(fase, código): [lo que pone SEMBRA, lo que pone el subcontratista]}"""
    ins, uni, out = del_proyecto(t.get("Insumos_Proyecto"), proyecto), codigos_unicos(t), {}
    if ins.empty: return out
    for f, c, q, s in zip(columna(ins, "Fase"), columna(ins, "Codigo"), cnum(ins, "Metrado"), columna(ins, "Suministra")):
        if not q and not str(f).strip(): continue  # agregado en obra: está en la lista, pero el presupuesto no lo prevé
        out.setdefault((str(f).strip(), _cod(uni, proyecto, c)), [0.0, 0.0])[1 if norm(s) == "subcontratista" else 0] += q
    return out

def catalogo_almacen(t, proyecto, extras=None, con_sc=False):
    """Materiales que se pueden mover: los del presupuesto que pone SEMBRA, los que ya se movieron o pidieron y los agregados a mano. El premezclado va en Control de concreto. {código: {Material, Unidad}}"""
    uni, out = codigos_unicos(t), {}
    for h in ("Insumos_Proyecto", "CS_Movimientos", "Inventario_Stock", "Pedidos_Material"):
        x = del_proyecto(t.get(h), proyecto)
        if x.empty: continue
        for c, m, u, s in zip(columna(x, "Codigo"), columna(x, "Material"), columna(x, "Unidad"), columna(x, "Suministra")):
            c = _cod(uni, proyecto, c)
            if c and c != "VARIOS" and not es_concreto(m) and (con_sc or norm(s) != "subcontratista"): out.setdefault(c, {"Material": _t(m), "Unidad": _t(u)})
    for c, v in (extras or {}).items(): out.setdefault(c, v)
    return dict(sorted(out.items()))

def stock_al(t, proyecto, fecha=None, pendientes=True):
    """Stock al cierre de una fecha."""
    b = con_pendientes(t) if pendientes else dict(t)
    mv = b.get("CS_Movimientos")
    if fecha and mv is not None and not mv.empty: b["CS_Movimientos"] = mv[[(a_fecha(f) or fecha) <= fecha for f in columna(mv, "Fecha")]]
    return tabla_stock(b, proyecto)

def existencias(t, proyecto, corte=None):
    """Lo que hay, lo que se usa por semana, para cuántos días alcanza y cuánto del presupuesto ya se usó. Cuenta lo pendiente de validar, que ya está físicamente en el almacén o en obra."""
    corte = corte or hoy(); s = stock_al(t, proyecto, corte)
    if s.empty: return pd.DataFrame()
    apr = stock_al(t, proyecto, corte, False); apr = {} if apr.empty else dict(zip(apr["Codigo"], apr["Stock"]))
    uso, primera, desde = {}, {}, corte - timedelta(days=7 * SEMANAS_USO)
    for m in _movs(t, proyecto):
        if m["_t"] not in ("salida", "devol") or not m["_f"] or m["_f"] > corte: continue
        if m["_t"] == "salida": primera[m["_c"]] = min(primera.get(m["_c"], corte), m["_f"])
        if m["_f"] > desde: uso[m["_c"]] = uso.get(m["_c"], 0.0) + (m["_q"] if m["_t"] == "salida" else -m["_q"])
    pp, us = {}, {}
    for (_, c), (q, _) in ppto_materiales(t, proyecto).items(): pp[c] = pp.get(c, 0.0) + q
    for (_, c), q in consumo_materiales(con_pendientes(t), proyecto).items(): us[c] = us.get(c, 0.0) + q
    filas = []
    for r in s.to_dict(orient="records"):
        c, q = r["Codigo"], r["Stock"]
        sem = max(uso.get(c, 0.0), 0.0) / min(SEMANAS_USO, max(1.0, ((corte - primera.get(c, corte)).days + 1) / 7))
        dias = int(q / sem * 7 + 1e-9) if sem > 0 and q > 0 else (0 if sem > 0 and q == 0 else None)
        sit = "Revisar" if q < 0 else ("Agotado" if q == 0 and sem > 0 else ("Sin stock" if q == 0 else ("Urgente" if dias is not None and dias <= DIAS_URGENTE else ("Por pedir" if (dias is not None and dias <= DIAS_PEDIR) or 0 < r["Stock_Minimo"] >= q else ("Sin uso reciente" if dias is None else "Alcanza")))))
        filas.append({"Codigo": c, "Material": r["Material"], "Unidad": r["Unidad"], "Stock": q, "Por_Validar": round(q - apr.get(c, 0.0), 4), "Uso_Semanal": round(sem, 2), "Dias": dias, "Situacion": sit, "Ppto": round(pp.get(c, 0.0), 2), "Usado": round(us.get(c, 0.0), 2), "Usado_Pct": round(us.get(c, 0.0) / pp[c] * 100, 1) if pp.get(c) else None, "Costo_Promedio": r["Costo_Promedio"], "Valorizado": r["Valorizado"]})
    orden = ["Revisar", "Agotado", "Urgente", "Por pedir", "Alcanza", "Sin uso reciente", "Sin stock"]
    return pd.DataFrame(sorted(filas, key=lambda x: (orden.index(x["Situacion"]), x["Dias"] if x["Dias"] is not None else 9999, x["Material"])))

def movimiento_semanal(t, proyecto, codigo, corte=None):
    """Ingresos y salidas de un material, acumulados por semana."""
    corte, x = corte or hoy(), {}
    for m in _movs(t, proyecto):
        if m["_c"] != codigo or not m["_f"] or m["_f"] > corte or m["_t"] not in ("entrada", "salida", "devol"): continue
        a = x.setdefault(domingo(m["_f"]), [0.0, 0.0])
        if m["_t"] == "entrada": a[0] += m["_q"]
        else: a[1] += m["_q"] if m["_t"] == "salida" else -m["_q"]
    if not x: return pd.DataFrame()
    filas, e, s, d = [], 0.0, 0.0, min(x)
    while d <= domingo(corte): e, s = e + x.get(d, [0, 0])[0], s + x.get(d, [0, 0])[1]; filas.append({"Semana_al": d, "Ingresos": round(e, 4), "Salidas": round(s, 4)}); d += timedelta(days=7)
    return pd.DataFrame(filas)

def vales(t, proyecto):
    """Vales de salida ya registrados. {número normalizado: {Vale, Fecha, Materiales}}"""
    out = {}
    for m in _movs(t, proyecto):
        v = _dato(m.get("Documento_Ref"))
        if m["_t"] == "salida" and v: x = out.setdefault(_num_vale(v), {"Vale": v, "Fecha": m["_f"], "Materiales": 0}); x["Materiales"] += 1
    return out

def _num_vale(v): n = re.sub(r"\D", "", str(v)); return int(n) if n else norm(v)  # V-0007, 0007 y 7 son el mismo vale

def vale_registrado(t, proyecto, vale): return vales(t, proyecto).get(_num_vale(vale)) if _dato(vale) else None

def vales_faltantes(t, proyecto):
    """Números de vale que se saltaron: están en el talonario de papel y no se pasaron a la app. Un salto de más de 20 es otro talonario."""
    n = sorted(k for k in vales(t, proyecto) if isinstance(k, int))
    return [x for a, b in zip(n, n[1:]) if b - a <= 20 for x in range(a + 1, b)]

def _lineas(filas, campos): return [(n, f) for n, f in enumerate(filas, 1) if any(f.get(c) is not None and f.get(c) == f.get(c) and str(f.get(c)).strip() != "" for c in campos)]

# Lo comprado en dólares guarda su precio original y el tipo de cambio de su factura. El stock y el RO siempre van en soles.
SOLES, DOLARES, COLS_MONEDA = "S/", "US$", ["Moneda", "Costo_ME", "Tipo_Cambio"]

def tc_valido(v): return 2.5 <= num(v) <= 6  # fuera de ese rango es un error de tipeo, como 34.75 o 0.347

def en_dolares(r): return str(r.get("Moneda") or "").strip() == DOLARES and num(r.get("Costo_ME")) > 0

def compras_dolares(t, proyecto, en_soles=False):
    """Lo comprado en dólares, una fila por factura: Fecha, Documento, Proveedor, Materiales, Dolares, Tipo_Cambio, Soles y sus registros. Con en_soles, las facturas que están solo en soles."""
    out = {}
    for m in _movs(t, proyecto):
        if m["_t"] != "entrada" or en_dolares(m) == en_soles or (en_soles and num(m.get("Costo_Unitario")) <= 0): continue
        x = out.setdefault((_clave_doc(m.get("Documento_Ref")), norm(_dato(m.get("Proveedor")))), {"Fecha": m["_f"], "Documento": _dato(m.get("Documento_Ref")), "Proveedor": _dato(m.get("Proveedor")), "Materiales": 0, "Dolares": 0.0, "Soles": 0.0, "Regs": []})
        x["Materiales"] += 1; x["Dolares"] += m["_q"] * num(m.get("Costo_ME")); x["Soles"] += m["_q"] * num(m.get("Costo_Unitario")); x["Regs"].append(m)
    for x in out.values(): x["Tipo_Cambio"] = round(x["Soles"] / x["Dolares"], 4) if x["Dolares"] else 0.0
    return sorted(out.values(), key=lambda x: (x["Fecha"] or date.min, x["Documento"]))

def pasar_a_dolares(facturas, tc, usuario=""):
    """Facturas que se compraron en dólares y se registraron solo en soles: se les agrega su precio en dólares con el tipo de cambio que se usó. Lo que costaron en soles no cambia. Devuelve (cambios para la hoja, error)."""
    if not tc_valido(tc): return [], "Escribe el tipo de cambio que se usó, por ejemplo 3.475." if not num(tc) else f"El tipo de cambio {num(tc):g} no parece correcto. Escríbelo como 3.475."
    out = []
    for x in facturas:
        for r in x["Regs"]:
            me = round(num(r["Costo_Unitario"]) / num(tc), 4)
            out.append((r, {"Moneda": DOLARES, "Costo_ME": me, "Tipo_Cambio": num(tc), "Historial": sumar_historial(r, "Se agregó su precio en dólares", usuario, f"US$ {me:g} a {num(tc):g}")}))
    return out, ""

def cambiar_tc(compras, nuevos, usuario=""):
    """Los registros que cambian al corregir el tipo de cambio de una factura. nuevos = {posición en compras: tipo de cambio}. Devuelve (cambios para la hoja, errores)."""
    cambios, err = [], []
    for i, tc in nuevos.items():
        x = compras[i]
        if not tc_valido(tc): err.append(f"{x['Documento']}: el tipo de cambio {num(tc):g} no parece correcto. Escríbelo como 3.475."); continue
        for r in x["Regs"]:
            cu = round(num(r["Costo_ME"]) * num(tc), 4); antes = num(r.get("Tipo_Cambio"))
            if abs(cu - num(r.get("Costo_Unitario"))) < 5e-5 and abs(antes - num(tc)) < 5e-5: continue
            cambios.append((r, {"Tipo_Cambio": num(tc), "Costo_Unitario": cu, "Costo_Total": round(r["_q"] * cu, 2), "Historial": sumar_historial(r, "Tipo de cambio corregido", usuario, f"de {antes:g} a {num(tc):g}")}))
    return ([] if err else cambios), err

def armar_ingreso(proyecto, cab, filas, cat, igv=0.0):
    """cab: Fecha, Documento, Proveedor, Compra, Responsable, y Moneda y Tipo_Cambio si la factura está en dólares. filas: Codigo, Cant_Guia, Recibido, Costo, Conformidad, Observacion. El costo es obligatorio: con él sale el consumo al RO. Devuelve (registros, errores)."""
    regs, err, usd, tc = [], [], cab.get("Moneda") == DOLARES, num(cab.get("Tipo_Cambio"))
    if usd and not tc_valido(tc): err.append("Escribe el tipo de cambio de la factura, por ejemplo 3.475." if not tc else f"El tipo de cambio {tc:g} no parece correcto. Escríbelo como 3.475.")
    if not _dato(cab.get("Documento")): err.append("Escribe el número de la guía o factura.")
    if not _dato(cab.get("Proveedor")): err.append("Escribe el proveedor.")
    lin = _lineas(filas, ("Codigo", "Cant_Guia", "Recibido", "Costo"))
    if not lin: err.append("Elige al menos un material.")
    for n, f in lin:
        c = f.get("Codigo")
        if c not in cat: err.append(f"Fila {n}: elige el material."); continue
        m, vacio = cat[c]["Material"], lambda k: f.get(k) is None or f.get(k) != f.get(k)
        if vacio("Recibido"): err.append(f"{m}: escribe lo recibido."); continue
        q = num(f["Recibido"]); g, con, obs = q if vacio("Cant_Guia") else num(f["Cant_Guia"]), _dato(f.get("Conformidad")), _dato(f.get("Observacion"))
        costo = round(num(f.get("Costo")) / (1 + igv / 100), 4)
        me, tc_f = (costo, tc) if usd else (round(num(f.get("Costo_ME")), 4), num(f.get("Tipo_Cambio")))  # el log trae los dólares fila por fila
        moneda = {"Moneda": DOLARES, "Costo_ME": me, "Tipo_Cambio": tc_f} if me > 0 and tc_f > 0 else {"Moneda": SOLES, "Costo_ME": "", "Tipo_Cambio": ""}
        if usd and tc > 0: costo = round(me * tc, 4)
        natural = conformidad(q, g)
        if q <= 0 and g <= 0: err.append(f"{m}: escribe lo recibido."); continue
        if costo <= 0: err.append(f"{m}: falta el costo unitario. Es obligatorio, porque con él se calcula el RO."); continue
        if con and con != natural and not (con == "Dañado" and q < g): err.append(f"{m}: dice «{con}», pero la guía trae {g:g} y se recibió {q:g}. " + ("En lo recibido pon solo lo que quedó bueno." if con == "Dañado" else "Corrige el estado o la cantidad.")); continue
        if con == "Dañado" and not obs: err.append(f"{m}: explica en Observación qué llegó dañado."); continue
        regs.append({"Fecha": f"{cab['Fecha']} {ahora():%H:%M}", "Proyecto": proyecto, "Fase": "", "Codigo": c, "Material": m, "Tipo_Movimiento": "Entrada", "Cantidad": q, "Unidad": cat[c]["Unidad"], "Costo_Unitario": costo, "Costo_Total": round(q * costo, 2), "Proyecto_Destino": proyecto, "Documento_Ref": _dato(cab["Documento"]), "Responsable": _dato(cab.get("Responsable")), "Observacion": obs, "Proveedor": _dato(cab["Proveedor"]), "Codigo_Req": _dato(cab.get("Compra")), "Cant_Guia": g, "Conformidad": con or natural, **moneda})
    return ([] if err else regs), err

def ingreso_repetido(t, proyecto, documento, proveedor):
    """El mismo documento del mismo proveedor ya registrado: su fecha, o None."""
    return next((m["_f"] for m in _movs(t, proyecto) if m["_t"] == "entrada" and norm(_dato(documento)) and norm(_dato(m.get("Documento_Ref"))) == norm(_dato(documento)) and norm(_dato(m.get("Proveedor"))) == norm(_dato(proveedor))), None)

def _ubicar(f, subs, partidas):
    """Subfase, fase y partida de una fila: si se eligió la partida, manda su subfase."""
    i = _dato(f.get("Item")); s = partidas[i]["Subfase"] if i in partidas else _dato(f.get("Subfase"))
    return i if i in partidas else "", s, (subs.get(s, {}).get("Fase") or (partidas[i]["Fase"] if i in partidas else "")) or (s if s else "")

def armar_salida(t, proyecto, cab, filas, cat, partidas):
    """cab: Fecha, Vale, A_SC (sí o no), SC, Retira, Descontar, Pedido. filas: Codigo, Cantidad, Subfase, Item. Devuelve (registros, errores, avisos)."""
    regs, err, avi, subs, hay, junta, a_sc = [], [], [], subfases(t, proyecto), stock_disponible(t, proyecto), {}, bool(cab.get("A_SC"))
    if not _dato(cab.get("Vale")): err.append("Escribe el número del vale de papel.")
    if a_sc and not _dato(cab.get("SC")): err.append("Elige el subcontratista que recibe el material.")
    if not a_sc and not _dato(cab.get("Retira")): err.append("Escribe quién retira el material.")
    lin = _lineas(filas, ("Codigo", "Cantidad", "Subfase", "Item"))
    if not lin: err.append("Elige al menos un material.")
    for n, f in lin:
        c, q = f.get("Codigo"), num(f.get("Cantidad"))
        if c not in cat: err.append(f"Fila {n}: elige el material."); continue
        i, s, fase = _ubicar(f, subs, partidas)
        if q <= 0: err.append(f"{cat[c]['Material']}: escribe la cantidad.")
        if subs and not s: err.append(f"{cat[c]['Material']}: elige la subfase o la partida que lo usa.")
        junta[(c, s, i, fase)] = junta.get((c, s, i, fase), 0.0) + q
    pide = {}
    for (c, *_), q in junta.items(): pide[c] = pide.get(c, 0.0) + q
    for c, q in pide.items():
        if q > hay.get(c, 0.0) + 1e-9: err.append(f"{cat[c]['Material']}: el vale dice {cant(q)} y en la app hay {cant(hay.get(c, 0.0))} {cat[c]['Unidad']}. Registra primero el ingreso que falta.")
    if err: return [], err, []
    pp, us, por_fase = ppto_materiales(t, proyecto), consumo_materiales(con_pendientes(t), proyecto), {}
    for (c, s, i, fase), q in junta.items():
        por_fase[(fase, c)] = por_fase.get((fase, c), 0.0) + q
        regs.append({"Fecha": f"{cab['Fecha']} {ahora():%H:%M}", "Proyecto": proyecto, "Fase": fase, "Subfase": s, "Codigo": c, "Material": cat[c]["Material"], "Tipo_Movimiento": "Salida", "Cantidad": q, "Unidad": cat[c]["Unidad"], "Costo_Unitario": "", "Costo_Total": "", "Proyecto_Destino": proyecto, "Documento_Ref": _dato(cab["Vale"]),
                     "Responsable": _dato(cab.get("Retira")), "Codigo_Partida": i, "Partida": partidas[i]["Partida"] if i else "", "Codigo_Req": _dato(cab.get("Pedido")), "Subcontratista": _dato(cab["SC"]) if a_sc else "", "Descontar_SC": ("Sí" if cab.get("Descontar") else "No") if a_sc else ""})
    for (fase, c), q in por_fase.items():
        p, total = pp.get((fase, c), [0.0, 0.0]), us.get((fase, c), 0.0) + q
        if p[0] > 0 and total > p[0] * 1.001: avi.append(f"{cat[c]['Material']}: con este vale van {total:,.2f} de {p[0]:,.2f} {cat[c]['Unidad']} que el presupuesto prevé para esa fase.")
        elif a_sc and p[0] <= 0 < p[1] and not cab.get("Descontar"): avi.append(f"{cat[c]['Material']}: según el presupuesto lo pone el subcontratista, y este vale no se lo descuenta.")
    return regs, [], avi

def entregado_neto(t, proyecto):
    """Lo que salió menos lo que volvió. {(código, subfase, SC normalizado): [cantidad, de ella por descontar]}"""
    out = {}
    for m in _movs(t, proyecto):
        if m["_t"] not in ("salida", "devol"): continue
        a, q = out.setdefault((m["_c"], m["_sub"], norm(m["_sc"])), [0.0, 0.0]), m["_q"] if m["_t"] == "salida" else -m["_q"]
        a[0] += q; a[1] += q if es_si(m.get("Descontar_SC")) else 0.0
    return out

def armar_devolucion(t, proyecto, cab, filas, cat):
    """cab: Fecha, Vale, SC, Quien. filas: Codigo, Cantidad, Subfase, Motivo. Devuelve (registros, errores)."""
    regs, err, neto, subs, sc = [], [], entregado_neto(t, proyecto), subfases(t, proyecto), _dato(cab.get("SC"))
    if cab.get("A_SC") and not sc: err.append("Elige el subcontratista que devuelve.")
    lin = _lineas(filas, ("Codigo", "Cantidad", "Subfase"))
    if not lin: err.append("Elige al menos un material.")
    for n, f in lin:
        c, q, s = f.get("Codigo"), num(f.get("Cantidad")), _dato(f.get("Subfase"))
        if c not in cat: err.append(f"Fila {n}: elige el material."); continue
        if q <= 0 or (subs and not s): err.append(f"{cat[c]['Material']}: escribe la cantidad y elige la subfase que lo devuelve."); continue
        k = (c, s, norm(sc)); dio = neto.get(k, [0.0, 0.0])
        if q > dio[0] + 1e-9: err.append(f"{cat[c]['Material']}: devuelven {cant(q)} y {'a ese subcontratista' if sc else 'a personal de casa'}, para esa subfase, solo se le entregó {cant(max(dio[0], 0))}."); continue
        libre = dio[0] - dio[1]  # primero vuelve lo que no se descontaba
        partes = [(min(q, libre), "No")] + [(q - libre, "Sí")] if q > libre + 1e-9 else [(q, "No")]
        neto[k] = [dio[0] - q, dio[1] - sum(x for x, d in partes if d == "Sí")]
        for x, d in partes:
            if x > 1e-9: regs.append({"Fecha": f"{cab['Fecha']} {ahora():%H:%M}", "Proyecto": proyecto, "Fase": subs.get(s, {}).get("Fase", "") or s, "Subfase": s, "Codigo": c, "Material": cat[c]["Material"], "Tipo_Movimiento": "Devolución", "Cantidad": round(x, 4), "Unidad": cat[c]["Unidad"], "Costo_Unitario": "", "Costo_Total": "", "Proyecto_Destino": proyecto, "Documento_Ref": _dato(cab.get("Vale")), "Responsable": _dato(cab.get("Quien")), "Observacion": _dato(f.get("Motivo")), "Subcontratista": sc, "Descontar_SC": d if sc else ""})
    return ([] if err else regs), err

def armar_conteo(t, proyecto, fecha, filas, cat, responsable=""):
    """Conteo físico al cierre de una fecha. filas: Codigo, Contado, Motivo. Solo se registra lo que no coincide. Devuelve (registros, errores, cuántos coinciden)."""
    s = stock_al(t, proyecto, fecha); app = {} if s.empty else dict(zip(s["Codigo"], s["Stock"]))
    regs, err, igual = [], [], 0
    for f in filas:
        c, v = f.get("Codigo"), f.get("Contado")
        if c not in cat or v is None or v != v: continue
        dif = round(num(v) - app.get(c, 0.0), 4)
        if abs(dif) < 1e-6: igual += 1; continue
        if not _dato(f.get("Motivo")): err.append(f"{cat[c]['Material']}: hay {cant(v)} y la app dice {cant(app.get(c, 0.0))}. Elige el motivo."); continue
        regs.append({"Fecha": f"{fecha} 23:59", "Proyecto": proyecto, "Fase": "", "Codigo": c, "Material": cat[c]["Material"], "Tipo_Movimiento": "Ajuste", "Cantidad": num(v), "Unidad": cat[c]["Unidad"], "Costo_Unitario": "", "Costo_Total": "", "Proyecto_Destino": proyecto, "Documento_Ref": f"Conteo {fecha:%d/%m/%Y}", "Responsable": responsable, "Observacion": f"{_dato(f['Motivo'])} (la app decía {cant(app.get(c, 0.0))}, {'sobran' if dif > 0 else 'faltan'} {cant(abs(dif))})"})
    if not regs and not err and not igual: err.append("Escribe lo contado de al menos un material.")
    return ([] if err else regs), err, igual

@una_vez()
def entregas_sc(t, proyecto, corte=None):
    """Material entregado a cada SC hasta una fecha, neto de lo que devolvió, y cuánto de eso se le descuenta. El monto sale a costo promedio y solo suma lo aprobado."""
    corte, val, cat, pp, x = corte or hoy(), valorizar_kardex(t, proyecto), catalogo_almacen(t, proyecto, con_sc=True), {}, {}
    for (_, c), p in ppto_materiales(t, proyecto).items(): a = pp.setdefault(c, [0.0, 0.0]); a[0] += p[0]; a[1] += p[1]
    nom = {norm(n): n for n in subcontratistas(t, proyecto)}
    for m in _movs(t, proyecto):
        if not m["_sc"] or m["_t"] not in ("salida", "devol") or not m["_f"] or m["_f"] > corte: continue
        a, q, d = x.setdefault((nom.get(norm(m["_sc"]), m["_sc"]), m["_c"]), [0.0] * 4), m["_q"] if m["_t"] == "salida" else -m["_q"], es_si(m.get("Descontar_SC"))
        if not m["_ok"]: a[3] += q; continue
        a[0] += q
        if d: a[1] += q; a[2] += val.get(m["_n"], (0.0, ""))[0]
    return pd.DataFrame([{"SC": s, "Codigo": c, "Material": cat.get(c, {}).get("Material", c), "Unidad": cat.get(c, {}).get("Unidad", ""), "Entregado": round(a[0], 4), "A_Descontar": round(a[1], 4), "Monto_Descontar": round(a[2], 2), "Por_Validar": round(a[3], 4), "Lo_Pone": "Subcontratista" if pp.get(c, [0, 0])[0] <= 0 < pp.get(c, [0, 0])[1] else ("SEMBRA" if pp.get(c, [0, 0])[0] > 0 else "Fuera del presupuesto")} for (s, c), a in sorted(x.items(), key=lambda q: (norm(q[0][0]), q[0][1]))])

def uso_contra_ppto(t, proyecto, por_fase=False):
    """Cantidad usada, con lo que espera validación, contra la del presupuesto, por material o por fase y material. Incluye el premezclado de los vaciados."""
    pp, us, cat, meta, uni, x = ppto_materiales(t, proyecto), consumo_materiales(con_pendientes(t), proyecto), {}, {}, codigos_unicos(t), {}
    for h in ("Insumos_Proyecto", "CS_Movimientos", "Concreto_Vaciados"):
        d = del_proyecto(t.get(h), proyecto)
        if d.empty: continue
        for f, c, m, u, v in zip(columna(d, "Fase"), columna(d, "Codigo"), columna(d, "Material"), columna(d, "Unidad"), cnum(d, "Meta_Total")):
            c = _cod(uni, proyecto, c); cat.setdefault(c, (_t(m), _t(u)))
            if h == "Insumos_Proyecto": k = (str(f).strip() if por_fase else "", c); meta[k] = meta.get(k, 0.0) + v
    for (f, c), (q, qs) in pp.items(): a = x.setdefault((f if por_fase else "", c), [0.0, 0.0, 0.0]); a[0] += q; a[1] += qs
    for (f, c), q in us.items(): x.setdefault((f if por_fase else "", c), [0.0, 0.0, 0.0])[2] += q
    filas = [{**({"Fase": f} if por_fase else {}), "Codigo": c, "Material": cat.get(c, (c, ""))[0], "Unidad": cat.get(c, ("", ""))[1] or ("m3" if es_concreto(cat.get(c, ("",))[0]) else ""), "Ppto": round(p, 2), "Usado": round(u, 2), "Saldo": round(p - u, 2), "Usado_Pct": round(u / p * 100, 1) if p > 0 else None, "Ppto_SC": round(ps, 2), "Meta": round(meta.get((f, c), 0.0), 2)} for (f, c), (p, ps, u) in x.items()]
    return pd.DataFrame(sorted(filas, key=lambda r: (r.get("Fase", ""), -(r["Usado_Pct"] or 0.0), -r["Usado"], -r["Meta"], r["Material"])))

def siguiente_pedido(t, proyecto):
    x = del_proyecto(t.get("Pedidos_Material"), proyecto)
    n = [] if x.empty else [int(m[1]) for m in (re.match(r"^P-(\d+)$", str(v).strip()) for v in columna(x, "Pedido")) if m]
    return f"P-{max(n, default=0) + 1:03d}"

def pedidos(t, proyecto):
    """Los pedidos de campo, línea por línea, con lo que ya se entregó, lo que cubre el almacén y lo que falta comprar. El stock se reparte por fecha de necesidad."""
    x = del_proyecto(t.get("Pedidos_Material"), proyecto)
    if x.empty: return pd.DataFrame()
    uni, dado, hay, filas = codigos_unicos(t), {}, dict(stock_disponible(t, proyecto)), []
    for m in _movs(t, proyecto):
        if m["_t"] == "salida" and _dato(m.get("Codigo_Req")): k = (norm(_dato(m["Codigo_Req"])), m["_c"]); dado[k] = dado.get(k, 0.0) + m["_q"]
    cs = del_proyecto(t.get("CS_Compras"), proyecto)
    compra = set() if cs.empty else {norm(c) for c, e in zip(columna(cs, "Codigo_Req"), estado_validacion(cs).str.lower()) if e not in ("rechazado", "anulado")}
    for (n, r), e in zip(x.to_dict(orient="index").items(), estado_validacion(x).str.lower()):
        c, q, p = _cod(uni, proyecto, r.get("Codigo")), num(r.get("Cantidad")), _dato(r.get("Pedido")); ok = e in APROBADOS
        k = (norm(p), c); d = min(q, dado.get(k, 0.0)) if ok else 0.0
        if ok: dado[k] = dado.get(k, 0.0) - d
        est = ("Atendido" if q - d <= 1e-9 else ("Atendido en parte" if d > 0 else "Por atender")) if ok else {"pendiente": "Por validar", "observado": "Observado"}.get(e, "Rechazado")
        filas.append({"_Fila": n, "Pedido": p, "Linea": _dato(r.get("Linea")), "Codigo": c, "Material": _t(r.get("Material")), "Unidad": _t(r.get("Unidad")), "Cantidad": q, "Entregado": round(d, 4), "Pendiente": round(q - d, 4) if ok else 0.0, "Subfase": _dato(r.get("Subfase")), "Fase": _dato(r.get("Fase")), "Item": _dato(r.get("Codigo_Partida")), "Fecha": a_fecha(r.get("Fecha")), "Para_Cuando": a_fecha(r.get("Para_Cuando")), "Estado": est, "En_Almacen": 0.0, "Falta_Comprar": 0.0, "En_Compra": "", "Pidio": _dato(r.get("Registrado_Por")), "Comentario": _dato(r.get("Comentario")), "Observacion": _dato(r.get("Comentario_Validacion"))})
    for f in sorted((f for f in filas if f["Pendiente"] > 0), key=lambda f: (f["Para_Cuando"] or date.max, f["_Fila"])):
        u = min(f["Pendiente"], max(hay.get(f["Codigo"], 0.0), 0.0)); hay[f["Codigo"]] = hay.get(f["Codigo"], 0.0) - u
        f["En_Almacen"], f["Falta_Comprar"] = round(u, 4), round(f["Pendiente"] - u, 4)
        if f["Falta_Comprar"] > 0 and norm(f"{f['Pedido']}-{f['Linea']}") in compra: f["En_Compra"] = "Sí"
    return pd.DataFrame(filas)

def uso_con_pedidos(t, proyecto, sin=()):
    """Por fase y material: lo ya usado más lo pedido que falta entregar, sin contar las filas de pedido indicadas."""
    out, p, x = dict(consumo_materiales(con_pendientes(t), proyecto)), pedidos(t, proyecto), del_proyecto(t.get("Pedidos_Material"), proyecto)
    for r in p.to_dict(orient="records") if not p.empty else []:
        q = r["Pendiente"] if r["Estado"] in ("Por atender", "Atendido en parte") else (r["Cantidad"] if r["Estado"] in ("Por validar", "Observado") else 0.0)
        if q and r["_Fila"] not in sin: k = (r["Fase"], r["Codigo"]); out[k] = out.get(k, 0.0) + q
    return out

def aviso_pedido(material, unidad, total, p):
    """Compara lo usado más lo pedido con lo que el presupuesto prevé en esa fase; texto vacío si está dentro."""
    if p[0] > 0: return f"{material}: con este pedido se llega a {total:,.2f} de {p[0]:,.2f} {unidad} que el presupuesto prevé para esa fase." if total > p[0] * 1.001 else ""
    return f"{material}: según el presupuesto, en esa fase lo pone el subcontratista." if p[1] > 0 else f"{material}: el presupuesto no lo prevé en esa fase."

def armar_pedido(t, proyecto, cab, filas, cat, partidas):
    """cab: Fecha, Para_Cuando, Comentario. filas: Codigo, Cantidad, Subfase, Item. Devuelve (registros, errores, avisos)."""
    regs, err, avi, subs, num_p = [], [], [], subfases(t, proyecto), siguiente_pedido(t, proyecto)
    if not cab.get("Para_Cuando"): err.append("Elige para cuándo se necesita.")
    elif cab["Para_Cuando"] < cab["Fecha"]: err.append("La fecha en que se necesita no puede ser anterior al pedido.")
    lin = _lineas(filas, ("Codigo", "Cantidad", "Subfase", "Item"))
    if not lin: err.append("Elige al menos un material.")
    pp, us = (ppto_materiales(t, proyecto), uso_con_pedidos(t, proyecto)) if lin else ({}, {})
    for n, f in lin:
        c, q = f.get("Codigo"), num(f.get("Cantidad"))
        if c not in cat: err.append(f"Fila {n}: elige el material."); continue
        i, s, fase = _ubicar(f, subs, partidas)
        if q <= 0: err.append(f"{cat[c]['Material']}: escribe la cantidad."); continue
        if subs and not s: err.append(f"{cat[c]['Material']}: elige la subfase o la partida que lo usa."); continue
        us[(fase, c)] = us.get((fase, c), 0.0) + q; a = aviso_pedido(cat[c]["Material"], cat[c]["Unidad"], us[(fase, c)], pp.get((fase, c), [0.0, 0.0]))
        if a and a not in avi: avi.append(a)
        regs.append({"Fecha": str(cab["Fecha"]), "Proyecto": proyecto, "Pedido": num_p, "Linea": len(regs) + 1, "Fase": fase, "Subfase": s, "Codigo_Partida": i, "Partida": partidas[i]["Partida"] if i else "", "Codigo": c, "Material": cat[c]["Material"], "Unidad": cat[c]["Unidad"], "Cantidad": q, "Para_Cuando": str(cab["Para_Cuando"] or ""), "Comentario": _dato(cab.get("Comentario"))})
    return ([] if err else regs), err, avi


# ---------------------------------------------------------------- almacén: materiales que no estaban en la lista y log de Excel
AGREGADO_OBRA = "Agregado en obra"  # la categoría con la que quedan en Insumos_Proyecto

def _es_premezclado(m):
    k = _rotulo(m)
    return es_concreto(m) or bool(re.search(r"(^|_)concreto(?=_|$).*_f_?c(_|\d)", k) or re.match(r"f_?c_?\d{3}", k))

def conservar_agregados(t, proyecto, filas):
    """La lista de insumos que se va a cargar más los materiales que la obra agregó: volver a subir el formato no los borra."""
    x, ya = del_proyecto(t.get("Insumos_Proyecto"), proyecto), {str(f.get("Codigo") or "").strip().upper() for f in filas}
    return list(filas) + ([] if x.empty else [r for r in x[columna(x, "Categoria").map(norm) == norm(AGREGADO_OBRA)].to_dict(orient="records") if str(r.get("Codigo") or "").strip().upper() not in ya])

def material_parecido(nombre, cat):
    """El código de un material que se escribe casi igual y tiene las mismas medidas, o vacío."""
    from difflib import SequenceMatcher
    n = _rotulo(nombre); med, mejor = sorted(re.findall(r"\d+", n)), ("", 0.86)
    for c, v in cat.items():
        m = _rotulo(v["Material"])
        if m == n or abs(len(m) - len(n)) > 8 or sorted(re.findall(r"\d+", m)) != med: continue
        s = SequenceMatcher(None, n, m)
        if s.quick_ratio() > mejor[1] and (q := s.ratio()) > mejor[1]: mejor = (c, q)
    return mejor[0]

def alta_materiales(t, proyecto, nuevos, usuario=""):
    """Pone en la lista de la obra los materiales que no estaban. nuevos = [{Material, Unidad, Codigo (opcional)}]. Si ya hay uno con ese nombre, vale el suyo.
    Devuelve (códigos en el mismo orden, filas para Insumos_Proyecto, errores, avisos)."""
    cat, ocupados, nombre = catalogo_almacen(t, proyecto, con_sc=True), set(), {}
    for h in ("Insumos_Proyecto", "CS_Movimientos", "Inventario_Stock", "Pedidos_Material"):
        x = del_proyecto(t.get(h), proyecto)
        if not x.empty: ocupados |= {str(c).strip().upper() for c in columna(x, "Codigo")}
    for c, v in cat.items(): nombre.setdefault(_rotulo(v["Material"]), c)
    sig = max([int(c[3:]) for c in ocupados if re.fullmatch(r"MX-\d+", c)], default=0)
    cods, altas, err, avi = [], [], [], []
    for x in nuevos:
        m, u, c = _dato(x.get("Material")), _dato(x.get("Unidad")), _dato(x.get("Codigo")).upper(); k = _rotulo(m); cods.append("")
        if not k: err.append("Escribe la descripción del material nuevo.")
        elif _es_premezclado(m): err.append(f"{m}: el concreto premezclado se registra en Control de concreto.")
        elif k in nombre:
            ya = cat[nombre[k]]
            if u and ya["Unidad"] and not _igual_und(u, ya["Unidad"]): err.append(f"{m}: ya está en la lista y se mide en {ya['Unidad']}. Elígelo de la lista o, si es otra presentación, dilo en el nombre.")
            else: cods[-1] = nombre[k]
        elif not u: err.append(f"{m}: elige la unidad.")
        elif c and c in ocupados: err.append(f"{m}: el código {c} ya es de {cat[c]['Material'] if c in cat else 'otro material'}.")
        else:
            if not c: sig += 1; c = f"MX-{sig:03d}"
            if (p := material_parecido(m, cat)): avi.append(f"«{m}» se parece a «{cat[p]['Material']}» ({p}). Si es el mismo, elígelo de la lista.")
            ocupados.add(c); cat[c] = {"Material": m, "Unidad": u}; nombre[k] = c; cods[-1] = c
            altas.append({"Proyecto": proyecto, "Fase": "", "Codigo": c, "Material": m, "Categoria": AGREGADO_OBRA, "Unidad": u, "Metrado": 0, "Ppto_Unitario_Base": 0, "Ppto_Base": 0, "Meta_Unidad": 0, "Meta_Total": 0, "Stock_Minimo": 0, "Registrado_Por": usuario, "Fecha_Carga": f"{ahora():%Y-%m-%d %H:%M:%S}", "Suministra": "SEMBRA", "Compra_Plan": ""})
    return cods, altas, err, avi

def con_materiales_nuevos(t, proyecto, filas, cat, usuario=""):
    """Las filas de un ingreso con el código de los materiales que se escribieron en «Material nuevo». Devuelve (filas, catálogo, altas, errores, avisos)."""
    filas = [dict(f) for f in filas]; pos = [i for i, f in enumerate(filas) if _dato(f.get("Nuevo"))]
    err = [f"Fila {i + 1}: elige el material de la lista o escribe uno nuevo, no los dos." for i in pos if _dato(filas[i].get("Codigo"))]
    pos = [i for i in pos if not _dato(filas[i].get("Codigo"))]
    if not pos: return filas, cat, [], err, []
    cods, altas, e, avi = alta_materiales(t, proyecto, [{"Material": filas[i]["Nuevo"], "Unidad": filas[i].get("Und_Nuevo")} for i in pos], usuario)
    todos = catalogo_almacen(t, proyecto, con_sc=True); todos.update({a["Codigo"]: {"Material": a["Material"], "Unidad": a["Unidad"]} for a in altas})
    for i, c in zip(pos, cods): filas[i]["Codigo"] = c or None
    return filas, {**cat, **{c: todos[c] for c in cods if c}}, altas, err + e, avi

# El log: cualquier Excel con una fila de títulos y una fila por material recibido. Cada columna se reconoce por su título.
_COL_LOG = [("App_Cant", r"cantidad_en_la_app"), ("App_Und", r"unidad_en_la_app"), ("App", r"(material|codigo)_en_la_app"), ("Fecha", r"fecha"), ("Documento", r"(factura|comprobante|documento|boleta)"), ("Guia", r"guia"), ("OC", r"(o_c|oc|orden)(_|$)"), ("Proveedor", r"proveedor"), ("Queda", r"queda"), ("Subfase", r"subfase"),
            ("Material", r"(descripcion|material|insumo)"), ("Cantidad", r"cant(idad)?(_|$)"), ("Unidad", r"(unidad|und)(_|$)"), ("Total_ME", r"(total|sub_?total|parcial|importe)\w*_(me|us|usd|dolar(es)?)(_|$)"), ("Total", r"(total(_sin_igv|$)|sub_?total|parcial|importe)"), ("Precio_ME", r"(precio|p_u|costo_unit)\w*_(me|us|usd|dolar(es)?)(_|$)"), ("Precio_Soles", r"precio.*(_mn|_s$|soles)"), ("Precio", r"(precio|p_u|costo_unit)"),
            ("TC", r"(t_?c|tipo_(de_)?cambio|cambio)$"), ("Moneda", r"moneda$"), ("Control", r"(p_control|partida)")]
_UND_LOG = {x: k for k, v in {"cja": "caja cajas cj", "rll": "rollo rollos rol", "pqt": "paquete paquetes paq pqte", "gln": "gl gal galon galones", "lt": "litro litros lts l", "jgo": "juego juegos kit", "par": "pares pr", "bol": "bolsa bolsas bls", "und": "un u unid unidad unidades pza pzas pieza piezas varilla varillas", "kg": "kgs kilo kilos", "m": "ml mt mts metro metros", "m2": "mt2", "m3": "mt3"}.items() for x in v.split()}

def unidad_log(u): k = _rotulo(u); return _UND_LOG.get(k, k)  # en un log de almacén, GL es galón y no global

def _igual_und(a, b): return unidad_log(a) == unidad_log(b) or misma_unidad(a, b)

def _precio_log(v, q):
    """Lo que cuesta una fila del log en soles y, si se compró en dólares, su precio original y su tipo de cambio. Devuelve (soles de toda la fila, precio en dólares, tipo de cambio)."""
    tot, me, tme, mn, pu, tc = (_celda_num(v.get(k)) or 0.0 for k in ("Total", "Precio_ME", "Total_ME", "Precio_Soles", "Precio", "TC"))
    es_usd = bool(re.search(r"us|dolar|(^|_)me(_|$)", _rotulo(v.get("Moneda")))) or "$" in str(v.get("Moneda") or "").replace("S/", "")
    if es_usd and not me: me = pu
    if not me and tme and q: me = tme / q
    if me and pu and not mn and not es_usd and tc_valido(pu / me): mn = pu  # una columna en dólares y otra, sin más título, en soles
    if not me: return tot or q * (mn or pu), 0.0, 0.0
    if tot and q and abs(tot / (q * me) - 1) <= 0.005: tot = 0.0  # ese total también está en dólares
    if not tc: tc = next((round(x, 4) for x in (mn / me, tot / (q * me) if q else 0.0) if tc_valido(x)), 0.0)
    return tot or q * (mn or me * tc), me, tc

def _fecha_log(v):
    f = v if not isinstance(v, str) else re.sub(r"\s*[./]\s*", "/", v.strip())
    f = a_fecha(f); return f if f and date(2015, 1, 1) <= f <= date(2100, 1, 1) else None

def leer_log_almacen(contenido):
    """Lee el log que la obra lleva en Excel. Devuelve ({hoja: filas de ingresos}, filas con lo que queda en almacén)."""
    from openpyxl import load_workbook
    hojas, quedan = {}, []
    for ws in load_workbook(io.BytesIO(contenido), data_only=True).worksheets:
        filas = _filas(ws, min(ws.max_column or 1, 40)); col = {}
        for i, f in enumerate(filas[:20]):
            tit, col = [_rotulo(x) if x is not None else "" for x in f], {}
            for j, x in enumerate(tit):
                k = next((k for k, p in _COL_LOG if x and len(x) <= 40 and re.match(p, x) and k not in col), None)
                if k: col[k] = j
            if {"App", "Queda"} <= col.keys() or ({"Fecha", "Material", "Cantidad"} <= col.keys() and {"Total", "Precio", "Precio_Soles", "Precio_ME", "Total_ME"} & col.keys()): break
            col = {}
        if not col: continue
        for n, f in enumerate(filas[i + 1:], i + 2):
            v = {k: (f[j] if j < len(f) else None) for k, j in col.items()}
            if "Queda" in col:
                if _dato(v["App"]) and _celda_num(v["Queda"]) is not None: quedan.append({"Fila": n, "Material": _dato(v["App"]), "Queda": _celda_num(v["Queda"]), "Subfase": _codigo_subfase(v.get("Subfase"))[:5].strip()})
                continue
            q, tot = _celda_num(v.get("Cantidad")), _celda_num(v.get("Total")) or _celda_num(v.get("Total_ME"))
            if not _dato(v.get("Material")) or (not q and not tot) or not (_dato(v.get("Fecha")) or _dato(v.get("Documento")) or _dato(v.get("Proveedor"))): continue
            real = _celda_num(v.get("App_Cant")) or q or 0.0; real_log = q or real; monto, me, tc = _precio_log(v, q or 0.0)
            hojas.setdefault(ws.title.strip(), []).append({"Hoja": ws.title.strip(), "Fila": n, "Fecha": _fecha_log(v.get("Fecha")), "Fecha_Log": _dato(v.get("Fecha"))[:10], "Documento": _dato(v.get("Documento")) or _dato(v.get("Guia")), "Guia": _dato(v.get("Guia")), "OC": _dato(v.get("OC")).removesuffix(".0"), "Proveedor": _dato(v.get("Proveedor")), "Material": _dato(v.get("Material")), "Cantidad": real, "Cant_Log": real_log, "Und_Log": _dato(v.get("Unidad")), "Total": round(monto, 4), "Costo": monto / real if real else 0.0, "Costo_ME": me * real_log / real if real else 0.0, "Tipo_Cambio": tc,
                                                           "Control": _dato(v.get("Control")), "App": _dato(v.get("App")), "App_Und": _dato(v.get("App_Und")).lower(), "Convertida": _celda_num(v.get("App_Cant")) is not None})
    return hojas, quedan

def es_hoja_ingresos(nombre): return bool(re.search(r"material|acero|fierro|ingreso|almacen|insumo|epp|ferreter", norm(nombre)))

def _clave_doc(v): return re.sub(r"[^a-z0-9]", "", norm(v))

def cruzar_log(t, proyecto, filas, nombres=None):
    """Compara el log con lo que ya tiene la app. nombres = {clave del material: (nombre o código, unidad)} corregidos en pantalla.
    Devuelve (filas con Clave, Codigo, Nombre, Unidad, Situacion y Nota, materiales nuevos). Situacion: Por cargar, Ya cargado, Por corregir o Aparte."""
    t = t if isinstance(t, TablasObra) else TablasObra(t); cat = catalogo_almacen(t, proyecto, con_sc=True); por_nombre, visto, cargado, prov, equiv = {}, {}, {}, {}, {}
    for c, v in cat.items(): por_nombre.setdefault(_rotulo(v["Material"]), c)
    limpio = lambda x: re.sub(r"(_s_?a_?c(_s)?|_s_?a_?a?|_s_?r_?l|_e_?i_?r_?l)$", "", _rotulo(x))
    for p in proveedores(t, proyecto): prov.setdefault(limpio(p), p)
    for m in _movs(t, proyecto):
        if m["_t"] != "entrada": continue
        if (x := re.match(r"En el log: (.+?)(?: \[(.*?) = ([\d.]+)\])?(?: · |$)", _dato(m.get("Observacion")))):  # así se aprende cómo llama el almacenero a cada material y en qué unidad lo anota
            visto[_rotulo(x[1])] = m["_c"]
            if x[3]: equiv[(_rotulo(x[1]), unidad_log(x[2]))] = num(x[3])
        cargado.setdefault((_clave_doc(m.get("Documento_Ref")), m["_c"]), []).append(m)
    corr, out, nuevos, iguales, unds, leidas, ya_esta = nombres or {}, [], {}, {}, {}, [], {}
    for f in filas:
        k = f"{_rotulo(f['App'] or f['Material'])}|{f['App_Und'] or unidad_log(f['Und_Log'])}"
        nom, und = corr.get(k) or (f["App"] or f["Material"], f["App_Und"]); nom, und = _dato(nom), _dato(und); n = _rotulo(nom)
        c = nom.upper() if nom.upper() in cat else (por_nombre.get(n) or ("" if f["App"] or k in corr else visto.get(n, "")))
        u = und or unidad_log(f["Und_Log"]) or "und"
        if c and not und and (x := equiv.get((_rotulo(f["Material"]), unidad_log(f["Und_Log"])), 0.0)) > 0: f = {**f, "Cantidad": round(f["Cantidad"] * x, 4), "Costo": f["Costo"] / x, "Costo_ME": f["Costo_ME"] / x, "Convertida": True}
        leidas.append((f, k, nom, und, n, c, u))
    # Lo que ya está en la app se reconoce por documento, material y monto, aunque se haya cargado en otra unidad. Después, por la cantidad: si solo cambió el precio o el tipo de cambio, es la misma compra y no se carga otra vez.
    for es_la_misma in (lambda m, f: abs(m["_q"] * num(m.get("Costo_Unitario")) - f["Total"]) <= max(0.05, f["Total"] * 0.001), lambda m, f: f["Cantidad"] > 0 and f["Total"] > 0 and abs(m["_q"] - f["Cantidad"]) < 1e-4):
        for j, (f, _, _, _, _, c, _) in enumerate(leidas):
            ya_c = cargado.get((_clave_doc(f["Documento"]), c), []) if c and j not in ya_esta else []
            if (i := next((i for i, m in enumerate(ya_c) if es_la_misma(m, f)), None)) is not None: ya_esta[j] = ya_c.pop(i)
    for j, (f, k, nom, und, n, c, u) in enumerate(leidas):
        nota, sit, ya_m = [], "Por cargar", ya_esta.get(j)
        if n in ("no_va", "aparte") or re.match(r"(movilidad|flete|transporte|servicio|alquiler)(_|$)", n): sit = "Aparte"; nota.append("No es material de almacén: si es un servicio, va como compra directa.")
        elif _es_premezclado(nom) or _es_premezclado(f["Material"]): sit = "Aparte"; nota.append("Va en Control de concreto.")
        elif ya_m:
            sit, antes = "Ya cargado", ya_m["_q"] * num(ya_m.get("Costo_Unitario"))
            if abs(antes - f["Total"]) > max(0.05, f["Total"] * 0.001) and not (en_dolares(ya_m) and abs(num(ya_m["Costo_ME"]) - f["Costo_ME"]) < 1e-3): nota.append(f"en la app está por S/ {antes:,.2f} y en el log dice S/ {f['Total']:,.2f}")
        else:
            if not f["Fecha"]: nota.append(f"la fecha «{f['Fecha_Log']}» no existe")
            elif f["Fecha"] > hoy(): nota.append("la fecha todavía no llega")
            if not f["Documento"]: nota.append("falta la factura o guía")
            if not f["Proveedor"]: nota.append("falta el proveedor")
            if f["Cantidad"] <= 0: nota.append("falta la cantidad")
            elif f["Costo"] <= 0: nota.append("está en dólares y falta su tipo de cambio o su precio en soles" if f["Costo_ME"] > 0 else "falta el precio")
            if c and not f["Convertida"] and cat[c]["Unidad"] and not _igual_und(cat[c]["Unidad"], u): nota.append(f"la app lo mide en {cat[c]['Unidad']} y aquí está en {u}: pon cuánto es en una columna «Cantidad en la app»")
            if not c and not _igual_und(unds.setdefault(n, u), u): nota.append(f"el mismo material está en {unds[n]} y en {u}: usa una sola unidad, o un nombre para cada presentación")
            if nota: sit = "Por corregir"
        costo = round(f["Costo"], 4)
        if sit == "Por cargar":
            ig = (_clave_doc(f["Documento"]), n, f["Cantidad"], costo)
            if ig in iguales: nota.append(f"igual a la fila {iguales[ig]}: confirma que no esté repetida")
            iguales.setdefault(ig, f["Fila"])
            if not f["Und_Log"] and not und: nota.append("sin unidad en el log: se toma como und")
        if not c and sit != "Aparte":
            nom = nom[:1].upper() + nom[1:].lower() if nom.isupper() else nom
            x = nuevos.setdefault(k, {"Clave": k, "En_Log": f["Material"], "Material": nom, "Unidad": u, "Veces": 0, "Total": 0.0, "Parecido": ""}); x["Veces"] += 1; x["Total"] += f["Total"]
        out.append({**f, "Clave": k, "Codigo": c, "Nombre": cat[c]["Material"] if c else nom, "Unidad": cat[c]["Unidad"] if c else unds.get(n, u), "Costo": costo, "Proveedor": prov.setdefault(limpio(f["Proveedor"]), f["Proveedor"]), "Situacion": sit, "Nota": "; ".join(nota), "Ya": ya_m if sit == "Ya cargado" else None})
    ya = dict(cat)
    for i, x in enumerate(nuevos.values() if nombres is None else ()):
        if (p := material_parecido(x["Material"], ya)): x["Parecido"] = ya[p]["Material"]
        ya[f"_{i}"] = x
    return out, list(nuevos.values())

def completar_dolares(filas, usuario=""):
    """Los ingresos ya cargados que en el log tienen precio en dólares y en la app solo están en soles: se les agrega el dólar y el tipo de cambio que usó el log. Su costo no cambia. Devuelve los cambios para la hoja."""
    out = []
    for f in filas:
        m = f.get("Ya")
        if not m or en_dolares(m) or f["Costo_ME"] <= 0 or abs(m["_q"] - f["Cantidad"]) > 1e-4: continue
        me = round(f["Costo_ME"], 4); tc = round(num(m.get("Costo_Unitario")) / me, 4)
        if tc_valido(tc): out.append((m, {"Moneda": DOLARES, "Costo_ME": me, "Tipo_Cambio": tc, "Historial": sumar_historial(m, "Se agregó su precio en dólares", usuario, f"US$ {me:g} a {tc:g}")}))
    return out

def armar_ingresos_log(t, proyecto, filas, usuario="", responsable=""):
    """Los ingresos de las filas «Por cargar». Devuelve (materiales que se agregan a la lista, registros, errores)."""
    van, faltan = [f for f in filas if f["Situacion"] == "Por cargar"], {}
    for f in van:
        if not f["Codigo"]: faltan.setdefault(_rotulo(f["Nombre"]), {"Material": f["Nombre"], "Unidad": f["Unidad"]})
    cods, altas, err, _ = alta_materiales(t, proyecto, list(faltan.values()), usuario); cod = dict(zip(faltan, cods))
    cat, regs, grupo = catalogo_almacen(t, proyecto, con_sc=True), [], {}
    cat.update({a["Codigo"]: {"Material": a["Material"], "Unidad": a["Unidad"]} for a in altas})
    if err: return [], [], err
    for f in van:
        veces = round(f["Cantidad"] / f["Cant_Log"], 4); anota = f" [{f['Und_Log'] or '-'} = {veces:g}]" if veces != 1 or not _igual_und(f["Und_Log"] or "und", f["Unidad"]) else ""
        obs = " · ".join(x for x in (f"En el log: {f['Material']}{anota}", f["Control"], f"Guía {f['Guia']}" if f["Guia"] and f["Guia"] != f["Documento"] else "") if x)
        grupo.setdefault((f["Fecha"], f["Documento"], f["Proveedor"], f["OC"]), []).append({"Codigo": f["Codigo"] or cod[_rotulo(f["Nombre"])], "Recibido": f["Cantidad"], "Costo": f["Costo"], "Costo_ME": f["Costo_ME"], "Tipo_Cambio": f["Tipo_Cambio"], "Observacion": obs})
    for (d, doc, p, oc), lin in sorted(grupo.items(), key=lambda x: x[0][0]):
        r, e = armar_ingreso(proyecto, {"Fecha": d, "Documento": doc, "Proveedor": p, "Compra": f"OC {oc}" if oc else "", "Responsable": responsable}, lin, cat)
        regs += r; err += e
    return ([], [], err) if err else (altas, regs, [])

def armar_saldo(t, proyecto, fecha, quedan, responsable=""):
    """Con lo que queda de cada material en una fecha, la salida de todo lo que ya se usó: su costo pasa al RO en la subfase indicada. Devuelve (registros, errores, cuántos no cambian)."""
    cat, s = catalogo_almacen(t, proyecto, con_sc=True), stock_al(t, proyecto, fecha); hay = {} if s.empty else dict(zip(s["Codigo"], s["Stock"])); fin = stock_disponible(t, proyecto)
    nombre, queda, filas, err, igual = {}, {}, [], [], 0
    for c, v in cat.items(): nombre.setdefault(_rotulo(v["Material"]), c)
    for f in quedan:
        c = f["Material"].upper() if f["Material"].upper() in cat else nombre.get(_rotulo(f["Material"]), "")
        if not c: err.append(f"{f['Material']}: no está en la lista de la obra. Carga primero sus ingresos."); continue
        if c in queda: err.append(f"{f['Material']}: está dos veces en la hoja del saldo."); continue
        queda[c] = f["Queda"]; usado = round(hay.get(c, 0.0) - f["Queda"], 4)
        if usado < -1e-6: err.append(f"{f['Material']}: quedan {cant(f['Queda'])} y según los ingresos solo hay {cant(hay.get(c, 0.0))} {cat[c]['Unidad']}. Falta un ingreso, o hay que corregirlo con un conteo.")
        elif usado < 1e-6: igual += 1
        elif usado > fin.get(c, 0.0) + 1e-6: err.append(f"{f['Material']}: después de esa fecha ya se registraron salidas. Usa la fecha de hoy.")
        else: filas.append({"Codigo": c, "Cantidad": usado, "Subfase": f["Subfase"] or None})
    if err or not filas: return [], err, igual
    regs, err, _ = armar_salida(t, proyecto, {"Fecha": fecha, "Vale": f"Consumo al {fecha:%d/%m/%Y}", "A_SC": False, "Retira": "Consumo antes de llevar el almacén en la app"}, filas, cat, partidas_obra(t, proyecto))
    return [{**r, "Observacion": f"Saldo de arranque: quedan {cant(queda[r['Codigo']])}"} for r in regs], err, igual


# ---------------------------------------------------------------- resultado operativo y flujo de caja
FUENTES = ["Tareo de planilla propia", "Planilla sin tareo", "Planilla de staff", "Salidas de almacén", "Vaciados de concreto", "Compras directas a obra", "Subcontratos valorizados"]
CONCEPTOS_CAJA = ["Adelanto del propietario", "Valorizaciones (neto de garantía y detracción)", "Devolución del fondo de garantía", "Aportes y desembolsos", "Planilla de staff", "Planilla de obreros", "Materiales", "Subcontratos y equipos", "Gastos generales", "Cartas fianza", "IGV a SUNAT"]
CAJA_ENTRA, CAJA_SALE = CONCEPTOS_CAJA[:4], CONCEPTOS_CAJA[4:]

def _im(f): return f.year * 12 + f.month - 1
def _fin_mes(i): return date(i // 12, i % 12 + 1, monthrange(i // 12, i % 12 + 1)[1])
def _ini_mes(i): return date(i // 12, i % 12 + 1, 1)

def desplazar(serie, dias):
    # Un pago a 45 días cae mitad en el mes siguiente y mitad en el subsiguiente.
    n, frac = int(dias // 30), dias / 30 - int(dias // 30)
    v = lambda i: serie[i] if 0 <= i < len(serie) else 0.0
    return [v(i - n) * (1 - frac) + v(i - n - 1) * frac for i in range(len(serie))]

def reparto_meses(ini, fin):
    dias = max(1, (fin - ini).days + 1)
    return {i: ((min(fin, _fin_mes(i)) - max(ini, _ini_mes(i))).days + 1) / dias for i in range(_im(ini), _im(fin) + 1)} if fin >= ini else {_im(ini): 1.0}

def flujo_motor(venta, egresos, igv_compras, c):
    """Reglas del formato FC-001. venta e igv_compras van por mes; egresos = {concepto: lista en su mes de pago}. c = condiciones, con los meses como posición en la lista."""
    n, igv, tope = len(venta), c["igv"], c["contrato"] * c["adelanto"]
    amort, usado = [], 0.0
    for v in venta: a = min(v * c["adelanto"], tope - usado); usado += a; amort.append(a)
    fact, val = [tope if i == c["m_adelanto"] else 0.0 for i in range(n)], [v - a for v, a in zip(venta, amort)]
    d1, d2 = (0, 0) if c["factoring"] else (c["dias1"], c["dias2"])
    cobrar = lambda s: [c["tramo1"] * x + (1 - c["tramo1"]) * y for x, y in zip(desplazar(s, d1), desplazar(s, d2))]
    adel, cobro = [x * (1 + igv) for x in fact], [x * (1 + igv) for x in cobrar(val)]
    fondo = [0.0] * n if c["fianza_garantia"] else [c["garantia"] * x for x in cobrar(venta)]
    detr = [(a + b) * c["detraccion"] for a, b in zip(adel, cobro)]
    interes = [x * c["factoring_costo"] * (c["tramo1"] * c["dias1"] + (1 - c["tramo1"]) * c["dias2"]) / 30 if c["factoring"] else 0.0 for x in cobro]
    fianzas = [0.0] * n
    for monto, emite, devuelve in c["cartas"]:  # la comisión se paga al emitir por todo el plazo; el encaje sale al emitir y regresa al devolver
        if monto <= 0: continue
        if 0 <= emite < n: fianzas[emite] -= monto * c["comision"] * (devuelve - emite + 1) / 12 + monto * c["encaje"]
        if 0 <= devuelve < n: fianzas[devuelve] += monto * c["encaje"]
    favor = previo = cuenta = 0.0
    sunat = []
    for i in range(n):  # la cuenta de detracciones paga primero el IGV del mes anterior
        saldo = (val[i] + fact[i]) * igv - igv_compras[i] - favor
        cuenta += detr[i]; uso = min(cuenta, previo); cuenta -= uso
        sunat.append(uso - previo); favor, previo = max(0.0, -saldo), max(0.0, saldo)
    out = {"Adelanto del propietario": adel, "Valorizaciones (neto de garantía y detracción)": [a - b - d - f for a, b, d, f in zip(cobro, fondo, detr, interes)],
           "Devolución del fondo de garantía": [sum(fondo) if i == c["m_devolucion"] else 0.0 for i in range(n)], "Aportes y desembolsos": [0.0] * n}
    for k in CAJA_SALE[:5]: out[k] = [-x for x in egresos.get(k, [0.0] * n)]
    out["Cartas fianza"], out["IGV a SUNAT"] = fianzas, sunat
    return out, cuenta

def venta_obra(t, proyecto, meta=None):
    """Venta de la obra sin IGV. Manda el presupuesto de venta por subfase; mientras no exista, vale el monto o el margen esperado que la PMO pone en la configuración de la caja, repartido como la meta.
    Devuelve (venta vigente, venta aprobada por cambios, {fase: venta}, de dónde sale)."""
    meta = del_proyecto(t.get("Meta_Subfase"), proyecto) if meta is None else meta
    if meta.empty: return 0.0, 0.0, {}, ""
    v, ap, de = cnum(meta, "Venta"), cnum(meta, "Venta_Aprobada"), "Presupuesto de venta"
    if v.sum() <= 0:
        p, costo = parametros(t, proyecto), sum(cnum(meta, f"Meta_{k}") for k, _ in RECURSOS)
        tot, pct = float(costo.sum()), num(p["VENTA_MARGEN_PCT"]) / 100
        base, de = (num(p["VENTA_TOTAL"]), "Monto de venta") if num(p["VENTA_TOTAL"]) > 0 else (tot / (1 - pct) if 0 < pct < 1 else 0.0, "Margen esperado")
        if base <= 0 or tot <= 0: return 0.0, 0.0, {}, ""
        v = costo * base / tot
    return float(v.sum() + ap.sum()), float(ap.sum()), (v + ap).groupby(meta["Fase"].astype(str)).sum().to_dict(), de

def calendario_obra(part, ficha, corte, sin_datos, avance_item):
    """Fechas de la obra y peso de cada mes en lo que falta producir de cada fase, según las fechas de sus partidas. Lo atrasado se recupera en los dos meses siguientes al corte."""
    ini, fin = ([a_fecha(x) for x in columna(part, c)] if not part.empty else [] for c in ("Inicio_LB", "Fin_LB"))
    ini, fin = min([x for x in ini if x], default=None) or a_fecha(ficha.get("inicio")), max([x for x in fin if x], default=None) or a_fecha(ficha.get("fin"))
    if not ini or not fin: return None
    desde = ini if sin_datos else max(ini, corte + timedelta(days=1))
    hasta = max(fin, desde + timedelta(days=59)) if fin < desde else fin
    pesos = {}
    if not part.empty:
        for i, f, tot, a, b in zip(part["Item"].astype(str).str.strip(), part["Fase"].astype(str), cnum(part, "Total_Meta"), part["Inicio_LB"].map(a_fecha), part["Fin_LB"].map(a_fecha)):
            falta = tot * (1 - (0.0 if sin_datos else min(1.0, avance_item.get(i, 0.0))))
            if falta <= 0: continue
            a, b = a or ini, b or fin
            a, b = (a, b) if sin_datos else ((desde, desde + timedelta(days=59)) if b < desde else (max(a, desde), b))
            w = pesos.setdefault(f, {})
            for m, x in reparto_meses(a, max(a, b)).items(): w[m] = w.get(m, 0.0) + falta * x
    return {"ini": ini, "fin": fin, "desde": desde, "hasta": hasta, "pesos": pesos, "lineal": reparto_meses(desde, hasta)}

def pesos_mes(cal, tipo_fase, f):
    """En qué meses se gasta lo que falta de una fase: {mes: parte}. Los indirectos, parejo; los directos, como sus partidas."""
    w = cal["lineal"] if str(tipo_fase.get(f, "CD")).upper() == "CI" or not cal["pesos"].get(f) else cal["pesos"][f]
    s = sum(w.values())
    return {m: x / s for m, x in w.items()} if s > 0 else {_im(cal["desde"]): 1.0}

def por_gastar(cal, tipo_fase, g_meta, costo, eac, av_de):
    """Lo que falta gastar de cada (fase, recurso) hasta llegar a su costo proyectado, repartido en los meses que quedan, y aparte lo ya ejecutado que no tiene ningún costo registrado.
    Devuelve ({(fase, recurso): {mes: S/}}, {(fase, recurso): S/ por registrar})."""
    falta, sin_reg = {}, {}
    for q, e in eac.items():
        f, resto, a = q[0], e - costo.get(q, 0.0), av_de(q[0]) or 0.0
        if resto <= 0.005: continue
        if abs(costo.get(q, 0.0)) < 0.005 and a > 0:
            sin_reg[q] = min(resto, g_meta.get(q, 0.0) * min(1.0, a)); resto -= sin_reg[q]
        if resto > 0.005: falta[q] = {m: resto * x for m, x in pesos_mes(cal, tipo_fase, f).items()}
    return falta, sin_reg

def ajustar_falta(falta, sin_reg, extra):
    """Lo que falta pagar con el precio actualizado. Si lo contratado cuesta menos que lo ya ejecutado a precio meta, la rebaja sale de lo que está por registrar. Devuelve ({(fase, recurso): {mes: S/}}, por registrar)."""
    out, reg = {}, dict(sin_reg)
    for q in set(falta) | set(extra):
        w = {m: falta.get(q, {}).get(m, 0.0) + extra.get(q, {}).get(m, 0.0) for m in set(falta.get(q, {})) | set(extra.get(q, {}))}
        if (s := sum(w.values())) > 0.005: out[q] = w
        elif s < -0.005: reg[q] = max(0.0, reg.get(q, 0.0) + s)
    return out, reg

def pagos_obra(t, nombre, corte, cal, mes_previo, tipo_fase, costos, falta, sin_reg):
    """Lo que hay que pagar por concepto y por mes en que se devenga, sin IGV. Parte del costo del RO y lo corrige con lo que solo cambia la fecha de pago: el almacén se paga al comprar, no al usar; y a los SC se les adelanta al firmar, se les descuenta en cada valorización y el fondo se les devuelve al final."""
    grupo = lambda f, k: ("Gastos generales" if k != "MO" else "Planilla de staff") if str(tipo_fase.get(f, "CD")).upper() == "CI" else {"MO": "Planilla de obreros", "MAT": "Materiales"}.get(k, "Subcontratos y equipos")
    dev, fut, MAT, SC = {k: {} for k in CAJA_SALE[:5]}, {k: {} for k in CAJA_SALE[:5]}, "Materiales", "Subcontratos y equipos"
    def suma(d, m, v):
        if v: d[m] = d.get(m, 0.0) + v
    for f, k, v, x, *_ in costos:
        if not x or x <= corte: suma(dev[grupo(f, k)], _im(x) if x else mes_previo, v)
    for (f, k), w in falta.items():
        for m, x in w.items(): suma(fut[grupo(f, k)], m, x)
    for (f, k), v in sin_reg.items(): suma(fut[grupo(f, k)], _im(cal["desde"]), v)
    def rebajar(g, monto):  # baja lo que falta pagar de un concepto, sin pasar de lo que queda
        tot = sum(fut[g].values()); r = min(max(0.0, monto), tot)
        if r > 0: fut[g] = {m: x * (1 - r / tot) for m, x in fut[g].items()}
        return r
    alm = stock_mensual(t, nombre, corte)
    if not alm.empty:
        for r in alm.to_dict(orient="records"): suma(dev[MAT], _im(r["Mes"]), r["Ingresos"] - r["Consumido"])
        rebajar(MAT, alm.iloc[-1]["Previsto"])
    adelanto, fondo, rebaja, devolver, sin_fecha = {}, {}, descuento_pendiente(t, nombre, corte) if por_descontar(t, nombre) else 0.0, 0.0, 0
    aprob, con_igv = [v for v in valorizaciones(t, nombre) if v["_Estado"].lower() in APROBADOS and v["Corte"] and v["Corte"] <= corte], 1 + num(parametros(t, nombre)["IGV_PCT"]) / 100
    for k, c in contratos_sc(t, nombre).items():
        if not c["En_App"]: continue
        suyas, am, fo = [v for v in aprob if norm(v.get("Contrato")) == k], min(c["Previo"], c["Monto"]) * c["Adelanto_Pct"] / 100, c["Fondo_Previo"]
        if c["Adelanto"] > 0:
            suma(adelanto, _im(c["Fecha_Contrato"] or cal["ini"]), c["Adelanto"]); sin_fecha += not c["Fecha_Contrato"]
        suma(dev[SC], mes_previo, -am); suma(fondo, mes_previo, fo)
        for v in suyas: suma(dev[SC], _im(v["Corte"]), -v["Amortizacion"] - v["Materiales"]); suma(fondo, _im(v["Corte"]), v["Fondo"])
        por_am = max(0.0, c["Adelanto"] - am - sum(v["Amortizacion"] for v in suyas)); ret = fo + sum(v["Fondo"] for v in suyas)
        por_ret = (max(0.0, c["Saldo"]) if c["Fondo_Sin_IGV"] else max(0.0, c["Saldo"] - por_am) * con_igv) * c["Fondo_Pct"] / 100 if fut[SC] else 0.0; rebaja += por_am; devolver += ret + por_ret
        for m, x in fut[SC].items(): suma(fondo, m, por_ret * x / sum(fut[SC].values()))
    rebajar(SC, rebaja)
    for g in dev:
        for m, x in fut[g].items(): suma(dev[g], m, x)
    return {"dev": dev, "adelanto": adelanto, "fondo": fondo, "devolver": devolver, "sin_fecha": sin_fecha}

def flujo_obra(t, nombre, corte, cal, pagos, sin_datos, venta, venta_mes, cambios=None):
    """Flujo de caja mensual de una obra: cada pago y cada cobro en su mes, según los plazos configurados. «cambios» prueba otras condiciones sin guardarlas.
    Devuelve (meses, {concepto: montos}, real hasta, avisos)."""
    p, avisos, dev, SC = {**parametros(t, nombre), **(cambios or {})}, [], pagos["dev"], "Subcontratos y equipos"
    if sin_datos: avisos.append(f"{nombre}: todavía no hay avance ni costos aprobados; su flujo de caja es el de la línea base.")
    if pagos["sin_fecha"]: avisos.append(f"{nombre}: {pagos['sin_fecha']} contratos de SC con adelanto no tienen fecha de firma; en el flujo de caja su adelanto va al inicio de la obra.")
    ini, hasta, igv = cal["ini"], cal["hasta"], num(p["IGV_PCT"]) / 100
    dias = {"Planilla de staff": 0, "Planilla de obreros": 0, "Materiales": num(p["DIAS_MAT"]), SC: num(p["DIAS_SC"]), "Gastos generales": num(p["DIAS_GG"])}
    cola = max([math.ceil(x / 30) for x in dias.values()] + ([math.ceil(max(num(p["TRAMO1_DIAS"]), num(p["TRAMO2_DIAS"])) / 30)] if venta > 0 else []) + ([int(num(p["GARANTIA_MESES"]))] if venta > 0 or pagos["devolver"] > 0 else []))
    f_ad, pc = a_fecha(p["FECHA_ADELANTO"]) or ini, lambda k: num(p[k]) / 100
    mv = solo_aprobados(del_proyecto(t.get("Flujo_Movimientos"), nombre))
    movs = [] if mv.empty else [(_im(f), tp, str(c).strip(), m) for f, tp, c, m in zip(columna(mv, "Fecha").map(a_fecha), columna(mv, "Tipo").map(norm), columna(mv, "Concepto"), cnum(mv, "Monto")) if f and m]
    usados = [m for d in (*dev.values(), pagos["adelanto"], venta_mes) for m in d] + [m for m, *_ in movs] + ([_im(f_ad)] if venta > 0 and pc("ADELANTO_PCT") > 0 else [])
    i0, i1, ic = min(usados + [_im(ini)] + ([] if sin_datos else [_im(corte)])), max(usados + [_im(hasta)]) + cola, _im(corte)
    n = i1 - i0 + 1
    lista = lambda d: [d.get(i0 + j, 0.0) for j in range(n)]
    egresos = {k: desplazar([x * (1 + igv if k in CAJA_SALE[2:5] else 1) for x in lista(d)], dias[k]) for k, d in dev.items()}
    fin_g = min(n - 1, _im(hasta) + int(num(p["GARANTIA_MESES"])) - i0)
    egresos[SC] = [a + b * (1 + igv) - c + (pagos["devolver"] if j == fin_g else 0.0) for j, (a, b, c) in enumerate(zip(egresos[SC], lista(pagos["adelanto"]), desplazar(lista(pagos["fondo"]), dias[SC])))]
    compras = [(sum(dev[k].get(i0 + j, 0.0) for k in CAJA_SALE[2:5]) + pagos["adelanto"].get(i0 + j, 0.0)) * igv for j in range(n)]
    if venta <= 0: avisos.append(f"{nombre}: sin venta configurada, el flujo muestra solo lo que hay que pagar y los aportes registrados.")
    c = {"igv": igv, "contrato": venta, "adelanto": pc("ADELANTO_PCT"), "m_adelanto": _im(f_ad) - i0, "tramo1": pc("TRAMO1_PCT"), "dias1": num(p["TRAMO1_DIAS"]), "dias2": num(p["TRAMO2_DIAS"]), "factoring": es_si(p["FACTORING"]), "factoring_costo": pc("FACTORING_COSTO"),
         "garantia": pc("GARANTIA_PCT"), "fianza_garantia": es_si(p["GARANTIA_FIANZA"]), "m_devolucion": fin_g, "detraccion": pc("DETRACCION_PCT"), "comision": pc("FIANZA_COMISION"), "encaje": pc("FIANZA_ENCAJE"), "cartas": []}
    if venta > 0:
        bruto = venta * (1 + igv)
        c["cartas"] = [(bruto * c["adelanto"], c["m_adelanto"], _im(hasta) - i0), (bruto * pc("FIEL_PCT"), _im(ini) - i0, _im(hasta) + 1 - i0), (bruto * c["garantia"] if c["fianza_garantia"] else 0.0, _im(ini) - i0, c["m_devolucion"])]
    conc, _ = flujo_motor(lista(venta_mes) if venta > 0 else [0.0] * n, egresos, compras, c)

    # La caja registrada manda sobre lo estimado; lo que falte pagar de ese concepto pasa al mes siguiente al corte.
    real = {}
    for m, tp, k, x in movs:
        k = k if k in CONCEPTOS_CAJA else ("Aportes y desembolsos" if tp.startswith("entra") else "Gastos generales")
        r = real.setdefault(k, {}); r[m] = r.get(m, 0.0) + (x if tp.startswith("entra") else -x)
    for k, r in real.items():
        if k == "Aportes y desembolsos":  # incluye los desembolsos programados a futuro
            for m, x in r.items(): conc[k][m - i0] += x
            continue
        hasta_c = min(n, ic - i0 + 1)
        debe = sum(conc[k][:max(0, hasta_c)]) - sum(x for m, x in r.items() if m <= ic)
        for j in range(max(0, hasta_c)): conc[k][j] = r.get(i0 + j, 0.0)
        if 0 <= hasta_c < n and (debe < 0 if k in CAJA_SALE else debe > 0): conc[k][hasta_c] += debe
    return [i0 + j for j in range(n)], conc, (None if sin_datos and not movs else ic), avisos

PLAZOS_COBRO = (15, 30, 45, 60, 90)

def resumen_caja(caja):
    """Lo que se compara entre plazos: cuánto dinero falta como máximo, cuándo y cuántos meses pasa la obra en rojo."""
    fin = max((j for j, x in enumerate(caja) if abs(x["entra"]) >= 1 or abs(x["sale"]) >= 1), default=-1)
    x = caja[:fin + 1]; peor = min(x, key=lambda q: q["saldo"], default=None)
    return {"exposicion": min(0.0, peor["saldo"]) if peor else 0.0, "mes_exposicion": peor["mes"] if peor and peor["saldo"] < 0 else None, "meses_rojo": sum(q["saldo"] < -1 for q in x), "saldo_final": x[-1]["saldo"] if x else 0.0}

def texto_cobro(p):
    """El plazo de cobro en una frase, como se lee en la configuración."""
    a, d1, d2 = num(p["TRAMO1_PCT"]), int(num(p["TRAMO1_DIAS"])), int(num(p["TRAMO2_DIAS"]))
    dd = lambda n: "al contado" if n == 0 else f"a {n} días"
    if es_si(p["FACTORING"]): return "con factoring, el mismo mes"
    return dd(d1) if a >= 100 or d1 == d2 else (dd(d2) if a <= 0 else f"{a:g} % {dd(d1)} y {100 - a:g} % {dd(d2)}")

def margen_mensual(corte, mes_previo, g_meta, venta_f, costos, tipo_fase, gan_mes, tot_fase, total_part, avance, falta, extra=None, imprevistos=None):
    """El RO mes a mes. Compara lo ejecutado a precio meta con lo que costó; la diferencia es el margen respecto a la meta. Con venta, también el margen sobre la venta.
    Dos ajustes evitan ganancias o pérdidas falsas: lo ejecutado sin ningún costo registrado se carga a precio meta («por registrar») y lo gastado en una fase sin avance aprobado se reconoce hasta su meta. Así el acumulado siempre es igual a meta menos costo proyectado.
    «extra» es cuánto más o menos que la meta cuesta lo que falta, por mes, y «imprevistos» lo que se guarda por si ocurren.
    Devuelve {mes: {ganado, costo, por_registrar, venta, venta_avance, tipo}}: lo real hasta el corte y después lo que falta."""
    out, meta_f, gen = {}, {}, {}
    for (f, _), v in g_meta.items(): meta_f[f] = meta_f.get(f, 0.0) + max(0.0, v)
    for (f, m), g in gan_mes.items(): gen[m] = gen.get(m, 0.0) + g / total_part
    def suma(m, f, tipo, ganado=0.0, costo=0.0, reg=0.0, con_avance=True):
        x = out.setdefault((m, tipo), {"ganado": 0.0, "costo": 0.0, "por_registrar": 0.0, "venta": 0.0, "venta_avance": 0.0})
        v = ganado * venta_f.get(f, 0.0) / meta_f[f] if meta_f.get(f) else 0.0
        x["ganado"] += ganado; x["costo"] += costo; x["por_registrar"] += reg; x["venta"] += v; x["venta_avance"] += v if con_avance else 0.0
    def fraccion(f):
        if tot_fase.get(f, 0) > 0 and avance is not None: return {m: g / tot_fase[f] for (q, m), g in gan_mes.items() if q == f}
        return gen if avance is not None and str(tipo_fase.get(f, "")).upper() == "CI" else {}
    cos = {}
    for f, r, v, x, *_ in costos:
        if x and x > corte: continue
        f = f if f in tipo_fase else (f or "Sin fase"); d = cos.setdefault((f, r), {}); m = _im(x) if x else mes_previo; d[m] = d.get(m, 0.0) + v
    for q in set(g_meta) | set(cos):
        f, m0, d, fr = q[0], max(0.0, g_meta.get(q, 0.0)), cos.get(q, {}), fraccion(q[0])
        if abs(sum(d.values())) < 0.005:
            for m, x in fr.items(): suma(m, f, "Real", ganado=m0 * x, reg=m0 * x)
            continue
        for m, v in d.items(): suma(m, f, "Real", costo=v)
        if sum(fr.values()) > 0:
            for m, x in fr.items(): suma(m, f, "Real", ganado=m0 * x)
        else:
            usado = ac = 0.0
            for m in sorted(d): ac += d[m]; g = min(m0, max(0.0, ac)) - usado; usado += g; suma(m, f, "Real", ganado=g, con_avance=False)
    for (f, _), w in falta.items():
        for m, x in w.items(): suma(m, f, "Proyectado", ganado=x, costo=x)
    for (f, _), w in (extra or {}).items():
        for m, x in w.items(): suma(m, f, "Proyectado", costo=x)
    for m, x in (imprevistos or {}).items(): suma(m, "", "Proyectado", costo=x)
    return out

def tabla_margen(serie, cpi=None):
    """La serie del RO en filas por mes con sus acumulados. Si el mes del corte tiene parte real y parte por hacer, salen dos filas. «tend_ac» es el margen si lo que falta se gasta con el mismo rendimiento que hasta hoy."""
    filas, ac = [], dict.fromkeys(("ganado", "costo", "venta", "margen"), 0.0); tend = 0.0
    for (m, tipo) in sorted(serie, key=lambda q: (q[1] != "Real", q[0])):
        x = serie[(m, tipo)]; costo = x["costo"] + x["por_registrar"]; mg = x["ganado"] - costo
        for c, v in (("ganado", x["ganado"]), ("costo", costo), ("venta", x["venta"]), ("margen", mg)): ac[c] += v
        tend += mg if tipo == "Real" else (x["ganado"] - x["ganado"] / cpi if cpi else 0.0)
        filas.append({"mes": _fin_mes(m).isoformat(), "tipo": tipo, "ganado": round(x["ganado"], 2), "costo": round(costo, 2), "por_registrar": round(x["por_registrar"], 2), "margen": round(mg, 2), "venta": round(x["venta"], 2), "utilidad": round(x["venta"] - costo, 2),
                      "ganado_ac": round(ac["ganado"], 2), "costo_ac": round(ac["costo"], 2), "margen_ac": round(ac["margen"], 2), "venta_ac": round(ac["venta"], 2), "utilidad_ac": round(ac["venta"] - ac["costo"], 2), "tend_ac": round(tend, 2) if cpi else None})
    return filas
def tabla_flujo(meses, conc, real_hasta, caja_inicial=0.0):
    filas, saldo = [], caja_inicial
    for j, m in enumerate(meses):
        entra, sale = sum(conc[k][j] for k in CAJA_ENTRA), -sum(conc[k][j] for k in CAJA_SALE)
        saldo += entra - sale
        filas.append({"mes": _fin_mes(m).isoformat(), "entra": round(entra, 2), "sale": round(sale, 2), "flujo": round(entra - sale, 2), "saldo": round(saldo, 2), "tipo": "Real" if real_hasta is not None and m <= real_hasta else "Proyectado"})
    return filas

def resultado_operativo(t, proyecto, tablero, corte):
    """Resultado operativo por recurso y por fase (formato RO-001), con el origen de cada costo. Todo sale de los registros aprobados."""
    d = tablero["datos"]; k = next((x for x in d["kpis"] if x["nombre"].strip().lower() == str(proyecto).strip().lower()), {})
    if k.get("tiene_datos") != "Sí": return None
    cod, fase_sub = k["proyecto"], mapa_fases(t, proyecto)
    meta = del_proyecto(t.get("Meta_Subfase"), proyecto); tipo_fase = dict(zip(meta["Fase"], meta["Tipo"]))
    ant, mes, mes_f, fte = {}, {}, {}, {}
    for f, r, v, x, de in costos_detalle(t, proyecto, fase_sub):
        if x and x > corte: continue
        f = f if f in tipo_fase else (f or "Sin fase"); c = ("Indirecto" if str(tipo_fase.get(f, "CD")).upper() == "CI" else "Directo", dict(RECURSOS)[r])
        este = bool(x) and (x.year, x.month) == (corte.year, corte.month)
        (mes if este else ant)[c] = (mes if este else ant).get(c, 0.0) + v
        a = fte.setdefault(de, [0.0, 0.0]); a[0] += v; a[1] += v if este else 0.0
        if este: mes_f[f] = mes_f.get(f, 0.0) + v
    cols = ["Acum_Anterior", "Mes_Actual", "Acumulado", "Saldo", "Total_Proyectado", "Meta_Vigente", "Meta_Original", "Var_Meta_Vigente", "Var_Meta_Original"]
    def fila(nombre, rs):
        s = lambda q: sum(x[q] for x in rs); a, m = (sum(z.get((x["tipo"], x["recurso"]), 0.0) for x in rs) for z in (ant, mes))
        return {"Concepto": nombre, "Acum_Anterior": a, "Mes_Actual": m, "Acumulado": a + m, "Saldo": s("eac") - a - m, "Total_Proyectado": s("eac"), "Meta_Vigente": s("meta_vigente"), "Meta_Original": s("meta_original"), "Var_Meta_Vigente": s("meta_vigente") - s("eac"), "Var_Meta_Original": s("meta_original") - s("eac")}
    rec, filas = [x for x in d["recursos"] if x["proyecto"] == cod], []
    if k.get("venta"): filas.append({"Concepto": "VENTA", "Acumulado": k.get("venta_ganada"), "Saldo": k["venta"] - (k.get("venta_ganada") or 0), "Total_Proyectado": k["venta"]})
    for tipo in ("Directo", "Indirecto"):
        rs = [x for x in rec if x["tipo"] == tipo]
        if rs: filas += [fila(f"COSTO {tipo.upper()}", rs)] + [fila("   " + x["recurso"], [x]) for x in rs]
    if im := [x for x in rec if x["tipo"] == "Imprevistos"]: filas.append(fila("IMPREVISTOS", im))
    filas.append(fila("TOTAL COSTO", rec))
    if k.get("venta"):
        tot = filas[-1]
        filas.append({"Concepto": "MARGEN", "Acumulado": (k.get("venta_ganada") or 0) - tot["Acumulado"], "Total_Proyectado": k["margen_proyectado"]})
        if k.get("venta_ganada") is not None: filas.append({"Concepto": "RESULTADO PENDIENTE", "Acumulado": k["venta_ganada"] * (1 - k["pct_margen"]) - tot["Acumulado"]})
    df = pd.DataFrame(filas, columns=["Concepto"] + cols).round(2)
    fases = pd.DataFrame([{"Fase": f"{x['fase']}. {x['descripcion']}" if x["fase"] != "—" else x["descripcion"], "Avance_Pct": round(x["avance"] * 100, 1) if x.get("avance") is not None else None, "Meta_Vigente": x["meta_vigente"], "Costo_Mes": x.get("costo_mes"), "Costo_Real": x.get("costo_real"),
                           "Saldo": round(x["eac"] - (x.get("costo_real") or 0), 2), "Total_Proyectado": x["eac"], "Variacion": x["variacion"], "CPI": x.get("cpi")} for x in d["fases"] if x["proyecto"] == cod])
    total2, tp = {}, con_pendientes(t)
    for f, r, v, x, de in costos_detalle(tp, proyecto, fase_sub):
        if not x or x <= corte: total2[de] = total2.get(de, 0.0) + v
    origen = pd.DataFrame([{"Origen": o, "Mes_Actual": round(fte.get(o, [0, 0])[1], 2), "Acumulado": round(fte.get(o, [0, 0])[0], 2), "Por_Validar": round(total2.get(o, 0.0) - fte.get(o, [0, 0])[0], 2)} for o in FUENTES])
    mensual = pd.DataFrame([{"Mes": a_fecha(x["mes"]), "Tipo": x["tipo"], "Ganado": x["ganado"], "Costo": x["costo"], "Por_Registrar": x["por_registrar"], "Margen": x["margen"], "Margen_Pct": round(x["margen"] / x["ganado"] * 100, 1) if x["ganado"] > 1 else None, "Margen_Acum": x["margen_ac"],
                             **({"Venta": x["venta"], "Utilidad": x["utilidad"], "Utilidad_Pct": round(x["utilidad"] / x["venta"] * 100, 1) if x["venta"] > 1 else None, "Utilidad_Acum": x["utilidad_ac"]} if k.get("venta") else {})} for x in d.get("ro_mes", []) if x["proyecto"] == cod])
    return {"resumen": df, "fases": fases, "origen": origen, "mensual": mensual, "kpi": k, "traslado": sum(traslado_casa(t, proyecto).values())}

def que_falta(t, proyecto, tablero, corte=None):
    """Lo que una obra necesita para que su caja y su RO sean reales: qué hay, qué falta, quién lo da y dónde se registra.
    Estado: Listo, Revisar (se está usando un supuesto), Falta o Todavía no (la obra no empieza)."""
    corte, out = corte or hoy(), []
    def pon(sirve, dato, estado, detalle, quien, donde): out.append({"Dato": dato, "Estado": estado, "Detalle": detalle, "Sirve_Para": sirve, "Quien": quien, "Donde": donde})
    k = next((x for x in tablero["datos"]["kpis"] if x["nombre"].strip().lower() == str(proyecto).strip().lower()), {})
    if k.get("tiene_datos") != "Sí":
        pon("Caja y RO", "Presupuesto meta por subfase", "Falta", "Sin meta no hay con qué comparar el costo.", "PMO", "Cargar formatos SEM-PMO")
        return pd.DataFrame(out)
    s_, part, p = lambda v: f"S/ {v:,.0f}", del_proyecto(t.get("Partidas_Proyecto"), proyecto), parametros(t, proyecto)
    meta, prm = del_proyecto(t.get("Meta_Subfase"), proyecto), del_proyecto(t.get("Parametros_Obra"), proyecto)
    puestos = set(columna(prm, "Clave").astype(str).str.strip().str.upper()) if not prm.empty else set()
    ini, fin = ([x for x in (a_fecha(z) for z in columna(part, c)) if x] if not part.empty else [] for c in ("Inicio_LB", "Fin_LB"))
    ini, fin, avance = min(ini, default=None), max(fin, default=None), k.get("avance_real")
    tipo_fase, det, vio = dict(zip(meta["Fase"].astype(str), meta["Tipo"].astype(str).str.upper())), {}, [x for x in costos_detalle(t, proyecto, mapa_fases(t, proyecto)) if not x[3] or x[3] <= corte]
    for f, r, v, x, o in vio: det[o] = det.get(o, 0.0) + v
    empezo = avance is not None or bool(vio) or (ini is not None and ini <= corte)
    sin = "Falta" if empezo else "Todavía no"
    pon("Caja y RO", "Presupuesto meta por subfase", "Listo", f"{s_(k['meta_vigente'])} sin IGV.", "PMO", "Cargar formatos SEM-PMO")
    venta, _, _, de = venta_obra(t, proyecto, meta)
    if venta <= 0: pon("Caja y RO", "Venta de la obra", "Falta", "Sin venta no hay cobros en la caja; el RO solo mide el margen respecto a la meta.", "PMO", "Flujo de caja, Venta y plazos")
    elif de == "Presupuesto de venta": pon("Caja y RO", "Venta de la obra", "Listo", f"{s_(venta)} sin IGV, por subfase.", "PMO", "Cargar formatos SEM-PMO")
    else: pon("Caja y RO", "Venta de la obra", "Revisar", f"{s_(venta)} sin IGV, " + ("por el monto que configuraste" if de == "Monto de venta" else f"con {num(p['VENTA_MARGEN_PCT']):g} % de margen esperado") + ". Se reparte igual que la meta hasta tener la venta por subfase.", "PMO", "Flujo de caja, Venta y plazos")
    pon("Caja", "Plazo de cobro de la venta", "Listo" if "TRAMO1_DIAS" in puestos else "Revisar", f"Se cobra {texto_cobro(p)}." + ("" if "TRAMO1_DIAS" in puestos else " Es el valor inicial: confírmalo."), "PMO", "Flujo de caja, Venta y plazos")
    pon("Caja", "Plazos de pago", "Listo" if "DIAS_SC" in puestos else "Revisar", f"Materiales a {num(p['DIAS_MAT']):g} días, SC a {num(p['DIAS_SC']):g} y gastos generales a {num(p['DIAS_GG']):g}." + ("" if "DIAS_SC" in puestos else " Son los valores iniciales: confírmalos."), "PMO", "Flujo de caja, Venta y plazos")
    if not ini or not fin: pon("Caja y RO", "Fechas de la obra", "Falta", "Sin línea base no se puede proyectar.", "PMO", "Cargar formatos SEM-PMO")
    else:
        tarde = avance is None and (corte - ini).days > 14
        pon("Caja y RO", "Fechas de la obra", "Revisar" if tarde else "Listo", f"Línea base del {ini:%d/%m/%Y} al {fin:%d/%m/%Y}." + (" Ya debió empezar y no tiene avance: confirma la fecha real de inicio." if tarde else ""), "PMO", "Cargar formatos SEM-PMO")
    if avance is not None: pon("Caja y RO", "Avance ejecutado", "Listo", f"{avance * 100:.1f} % aprobado.", "Producción y Residencia", "Reporte de avance")
    else: pon("Caja y RO", "Avance ejecutado", sin, "Sin avance aprobado no hay margen del mes ni valorización por cobrar. Si la obra ya venía trabajando, se carga su avance acumulado." if empezo else f"La línea base empieza el {ini:%d/%m/%Y}.", "Producción y Residencia", "Reporte de avance")
    casa, pl = det.get(FUENTES[0], 0.0) + det.get(FUENTES[1], 0.0), solo_aprobados(del_proyecto(t.get("Planilla_Semanal"), proyecto))
    con_pl = not pl.empty and (columna(pl, "Tipo").map(norm) != "staff").any()
    pon("Caja y RO", "Mano de obra de casa", ("Listo" if con_pl else "Revisar") if casa > 0 else sin, f"{s_(casa)} aprobados" + ("." if con_pl else ", estimados con el costo por HH. Falta la planilla de la semana.") if casa > 0 else "Tareo faseado y planilla de cada semana. Si todo lo hacen los SC, no aplica.", "Producción y Administración", "Tareo faseado, Personal y planilla")
    cts = contratos_sc(t, proyecto); vig, m_sc = sum(c["Vigente"] for c in cts.values()), float((cnum(meta, "Meta_SC") + cnum(meta, "Cambio_SC")).sum())
    pon("Caja y RO", "Contratos de SC con precios", ("Listo" if vig >= m_sc * 0.5 else "Revisar") if vig > 0 else sin, (f"{len(cts)} {'contrato' if len(cts) == 1 else 'contratos'} por {s_(vig)}" if vig > 0 else "Ningún contrato registrado") + f". La meta de subcontratos es {s_(m_sc)}.", "Oficina Técnica", "Contratos de SC")
    if vig > 0:
        q = sum(ejecutado_sin_valorizar(t, proyecto, corte).values())
        pon("Caja y RO", "Valorizaciones de SC", "Revisar" if q > 1 else "Listo", f"{s_(q)} ejecutados que todavía no se valorizan: no están en el costo." if q > 1 else f"{s_(det.get(FUENTES[6], 0.0))} aprobados; nada pendiente.", "Oficina Técnica", "Valorizaciones de SC, Valorizar")
    mat, alm = sum(det.get(FUENTES[i], 0.0) for i in (3, 4, 5)), stock_mensual(t, proyecto, corte)
    pon("Caja y RO", "Materiales", "Listo" if mat > 0 else sin, f"{s_(mat)} usados en obra" + (f" y {s_(alm.iloc[-1]['Previsto'])} en almacén." if not alm.empty else ".") if mat > 0 else "Conteo inicial, ingresos con su costo, vales de salida y vaciados de concreto.", "Almacén", "Ingresos y salidas, Control de concreto")
    ci, m_ci = sum(v for f, _, v, *_ in vio if tipo_fase.get(f) == "CI"), float(sum((cnum(meta, f"Meta_{r}") + cnum(meta, f"Cambio_{r}"))[meta["Tipo"].astype(str).str.upper() == "CI"].sum() for r, _ in RECURSOS))
    pon("Caja y RO", "Gastos generales", "Listo" if ci > 0 else sin, f"{s_(ci)} registrados de {s_(m_ci)} de meta." if ci > 0 else f"La meta tiene {s_(m_ci)}: staff cada mes y, como compras directas, vigilancia, servicios, alquileres y seguros.", "Administración", "Planilla de staff, Requerimientos y Compras")
    suelto = sum(v for f, _, v, *_ in vio if f not in tipo_fase)
    if abs(suelto) > 1: pon("RO", "Costos sin fase", "Revisar", f"{s_(suelto)} no tienen fase del presupuesto: suman al total, pero no se comparan con ninguna meta.", "Oficina Técnica", "Resultado Operativo, Por fase")
    bajo, reg = tablero.get("costo_bajo", {}).get(k["nombre"], []), k.get("por_registrar") or 0.0
    if avance is not None:
        txt = ([f"{s_(reg)} ejecutados sin ningún costo; se cuentan a precio meta."] if reg > 1 else []) + (["Con costo muy por debajo de lo ejecutado: " + "; ".join(f"{r.lower()} de {f} ({s_(c)} de {s_(v)})" for f, r, c, v in bajo[:4]) + (f" y {len(bajo) - 4} más" if len(bajo) > 4 else "") + ". Confirma si es ahorro o falta registrar."] if bajo else [])
        pon("RO", "Costo de todo lo ejecutado", "Revisar" if txt else "Listo", " ".join(txt) or "Todo lo ejecutado tiene su costo.", "Residencia y Oficina Técnica", "Tareo, almacén, concreto y valorizaciones de SC")
    if tm := tablero.get("termino", {}).get(k["nombre"]):
        r_, im = tm["con_precio"] or 0.0, tm["imprevistos"]
        pon("RO", "Precio real de lo que falta", ("Listo" if r_ >= 0.7 else "Revisar") if empezo else "Todavía no", f"{r_ * 100:.0f} % de los {s_(tm['saldo_meta'])} que faltan gastar ya tiene contrato, precio de compra o gasto mensual. El resto se proyecta a precio meta." + (f" {len(tm['avisos'])} {'observación' if len(tm['avisos']) == 1 else 'observaciones'} por revisar en «Margen al término»." if tm["avisos"] else ""), "Oficina Técnica y Almacén", "Contratos de SC, Ingresos y salidas")
        pon("RO", "Imprevistos y riesgos", "Listo" if im["Pct"] > 0 or im["N"] else sin, f"{im['Pct']:g} % de lo que no tiene precio real y {im['N']} {'riesgo abierto' if im['N'] == 1 else 'riesgos abiertos'}: {s_(im['Total'])}." if im["Pct"] > 0 or im["N"] else "Sin un porcentaje ni riesgos anotados, el margen al término no guarda nada para lo que pueda pasar.", "PMO", "Resultado Operativo, Imprevistos y riesgos")
    espera = sum(v for *_, v, x, _ in costos_detalle(con_pendientes(t), proyecto, mapa_fases(t, proyecto)) if not x or x <= corte) - sum(det.values())
    if abs(espera) > 1: pon("Caja y RO", "Costos por validar", "Revisar", f"{s_(espera)} registrados que nadie aprobó todavía.", "Residencia y PMO", "Validación")
    mv = solo_aprobados(del_proyecto(t.get("Flujo_Movimientos"), proyecto)); ult = max((f for f in (columna(mv, "Fecha").map(a_fecha) if not mv.empty else []) if f and f <= corte), default=None)
    pon("Caja", "Pagos y cobros reales", ("Listo" if (corte - ult).days <= 45 else "Revisar") if ult else sin, f"Último movimiento: {ult:%d/%m/%Y}." if ult else "Los meses que pasaron se estiman con el costo aprobado y los plazos.", "PMO", "Flujo de caja, Registrar caja")
    ci_m = [a_fecha(x) for x in columna(del_proyecto(t.get("Cierres_Mensuales"), proyecto), "Cierre")] if not del_proyecto(t.get("Cierres_Mensuales"), proyecto).empty else []
    ult_c, toca = max((x for x in ci_m if x), default=None), _fin_mes(_im(corte) - 1)
    pon("RO", "Cierre mensual", "Listo" if ult_c and ult_c >= toca else sin, f"Último cierre: {ult_c:%d/%m/%Y}." if ult_c else "Guarda la foto de cada mes para ver cómo se mueve la proyección.", "PMO", "Inicio / Tablero")
    return pd.DataFrame(out)


# ---------------------------------------------------------------- oficina técnica: contratos y valorizaciones de SC, log de cambios y RFI
TIPOS_LOG = {"Adicional": "AD", "Deductivo": "DE", "Orden de cambio": "OC", "RFI": "RFI"}
ESTADO_CAMBIO = {"pendiente": "En evaluación", "observado": "Observado", "rechazado": "Rechazado", "anulado": "Anulado"}
DIAS_RFI = 7  # plazo de respuesta que se propone al registrar un RFI
COLS_VAL = ["Item", "Partida", "Etapa", "Unidad", "Contratado", "Ejecutado", "Ya_Valorizado", "A_Valorizar", "PU", "Peso_Pct", "Monto", "Por_Validar", "Subfase"]

PROPIA = "C-"  # así empieza el ítem de las partidas propias de un contrato

def _vivo(e): return str(e).strip().lower() in APROBADOS + ["pendiente", "observado"]

def precios_sc(t, proyecto):
    """{contrato normalizado: {item: {Metrado, PU, Previo, Unidad, Partida, Propia, Ppto, Por_Avance}}}
    Las partidas propias del SC llevan el ítem de su contrato con C- delante; Ppto es la del presupuesto a la que corresponden. Si las dos se miden en la misma unidad, lo ejecutado sale del avance (Por_Avance); si no, lo escribe Oficina Técnica al valorizar."""
    x, out, pp = del_proyecto(t.get("SC_Precios"), proyecto), {}, None
    for r in x.to_dict(orient="records") if not x.empty else []:
        i = str(r.get("Item") or "").strip()
        if not i: continue
        propia, ppto = i.startswith(PROPIA), _dato(r.get("Item_Ppto"))
        if propia and pp is None: pp = partidas_obra(t, proyecto)
        out.setdefault(norm(_dato(r.get("Contrato"))), {})[i] = {"Metrado": num(r.get("Metrado")), "PU": num(r.get("PU")), "Previo": num(r.get("Metrado_Previo")), "Unidad": _dato(r.get("Unidad")), "Partida": _dato(r.get("Partida")), "Propia": propia, "Ppto": ppto if propia else i, "Por_Avance": not propia or (ppto in pp and misma_unidad(r.get("Unidad"), pp[ppto]["Unidad"]))}
    return out

@una_vez()
def valorizaciones(t, proyecto):
    """Las valorizaciones registradas, con su detalle como lista."""
    x = del_proyecto(t.get("SC_Valorizaciones"), proyecto)
    if x.empty: return []
    out = []
    for (n, r), e in zip(x.to_dict(orient="index").items(), estado_validacion(x)):
        try: det = json.loads(r.get("Detalle") or "[]")
        except ValueError: det = []
        out.append({**r, "_Fila": n, "_Estado": e, "Numero": int(num(r.get("Numero"))), "Corte": a_fecha(r.get("Corte")), "Detalle": det, **{c: num(r.get(c)) for c in ("Bruto", "Amortizacion", "Materiales", "Otros", "Fondo", "IGV", "Neto")}})
    return sorted(out, key=lambda r: (norm(r.get("Contrato")), r["Numero"], r["_Fila"]))

@una_vez()
def contratos_sc(t, proyecto):
    """Un registro por contrato: su monto vigente y lo valorizado. Los de la app mandan sobre los del formato SC con el mismo código. {contrato normalizado: {...}}"""
    out, pre = {}, precios_sc(t, proyecto)
    f = del_proyecto(t.get("Contratos_SC"), proyecto)
    for r in f.to_dict(orient="records") if not f.empty else []:
        k = norm(_dato(r.get("Contrato")))
        if not k: continue
        c = out.setdefault(k, {"Contrato": _dato(r.get("Contrato")), "SC": _dato(r.get("Subcontratista")), "Alcance": _dato(r.get("Alcance")), "Paquete": _dato(r.get("Paquete")), "Fecha_Contrato": None, "Monto": 0.0, "Adelanto_Pct": 0.0, "Fondo_Pct": 0.0, "Previo": 0.0, "Estado": _dato(r.get("Estado")), "En_App": False})
        c["Monto"] += num(r.get("Vigente")); c["Previo"] += num(r.get("Valorizado"))
    a = del_proyecto(t.get("SC_Contratos"), proyecto)
    for r in a.to_dict(orient="records") if not a.empty else []:
        k = norm(_dato(r.get("Contrato")))
        if k: out[k] = {"Contrato": _dato(r.get("Contrato")), "SC": _dato(r.get("Subcontratista")), "Alcance": _dato(r.get("Alcance")), "Paquete": _dato(r.get("Paquete")), "Fecha_Contrato": a_fecha(r.get("Fecha_Contrato")), "Monto": num(r.get("Monto")), "Adelanto_Pct": num(r.get("Adelanto_Pct")), "Fondo_Pct": num(r.get("Fondo_Pct")), "Fondo_Sin_IGV": norm(_dato(r.get("Fondo_Base"))) == "sin_igv", "Previo": num(r.get("Valorizado_Previo")), "Estado": _dato(r.get("Estado")) or "Vigente", "En_App": True}
    lg, vs, con_igv = log_ot(t, proyecto), valorizaciones(t, proyecto), 1 + num(parametros(t, proyecto)["IGV_PCT"]) / 100
    for k, c in out.items():
        c["Partidas"] = pre.get(k, {}); c["Suma_Partidas"] = round(sum(p["Metrado"] * p["PU"] for p in c["Partidas"].values()), 2)
        if c["Monto"] <= 0: c["Monto"] = c["Suma_Partidas"]
        c["Previo_Partidas"] = round(sum(p["Previo"] * p["PU"] for p in c["Partidas"].values()), 2)
        if c["Previo"] <= 0: c["Previo"] = c["Previo_Partidas"]
        for clave, tipo in (("Adicionales", "Adicional"), ("Deductivos", "Deductivo")): c[clave] = round(sum(r["Monto"] for r in lg if r["Tipo"] == tipo and r["Estado"] == "Aprobado" and norm(r["Contrato"]) == k), 2)
        c["Vigente"] = round(c["Monto"] + c["Adicionales"] - c["Deductivos"], 2)
        ap, pd_ = [[v for v in vs if norm(v.get("Contrato")) == k and f_(v["_Estado"].lower())] for f_ in (lambda e: e in APROBADOS, lambda e: e in ("pendiente", "observado"))]
        prev_am = min(c["Previo"], c["Monto"]) * c["Adelanto_Pct"] / 100; prev_fo = c["Fondo_Previo"] = (c["Previo"] if c.get("Fondo_Sin_IGV") else (c["Previo"] - prev_am) * con_igv) * c["Fondo_Pct"] / 100  # el fondo se retiene sobre lo facturado, con IGV, salvo que el contrato diga sin IGV
        c.update(Valorizado=round(c["Previo"] + sum(v["Bruto"] for v in ap), 2), Por_Aprobar=round(sum(v["Bruto"] for v in pd_), 2), Adelanto=round(c["Monto"] * c["Adelanto_Pct"] / 100, 2),
                 Amortizado=round(prev_am + sum(v["Amortizacion"] for v in ap + pd_), 2), Fondo_Retenido=round(prev_fo + sum(v["Fondo"] for v in ap), 2), Neto=round(sum(v["Neto"] for v in ap), 2), N_Val=len(ap), Ultimo_Corte=max((v["Corte"] for v in ap + pd_ if v["Corte"]), default=None))
        c["Saldo"] = round(c["Vigente"] - c["Valorizado"], 2); c["Avance_Pct"] = round(c["Valorizado"] / c["Vigente"] * 100, 1) if c["Vigente"] > 0 else 0.0
        c["Por_Amortizar"] = max(0.0, round(c["Adelanto"] - c["Amortizado"], 2))
    return dict(sorted(out.items(), key=lambda q: (norm(q[1]["SC"]), q[0])))

def siguiente_contrato(t, proyecto):
    n = [int(m[1]) for m in (re.match(r"^SC-(\d+)$", c["Contrato"].upper()) for c in contratos_sc(t, proyecto).values()) if m]
    return f"SC-{max(n, default=0) + 1:03d}"

def _ya_valorizado(t, proyecto, k, sin_fila=None):
    """Metrado que ya entró en alguna valorización del contrato, contando las que esperan aprobación. {(item, etapa): metrado}"""
    x = {}
    for v in valorizaciones(t, proyecto):
        if norm(v.get("Contrato")) != k or not _vivo(v["_Estado"]) or v["_Fila"] == sin_fila: continue
        for d in v["Detalle"]: q = (str(d.get("i")), norm(d.get("e") or "")); x[q] = x.get(q, 0.0) + num(d.get("m"))
    return x

def _base_val(t, proyecto, corte): return contratos_sc(t, proyecto), resumen_sc(t, proyecto, corte)[0], nombres_partidas(t, proyecto), partidas_obra(t, proyecto), log_ot(t, proyecto)

def lineas_valorizar(t, proyecto, contrato, corte=None, sin_fila=None, base=None):
    """Lo que toca valorizar de un contrato: lo aprobado en el avance a nombre de ese SC, menos lo que ya se valorizó. Así, un avance que se aprueba tarde entra en la siguiente.
    Los adicionales aprobados van en su propio renglón y se valorizan por parte (0.5 = la mitad). Devuelve (renglones, partidas que ejecutó sin precio en ningún contrato suyo)."""
    todos, r, noms, pp, lg = base or _base_val(t, proyecto, corte or hoy())
    k, filas = norm(contrato), []; c = todos.get(k)
    if not c: return pd.DataFrame(columns=COLS_VAL), []
    ya = _ya_valorizado(t, proyecto, k, sin_fila)
    suyo = [] if r.empty else [x for x in r.to_dict(orient="records") if norm(x["SC"]) == norm(c["SC"])]
    con_precio = {i for d in todos.values() if norm(d["SC"]) == norm(c["SC"]) for p in d["Partidas"].values() if p["PU"] > 0 for i in [p["Ppto"]]}
    vistos, antes = set(), {i: p["Previo"] for i, p in c["Partidas"].items() if p["Previo"] > 0}
    for x in suyo:
        i, q = x["Item"], (x["Item"], norm(x["Etapa"]))
        if i not in c["Partidas"] or c["Partidas"][i]["PU"] <= 0: continue
        p, h, w = c["Partidas"][i], ya.get(q, 0.0), x["Peso_Pct"] / 100; vistos.add(q)
        if antes.get(i, 0) > 0 and w > 0:  # lo valorizado antes de usar la app se descuenta del avance, en orden de etapas, hasta agotarlo
            usa = min(max(0.0, x["Acumulado"] - h), antes[i] / w); antes[i] -= usa * w; h += usa
        toca = max(0.0, round(x["Acumulado"] - h, 4))
        filas.append({"Item": i, "Partida": x["Partida"], "Etapa": x["Etapa"], "Unidad": x["Unidad"], "Contratado": p["Metrado"], "Ejecutado": x["Acumulado"], "Ya_Valorizado": round(h, 4), "A_Valorizar": toca, "PU": p["PU"], "Peso_Pct": x["Peso_Pct"], "Monto": round(toca * p["PU"] * x["Peso_Pct"] / 100, 2), "Por_Validar": x["Por_Validar"], "Subfase": pp.get(i, {}).get("Subfase", "")})
    for i, p in c["Partidas"].items():  # las propias del SC van en un solo renglón
        if not p["Propia"] or p["PU"] <= 0: continue
        h, ej, pv = ya.get((i, ""), 0.0), None, 0.0; vistos.add((i, ""))
        if p["Por_Avance"]:
            ej = round(sum(x["Acumulado"] * x["Peso_Pct"] / 100 for x in suyo if x["Item"] == p["Ppto"]), 4); pv = round(sum(x["Por_Validar"] * x["Peso_Pct"] / 100 for x in suyo if x["Item"] == p["Ppto"]), 4)
        h += p["Previo"]; toca = max(0.0, round(min(ej or 0.0, p["Metrado"] or math.inf) - h, 4))
        filas.append({"Item": i, "Partida": p["Partida"], "Etapa": "", "Unidad": p["Unidad"], "Contratado": p["Metrado"], "Ejecutado": ej, "Ya_Valorizado": round(h, 4), "A_Valorizar": toca, "PU": p["PU"], "Peso_Pct": 100.0, "Monto": round(toca * p["PU"], 2), "Por_Validar": pv, "Subfase": pp.get(p["Ppto"], {}).get("Subfase", "")})
    for (i, e), h in ya.items():  # lo ya valorizado cuyo avance dejó de estar aprobado sigue a la vista
        if (i, e) in vistos or i not in c["Partidas"]: continue
        p = c["Partidas"][i]; filas.append({"Item": i, "Partida": noms.get(i, p["Partida"]), "Etapa": e, "Unidad": p["Unidad"], "Contratado": p["Metrado"], "Ejecutado": 0.0, "Ya_Valorizado": round(h, 4), "A_Valorizar": 0.0, "PU": p["PU"], "Peso_Pct": 100.0, "Monto": 0.0, "Por_Validar": 0.0, "Subfase": pp.get(p["Ppto"], {}).get("Subfase", "")})
    filas.sort(key=lambda x: (x["Item"].startswith(PROPIA), orden_item(x["Item"])))
    for a in lg:
        if a["Tipo"] == "Adicional" and a["Estado"] == "Aprobado" and norm(a["Contrato"]) == k and a["Monto"] > 0:
            filas.append({"Item": a["Numero"], "Partida": f"Adicional: {a['Asunto']}", "Etapa": "", "Unidad": "glb", "Contratado": 1.0, "Ejecutado": None, "Ya_Valorizado": round(ya.get((a["Numero"], ""), 0.0), 4), "A_Valorizar": 0.0, "PU": a["Monto"], "Peso_Pct": 100.0, "Monto": 0.0, "Por_Validar": 0.0, "Subfase": a["Subfase"]})
    sin = sorted({x["Item"] for x in suyo if x["Item"] not in con_precio}, key=orden_item)
    return pd.DataFrame(filas, columns=COLS_VAL), [f"{i} {noms.get(i, '')}".strip() for i in sin]

def avisos_previo(c, lineas):
    """Avisos cuando lo valorizado antes de usar la app no cuadra con lo registrado: así no se paga dos veces ni se descuenta de más."""
    if c["Previo"] > 0 and c["Previo_Partidas"] <= 0: return [f"Este contrato tiene S/ {c['Previo']:,.2f} valorizados antes de usar la app, pero no dice en qué partidas. Pon ese metrado en «Contratos de SC», en la columna «Ya valorizado antes», para no valorizarlo otra vez."]
    ej, out = {}, []
    for x in lineas.to_dict(orient="records"):
        if x["Ejecutado"] == x["Ejecutado"]: ej[x["Item"]] = ej.get(x["Item"], 0.0) + num(x["Ejecutado"]) * x["Peso_Pct"] / 100
    for i, p in c["Partidas"].items():
        if p["Por_Avance"] and p["Previo"] > ej.get(i, 0.0) + 0.01: out.append(f"{i} {p['Partida']}: se valorizaron {cant(p['Previo'])} {p['Unidad']} antes de la app y el avance registrado a nombre de {c['SC']} es {cant(ej.get(i, 0.0))}. Falta registrar el avance anterior.")
    return out

def avisos_compartidas(c, lineas):
    """Avisa cuando varias partidas propias del SC se miden con el mismo avance del presupuesto: si son tramos distintos y no trabajos distintos, se valorizaría dos veces lo mismo."""
    grupos, hay = {}, {x["Item"] for x in lineas.to_dict(orient="records") if x["A_Valorizar"] > 0}
    for i, p in c["Partidas"].items():
        if p["Propia"] and p["Por_Avance"] and p["PU"] > 0 and i in hay: grupos.setdefault(p["Ppto"], []).append(p["Partida"])
    return [f"{' · '.join(x[:4])}{'…' if len(x) > 4 else ''}: las {len(x)} toman el mismo avance, el de la partida {k}. Si cada una es un tramo distinto, corrige lo que toca a cada una." for k, x in grupos.items() if len(x) > 1]

def material_por_descontar(t, proyecto, sc, corte=None):
    """Valor del material que se le entregó con «se le descuenta», menos lo que ya se descontó en sus valorizaciones."""
    e = entregas_sc(t, proyecto, corte)
    total = 0.0 if e.empty else e.loc[[norm(x) == norm(sc) for x in e["SC"]], "Monto_Descontar"].sum()
    return round(max(0.0, total - sum(v["Materiales"] for v in valorizaciones(t, proyecto) if norm(v.get("Subcontratista")) == norm(sc) and _vivo(v["_Estado"]))), 2)

def descuento_pendiente(t, proyecto, corte=None, solo=None):
    """Material entregado para descontar que todavía no se descontó, de todos los SC o de los que se pidan."""
    e = entregas_sc(t, proyecto, corte)
    return 0.0 if e.empty else round(sum(material_por_descontar(t, proyecto, s, corte) for s in {norm(x): x for x in e["SC"]}.values() if solo is None or s in solo), 2)

def tope_valorizar(f, propia):
    """Hasta cuánto se puede valorizar un renglón y si lo que manda es el contrato, no el avance. Del presupuesto: lo aprobado en el avance. Adicional: 1. Propia del SC: lo contratado, o sin tope si va a precio unitario; puede adelantarse al reporte de campo, porque al aprobarse suma ella misma al avance. Es menos lo ya valorizado."""
    if propia: return (num(f["Contratado"]) or math.inf) - num(f.get("Ya_Valorizado")), True
    sin_avance = f.get("Ejecutado") is None or f["Ejecutado"] != f["Ejecutado"]
    return (1.0 if sin_avance else num(f["Ejecutado"])) - num(f.get("Ya_Valorizado")), sin_avance

def avisos_adelanto(t, proyecto, contrato, c, lineas):
    """Lo que con esta valorización pasa de lo que campo reportó de ese SC. No es un error: al aprobarla, la diferencia suma al avance de la partida del presupuesto. lineas = renglones con lo que se valoriza en A_Valorizar."""
    g, factor = {}, suma_avance(t, proyecto)
    for f in lineas:
        p, ej, w = c["Partidas"].get(f["Item"], {}), f.get("Ejecutado"), factor.get((norm(contrato), f["Item"]))
        if p.get("Propia") and w and w[0] == "metrado" and ej is not None and ej == ej: a = g.setdefault(p["Ppto"], [0.0, num(ej), 0.0, f["Unidad"]]); a[0] += (num(f["Ya_Valorizado"]) + num(f["A_Valorizar"])) * w[1]; a[2] += num(f["A_Valorizar"])
    x = [f"{i}, van {cant(m)} {u} valorizados y campo reportó {cant(ej)}" for i, (m, ej, hoy_, u) in g.items() if hoy_ > 0 and m > ej + 1e-6]
    return [f"Partida {'; '.join(x)}. Al aprobar esta valorización, la diferencia suma al avance de la obra."] if x else []

def calcular_valorizacion(c, bruto, materiales=0.0, otros=0.0, igv=18.0):
    """La cuenta del formato SC-001: del bruto salen el adelanto, el material y otros descuentos; sobre eso va el IGV, y del total a facturar, con IGV, se retiene el fondo de garantía. Si el contrato lo pide sin IGV, se retiene sobre lo valorizado."""
    bruto = round(bruto, 2); am = round(min(bruto * c["Adelanto_Pct"] / 100, c["Por_Amortizar"]), 2)
    base = round(bruto - am - materiales - otros, 2); ig = round(base * igv / 100, 2); fo = round((bruto if c.get("Fondo_Sin_IGV") else base + ig) * c["Fondo_Pct"] / 100, 2)
    return {"Bruto": bruto, "Amortizacion": am, "Materiales": round(materiales, 2), "Otros": round(otros, 2), "Base": base, "IGV": ig, "Fondo": fo, "Neto": round(base + ig - fo, 2)}

def armar_valorizacion(t, proyecto, contrato, corte, filas, materiales=0.0, otros=0.0, motivo="", comentario=""):
    """filas: los renglones de lineas_valorizar con lo que se decidió valorizar. Devuelve (registro, errores, avisos)."""
    k, err, avi = norm(contrato), [], []
    c, vs = contratos_sc(t, proyecto).get(k), [v for v in valorizaciones(t, proyecto) if norm(v.get("Contrato")) == k and _vivo(v["_Estado"])]
    if not c: return None, ["Elige el contrato."], []
    abierta = next((v for v in vs if v["_Estado"].lower() not in APROBADOS), None)
    if abierta: err.append(f"La valorización N° {abierta['Numero']} de este contrato todavía está {abierta['_Estado'].lower()}. Primero se cierra esa.")
    if c["Ultimo_Corte"] and corte < c["Ultimo_Corte"]: err.append(f"El corte no puede ser anterior al de la última valorización ({c['Ultimo_Corte']:%d/%m/%Y}).")
    det, bruto = [], 0.0
    for f in filas:
        m, ya, nom = round(num(f.get("A_Valorizar")), 4), num(f.get("Ya_Valorizado")), f"{f['Item']} {f['Partida']}" + (f" · {f['Etapa']}" if f.get("Etapa") else "")
        if m < 0: err.append(f"{nom}: el metrado no puede ser negativo."); continue
        if m == 0: continue
        propia = f["Item"] in c["Partidas"] and c["Partidas"][f["Item"]]["Propia"]; tope, manda_ct = tope_valorizar(f, propia)
        if m > tope + 1e-6: err.append(f"{nom}: quieres valorizar {cant(m)} y " + (f"solo hay {cant(max(tope, 0))} {f['Unidad']} aprobados sin valorizar." if not manda_ct else f"del contrato solo quedan {cant(max(tope, 0))} {f['Unidad']}. Si es un mayor metrado, regístralo como adicional." if propia else f"del adicional solo queda {cant(max(tope, 0))} de 1.")); continue
        if propia and tope == math.inf: avi.append(f"{nom}: es a precio unitario y el contrato no fija su metrado. Estos {cant(m)} {f['Unidad']} los confirma el Residente con su conformidad.")
        if not propia and not manda_ct and num(f["Contratado"]) > 0 and ya + m > num(f["Contratado"]) * 1.0001: avi.append(f"{nom}: con esta se llega a {cant(ya + m)} de {cant(f['Contratado'])} {f['Unidad']} contratados. Si es un mayor metrado, regístralo como adicional.")
        mo = round(m * num(f["PU"]) * num(f["Peso_Pct"]) / 100, 2); bruto += mo
        det.append({"i": f["Item"], "p": f["Partida"], "e": f.get("Etapa") or "", "u": f["Unidad"], "m": m, "pu": num(f["PU"]), "w": num(f["Peso_Pct"]), "a": round(ya, 4), "s": f.get("Subfase") or "", "t": mo})
    if not det and not err: err.append("No hay nada por valorizar a esa fecha.")
    if materiales < 0 or otros < 0: err.append("Los descuentos se escriben en positivo.")
    if otros > 0 and not _dato(motivo): err.append("Escribe el motivo de los otros descuentos.")
    disp = material_por_descontar(t, proyecto, c["SC"], corte)
    if materiales > disp + 0.01: err.append(f"El material por descontar a esa fecha es S/ {disp:,.2f}.")
    q = calcular_valorizacion(c, bruto, materiales, otros, num(parametros(t, proyecto)["IGV_PCT"]))
    if not err and q["Neto"] < 0: err.append(f"Los descuentos superan lo valorizado (el neto sale S/ {q['Neto']:,.2f}). Descuenta una parte y deja el resto para la siguiente.")
    if err: return None, err, []
    if c["Vigente"] > 0 and c["Valorizado"] + q["Bruto"] > c["Vigente"] * 1.0001: avi.append(f"Con esta se llega a S/ {c['Valorizado'] + q['Bruto']:,.2f} y el contrato vigente es S/ {c['Vigente']:,.2f}. Falta aprobar un adicional o revisar el metrado.")
    avi += avisos_adelanto(t, proyecto, contrato, c, filas)
    if disp - materiales > 0.01: avi.append(f"Quedan S/ {disp - materiales:,.2f} de material por descontarle en la siguiente.")
    n = max([v["Numero"] for v in vs], default=0) + 1
    return {"Fecha": str(hoy()), "Proyecto": proyecto, "Contrato": c["Contrato"], "Subcontratista": c["SC"], "Numero": n, "Corte": str(corte), **{x: q[x] for x in ("Bruto", "Amortizacion", "Materiales", "Otros", "Fondo", "IGV", "Neto")}, "Motivo_Otros": _dato(motivo), "Detalle": json.dumps(det, ensure_ascii=False, separators=(",", ":")), "Comentario": _dato(comentario)}, [], avi

def revisar_valorizacion(t, r):
    """Avisos para quien la aprueba: compara la valorización con el avance aprobado hoy y con el contrato."""
    p, out = r.get("Proyecto"), []
    v = next((x for x in valorizaciones(t, p) if str(x.get("Id_Registro")) == str(r.get("Id_Registro"))), None); c = contratos_sc(t, p).get(norm(r.get("Contrato")))
    if not v: return []
    if not c: return [f"El contrato {r.get('Contrato')} ya no está en la lista."]
    ej = {(x["Item"], norm(x["Etapa"] or "")): x for x in lineas_valorizar(t, p, r.get("Contrato"), v["Corte"], v["_Fila"])[0].to_dict(orient="records")}
    for d in v["Detalle"]:
        x = ej.get((d["i"], norm(d.get("e") or "")))
        if x is None: out.append(f"{d['i']} {d['p']}: hoy no tiene avance aprobado de ese SC."); continue
        propia = d["i"] in c["Partidas"] and c["Partidas"][d["i"]]["Propia"]; tope, manda_ct = tope_valorizar(x, propia)
        if num(d["m"]) > tope + 1e-6: out.append(f"{d['i']} {d['p']}: valoriza {cant(d['m'])} y hoy hay {cant(max(tope, 0))} {'por valorizar en el contrato' if manda_ct else 'aprobados sin valorizar'}.")
        elif propia and tope == math.inf: out.append(f"{d['i']} {d['p']}: son {cant(d['m'])} {d['u']} a precio unitario, sin metrado en el contrato.")
        if x["Contratado"] > 0 and x["Ya_Valorizado"] + num(d["m"]) > x["Contratado"] * 1.0001: out.append(f"{d['i']} {d['p']}: pasa el metrado del contrato ({cant(x['Ya_Valorizado'] + num(d['m']))} de {cant(x['Contratado'])} {d['u']}).")
    out += avisos_adelanto(t, p, r.get("Contrato"), c, [{**x, "A_Valorizar": sum(num(d["m"]) for d in v["Detalle"] if d["i"] == i)} for (i, _), x in ej.items()])
    if c["Vigente"] > 0 and c["Valorizado"] + v["Bruto"] > c["Vigente"] * 1.0001: out.append(f"Con ella se llega a S/ {c['Valorizado'] + v['Bruto']:,.2f} y el contrato vigente es S/ {c['Vigente']:,.2f}.")
    if (q := material_por_descontar(t, p, c["SC"], v["Corte"])) > 0.01: out.append(f"Todavía hay S/ {q:,.2f} de material por descontarle que no entró en esta.")
    return out

def ejecutado_sin_valorizar(t, proyecto, corte=None):
    """{contrato normalizado: S/ del avance aprobado que todavía no entró en ninguna valorización}"""
    b = _base_val(t, proyecto, corte or hoy())
    return {k: round(lineas_valorizar(t, proyecto, k, corte, base=b)[0]["Monto"].sum(), 2) if c["Partidas"] else 0.0 for k, c in b[0].items()}

def revisar_contrato(t, proyecto, cab, filas, clave=None):
    """cab: Contrato, SC, Monto... filas: Item (la partida del presupuesto), Metrado, PU, Previo; si es una partida propia del SC, además Desc, Unidad y Cod. clave = el contrato que se está editando. Devuelve (partidas limpias, errores, avisos)."""
    err, avi, out, pp, noms, todos = [], [], {}, {r["Item"]: r for r in avance_partidas(t, proyecto).to_dict(orient="records")}, nombres_partidas(t, proyecto), contratos_sc(t, proyecto)
    if not _dato(cab.get("Contrato")): err.append("Escribe el código del contrato.")
    elif norm(cab["Contrato"]) in todos and norm(cab["Contrato"]) != norm(clave): err.append(f"El contrato {cab['Contrato']} ya existe.")
    if not _dato(cab.get("SC")): err.append("Elige o escribe el subcontratista.")
    sin_enlace, puestos = [], {_dato(f.get("Cod")).upper() for f in filas if _dato(f.get("Desc"))}
    for n, f in _lineas(filas, ("Item", "Metrado", "PU", "Desc")):
        i, desc = _dato(f.get("Item")), _dato(f.get("Desc"))
        if desc:  # partida propia del SC: puede ir a precio unitario (metrado 0) o incluida en otra (P.U. 0)
            m, pu, cod = num(f.get("Metrado")), num(f.get("PU")), re.sub(r"\s+", "", _dato(f.get("Cod"))).upper()
            if not cod or PROPIA + cod in out: cod = str(next(x for x in range(1, 9999) if str(x) not in puestos and f"{PROPIA}{x}" not in out))
            if not _dato(f.get("Unidad")): err.append(f"{desc}: escribe la unidad."); continue
            if m < 0 or pu < 0 or (m == 0 and pu == 0): err.append(f"{desc}: escribe el metrado o el P.U. del contrato."); continue
            if num(f.get("Previo")) < 0 or (m > 0 and num(f.get("Previo")) > m * 1.0001): err.append(f"{desc}: lo ya valorizado antes no puede ser mayor que el metrado contratado."); continue
            if i not in pp and pp: sin_enlace.append(desc)
            out[PROPIA + cod] = {"Item": PROPIA + cod, "Partida": desc, "Unidad": _dato(f["Unidad"]), "Metrado": m, "PU": pu, "Metrado_Previo": num(f.get("Previo")) or "", "Item_Ppto": i if i in pp else ""}
            continue
        if i not in pp: err.append(f"Fila {n}: elige la partida."); continue
        if i in out: err.append(f"{i} {noms.get(i, '')}: está repetida."); continue
        if num(f.get("PU")) <= 0 or num(f.get("Metrado")) <= 0: err.append(f"{i} {noms.get(i, '')}: escribe el metrado y el P.U. del contrato."); continue
        if not 0 <= num(f.get("Previo")) <= num(f["Metrado"]) * 1.0001: err.append(f"{i} {noms.get(i, '')}: lo ya valorizado antes no puede ser mayor que el metrado contratado."); continue
        out[i] = {"Item": i, "Partida": noms.get(i, ""), "Unidad": pp[i]["Unidad"], "Metrado": num(f["Metrado"]), "PU": num(f["PU"]), "Metrado_Previo": num(f.get("Previo")) or "", "Item_Ppto": ""}
        otro = next((c["Contrato"] for k, c in todos.items() if k != norm(clave or cab.get("Contrato")) and norm(c["SC"]) == norm(cab.get("SC")) and i in c["Partidas"]), None)
        if otro: err.append(f"{i} {noms.get(i, '')}: ya está en el contrato {otro} del mismo SC. Así no se sabría en cuál valorizarla.")
    if sin_enlace: err.append(f"Falta elegir la partida del presupuesto en {len(sin_enlace)}: {'; '.join(sin_enlace[:4])}{'…' if len(sin_enlace) > 4 else ''}. Con ella su costo entra al RO en la fase que corresponde.")
    enlaces = {x["Item_Ppto"] for x in out.values() if x["Item_Ppto"]}
    if (doble := sorted(enlaces & set(out), key=orden_item)): avi.append(f"{', '.join(doble)} está como partida del presupuesto y también enlazada a una propia del SC: revisa que no se valorice dos veces.")
    if (otros := sorted({c["Contrato"] for k, c in todos.items() if k != norm(clave or cab.get("Contrato")) and norm(c["SC"]) == norm(cab.get("SC")) for p in c["Partidas"].values() if p["Ppto"] in enlaces})): avi.append(f"El contrato {', '.join(otros)} del mismo SC usa las mismas partidas del presupuesto: al valorizar, revisa que el avance no se cuente en los dos.")
    suma, monto = sum(x["Metrado"] * x["PU"] for x in out.values()), num(cab.get("Monto"))
    if not out and monto <= 0 and not err: err.append("Pon las partidas con su P.U. o el monto del contrato.")
    if out and monto > 0 and abs(suma - monto) > max(1.0, monto * 0.001): avi.append(f"Las partidas suman S/ {suma:,.2f} y el contrato dice S/ {monto:,.2f}.")
    usados = {i for i, _ in _ya_valorizado(t, proyecto, norm(clave))} if clave else set()
    if (falta := [i for i in usados if i not in out and (i in pp or i.startswith(PROPIA))]): err.append(f"No se pueden quitar partidas que ya se valorizaron: {', '.join(sorted(falta, key=orden_item))}.")
    if clave and usados: avi.append("El P.U. nuevo vale para las siguientes valorizaciones; las registradas no cambian.")
    return list(out.values()), err, avi

# Unidades que se escriben distinto y son la misma.
_UND = {x: k for k, v in {"m": "ml mts mt metro metros m_l", "m2": "mt2 metro_cuadrado metros_cuadrados", "m3": "mt3 metro_cubico metros_cubicos", "pto": "ptos punto puntos", "und": "un u unid unidad unidades pza pzas pieza piezas pz", "glb": "gl global gbl est estimado", "vje": "viaje viajes vjes", "vez": "veces", "h": "hr hrs hora horas hm hh", "dia": "dias d", "mes": "meses", "kg": "kgs kilo kilos", "tn": "ton t tm tonelada toneladas", "bol": "bls bolsa bolsas", "gln": "gal galon galones"}.items() for x in v.split()}

def misma_unidad(a, b):
    a, b = (_UND.get(x, x) for x in (_rotulo(a), _rotulo(b)))
    return bool(a) and a == b

def _rotulo(v): return _rotulo_txt("" if v is None else str(v))

@lru_cache(maxsize=20000)
def _rotulo_txt(v): return re.sub(r"_*\+_*", "+", re.sub(r"[^a-z0-9+]+", "_", norm(v))).strip("_")

def _celda_num(v):
    """El número de una celda, o None si no tiene. Acepta «S/ 1,200.50»."""
    if v is None or isinstance(v, bool): return None
    if isinstance(v, (int, float)): return None if v != v else float(v)
    t = re.sub(r"(?i)s/\.?|us\$|\$|\s", "", str(v)).replace(",", "")
    return float(t) if re.fullmatch(r"-?\d+(\.\d+)?", t) else None

def _tipo_titulo(s):
    """Qué columna es, por su título: Cod, Desc, Unidad, Metrado, PU, Parcial, Parte (mano de obra o material) o Meta."""
    if not s or len(s) > 70: return ""
    p = s.split("_")
    if re.match(r"(metrado|metr|cantidad|cant)(_|$)", s): return "Metrado"
    if "meta" in p: return "Meta"
    if re.match(r"(p_?u|c_?u)(_|$)", s) or re.search(r"(^|_)unit(ario|_|$)", s) and s != "unit": return "PU"
    if re.match(r"(parcial|sub_?total|importe|monto|total)(_|$)", s) or re.match(r"(precio|costo|valor)_(total|parcial)", s): return "Parcial"
    if re.match(r"(precio|costo|tarifa)(_|$)", s): return "PU"
    if re.match(r"(und|unid|unidad|unidades|um|u_m|u|uni)(_|$)", s): return "Unidad"
    if re.match(r"(descripcion|partidas?|actividad(es)?|concepto|detalle|especificacion|trabajos?|servicios?)(_|$)", s): return "Desc"
    if re.match(r"(items?|it|n|no|nro|num|numero|cod|codigo)$", s) or s.startswith("item_"): return "Cod"
    return "Parte" if s in ("mo+eq", "mo", "mat", "eq", "mano_de_obra", "materiales", "material", "equipos", "equipo") else ""

def _titulos(f):
    """Busca los títulos de la tabla, en una fila o en dos (PRESUPUESTO arriba; Metrado, P.U. y Parcial abajo). Devuelve (primera fila de datos, {tipo: columna}, columnas de mano de obra y material, texto del título del precio) o None."""
    mejor = None
    for n in range(min(60, len(f))):
        arr, sig = [_rotulo(c) for c in f[n]], f[n + 1] if n + 1 < len(f) else []
        if sum(bool(_tipo_titulo(x)) for x in arr) < 2: continue
        aba = [_rotulo(c) for c in sig]
        dos = any(_tipo_titulo(x) for x in aba) and not any(isinstance(c, (int, float)) and not isinstance(c, bool) for c in sig)
        col, partes, grupo, tot = {}, [], "", None
        for j, a in enumerate(arr):
            b = aba[j] if dos and j < len(aba) else ""
            grupo = a or grupo
            if b and _tipo_titulo(grupo) == "PU":
                if _tipo_titulo(b) == "Parte": partes.append(j)
                elif b.startswith("total") and tot is None: tot = j
                else: col.setdefault("PU", j)
                continue
            q = _tipo_titulo(b) or _tipo_titulo(a)
            if q == "Parte": partes.append(j)
            elif q == "Desc" and "Desc" in col and a.startswith("descripcion"): col.setdefault("Cod", col["Desc"]); col["Desc"] = j
            elif q: col.setdefault(q, j)
        if tot is not None: col["PU"] = tot
        if "Desc" not in col or not ({"PU", "Parcial"} & set(col) or partes): continue
        punto = len({"Cod", "Desc", "Unidad", "Metrado", "PU", "Parcial"} & set(col))
        if mejor is None or punto > mejor[0]:
            j = col.get("PU", col.get("Parcial")); mejor = (punto, n + 1 + dos, col, partes, " ".join(_t(x[j]) for x in ((f[n], sig) if dos else (f[n],)) if j is not None and j < len(x)))
    return mejor[1:] if mejor else None

_COMUNES = set("de del la las el los y e en con para por a o un una al sin segun inc inclu movil desmo sumin insta equip traba servi prueb ensay stan stand mano obra obras total calif".split())

def _raices(s): return {w[:5] for w in re.split(r"[^a-z]+", norm(s)) if len(w) > 2 and w not in _COMUNES} - _COMUNES

def _sugerir(lineas, partidas, detalle):
    """Propone a qué partida del presupuesto corresponde cada partida propia del SC, por las palabras que comparten. Las genéricas (movilización, ensayos) y las menores que apenas se parecen a otra siguen a la partida principal del contrato."""
    voc = {i: _raices(f"{p.get('Partida')} {p.get('Nombre')}") for i, p in partidas.items()}
    for r in detalle:
        if (i := str(r.get("Item") or "").strip()) in voc: voc[i] |= _raices(r.get("Partida"))
    veces = {}
    for v in voc.values():
        for w in v: veces[w] = veces.get(w, 0) + 1
    peso = lambda w: math.log(1 + len(voc) / veces[w]) if w in veces else math.log(1 + len(voc)) / 2
    peso_sc, vale, comun, total = {}, lambda x: x["Metrado"] * x["PU"], {}, sum(x["Metrado"] * x["PU"] for x in lineas)
    for n, x in enumerate(lineas):
        s = _raices(x["Desc"]); tot = sum(map(peso, s))
        if tot <= 0: continue
        punto, i = max(((sum(peso(w) for w in s & v) / tot + (0.1 if misma_unidad(x["Unidad"], partidas[i].get("Unidad")) else 0) + 0.05 * len(s & v) / max(1, len(v)), i) for i, v in voc.items()), default=(0, None))
        if i and punto >= 0.3: x["Item"] = i; comun[n] = (punto, len(s & voc[i])); peso_sc[i] = peso_sc.get(i, 0.0) + vale(x) + 1e-6
    if not peso_sc: return
    principal = max(peso_sc, key=peso_sc.get); manda = peso_sc[principal] >= total / 2
    for n, x in enumerate(lineas):
        if not x["Item"] or (manda and vale(x) < total / 10 and not (comun[n][0] >= 0.6 and comun[n][1] >= 2)): x["Item"] = principal

def vista_excel(contenido):
    """Las primeras filas de cada hoja, para señalar las columnas a mano cuando la app no las reconoce. {hoja: filas}"""
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    try: return {ws.title: [[_t(c) for c in r] for r in ws.iter_rows(min_row=1, max_row=40, max_col=20, values_only=True)] for ws in wb.worksheets if ws.sheet_state == "visible"}
    finally: wb.close()

class SinTitulos(ValueError): """El Excel abre, pero no se reconocen los títulos de su tabla."""

def leer_contrato(contenido, partidas, detalle=(), hojas=None, mapa=None):
    """Genera las partidas de un contrato desde el Excel del SC: su cotización, su contrato o la licitación LC-001 llena.
    Las que son del presupuesto (misma descripción y unidad) quedan como partidas del presupuesto; si varias caen en la misma, va el precio promedio. Las demás quedan como partidas propias del SC, con la del presupuesto a la que corresponderían.
    partidas: {item: {Partida, Nombre, Unidad}}; detalle: el del RS-001; hojas: las que entran; mapa: {Fila, Cod, Desc, Unidad, Metrado, PU} cuando se señalan a mano.
    Devuelve {Filas, Datos, Hojas, Usadas, GG, Sin_Precio, En_Parte, Dolares, Con_IGV}."""
    from openpyxl import load_workbook
    if contenido[:4] == b"\xd0\xcf\x11\xe0": raise ValueError("El archivo está en el formato antiguo de Excel (.xls) o tiene contraseña. Ábrelo en Excel, guárdalo como «Libro de Excel (.xlsx)» sin contraseña y vuelve a subirlo.")
    try: wb = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except Exception: raise ValueError("No se pudo abrir el archivo. Ábrelo en Excel, guárdalo como «Libro de Excel (.xlsx)» y vuelve a subirlo.")
    try: grillas = {ws.title: _filas(ws, 60) for ws in wb.worksheets if ws.sheet_state == "visible"}
    finally: wb.close()
    # Los formatos propios llevan los precios de la meta: no son un contrato.
    cods = [m for f in grillas.values() for r in f[:6] for c in r if isinstance(c, str) for m in [re.search(r"\b(?:SEM-PMO|INT-[A-Z]{2})-([A-Z]{2})-\d+", c)] if m]
    if cods and not any(m[1] == "LC" for m in cods):
        m = cods[0]; raise ValueError("Ese es el cuadro comparativo, que lleva los precios de la meta. Sube la licitación o la cotización del SC que ganó." if m[1] == "CC" else f"Ese archivo es el formato {m[0]}, no el contrato de un SC. Sube su cotización, su contrato o la licitación LC-001 que devolvió lleno.")
    exacta, por_nombre, total, lineas, res, dat, sin_precio = {}, {}, {}, [], [], {}, 0
    llave = lambda d, u: (norm(d), _UND.get(_rotulo(u), _rotulo(u)))
    for r in detalle:
        if (i := str(r.get("Item") or "").strip()) not in partidas: continue
        k = llave(r.get("Partida"), r.get("Unidad")); total[i] = total.get(i, 0) + 1
        exacta.setdefault((*k, round(num(r.get("Metrado")), 2)), []).append((i, norm(r.get("Capitulo")))); por_nombre.setdefault(k, set()).add(i)
    for i, p in partidas.items():
        for d in {norm(p.get("Partida")), norm(p.get("Nombre"))}: por_nombre.setdefault((d, llave("", p.get("Unidad"))[1]), set()).add(i)
    dolares = con_igv = False; gg_visto = 0.0; reconocida = False
    for hoja, f in grillas.items():
        usar = hojas is None or hoja in hojas
        if mapa: ini, col, partes, titulo = mapa["Fila"], {k: v for k, v in mapa.items() if k != "Fila" and v is not None}, [], ""
        elif (q := _titulos(f)): ini, col, partes, titulo = q
        else: continue
        if mapa and not usar: continue
        reconocida = True
        for r in f[:ini]:
            for j, c in enumerate(r[:-1]):
                for et, kk in (("razon_social", "SC"), ("subcontratista", "SC"), ("proveedor", "SC"), ("adelanto", "Adelanto_Pct"), ("fondo_de_garantia", "Fondo_Pct")):
                    if not usar or kk in dat or not isinstance(c, str) or not _rotulo(c).startswith(et): continue
                    if kk == "SC": x = _t(r[j + 1]) if isinstance(r[j + 1], str) else ""
                    else: x = next((float(v) for v in r[j + 1:j + 5] if isinstance(v, (int, float))), 0.0); x = x * 100 if 0 < x < 1 else x
                    if x: dat[kk] = x
        de, cap, suyas, falta, resumen = lambda r, k: r[col[k]] if k in col and col[k] < len(r) else None, "", [], 0, {}
        for r in f[ini:]:
            d, u, m, pu = _t(de(r, "Desc")), _t(de(r, "Unidad")), _celda_num(de(r, "Metrado")), _celda_num(de(r, "PU"))
            if not u and (m is None or not d):  # totales, gastos generales, utilidad e IGV no son partidas
                for c in r:
                    if isinstance(c, str) and (t := re.match(r"(gastos_generales|gg|utilidad)(_|$)", _rotulo(c))): resumen.setdefault("util" if t[1] == "utilidad" else "gg", (_rotulo(c), [x for x in map(_celda_num, r) if x and x > 0]))
                if any(isinstance(c, str) and re.match(r"(sub_?total|total|costo_directo|gastos_generales|gg|utilidad|igv|i_g_v|valor_venta|precio_venta|son)(_|$)", _rotulo(c)) for c in r): continue
            if not d: continue
            par, juntos = _celda_num(de(r, "Parcial")), [x for x in (_celda_num(r[j]) for j in partes if j < len(r)) if x is not None]
            if not pu and juntos: pu = sum(juntos)
            if not pu and par and m: pu = par / m
            if pu is None and m is None and par and (u or not {"Metrado", "PU"} & set(col)): pu, m, u = par, 1.0, u or "glb"
            if m is None and pu is None:
                if u: falta += 1
                else: cap = norm(d)
                continue
            if pu is None: falta += 1; continue
            m = m or 0.0
            if m < 0 or pu < 0 or (m == 0 and pu == 0): continue
            suyas.append({"Cod": re.sub(r"\.0$", "", _t(de(r, "Cod"))), "Desc": d, "Unidad": u, "Metrado": round(m, 4), "PU": pu, "Cap": cap, "Item": None})
        cd, gg = sum(x["Metrado"] * x["PU"] for x in suyas), 0.0
        for k, (t, ns) in resumen.items():
            if k == "util" and "util" in resumen.get("gg", ("",))[0]: continue
            pct = next((x for x in ns if x <= 100), 0.0); gg += pct * 100 if 0 < pct < 1 else pct or (ns[0] / cd * 100 if ns and cd > 0 else 0.0)
        for x in suyas: x["PU"] = round(x["PU"] * (1 + gg / 100), 6)
        res.append({"Hoja": hoja, "N": len(suyas), "Monto": round(sum(x["Metrado"] * x["PU"] for x in suyas), 2), "Sin_Precio": falta})
        if usar:
            lineas += suyas; sin_precio += falta; gg_visto = max(gg_visto, gg); tl = titulo.lower()
            dolares |= bool(re.search(r"us\$|usd|d[oó]lar|(?<!s/)\$", tl)); con_igv |= bool(re.search(r"(con|inc\w*\.?|incluye|incluido)\s*(el\s*)?i\.?g\.?v", tl))
    if not reconocida: raise SinTitulos("No reconocí los títulos de la tabla. Señala aquí abajo en qué columna está cada dato.")
    con = [x for x in res if x["N"]]
    if hojas is None and mapa is None and len(con) > 1 and not any(m[1] == "LC" for m in cods):  # varias hojas con precios suelen ser el mismo cuadro repetido: entra la más completa y las otras se pueden sumar
        return leer_contrato(contenido, partidas, detalle, [max(con, key=lambda x: x["N"])["Hoja"]])
    if not lineas:
        if any(x["N"] for x in res): return {"Filas": [], "Datos": dat, "Hojas": res, "Usadas": [], "GG": 0.0, "Sin_Precio": 0, "En_Parte": [], "Dolares": dolares, "Con_IGV": con_igv}
        raise ValueError(f"El archivo tiene {sum(x['Sin_Precio'] for x in res)} partidas, pero ninguna con precio. Si los precios sí están en el Excel, ábrelo, guárdalo de nuevo y vuelve a subirlo." if any(x["Sin_Precio"] for x in res) else "Encontré los títulos, pero ninguna partida debajo.")
    suma, propias = {}, []
    for x in lineas:
        k, va = llave(x["Desc"], x["Unidad"]), None
        if x["PU"] > 0 and x["Metrado"] > 0:
            cand = exacta.get((*k, round(x["Metrado"], 2)), []); va = next((a for a, c in cand if c == x["Cap"]), cand[0][0] if cand else None)
            if not va and len(q := por_nombre.get(k, ())) == 1: va = next(iter(q))
            if not va and x["Cod"] in partidas and any(norm(x["Desc"]) in norm(b) or norm(b) in norm(x["Desc"]) for b in (partidas[x["Cod"]].get("Partida"), partidas[x["Cod"]].get("Nombre")) if _t(b)): va = x["Cod"]
        if va: a = suma.setdefault(va, [0.0, 0.0, 0, False]); a[0] += x["Metrado"]; a[1] += x["Metrado"] * x["PU"]; a[2] += 1; a[3] |= bool(cand)
        else: propias.append(x)
    _sugerir(propias, partidas, detalle)
    filas = [{"Item": i, "Metrado": round(m, 4), "PU": round(v / m, 4)} for i, (m, v, *_) in sorted(suma.items(), key=lambda q: orden_item(q[0]))]
    filas += [{"Cod": x["Cod"], "Desc": x["Desc"], "Unidad": x["Unidad"], "Metrado": x["Metrado"], "PU": round(x["PU"], 4), "Item": x["Item"]} for x in propias]
    return {"Filas": filas, "Datos": dat, "Hojas": res, "Usadas": [x["Hoja"] for x in con if hojas is None or x["Hoja"] in hojas], "GG": round(gg_visto, 2), "Sin_Precio": sin_precio, "En_Parte": [f"{i} ({k} de {total[i]})" for i, (_, _, k, de_) in suma.items() if de_ and k < total[i]], "Dolares": dolares, "Con_IGV": con_igv}

def excel_valorizacion(t, proyecto, v):
    """La valorización lista para firmar. Solo lleva precios del contrato, nunca los de la meta."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    c, wb = contratos_sc(t, proyecto).get(norm(v.get("Contrato")), {}), Workbook()
    ws = wb.active; ws.title = f"Valorización {v['Numero']}"; ws.sheet_view.showGridLines = False
    verde, borde, neg = PatternFill("solid", fgColor="0F3D46"), Border(*[Side(style="thin", color="C9D3D3")] * 4), Font(bold=True)
    ws["A1"] = f"VALORIZACIÓN N° {v['Numero']}"; ws["A1"].font = Font(bold=True, size=15, color="0F3D46")
    for n, (a, b) in enumerate((("Obra", proyecto), ("Subcontratista", v.get("Subcontratista")), ("Contrato", f"{v.get('Contrato')} · {c.get('Alcance', '')}".strip(" ·")), ("Corte", f"{v['Corte']:%d/%m/%Y}" if v["Corte"] else ""), ("Estado", "Aprobada" if v["_Estado"].lower() in APROBADOS else f"{v['_Estado']}: no válida para pago"), ("Conformidad", f"Dada por el Residente el {_dato(v.get('Fecha_Conforme'))}" if conforme(v) else "Sin conformidad del Residente")), 2):
        ws.cell(n, 1, a).font = neg; ws.cell(n, 2, b)
    fila = 8
    for j, h in enumerate(("Ítem", "Partida", "Und", "Metrado anterior", "Metrado de esta", "Acumulado", "P.U. (S/)", "Peso (%)", "Monto (S/)"), 1):
        q = ws.cell(fila, j, h); q.font, q.fill, q.border, q.alignment = Font(bold=True, color="FFFFFF"), verde, borde, Alignment(horizontal="center", vertical="center", wrap_text=True)
    for d in v["Detalle"]:
        fila += 1; an = num(d.get("a"))
        for j, x in enumerate((str(d["i"]).removeprefix(PROPIA), d["p"] + (f" · {d['e']}" if d.get("e") else ""), d["u"], an, num(d["m"]), an + num(d["m"]), num(d["pu"]), num(d["w"]), num(d["t"])), 1):
            q = ws.cell(fila, j, x); q.border = borde; q.alignment = Alignment(vertical="center", wrap_text=j == 2)
            if j > 3: q.number_format = "#,##0.00"
    fila += 1
    for a, x in (("Valorizado (sin IGV)", v["Bruto"]), ("Amortización del adelanto", -v["Amortizacion"]), ("Material entregado por SEMBRA", -v["Materiales"]), ("Otros descuentos" + (f": {v.get('Motivo_Otros')}" if _dato(v.get("Motivo_Otros")) else ""), -v["Otros"]), ("IGV", v["IGV"]), ("TOTAL A FACTURAR", v["Neto"] + v["Fondo"]), ("Fondo de garantía", -v["Fondo"]), ("NETO A PAGAR", v["Neto"])):
        if abs(x) < 0.005 and a not in ("NETO A PAGAR", "IGV"): continue
        fila += 1; ws.cell(fila, 7, a).font = neg; q = ws.cell(fila, 9, x); q.number_format = "#,##0.00"; q.border = borde
        ws.cell(fila, 7).alignment = Alignment(horizontal="right"); q.font = neg if a in ("TOTAL A FACTURAR", "NETO A PAGAR") else Font()
    fila += 4
    for j, a in ((2, "Subcontratista"), (4, "Oficina Técnica"), (6, "Residente"), (8, "PMO")): ws.cell(fila, j, "_" * 20); ws.cell(fila + 1, j, a)
    for col, w in zip("ABCDEFGHI", (15, 46, 8, 13, 13, 13, 13, 10, 15)): ws.column_dimensions[col].width = w
    ws.freeze_panes = "A9"; ws.page_setup.orientation = "landscape"; ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()

@una_vez()
def log_ot(t, proyecto, corte=None):
    """Adicionales, deductivos, órdenes de cambio y RFI en una sola lista, el más nuevo primero. Incluye el control de cambios del formato PP."""
    corte, out, x = corte or hoy(), [], del_proyecto(t.get("Log_OT"), proyecto)
    for (n, r), e in zip(x.to_dict(orient="index").items(), estado_validacion(x).str.lower()) if not x.empty else []:
        tipo, f, lim, resp = _dato(r.get("Tipo")), a_fecha(r.get("Fecha")), a_fecha(r.get("Fecha_Limite")), a_fecha(r.get("Fecha_Respuesta"))
        if tipo == "RFI": est = "Anulado" if e == "anulado" else ("Respondido" if _dato(r.get("Respuesta")) else ("Vencido" if lim and lim < corte else "Abierto"))
        else: est = "Aprobado" if e in APROBADOS else ESTADO_CAMBIO.get(e, "En evaluación")
        dias = ((resp or corte) - f).days if tipo == "RFI" and f and est != "Anulado" else None
        out.append({"_Fila": n, "Numero": _dato(r.get("Numero")), "Fecha": f, "Tipo": tipo, "Asunto": _dato(r.get("Asunto")), "Contrato": _dato(r.get("Contrato")), "SC": _dato(r.get("Subcontratista")), "Item": _dato(r.get("Codigo_Partida")), "Subfase": _dato(r.get("Subfase")), "Monto": num(r.get("Monto")), "Plazo_Dias": int(num(r.get("Plazo_Dias"))), "Dirigido_A": _dato(r.get("Dirigido_A")), "Fecha_Limite": lim, "Fecha_Respuesta": resp, "Respuesta": _dato(r.get("Respuesta")), "Dias": dias, "Origen": _dato(r.get("Origen")), "Documento": _dato(r.get("Documento")), "Comentario": _dato(r.get("Comentario")), "Estado": est, "Registro": _dato(r.get("Registrado_Por")), "Observacion": _dato(r.get("Comentario_Validacion"))})
    y = del_proyecto(t.get("Cambios_Alcance"), proyecto)
    for r in y.to_dict(orient="records") if not y.empty else []:
        q, m = norm(r.get("Tipo")), num(r.get("Meta_Total"))
        e = norm(r.get("Estado")); est = "Aprobado" if e.startswith("aprob") else ("Rechazado" if e.startswith("rechaz") else "En evaluación")
        out.append({"_Fila": 0, "Numero": f"PP-{_dato(r.get('Numero'))}", "Fecha": a_fecha(r.get("Fecha")), "Tipo": "Deductivo" if m < 0 or q.startswith(("deductivo", "menor")) else "Adicional", "Asunto": _dato(r.get("Descripcion")), "Contrato": "", "SC": "", "Item": "", "Subfase": _dato(r.get("Subfase")), "Monto": abs(m), "Plazo_Dias": 0, "Dirigido_A": "", "Fecha_Limite": None, "Fecha_Respuesta": None, "Respuesta": "", "Dias": None, "Origen": "Formato PP", "Documento": "", "Comentario": _dato(r.get("Tipo")), "Estado": est, "Registro": "", "Observacion": ""})
    return sorted(out, key=lambda r: (r["Fecha"] or date.min, r["_Fila"]), reverse=True)

def siguiente_log(t, proyecto, tipo):
    pre = TIPOS_LOG[tipo]; n = [int(m[1]) for m in (re.match(rf"^{pre}-(\d+)$", r["Numero"]) for r in log_ot(t, proyecto)) if m]
    return f"{pre}-{max(n, default=0) + 1:03d}"

def armar_log(t, proyecto, d):
    """d: Tipo, Fecha, Asunto y, según el tipo, Contrato, Item, Monto, Plazo_Dias, Dirigido_A, Fecha_Limite, Origen, Documento, Comentario. Devuelve (registro, errores)."""
    tipo, err, c = d["Tipo"], [], contratos_sc(t, proyecto).get(norm(d.get("Contrato"))) if d.get("Contrato") else None
    if not _dato(d.get("Asunto")): err.append("Escribe la consulta." if tipo == "RFI" else "Escribe en una línea de qué se trata.")
    if tipo in ("Adicional", "Deductivo") and num(d.get("Monto")) <= 0: err.append("Escribe el monto sin IGV, en positivo.")
    if tipo == "RFI" and not _dato(d.get("Dirigido_A")): err.append("Escribe quién tiene que responder.")
    if tipo == "RFI" and d.get("Fecha_Limite") and d["Fecha_Limite"] < d["Fecha"]: err.append("La fecha límite no puede ser anterior a la del RFI.")
    if tipo == "Deductivo" and c and num(d.get("Monto")) > c["Vigente"] - c["Valorizado"] + 0.01: err.append(f"El deductivo es mayor que el saldo del contrato (S/ {c['Vigente'] - c['Valorizado']:,.2f}).")
    if err: return None, err
    p = partidas_obra(t, proyecto).get(_dato(d.get("Item")), {})
    return {"Fecha": str(d["Fecha"]), "Proyecto": proyecto, "Numero": siguiente_log(t, proyecto, tipo), "Tipo": tipo, "Asunto": _dato(d["Asunto"]), "Contrato": c["Contrato"] if c else "", "Subcontratista": c["SC"] if c else "", "Codigo_Partida": _dato(d.get("Item")) if p else "", "Partida": p.get("Partida", ""), "Subfase": p.get("Subfase", ""), "Monto": round(num(d.get("Monto")), 2) if tipo != "RFI" and num(d.get("Monto")) else "", "Plazo_Dias": int(num(d.get("Plazo_Dias"))) or "",
            "Dirigido_A": _dato(d.get("Dirigido_A")) if tipo == "RFI" else "", "Fecha_Limite": str(d["Fecha_Limite"]) if tipo == "RFI" and d.get("Fecha_Limite") else "", "Origen": _dato(d.get("Origen")), "Documento": _dato(d.get("Documento")), "Comentario": _dato(d.get("Comentario"))}, []

def resumen_log(lg):
    """Las cifras del encabezado del log."""
    s = lambda tp, es: round(sum(r["Monto"] for r in lg if r["Tipo"] == tp and r["Estado"] in es), 2)
    ab, rs = [r for r in lg if r["Tipo"] == "RFI" and r["Estado"] in ("Abierto", "Vencido")], [r["Dias"] for r in lg if r["Tipo"] == "RFI" and r["Estado"] == "Respondido" and r["Dias"] is not None]
    ev = ("En evaluación", "Observado")
    return {"Adicionales": s("Adicional", ("Aprobado",)), "Deductivos": s("Deductivo", ("Aprobado",)), "Neto": round(s("Adicional", ("Aprobado",)) - s("Deductivo", ("Aprobado",)), 2), "En_Evaluacion": round(s("Adicional", ev) - s("Deductivo", ev), 2), "N_Evaluacion": sum(r["Tipo"] != "RFI" and r["Estado"] in ev for r in lg),
            "OC": sum(r["Tipo"] == "Orden de cambio" and r["Estado"] not in ("Anulado", "Rechazado") for r in lg), "RFI_Abiertos": len(ab), "RFI_Vencidos": sum(r["Estado"] == "Vencido" for r in ab), "Dias_Respuesta": round(sum(rs) / len(rs), 1) if rs else None}

# Gráficos de Oficina Técnica: los usan sus pantallas, el panel de cada obra y el tablero, siempre con estos mismos datos.
ESTADOS_LOG = ["Aprobado o respondido", "En evaluación o en plazo", "Vencido", "Rechazado"]
_GRUPO_LOG = {"Aprobado": 0, "Respondido": 0, "En evaluación": 1, "Observado": 1, "Abierto": 1, "Vencido": 2, "Rechazado": 3}

def _cortes_grafico(primera, corte):
    """Fechas de una curva: cada domingo si la historia es de hasta cuatro meses, cada fin de mes si es más larga. La última es siempre el corte."""
    out = []
    if (corte - primera).days <= 120:
        f = domingo(primera)
        while f < corte: out.append(f); f += timedelta(days=7)
    else:
        i = _im(primera)
        while _fin_mes(i) < corte: out.append(_fin_mes(i)); i += 1
    return out + [corte]

def estado_contratos(t, proyecto, corte=None):
    """En qué está cada contrato, en soles sin IGV: valorizado, por aprobar, ejecutado sin valorizar y lo que falta ejecutar. El de mayor monto primero."""
    cts, out = contratos_sc(t, proyecto), []
    falta = ejecutado_sin_valorizar(t, proyecto, corte) if cts else {}
    for k, c in cts.items():
        usado = c["Valorizado"] + c["Por_Aprobar"] + falta.get(k, 0.0)
        if c["Vigente"] > 0 or usado > 0: out.append({"Contrato": c["Contrato"], "SC": c["SC"] or "Sin nombre", "Vigente": c["Vigente"], "Valorizado": c["Valorizado"], "Por_Aprobar": c["Por_Aprobar"], "Sin_Valorizar": falta.get(k, 0.0), "Por_Ejecutar": round(max(0.0, c["Vigente"] - usado), 2), "Excede": round(max(0.0, usado - c["Vigente"]), 2)})
    return sorted(out, key=lambda r: -r["Vigente"])

def curva_valorizado(t, proyecto, contrato=None, corte=None):
    """Lo ejecutado a precio de contrato contra lo valorizado y aprobado, acumulado. Al corte, la distancia entre las dos es lo que espera aprobación más lo que falta valorizar. Solo entran contratos con partidas y precio."""
    corte = corte or hoy(); cts = {k: c for k, c in contratos_sc(t, proyecto).items() if c["Partidas"] and (not contrato or k == norm(contrato))}
    if not cts: return []
    r, det = resumen_sc(t, proyecto, corte)
    peso = {} if r.empty else {(norm(a), b, c): d / 100 for a, b, c, d in zip(r["SC"], r["Item"], r["Etapa"], r["Peso_Pct"])}
    de = {}  # (SC, partida del presupuesto) → los renglones de contrato que se miden con su avance
    for k, c in cts.items():
        for i, p in c["Partidas"].items():
            if p["PU"] > 0 and p["Por_Avance"]: de.setdefault((norm(c["SC"]), p["Ppto"]), []).append((k, i, p["PU"]))
    avance, extra, val, de_val, tope = {}, [], [], {}, {(k, i): p["Metrado"] * p["PU"] for k, c in cts.items() for i, p in c["Partidas"].items() if p["Propia"] and p["Metrado"] > 0}  # avance de cada partida, adicionales valorizados y valorizaciones aprobadas
    for x in det.to_dict(orient="records") if not det.empty else []:
        q = (norm(x["SC"]), x["Item"])
        for k, i, pu in de.get(q, ()) if x["Estado"] == "Aprobado" else (): avance.setdefault((k, i), []).append((x["Fecha"], x["Metrado"] * peso.get((*q, x["Etapa"]), 1.0) * pu))
    for v in valorizaciones(t, proyecto):
        k = norm(v.get("Contrato"))
        if k not in cts or not v["Corte"] or v["Corte"] > corte or not _vivo(v["_Estado"]): continue
        if v["_Estado"].lower() in APROBADOS: val.append((v["Corte"], v["Bruto"]))
        extra += [(v["Corte"], num(d.get("t"))) for d in v["Detalle"] if not cts[k]["Partidas"].get(str(d.get("i")), {}).get("Por_Avance")]
        for d in v["Detalle"]:  # lo valorizado antes de que campo lo reporte también está ejecutado
            if cts[k]["Partidas"].get(str(d.get("i")), {}).get("Por_Avance"): de_val.setdefault((k, str(d["i"])), []).append((v["Corte"], num(d.get("t"))))
    fechas = [f for x in avance.values() for f, _ in x] + [f for f, _ in val + extra]
    if not fechas: return []
    # Lo valorizado antes de usar la app no tiene fecha: cuenta desde el inicio, y su avance no se suma dos veces.
    antes = {(k, i): p["Previo"] * p["PU"] for k, c in cts.items() for i, p in c["Partidas"].items() if p["Previo"] > 0}
    suelto, previo = sum(max(0.0, c["Previo"] - c["Previo_Partidas"]) for c in cts.values()), sum(c["Previo"] for c in cts.values())
    hasta = lambda z, f: sum(m for g, m in z if g <= f)
    return [{"Fecha": f, "Ejecutado": round(suelto + hasta(extra, f) + sum(max(min(hasta(avance.get(q, []), f), tope.get(q, math.inf)), antes.get(q, 0.0) + hasta(de_val.get(q, []), f)) for q in {**avance, **antes, **de_val}), 2), "Valorizado": round(previo + hasta(val, f), 2)} for f in _cortes_grafico(min(fechas), corte)]

def estado_log(lg):
    """Cuántos adicionales, deductivos, órdenes de cambio y RFI hay en cada estado, sin los anulados."""
    out = []
    for tipo in TIPOS_LOG:
        n = [0] * len(ESTADOS_LOG); monto = [0.0] * len(ESTADOS_LOG)
        for r in lg:
            if r["Tipo"] == tipo and r["Estado"] in _GRUPO_LOG: n[_GRUPO_LOG[r["Estado"]]] += 1; monto[_GRUPO_LOG[r["Estado"]]] += r["Monto"]
        if sum(n): out.append({"Tipo": tipo, "N": n, "Monto": [round(m, 2) for m in monto]})
    return out

def incidencia_cambios(t, proyecto, lg):
    """Cuánto cambia cada contrato: adicionales y deductivos, aprobados y en evaluación. Los que no tienen contrato no salen aquí."""
    out = []
    for k, c in contratos_sc(t, proyecto).items():
        s = lambda tipo, grupo: round(sum(r["Monto"] for r in lg if r["Tipo"] == tipo and norm(r["Contrato"]) == k and _GRUPO_LOG.get(r["Estado"]) == grupo), 2)
        x = {"Contrato": c["Contrato"], "SC": c["SC"] or "Sin nombre", "Monto": c["Monto"], "Adicional": s("Adicional", 0), "Adicional_Eval": s("Adicional", 1), "Deductivo": s("Deductivo", 0), "Deductivo_Eval": s("Deductivo", 1)}
        if c["Monto"] > 0 and any(x[q] for q in ("Adicional", "Adicional_Eval", "Deductivo", "Deductivo_Eval")): out.append(x)
    return sorted(out, key=lambda x: -(x["Adicional"] + x["Adicional_Eval"] + x["Deductivo"] + x["Deductivo_Eval"]) / x["Monto"])

def rfi_en_espera(lg):
    """RFI sin respuesta, con los días que llevan esperando. El más antiguo primero."""
    return sorted([{"Numero": r["Numero"], "Asunto": r["Asunto"], "Dirigido_A": r["Dirigido_A"], "Dias": max(0, r["Dias"] or 0), "Fecha_Limite": r["Fecha_Limite"], "Vencido": r["Estado"] == "Vencido"} for r in lg if r["Tipo"] == "RFI" and r["Estado"] in ("Abierto", "Vencido")], key=lambda x: (-x["Dias"], x["Numero"]))

def curva_rfi(lg, corte=None):
    """RFI enviados y respondidos, acumulados: la distancia entre las dos líneas son los que siguen sin respuesta."""
    corte = corte or hoy(); x = [(r["Fecha"], (r["Fecha_Respuesta"] or r["Fecha"]) if r["Estado"] == "Respondido" else None) for r in lg if r["Tipo"] == "RFI" and r["Estado"] != "Anulado" and r["Fecha"] and r["Fecha"] <= corte]
    if not x: return []
    return [{"Fecha": f, "Enviados": sum(a <= f for a, _ in x), "Respondidos": sum(b is not None and b <= f for _, b in x)} for f in _cortes_grafico(min(a for a, _ in x), corte)]

def graficos_ot(t, proyecto, corte=None):
    """Todo lo que dibujan los seis gráficos de Oficina Técnica de una obra."""
    lg = log_ot(t, proyecto, corte)
    return {"contratos": estado_contratos(t, proyecto, corte), "curva": curva_valorizado(t, proyecto, None, corte), "estado": estado_log(lg), "incidencia": incidencia_cambios(t, proyecto, lg), "espera": rfi_en_espera(lg), "rfi": curva_rfi(lg, corte)}

@una_vez(copiar=False)
def partidas_equipo(t, proyecto):
    """Las partidas del presupuesto que en la meta son equipos. La meta viene por subfase y no por partida: son las que, solas o sumadas, dan justo el monto de equipos de su subfase. Si el equipo está repartido dentro de varias partidas, ninguna lo es."""
    meta, grupos, out = del_proyecto(t.get("Meta_Subfase"), proyecto), {}, set()
    if meta.empty: return out
    for r in del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records"): grupos.setdefault(str(r["Subfase"]).strip(), []).append((str(r["Item"]).strip(), num(r["Total_Meta"])))
    for s, eq in zip(meta["Subfase"].astype(str).str.strip(), cnum(meta, "Meta_EQ")):
        if eq <= 0: continue
        juntas = {}  # primero con las del mismo trabajo juntas (2.01.07.1 y 2.01.07.2), después una por una
        for i, v in grupos.get(s, []): a = juntas.setdefault(".".join(i.split(".")[:3]), [[], 0.0]); a[0].append(i); a[1] += v
        for lista in ([(tuple(a), v) for a, v in juntas.values()], [((i,), v) for i, v in grupos.get(s, [])]):
            suyas, dan = [x for x in lista if 0 < x[1] <= eq + 0.02], []
            for n in (1, 2, 3) if len(suyas) <= 25 else (1,):
                dan = [g for g in combinations(suyas, n) if abs(sum(x[1] for x in g) - eq) <= 0.02]
                if dan: out |= {i for x in dan[0] for i in x[0]} if len(dan) == 1 else set(); break
            if dan: break
    return out

def costo_valorizado_sc(t, proyecto, fase_sub):
    """Lo valorizado a los SC para el RO: (fase, monto, fecha, recurso). El recurso es el que su partida tiene en la meta: una excavadora alquilada por horas se compara con la meta de equipos, no con la de subcontratos. Va el bruto, porque el adelanto, el fondo y el material son solo forma de pago; los otros descuentos sí bajan el costo. Un contrato que ya está en la app no se toma otra vez del formato SC."""
    todos, out = contratos_sc(t, proyecto), []
    en_app = {k for k, c in todos.items() if c["En_App"]}
    f = del_proyecto(t.get("Contratos_SC"), proyecto)
    if not f.empty: out += [(fase_sub.get(str(s), ""), v, None, "SC") for k, s, v in zip(columna(f, "Contrato"), columna(f, "Subfase"), cnum(f, "Valorizado")) if v > 0 and norm(_dato(k)) not in en_app]
    pp, de_eq = partidas_obra(t, proyecto), partidas_equipo(t, proyecto)
    rec = lambda i: "EQ" if i in de_eq else "SC"
    for k in en_app:
        c = todos[k]
        if c["Previo"] <= 0: continue
        peso = {}  # lo valorizado antes de usar la app se reparte como las partidas del contrato
        for p in c["Partidas"].values(): q = (pp.get(p["Ppto"], {}).get("Fase", ""), rec(p["Ppto"])); peso[q] = peso.get(q, 0.0) + p["Metrado"] * p["PU"]
        tot = sum(peso.values()); out += [(fa, c["Previo"] * w / tot, None, r) for (fa, r), w in peso.items()] if tot > 0 else [("", c["Previo"], None, "SC")]
    for v in valorizaciones(t, proyecto):
        if v["_Estado"].lower() not in APROBADOS: continue
        det = sum(num(d.get("t")) for d in v["Detalle"]); queda = v["Bruto"] - v["Otros"]
        if det <= 0: out.append(("", queda, v["Corte"], "SC")); continue
        suyas = todos[norm(v.get("Contrato"))]["Partidas"] if norm(v.get("Contrato")) in todos else {}
        for d in v["Detalle"]: i = str(d.get("i")); out.append((fase_sub.get(str(d.get("s") or ""), "") or pp.get(i, {}).get("Fase", ""), num(d.get("t")) * queda / det, v["Corte"], rec(suyas.get(i, {}).get("Ppto") or i)))
    return out


# ---------------------------------------------------------------- margen al término: con qué precio se proyecta lo que falta gastar
# Lo que falta toma el primer precio que tenga, en este orden. Lo que no tiene ninguno se queda a precio meta, y se dice.
ESTADOS_RIESGO = ["Abierto", "Ocurrió", "Cerrado"]
KG_METRO = {"6mm": 0.222, "8mm": 0.395, "3/8": 0.560, "12mm": 0.888, "1/2": 0.994, "5/8": 1.552, "3/4": 2.235, "1": 3.973, "1 3/8": 7.907}  # peso nominal del acero corrugado
_ACERO = "ACERO EN KG"
_CERRADO = ("cerrado", "liquidado", "terminado", "anulado", "resuelto")

def kg_barra(material):
    """Kilos de una barra de acero corrugado, para comparar lo que se compra por unidad con el presupuesto, que está en kilos. 0 si no es una barra."""
    n = str(material or "").lower().replace("”", '"').replace("″", '"').replace("''", '"')
    if "corrugad" not in n and "fierro" not in n and not ("acero" in n and "varilla" in n): return 0.0
    d = re.search(r'(\d+\s+\d+/\d+|\d+/\d+|\d+)\s*(?:"|pulg)', n); mm = re.search(r"(\d+)\s*mm", n)
    kg = KG_METRO.get(re.sub(r"\s+", " ", d[1])) if d else (KG_METRO.get(mm[1] + "mm") if mm else None)
    largo = re.search(r"(\d+(?:\.\d+)?)\s*m(?:ts?|etros?)?\b", n)
    return round(kg * (float(largo[1]) if largo else 9.0), 3) if kg else 0.0

@una_vez(copiar=False)
def precios_compra(t, proyecto):
    """Lo último que se pagó por cada material, sin IGV: {código: (precio, unidad, fecha, material)}. Si ese día hubo varias compras, su promedio por cantidad. Las barras de acero dan además un precio por kilo."""
    uni, x, mv, vc = codigos_unicos(t), {}, solo_aprobados(del_proyecto(t.get("CS_Movimientos"), proyecto)), tabla_vaciados(t, proyecto)
    def suma(k, f, q, v, u, m):
        if f and q > 0 and v > 0: a = x.setdefault(k, {}).setdefault(f, [0.0, 0.0, u, m]); a[0] += q; a[1] += v
    if not mv.empty:
        for c, tp, f, q, cu, u, m in zip(columna(mv, "Codigo"), columna(mv, "Tipo_Movimiento").map(norm), columna(mv, "Fecha").map(a_fecha), cnum(mv, "Cantidad"), cnum(mv, "Costo_Unitario"), columna(mv, "Unidad"), columna(mv, "Material")):
            if "entrada" not in tp: continue
            suma(_cod(uni, proyecto, c), f, q, q * cu, _dato(u), _dato(m)); kg = kg_barra(m)
            if kg and norm(u) != "kg": suma(_ACERO, f, q * kg, q * cu, "kg", "Acero corrugado, promedio de las barras")
    if not vc.empty:
        for c, f, q, cu, m in zip(columna(vc, "Codigo"), vc["_f"], vc["M3_Recibido"], vc["Costo_Unitario"], columna(vc, "Material")): suma(_cod(uni, proyecto, c), f, q, q * cu, "m3", _dato(m))
    out = {}
    for k, d in x.items(): f = max(d); q, v, u, m = d[f]; out[k] = (v / q, u, f, m)
    return out

def materiales_a_precio(t, proyecto):
    """Los materiales del presupuesto que ya tienen un precio real: el que fijó la PMO o el de su última compra. Un precio que no llega a la mitad de la meta o que la duplica casi siempre es otra unidad: no se usa y se avisa. Devuelve (filas, avisos)."""
    ins, comp, ref, uni, P = del_proyecto(t.get("Insumos_Proyecto"), proyecto), precios_compra(t, proyecto), precios_ref(t), codigos_unicos(t), str(proyecto).strip().upper()
    filas, avisos = [], {}
    for r in ins.to_dict(orient="records") if not ins.empty else []:
        meta, q = num(r.get("Meta_Unidad")), num(r.get("Metrado")); c = _cod(uni, proyecto, r.get("Codigo")); tot = num(r.get("Meta_Total")) or meta * q
        if meta <= 0 or tot <= 0: continue
        x = comp.get(c); fijo = ref.get((P, c), (0.0, ""))
        if fijo[1] == "Precio vigente": pr, f, de = fijo[0], None, "Fijado por la PMO"
        elif x and misma_unidad(x[1], r.get("Unidad")): pr, f, de = x[0], x[2], "Última compra"
        elif _ACERO in comp and norm(r.get("Unidad")) == "kg" and "corrugado" in norm(r.get("Material")): pr, f, de = comp[_ACERO][0], comp[_ACERO][2], "Última compra de barras, por kilo"
        else: continue
        if not 0.5 <= pr / meta <= 2: avisos[c] = f"{_dato(r.get('Material'))}: se compró a S/ {pr:,.2f} y su meta es S/ {meta:,.2f} por {_dato(r.get('Unidad'))}. Revisa la unidad; mientras tanto se proyecta a precio meta."; continue
        filas.append({"Fase": str(r.get("Fase")), "Codigo": c, "Material": _dato(r.get("Material")), "Unidad": _dato(r.get("Unidad")), "Meta_Unidad": meta, "Precio": pr, "Fecha": f, "De": de, "Meta_Total": tot, "Real_Total": tot * pr / meta})
    return filas, list(avisos.values())

def _meta_partidas(t, proyecto):
    """La meta de cada partida separada por recurso. El presupuesto la trae por subfase: se reparte entre sus partidas según su monto, y la que es solo equipo se queda con el equipo."""
    meta, part, de_eq, ms, ts, out = del_proyecto(t.get("Meta_Subfase"), proyecto), del_proyecto(t.get("Partidas_Proyecto"), proyecto), partidas_equipo(t, proyecto), {}, {}, {}
    if meta.empty or part.empty: return out
    for r in meta.to_dict(orient="records"): ms[str(r["Subfase"]).strip()] = {k: num(r.get(f"Meta_{k}")) + num(r.get(f"Cambio_{k}")) for k, _ in RECURSOS}
    cap = {str(i).strip(): {w[:4] for w in re.findall(r"[a-z]{4,}", norm(c))} for i, c in zip(part["Item"], columna(part, "Capitulo"))}
    part = [(str(r["Item"]).strip(), str(r["Subfase"]).strip(), str(r["Fase"]), _t(r.get("Unidad")), num(r["Metrado"]), num(r["Total_Meta"])) for r in part.to_dict(orient="records")]
    for i, s, _, _, _, v in part:
        if i not in de_eq: ts[s] = ts.get(s, 0.0) + v
    aparte = {s for i, s, *_ in part if i in de_eq}
    for i, s, f, u, q, v in part:
        m = {"EQ": v} if i in de_eq else {k: x * v / ts[s] for k, x in ms.get(s, {}).items() if x > 0 and ts.get(s, 0) > 0 and not (k == "EQ" and s in aparte)}
        out[i] = {"Fase": f, "Unidad": u, "Metrado": q, "Libre": 1.0, "Cap": cap.get(i, set()), "Rec": "EQ" if i in de_eq else "SC", "Meta": m, "Mano": tuple(k for k in (("EQ",) if i in de_eq else (("SC",) if m.get("SC", 0) > 0 else ("MO", "EQ"))) if m.get(k, 0) > 0)}
    return out

@una_vez()
def compra_sc(t, proyecto):
    """Cada renglón contratado contra la meta de lo mismo. Lo que un contrato lleva de más en una partida cubre otras iguales de su fase, porque los SC juntan partidas; lo que aún sobra es metrado de más.
    Un renglón en otra unidad (global, mes, viaje) suma como costo del contrato; si toda la partida se contrató así, se toma cubierta sin mostrar ahorro. Si el precio se parece más a la meta con materiales, es a todo costo y se compara con las dos."""
    it, filas, vals, fase_sub = _meta_partidas(t, proyecto), [], valorizaciones(t, proyecto), mapa_fases(t, proyecto)
    todos = contratos_sc(t, proyecto)
    for k, c in todos.items():
        if not c["En_App"]: continue
        val, fm = {}, c["Monto"] / c["Suma_Partidas"] if c["Suma_Partidas"] > 0 and c["Monto"] > 0 else 1.0
        for v in vals:
            if norm(v.get("Contrato")) == k and v["_Estado"].lower() in APROBADOS:
                for d in v["Detalle"]: val[str(d.get("i"))] = val.get(str(d.get("i")), 0.0) + num(d.get("t"))
        cerrado, vistos = norm(c["Estado"]).startswith(_CERRADO), set()
        for i, p in c["Partidas"].items():
            costo = p["Metrado"] * p["PU"] * fm
            if costo <= 0: continue
            x = it.get(p["Ppto"]); mide = bool(x) and x["Metrado"] > 0 and (not p["Propia"] or misma_unidad(p["Unidad"], x["Unidad"])); capa = (p["Ppto"], round(p["Metrado"], 1))
            previo = c["Previo"] * p["Previo"] * p["PU"] / c["Previo_Partidas"] if c["Previo_Partidas"] > 0 else c["Previo"] * costo / c["Monto"]
            hecho = val.get(i, 0.0) + previo; queda = 0.0 if cerrado else max(0.0, 1 - hecho / costo)
            filas.append({"Contrato": c["Contrato"], "SC": c["SC"], "Item": i, "Partida": p["Partida"], "Ppto": p["Ppto"], "Fase": x["Fase"] if x else "", "Rec": x["Rec"] if x else "SC", "Unidad": p["Unidad"], "Costo": costo, "Valorizado": hecho, "Queda": queda, "Cubre": {}, "Exceso": 0.0, "Material_Exceso": 0.0, "Todo_Costo": False,
                          "_q": p["Metrado"] if mide and capa not in vistos else 0.0, "_pu": p["PU"] * fm, "_mide": mide})
            if mide: vistos.add(capa)  # dos trabajos sobre el mismo metrado suman su precio, no su metrado
    pu_mano = lambda x: sum(x["Meta"][k] for k in x["Mano"]) / x["Metrado"] if x["Metrado"] > 0 else 0.0
    igual = _mismo_trabajo(t, proyecto)
    def lejos(r, i):  # primero las del mismo trabajo que antes iban juntas; con el mismo precio, el capítulo de nombre parecido (muro con muro) y después el más cercano
        n = lambda z: [int(num(v)) for v in str(z).split(".")[:2]]
        return (i not in igual.get(r["Ppto"], ()), round(abs(pu_mano(it[i]) / r["_pu"] - 1), 1), -len(it[i]["Cap"] & it[r["Ppto"]]["Cap"]), abs(n(i)[-1] - n(r["Ppto"])[-1]), orden_item(i))
    def cubrir(r, i, q): a = min(q, it[i]["Libre"] * it[i]["Metrado"]); it[i]["Libre"] -= a / it[i]["Metrado"]; r["Cubre"][i] = r["Cubre"].get(i, 0.0) + a / it[i]["Metrado"]; return q - a
    for r in filas:
        if r["_q"] > 0: r["_sobra"] = cubrir(r, r["Ppto"], r["_q"])
    for r in filas:
        if r["_q"] <= 0 or r["_sobra"] <= 1e-6: continue
        base = it[r["Ppto"]]
        for i, x in sorted(((i, x) for i, x in it.items() if i != r["Ppto"] and x["Fase"] == base["Fase"] and x["Rec"] == base["Rec"] and x["Metrado"] > 0 and x["Libre"] > 1e-9 and misma_unidad(x["Unidad"], base["Unidad"]) and 0.6 <= (pu_mano(x) / r["_pu"] if r["_pu"] else 0) <= 1.6), key=lambda z: lejos(r, z[0])):
            r["_sobra"] = cubrir(r, i, r["_sobra"])
            if r["_sobra"] <= 1e-6: break
        r["Exceso"] = r["_sobra"] * r["_pu"]; r["Material_Exceso"] = r["_sobra"] * base["Meta"].get("MAT", 0.0) / base["Metrado"]
    def poner_meta(rs, partes, costo):  # partes: {item: fracción}. Reparte la meta entre los renglones según su costo
        mano, mat = {}, {}
        for i, w in partes.items():
            x = it[i]
            for q in x["Mano"]: mano[(x["Fase"], q)] = mano.get((x["Fase"], q), 0.0) + x["Meta"][q] * w
            if "MAT" in x["Meta"]: mat[(x["Fase"], "MAT")] = mat.get((x["Fase"], "MAT"), 0.0) + x["Meta"]["MAT"] * w
        a, b = sum(mano.values()), sum(mano.values()) + sum(mat.values())
        todo = b > a * 1.15 and costo > 0 and (a <= 0 or abs(math.log(costo / b)) < abs(math.log(costo / a)))
        m, tot = {**mano, **(mat if todo else {})}, sum(r["Costo"] for r in rs)
        for r in rs: r["Meta"] = {q: v * r["Costo"] / tot for q, v in m.items()}; r["Todo_Costo"] = todo
        return b if todo else a
    grupos = {}
    for r in filas:
        r["Meta"] = {}
        if r["Cubre"] and sum(r["Cubre"].values()) > 0: poner_meta([r], r["Cubre"], r["Costo"] - r["Exceso"])
        elif r["Ppto"] in it and not r["_mide"]: grupos.setdefault((r["Contrato"], r["Ppto"]), []).append(r)
    for (_, i), rs in grupos.items():
        x = it[i]; costo = sum(r["Costo"] for r in rs)
        if x["Libre"] < 0.999: continue  # otra parte del contrato ya mide esta partida: esto es un costo aparte
        m = poner_meta(rs, {i: 1.0}, costo)
        if m > costo:
            for r in rs: r["Meta"] = {q: v * costo / m for q, v in r["Meta"].items()}
        x["Libre"] = max(0.0, 1 - costo / m) if m > 0 else 0.0
    f = del_proyecto(t.get("Contratos_SC"), proyecto)
    for r in f.to_dict(orient="records") if not f.empty else []:  # los del formato SC traen su resultado de compra ya calculado
        k, v = norm(_dato(r.get("Contrato"))), num(r.get("Vigente"))
        if v <= 0 or (k in todos and todos[k]["En_App"]): continue
        fa = fase_sub.get(str(r.get("Subfase")), "")
        filas.append({"Contrato": _dato(r.get("Contrato")), "SC": _dato(r.get("Subcontratista")), "Item": "", "Partida": _dato(r.get("Alcance")), "Ppto": "", "Fase": fa, "Rec": "SC", "Unidad": "", "Costo": v, "Valorizado": num(r.get("Valorizado")), "Queda": 0.0 if norm(r.get("Estado")).startswith(_CERRADO) else max(0.0, 1 - num(r.get("Valorizado")) / v),
                      "Cubre": {}, "Exceso": 0.0, "Material_Exceso": 0.0, "Todo_Costo": False, "Meta": {(fa, "SC"): max(0.0, v + num(r.get("Resultado_Compra")))}})
    return [{q: v for q, v in r.items() if not q.startswith("_")} for r in filas]

def riesgos(t, proyecto):
    """Los riesgos de la obra, con su probabilidad y su impacto. Se guardan con sus parámetros, uno por clave."""
    out = []
    for k, v in parametros(t, proyecto).items():
        if not str(k).startswith("RIESGO:"): continue
        try: x = json.loads(v)
        except (TypeError, ValueError): continue
        out.append({"N": int(num(str(k)[7:])), "Riesgo": _dato(x.get("r")), "Prob_Pct": min(100.0, max(0.0, num(x.get("p")))), "Impacto": num(x.get("i")), "Estado": x.get("e") if x.get("e") in ESTADOS_RIESGO else ESTADOS_RIESGO[0]})
    return sorted(out, key=lambda x: x["N"])

def riesgos_a_parametros(previos, filas):
    """Las claves que guardan la lista de riesgos tal como quedó en pantalla; las que sobran se borran. Devuelve (valores, errores)."""
    err, val, n = [], {f"RIESGO:{x['N']:02d}": "" for x in previos}, 0
    for f in filas:
        r, p, i = _dato(f.get("Riesgo")), num(f.get("Prob_Pct")), num(f.get("Impacto"))
        if not r and i <= 0: continue
        if not r: err.append(f"Falta decir cuál es el riesgo de S/ {i:,.0f}."); continue
        if i <= 0: err.append(f"«{r}»: escribe cuánto costaría si ocurre."); continue
        if not 0 < p <= 100: err.append(f"«{r}»: la probabilidad va de 1 a 100 %."); continue
        n += 1; val[f"RIESGO:{n:02d}"] = json.dumps({"r": r, "p": p, "i": i, "e": f.get("Estado") if f.get("Estado") in ESTADOS_RIESGO else ESTADOS_RIESGO[0]}, ensure_ascii=False)
    return val, err

def proyectar_saldo(t, proyecto, corte, g_meta, costo, eac0, av_de, tipo_fase, costos, hasta):
    """Lo que falta gastar de cada (fase, recurso), a precio meta y a precio actualizado, y los imprevistos. eac0 es el costo real más lo que falta a precio meta.
    La tendencia de una fase se usa desde el avance configurado y solo si su costo está completo. El gasto mensual vale para el staff: el promedio de sus tres últimos meses cerrados por los meses que faltan."""
    p, tr, avisos, sc = parametros(t, proyecto), {}, [], compra_sc(t, proyecto)
    desde = num(p["TENDENCIA_DESDE_PCT"]) / 100
    def pon(q, de, meta, real):
        if abs(meta) > 0.004 or abs(real) > 0.004: tr.setdefault(q, []).append({"De": de, "Meta": meta, "Real": real})
    por, cub, exc = {}, {}, {}
    for r in sc:
        q = (r["Fase"] or "Sin fase", r["Rec"]); por[q] = por.get(q, 0.0) + (r["Costo"] - r["Exceso"]) * r["Queda"]; exc[q] = exc.get(q, 0.0) + r["Exceso"] * r["Queda"]
        for z, v in r["Meta"].items(): z = (z[0] or "Sin fase", z[1]); cub[z] = cub.get(z, 0.0) + v * r["Queda"]
    # Adicionales aprobados que falta valorizar, y los que todavía se evalúan.
    lg, vals, nuevo, evalua = [r for r in log_ot(t, proyecto, corte) if r["_Fila"] and r["Monto"] > 0], {}, {}, 0.0
    for v in valorizaciones(t, proyecto):
        if v["_Estado"].lower() in APROBADOS:
            for d in v["Detalle"]: k = (norm(v.get("Contrato")), str(d.get("i"))); vals[k] = vals.get(k, 0.0) + num(d.get("t"))
    fases_ct = {}
    for r in sc: a = fases_ct.setdefault(norm(r["Contrato"]), {}); a[r["Fase"]] = a.get(r["Fase"], 0.0) + r["Costo"]
    fase_sub = mapa_fases(t, proyecto)
    for r in lg:
        fa = fase_sub.get(r["Subfase"], "") or max((fases_ct.get(norm(r["Contrato"])) or {"": 0}).items(), key=lambda z: z[1])[0] or "Sin fase"
        if r["Tipo"] == "Adicional" and r["Estado"] == "Aprobado": q = (fa, "SC"); nuevo[q] = nuevo.get(q, 0.0) + max(0.0, r["Monto"] - vals.get((norm(r["Contrato"]), r["Numero"]), 0.0))
        elif r["Tipo"] == "Adicional" and r["Estado"] in ("En evaluación", "Observado"): evalua += r["Monto"]
        elif r["Tipo"] == "Deductivo" and r["Estado"] == "Aprobado":  # lo que sale del contrato vuelve a quedar por contratar, a precio meta
            q = (fa, "SC"); x = min(r["Monto"], por.get(q, 0.0)); por[q] = por.get(q, 0.0) - x; cub[q] = max(0.0, cub.get(q, 0.0) - x)
    mats, av_m = materiales_a_precio(t, proyecto); pm = {}
    for r in mats: a = pm.setdefault(r["Fase"], [0.0, 0.0]); a[0] += r["Meta_Total"]; a[1] += r["Real_Total"]
    # Staff: lo gastado en cada uno de los tres últimos meses cerrados.
    ult, mes_ci = _im(corte + timedelta(days=1)) - 1, {}
    for f, r, v, x, *_ in costos:
        if x and r == "MO" and str(tipo_fase.get(f, "")).upper() == "CI" and ult - 2 <= _im(x) <= ult: a = mes_ci.setdefault(f, {}); a[_im(x)] = a.get(_im(x), 0.0) + v
    faltan = max(0.0, (hasta - corte).days / 30.4375) if hasta else 0.0
    for q in set(eac0) | set(por) | set(exc) | set(nuevo):
        f, k = q; s = max(0.0, eac0.get(q, 0.0) - costo.get(q, 0.0)); a, m, c = av_de(f) or 0.0, g_meta.get(q, 0.0), costo.get(q, 0.0)
        usa = min(s, cub.get(q, 0.0)); pon(q, "Contrato firmado", usa, por.get(q, 0.0)); pon(q, "Metrado de más", 0.0, exc.get(q, 0.0)); pon(q, "Adicional aprobado", 0.0, nuevo.get(q, 0.0)); s -= usa
        if s <= 0.004: continue
        ci = str(tipo_fase.get(f, "CD")).upper() == "CI"
        if k == "MAT" and f in pm and m > 0:
            x = min(s, s * min(1.0, pm[f][0] / m)); pon(q, "Precio de compra", x, x * pm[f][1] / pm[f][0]); s -= x
        if s <= 0.004: continue
        if ci and k == "MO" and len(mes_ci.get(f, {})) == 3 and faltan > 0: pon(q, "Gasto mensual", s, sum(mes_ci[f].values()) / 3 * faltan)
        elif not ci and k != "SC" and desde <= a < 0.999 and c >= 0.5 * m * a > 0: pon(q, "Tendencia", s, s * c / (m * a))
        else: pon(q, "Precio meta", s, s)
    todo = [x for xs in tr.values() for x in xs]; suma = lambda des, c: sum(x[c] for x in todo if x["De"] in des)
    rs, pct = [r for r in riesgos(t, proyecto) if r["Estado"] == "Abierto"], num(p["IMPREVISTOS_PCT"]); sin_precio = suma(("Precio meta", "Tendencia"), "Real")
    imp = {"Pct": pct, "Base": sin_precio, "Por_Pct": sin_precio * pct / 100, "Riesgos": sum(r["Prob_Pct"] / 100 * r["Impacto"] for r in rs), "Expuesto": sum(r["Impacto"] for r in rs), "N": len(rs), "En_Evaluacion": evalua}
    imp["Total"] = imp["Por_Pct"] + imp["Riesgos"] + imp["En_Evaluacion"]
    # Observaciones para revisar: casi siempre son un enlace mal puesto o un metrado que cambió.
    ex = {}
    for r in sc:
        if r["Exceso"] > max(500.0, 0.02 * r["Costo"]): a = ex.setdefault(r["Contrato"], [0.0, 0.0, []]); a[0] += r["Exceso"]; a[1] += r["Material_Exceso"]; a[2].append(r["Partida"].capitalize())
    for k, (e, mt, ps) in ex.items(): avisos.append(f"{k}: contrató más metrado que el del presupuesto por S/ {e:,.0f} ({', '.join(dict.fromkeys(ps))[:140]}). Revisa a qué partida está enlazado; si el metrado es real, falta un cambio de alcance" + (f" y llevaría además S/ {mt:,.0f} de material que no está en la proyección." if mt > 1 else "."))
    sueltos = sum(r["Costo"] for r in sc if not r["Fase"])
    if sueltos > 1: avisos.append(f"S/ {sueltos:,.0f} contratados no dicen a qué partida del presupuesto corresponden: suman al costo sin una meta con qué compararse.")
    meta_t, con_precio = sum(x["Meta"] for x in todo), suma(("Contrato firmado", "Precio de compra", "Gasto mensual"), "Meta")
    pasos = [("Contratos firmados", ("Contrato firmado",)), ("Metrado contratado de más", ("Metrado de más",)), ("Adicionales de SC aprobados", ("Adicional aprobado",)), ("Materiales a precio de compra", ("Precio de compra",)), ("Staff al gasto mensual", ("Gasto mensual",)), ("Tendencia de la obra", ("Tendencia",)), ("Sin contrato ni precio real", ("Precio meta",))]
    return {"tramos": tr, "pasos": [{"Paso": n, "Meta": suma(d, "Meta"), "Real": suma(d, "Real")} for n, d in pasos], "imprevistos": imp, "contratos": sc, "materiales": mats, "avisos": avisos + av_m, "con_precio": con_precio / meta_t if meta_t > 0 else None, "saldo_meta": meta_t}

def resumen_compra_sc(filas):
    """Una fila por contrato: la meta de lo que contrató, su precio y la diferencia."""
    out = {}
    for r in filas:
        a = out.setdefault(r["Contrato"], {"Contrato": r["Contrato"], "SC": r["SC"], "Meta": 0.0, "Contratado": 0.0, "Exceso": 0.0, "Sin_Meta": 0.0, "Todo_Costo": False}); m = sum(r["Meta"].values())
        a["Meta"] += m; a["Contratado"] += r["Costo"]; a["Exceso"] += r["Exceso"]; a["Sin_Meta"] += r["Costo"] if m <= 0 else 0.0; a["Todo_Costo"] |= r["Todo_Costo"]
    return [{**a, "Diferencia": a["Meta"] - a["Contratado"]} for a in out.values()]


# ---------------------------------------------------------------- tablero ejecutivo
RECURSOS = [("MO", "Mano de obra"), ("MAT", "Materiales"), ("EQ", "Equipos"), ("SC", "Subcontratos")]

def clave_obra(nombre): return re.sub(r"[^a-z0-9]", "", norm(nombre))

def codigo_obra(r):
    cod = re.sub(r"\D", "", str(r.get("Prefijo", "") or "")) or re.sub(r"\D", "", str(r.get("ID_Proyecto", "") or ""))
    return str(int(cod)).zfill(2) if cod else ""

def lista_proyectos(maestro):
    out = []
    if maestro is None or maestro.empty or "Nombre_Proyecto" not in maestro.columns: return out
    for i, (_, r) in enumerate(maestro.iterrows(), 1):
        nombre = str(r["Nombre_Proyecto"]).strip()
        if not nombre: continue
        cod = re.sub(r"\D", "", str(r.get("Prefijo", "") or "")) or re.sub(r"\D", "", str(r.get("ID_Proyecto", "") or "")) or str(i)
        out.append({"proyecto": str(int(cod)).zfill(2), "nombre": nombre, "ubicacion": str(r.get("Ubicacion", "") or "").strip(), "estado": str(r.get("Estado", "") or "").strip(),
                    "inicio": txt_fecha(r.get("Inicio")) or None, "fin": txt_fecha(r.get("Fin")) or None})
    return sorted(out, key=lambda x: x["proyecto"])

def _n_habil(f): s, d = divmod(f.toordinal() - 1, 7); return s * 6 + min(d, 6)  # cuántos días de lunes a sábado hay antes de esa fecha
def _de_habil(n): s, d = divmod(n, 6); return date.fromordinal(s * 7 + d + 1)

def curva_linea_base(partidas):
    """La curva S semanal con las fechas de las partidas: cada una avanza parejo en sus días hábiles, de lunes a sábado. partidas: (inicio, fin, monto). Devuelve [(domingo, parte acumulada)]."""
    ps = [(_n_habil(a), _n_habil(b + timedelta(days=1)), v) for a, b, v in partidas if a and b and v > 0]
    tot = sum(v for *_, v in ps)
    if tot <= 0: return []
    d, fin, out = domingo(min(_de_habil(a) for a, _, _ in ps)), max(b for _, b, _ in ps), []
    while not out or _n_habil(out[-1][0]) < fin:
        n = _n_habil(d); out.append((d, sum(v * min(1.0, max(0, n - a) / max(1, b - a)) for a, b, v in ps) / tot)); d += timedelta(days=7)
    return out

def mover_linea_base(t, proyecto, inicio):
    """El mismo planificado con otra fecha de inicio: cada partida conserva su duración y su lugar en la secuencia, contando días de lunes a sábado. La curva se calcula de nuevo y las fechas de paquetes y compras se corren igual.
    Devuelve ({hoja: filas de la obra}, {Inicio, Fin, Inicio_Antes, Fin_Antes, Plan_Hoy, Plan_Hoy_Antes, Dias}, error)."""
    part = del_proyecto(t.get("Partidas_Proyecto"), proyecto).to_dict(orient="records")
    fechas = [(a_fecha(p["Inicio_LB"]), a_fecha(p["Fin_LB"])) for p in part]
    con = [(a, b) for a, b in fechas if a and b]
    if not con: return {}, {}, "Esta obra todavía no tiene planificado. Primero carga su formato RS."
    if inicio.weekday() == 6: return {}, {}, "El planificado va de lunes a sábado: elige un día que no sea domingo."
    ini0, fin0 = min(a for a, _ in con), max(b for _, b in con)
    pasos = _n_habil(inicio) - _n_habil(ini0)
    corre = lambda f: _de_habil(_n_habil(f) + pasos) if pasos else f
    corre_fin = lambda f: _de_habil(_n_habil(f + timedelta(days=1)) - 1 + pasos) if pasos else f
    out = {"Partidas_Proyecto": [{**p, "Inicio_LB": corre(a).isoformat(), "Fin_LB": corre_fin(b).isoformat()} if a and b else p for p, (a, b) in zip(part, fechas)]}
    for hoja, cols in (("Paquetes_SC", ("Inicio_Obra", "Fecha_Limite")), ("Plan_Compras", ("Primera_Necesidad", "Fecha_Limite"))):
        filas = del_proyecto(t.get(hoja), proyecto).to_dict(orient="records")
        if filas: out[hoja] = [{**f, **{c: corre(a_fecha(f.get(c))).isoformat() for c in cols if a_fecha(f.get(c))}} for f in filas]
    montos = [num(p["Total_Meta"]) for p in part]
    curva = curva_linea_base([(a_fecha(p["Inicio_LB"]), a_fecha(p["Fin_LB"]), v) for p, v in zip(out["Partidas_Proyecto"], montos)])
    if curva: out["Curva_S"] = [{"Proyecto": proyecto, "Semana": n, "Fecha": f.isoformat(), "Plan_LB": round(v, 6), "Plan_Meta": round(v, 6)} for n, (f, v) in enumerate(curva, 1)]
    antes = sorted((a_fecha(f), num(v)) for f, v in zip(*[columna(del_proyecto(t.get("Curva_S"), proyecto), c) for c in ("Fecha", "Plan_LB")]) if a_fecha(f))
    return out, {"Inicio": corre(ini0), "Fin": corre_fin(fin0), "Inicio_Antes": ini0, "Fin_Antes": fin0, "Plan_Hoy": plan_a_la_fecha(curva, hoy()), "Plan_Hoy_Antes": plan_a_la_fecha(antes, hoy()), "Dias": pasos}, ""

def curva_de(proyecto, partidas):
    """Las filas de Curva_S que salen de las fechas y los montos de las partidas."""
    c = curva_linea_base([(a_fecha(p["Inicio_LB"]), a_fecha(p["Fin_LB"]), num(p["Total_Meta"])) for p in partidas])
    return [{"Proyecto": proyecto, "Semana": n, "Fecha": f.isoformat(), "Plan_LB": round(v, 6), "Plan_Meta": round(v, 6)} for n, (f, v) in enumerate(c, 1)]

def plan_a_la_fecha(curva, corte):
    # % de línea base a la fecha: entre dos fines de semana se reparte por días.
    previo_f, previo_v = None, 0.0
    for f, v in curva:
        if previo_f is None: previo_f = f - timedelta(days=7)
        if corte <= f: return max(0.0, previo_v + (v - previo_v) * max(0, (corte - previo_f).days) / max(1, (f - previo_f).days))
        previo_f, previo_v = f, v
    return previo_v

def calcular_ppc(rs):
    # Lo ejecutado sin estar programado no entra al PPC.
    c = columna(rs, "Cumplio").map(norm)
    si, no = int(c.isin(["si", "1", "true"]).sum()), int(c.isin(["no", "0", "false"]).sum())
    return si / (si + no) if si + no else None

def mapa_fases(t, proyecto):
    m = {}
    for hoja in ("Meta_Subfase", "Partidas_Proyecto"):
        x = del_proyecto(t.get(hoja), proyecto)
        if not x.empty: m.update(dict(zip(x["Subfase"].astype(str), x["Fase"].astype(str))))
    return m

def _recurso(x):
    # Acepta el código (SC) o el nombre (Subcontratos), por si alguien corrige la hoja a mano.
    x = norm(x)
    return next((k for k, n in RECURSOS if x and x in (norm(k), norm(n))), "")

def costos_detalle(t, proyecto, fase_sub):
    """Costo aprobado por (fase, recurso, monto, fecha, origen). Cada costo entra por un solo camino: lo comprado para almacén, cuando sale del kardex; el concreto, cuando se vacía."""
    filas = []
    th, sueltas = costo_tareo(t, proyecto)
    if not th.empty: filas += [(f, "MO", v, d, FUENTES[0]) for f, v, d in zip(columna(th, "Fase"), th["_costo"], th["_f"])]
    filas += [("", "MO", m, d, FUENTES[1]) for d, m in sueltas]
    pl = solo_aprobados(del_proyecto(t.get("Planilla_Semanal"), proyecto))
    if not pl.empty: filas += [(f, "MO", m, a_fecha(d), FUENTES[2]) for f, tp, m, d in zip(columna(pl, "Fase"), columna(pl, "Tipo").map(norm), cnum(pl, "Costo_Total"), columna(pl, "Fecha")) if tp == "staff"]
    valor, sin_costo = valorizar_kardex(t, proyecto), por_descontar(t, proyecto)
    if valor:
        mv = t["CS_Movimientos"]
        filas += [(mv.at[n, "Fase"], "MAT", v, a_fecha(mv.at[n, "Fecha"]), FUENTES[3]) for n, (v, _) in valor.items() if n not in sin_costo]
    vc = tabla_vaciados(t, proyecto)
    if not vc.empty: filas += [(f, "MAT", c, d, FUENTES[4]) for f, c, d in zip(columna(vc, "Fase"), vc["Costo"], vc["_f"])]
    cs = solo_aprobados(del_proyecto(t.get("CS_Compras"), proyecto))
    if not cs.empty:
        for f, m, dest, rec, cat, d, e in zip(columna(cs, "Fase"), cnum(cs, "Monto_Real"), columna(cs, "Destino"), columna(cs, "Recurso"), columna(cs, "Categoria"), columna(cs, "Fecha"), columna(cs, "Estado")):
            if m <= 0 or norm(dest).startswith(("almacen", "vaciado")) or norm(e) not in ("", "comprado", "recibido"): continue
            r = _recurso(rec) or _recurso(cat) or ("SC" if "servicio" in norm(cat) else "MAT")
            filas.append((f, r, m, a_fecha(d), FUENTES[5]))
    filas += [(f, r, v, d, FUENTES[6]) for f, v, d, r in costo_valorizado_sc(t, proyecto, fase_sub)]
    return [(str(f).strip(), r, float(v), d, o) for f, r, v, d, o in filas if abs(v) > 0.004]

def costos_reales(t, proyecto, fase_sub):
    """Costo aprobado por (fase, recurso, monto, fecha)."""
    return [x[:4] for x in costos_detalle(t, proyecto, fase_sub)]

def _limpio(d): return {k: v for k, v in d.items() if v is not None and not (isinstance(v, float) and (math.isnan(v) or math.isinf(v)))}

PARTES_TABLERO = ("proyectos", "kpis", "evolucion", "curva_s", "flujo", "flujo_detalle", "recursos", "fases", "puente", "desviaciones", "isp", "subcontratos", "cambios", "sc_estado", "sc_curva", "log_estado", "sc_incidencia", "rfi_espera", "rfi_curva", "ro_mes", "flujo_plazos")

def _tablero_obra(t, p, corte):
    """Lo que una obra aporta al tablero: (datos, avisos, recursos con costo bajo, cómo se llega al margen al término). Solo lee filas de esa obra, por eso se puede guardar y no rehacerlo cuando cambia otra."""
    d, avisos, bajos, termino = {k: [] for k in PARTES_TABLERO}, [], {}, {}
    cod, nombre = p["proyecto"], p["nombre"]
    meta, part = del_proyecto(t.get("Meta_Subfase"), nombre), del_proyecto(t.get("Partidas_Proyecto"), nombre)
    con_datos = not meta.empty
    d["proyectos"].append({**p, "con_datos": "Sí" if con_datos else "No"})
    # Contratos, cambios y RFI salen también en la obra que todavía no tiene presupuesto cargado.
    for destino, filas_g in zip(("sc_estado", "sc_curva", "log_estado", "sc_incidencia", "rfi_espera", "rfi_curva"), graficos_ot(t, nombre, corte).values()):
        d[destino] += [{"proyecto": cod, **{c.lower(): (txt_fecha(v) if isinstance(v, date) else v) for c, v in x.items()}} for x in filas_g]
    if not con_datos:
        d["kpis"].append({"proyecto": cod, "nombre": nombre, "cierre": corte.isoformat(), "tiene_datos": "No"})
        return d, avisos, bajos, termino
    for k, _ in RECURSOS: meta[k] = cnum(meta, f"Meta_{k}"); meta["C" + k] = cnum(meta, f"Cambio_{k}")
    fase_sub = mapa_fases(t, nombre)
    tipo_fase = dict(zip(meta["Fase"], meta["Tipo"]))
    venta, aprob, venta_f, venta_de = venta_obra(t, nombre, meta)
    meta_orig = float(sum(meta[k].sum() for k, _ in RECURSOS))
    meta_vig = meta_orig + float(sum(meta["C" + k].sum() for k, _ in RECURSOS))

    # Avance: metrado aprobado o valorizado de cada partida por su precio meta.
    av_fase, avance, ganado_dia, total_part, hecho_item, gan_mes, tot_fase = {}, None, {}, 0.0, {}, {}, {}
    rs = avance_aprobado(t, nombre)
    if not part.empty:
        part["Met"], part["Tot"] = cnum(part, "Metrado"), cnum(part, "Total_Meta")
        total_part = float(part["Tot"].sum())
        info = {str(i): (f, m, v) for i, f, m, v in zip(part["Item"], part["Fase"], part["Met"], part["Tot"])}
        if not rs.empty and total_part > 0:
            rs["_f"], rs["_m"], rs["_i"], rs["_k"], et = columna(rs, "Fecha").map(a_fecha), cnum(rs, "Metrado_Real"), columna(rs, "Codigo_Partida").astype(str).str.strip(), clave_etapas(rs), etapas_partida(t, nombre)
            rv = rs[rs["_i"].isin(info) & rs["_f"].notna()].sort_values("_f")
            rv = rv[rv["_f"] <= corte]
            hecho, gan_fase = {}, {}
            for i, f, m, k in zip(rv["_i"], rv["_f"], rv["_m"], rv["_k"]):
                fase, met, tot = info[i]
                if met <= 0: continue
                h = hecho.setdefault(i, {}); antes = hecho_partida(et.get(i), met, h); h[k] = h.get(k, 0.0) + m
                g = (hecho_partida(et.get(i), met, h) - antes) * tot
                gan_fase[fase] = gan_fase.get(fase, 0.0) + g; ganado_dia[f] = ganado_dia.get(f, 0.0) + g; gan_mes[(fase, _im(f))] = gan_mes.get((fase, _im(f)), 0.0) + g
            if len(rv):
                avance = sum(gan_fase.values()) / total_part
                hecho_item = {i: hecho_partida(et.get(i), info[i][1], h) for i, h in hecho.items()}
                tot_fase = part.groupby("Fase")["Tot"].sum().to_dict()
                av_fase = {f: gan_fase.get(f, 0.0) / v for f, v in tot_fase.items() if v > 0}
            sin_codigo = int((~rs["_i"].isin(info)).sum())
            if sin_codigo: avisos.append(f"{nombre}: {sin_codigo} registros de avance aprobados no tienen partida del presupuesto y no suman al avance.")

    curva = sorted((a_fecha(f), num(a), num(b), int(num(s))) for f, a, b, s in zip(*[columna(del_proyecto(t.get("Curva_S"), nombre), c) for c in ("Fecha", "Plan_LB", "Plan_Meta", "Semana")]) if a_fecha(f))
    avance_plan = plan_a_la_fecha([(f, a) for f, a, _, _ in curva], corte) if curva else None
    for f, a, b, s in curva:
        real = None
        if avance is not None and f - timedelta(days=6) <= corte and total_part > 0: real = round(sum(v for x, v in ganado_dia.items() if x <= f) / total_part, 6)
        d["curva_s"].append(_limpio({"proyecto": cod, "semana": s, "fecha": f.isoformat(), "plan_lb": a, "plan_meta": b, "real": real}))

    # Costo real y proyección por fase y recurso.
    costo, costo_mes = {}, {}
    costos = costos_detalle(t, nombre, fase_sub)
    for f, r, v, x, _ in costos:
        if x and x > corte: continue
        f = f if f in tipo_fase else (f or "Sin fase")
        costo[(f, r)] = costo.get((f, r), 0.0) + v
        if x and (x.year, x.month) == (corte.year, corte.month): costo_mes[f] = costo_mes.get(f, 0.0) + v
    costo_real = sum(costo.values()) if costo else None
    g_meta = {(f, k): float(v) for k, _ in RECURSOS for f, v in (meta[k] + meta["C" + k]).groupby(meta["Fase"]).sum().items()}
    g_orig = {(f, k): float(v) for k, _ in RECURSOS for f, v in meta[k].groupby(meta["Fase"]).sum().items()}
    for f, x in traslado_casa(t, nombre).items():  # la meta de lo que hace personal de casa se compara con su planilla, no con subcontratos
        for g in (g_meta, g_orig): g[(f, "MO")] = g.get((f, "MO"), 0.0) + x; g[(f, "SC")] = g.get((f, "SC"), 0.0) - x
    def av_de(f): return av_fase.get(f, avance if str(tipo_fase.get(f, "")).upper() == "CI" else None)
    eac0 = {}
    for f, k in set(g_meta) | set(costo):
        m, c, a = g_meta.get((f, k), 0.0), costo.get((f, k), 0.0), av_de(f)
        # Sin costo cargado se mantiene la meta: suponer costo cero daría un ahorro falso. Con costo y sin avance aprobado, también, hasta que el costo pase de la meta.
        eac0[(f, k)] = m if abs(c) < 0.005 else (c + m * (1 - a) if a else max(m, c))
    # Lo que falta deja de costar lo que decía la meta cuando ya hay un contrato, una compra, un gasto mensual o una tendencia.
    sin_datos = avance is None and not costos
    cal = calendario_obra(part, p, corte, sin_datos, hecho_item)
    tm = termino[nombre] = proyectar_saldo(t, nombre, corte, g_meta, costo, eac0, av_de, tipo_fase, costos, cal["hasta"] if cal else a_fecha(p["fin"]))
    cambia = {q: sum(x["Real"] - x["Meta"] for x in xs) for q, xs in tm["tramos"].items()}
    eac, imprev = {q: eac0.get(q, 0.0) + cambia.get(q, 0.0) for q in set(eac0) | set(cambia)}, tm["imprevistos"]["Total"]
    cruzadas = sorted({f[:2] for (f, k), c in costo.items() if c > g_meta.get((f, k), 0.0) + 0.5 and any(m > 0.5 and x == f and costo.get((x, q), 0.0) == 0 for (x, q), m in g_meta.items())})
    if cruzadas: avisos.append(f"{nombre}: en las fases {', '.join(cruzadas)} hay un recurso que ya gastó más que su meta y otro sin ningún costo. Revisa si alguna compra quedó en el recurso equivocado, porque infla el costo proyectado.")
    eac_tot = sum(eac.values()) + imprev
    ganado_c = costo_c = 0.0
    sin_costo = []
    for i, f in enumerate(sorted(set(tipo_fase) | {f for f, _ in eac})):
        mf, cf, ef, a = sum(g_meta.get((f, k), 0) for k, _ in RECURSOS), sum(costo.get((f, k), 0) for k, _ in RECURSOS), sum(eac.get((f, k), 0) for k, _ in RECURSOS), av_de(f)
        if a and cf <= 0 and str(tipo_fase.get(f, "")).upper() != "CI": sin_costo.append(f[:2])
        if a and cf > 0: ganado_c += mf * a; costo_c += cf
        vf = venta_f.get(f, 0.0)
        d["fases"].append(_limpio({"proyecto": cod, "fase": f[:2] if f[:2].isdigit() else "—", "descripcion": f[4:] if f[:2].isdigit() else f, "venta": vf if venta > 0 else None, "venta_ganada": vf * a if venta > 0 and a is not None else None, "avance": a,
                                   "meta_vigente": round(mf, 2), "costo_real": round(cf, 2) if costo else None, "costo_mes": round(costo_mes.get(f, 0), 2) if costo else None, "eac": round(ef, 2), "variacion": round(mf - ef, 2),
                                   "margen": round(vf - ef, 2) if venta > 0 else None, "cpi": round(mf * a / cf, 3) if a and cf > 0 else None}))
        if ef - mf > 0.5: d["desviaciones"].append({"proyecto": cod, "subfase": f[:2], "descripcion": f[4:], "variacion": round(mf - ef, 2), "eac": round(ef, 2), "meta_vigente": round(mf, 2)})
    if imprev > 0.5: d["fases"].append({"proyecto": cod, "fase": "—", "descripcion": "Imprevistos", "meta_vigente": 0.0, "eac": round(imprev, 2), "variacion": -round(imprev, 2)})
    if sin_costo: avisos.append(f"{nombre}: las fases {', '.join(sin_costo)} tienen avance pero ningún costo aprobado; lo ejecutado se cuenta a precio meta.")
    for tipo, etq in (("CD", "Directo"), ("CI", "Indirecto")):
        for k, rec in RECURSOS:
            fs = [f for f in set(x for x, _ in eac) if (str(tipo_fase.get(f, "CD")).upper() == "CI") == (tipo == "CI")]
            mv_, mo_, ev_, cv_ = (sum(q.get((f, k), 0.0) for f in fs) for q in (g_meta, g_orig, eac, costo))
            if max(abs(mv_), abs(ev_), abs(cv_)) < 0.5: continue
            d["recursos"].append({"proyecto": cod, "clave": f"{etq}-{rec}", "tipo": etq, "recurso": rec, "costo_real": round(cv_, 2), "saldo": round(ev_ - cv_, 2), "eac": round(ev_, 2), "meta_vigente": round(mv_, 2), "meta_original": round(mo_, 2), "variacion": round(mv_ - ev_, 2)})
    if imprev > 0.5: d["recursos"].append({"proyecto": cod, "clave": "Imprevistos", "tipo": "Imprevistos", "recurso": "Imprevistos", "costo_real": 0.0, "saldo": round(imprev, 2), "eac": round(imprev, 2), "meta_vigente": 0.0, "meta_original": 0.0, "variacion": -round(imprev, 2)})

    # Productividad y PPC.
    tab_isp, r_isp = isp_subfases(t, nombre, corte)
    hhp, hhr = (r_isp["ganadas"], r_isp["invertidas"]) if r_isp["ganadas"] is not None else (0.0, 0.0)
    for r in tab_isp.to_dict(orient="records"):
        d["isp"].append(_limpio({"proyecto": cod, "partida": r["Subfase"], "descripcion": r["Nombre"] or r["Subfase"], "ip_venta": r["IP_Venta"], "ip_meta": r["IP_Meta"], "ip_acum": r["IP_Real"], "hh_acum": r["HH_Invertidas"], "hh_gp_acum": r["HH_GP"], "estado": r["Estado"]}))
    # Los tareos de antes, sin subfase ni partida, se comparan con sus HH programadas, si las tienen.
    th = _tareo(t, nombre)
    if not th.empty:
        th = th[(th["_s"] == "") & (th["_f"] <= corte)].copy()
        th["P"] = cnum(th, "HH_Plan")
        for f, g in th.groupby(columna(th, "Fase").astype(str)):
            g, gp = g[g["P"] > 0], None
            r_hh = float(th.loc[columna(th, "Fase").astype(str) == f, "_hh"].sum())
            if len(g): gp = float(g["P"].sum() - g["_hh"].sum()); hhp += float(g["P"].sum()); hhr += float(g["_hh"].sum())
            d["isp"].append(_limpio({"proyecto": cod, "partida": f[:2] if f[:2].isdigit() else "—", "descripcion": (f[4:] if f[:2].isdigit() else (f or "Sin fase")) + " (sin partida)", "hh_acum": round(r_hh, 1), "hh_gp_acum": round(gp, 1) if gp is not None else None, "estado": "Sin partida" if gp is None else ("En meta" if gp >= 0 else "Sobre meta")}))
    if r_isp["hh"] and r_isp["hh_sin_avance"] > r_isp["hh"] * 0.1: avisos.append(f"{nombre}: {r_isp['hh_sin_avance']:,.0f} de {r_isp['hh']:,.0f} HH de casa están en subfases sin avance in house aprobado; suman al costo, pero no dan HH ganadas.")
    if r_isp["sin_ratio"]: avisos.append(f"{nombre}: {len(r_isp['sin_ratio'])} partidas con avance in house no tienen ratio meta; sus HH ganadas no se pueden calcular.")
    sin_precio = sum(o == "Sin precio" for _, o in valorizar_kardex(t, nombre).values()); con_meta = sum(o == "Precio meta" for _, o in valorizar_kardex(t, nombre).values())
    if sin_precio: avisos.append(f'{nombre}: {sin_precio} {"salida de almacén no tiene precio y entra" if sin_precio == 1 else "salidas de almacén no tienen precio y entran"} al costo en cero. Regístralo en Ingresos y salidas, pestaña Precios.')
    if con_meta: avisos.append(f"{nombre}: {con_meta} salidas de almacén se valorizaron con el precio meta, porque su ingreso no tiene precio.")
    vac = tabla_vaciados(t, nombre)
    if not vac.empty:
        for r in resumen_concreto(vac, ["Etapa"]).to_dict(orient="records"):
            if r["Estado"] == "Sobre lo presupuestado": avisos.append(f"{nombre}: el desperdicio de concreto en {r['Etapa'].lower()} va en {r['Desperdicio_Pct']:.1f} % ({r['Desperdicio']:,.1f} m³, S/ {r['Perdida']:,.0f}) y lo presupuestado es {r['Ppto_Pct']:g} %.")
    ppc, rs = None, solo_aprobados(del_proyecto(t.get("RS_Campo"), nombre))
    if not rs.empty:
        rs["_f"] = columna(rs, "Fecha").map(a_fecha)
        rf = rs[rs["_f"].notna()]
        rf = rf[rf["_f"] <= corte]
        if len(rf):
            lunes = max(rf["_f"]); lunes -= timedelta(days=lunes.weekday())
            u = rf[rf["_f"].map(lambda x: lunes <= x <= lunes + timedelta(days=6))]
            ppc = calcular_ppc(u)

    cambios = del_proyecto(t.get("Cambios_Alcance"), nombre)
    for _, r in cambios.iterrows():
        d["cambios"].append({"proyecto": cod, "numero": r.get("Numero"), "fecha": txt_fecha(r.get("Fecha")), "tipo": r.get("Tipo"), "subfase": r.get("Subfase"), "descripcion": r.get("Descripcion"), "meta_total": num(r.get("Meta_Total")),
                             "venta_solicitada": num(r.get("Venta_Solicitada")), "venta_aprobada": num(r.get("Venta_Aprobada")), "estado": r.get("Estado")})
    for r in log_ot(t, nombre, corte):
        if r["Tipo"] != "RFI" and r["_Fila"] and r["Estado"] != "Anulado": d["cambios"].append({"proyecto": cod, "numero": r["Numero"], "fecha": txt_fecha(r["Fecha"]), "tipo": r["Tipo"], "subfase": r["Subfase"] or "—", "descripcion": r["Asunto"] + (f" ({r['SC']})" if r["SC"] else ""), "meta_total": -r["Monto"] if r["Tipo"] == "Deductivo" else r["Monto"], "venta_solicitada": 0.0, "venta_aprobada": 0.0, "estado": r["Estado"]})
    con, ct_app = del_proyecto(t.get("Contratos_SC"), nombre), {k: c for k, c in contratos_sc(t, nombre).items() if c["En_App"]}
    contratados = (set(columna(con, "Paquete").astype(str)) if not con.empty else set()) | {c["Paquete"] for c in ct_app.values()}
    for c in ct_app.values(): d["subcontratos"].append({"proyecto": cod, "contrato": c["Contrato"], "subcontratista": c["SC"], "subfase": "—", "alcance": f"{c['SC']} · {c['Alcance']}".strip(" ·"), "vigente": c["Vigente"], "valorizado": c["Valorizado"], "saldo": c["Saldo"], "avance": c["Avance_Pct"] / 100, "estado": c["Estado"]})
    for _, r in con.iterrows():
        if norm(_dato(r.get("Contrato"))) in ct_app: continue
        v, z = num(r.get("Vigente")), num(r.get("Valorizado"))
        d["subcontratos"].append({"proyecto": cod, "contrato": r.get("Contrato"), "subcontratista": r.get("Subcontratista"), "subfase": r.get("Subfase"), "alcance": r.get("Alcance"), "vigente": v, "valorizado": z, "saldo": v - z,
                                  "avance": z / v if v > 0 else 0, "resultado_compra": num(r.get("Resultado_Compra")), "estado": r.get("Estado")})
    for _, r in del_proyecto(t.get("Paquetes_SC"), nombre).iterrows():
        if r.get("Paquete") in contratados or not str(r.get("Se_Registra_En", "")).lower().startswith("subcontrat"): continue
        d["subcontratos"].append({"proyecto": cod, "contrato": r.get("Paquete"), "subfase": "—", "alcance": f"{r.get('Nombre')} (meta S/ {num(r.get('Meta_SC')):,.0f})", "estado": "Por contratar"})
    cierres = del_proyecto(t.get("Cierres_Mensuales"), nombre)
    for _, r in cierres.iterrows():
        f = txt_fecha(r.get("Cierre"))
        if f: d["evolucion"].append(_limpio({"proyecto": cod, "cierre": f, "eac": num(r.get("EAC")), "meta_vigente": num(r.get("Meta_Vigente")), "costo_real": num(r.get("Costo_Real"), None), "cpi": num(r.get("CPI"), None), "margen_proyectado": num(r.get("Margen_Proyectado"), None), "pct_margen": num(r.get("Pct_Margen"), None)}))

    if avance is not None and avance_plan and avance_plan > 0.05 and avance < avance_plan * 0.3:
        avisos.append(f"{nombre}: el avance aprobado es {avance:.1%} y la línea base va en {avance_plan:.1%}. Si la obra ya venía trabajando, carga su avance acumulado en «Cargar formatos SEM-PMO»; mientras tanto su SPI no es real.")
    spi = avance / avance_plan if avance is not None and avance_plan and avance_plan > 0.0005 else None
    # Margen mes a mes (RO) y flujo de caja, los dos sobre el mismo calendario.
    p_obra, ritmo, conc, caja, tab_ro = parametros(t, nombre), None, {}, [], []
    if not cal: avisos.append(f"{nombre}: sin fechas de línea base no se puede proyectar el flujo de caja.")
    else:
        falta, sin_reg = por_gastar(cal, tipo_fase, g_meta, costo, eac0, av_de)
        extra, por_mes = {q: {m: v * x for m, x in pesos_mes(cal, tipo_fase, q[0]).items()} for q, v in cambia.items() if abs(v) > 0.004}, {}
        for w in falta.values():
            for m, x in w.items(): por_mes[m] = por_mes.get(m, 0.0) + x
        por_mes = por_mes or dict(cal["lineal"]) or {_im(cal["desde"]): 1.0}; peso_t = sum(por_mes.values())
        previo = min([_im(f) for f in ganado_dia] or [_im(x) for *_, x, _ in costos if x and x <= corte] or [_im(min(cal["ini"], corte))])
        serie = margen_mensual(corte, previo, g_meta, venta_f, costos, tipo_fase, gan_mes, tot_fase, total_part, avance, falta, extra, {m: imprev * x / peso_t for m, x in por_mes.items()} if imprev > 0.004 else {})
        # Recursos con costo registrado que no llega ni a la mitad de lo ejecutado: casi siempre es costo que falta registrar, no ahorro.
        bajos[nombre] = sorted(((f, dict(RECURSOS).get(r, r), costo[f, r], v * min(1.0, av_de(f))) for (f, r), v in g_meta.items() if av_de(f) and costo.get((f, r), 0.0) >= 0.005 and v * min(1.0, av_de(f)) - 2 * costo[f, r] > 0.001 * meta_vig), key=lambda x: x[2] - x[3])
        # La tendencia usa el rendimiento de hoy. No se calcula con menos de 5 % de avance ni si más del 20 % de lo ejecutado está sin su costo: daría un ahorro que no existe.
        gan_h, cos_h, reg_h = (sum(x[c] for (_, tipo), x in serie.items() if tipo == "Real") for c in ("ganado", "costo", "por_registrar"))
        hueco = reg_h + sum(v - c for *_, c, v in bajos[nombre])
        ritmo = gan_h / (cos_h + reg_h) if avance is not None and avance >= 0.05 and cos_h + reg_h > 0 and gan_h > 0 and hueco <= 0.2 * gan_h else None
        tab_ro = tabla_margen(serie, ritmo)
        v_mes = {}
        for (m, tipo), x in serie.items():  # al propietario solo se le cobra lo que tiene avance aprobado; lo demás, desde el mes siguiente al corte
            v_mes[m] = v_mes.get(m, 0.0) + x["venta_avance"]
            if x["venta"] - x["venta_avance"] > 0.005 and tipo == "Real": z = _im(cal["desde"]); v_mes[z] = v_mes.get(z, 0.0) + x["venta"] - x["venta_avance"]
        pagos = pagos_obra(t, nombre, corte, cal, previo, tipo_fase, costos, *ajustar_falta(falta, sin_reg, extra))
        meses, conc, real_h, av_f = flujo_obra(t, nombre, corte, cal, pagos, sin_datos, venta, v_mes)
        avisos += av_f
        caja = tabla_flujo(meses, conc, real_h, num(p_obra["CAJA_INICIAL"]))
        if venta > 0:
            r_c, tx_c = resumen_caja(caja), texto_cobro(p_obra)
            un_plazo = next((n_d for n_d in PLAZOS_COBRO if tx_c == f"a {n_d} días"), None)  # el plazo configurado no se repite entre las alternativas
            d["flujo_plazos"].append({"proyecto": cod, "plazo": "Configurado: " + tx_c, "dias": un_plazo, "actual": "Sí", **r_c})
            for n_d in PLAZOS_COBRO:
                if n_d == un_plazo: continue
                ms, cc, rh, _ = flujo_obra(t, nombre, corte, cal, pagos, sin_datos, venta, v_mes, {"TRAMO1_PCT": 100, "TRAMO1_DIAS": n_d, "TRAMO2_DIAS": n_d, "FACTORING": "NO"})
                d["flujo_plazos"].append({"proyecto": cod, "plazo": f"A {n_d} días", "dias": n_d, "actual": "No", **resumen_caja(tabla_flujo(ms, cc, rh, num(p_obra["CAJA_INICIAL"])))})
    d["ro_mes"] += [{"proyecto": cod, **x} for x in tab_ro]
    d["flujo"] += [{"proyecto": cod, **x} for x in caja]
    d["flujo_detalle"] += [{"proyecto": cod, "mes": x["mes"], "orden": o, "concepto": c, "monto": round(conc[c][j], 2), "tipo": x["tipo"]} for j, x in enumerate(caja) for o, c in enumerate(CONCEPTOS_CAJA, 1) if any(abs(v) >= 1 for v in conc[c])]
    peor = min(caja, key=lambda x: x["saldo"], default=None)
    k = {"proyecto": cod, "nombre": nombre, "cierre": corte.isoformat(), "avance_real": avance, "avance_plan": avance_plan, "costo_real": costo_real, "eac": round(eac_tot, 2), "meta_vigente": round(meta_vig, 2), "meta_original": round(meta_orig, 2),
         "cpi": round(ganado_c / costo_c, 3) if costo_c > 0 else None, "spi": round(spi, 3) if spi is not None else None, "ip": round(hhp / hhr, 3) if hhr > 0 else None, "hh_gp_acum": round(hhp - hhr, 1) if hhr > 0 else None, "ppc": ppc,
         "fin_vigente": p["fin"] or (curva[-1][0].isoformat() if curva else None), "cambios_alcance": round(meta_vig - meta_orig, 2), "tiene_datos": "Sí",
         "caja_corte": next((x["saldo"] for x in caja if x["mes"][:7] == corte.isoformat()[:7]), None), "exposicion_max": min(0.0, peor["saldo"]) if peor else None, "mes_exposicion": peor["mes"] if peor and peor["saldo"] < 0 else None}
    hechos, mes_c = [x for x in tab_ro if x["tipo"] == "Real"], corte.isoformat()[:7]
    este = next((x for x in hechos if x["mes"][:7] == mes_c), {}) if hechos else {}
    k.update(_limpio({"margen_meta": round(meta_vig - eac_tot, 2), "margen_meta_pct": (meta_vig - eac_tot) / meta_vig if meta_vig else None, "ro_mes": este.get("margen", 0.0) if hechos else None, "ro_mes_pct": este["margen"] / este["ganado"] if este.get("ganado", 0) > 1 else None,
                      "ro_ac": hechos[-1]["margen_ac"] if hechos else None, "ro_ac_pct": hechos[-1]["margen_ac"] / hechos[-1]["ganado_ac"] if hechos and hechos[-1]["ganado_ac"] > 1 else None, "ro_tend": tab_ro[-1]["tend_ac"] if tab_ro else None, "ritmo": ritmo, "por_registrar": sum(x["por_registrar"] for x in hechos) if hechos else None}))
    if venta > 0:
        base = venta - aprob
        k.update(_limpio({"venta_de": venta_de, "ut_mes": este.get("utilidad") if hechos else None, "ut_mes_pct": este["utilidad"] / este["venta"] if este.get("venta", 0) > 1 else None, "ut_ac": hechos[-1]["utilidad_ac"] if hechos else None, "ut_ac_pct": hechos[-1]["utilidad_ac"] / hechos[-1]["venta_ac"] if hechos and hechos[-1]["venta_ac"] > 1 else None}))
        mg, mb = venta - eac_tot, base - meta_orig
        k.update({"venta": round(venta, 2), "venta_ganada": venta * avance if avance is not None else None, "eac_vs_base": eac_tot / venta - 1, "margen_proyectado": round(mg, 2), "pct_margen": mg / venta, "pct_margen_base": mb / base if base else None,
                  "margen_vs_base_pt": round((mg / venta - (mb / base if base else 0)) * 100, 2), "venta_aprobada_cambios": aprob})
        ef = {x["Paso"]: x["Meta"] - x["Real"] for x in tm["pasos"]}; sc_ef = ef["Contratos firmados"] + ef["Metrado contratado de más"] + ef["Adicionales de SC aprobados"]
        for o, (c, m, tt) in enumerate([("Margen línea base (meta original)", mb, "Sí"), ("Cambios de alcance", -(meta_vig - meta_orig), "No"), ("Venta aprobada por cambios", aprob, "No"), ("Ya ejecutado", meta_vig - sum(eac0.values()), "No"), ("Subcontratos firmados", sc_ef, "No"), ("Materiales a precio de compra", ef["Materiales a precio de compra"], "No"),
                                        ("Staff y tendencia", ef["Staff al gasto mensual"] + ef["Tendencia de la obra"], "No"), ("Imprevistos", -imprev, "No"), ("Margen proyectado", mg, "Sí")], 1):
            if tt == "Sí" or abs(m) >= 1: d["puente"].append({"proyecto": cod, "orden": o, "concepto": c, "monto": round(m, 2), "total": tt})
    k["imprevistos"] = round(imprev, 2)
    d["kpis"].append(_limpio(k))
    tm["ejecutado"] = meta_vig - sum(eac0.values()); tm["margen"] = meta_vig - eac_tot; tm["costo_real"] = costo_real or 0.0; tm["eac"] = eac_tot; tm["meta"] = meta_vig
    tm["por_registrar"] = k.get("por_registrar", 0.0); del tm["tramos"]
    return d, avisos, bajos, termino

def construir_tablero(t, corte=None, actualizado=None, memoria=None):
    corte, memoria = corte or hoy(), memoria or MemoriaTablero()
    d, avisos, bajos, termino = {k: [] for k in PARTES_TABLERO}, [], {}, {}
    for d_o, avisos_o, bajos_o, termino_o in memoria.obras(t, corte):
        for k in d: d[k] += d_o[k]
        avisos += avisos_o; bajos.update(bajos_o); termino.update(termino_o)
    # La cartera suma los saldos mes a mes: una obra que ya terminó mantiene su saldo final hasta el último mes de las demás.
    ultimo = max((x["mes"] for x in d["flujo"]), default=None)
    for cod in {x["proyecto"] for x in d["flujo"]}:
        z = max((x for x in d["flujo"] if x["proyecto"] == cod), key=lambda x: x["mes"])
        i = _im(a_fecha(z["mes"])) + 1
        while ultimo and _fin_mes(i).isoformat() <= ultimo: d["flujo"].append({**z, "mes": _fin_mes(i).isoformat(), "entra": 0.0, "sale": 0.0, "flujo": 0.0, "tipo": "Proyectado"}); i += 1
    return {"actualizado": actualizado or ahora().strftime("%d/%m/%Y %H:%M"), "datos": d, "avisos": avisos, "costo_bajo": bajos, "termino": termino}

# Lo que lleva cada sección cuando se muestra suelta en su pantalla: solo su obra y, en el RO, nada de la caja.
VISTAS = {"costos": ("proyectos", "kpis", "ro_mes", "puente", "recursos", "fases", "desviaciones", "evolucion"), "caja": ("proyectos", "kpis", "flujo", "flujo_detalle", "flujo_plazos")}

def html_tablero(plantilla, tablero, proyecto_nombre=None, vista=None):
    """Pone los datos en la plantilla del panel, sin tocar su diseño. Con «vista» deja una sola sección de esa obra, sin encabezado ni pestañas."""
    datos = {"actualizado": tablero["actualizado"], "datos": tablero["datos"]}
    pr = tablero["datos"]["proyectos"]
    elegido = next((p for p in pr if p["nombre"].strip().lower() == str(proyecto_nombre or "").strip().lower()), None)
    datos["proyecto"] = (elegido or next((p for p in pr if p["con_datos"] == "Sí"), pr[0] if pr else {"proyecto": "01"}))["proyecto"]
    datos["pestana"] = "proyecto" if elegido else "cartera"
    if vista:
        caja = {"caja_corte", "exposicion_max", "mes_exposicion"} if vista != "caja" else set()
        suyo = lambda q: [{c: v for c, v in x.items() if not (q == "kpis" and c in caja)} for x in tablero["datos"].get(q, []) if x["proyecto"] == datos["proyecto"]]
        datos.update(datos={q: suyo(q) if q in VISTAS[vista] else [] for q in tablero["datos"]}, vista=vista, pestana=vista)
    js = json.dumps(datos, ensure_ascii=False, default=str).replace("</", "<\\/").replace("\u2028", "").replace("\u2029", "")
    if '"__DATOS_TABLERO__"' not in plantilla: raise ValueError("Tablero_plantilla.html no tiene el lugar de los datos.")
    return plantilla.replace('"__DATOS_TABLERO__"', js, 1)

def filas_cierre(tablero, fin_mes, usuario):
    out = []
    for k in tablero["datos"]["kpis"]:
        if k.get("tiene_datos") != "Sí": continue
        g = lambda c, n=4: "" if k.get(c) is None else round(k[c], n)
        out.append({"Proyecto": k["nombre"], "Cierre": fin_mes.isoformat(), "Avance_Real": g("avance_real"), "Avance_Plan": g("avance_plan"), "Venta_Ganada": g("venta_ganada", 2), "Costo_Real": g("costo_real", 2), "EAC": g("eac", 2), "Meta_Vigente": g("meta_vigente", 2),
                    "Margen_Proyectado": g("margen_proyectado", 2), "Pct_Margen": g("pct_margen"), "CPI": g("cpi", 3), "SPI": g("spi", 3), "Archivado_Por": usuario, "Fecha_Archivo": ahora().strftime("%Y-%m-%d %H:%M")})
    return out


# ---------------------------------------------------------------- tareas del día y recordatorios
LETRAS = "LMXJVSD"

def limpiar_rol(rol): return re.sub(r"_+", "_", norm(rol).replace(".", "_")).strip("_")

def funcion(rol):
    r = limpiar_rol(rol)
    return FUNCION_ROL.get(r, "produccion" if "produccion" in r else r)

def rol_en(rol, lista):
    f = funcion(rol)
    return any(x and x in (limpiar_rol(rol), f, REPORTA_COMO.get(f)) for x in (limpiar_rol(p) for p in str(lista).split(",")))

def dia_habil(fecha):
    return sum(1 for i in range(1, fecha.day + 1) if date(fecha.year, fecha.month, i).weekday() < 5) if fecha.weekday() < 5 else 0

def toca_hoy(cfg, fecha):
    dias = str(cfg["Dias"]).upper().replace(" ", "")
    if norm(cfg["Frecuencia"]) == "mensual": return dia_habil(fecha) == int(num(dias))
    return LETRAS[fecha.weekday()] in dias.split(",")

def hora_limite(cfg, fecha):
    m = re.match(r"^(\d{1,2})[:.h](\d{2})", str(cfg["Hora_Limite"]).strip())
    h, mi = (int(m[1]), int(m[2])) if m else (18, 0)
    return datetime(fecha.year, fecha.month, fecha.day, min(h, 23), min(mi, 59))

def celular_wa(v):
    n = re.sub(r"\D", "", str(v or ""))
    return "51" + n if len(n) == 9 and n.startswith("9") else (n if 10 <= len(n) <= 15 else "")

def tabla_config(df):
    base = pd.DataFrame(CONFIG_DEFECTO, columns=COLS_CONFIG)
    if df is None or df.empty or not set(COLS_CONFIG).issubset(df.columns): return base
    return df[COLS_CONFIG].reset_index(drop=True)

def usuarios(df):
    out = []
    if df is None or df.empty: return out
    col = {norm(c): c for c in df.columns}
    g = lambda r, *n: next((str(r[col[x]]).strip() for x in n if x in col), "")
    for _, r in df.iterrows():
        if g(r, "email", "correo"): out.append({"email": g(r, "email", "correo").lower(), "nombre": g(r, "nombre"), "rol": g(r, "rol"), "proyecto": g(r, "proyecto_asignado"), "celular": celular_wa(g(r, "celular", "telefono", "whatsapp"))})
    return out

def quien_valida(us):
    """Devuelve la regla (hoja, email del autor, obra, si ya tiene conformidad) → función a la que le toca el registro."""
    rol_de, en_obra = {u["email"]: u["rol"] for u in us}, {}
    for u in us: en_obra.setdefault(u["proyecto"].strip().lower(), set()).add(funcion(u["rol"]))
    todas = set().union(*(en_obra.get(x, set()) for x in ("portafolio", "todas", "todos", "todas las obras")))
    def regla(hoja, autor, obra, con_conformidad=False):
        n, a = NIVEL.index(VALIDADOR[hoja]), funcion(rol_de.get(str(autor or "").strip().lower(), ""))
        hay = lambda x: x in en_obra.get(str(obra or "").strip().lower(), ()) or x in todas
        c = CONFORMIDAD.get(hoja)
        if c and not con_conformidad and a != c and hay(c): return c
        if a in NIVEL: n = max(n, min(NIVEL.index(a) + 1, 2))
        while n < 2 and not hay(NIVEL[n]): n += 1
        return NIVEL[n]
    return regla

OBRA_PARADA = r"iniciar|termin|cerrad|suspend|paraliz"  # estados en los que la obra no debe reportes

def tareas_del_dia(t, momento=None):
    """Una fila por persona y reporte que le toca hoy, con su estado."""
    momento = momento or ahora()
    fecha, lunes = momento.date(), momento.date() - timedelta(days=momento.weekday())
    us = usuarios(t.get("Usuarios_Roles"))
    regla = quien_valida(us)
    proy = {p["nombre"].lower(): p for p in lista_proyectos(t.get("Maestro_Proyectos"))}
    cumpl = t.get("Cumplimiento_Reportes")
    declarados = set()
    if cumpl is not None and not cumpl.empty:
        declarados = {(a_fecha(f), str(e).strip().lower(), str(c).strip().upper(), str(p).strip().lower(), str(m).startswith(REUNION)) for f, e, c, p, m in zip(*(columna(cumpl, k) for k in ("Fecha", "Email", "Codigo", "Proyecto", "Motivo")))}
    regs = {}
    for h in set(list(VALIDADOR) + ["Restricciones_Produccion"]):
        x = t.get(h)
        if x is None or x.empty: regs[h] = []; continue
        cf = "Fecha_Registro" if h == "Restricciones_Produccion" else "Fecha"
        regs[h] = list(zip(columna(x, cf).map(a_fecha), columna(x, "Registrado_Por").astype(str).str.strip().str.lower(), columna(x, "Proyecto").astype(str).str.strip().str.lower(), estado_validacion(x).str.lower(), columna(x, "Conforme_Por").map(lambda v: bool(_dato(v)))))
    filas = []
    for _, c in tabla_config(t.get("Config_Reportes")).iterrows():
        if norm(c["Activo"]) not in ("si", "x", "1", "true") or not toca_hoy(c, fecha): continue
        cod = str(c["Codigo"]).strip().upper()
        for u in us:
            # Validar y corregir dependen de los registros que haya, no solo de los roles puestos en Recordatorios.
            if not (rol_en(u["rol"], c["Rol_Responsable"]) or cod == "COR" or (cod == "VAL" and funcion(u["rol"]) in NIVEL)): continue
            alcance = u["proyecto"].lower() if u["proyecto"].lower() in proy else None
            if alcance and cod in ("RS", "TH", "KX", "RES") and re.search(OBRA_PARADA, proy[alcance]["estado"].lower()): continue
            detalle, desde = "", lunes if norm(c["Frecuencia"]) == "semanal" else fecha
            if cod in HOJA_REPORTE:
                # El avance, el tareo y las restricciones son de la obra: basta que alguien de ella los registre.
                ok = any(f and desde <= f <= fecha and (e == u["email"] or (alcance and cod in ("RS", "TH", "RES"))) and (not alcance or p == alcance) for f, e, p, *_ in regs[HOJA_REPORTE[cod][0]])
            elif cod in ("VAL", "COR"):
                n = 0
                for h in VALIDADOR:
                    for _, e, p, s, cf in regs[h]:
                        if alcance and p != alcance: continue
                        if cod == "COR": n += s == "observado" and e == u["email"]
                        elif s == "pendiente": n += funcion(u["rol"]) == regla(h, e, p, cf)
                if cod == "COR" and not n: continue
                ok, detalle = n == 0, (f"{n} por {'corregir' if cod == 'COR' else 'validar'}" if n else "")
            elif cod == "CIE":
                fin = fecha.replace(day=1) - timedelta(days=1)
                x = t.get("Cierres_Mensuales")
                ok = x is not None and not x.empty and any(f and (f.year, f.month) == (fin.year, fin.month) for f in columna(x, "Cierre").map(a_fecha))
                detalle = f"Cierre de {fin:%m/%Y}"
            else: ok = False
            if not ok and cod not in ("VAL", "COR"):
                # Lo semanal vale cualquier día de la semana, y la reunión de restricciones vale para toda la obra.
                decl = [r for f, e, k, p, r in declarados if k == cod and f and desde <= f <= fecha and (e == u["email"] or (r and alcance and p == alcance))]
                if decl: ok, detalle = True, "Reunión de la semana hecha" if any(decl) else "Declaró sin actividad"
            lim = hora_limite(c, fecha)
            resta = int((lim - momento).total_seconds() // 60)
            estado = "Cumplido" if ok else ("Vencido" if resta < 0 else ("Por vencer" if resta <= num(c["Aviso_Min"], 60) else "Pendiente"))
            filas.append({"Email": u["email"], "Nombre": u["nombre"], "Rol": u["rol"], "Celular": u["celular"], "Proyecto": u["proyecto"], "Codigo": cod, "Reporte": c["Reporte"], "Hora_Limite": lim.strftime("%H:%M"), "Estado": estado, "Minutos": resta, "Detalle": detalle})
    orden = {"Vencido": 0, "Por vencer": 1, "Pendiente": 2, "Cumplido": 3}
    return sorted(filas, key=lambda x: (orden[x["Estado"]], x["Hora_Limite"], x["Nombre"]))

# ---------------------------------------------------------------- Residencia: la obra de un vistazo
ESPERA = ["De hoy", "1 o 2 días", "3 días o más"]
REPORTES_DIA = [("RS", "Avance"), ("TH", "Tareo"), ("KX", "Almacén")]

def dias_esperando(r, corte=None):
    """Días que lleva esperando un registro, desde que se registró o se corrigió por última vez."""
    m = re.findall(r"(\d{4}-\d\d-\d\d) \d\d:\d\d (?:Registrado|Corregido)", str(r.get("Historial") or ""))
    f = a_fecha(m[-1]) if m else a_fecha(r.get("Fecha"))
    return max(0, ((corte or hoy()) - f).days) if f else 0

def por_aprobar(t, proyecto, corte=None, nivel=None):
    """Lo que espera aprobación o conformidad en la obra: {hoja: {N, Espera: [de hoy, 1 o 2 días, 3 o más], Dias: el más antiguo}}.
    Con nivel, solo lo que le toca a esa función; sin nivel, todo lo que normalmente valida Residencia."""
    regla, out = quien_valida(usuarios(t.get("Usuarios_Roles"))), {}
    for h, v in VALIDADOR.items():
        x = del_proyecto(t.get(h), proyecto)
        if x.empty: continue
        toca = lambda r: regla(h, r.get("Registrado_Por"), proyecto, conforme(r)) == nivel if nivel else (v == "residencia" or (CONFORMIDAD.get(h) == "residencia" and not conforme(r)))
        ds = [dias_esperando(r, corte) for r in x[estado_validacion(x).str.lower() == "pendiente"].to_dict(orient="records") if toca(r)]
        if ds: out[h] = {"N": len(ds), "Espera": [sum(d < 1 for d in ds), sum(1 <= d <= 2 for d in ds), sum(d > 2 for d in ds)], "Dias": max(ds)}
    return out

def efecto_aprobar(t, proyecto, corte=None):
    """Qué cambia en la obra si se aprueba todo lo que espera a Residencia: puntos de avance, valor ganado y costo que entra al RO."""
    corte, c, fs = corte or hoy(), con_pendientes(t, ["pendiente"]), mapa_fases(t, proyecto)
    t2 = {**t, **{h: c[h] for h, v in VALIDADOR.items() if v == "residencia" and c.get(h) is not None}}
    a, b = avance_partidas(t, proyecto, corte), avance_partidas(t2, proyecto, corte)
    vg, bac = (0.0, 0.0) if a.empty else (float(b["Valor_Ganado"].sum() - a["Valor_Ganado"].sum()), float(a["Total_Meta"].sum()))
    costo = lambda q: sum(v for *_, v, x, _ in costos_detalle(q, proyecto, fs) if not x or x <= corte)
    return {"Puntos": round(vg / bac * 100, 2) if bac else 0.0, "Valor_Ganado": round(vg, 2), "Costo": round(costo(t2) - costo(t), 2)}

def reportes_semana(t, proyecto, momento=None, dias=6):
    """Los últimos días de trabajo, sin domingos: si cada reporte diario se hizo y si ya está aprobado.
    Devuelve (días, [{Codigo, Reporte, Dias: [(estado, registros)]}])."""
    momento = momento or ahora(); corte, dd, f = momento.date(), [], momento.date()
    while len(dd) < dias:
        if f.weekday() != 6: dd.insert(0, f)
        f -= timedelta(days=1)
    part, cum, nom = del_proyecto(t.get("Partidas_Proyecto"), proyecto), t.get("Cumplimiento_Reportes"), str(proyecto).strip().lower()
    ini = min((x for x in columna(part, "Inicio_LB").map(a_fecha) if x), default=None) if not part.empty else None
    parada = any(p["nombre"].strip().lower() == nom and re.search(OBRA_PARADA, p["estado"].lower()) for p in lista_proyectos(t.get("Maestro_Proyectos")))
    dijo = set() if cum is None or cum.empty else {(str(c).strip().upper(), a_fecha(d)) for c, d, p in zip(columna(cum, "Codigo"), columna(cum, "Fecha"), columna(cum, "Proyecto")) if str(p).strip().lower() == nom}
    cfg, out = {str(c["Codigo"]).strip().upper(): c for _, c in tabla_config(t.get("Config_Reportes")).iterrows() if es_si(c["Activo"])}, []
    for cod, nombre in REPORTES_DIA:
        if cod not in cfg: continue
        x, hay = del_proyecto(t.get(HOJA_REPORTE[cod][0]), proyecto), {}
        if not x.empty:
            for d, e in zip(columna(x, "Fecha").map(a_fecha), estado_validacion(x).str.lower()):
                if e not in ("rechazado", "anulado"): hay.setdefault(d, []).append(e)
        def estado(d):
            es = hay.get(d, [])
            if es: return "Por validar" if "pendiente" in es else ("Observado" if "observado" in es else "Aprobado")
            if (cod, d) in dijo: return "Sin actividad"
            if parada or not toca_hoy(cfg[cod], d) or (ini and d < ini): return "No toca"
            return "Falta hoy" if d == corte and momento <= hora_limite(cfg[cod], d) else "Sin reporte"
        out.append({"Codigo": cod, "Reporte": nombre, "Dias": [(estado(d), len(hay.get(d, []))) for d in dd]})
    return dd, out

def por_atender(t, proyecto, tablero, corte=None):
    """Lo que el Residente tiene que mover en su obra, primero lo urgente: [{Nivel: Urgente o Atención, Tema, Detalle, Pagina}]. Todo sale de lo ya registrado."""
    corte, out = corte or hoy(), []
    s_, varios = lambda v: f"S/ {v:,.0f}", lambda xs, n=2: "; ".join(xs[:n]) + (f" y {len(xs) - n} más" if len(xs) > n else "")
    uno = lambda n, a, b: f"{n} {a if n == 1 else b}"
    def pon(urge, tema, detalle, pagina): out.append({"Nivel": "Urgente" if urge else "Atención", "Tema": tema, "Detalle": detalle, "Pagina": pagina})
    r = restricciones(t, proyecto, corte)
    for sit, tema in (("Vencida", ("restricción vencida", "restricciones vencidas")), ("Por confirmar", ("restricción por confirmar", "restricciones por confirmar")), ("Vence en 7 días", ("restricción vence en 7 días", "restricciones vencen en 7 días"))):
        q = r[r["Situacion"] == sit].to_dict(orient="records") if not r.empty else []
        if q: pon(sit == "Vencida", uno(len(q), *tema), varios([f"{x['Restriccion']} ({x['Responsable'] or 'sin responsable'})" for x in q]), "prod_restricciones")
    p = pedidos(t, proyecto)
    if not p.empty:
        q = [x for x in p[p["Pendiente"] > 0].to_dict(orient="records") if x["Para_Cuando"] and (x["Para_Cuando"] - corte).days <= 3]
        for tarde in (True, False):
            z = [x for x in q if (x["Para_Cuando"] < corte) == tarde]
            if z: pon(tarde, uno(len(z), "material pedido", "materiales pedidos") + (" sin entregar, fuera de fecha" if tarde else " para los próximos 3 días"), varios([f"{x['Material']}, {cant(x['Pendiente'])} {x['Unidad']} para el {x['Para_Cuando']:%d/%m}" for x in z]), "log_pedidos")
    q = [x for x in log_ot(t, proyecto, corte) if x["Tipo"] == "RFI" and x["Estado"] == "Vencido"]
    if q: pon(True, uno(len(q), "RFI sin respuesta a tiempo", "RFI sin respuesta a tiempo"), varios([f"{x['Numero']} {x['Asunto']}" for x in q]), "ot_log")
    e = existencias(t, proyecto, corte)
    for sit, urge, tema in (("Agotado", True, ("material agotado", "materiales agotados")), ("Urgente", False, ("material por acabarse", "materiales por acabarse"))):
        q = e[e["Situacion"] == sit].to_dict(orient="records") if not e.empty else []
        if q: pon(urge, uno(len(q), *tema), varios([x["Material"] + (f", alcanza {uno(int(x['Dias']), 'día', 'días')}" if x["Dias"] else "") for x in q], 3), "log_stock")
    a = avance_partidas(t, proyecto, corte)
    q = a[(a["Metrado"] > 0) & (a["Aprobado"] > a["Metrado"] * 1.001)].to_dict(orient="records") if not a.empty else []
    if q: pon(False, uno(len(q), "partida pasó", "partidas pasaron") + " el metrado del presupuesto", varios([f"{x['Item']} {x['Nombre']} ({x['Aprobado'] / x['Metrado'] * 100:.0f} %)" for x in q]), "prod_avance")
    v = resumen_concreto(tabla_vaciados(t, proyecto), ["Etapa"])
    q = v[v["Estado"] == "Sobre lo presupuestado"].to_dict(orient="records") if not v.empty else []
    if q: pon(False, "Desperdicio de concreto sobre lo presupuestado", varios([f"{x['Etapa']}: {x['Desperdicio_Pct']:.1f} % contra {x['Ppto_Pct']:g} %" for x in q], 3), "prod_concreto")
    i, _ = isp_subfases(t, proyecto, corte)
    q = i[pd.to_numeric(i["HH_GP"], errors="coerce") < -0.05].sort_values("HH_GP").to_dict(orient="records") if not i.empty else []
    if q: pon(False, uno(len(q), "subfase in house pierde HH", "subfases in house pierden HH"), varios([f"{x['Subfase']} {x['Nombre']}: {x['HH_GP']:,.0f} HH" for x in q]), "prod_isp")
    q = sum(ejecutado_sin_valorizar(t, proyecto, corte).values())
    if q > 1: pon(False, f"{s_(q)} ejecutados por SC sin valorizar", "Todavía no están en el costo del RO.", "ot_valorizaciones")
    k = next((x for x in tablero["datos"]["kpis"] if x["nombre"].strip().lower() == str(proyecto).strip().lower()), {})
    if (k.get("por_registrar") or 0) > 1: pon(False, f"{s_(k['por_registrar'])} ejecutados sin ningún costo registrado", "Falta su tareo, vale, vaciado o valorización; mientras tanto se cuentan a precio meta.", "ro_obra")
    return sorted(out, key=lambda x: x["Nivel"] != "Urgente")

def mensaje_wa(x):
    proyecto = f" de {x['Proyecto']}" if x["Proyecto"] and x["Codigo"] not in ("VAL", "CIE", "COR") else ""
    detalle = f" ({x['Detalle']})" if x["Detalle"] else ""
    cola = f"La hora límite fue a las {x['Hora_Limite']}." if x["Estado"] == "Vencido" else f"La hora límite es a las {x['Hora_Limite']}."
    return f"Hola {x['Nombre'].split(' ')[0]}, falta: {x['Reporte']}{proyecto}{detalle}. {cola} Regístralo en la app PMO SEMBRA."

def revisar_config(df):
    """Devuelve el primer error de la tabla de horarios, o None si está bien."""
    for _, r in df.iterrows():
        n, dias = r["Reporte"], str(r["Dias"]).upper().replace(" ", "")
        m = re.match(r"^(\d{1,2}):(\d{2})$", str(r["Hora_Limite"]).strip())
        if not m or int(m[1]) > 23 or int(m[2]) > 59: return f"{n}: escribe la hora límite como 18:00."
        if norm(r["Frecuencia"]) == "mensual":
            if not dias.isdigit() or not 1 <= int(dias) <= 20: return f"{n}: en Días va el número de día hábil del mes, por ejemplo 5."
        elif not dias or any(x not in LETRAS or len(x) != 1 for x in dias.split(",")): return f"{n}: en Días usa las letras L, M, X, J, V, S, D separadas por comas."
        if not 0 <= num(r["Aviso_Min"], -1) <= 720: return f"{n}: el aviso va de 0 a 720 minutos."
    return None

def meta_de(leido):
    # Monto de control que se muestra al cargar, para compararlo con el formato.
    t = leido["tablas"]
    suma = lambda filas, *cs: round(sum(f[c] for f in filas for c in cs), 2)
    if "Meta_Subfase" in t: return suma(t["Meta_Subfase"], "Meta_MO", "Meta_MAT", "Meta_EQ", "Meta_SC")
    for hoja, c in (("Partidas_Proyecto", "Total_Meta"), ("Paquetes_SC", "Meta_SC"), ("Plan_Compras", "Meta"), ("Insumos_Proyecto", "Meta_Total")):
        if hoja in t: return suma(t[hoja], c)
    return None
