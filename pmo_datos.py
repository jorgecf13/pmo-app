# Datos de la app PMO SEMBRA: lee los formatos SEM-PMO, arma el tablero y calcula las tareas del día.
# No usa Streamlit ni Google: recibe tablas y devuelve tablas, para poder probarlo por separado.
import io, json, math, re, unicodedata
from datetime import date, datetime, timedelta, timezone

import pandas as pd

LIMA = timezone(timedelta(hours=-5))
APROBADOS = ["aprobado", "aprobada", "ok", "validado"]
COLS_VALIDACION = ["Estado_Validacion", "Validado_Por", "Fecha_Validacion", "Comentario_Validacion"]

# Hojas que se llenan al cargar los formatos SEM-PMO de cada proyecto.
TABLAS_FORMATOS = {
    "Meta_Subfase": ["Proyecto", "Fase", "Subfase", "Descripcion", "Tipo", "Meta_MO", "Meta_MAT", "Meta_EQ", "Meta_SC", "Cambio_MO", "Cambio_MAT", "Cambio_EQ", "Cambio_SC", "Venta", "Venta_Aprobada"],
    "Partidas_Proyecto": ["Proyecto", "Item", "Fase", "Subfase", "Capitulo", "Partida", "Unidad", "Metrado", "PU_Meta", "Total_Meta", "Inicio_LB", "Fin_LB", "Dias_Habiles"],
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
    ["RS", "Reporte diario de avance", "campo, capataz", "Diario", "L,M,X,J,V,S", "18:00", 60, "Sí"],
    ["TH", "Tareo de horas hombre", "campo, capataz", "Diario", "L,M,X,J,V,S", "18:00", 60, "Sí"],
    ["KX", "Movimientos de almacén", "logistica", "Diario", "L,M,X,J,V,S", "17:30", 60, "Sí"],
    ["COR", "Corregir registros observados", "campo, capataz, logistica, produccion", "Diario", "L,M,X,J,V,S", "18:00", 60, "Sí"],
    ["VAL", "Validar registros pendientes", "produccion, pmo", "Diario", "L,M,X,J,V,S", "20:00", 60, "Sí"],
    ["RES", "Restricciones de la semana", "produccion", "Semanal", "V", "17:00", 120, "Sí"],
    ["CIE", "Cierre mensual del tablero", "pmo", "Mensual", "5", "18:00", 240, "Sí"],
]
HOJA_REPORTE = {"RS": ("RS_Campo", "Fecha"), "TH": ("TH_Tareo", "Fecha"), "KX": ("CS_Movimientos", "Fecha"), "RES": ("Restricciones_Produccion", "Fecha_Registro")}
# Quién valida cada hoja. Lo que registra el propio Ing. de Producción lo valida la PMO.
COLS_REGISTRO = COLS_VALIDACION + ["Id_Registro", "Historial"]
VALIDADOR = {"RS_Campo": "produccion", "TH_Tareo": "produccion", "CS_Compras": "pmo", "CS_Movimientos": "pmo", "CS_Recepciones": "pmo"}
# Función de cada rol en la app. La clave es el rol como se escribe en Usuarios_Roles, sin tildes, puntos ni mayúsculas.
# Un rol que no está aquí vale por su propio nombre. Si cambias esta lista, cambia también la de Recordatorios_WhatsApp.gs.
FUNCION_ROL = {
    "residente": "produccion", "residente_de_obra": "produccion", "ing_residente": "produccion", "ingeniero_residente": "produccion",
    "ingeniero_de_campo": "campo", "ing_de_campo": "campo",
    "jefe_de_almacen": "almacen", "almacenero": "almacen",
    "jefe_de_oficina_tecnica": "oficina_tecnica", "jefe_de_ssoma": "ssoma", "jefe_de_proyectos": "proyectos",
}
REPORTA_COMO = {"almacen": "logistica"}  # le tocan los mismos reportes, aunque vea menos pantallas
HOJAS_TABLERO = list(TABLAS_FORMATOS) + ["Maestro_Proyectos", "RS_Campo", "TH_Tareo", "CS_Compras", "CS_Movimientos", "Cierres_Mensuales"]
HOJAS_TAREAS = ["Maestro_Proyectos", "Usuarios_Roles", "Config_Reportes", "Cumplimiento_Reportes", "Cierres_Mensuales", "Restricciones_Produccion"] + list(VALIDADOR)


# ---------------------------------------------------------------- utilidades
def ahora():
    # El servidor de Streamlit está en hora UTC: sin esto, desde las 7 p. m. la app escribía la fecha de mañana.
    return datetime.now(LIMA).replace(tzinfo=None)

def hoy(): return ahora().date()

def norm(txt):
    s = unicodedata.normalize("NFKD", str(txt if txt is not None else "").strip().lower())
    return s.encode("ascii", "ignore").decode("ascii").replace(" ", "_").replace("-", "_")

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
    t = str(v).strip()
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
    if df is None or df.empty or "Proyecto" not in df.columns: return pd.DataFrame()
    return df[df["Proyecto"].astype(str).str.strip().str.lower() == str(proyecto).strip().lower()].copy()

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
        res = {"tipo": tipo, "archivo": nombre, "proyecto": proyecto, "prefijo": prefijo, "tablas": {}, "proyectos": []}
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
def avance_partidas(t, proyecto, corte=None):
    """Una fila por partida del presupuesto: metrado, lo aprobado, lo que espera validación y su avance contra la línea base."""
    corte = corte or hoy()
    part = del_proyecto(t.get("Partidas_Proyecto"), proyecto)
    if part.empty: return pd.DataFrame()
    acum = {}
    rs = del_proyecto(t.get("RS_Campo"), proyecto)
    if not rs.empty:
        for i, e, m, c in zip(columna(rs, "Codigo_Partida").astype(str).str.strip(), estado_validacion(rs).str.lower(), cnum(rs, "Metrado_Real"), columna(rs, "Cumplio").map(norm)):
            a = acum.setdefault(i, [0.0, 0.0, 0, 0, 0])
            if e in APROBADOS: a[0] += m; a[2] += 1; a[3] += c == "si"; a[4] += c in ("si", "no")
            elif e in ("pendiente", "observado"): a[1] += m
    filas = []
    for _, p in part.iterrows():
        i, met, ini, fin = str(p["Item"]).strip(), num(p["Metrado"]), a_fecha(p["Inicio_LB"]), a_fecha(p["Fin_LB"])
        a = acum.get(i, [0.0, 0.0, 0, 0, 0])
        plan = 0.0 if not ini or not fin or corte < ini else (1.0 if corte >= fin else ((corte - ini).days + 1) / ((fin - ini).days + 1))
        filas.append({"Item": i, "Fase": str(p["Fase"]), "Partida": p["Partida"], "Capitulo": p["Capitulo"], "Unidad": p["Unidad"], "Metrado": met, "Aprobado": round(a[0], 4), "Por_Validar": round(a[1], 4), "Saldo": round(met - a[0] - a[1], 4),
                      "Avance_Plan": round(plan * 100, 1), "Avance_Real": round(min(1.0, a[0] / met) * 100, 1) if met > 0 else 0.0, "Total_Meta": num(p["Total_Meta"]), "Inicio_LB": ini, "Fin_LB": fin, "Registros": a[2], "Cumplidas": a[3], "Programadas": a[4]})
    return pd.DataFrame(filas)

def avance_acumulado(df, partidas, proyecto, fecha):
    """Convierte la plantilla de avance acumulado en registros. Solo se registra lo que falta para llegar a lo escrito, así subirla dos veces no duplica."""
    if not {"Item", "Metrado_Acumulado"}.issubset(df.columns): raise ValueError("La plantilla debe tener las columnas Item y Metrado_Acumulado.")
    por_item, regs, errores = {r["Item"]: r for r in partidas.to_dict(orient="records")}, [], []
    for _, f in df.iterrows():
        item, v = _t(f["Item"]), f["Metrado_Acumulado"]
        if v is None or (isinstance(v, float) and math.isnan(v)) or _t(v) == "": continue
        p, q = por_item.get(item), num(v, None)
        if p is None: errores.append(f"El ítem {item} no está en el presupuesto de {proyecto}."); continue
        if q is None or q < 0: errores.append(f"Ítem {item}: «{v}» no es un metrado."); continue
        falta = round(q - p["Aprobado"] - p["Por_Validar"], 4)
        if abs(falta) < 0.001: continue
        if falta < 0: errores.append(f"Ítem {item}: escribiste {q:g} y ya hay {p['Aprobado'] + p['Por_Validar']:g} registrado.")
        else:
            regs.append({"Fecha": str(fecha), "Semana": f"{fecha.isocalendar()[0]}-W{fecha.isocalendar()[1]:02d}", "Proyecto": proyecto, "Fase": p["Fase"], "Codigo_Partida": item, "Partida": p["Partida"], "Unidad": p["Unidad"], "Metrado_Plan": 0, "Metrado_Real": falta,
                         "Avance_Plan": p["Avance_Plan"], "Avance_Real": round(min(1.0, q / p["Metrado"]) * 100, 1) if p["Metrado"] > 0 else "", "Cumplio": "No programado", "Comentario": "Avance acumulado a la fecha"})
    return regs, errores

def avance_fases(t, proyecto, corte=None):
    """Avance por fase, ponderado por la meta de cada partida. Sin partidas cargadas solo se puede medir el PPC."""
    p = avance_partidas(t, proyecto, corte)
    filas = []
    if not p.empty:
        for f, g in p.groupby("Fase"):
            peso = g["Total_Meta"].sum()
            real, plan = ((g[c] * g["Total_Meta"]).sum() / peso if peso > 0 else 0.0 for c in ("Avance_Real", "Avance_Plan"))
            filas.append({"Fase": f, "Avance_Real": round(real, 1), "Avance_Plan": round(plan, 1), "Brecha_Pt": round(real - plan, 1), "Meta": round(peso, 2), "Registros": int(g["Registros"].sum()), "PPC_Pct": round(g["Cumplidas"].sum() / g["Programadas"].sum() * 100, 1) if g["Programadas"].sum() else None,
                          "Semaforo": "Rojo" if real - plan < -5 else ("Ámbar" if real - plan < 0 else "Verde")})
        return pd.DataFrame(filas)
    rs = solo_aprobados(del_proyecto(t.get("RS_Campo"), proyecto))
    if rs.empty: return pd.DataFrame()
    for f, g in rs.groupby(columna(rs, "Fase").astype(str)):
        x = calcular_ppc(g)
        filas.append({"Fase": f, "Registros": len(g), "PPC_Pct": round(x * 100, 1) if x is not None else None})
    return pd.DataFrame(filas)

def tabla_stock(t, proyecto=None):
    """Existencia por obra y material: el conteo registrado más los movimientos aprobados después."""
    filas, clave = {}, lambda p, c: (str(p).strip().upper() or "SIN OBRA", str(c).strip().upper())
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
        for _, r in mov.sort_values("Fecha", key=lambda s: s.astype(str), kind="stable").iterrows():
            k = clave(r.get("Proyecto", ""), r.get("Codigo", ""))
            x = filas.setdefault(k, {**vacia(k), "Material": r.get("Material", ""), "Unidad": r.get("Unidad", "")})
            q, cu, tipo = num(r.get("Cantidad")), num(r.get("Costo_Unitario")), norm(r.get("Tipo_Movimiento"))
            if "entrada" in tipo:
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
        x["Stock_Minimo"], x["Costo_Promedio"] = x["Stock_Minimo"] or c.get("Stock_Minimo", 0.0), round(x["Costo_Promedio"] or c.get("Costo", 0.0), 4)
        x["Stock"] = round(x["Stock"], 4); x["Valorizado"] = round(x["Stock"] * x["Costo_Promedio"], 2)
        x["Estado"] = "Revisar: salió más de lo que entró" if x["Stock"] < 0 else ("Agotado" if x["Stock"] == 0 else ("Stock bajo" if x["Stock"] <= x["Stock_Minimo"] else "OK"))
        out.append(x)
    return pd.DataFrame(out)

def sumar_historial(registro, accion, usuario, comentario=""):
    previo = str(registro.get("Historial", "") or "").strip()
    return (previo + " | " if previo else "") + f"{ahora():%Y-%m-%d %H:%M} {accion} por {usuario}" + (f": {comentario}" if comentario else "")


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

def costos_reales(t, proyecto, fase_sub):
    """Costo aprobado por (fase, recurso). Lo comprado para almacén cuenta cuando sale del kardex, no dos veces."""
    filas = []
    th = solo_aprobados(del_proyecto(t.get("TH_Tareo"), proyecto))
    if not th.empty:
        th = th[~columna(th, "Categoria").astype(str).str.lower().str.contains("subcontrat")]
        filas += [(f, "MO", a * b, a_fecha(d)) for f, a, b, d in zip(columna(th, "Fase"), cnum(th, "HH_Real"), cnum(th, "Costo_HH"), columna(th, "Fecha"))]
    mv = solo_aprobados(del_proyecto(t.get("CS_Movimientos"), proyecto))
    if not mv.empty:
        for f, tm, c, d in zip(columna(mv, "Fase"), columna(mv, "Tipo_Movimiento"), cnum(mv, "Costo_Total"), columna(mv, "Fecha")):
            signo = 1 if "salida" in str(tm).lower() else (-1 if "devol" in str(tm).lower() else 0)
            if signo: filas.append((f, "MAT", signo * c, a_fecha(d)))
    cs = solo_aprobados(del_proyecto(t.get("CS_Compras"), proyecto))
    if not cs.empty:
        for f, m, dest, rec, cat, d, e in zip(columna(cs, "Fase"), cnum(cs, "Monto_Real"), columna(cs, "Destino"), columna(cs, "Recurso"), columna(cs, "Categoria"), columna(cs, "Fecha"), columna(cs, "Estado")):
            if m <= 0 or norm(dest).startswith("almacen") or norm(e) not in ("", "comprado", "recibido"): continue
            r = _recurso(rec) or _recurso(cat) or ("SC" if "servicio" in norm(cat) else "MAT")
            filas.append((f, r, m, a_fecha(d)))
    sc = del_proyecto(t.get("Contratos_SC"), proyecto)
    if not sc.empty:
        filas += [(fase_sub.get(str(s), ""), "SC", v, None) for s, v in zip(columna(sc, "Subfase"), cnum(sc, "Valorizado")) if v > 0]
    return [(str(f).strip(), r, v, d) for f, r, v, d in filas if abs(v) > 0.004]

def _limpio(d): return {k: v for k, v in d.items() if v is not None and not (isinstance(v, float) and (math.isnan(v) or math.isinf(v)))}

def construir_tablero(t, corte=None, actualizado=None):
    corte = corte or hoy()
    d = {k: [] for k in ("proyectos", "kpis", "evolucion", "curva_s", "flujo", "flujo_detalle", "recursos", "fases", "puente", "desviaciones", "isp", "subcontratos", "cambios")}
    avisos = []
    for p in lista_proyectos(t.get("Maestro_Proyectos")):
        cod, nombre = p["proyecto"], p["nombre"]
        meta, part = del_proyecto(t.get("Meta_Subfase"), nombre), del_proyecto(t.get("Partidas_Proyecto"), nombre)
        con_datos = not meta.empty
        d["proyectos"].append({**p, "con_datos": "Sí" if con_datos else "No"})
        if not con_datos:
            d["kpis"].append({"proyecto": cod, "nombre": nombre, "cierre": corte.isoformat(), "tiene_datos": "No"})
            continue
        for k, _ in RECURSOS: meta[k] = cnum(meta, f"Meta_{k}"); meta["C" + k] = cnum(meta, f"Cambio_{k}")
        fase_sub = mapa_fases(t, nombre)
        tipo_fase = dict(zip(meta["Fase"], meta["Tipo"]))
        venta = float(cnum(meta, "Venta").sum() + cnum(meta, "Venta_Aprobada").sum())
        meta_orig = float(sum(meta[k].sum() for k, _ in RECURSOS))
        meta_vig = meta_orig + float(sum(meta["C" + k].sum() for k, _ in RECURSOS))

        # Avance: metrado aprobado de cada partida por su precio meta.
        av_fase, avance, ganado_dia, total_part = {}, None, {}, 0.0
        rs = solo_aprobados(del_proyecto(t.get("RS_Campo"), nombre))
        if not part.empty:
            part["Met"], part["Tot"] = cnum(part, "Metrado"), cnum(part, "Total_Meta")
            total_part = float(part["Tot"].sum())
            info = {str(i): (f, m, v) for i, f, m, v in zip(part["Item"], part["Fase"], part["Met"], part["Tot"])}
            if not rs.empty and total_part > 0:
                rs["_f"], rs["_m"], rs["_i"] = columna(rs, "Fecha").map(a_fecha), cnum(rs, "Metrado_Real"), columna(rs, "Codigo_Partida").astype(str).str.strip()
                rv = rs[rs["_i"].isin(info) & rs["_f"].notna()].sort_values("_f")
                rv = rv[rv["_f"] <= corte]
                hecho, gan_fase = {}, {}
                for i, f, m in zip(rv["_i"], rv["_f"], rv["_m"]):
                    fase, met, tot = info[i]
                    if met <= 0: continue
                    antes = min(1.0, hecho.get(i, 0.0) / met); hecho[i] = hecho.get(i, 0.0) + m
                    g = (min(1.0, hecho[i] / met) - antes) * tot
                    gan_fase[fase] = gan_fase.get(fase, 0.0) + g; ganado_dia[f] = ganado_dia.get(f, 0.0) + g
                if len(rv):
                    avance = sum(gan_fase.values()) / total_part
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
        for f, r, v, x in costos_reales(t, nombre, fase_sub):
            if x and x > corte: continue
            f = f if f in tipo_fase else (f or "Sin fase")
            costo[(f, r)] = costo.get((f, r), 0.0) + v
            if x and (x.year, x.month) == (corte.year, corte.month): costo_mes[f] = costo_mes.get(f, 0.0) + v
        costo_real = sum(costo.values()) if costo else None
        g_meta = {(f, k): float(v) for k, _ in RECURSOS for f, v in (meta[k] + meta["C" + k]).groupby(meta["Fase"]).sum().items()}
        g_orig = {(f, k): float(v) for k, _ in RECURSOS for f, v in meta[k].groupby(meta["Fase"]).sum().items()}
        venta_f = (cnum(meta, "Venta") + cnum(meta, "Venta_Aprobada")).groupby(meta["Fase"]).sum().to_dict()
        def av_de(f): return av_fase.get(f, avance if str(tipo_fase.get(f, "")).upper() == "CI" else None)
        eac = {}
        for f, k in set(g_meta) | set(costo):
            m, c, a = g_meta.get((f, k), 0.0), costo.get((f, k), 0.0), av_de(f)
            # Sin costo cargado se mantiene la meta: suponer costo cero daría un ahorro falso.
            eac[(f, k)] = m if c == 0 else (max(m, c) if a is None else c + m * (1 - a))
        cruzadas = sorted({f[:2] for (f, k), c in costo.items() if c > g_meta.get((f, k), 0.0) + 0.5 and any(m > 0.5 and x == f and costo.get((x, q), 0.0) == 0 for (x, q), m in g_meta.items())})
        if cruzadas: avisos.append(f"{nombre}: en las fases {', '.join(cruzadas)} hay un recurso que ya gastó más que su meta y otro sin ningún costo. Revisa si alguna compra quedó en el recurso equivocado, porque infla el costo proyectado.")
        eac_tot = sum(eac.values())
        ganado_c = costo_c = 0.0
        sin_costo = []
        for i, f in enumerate(sorted(set(tipo_fase) | {f for f, _ in costo})):
            mf, cf, ef, a = sum(g_meta.get((f, k), 0) for k, _ in RECURSOS), sum(costo.get((f, k), 0) for k, _ in RECURSOS), sum(eac.get((f, k), 0) for k, _ in RECURSOS), av_de(f)
            if a and cf <= 0 and str(tipo_fase.get(f, "")).upper() != "CI": sin_costo.append(f[:2])
            if a is not None and cf > 0: ganado_c += mf * a; costo_c += cf
            vf = venta_f.get(f, 0.0)
            d["fases"].append(_limpio({"proyecto": cod, "fase": f[:2] if f[:2].isdigit() else "—", "descripcion": f[4:] if f[:2].isdigit() else f, "venta": vf if venta > 0 else None, "venta_ganada": vf * a if venta > 0 and a is not None else None, "avance": a,
                                       "meta_vigente": round(mf, 2), "costo_real": round(cf, 2) if costo else None, "costo_mes": round(costo_mes.get(f, 0), 2) if costo else None, "eac": round(ef, 2), "variacion": round(mf - ef, 2),
                                       "margen": round(vf - ef, 2) if venta > 0 else None, "cpi": round(mf * a / cf, 3) if a is not None and cf > 0 else None}))
            if ef - mf > 0.5: d["desviaciones"].append({"proyecto": cod, "subfase": f[:2], "descripcion": f[4:], "variacion": round(mf - ef, 2), "eac": round(ef, 2), "meta_vigente": round(mf, 2)})
        if sin_costo: avisos.append(f"{nombre}: las fases {', '.join(sin_costo)} tienen avance pero ningún costo aprobado; su proyección se mantiene igual a la meta.")
        for tipo, etq in (("CD", "Directo"), ("CI", "Indirecto")):
            for k, rec in RECURSOS:
                fs = [f for f in set(x for x, _ in eac) if (str(tipo_fase.get(f, "CD")).upper() == "CI") == (tipo == "CI")]
                mv_, mo_, ev_, cv_ = (sum(q.get((f, k), 0.0) for f in fs) for q in (g_meta, g_orig, eac, costo))
                if max(abs(mv_), abs(ev_), abs(cv_)) < 0.5: continue
                d["recursos"].append({"proyecto": cod, "clave": f"{etq}-{rec}", "tipo": etq, "recurso": rec, "costo_real": round(cv_, 2), "saldo": round(ev_ - cv_, 2), "eac": round(ev_, 2), "meta_vigente": round(mv_, 2), "meta_original": round(mo_, 2), "variacion": round(mv_ - ev_, 2)})

        # Productividad y PPC.
        th = solo_aprobados(del_proyecto(t.get("TH_Tareo"), nombre))
        hhp = hhr = 0.0
        if not th.empty:
            th["P"], th["R"] = cnum(th, "HH_Plan"), cnum(th, "HH_Real")
            hhp, hhr = float(th["P"].sum()), float(th["R"].sum())
            for f, g in th.groupby(columna(th, "Fase").astype(str)):
                gp = float(g["P"].sum() - g["R"].sum())
                d["isp"].append({"proyecto": cod, "partida": f[:2] if f[:2].isdigit() else "—", "descripcion": f[4:] if f[:2].isdigit() else (f or "Sin fase"), "hh_acum": round(float(g["R"].sum()), 1), "hh_gp_acum": round(gp, 1), "estado": "En meta" if gp >= 0 else "Sobre meta"})
        ppc = None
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
        con = del_proyecto(t.get("Contratos_SC"), nombre)
        contratados = set(columna(con, "Paquete").astype(str)) if not con.empty else set()
        for _, r in con.iterrows():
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
        k = {"proyecto": cod, "nombre": nombre, "cierre": corte.isoformat(), "avance_real": avance, "avance_plan": avance_plan, "costo_real": costo_real, "eac": round(eac_tot, 2), "meta_vigente": round(meta_vig, 2), "meta_original": round(meta_orig, 2),
             "cpi": round(ganado_c / costo_c, 3) if costo_c > 0 else None, "spi": round(spi, 3) if spi is not None else None, "ip": round(hhp / hhr, 3) if hhr > 0 else None, "hh_gp_acum": round(hhp - hhr, 1) if hhr > 0 else None, "ppc": ppc,
             "fin_vigente": p["fin"] or (curva[-1][0].isoformat() if curva else None), "cambios_alcance": round(meta_vig - meta_orig, 2), "tiene_datos": "Sí"}
        if venta > 0:
            aprob = float(cnum(meta, "Venta_Aprobada").sum()); base = venta - aprob
            mg, mb = venta - eac_tot, base - meta_orig
            k.update({"venta": round(venta, 2), "venta_ganada": venta * avance if avance is not None else None, "eac_vs_base": eac_tot / venta - 1, "margen_proyectado": round(mg, 2), "pct_margen": mg / venta, "pct_margen_base": mb / base if base else None,
                      "margen_vs_base_pt": round((mg / venta - (mb / base if base else 0)) * 100, 2), "venta_aprobada_cambios": aprob})
            for o, (c, m, tt) in enumerate([("Margen línea base (meta original)", mb, "Sí"), ("Cambios de alcance", -(meta_vig - meta_orig), "No"), ("Venta aprobada por cambios", aprob, "No"), ("Desempeño", meta_vig - eac_tot, "No"), ("Margen proyectado", mg, "Sí")], 1):
                d["puente"].append({"proyecto": cod, "orden": o, "concepto": c, "monto": round(m, 2), "total": tt})
        d["kpis"].append(_limpio(k))
    return {"actualizado": actualizado or ahora().strftime("%d/%m/%Y %H:%M"), "datos": d, "avisos": avisos}

def html_tablero(plantilla, tablero, proyecto_nombre=None):
    """Pone los datos en la plantilla del panel, sin tocar su diseño."""
    datos = {"actualizado": tablero["actualizado"], "datos": tablero["datos"]}
    pr = tablero["datos"]["proyectos"]
    elegido = next((p for p in pr if p["nombre"].strip().lower() == str(proyecto_nombre or "").strip().lower()), None)
    datos["proyecto"] = (elegido or next((p for p in pr if p["con_datos"] == "Sí"), pr[0] if pr else {"proyecto": "01"}))["proyecto"]
    datos["pestana"] = "proyecto" if elegido else "cartera"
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

def validador_de(hoja, autor_rol):
    v = VALIDADOR[hoja]
    return "pmo" if v == "produccion" and funcion(autor_rol) == "produccion" else v

def tareas_del_dia(t, momento=None):
    """Una fila por persona y reporte que le toca hoy, con su estado."""
    momento = momento or ahora()
    fecha, lunes = momento.date(), momento.date() - timedelta(days=momento.weekday())
    us = usuarios(t.get("Usuarios_Roles"))
    rol_de = {u["email"]: u["rol"] for u in us}
    proy = {p["nombre"].lower(): p for p in lista_proyectos(t.get("Maestro_Proyectos"))}
    cumpl = t.get("Cumplimiento_Reportes")
    declarados = set()
    if cumpl is not None and not cumpl.empty:
        declarados = {(a_fecha(f), str(e).strip().lower(), str(c).strip().upper()) for f, e, c in zip(columna(cumpl, "Fecha"), columna(cumpl, "Email"), columna(cumpl, "Codigo"))}
    regs = {}
    for h in set(list(VALIDADOR) + ["Restricciones_Produccion"]):
        x = t.get(h)
        if x is None or x.empty: regs[h] = []; continue
        cf = "Fecha_Registro" if h == "Restricciones_Produccion" else "Fecha"
        regs[h] = list(zip(columna(x, cf).map(a_fecha), columna(x, "Registrado_Por").astype(str).str.strip().str.lower(), columna(x, "Proyecto").astype(str).str.strip().str.lower(), estado_validacion(x).str.lower()))
    filas = []
    for _, c in tabla_config(t.get("Config_Reportes")).iterrows():
        if norm(c["Activo"]) not in ("si", "x", "1", "true") or not toca_hoy(c, fecha): continue
        cod = str(c["Codigo"]).strip().upper()
        for u in us:
            if not rol_en(u["rol"], c["Rol_Responsable"]): continue
            alcance = u["proyecto"].lower() if u["proyecto"].lower() in proy else None
            if alcance and cod in ("RS", "TH", "KX", "RES") and re.search(r"iniciar|termin|cerrad|suspend|paraliz", proy[alcance]["estado"].lower()): continue
            detalle = ""
            if cod in HOJA_REPORTE:
                desde = lunes if norm(c["Frecuencia"]) == "semanal" else fecha
                ok = any(f and desde <= f <= fecha and e == u["email"] and (not alcance or p == alcance) for f, e, p, _ in regs[HOJA_REPORTE[cod][0]])
            elif cod in ("VAL", "COR"):
                n = 0
                for h in VALIDADOR:
                    for _, e, p, s in regs[h]:
                        if alcance and p != alcance: continue
                        if cod == "COR": n += s == "observado" and e == u["email"]
                        elif s == "pendiente": n += rol_en(u["rol"], validador_de(h, rol_de.get(e, "")))
                if cod == "COR" and not n: continue
                ok, detalle = n == 0, (f"{n} por {'corregir' if cod == 'COR' else 'validar'}" if n else "")
            elif cod == "CIE":
                fin = fecha.replace(day=1) - timedelta(days=1)
                x = t.get("Cierres_Mensuales")
                ok = x is not None and not x.empty and any(f and (f.year, f.month) == (fin.year, fin.month) for f in columna(x, "Cierre").map(a_fecha))
                detalle = f"Cierre de {fin:%m/%Y}"
            else: ok = False
            if not ok and cod not in ("VAL", "COR") and (fecha, u["email"], cod) in declarados: ok, detalle = True, "Declaró sin actividad"
            lim = hora_limite(c, fecha)
            resta = int((lim - momento).total_seconds() // 60)
            estado = "Cumplido" if ok else ("Vencido" if resta < 0 else ("Por vencer" if resta <= num(c["Aviso_Min"], 60) else "Pendiente"))
            filas.append({"Email": u["email"], "Nombre": u["nombre"], "Rol": u["rol"], "Celular": u["celular"], "Proyecto": u["proyecto"], "Codigo": cod, "Reporte": c["Reporte"], "Hora_Limite": lim.strftime("%H:%M"), "Estado": estado, "Minutos": resta, "Detalle": detalle})
    orden = {"Vencido": 0, "Por vencer": 1, "Pendiente": 2, "Cumplido": 3}
    return sorted(filas, key=lambda x: (orden[x["Estado"]], x["Hora_Limite"], x["Nombre"]))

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
