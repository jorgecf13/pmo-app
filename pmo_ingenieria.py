# Gestión de Ingeniería y Valor: del anteproyecto aprobado a los planos listos para licencia. El trámite municipal se sigue fuera de la app.
# Fase 1: recepción del anteproyecto aprobado y control de ingenierías. Fase 2: ingeniería de valor y ratio por m². Fase 3: compatibilización y constructibilidad.
# Es de la etapa inicial del proyecto: no participa el equipo de obra ni alimenta sus controles de costo.
# No usa Streamlit ni Google: recibe tablas y devuelve lo que hay que guardar, para poder probarlo por separado.
import re, uuid
from datetime import date, timedelta

import pandas as pd

import pmo_checklist as K
import pmo_datos as D

# Hojas propias del módulo. Los proyectos salen de Maestro_Proyectos y las personas de Usuarios_Roles: aquí no se repiten.
# Cada registro se ubica por Id_Registro; lo que se ve y se cita es su clave (versión, código del documento, especialidad o entregable).
TABLAS = {
    "ING_Anteproyecto": ["Proyecto", "Version", "Fecha_Recepcion", "Entregado_Por", "Area_Construida", "Area_Util", "Niveles", "Ratio_Estimado", "Sustento_Ratio", "Presupuesto_Objetivo", "Base_Presupuesto", "Ya_Descontado", "Restricciones_Tecnicas", "Condicionantes", "Observaciones", "Enlace", "Estado", "Registrado_Por", "Registrado", "Id_Registro"],
    "ING_Checklist": ["Proyecto", "Lista", "Codigo", "Documento", "Obligatorio", "Estado", "Version", "Fecha", "Enlace", "Observacion", "Id_Registro"],
    "ING_Especialidades": ["Proyecto", "Especialidad", "Prefijo", "Responsable", "Proyectista", "Inicio", "Comprometida", "Comprometida_Inicial", "Peso", "Observaciones", "Id_Registro"],
    "ING_Entregables": ["Proyecto", "Codigo", "Especialidad", "Entregable", "Responsable", "Inicio", "Comprometida", "Comprometida_Inicial", "Fecha_Real", "Avance", "Version", "Estado", "Observacion", "Id_Registro"],
    "ING_Versiones": ["Proyecto", "Codigo", "Version", "Fecha", "Enlace", "Comentario", "Estado", "Enviado_Por", "Revisado_Por", "Fecha_Revision", "Observacion", "Id_Registro"],
    "ING_Valor": ["Proyecto", "Codigo", "Especialidad", "Elemento", "Solucion_Original", "Solucion_Propuesta", "Justificacion", "Alternativa_De", "Costo_Original", "Costo_Alternativo", "Costo_Implementacion", "Impacto_Plazo", "Impacto_Calidad", "Riesgos", "Impacto_Normativo", "Responsable", "Evidencia", "Estado", "Valida_Economica", "Fecha_Economica", "Valida_Tecnica", "Fecha_Tecnica",
                  "Decidido_Por", "Fecha_Decision", "Fecha_Implementada", "Ahorro_Comprobado", "Fecha_Verificada", "Observacion", "Registrado_Por", "Registrado", "Id_Registro"],
    "ING_Interferencias": ["Proyecto", "Codigo", "Especialidad_Origen", "Especialidad_Afectada", "Ubicacion", "Descripcion", "Severidad", "Plano", "Modelo_BIM", "Evidencia", "Responsable", "Detectada", "Limite", "Estado", "Solucion", "Evidencia_Solucion", "Enviada_Por", "Fecha_Envio",
                           "Aceptada_Por", "Fecha_Resuelta", "Plano_Corregido", "Verificada_Por", "Fecha_Verificada", "Cerrada_Por", "Fecha_Cierre", "Observacion", "Registrado_Por", "Registrado", "Id_Registro"],
    "ING_Constructibilidad": ["Proyecto", "Codigo", "Tema", "Especialidad", "Elemento", "Problema", "Recomendacion", "Impacto_Plazo", "Impacto_Economico", "Responsable", "Limite", "Estado", "Evidencia", "Valida_Tecnica", "Fecha_Tecnica", "Fecha_Incorporada", "Observacion", "Registrado_Por", "Registrado", "Id_Registro"],
    "ING_Revision": ["Proyecto", "Codigo", "Tema", "Especialidad", "Elemento", "Revisar", "Sustento", "Cuidado", "Norma", "Estado", "Detalle", "Vinculo", "Revisado_Por", "Fecha", "Id_Registro"],
    "ING_Auditoria": ["Fecha_Hora", "Proyecto", "Que", "Clave", "Campo", "Antes", "Despues", "Usuario", "Rol"],
}
HOJAS = list(TABLAS) + ["Maestro_Proyectos", "Usuarios_Roles"]

ESTADOS = ["No iniciado", "En desarrollo", "En revisión", "Observado", "Aprobado", "Cerrado"]
LISTOS = ("Aprobado", "Cerrado")
EST_DOC = ["Pendiente", "Recibido", "Observado", "No aplica"]
RETIRADO = "Retirado"  # lo que se quita de una lista no se borra: deja de contar y queda en la hoja
DIAS_AVISO = 7
# Colores del tablero, en este orden: verde, ámbar, rojo y gris.
GRUPOS = ["Aprobado o cerrado", "En desarrollo o en revisión", "Observado o vencido", "No iniciado"]

ESPECIALIDADES = {"Arquitectura": "ARQ", "Estructuras": "EST", "Instalaciones eléctricas": "IE", "Instalaciones sanitarias": "IS", "Instalaciones mecánicas": "IM", "Comunicaciones": "COM", "Seguridad": "SEG"}
# Listas de arranque: se proponen al empezar y cada proyecto las ajusta. No son requisitos de ninguna municipalidad.
DOCS_RECEPCION = [("Planos del anteproyecto aprobado", "Sí"), ("Documento que acredita la aprobación", "Sí"), ("Cuadro de áreas", "Sí"), ("Memoria descriptiva de arquitectura", "Sí"), ("Plano de ubicación y localización", "Sí"),
                  ("Certificado de parámetros urbanísticos y edificatorios", "Sí"), ("Levantamiento topográfico", "Sí"), ("Estudio de mecánica de suelos", "Sí"), ("Partida registral del terreno", "No"), ("Factibilidad de agua y desagüe", "No"),
                  ("Factibilidad de energía eléctrica", "No"), ("Archivos editables (DWG o modelo BIM)", "No"), ("Presupuesto de partida", "No")]
TIPICOS = {
    "Arquitectura": ["Plantas", "Cortes y elevaciones", "Detalles constructivos", "Cuadro de acabados", "Cuadro de vanos", "Memoria descriptiva y especificaciones"],
    "Estructuras": ["Muros anclados y excavación", "Cimentación", "Columnas y placas", "Vigas y losas", "Escaleras, cisterna y detalles", "Memoria de cálculo y especificaciones"],
    "Instalaciones eléctricas": ["Alumbrado", "Tomacorrientes y fuerza", "Montantes y tableros", "Máxima demanda y diagrama unifilar", "Memoria y especificaciones"],
    "Instalaciones sanitarias": ["Red de agua fría y caliente", "Red de desagüe y ventilación", "Cisterna y equipos de bombeo", "Drenaje pluvial", "Memoria y especificaciones"],
    "Instalaciones mecánicas": ["Extracción de monóxido", "Presurización de escaleras", "Ventilación de baños y cocinas", "Ascensores", "Memoria y especificaciones"],
    "Comunicaciones": ["Voz, datos y televisión", "Intercomunicadores", "Cámaras y control de acceso", "Memoria y especificaciones"],
    "Seguridad": ["Señalización y evacuación", "Detección y alarma", "Agua contra incendio", "Memoria de seguridad"],
}

# ---------------------------------------------------------------- funciones y permisos
# Roles que este módulo agrega a los de la app. PMO, Gerencia y Proyectos son los de siempre. Los roles de obra no entran.
ROLES = {"coordinador": "coordinador", "coordinadora": "coordinador", "coordinador_de_proyecto": "coordinador", "coordinadora_de_proyecto": "coordinador", "coordinador_de_proyectos": "coordinador", "coordinadora_de_proyectos": "coordinador",
         "arquitecto": "arquitecto", "arquitecta": "arquitecto", "especialista": "especialista", "especialista_de_ingenieria": "especialista", "ingeniero_especialista": "especialista", "ingeniera_especialista": "especialista",
         "responsable_de_presupuestos": "presupuestos", "responsable_de_presupuesto": "presupuestos", "presupuestos": "presupuestos", "presupuestista": "presupuestos", "ingeniero_de_presupuestos": "presupuestos", "ingeniera_de_presupuestos": "presupuestos"}
_DIRIGEN = {"pmo", "gerencia", "proyectos", "coordinador"}
PERMISOS = {"recibir": _DIRIGEN | {"presupuestos"}, "planificar": _DIRIGEN, "revisar": _DIRIGEN, "avanzar": _DIRIGEN | {"arquitecto", "especialista"}, "cerrar": {"pmo", "gerencia"},
            # Ingeniería de valor: proponen los que diseñan y coordinan, pone los costos quien lleva presupuestos y deciden la PMO y Gerencia.
            "proponer": _DIRIGEN | {"arquitecto", "especialista", "presupuestos"}, "costear": {"pmo", "gerencia", "presupuestos"}, "implementar": _DIRIGEN}
EQUIPO = _DIRIGEN | set(ROLES.values())  # quienes trabajan en esta etapa

def es_nuevo(estado):
    """El módulo es para proyectos que todavía no se ejecutan, según el Estado de Maestro_Proyectos. Sin estado no entra: hay que decirlo."""
    return bool(re.search(r"iniciar|preconstr|proyecto|ingenier|diseno|licencia|planific|nuevo", D.norm(estado)))

def funcion(rol): f = D.funcion(rol); return ROLES.get(f, f)

def puede(rol, accion): return funcion(rol) in PERMISOS[accion]

# ---------------------------------------------------------------- utilidades
def _txt(v): return "" if v is None or v != v else str(v).strip()

def _igual(a, b):
    """Compara como lo haría una persona: 1250, «1250» y «1250.00» son lo mismo; una fecha y su texto, también."""
    a, b = (v.isoformat()[:10] if isinstance(v, date) else _txt(v) for v in (a, b))
    if a == b: return True
    try: return a != "" and b != "" and abs(float(a) - float(b)) < 1e-9
    except ValueError: return False

def _dia(v): return None if v is None or v != v else D.a_fecha(v)

def _fecha_txt(v): f = _dia(v); return f.isoformat() if f else ""

def f_corta(v): f = _dia(v); return f"{f:%d/%m/%Y}" if f else ""

def nuevo_id(): return uuid.uuid4().hex[:10]

def enlace_malo(v): return bool(_txt(v)) and not re.match(r"^https?://\S+$", _txt(v))

def filas(t, hoja, proyecto):
    """Registros de ese proyecto como diccionarios de texto, con el número de fila que tienen en Google."""
    x = D.del_proyecto(t.get(hoja), proyecto)
    return [] if x.empty else [{**{c: _txt(r.get(c)) for c in TABLAS[hoja]}, "_Fila": n} for n, r in x.to_dict(orient="index").items()]

def personas(t, proyecto, otros=()):
    """A quién se le puede encargar: las personas de Usuarios_Roles que son del equipo de esta etapa y ven el proyecto, y los que ya tienen algo a su cargo."""
    x = {}
    for u in D.usuarios(t.get("Usuarios_Roles")):
        if funcion(u["rol"]) in EQUIPO and D.norm(u["proyecto"]) in (D.norm(proyecto), "portafolio", "todas", "todos", "todas_las_obras") and u["nombre"]: x.setdefault(D.norm(u["nombre"]), u["nombre"])
    for v in [r["Responsable"] for h in ("ING_Especialidades", "ING_Entregables") for r in filas(t, h, proyecto)] + list(otros):
        if _txt(v): x.setdefault(D.norm(v), _txt(v))
    return sorted(x.values(), key=D.norm)

def _comparar(actual, base, escrito, campos, nombre):
    """Qué cambió de verdad la persona. base = lo que vio al abrir la tabla; actual = lo que hay ahora en la hoja.
    Lo que no tocó no se escribe, para no pisar lo que otra persona guardó mientras tanto."""
    dif = {c: escrito.get(c) for c in campos if not _igual(escrito.get(c), base.get(c))}
    choque = [c for c in dif if not _igual(actual.get(c), base.get(c)) and not _igual(actual.get(c), dif[c])]
    return {c: v for c, v in dif.items() if not _igual(actual.get(c), v)}, [f"Otra persona cambió {nombre} mientras editabas. Pulsa «Actualizar Datos» y vuelve a hacer tu cambio."] if choque else []

# ---------------------------------------------------------------- recepción del anteproyecto aprobado
def vigente(t, proyecto):
    """El anteproyecto con que arranca el proyecto. Llega aprobado y cerrado: se registra una vez y es la línea base."""
    return next(iter(filas(t, "ING_Anteproyecto", proyecto)), None)

def documentos(t, proyecto, lista="RECEPCION"): return sorted((r for r in filas(t, "ING_Checklist", proyecto) if r["Lista"] == lista and r["Estado"] != RETIRADO), key=lambda r: r["_Fila"])

def estado_recepcion(t, proyecto):
    v, docs = vigente(t, proyecto), documentos(t, proyecto)
    ob = [d for d in docs if D.es_si(d["Obligatorio"]) and d["Estado"] != "No aplica"]
    faltan, obs = [d["Documento"] for d in ob if d["Estado"] == "Pendiente"], [d["Documento"] for d in docs if d["Estado"] == "Observado"]
    return {"Vigente": v, "Docs": docs, "Obligatorios": len(ob), "Recibidos": sum(d["Estado"] == "Recibido" for d in ob), "Faltan": faltan, "Observados": obs, "Estado": "Sin recepción" if not v else ("Con pendientes" if faltan or obs or not docs else "Completa")}

BASES = ["Costo directo, sin IGV", "Costo directo más gastos generales, sin IGV", "Con gastos generales e IGV"]  # los costos de cada propuesta van en la misma base que el presupuesto
CAMPOS_FICHA = ["Version", "Fecha_Recepcion", "Entregado_Por", "Area_Construida", "Area_Util", "Niveles", "Ratio_Estimado", "Sustento_Ratio", "Presupuesto_Objetivo", "Base_Presupuesto", "Ya_Descontado", "Restricciones_Tecnicas", "Condicionantes", "Observaciones", "Enlace"]

def codigos_en(v): return [c.strip() for c in _txt(v).split(",") if c.strip()] if not isinstance(v, (list, tuple, set)) else list(v)

def armar_ficha(t, proyecto, d, usuario, rol="pmo"):
    """Registra la recepción del anteproyecto. Después queda cerrada: quien la registró solo puede completar lo que dejó vacío,
    y un dato mal escrito lo corrigen la PMO o Gerencia, con su rastro en el historial.
    El presupuesto suele llegar después, cuando ya hay ingeniería: mientras tanto el ratio de partida es un estimado por m², con su sustento.
    Un campo que no viene en d se deja como estaba. Devuelve ([(hoja, nuevos, cambios)], errores, avisos)."""
    v, err, avi = vigente(t, proyecto), [], []
    if not puede(rol, "recibir"): return [], ["Tu función no registra la recepción del anteproyecto."], []
    x = {**{c: "" for c in CAMPOS_FICHA}, **({c: v[c] for c in CAMPOS_FICHA} if v else {}), **{c: d[c] for c in CAMPOS_FICHA if c in d}}
    f, ac, au, ni, pp = _dia(x["Fecha_Recepcion"]), D.num(x["Area_Construida"]), D.num(x["Area_Util"]), D.num(x["Niveles"]), D.num(x["Presupuesto_Objetivo"]); re_, nuevo_pp = round(D.num(x["Ratio_Estimado"]), 2), pp > 0 and not (v and D.num(v["Presupuesto_Objetivo"]))
    hechas = [p["Codigo"] for p in propuestas(t, proyecto) if p["Nivel"] == 0]; dentro = hechas if nuevo_pp and "Ya_Descontado" not in d else codigos_en(x["Ya_Descontado"])
    if not _txt(x["Version"]): err.append("Escribe la versión del anteproyecto que se aprobó.")
    if not f: err.append("Pon la fecha de recepción.")
    elif f > D.hoy(): err.append("La fecha de recepción no puede ser futura.")
    if not _txt(x["Entregado_Por"]): err.append("Escribe quién entregó el anteproyecto.")
    if ac <= 0: err.append("Escribe el área construida.")
    if au < 0 or ni < 0 or pp < 0 or re_ < 0: err.append("Las áreas, los niveles, el ratio y el presupuesto no pueden ser negativos.")
    if re_ > 0 and not _txt(x["Sustento_Ratio"]): err.append("Escribe de dónde sale el ratio estimado: es lo que respalda nuestro aporte hasta que haya presupuesto.")
    if pp > 0 and (mal := [c for c in dentro if c not in hechas]): err.append(f"Solo puede venir descontado en el presupuesto lo que ya está implementado en los planos: {', '.join(mal)} no lo está.")
    if ac > 0 and au > ac: err.append("El área útil no puede ser mayor que el área construida.")
    if enlace_malo(x["Enlace"]): err.append("El enlace de los planos tiene que empezar con http:// o https://.")
    if err: return [], err, avi
    x.update(Version=_txt(x["Version"]), Fecha_Recepcion=f.isoformat(), Area_Construida=round(ac, 2), Area_Util=round(au, 2) if au else "", Niveles=int(ni) if ni else "", Ratio_Estimado=f"{re_:.2f}" if re_ else "", Presupuesto_Objetivo=f"{pp:.2f}" if pp else "", Base_Presupuesto=(_txt(x["Base_Presupuesto"]) or BASES[0]) if pp or re_ else "", Ya_Descontado=", ".join(sorted(dentro)) if pp else "", **{c: _txt(x[c]) for c in ("Entregado_Por", "Sustento_Ratio", "Restricciones_Tecnicas", "Condicionantes", "Observaciones", "Enlace")})
    if v:
        cam = {c: x[c] for c in CAMPOS_FICHA if not _igual(x[c], v[c])}
        cerrados = [_CAMPO.get(c, c).lower() for c in cam if v[c] and not (c == "Base_Presupuesto" and nuevo_pp)]
        if cerrados and not puede(rol, "cerrar"): return [], [f"El anteproyecto ya está cerrado como línea base. Para corregir {', '.join(cerrados)}, pídelo a la PMO o a Gerencia."], []
        con_pp = D.num(v["Presupuesto_Objetivo"]) > 0
        if nuevo_pp and D.num(v["Ratio_Estimado"]): avi.append("El ratio de partida ya sale del presupuesto y dejó de ser un estimado.")
        elif {"Area_Construida", "Presupuesto_Objetivo", "Ya_Descontado" if con_pp else "Ratio_Estimado"} & {c for c in cam if v[c]}: avi.append("Cambió el ratio de partida: quedó anotado en el historial.")
        if "Base_Presupuesto" in cam and v["Base_Presupuesto"] and any(p["Costeada"] for p in propuestas(t, proyecto)): avi.append("Cambió la base de los costos: revisa que los costos de las propuestas estén en la misma.")
        return ([("ING_Anteproyecto", [], [(v, cam)])] if cam else []), [], avi
    reg = {"Proyecto": proyecto, **x, "Estado": "Cerrado", "Registrado_Por": usuario, "Registrado": f"{D.ahora():%Y-%m-%d %H:%M}", "Id_Registro": nuevo_id()}
    partes = [("ING_Anteproyecto", [reg], [])]
    if not documentos(t, proyecto): partes.append(("ING_Checklist", [{"Proyecto": proyecto, "Lista": "RECEPCION", "Codigo": f"DOC-{n:02d}", "Documento": doc, "Obligatorio": ob, "Estado": "Pendiente", "Id_Registro": nuevo_id()} for n, (doc, ob) in enumerate(DOCS_RECEPCION, 1)], []))
    return partes, [], avi

CAMPOS_DOC = ["Documento", "Obligatorio", "Estado", "Version", "Fecha", "Enlace", "Observacion"]

def armar_lista(t, proyecto, escritas, base, lista="RECEPCION"):
    """Checklist documental. escritas = filas de la tabla, con su Codigo si ya existían; base = cómo estaban al abrirla."""
    actual, base, err, nue, cam = {d["Codigo"]: d for d in documentos(t, proyecto, lista)}, {b["Codigo"]: b for b in base}, [], [], []
    usados = [int(m[1]) for m in (re.search(r"(\d+)$", r["Codigo"]) for r in filas(t, "ING_Checklist", proyecto) if r["Lista"] == lista) if m]
    sig, vistos = max(usados, default=0), {}
    for f in escritas:
        cod, doc = _txt(f.get("Codigo")), " ".join(_txt(f.get("Documento")).split())
        if not doc and not cod and not any(_txt(f.get(c)) for c in ("Version", "Fecha", "Enlace", "Observacion")): continue
        x = {"Documento": doc, "Obligatorio": "Sí" if f.get("Obligatorio") is True or D.es_si(f.get("Obligatorio")) else "No", "Estado": _txt(f.get("Estado")) or "Pendiente", "Version": _txt(f.get("Version")), "Fecha": _fecha_txt(f.get("Fecha")), "Enlace": _txt(f.get("Enlace")), "Observacion": _txt(f.get("Observacion"))}
        if not doc: err.append(f"Falta el nombre del documento {cod or 'nuevo'}."); continue
        if D.norm(doc) in vistos: err.append(f"«{doc}» está dos veces en la lista.")
        vistos[D.norm(doc)] = 1
        if x["Estado"] == "Recibido" and not x["Fecha"]: x["Fecha"] = D.hoy().isoformat()
        if x["Fecha"] and _dia(x["Fecha"]) > D.hoy(): err.append(f"{doc}: la fecha no puede ser futura.")
        if enlace_malo(x["Enlace"]): err.append(f"{doc}: el enlace tiene que empezar con http:// o https://.")
        if x["Estado"] == "Observado" and not x["Observacion"]: err.append(f"{doc}: escribe qué se observó.")
        if x["Estado"] == "No aplica" and x["Obligatorio"] == "Sí" and not x["Observacion"]: err.append(f"{doc}: es obligatorio; escribe por qué no aplica.")
        if cod in actual:
            dif, choque = _comparar(actual[cod], base.get(cod, actual[cod]), x, CAMPOS_DOC, f"«{doc}»"); err += choque
            if dif: cam.append((actual[cod], dif))
        else: sig += 1; nue.append({"Proyecto": proyecto, "Lista": lista, "Codigo": f"DOC-{sig:02d}", **x, "Id_Registro": nuevo_id()})
    quedan = {_txt(f.get("Codigo")) for f in escritas}
    cam += [(actual[c], {"Estado": RETIRADO}) for c in base if c in actual and c not in quedan]
    return ([("ING_Checklist", nue, cam)] if nue or cam else []) if not err else [], err, []

# ---------------------------------------------------------------- especialidades y entregables
def avance_de(e): return 100.0 if e["Estado"] in LISTOS else min(100.0, max(0.0, D.num(e["Avance"])))

def _reprograma(r):
    """Días que se movió la fecha comprometida desde la primera que se dio."""
    a, b = _dia(r["Comprometida_Inicial"]), _dia(r["Comprometida"])
    return (b - a).days if a and b else 0

def _atraso(comp, real, corte): return ((real or corte) - comp).days if comp and (real or comp < corte) else 0

def entregables(t, proyecto, corte=None, dias=DIAS_AVISO):
    """Los entregables con su situación a la fecha. Atraso positivo son días tarde; en los aprobados, negativo es antes de lo comprometido."""
    corte, out = corte or D.hoy(), []
    orden = {D.norm(e["Especialidad"]): n for n, e in enumerate(filas(t, "ING_Especialidades", proyecto))}
    for r in filas(t, "ING_Entregables", proyecto):
        if r["Estado"] == RETIRADO: continue
        r["Estado"] = r["Estado"] if r["Estado"] in ESTADOS else "No iniciado"
        ini, com, real = _dia(r["Inicio"]), _dia(r["Comprometida"]), _dia(r["Fecha_Real"])
        listo = r["Estado"] in LISTOS; vencido = not listo and com is not None and com < corte
        sit = r["Estado"] if listo else ("Vencido" if vencido else ("Sin fecha" if not com else (f"Vence en {dias} días" if com <= corte + timedelta(days=dias) else "En plazo")))
        out.append({**r, "Inicio": ini, "Comprometida": com, "Fecha_Real": real if listo else None, "Avance": avance_de(r), "Situacion": sit, "Vencido": vencido, "Grupo": 0 if listo else (2 if vencido or r["Estado"] == "Observado" else (3 if r["Estado"] == "No iniciado" else 1)), "Atraso": _atraso(com, real if listo else None, corte), "Reprogramado": _reprograma(r)})
    return sorted(out, key=lambda r: (orden.get(D.norm(r["Especialidad"]), 99), r["Codigo"]))

def estado_conjunto(estados):
    """Estado de una especialidad según sus entregables: manda lo que pide atención primero."""
    e = set(estados)
    if not e or e == {"No iniciado"}: return "No iniciado"
    if "Observado" in e: return "Observado"
    if e == {"Cerrado"}: return "Cerrado"
    if e <= set(LISTOS): return "Aprobado"
    return "En revisión" if "En revisión" in e and e <= {"En revisión", *LISTOS} else "En desarrollo"

def especialidades(t, proyecto, corte=None, ents=None):
    corte, out = corte or D.hoy(), []
    ents = entregables(t, proyecto, corte) if ents is None else ents
    for r in filas(t, "ING_Especialidades", proyecto):
        if r["Prefijo"] == RETIRADO: continue
        suyos = [e for e in ents if D.norm(e["Especialidad"]) == D.norm(r["Especialidad"])]
        est = estado_conjunto(e["Estado"] for e in suyos); listo = est in LISTOS
        real = max((e["Fecha_Real"] for e in suyos if e["Fecha_Real"]), default=None) if listo else None
        com = _dia(r["Comprometida"])
        out.append({**r, "Inicio": _dia(r["Inicio"]), "Comprometida": com, "Peso": D.num(r["Peso"], 1.0) if r["Peso"] else 1.0, "Estado": est, "Fecha_Real": real, "Avance": round(sum(e["Avance"] for e in suyos) / len(suyos), 1) if suyos else 0.0, "Entregables": len(suyos), "Grupos": [sum(e["Grupo"] == g for e in suyos) for g in range(4)],
                    "Aprobados": sum(e["Estado"] in LISTOS for e in suyos), "Observados": sum(e["Estado"] == "Observado" for e in suyos), "Vencidos": sum(e["Vencido"] for e in suyos), "Atraso": _atraso(com, real, corte), "Reprogramado": _reprograma(r)})
    return out

CAMPOS_ESP = ["Especialidad", "Responsable", "Proyectista", "Inicio", "Comprometida", "Peso", "Observaciones"]

def _prefijo(nombre, usados):
    p = next((v for k, v in ESPECIALIDADES.items() if D.norm(k) == D.norm(nombre)), "") or re.sub(r"[^A-Z]", "", D.norm(nombre).upper())[:3] or "ESP"
    n, q = 2, p
    while q in usados: q = f"{p}{n}"; n += 1
    return q

def _fechas(x, nombre):
    a, b = _dia(x.get("Inicio")), _dia(x.get("Comprometida"))
    return [f"{nombre}: la fecha comprometida es anterior al inicio."] if a and b and b < a else []

def _primera_fecha(actual, dif): return {"Comprometida_Inicial": dif["Comprometida"]} if dif.get("Comprometida") and not actual["Comprometida_Inicial"] else {}

def armar_especialidades(t, proyecto, escritas, base):
    actual = {r["Id_Registro"]: r for r in filas(t, "ING_Especialidades", proyecto) if r["Prefijo"] != RETIRADO}
    base, err, avi, nue, cam, vistos, usados = {b["Id_Registro"]: b for b in base if b.get("Id_Registro")}, [], [], [], [], set(), {r["Prefijo"] for r in filas(t, "ING_Especialidades", proyecto)}
    ents, rec = entregables(t, proyecto), vigente(t, proyecto)
    for f in escritas:
        rid, nom = _txt(f.get("Id_Registro")), " ".join(_txt(f.get("Especialidad")).split())
        if not nom and not rid and not any(_txt(f.get(c)) for c in ("Responsable", "Proyectista", "Inicio", "Comprometida", "Observaciones")): continue
        if not nom: err.append("Falta el nombre de una especialidad."); continue
        if D.norm(nom) in vistos: err.append(f"{nom} está dos veces."); continue
        vistos.add(D.norm(nom))
        p = f.get("Peso"); p = 1.0 if p is None or p != p or p == "" else D.num(p, -1)
        x = {"Especialidad": nom, "Responsable": _txt(f.get("Responsable")), "Proyectista": _txt(f.get("Proyectista")), "Inicio": _fecha_txt(f.get("Inicio")), "Comprometida": _fecha_txt(f.get("Comprometida")), "Peso": f"{p:g}", "Observaciones": _txt(f.get("Observaciones"))}
        if p <= 0: err.append(f"{nom}: el peso tiene que ser mayor que cero.")
        err += _fechas(x, nom)
        if rec and x["Inicio"] and _dia(rec["Fecha_Recepcion"]) and _dia(x["Inicio"]) < _dia(rec["Fecha_Recepcion"]): avi.append(f"{nom} empieza antes de la recepción del anteproyecto ({f_corta(rec['Fecha_Recepcion'])}).")
        if rid in actual:
            a = actual[rid]; dif, choque = _comparar(a, base.get(rid, a), x, CAMPOS_ESP, nom); err += choque
            if "Especialidad" in dif and any(D.norm(e["Especialidad"]) == D.norm(a["Especialidad"]) for e in ents): err.append(f"{a['Especialidad']} ya tiene entregables: no se le puede cambiar el nombre.")
            if dif: cam.append((a, {**dif, **_primera_fecha(a, dif)}))
        else:
            q = _prefijo(nom, usados); usados.add(q)
            nue.append({"Proyecto": proyecto, "Prefijo": q, **x, "Comprometida_Inicial": x["Comprometida"], "Id_Registro": nuevo_id()})
    quedan = {_txt(f.get("Id_Registro")) for f in escritas}
    for rid in base:
        if rid in actual and rid not in quedan:
            n = sum(D.norm(e["Especialidad"]) == D.norm(actual[rid]["Especialidad"]) for e in ents)
            if n: err.append(f"{actual[rid]['Especialidad']} tiene {n} entregables: quítalos primero.")
            else: cam.append((actual[rid], {"Prefijo": RETIRADO}))
    return ([("ING_Especialidades", nue, cam)] if nue or cam else []) if not err else [], err, avi

def propuesta(especialidad, e=None):
    """Entregables típicos de una especialidad, con las fechas y el responsable de ella, para no partir de una tabla vacía."""
    k = next((x for x in TIPICOS if D.norm(x) == D.norm(especialidad)), None)
    return [{"Entregable": n, "Responsable": (e or {}).get("Responsable") or None, "Inicio": (e or {}).get("Inicio"), "Comprometida": (e or {}).get("Comprometida"), "Avance": 0.0} for n in TIPICOS.get(k, [])]

def es_suyo(e, esps, nombre):
    """Un entregable es de quien lo tiene a su cargo o de quien responde por la especialidad."""
    q = D.norm(nombre)
    return bool(q) and (D.norm(e["Responsable"]) == q or any(D.norm(s["Responsable"]) == q and D.norm(s["Especialidad"]) == D.norm(e["Especialidad"]) for s in esps))

CAMPOS_ENT = ["Entregable", "Responsable", "Inicio", "Comprometida", "Avance"]

def armar_entregables(t, proyecto, especialidad, escritas, base, rol="pmo", nombre=""):
    """Plan y avance de los entregables de una especialidad. Quien dirige cambia todo; el arquitecto o especialista, solo el avance de lo suyo.
    El estado no se escribe a mano: sale del avance y de lo que pasa con cada versión."""
    esps = especialidades(t, proyecto); esp = next((e for e in esps if D.norm(e["Especialidad"]) == D.norm(especialidad)), None)
    if not esp: return [], [f"{especialidad} no está en este proyecto."], []
    if not puede(rol, "avanzar"): return [], ["Tu función no registra avance de ingeniería."], []
    dirige, todos = puede(rol, "planificar"), [r for r in filas(t, "ING_Entregables", proyecto) if D.norm(r["Especialidad"]) == D.norm(especialidad)]
    actual, base, err, avi, nue, cam, vistos = {r["Codigo"]: r for r in todos if r["Estado"] != RETIRADO}, {b["Codigo"]: b for b in base if b.get("Codigo")}, [], [], [], [], set()
    sig = max((int(m[1]) for m in (re.search(r"(\d+)$", r["Codigo"]) for r in todos) if m), default=0)
    con_version = {v["Codigo"] for v in filas(t, "ING_Versiones", proyecto)}
    for f in escritas:
        cod, nom = _txt(f.get("Codigo")), " ".join(_txt(f.get("Entregable")).split())
        if not nom and not cod and not any(_txt(f.get(c)) for c in ("Responsable", "Inicio", "Comprometida")): continue
        if not nom: err.append(f"Falta el nombre del entregable {cod or 'nuevo'}."); continue
        if D.norm(nom) in vistos: err.append(f"«{nom}» está dos veces."); continue
        vistos.add(D.norm(nom)); a = actual.get(cod); et = f"{cod} {nom}" if cod else nom
        av = f.get("Avance"); av = 0.0 if av is None or av != av or av == "" else D.num(av, -1)
        x = {"Entregable": nom, "Responsable": _txt(f.get("Responsable")), "Inicio": _fecha_txt(f.get("Inicio")), "Comprometida": _fecha_txt(f.get("Comprometida")), "Avance": f"{av:g}"}
        if a:
            b = base.get(cod, a); dif, choque = _comparar(a, b, x, CAMPOS_ENT, et); err += choque
            if not dif: continue
            if a["Estado"] == "Cerrado": err.append(f"{et} está cerrado: ya no se cambia."); continue
            if a["Estado"] in LISTOS and "Avance" in dif: err.append(f"{et} está aprobado y cuenta 100 %. Si hay que rehacerlo, envía otra versión."); continue
            if not dirige and set(dif) - {"Avance"}: err.append(f"{et}: solo puedes cambiar el avance."); continue
            if not dirige and not es_suyo(a, esps, nombre): err.append(f"{et} no está a tu cargo."); continue
            if "Avance" in dif:
                if not 0 <= av < 100: err.append(f"{et}: escribe un avance de 0 a 99 %. El 100 % lo pone la aprobación."); continue
                if a["Estado"] in ("No iniciado", "En desarrollo", ""): dif["Estado"] = "En desarrollo" if av > 0 else "No iniciado"
            if dif.get("Estado") == a["Estado"]: dif.pop("Estado")
            cam.append((a, {**dif, **_primera_fecha(a, dif)}))
        else:
            if not dirige: err.append("Los entregables los agrega quien planifica la ingeniería."); continue
            if not 0 <= av < 100: err.append(f"{et}: escribe un avance de 0 a 99 %. El 100 % lo pone la aprobación."); continue
            sig += 1
            nue.append({"Proyecto": proyecto, "Codigo": f"{esp['Prefijo']}-{sig:02d}", "Especialidad": esp["Especialidad"], **x, "Comprometida_Inicial": x["Comprometida"], "Estado": "En desarrollo" if av > 0 else "No iniciado", "Id_Registro": nuevo_id()})
        err += _fechas(x, et)
        if esp["Comprometida"] and x["Comprometida"] and _dia(x["Comprometida"]) > esp["Comprometida"]: avi.append(f"{et} se compromete para después que su especialidad ({f_corta(esp['Comprometida'])}).")
    if dirige:
        quedan = {_txt(f.get("Codigo")) for f in escritas}
        for c in base:
            if c not in actual or c in quedan: continue
            if c in con_version: err.append(f"{c} ya tiene versiones enviadas: no se puede quitar.")
            else: cam.append((actual[c], {"Estado": RETIRADO}))
    return ([("ING_Entregables", nue, cam)] if nue or cam else []) if not err else [], err, avi

# ---------------------------------------------------------------- versiones y revisión
def versiones(t, proyecto, codigo=None): return sorted((v for v in filas(t, "ING_Versiones", proyecto) if codigo in (None, v["Codigo"])), key=lambda v: (v["Codigo"], v["_Fila"]))

def sugerir_version(vs):
    m = re.match(r"^(.*?)(\d+)$", vs[-1]["Version"]) if vs else None
    return f"{m[1]}{int(m[2]) + 1}" if m else ("" if vs else "Rev. 1")

def _crudo(t, proyecto, codigo): return next((r for r in filas(t, "ING_Entregables", proyecto) if r["Codigo"] == codigo and r["Estado"] != RETIRADO), None)

def enviar_version(t, proyecto, codigo, d, usuario, rol="pmo", nombre=""):
    """Deja una versión lista para revisar. Si el entregable ya estaba aprobado, vuelve a revisión hasta que se apruebe la nueva."""
    e, vs, err, avi = _crudo(t, proyecto, codigo), versiones(t, proyecto, codigo), [], []
    if not e: return [], ["Elige el entregable."], []
    f, ver = _dia(d.get("Fecha")), _txt(d.get("Version"))
    if not puede(rol, "avanzar"): err.append("Tu función no envía versiones.")
    elif not puede(rol, "planificar") and not es_suyo(e, especialidades(t, proyecto), nombre): err.append(f"{codigo} no está a tu cargo.")
    if e["Estado"] == "Cerrado": err.append(f"{codigo} está cerrado.")
    if not ver: err.append("Escribe la versión.")
    elif D.norm(ver) in {D.norm(v["Version"]) for v in vs}: err.append(f"La versión {ver} ya se envió.")
    if not f: err.append("Pon la fecha de entrega.")
    elif f > D.hoy(): err.append("La fecha de entrega no puede ser futura.")
    if enlace_malo(d.get("Enlace")): err.append("El enlace tiene que empezar con http:// o https://.")
    if err: return [], err, []
    if not _txt(d.get("Enlace")): avi.append("Se guardó sin enlace al archivo: quien revise no podrá abrirlo desde aquí.")
    nueva = {"Proyecto": proyecto, "Codigo": codigo, "Version": ver, "Fecha": f.isoformat(), "Enlace": _txt(d.get("Enlace")), "Comentario": _txt(d.get("Comentario")), "Estado": "En revisión", "Enviado_Por": usuario, "Id_Registro": nuevo_id()}
    return [("ING_Versiones", [nueva], [(v, {"Estado": "Reemplazada"}) for v in vs if v["Estado"] == "En revisión"]), ("ING_Entregables", [], [(e, {"Estado": "En revisión", "Version": ver, "Fecha_Real": ""})])], [], avi

def por_revisar(t, proyecto, corte=None):
    """Versiones que esperan respuesta, la más antigua primero."""
    corte, ents = corte or D.hoy(), {e["Codigo"]: e for e in entregables(t, proyecto, corte)}
    return sorted([{**v, "Entregable": ents[v["Codigo"]]["Entregable"], "Especialidad": ents[v["Codigo"]]["Especialidad"], "Dias": max(0, (corte - (_dia(v["Fecha"]) or corte)).days)} for v in versiones(t, proyecto) if v["Estado"] == "En revisión" and v["Codigo"] in ents], key=lambda v: (-v["Dias"], v["Codigo"]))

def revisar_version(t, proyecto, codigo, version, aprueba, comentario, usuario, rol="pmo"):
    e, vs = _crudo(t, proyecto, codigo), versiones(t, proyecto, codigo)
    v = next((x for x in vs if x["Version"] == version and x["Estado"] == "En revisión"), None)
    if not e or not v: return [], ["Esa versión ya no espera revisión. Pulsa «Actualizar Datos»."], []
    if not puede(rol, "revisar"): return [], ["Tu función no aprueba entregables."], []
    if v["Enviado_Por"].lower() == usuario.lower() and not puede(rol, "cerrar"): return [], ["Esta versión la enviaste tú: tiene que revisarla otra persona."], []
    if not aprueba and not _txt(comentario): return [], ["Escribe qué hay que corregir."], []
    hoy = D.hoy().isoformat()
    cam_v = [(v, {"Estado": "Aprobada" if aprueba else "Observada", "Revisado_Por": usuario, "Fecha_Revision": hoy, "Observacion": _txt(comentario)})] + ([(x, {"Estado": "Reemplazada"}) for x in vs if x["Estado"] == "Aprobada"] if aprueba else [])
    return [("ING_Versiones", [], cam_v), ("ING_Entregables", [], [(e, {"Estado": "Aprobado", "Fecha_Real": hoy, "Observacion": ""} if aprueba else {"Estado": "Observado", "Observacion": _txt(comentario)})])], [], []

def cerrar(t, proyecto, codigos, rol="pmo"):
    """Lo aprobado que ya no se va a tocar. Después de cerrar no se aceptan más versiones."""
    if not puede(rol, "cerrar"): return [], ["Solo la PMO o Gerencia cierran entregables."], []
    es = [_crudo(t, proyecto, c) for c in codigos]
    if not es: return [], ["Elige al menos un entregable."], []
    malos = [c for c, e in zip(codigos, es) if not e or e["Estado"] != "Aprobado"]
    return ([], [f"Solo se cierra lo aprobado: {', '.join(malos)}."], []) if malos else ([("ING_Entregables", [], [(e, {"Estado": "Cerrado"}) for e in es])], [], [])

# ---------------------------------------------------------------- ingeniería de valor
# El ratio de partida es el presupuesto entre el área construida; mientras no haya presupuesto, es un estimado por m². Cada propuesta lo baja por su ahorro neto.
# «Implementada» quiere decir que el cambio ya está en los planos aprobados, no que se construyó.
ABIERTAS_V = ("Identificada", "En evaluación", "Pendiente de validación técnica", "Pendiente de aprobación")
EST_VALOR = [*ABIERTAS_V, "Aprobada", "En implementación", "Implementada", "Verificada", "Rechazada"]
NIVELES = ["Implementado", "Aprobado, por implementar", "En evaluación"]
_NIVEL = {"Implementada": 0, "Verificada": 0, "Aprobada": 1, "En implementación": 1, "Rechazada": 3}
COSTOS = ["Costo_Original", "Costo_Alternativo", "Costo_Implementacion"]
CALIDAD = ["Igual", "Mejora", "Baja, con justificación"]

def con_costos(r): return D.num(r["Costo_Original"]) > 0 and _txt(r["Costo_Alternativo"]) != ""

def ahorro_de(r):
    """Bruto = original − alternativo. Neto = bruto − lo que cuesta implementarlo. El porcentaje es sobre el original."""
    o, a, i = (round(D.num(r[c]), 2) for c in COSTOS); bruto = round(o - a, 2); neto = round(bruto - i, 2)
    return {"Bruto": bruto, "Neto": neto, "Pct": round(neto / o * 100, 1) if o > 0 else None}

def _grupos(props):
    """Las que resuelven lo mismo van juntas: el mismo elemento de la misma especialidad, o una marcada como alternativa de otra."""
    raiz, visto = {p["Codigo"]: p["Codigo"] for p in props}, {}
    def sube(c):
        while raiz[c] != c: c = raiz[c]
        return c
    for p in props:
        k = (D.norm(p["Especialidad"]), D.norm(p["Elemento"]))
        for otro in (visto.get(k), p["Alternativa_De"]):
            if otro in raiz: raiz[sube(p["Codigo"])] = sube(otro)
        visto.setdefault(k, p["Codigo"])
    return {c: sube(c) for c in raiz}

def propuestas(t, proyecto):
    """Las propuestas con su ahorro. De cada grupo de alternativas cuenta una sola: la más avanzada y, a igual avance, la de mayor ahorro.
    Lo que está en evaluación es potencial y nunca se mezcla con lo aprobado ni con lo implementado."""
    ps = sorted(filas(t, "ING_Valor", proyecto), key=lambda r: r["Codigo"])
    for p in ps:
        p.update(ahorro_de(p) if con_costos(p) else {"Bruto": 0.0, "Neto": 0.0, "Pct": None}, Costeada=con_costos(p), Nivel=_NIVEL.get(p["Estado"], 2))
        firme = round(D.num(p["Ahorro_Comprobado"]), 2) if p["Estado"] == "Verificada" and p["Ahorro_Comprobado"] != "" else p["Neto"]
        p["Suma"] = 0.0 if p["Nivel"] == 3 else (firme if p["Nivel"] < 2 else max(0.0, p["Neto"]))
    vivas = [p for p in ps if p["Nivel"] < 3]; g, elegida = _grupos(vivas), {}
    for p in sorted(vivas, key=lambda p: (p["Nivel"], -p["Suma"], p["Codigo"])): elegida.setdefault(g[p["Codigo"]], p["Codigo"])
    for p in ps: p["En_Lugar_De"] = elegida[g[p["Codigo"]]] if p["Codigo"] in g and elegida[g[p["Codigo"]]] != p["Codigo"] else ""; p["Cuenta"] = p["Codigo"] in g and not p["En_Lugar_De"]
    return ps

def valor(t, proyecto):
    """De cuánto parte el ratio por m², en cuánto va quedando y hasta dónde podría bajar.
    Si el presupuesto se hizo con planos que ya traían ahorros implementados, esos ahorros se suman de vuelta al punto de partida: así no se descuentan dos veces."""
    v, ps = vigente(t, proyecto) or {}, propuestas(t, proyecto); area, ppto, est = (D.num(v.get(c)) for c in ("Area_Construida", "Presupuesto_Objetivo", "Ratio_Estimado"))
    ah = [round(sum(p["Suma"] for p in ps if p["Cuenta"] and p["Nivel"] == n), 2) for n in range(3)]; firme = round(ah[0] + ah[1], 2)
    dentro = [p for p in ps if p["Nivel"] == 0 and p["Codigo"] in codigos_en(v.get("Ya_Descontado"))] if ppto > 0 else []; incl = round(sum(p["Suma"] for p in dentro), 2)
    origen = "" if area <= 0 else ("Presupuesto" if ppto > 0 else ("Estimado" if est > 0 else "")); monto = round(ppto + incl if ppto > 0 else est * area, 2); hay = bool(origen)
    ratio = lambda baja: round((monto - baja) / area, 2) if hay else None
    esp = {}
    for p in ps:
        if p["Cuenta"] and p["Suma"]: esp.setdefault(p["Especialidad"], [0.0, 0.0, 0.0])[p["Nivel"]] += p["Suma"]
    return {"Props": ps, "Area": area, "Presupuesto": ppto, "Monto": monto, "Origen": origen, "Estimado": est, "Sustento": v.get("Sustento_Ratio") or "", "Incluido": incl, "Dentro": [p["Codigo"] for p in dentro], "M2": [round(x / area, 2) if area > 0 else 0.0 for x in ah], "Base": v.get("Base_Presupuesto") or BASES[0], "Ahorro": ah, "Firme": firme, "Posible": round(sum(ah), 2), "Hay_Ratio": hay, "Partida": ratio(0), "Con_Implementado": ratio(ah[0]), "Hoy": ratio(firme), "Podria": ratio(sum(ah)),
            "Baja_Pct": round(firme / monto * 100, 2) if hay else None, "Por_Especialidad": sorted(({"Especialidad": k, "Montos": [round(x, 2) for x in m], "M2": [round(x / area, 2) if area > 0 else 0.0 for x in m]} for k, m in esp.items()), key=lambda e: -sum(e["Montos"]))}

def evolucion_ratio(t, proyecto, corte=None, z=None):
    """El ratio en cada fecha en que se aprobó, se implementó o se comprobó una propuesta, desde la recepción hasta hoy."""
    corte, z, v = corte or D.hoy(), z or valor(t, proyecto), vigente(t, proyecto)
    if not z["Hay_Ratio"]: return []
    ini = min(_dia(v["Fecha_Recepcion"]) or corte, corte); apr, imp = [], []
    for p in z["Props"]:
        if not p["Cuenta"] or p["Nivel"] > 1: continue
        fa = max(ini, _dia(p["Fecha_Decision"]) or ini); fi = max(fa, _dia(p["Fecha_Implementada"]) or fa); apr.append((fa, p["Neto"]))
        if p["Nivel"] == 0: imp.append((fi, p["Neto"]))
        if p["Estado"] == "Verificada" and p["Suma"] != p["Neto"]: fv = max(fi, _dia(p["Fecha_Verificada"]) or fi); apr.append((fv, p["Suma"] - p["Neto"])); imp.append((fv, p["Suma"] - p["Neto"]))
    q = lambda movs, f: round((z["Monto"] - sum(m for d, m in movs if d <= f)) / z["Area"], 2)
    return [{"Fecha": f, "Aprobado": q(apr, f), "Implementado": q(imp, f)} for f in sorted({ini, corte} | {d for d, _ in apr + imp if d <= corte})]

CAMPOS_VT = ["Especialidad", "Elemento", "Solucion_Original", "Solucion_Propuesta", "Justificacion", "Alternativa_De", "Impacto_Plazo", "Impacto_Calidad", "Riesgos", "Impacto_Normativo", "Responsable", "Evidencia"]
_CAMBIA_TECNICA = {"Especialidad", "Elemento", "Solucion_Original", "Solucion_Propuesta", "Impacto_Calidad", "Impacto_Normativo"}

def _estado_abierto(r):
    if not con_costos(r): return "Identificada"
    if not r["Valida_Economica"]: return "En evaluación"
    return "Pendiente de aprobación" if r["Valida_Tecnica"] else "Pendiente de validación técnica"

def _propuesta(t, proyecto, codigo): return next((r for r in filas(t, "ING_Valor", proyecto) if r["Codigo"] == codigo), None)

def mia(p, usuario, nombre): return p["Registrado_Por"].lower() == usuario.lower() or (bool(D.norm(nombre)) and D.norm(p["Responsable"]) == D.norm(nombre))

def armar_propuesta(t, proyecto, d, usuario, rol="pmo", nombre="", codigo=None, base=None):
    """Registra una propuesta o corrige una que todavía no se decide. Un campo que no viene en d no se toca.
    Si cambia la solución se pierde la validación técnica; si cambian los costos, la económica."""
    a, err, avi = _propuesta(t, proyecto, codigo) if codigo else None, [], []
    if not vigente(t, proyecto): return [], ["Primero registra la recepción del anteproyecto aprobado."], []
    if codigo and not a: return [], [f"{codigo} ya no está. Pulsa «Actualizar Datos»."], []
    if a and a["Estado"] not in ABIERTAS_V: return [], [f"{codigo} ya está {a['Estado'].lower()}. Para cambiarla, la PMO o Gerencia tienen que devolverla a evaluación."], []
    if not puede(rol, "proponer"): return [], ["Tu función no registra propuestas."], []
    if a and not puede(rol, "planificar") and not puede(rol, "costear") and not mia(a, usuario, nombre): return [], [f"{codigo} la registró otra persona: solo puedes corregir las tuyas."], []
    if any(c in d for c in COSTOS) and not puede(rol, "costear"): return [], ["Los costos los pone el responsable de presupuestos, la PMO o Gerencia."], []
    campos = [c for c in CAMPOS_VT + COSTOS if c in d]
    x = {c: ((f"{round(D.num(d[c]), 2):.2f}" if _txt(d[c]) != "" else "") if c in COSTOS else (f"{int(D.num(d[c]))}" if c == "Impacto_Plazo" else _txt(d[c]))) for c in campos}
    if "Elemento" in x: x["Elemento"] = " ".join(x["Elemento"].split())
    y = {**{c: "" for c in TABLAS["ING_Valor"]}, **(a or {}), **x}
    for c, n in (("Especialidad", "la especialidad"), ("Elemento", "el elemento que se analiza"), ("Solucion_Original", "la solución original"), ("Solucion_Propuesta", "la solución propuesta"), ("Justificacion", "por qué conviene")):
        if not y[c]: err.append(f"Falta {n}.")
    if any(D.num(y[c]) < 0 for c in COSTOS): err.append("Los costos no pueden ser negativos.")
    if any(y[c] != "" for c in COSTOS) and not con_costos(y): err.append("Para calcular el ahorro faltan el costo original, mayor que cero, y el alternativo. Si el elemento se elimina, el alternativo es 0.")
    if enlace_malo(y["Evidencia"]): err.append("El enlace de la evidencia tiene que empezar con http:// o https://.")
    if y["Impacto_Calidad"].startswith("Baja") and not y["Riesgos"]: err.append("Si baja la calidad, explica en «Riesgos» qué se acepta y por qué.")
    if y["Alternativa_De"] and (y["Alternativa_De"] == codigo or not _propuesta(t, proyecto, y["Alternativa_De"])): err.append("La propuesta de la que es alternativa no existe.")
    if con_costos(y) and D.num(y["Costo_Original"]) > (valor(t, proyecto)["Monto"] or float("inf")): err.append("El costo original del elemento es mayor que el costo de partida de todo el proyecto.")
    if err: return [], err, []
    if con_costos(y) and ahorro_de(y)["Neto"] <= 0: avi.append("Con esos costos no ahorra: sube el costo o queda igual.")
    igual = next((p["Codigo"] for p in propuestas(t, proyecto) if p["Codigo"] != codigo and p["Nivel"] < 3 and (D.norm(p["Especialidad"]), D.norm(p["Elemento"])) == (D.norm(y["Especialidad"]), D.norm(y["Elemento"]))), "")
    if igual: avi.append(f"{igual} es del mismo elemento: se toman como alternativas y su ahorro no se suma dos veces. Si se pueden hacer las dos, escribe un elemento más preciso.")
    if not a:
        n = max((int(m[1]) for m in (re.search(r"(\d+)$", r["Codigo"]) for r in filas(t, "ING_Valor", proyecto)) if m), default=0) + 1
        return [("ING_Valor", [{**{c: y[c] for c in CAMPOS_VT + COSTOS}, "Proyecto": proyecto, "Codigo": f"IV-{n:02d}", "Impacto_Calidad": y["Impacto_Calidad"] or CALIDAD[0], "Estado": _estado_abierto(y), "Registrado_Por": usuario, "Registrado": f"{D.ahora():%Y-%m-%d %H:%M}", "Id_Registro": nuevo_id()}], [])], [], avi
    dif, choque = _comparar(a, base or a, x, campos, codigo)
    if choque: return [], choque, []
    if not dif: return [], [], avi
    if a["Valida_Tecnica"] and _CAMBIA_TECNICA & set(dif): dif.update(Valida_Tecnica="", Fecha_Tecnica=""); avi.append("Cambió la solución: hay que validarla otra vez técnicamente.")
    if a["Valida_Economica"] and set(COSTOS) & set(dif): dif.update(Valida_Economica="", Fecha_Economica=""); avi.append("Cambiaron los costos: hay que validarlos otra vez.")
    est = _estado_abierto({**a, **dif})
    return [("ING_Valor", [], [(a, {**dif, **({"Estado": est} if est != a["Estado"] else {})})])], [], avi

def pasos(p, rol, usuario):
    """Lo que esa persona puede hacer ahora con esa propuesta, en orden."""
    e, out = p["Estado"], []
    if e in ABIERTAS_V:
        if con_costos(p) and not p["Valida_Economica"] and puede(rol, "costear"): out.append("economica")
        if not p["Valida_Tecnica"] and puede(rol, "revisar") and (p["Registrado_Por"].lower() != usuario.lower() or puede(rol, "cerrar")): out.append("tecnica")
        if e == "Pendiente de aprobación" and puede(rol, "cerrar"): out.append("aprobar")
        if e != "Identificada" and (puede(rol, "revisar") or puede(rol, "costear")): out.append("observar")
        if puede(rol, "cerrar"): out.append("rechazar")
    if e == "Aprobada" and puede(rol, "implementar"): out.append("iniciar")
    if e in ("Aprobada", "En implementación") and puede(rol, "implementar"): out.append("implementar")
    if e == "Implementada" and puede(rol, "cerrar"): out.append("verificar")
    if e in ("Aprobada", "En implementación", "Rechazada") and puede(rol, "cerrar"): out.append("reabrir")
    return out

def dar_paso(t, proyecto, codigo, paso, usuario, rol="pmo", d=None):
    """Valida, decide o avanza una propuesta. Ninguna se aprueba sin las dos validaciones, la técnica y la económica."""
    r, d, hoy = _propuesta(t, proyecto, codigo), d or {}, D.hoy(); nota = _txt(d.get("Nota"))
    if not r: return [], [f"{codigo} ya no está. Pulsa «Actualizar Datos»."], []
    if paso == "aprobar" and r["Estado"] in ABIERTAS_V and puede(rol, "cerrar") and not (r["Valida_Tecnica"] and r["Valida_Economica"]): return [], [f"{codigo} no se puede aprobar: le falta la validación {'económica' if not r['Valida_Economica'] else 'técnica'}."], []
    if paso not in pasos(r, rol, usuario): return [], [f"{codigo} está {r['Estado'].lower()}: ese paso no corresponde o no es de tu función. Pulsa «Actualizar Datos»."], []
    if paso in ("observar", "rechazar", "reabrir") and not nota: return [], ["Escribe el motivo."], []
    f = _dia(d.get("Fecha")) or hoy
    if paso == "economica": dif = {"Valida_Economica": usuario, "Fecha_Economica": hoy.isoformat()}
    elif paso == "tecnica":
        if d.get("Cumple") is not True: return [], ["Para validarla, confirma que cumple la norma, el RNE y la seguridad. Si no cumple, devuélvela."], []
        dif = {"Valida_Tecnica": usuario, "Fecha_Tecnica": hoy.isoformat()}
    elif paso == "observar": dif = {"Valida_Tecnica": "", "Fecha_Tecnica": "", "Valida_Economica": "", "Fecha_Economica": ""}
    elif paso == "aprobar":
        ps = {p["Codigo"]: p for p in propuestas(t, proyecto)}; g = _grupos([p for p in ps.values() if p["Nivel"] < 3])
        otra = next((c for c, p in ps.items() if c != codigo and p["Nivel"] < 2 and g.get(c) == g.get(codigo)), "")
        if otra: return [], [f"{otra} ya está aprobada y es alternativa de esta: las dos no se pueden aprobar, porque el ahorro se contaría dos veces."], []
        if ps[codigo]["Neto"] <= 0 and not nota: return [], ["No ahorra: para aprobarla igual, escribe por qué conviene."], []
        dif = {"Estado": "Aprobada", "Decidido_Por": usuario, "Fecha_Decision": hoy.isoformat()}
    elif paso == "rechazar": dif = {"Estado": "Rechazada", "Decidido_Por": usuario, "Fecha_Decision": hoy.isoformat()}
    elif paso == "reabrir": dif = {"Valida_Tecnica": "", "Fecha_Tecnica": "", "Valida_Economica": "", "Fecha_Economica": "", "Decidido_Por": "", "Fecha_Decision": ""}
    elif paso == "iniciar": dif = {"Estado": "En implementación"}
    elif paso == "implementar":
        ev = _txt(d.get("Evidencia")) or r["Evidencia"]
        if not ev or enlace_malo(ev): return [], ["Pega el enlace de la evidencia: el plano aprobado o el documento donde ya está el cambio."], []
        if f > hoy or f < (_dia(r["Fecha_Decision"]) or f): return [], ["La fecha tiene que estar entre la aprobación y hoy."], []
        dif = {"Estado": "Implementada", "Fecha_Implementada": f.isoformat(), "Evidencia": ev}
    else:
        c = d.get("Comprobado"); c = ahorro_de(r)["Neto"] if c is None or c != c or c == "" else round(D.num(c), 2)
        if c > D.num(r["Costo_Original"]): return [], ["El ahorro comprobado no puede ser mayor que el costo original."], []
        dif = {"Estado": "Verificada", "Ahorro_Comprobado": f"{c:.2f}", "Fecha_Verificada": hoy.isoformat()}
    if "Estado" not in dif: dif["Estado"] = _estado_abierto({**r, **dif})
    if nota or paso in ("economica", "tecnica", "aprobar"): dif["Observacion"] = nota
    return [("ING_Valor", [], [(r, {c: v for c, v in dif.items() if not _igual(r.get(c), v)})])], [], []

# ---------------------------------------------------------------- compatibilización
# Una interferencia es un choque entre los planos de dos especialidades. Se resuelve cuando se acepta la solución
# y se verifica cuando ya está en los planos corregidos.
SEVERIDADES = ["Crítica", "Alta", "Media", "Baja"]
POR_RESOLVER = ("Abierta", "Asignada", "En revisión")
EST_INTER = [*POR_RESOLVER, "Resuelta", "Verificada", "Cerrada"]
GRUPOS_X = ["Resuelta", "En curso", "Crítica o vencida", "Sin responsable"]

def _plazo(lim, corte, abierta):
    """Cuánto falta o cuánto se pasó la fecha límite de algo que sigue abierto."""
    if not abierta or not lim: return ""
    n = (lim - corte).days
    return f"Venció hace {-n} día{'s' if n != -1 else ''}" if n < 0 else ("Vence hoy" if n == 0 else (f"Vence en {n} día{'s' if n != 1 else ''}" if n <= DIAS_AVISO else "En plazo"))

def interferencias(t, proyecto, corte=None):
    corte, out = corte or D.hoy(), []
    for r in filas(t, "ING_Interferencias", proyecto):
        if r["Estado"] == RETIRADO: continue
        lim, ab = _dia(r["Limite"]), r["Estado"] in POR_RESOLVER; venc = ab and lim is not None and lim < corte; crit = ab and r["Severidad"] == "Crítica"
        out.append({**r, "Por_Resolver": ab, "Critica": crit, "Vencida": venc, "Atraso": (corte - lim).days if venc else 0, "Situacion": _plazo(lim, corte, ab), "Entre": f"{r['Especialidad_Origen']} × {r['Especialidad_Afectada']}", "Grupo": 0 if not ab else (2 if crit or venc else (1 if r["Responsable"] else 3))})
    return sorted(out, key=lambda r: (not r["Por_Resolver"], SEVERIDADES.index(r["Severidad"]) if r["Severidad"] in SEVERIDADES else 9, r["Codigo"]))

def cruces(ics):
    """Entre qué especialidades hay más choques. Da igual cuál se escribió primero."""
    x = {}
    for r in ics:
        k = tuple(sorted((r["Especialidad_Origen"], r["Especialidad_Afectada"]), key=D.norm)); x.setdefault(k, [0, 0, 0, 0])[r["Grupo"]] += 1
    return sorted(({"Entre": " × ".join(k), "Grupos": g, "Por_Resolver": sum(g[1:]), "Total": sum(g)} for k, g in x.items()), key=lambda c: (-c["Por_Resolver"], -c["Total"], c["Entre"]))

def curva_interferencias(ics, corte=None):
    """Cuántas se detectaron y cuántas se resolvieron, acumuladas a cada corte."""
    corte = corte or D.hoy(); det = [f for f in (_dia(r["Detectada"]) for r in ics) if f]; res = [f for f in (_dia(r["Fecha_Resuelta"]) for r in ics if not r["Por_Resolver"]) if f]
    if not det: return []
    return [{"Fecha": f, "Detectadas": sum(d <= f for d in det), "Resueltas": sum(d <= f for d in res)} for f in sorted(set(D._cortes_grafico(min(det), corte)) | {corte}) if f <= corte]

CAMPOS_IC = ["Especialidad_Origen", "Especialidad_Afectada", "Ubicacion", "Descripcion", "Severidad", "Plano", "Modelo_BIM", "Evidencia", "Responsable", "Limite"]

def _siguiente(t, proyecto, hoja): return max((int(m[1]) for m in (re.search(r"(\d+)$", r["Codigo"]) for r in filas(t, hoja, proyecto)) if m), default=0) + 1

def es_responsable(r, nombre): return bool(D.norm(nombre)) and D.norm(r["Responsable"]) == D.norm(nombre)

def armar_interferencias(t, proyecto, escritas, base, usuario, rol="pmo", nombre=""):
    """Registra las que salen de una sesión de compatibilización y corrige las que siguen abiertas. Las detecta cualquiera del equipo de diseño;
    el responsable y la fecha límite los pone quien dirige. El estado no se escribe: sale de la asignación y de cada paso."""
    if not puede(rol, "avanzar"): return [], ["Tu función no registra interferencias."], []
    if not vigente(t, proyecto): return [], ["Primero registra la recepción del anteproyecto aprobado."], []
    dirige, todas = puede(rol, "planificar"), interferencias(t, proyecto); actual, base = {r["Codigo"]: r for r in todas}, {b["Codigo"]: b for b in base if b.get("Codigo")}
    err, avi, nue, cam, sig = [], [], [], [], _siguiente(t, proyecto, "ING_Interferencias")
    lugar = {(tuple(sorted((D.norm(r["Especialidad_Origen"]), D.norm(r["Especialidad_Afectada"])))), D.norm(r["Ubicacion"])): r["Codigo"] for r in todas if r["Por_Resolver"]}
    for n, f in enumerate(escritas, 1):
        cod = _txt(f.get("Codigo")); x = {c: " ".join(_txt(f.get(c)).split()) for c in CAMPOS_IC}; x["Limite"] = _fecha_txt(f.get("Limite"))
        if not cod and not any(x[c] for c in CAMPOS_IC if c != "Severidad"): continue
        a = actual.get(cod); et = cod or f"Fila {n}"
        falta = [nom for c, nom in (("Especialidad_Origen", "la especialidad"), ("Especialidad_Afectada", "con cuál choca"), ("Ubicacion", "la ubicación"), ("Descripcion", "qué pasa"), ("Severidad", "la severidad")) if not x[c]]
        if falta: err.append(f"{et}: falta {', '.join(falta)}."); continue
        if D.norm(x["Especialidad_Origen"]) == D.norm(x["Especialidad_Afectada"]): err.append(f"{et}: elige dos especialidades distintas. Si el problema es de una sola, obsérvalo en su entregable."); continue
        if x["Severidad"] not in SEVERIDADES: err.append(f"{et}: elige la severidad."); continue
        if enlace_malo(x["Evidencia"]): err.append(f"{et}: el enlace tiene que empezar con http:// o https://.")
        if bool(x["Responsable"]) != bool(x["Limite"]): err.append(f"{et}: para asignarla hacen falta el responsable y la fecha límite."); continue
        if a:
            dif, choque = _comparar(a, base.get(cod, a), x, CAMPOS_IC, cod); err += choque
            if not dif: continue
            if not a["Por_Resolver"]: err.append(f"{cod} ya está {a['Estado'].lower()}: para cambiarla hay que volver a abrirla."); continue
            if not dirige and {"Responsable", "Limite"} & set(dif): err.append(f"{cod}: el responsable y la fecha límite los pone quien dirige la ingeniería."); continue
            if not dirige and a["Registrado_Por"].lower() != usuario.lower(): err.append(f"{cod} la registró otra persona: solo puedes corregir las tuyas."); continue
            est = "Abierta" if not x["Responsable"] else ("Asignada" if a["Estado"] == "Abierta" else a["Estado"])
            cam.append((a, {**dif, **({"Estado": est} if est != a["Estado"] else {})}))
        else:
            if not dirige and (x["Responsable"] or x["Limite"]): err.append(f"{et}: el responsable y la fecha límite los pone quien dirige la ingeniería."); continue
            if x["Limite"] and _dia(x["Limite"]) < D.hoy(): err.append(f"{et}: la fecha límite ya pasó."); continue
            k = (tuple(sorted((D.norm(x["Especialidad_Origen"]), D.norm(x["Especialidad_Afectada"])))), D.norm(x["Ubicacion"]))
            if k in lugar: avi.append(f"{lugar[k]} es del mismo lugar y de las mismas especialidades que IC-{sig:02d}: revisa que no sea la misma.")
            nue.append({"Proyecto": proyecto, "Codigo": f"IC-{sig:02d}", **x, "Detectada": D.hoy().isoformat(), "Estado": "Asignada" if x["Responsable"] else "Abierta", "Registrado_Por": usuario, "Registrado": f"{D.ahora():%Y-%m-%d %H:%M}", "Id_Registro": nuevo_id()}); sig += 1
    quedan = {_txt(f.get("Codigo")) for f in escritas}
    for c in base:
        if c not in actual or c in quedan: continue
        a = actual[c]
        if not dirige and a["Registrado_Por"].lower() != usuario.lower(): err.append(f"{c} la registró otra persona: no la puedes quitar.")
        elif a["Estado"] not in ("Abierta", "Asignada"): err.append(f"{c} ya tiene una solución enviada: no se puede quitar.")
        else: cam.append((a, {"Estado": RETIRADO}))
    return ([("ING_Interferencias", nue, cam)] if nue or cam else []) if not err else [], err, avi

def pasos_inter(r, rol, usuario, nombre=""):
    """Lo que esa persona puede hacer ahora con esa interferencia, en orden. Quien envía la solución no la acepta, salvo la PMO y Gerencia."""
    e, out = r["Estado"], []
    if e == "Asignada" and (puede(rol, "planificar") or (puede(rol, "avanzar") and es_responsable(r, nombre))): out.append("resolver")
    if e == "En revisión" and puede(rol, "revisar") and (r["Enviada_Por"].lower() != usuario.lower() or puede(rol, "cerrar")): out += ["aceptar", "devolver"]
    if e == "Resuelta" and puede(rol, "revisar"): out.append("verificar")
    if e == "Verificada" and puede(rol, "cerrar"): out.append("cerrar")
    if e in ("Resuelta", "Verificada", "Cerrada") and puede(rol, "cerrar"): out.append("reabrir")
    return out

def paso_inter(t, proyecto, codigo, paso, usuario, rol="pmo", d=None, nombre=""):
    r, d, hoy = next((x for x in interferencias(t, proyecto) if x["Codigo"] == codigo), None), d or {}, D.hoy().isoformat(); nota, ev = _txt(d.get("Nota")), _txt(d.get("Evidencia"))
    if not r: return [], [f"{codigo} ya no está. Pulsa «Actualizar Datos»."], []
    if paso not in pasos_inter(r, rol, usuario, nombre): return [], [f"{codigo} está {r['Estado'].lower()}: ese paso no corresponde o no es de tu función. Pulsa «Actualizar Datos»."], []
    if paso in ("devolver", "reabrir") and not nota: return [], ["Escribe el motivo."], []
    if enlace_malo(ev): return [], ["El enlace tiene que empezar con http:// o https://."], []
    if paso == "resolver":
        if not _txt(d.get("Solucion")): return [], ["Escribe cómo se resuelve y qué planos cambian."], []
        dif = {"Estado": "En revisión", "Solucion": _txt(d["Solucion"]), "Evidencia_Solucion": ev or r["Evidencia_Solucion"], "Enviada_Por": usuario, "Fecha_Envio": hoy, "Observacion": ""}
    elif paso == "devolver": dif = {"Estado": "Asignada", "Observacion": nota}
    elif paso == "aceptar": dif = {"Estado": "Resuelta", "Aceptada_Por": usuario, "Fecha_Resuelta": hoy, "Observacion": nota}
    elif paso == "verificar":
        if not ev: return [], ["Pega el enlace del plano corregido: ahí se comprueba que el choque ya no está."], []
        dif = {"Estado": "Verificada", "Plano_Corregido": ev, "Verificada_Por": usuario, "Fecha_Verificada": hoy}
    elif paso == "cerrar": dif = {"Estado": "Cerrada", "Cerrada_Por": usuario, "Fecha_Cierre": hoy}
    else: dif = {"Estado": "Asignada" if r["Responsable"] else "Abierta", "Observacion": nota, **{c: "" for c in ("Aceptada_Por", "Fecha_Resuelta", "Plano_Corregido", "Verificada_Por", "Fecha_Verificada", "Cerrada_Por", "Fecha_Cierre")}}
    return [("ING_Interferencias", [], [(r, {c: v for c, v in dif.items() if not _igual(r.get(c), v)})])], [], []

def cerrar_interferencias(t, proyecto, codigos, usuario, rol="pmo"):
    """Cierra varias de una vez: solo las que ya se comprobaron en los planos."""
    if not codigos: return [], ["Elige al menos una."], []
    cam = []
    for c in codigos:
        partes, err, _ = paso_inter(t, proyecto, c, "cerrar", usuario, rol)
        if err: return [], err, []
        cam += partes[0][2]
    return [("ING_Interferencias", [], cam)], [], []

# ---------------------------------------------------------------- constructibilidad
# Lo que el equipo de diseño revisa en los planos antes de que se construya. Su impacto económico es una referencia: no mueve el ratio por m².
TEMAS = ["Secuencia constructiva", "Accesibilidad", "Logística", "Seguridad", "Disponibilidad de materiales", "Equipos", "Coordinación entre especialidades", "Mantenimiento", "Riesgos"]
PEND_CONS = ("Por resolver", "Por validar")
EST_CONS = [*PEND_CONS, "Validada", "Incorporada", "Descartada"]
GRUPOS_C = ["Incorporada en los planos", "Por validar o por incorporar", "Vencida", "Sin recomendación"]

def constructibilidad(t, proyecto, corte=None):
    corte, out = corte or D.hoy(), []
    for r in filas(t, "ING_Constructibilidad", proyecto):
        if r["Estado"] == RETIRADO: continue
        lim, ab = _dia(r["Limite"]), r["Estado"] in PEND_CONS; venc = ab and lim is not None and lim < corte
        out.append({**r, "Pendiente": ab, "Vencida": venc, "Atraso": (corte - lim).days if venc else 0, "Situacion": _plazo(lim, corte, ab), "Grupo": 0 if r["Estado"] == "Incorporada" else (2 if venc else (3 if r["Estado"] == "Por resolver" else (1 if r["Estado"] != "Descartada" else None)))})
    return sorted(out, key=lambda r: (EST_CONS.index(r["Estado"]) if r["Estado"] in EST_CONS else 9, r["Codigo"]))

def por_tema(cos):
    """Una fila por tema de la lista, aunque todavía no tenga observaciones, y los que el equipo haya agregado."""
    vivas = [r for r in cos if r["Grupo"] is not None]
    return [{"Tema": k, "Grupos": [sum(r["Tema"] == k and r["Grupo"] == g for r in vivas) for g in range(4)], "Total": sum(r["Tema"] == k for r in vivas)} for k in list(dict.fromkeys(TEMAS + [r["Tema"] for r in vivas]))]

CAMPOS_CO = ["Tema", "Especialidad", "Elemento", "Problema", "Recomendacion", "Impacto_Plazo", "Responsable", "Limite", "Evidencia"]

def armar_constructibilidad(t, proyecto, d, usuario, rol="pmo", nombre="", codigo=None, base=None):
    """Registra una observación o corrige una que todavía no se valida. Un campo que no viene en d no se toca.
    Si cambia el problema o la recomendación, vuelve a la validación técnica."""
    a = next((r for r in constructibilidad(t, proyecto) if r["Codigo"] == codigo), None) if codigo else None; err, avi = [], []
    if not puede(rol, "proponer"): return [], ["Tu función no registra observaciones de constructibilidad."], []
    if not vigente(t, proyecto): return [], ["Primero registra la recepción del anteproyecto aprobado."], []
    if codigo and not a: return [], [f"{codigo} ya no está. Pulsa «Actualizar Datos»."], []
    if a and not a["Pendiente"]: return [], [f"{codigo} ya está {a['Estado'].lower()}. Para cambiarla, la PMO o Gerencia tienen que volver a abrirla."], []
    if a and not puede(rol, "planificar") and not puede(rol, "costear") and not mia(a, usuario, nombre): return [], [f"{codigo} la registró otra persona: solo puedes corregir las tuyas o las que tienes a cargo."], []
    if "Impacto_Economico" in d and not puede(rol, "costear"): return [], ["El impacto económico lo pone el responsable de presupuestos, la PMO o Gerencia."], []
    campos = [c for c in [*CAMPOS_CO, "Impacto_Economico"] if c in d]
    x = {c: (_fecha_txt(d[c]) if c == "Limite" else (f"{int(D.num(d[c]))}" if c == "Impacto_Plazo" else ((f"{round(D.num(d[c]), 2):.2f}" if _txt(d[c]) != "" else "") if c == "Impacto_Economico" else _txt(d[c])))) for c in campos}
    y = {**{c: "" for c in TABLAS["ING_Constructibilidad"]}, **(a or {}), **x}
    for c, n in (("Tema", "el tema"), ("Especialidad", "la especialidad"), ("Elemento", "el elemento"), ("Problema", "qué problema tiene")):
        if not y[c]: err.append(f"Falta {n}.")
    if y["Limite"] and not y["Responsable"]: err.append("Tiene fecha límite pero no responsable.")
    if not a and y["Limite"] and _dia(y["Limite"]) < D.hoy(): err.append("La fecha límite ya pasó.")
    if enlace_malo(y["Evidencia"]): err.append("El enlace tiene que empezar con http:// o https://.")
    if err: return [], err, []
    if D.num(y["Impacto_Economico"]) < 0 and "Impacto_Economico" in x and not _igual(x["Impacto_Economico"], (a or {}).get("Impacto_Economico")): avi.append("Ahorra: para que baje el ratio, regístrala también en «Ingeniería de valor».")
    est = lambda r: "Por validar" if r["Recomendacion"] else "Por resolver"
    if not a: return [("ING_Constructibilidad", [{**{c: y[c] for c in [*CAMPOS_CO, "Impacto_Economico"]}, "Proyecto": proyecto, "Codigo": f"CO-{_siguiente(t, proyecto, 'ING_Constructibilidad'):02d}", "Estado": est(y), "Registrado_Por": usuario, "Registrado": f"{D.ahora():%Y-%m-%d %H:%M}", "Id_Registro": nuevo_id()}], [])], [], avi
    dif, choque = _comparar(a, base or a, x, campos, codigo)
    if choque: return [], choque, []
    if not dif: return [], [], avi
    if a["Observacion"] and {"Problema", "Recomendacion"} & set(dif): dif["Observacion"] = ""  # ya se atendió lo que se devolvió
    e = est({**a, **dif}); return [("ING_Constructibilidad", [], [(a, {**dif, **({"Estado": e} if e != a["Estado"] else {})})])], [], avi

def pasos_cons(r, rol, usuario):
    e, out = r["Estado"], []
    if e == "Por validar" and puede(rol, "revisar") and (r["Registrado_Por"].lower() != usuario.lower() or puede(rol, "cerrar")): out += ["validar", "devolver"]
    if e == "Validada" and puede(rol, "implementar"): out.append("incorporar")
    if e in PEND_CONS and puede(rol, "revisar"): out.append("descartar")
    if e in ("Validada", "Incorporada", "Descartada") and puede(rol, "cerrar"): out.append("reabrir")
    return out

def paso_cons(t, proyecto, codigo, paso, usuario, rol="pmo", d=None):
    r, d, hoy = next((x for x in constructibilidad(t, proyecto) if x["Codigo"] == codigo), None), d or {}, D.hoy().isoformat(); nota, ev = _txt(d.get("Nota")), _txt(d.get("Evidencia"))
    if not r: return [], [f"{codigo} ya no está. Pulsa «Actualizar Datos»."], []
    if paso not in pasos_cons(r, rol, usuario): return [], [f"{codigo} está {r['Estado'].lower()}: ese paso no corresponde o no es de tu función. Pulsa «Actualizar Datos»."], []
    if paso in ("devolver", "descartar", "reabrir") and not nota: return [], ["Escribe el motivo."], []
    if paso == "validar": dif = {"Estado": "Validada", "Valida_Tecnica": usuario, "Fecha_Tecnica": hoy, "Observacion": nota}
    elif paso == "devolver": dif = {"Estado": "Por resolver", "Observacion": nota}
    elif paso == "descartar": dif = {"Estado": "Descartada", "Observacion": nota}
    elif paso == "incorporar":
        if not ev or enlace_malo(ev): return [], ["Pega el enlace del plano donde ya está la recomendación, con http:// o https://."], []
        dif = {"Estado": "Incorporada", "Evidencia": ev, "Fecha_Incorporada": hoy}
    else: dif = {"Estado": "Por validar" if r["Recomendacion"] else "Por resolver", "Observacion": nota, "Valida_Tecnica": "", "Fecha_Tecnica": "", "Fecha_Incorporada": ""}
    return [("ING_Constructibilidad", [], [(r, {c: v for c, v in dif.items() if not _igual(r.get(c), v)})])], [], []

# ---------------------------------------------------------------- checklist de oportunidades y de constructibilidad
# Cada punto se responde una vez por proyecto. «Aplica» crea la propuesta de valor y «No cumple» crea la observación: desde ahí siguen su propio camino.
# Los puntos salen de pmo_checklist y de los que agrega el equipo, que quedan para todos los proyectos nuevos.
SIN_REVISAR = "Por revisar"
LISTAS = {"V": {"Nombre": "Checklist de valor", "Agrupa": "Especialidad", "Opciones": ["Aplica", "Ya viene así", "No aplica"], "Crea": "Aplica", "Hoja": "ING_Valor", "Grupos": ["Aplica, ya es propuesta", "Ya viene así en los planos", "No aplica", SIN_REVISAR], "Donde": "Proponer o corregir"},
          "C": {"Nombre": "Checklist de constructibilidad", "Agrupa": "Tema", "Opciones": ["Cumple", "No cumple", "No aplica"], "Crea": "No cumple", "Hoja": "ING_Constructibilidad", "Grupos": ["Cumple", "No cumple", "No aplica", SIN_REVISAR], "Donde": "Registrar o corregir"}}

def _puntos(t, lista):
    """Los de la lista de arranque y los agregados por el equipo en cualquier proyecto."""
    if lista == "V": out = [dict(zip(("Codigo", "Especialidad", "Elemento", "Revisar", "Sustento", "Cuidado", "Norma", "Impacto"), p), Tema="") for p in K.VALOR]
    else: out = [dict(zip(("Codigo", "Tema", "Especialidad", "Elemento", "Revisar", "Sustento"), p), Cuidado="", Norma="", Impacto="") for p in K.CONSTRUCT]
    x, vistos = t.get("ING_Revision"), {}
    for r in ([] if x is None or x.empty else x.to_dict(orient="records")):
        cod = _txt(r.get("Codigo"))
        if not cod.startswith(f"{lista}-P"): continue
        if _txt(r.get("Estado")) == RETIRADO: vistos[cod] = None
        elif cod not in vistos: vistos[cod] = {**{c: _txt(r.get(c)) for c in ("Codigo", "Tema", "Especialidad", "Elemento", "Revisar", "Sustento", "Cuidado", "Norma")}, "Impacto": ""}
    return out + [v for v in vistos.values() if v]

def revision(t, proyecto, lista):
    """La lista con lo que se respondió en este proyecto. Si lo que se creó ya no existe, el punto vuelve a estar por revisar."""
    hechas = {r["Codigo"]: r for r in filas(t, "ING_Revision", proyecto) if r["Estado"] != RETIRADO}; L = LISTAS[lista]; out = []
    creadas = {p["Codigo"]: p for p in (propuestas(t, proyecto) if lista == "V" else constructibilidad(t, proyecto))}
    for p in _puntos(t, lista):
        r = hechas.get(p["Codigo"]); v = creadas.get(r["Vinculo"]) if r and r["Vinculo"] else None
        est = r["Estado"] if r and r["Estado"] in L["Opciones"] and (v or r["Estado"] != L["Crea"]) else SIN_REVISAR
        g = 3 if est == SIN_REVISAR else L["Opciones"].index(est)
        if v and v["Estado"] in ("Rechazada", "Descartada"): g = 2
        elif v and v["Estado"] == "Incorporada": g = 0
        out.append({**p, "_Reg": r, "Estado": est, "Detalle": r["Detalle"] if r else "", "Vinculo": v["Codigo"] if v else "", "Situacion": v["Estado"] if v else "", "Revisado_Por": r["Revisado_Por"] if r else "", "Fecha": r["Fecha"] if r else "", "Grupo": g, "Propio": p["Codigo"].startswith(f"{lista}-P")})
    return out

def por_grupo(puntos, lista):
    """Una fila por especialidad o por tema, en el orden de la lista."""
    c = LISTAS[lista]["Agrupa"]
    return [{"Nombre": k, "Grupos": [sum(p[c] == k and p["Grupo"] == g for p in puntos) for g in range(4)], "Puntos": [p for p in puntos if p[c] == k]} for k in dict.fromkeys(p[c] for p in puntos)]

def armar_revision(t, proyecto, lista, escritas, base, usuario, rol="pmo", nombre=""):
    """Guarda lo que se respondió y crea la propuesta o la observación de lo que lo necesita, con el texto de la lista y lo que escribió la persona."""
    L, err, nue, cam, creados = LISTAS[lista], [], [], [], []
    if not puede(rol, "proponer"): return [], ["Tu función no llena el checklist."], []
    if not vigente(t, proyecto): return [], ["Primero registra la recepción del anteproyecto aprobado."], []
    actual, base = {p["Codigo"]: p for p in revision(t, proyecto, lista)}, {b["Codigo"]: b for b in base}; quien = {D.norm(e["Especialidad"]): e["Responsable"] for e in especialidades(t, proyecto)}
    for f in escritas:
        cod = _txt(f.get("Codigo")); a = actual.get(cod)
        if not a: continue
        x = {"Estado": _txt(f.get("Estado")) or SIN_REVISAR, "Detalle": " ".join(_txt(f.get("Detalle")).split())}; dif, choque = _comparar(a, base.get(cod, a), x, ["Estado", "Detalle"], cod); err += choque
        if not dif: continue
        if a["Vinculo"]: err.append(f"{cod} ya es {a['Vinculo']}: su cambio se hace en «{L['Donde']}»."); continue
        if x["Estado"] != SIN_REVISAR and x["Estado"] not in L["Opciones"]: err.append(f"{cod}: elige una de las opciones."); continue
        if x["Estado"] == SIN_REVISAR and x["Detalle"]: err.append(f"{cod}: escribiste un comentario, pero falta elegir la respuesta."); continue
        if x["Estado"] in (L["Crea"], "No aplica") and not x["Detalle"]: err.append(f"{cod} · {a['Elemento']}: " + ("escribe por qué no aplica." if x["Estado"] == "No aplica" else ("escribe cómo viene hoy en los planos." if lista == "V" else "escribe qué pasa en los planos."))); continue
        vin = ""
        if x["Estado"] == L["Crea"]:
            if lista == "V": p, e, _ = armar_propuesta(t, proyecto, {"Especialidad": a["Especialidad"], "Elemento": a["Elemento"], "Solucion_Original": x["Detalle"], "Solucion_Propuesta": a["Revisar"], "Justificacion": a["Sustento"] or a["Revisar"], "Riesgos": a["Cuidado"], "Impacto_Normativo": a["Norma"], "Responsable": quien.get(D.norm(a["Especialidad"]), "")}, usuario, rol, nombre)
            else: p, e, _ = armar_constructibilidad(t, proyecto, {"Tema": a["Tema"], "Especialidad": a["Especialidad"], "Elemento": a["Elemento"], "Problema": x["Detalle"], "Recomendacion": a["Sustento"], "Responsable": quien.get(D.norm(a["Especialidad"]), "")}, usuario, rol, nombre)
            if e: err += [f"{cod}: {m}" for m in e]; continue
            reg = p[0][1][0]; pre, n = reg["Codigo"].split("-"); vin = f"{pre}-{int(n) + len(creados):02d}"; creados.append({**reg, "Codigo": vin})
        r = {**x, "Vinculo": vin, "Revisado_Por": usuario if x["Estado"] != SIN_REVISAR else "", "Fecha": D.hoy().isoformat() if x["Estado"] != SIN_REVISAR else ""}
        if a["_Reg"]: cam.append((a["_Reg"], {c: v for c, v in r.items() if not _igual(a["_Reg"].get(c), v)}))
        else: nue.append({"Proyecto": proyecto, **{c: a[c] for c in ("Codigo", "Tema", "Especialidad", "Elemento", "Revisar", "Sustento", "Cuidado", "Norma")}, **r, "Id_Registro": nuevo_id()})
    if err: return [], err, []
    avi = []
    if creados:
        cs = [c["Codigo"] for c in creados]; avi.append((f"Se creó {cs[0]}" if len(cs) == 1 else f"Se crearon {', '.join(cs[:-1])} {'e' if lista == 'V' else 'y'} {cs[-1]}") + ("; falta el costo para saber cuánto baja el ratio." if lista == "V" else "; la recomendación está por validar."))
        if lista == "V":
            otras = [p for p in propuestas(t, proyecto) if p["Nivel"] < 3]; clave = lambda p: (D.norm(p["Especialidad"]), D.norm(p["Elemento"])); ks = [clave(c) for c in creados]
            rep = list(dict.fromkeys(c["Elemento"] for c in creados if ks.count(clave(c)) > 1 or any(clave(o) == clave(c) for o in otras)))
            if rep: avi.append(f"Hay más de una propuesta para {', '.join(rep)}: se toman como alternativas y solo suma una.")
    return ([(L["Hoja"], creados, [])] if creados else []) + ([("ING_Revision", nue, cam)] if nue or cam else []), [], avi

def agregar_punto(t, proyecto, lista, d, usuario, rol="pmo"):
    """Un punto que no estaba en la lista. Queda para este y para los demás proyectos nuevos."""
    if not puede(rol, "proponer"): return [], ["Tu función no agrega puntos al checklist."], []
    x = {c: " ".join(_txt(d.get(c)).split()) for c in ("Tema", "Especialidad", "Elemento", "Revisar", "Sustento", "Cuidado")}
    falta = [n for c, n in ((("Tema", "el tema"),) if lista == "C" else ()) + (("Especialidad", "la especialidad"), ("Elemento", "el elemento"), ("Revisar", "qué optimizar" if lista == "V" else "qué comprobar"), ("Sustento", "de dónde sale el ahorro" if lista == "V" else "qué recomendar si no cumple")) if not x[c]]
    if falta: return [], [f"Falta {', '.join(falta)}."], []
    igual = next((p["Codigo"] for p in _puntos(t, lista) if (D.norm(p["Elemento"]), D.norm(p["Revisar"])) == (D.norm(x["Elemento"]), D.norm(x["Revisar"]))), "")
    if igual: return [], [f"Ese punto ya está en la lista: {igual}."], []
    h = t.get("ING_Revision"); n = max((int(m[1]) for m in (re.match(rf"^{lista}-P(\d+)$", _txt(c)) for c in ([] if h is None or h.empty else h["Codigo"])) if m), default=0) + 1
    return [("ING_Revision", [{"Proyecto": proyecto, "Codigo": f"{lista}-P{n:02d}", **x, "Norma": "", "Estado": SIN_REVISAR, "Id_Registro": nuevo_id()}], [])], [], []

def quitar_punto(t, lista, codigo, rol="pmo"):
    """Saca de la lista uno que agregó el equipo. Lo que ya se creó con él sigue igual."""
    x = t.get("ING_Revision"); r = next((r for r in ([] if x is None or x.empty else x.to_dict(orient="records")) if _txt(r.get("Codigo")) == codigo), None)
    if not puede(rol, "cerrar"): return [], ["Solo la PMO o Gerencia quitan puntos del checklist."], []
    if not r or not codigo.startswith(f"{lista}-P"): return [], ["Solo se quitan los puntos que agregó el equipo."], []
    return [("ING_Revision", [], [({c: _txt(r.get(c)) for c in TABLAS["ING_Revision"]}, {"Estado": RETIRADO})])], [], []

# ---------------------------------------------------------------- panel
def etapa(rec, ents):
    if not rec["Vigente"]: return "Sin anteproyecto"
    if ents: return "Ingeniería aprobada" if all(e["Estado"] in LISTOS for e in ents) else "Ingeniería en desarrollo"
    return "Por planificar" if rec["Estado"] == "Completa" else "Recepción con pendientes"

def avance_total(esps):
    p = sum(e["Peso"] for e in esps)
    return round(sum(e["Avance"] * e["Peso"] for e in esps) / p, 1) if p else 0.0

def resumen(t, proyecto, corte=None):
    corte = corte or D.hoy(); ents = entregables(t, proyecto, corte); esps, rec = especialidades(t, proyecto, corte, ents), estado_recepcion(t, proyecto)
    prox = min((e for e in ents if e["Estado"] not in LISTOS and e["Comprometida"] and e["Comprometida"] >= corte), key=lambda e: e["Comprometida"], default=None)
    return {"Proyecto": proyecto, "Etapa": etapa(rec, ents), "Recepcion": rec, "Avance": avance_total(esps), "Entregables": len(ents), "Aprobados": sum(e["Estado"] in LISTOS for e in ents), "En_Revision": sum(e["Estado"] == "En revisión" for e in ents), "Observados": sum(e["Estado"] == "Observado" for e in ents), "Vencidos": sum(e["Vencido"] for e in ents),
            "Por_Vencer": sum(e["Situacion"].startswith("Vence en") for e in ents), "Proximo": prox, "Ents": ents, "Esps": esps, "Valor": valor(t, proyecto), "Inter": interferencias(t, proyecto, corte), "Cons": constructibilidad(t, proyecto, corte)}

def alertas(t, proyecto, corte=None, z=None):
    """Lo que pide atención: primero las interferencias críticas y luego lo vencido, por días de atraso. Nivel 2 es urgente, 1 es aviso."""
    corte = corte or D.hoy(); z = z or resumen(t, proyecto, corte); out = []
    def pon(nivel, dias, titulo, detalle, quien="", primero=False): out.append({"Nivel": nivel, "Dias": dias, "Titulo": titulo, "Detalle": detalle, "Responsable": quien, "Primero": primero})
    for e in z["Ents"]:
        n = f"{e['Codigo']} · {e['Entregable']}"
        if e["Vencido"]: pon(2, e["Atraso"], n, f"Venció el {f_corta(e['Comprometida'])} · {e['Estado'].lower()}" + (f": {e['Observacion']}" if e["Estado"] == "Observado" and e["Observacion"] else ""), e["Responsable"])
        elif e["Estado"] == "Observado": pon(2, 0, n, "Observado: " + (e["Observacion"] or "sin detalle"), e["Responsable"])
        elif e["Situacion"].startswith("Vence en"): pon(1, -(e["Comprometida"] - corte).days, n, f"Vence el {f_corta(e['Comprometida'])} · va en {e['Avance']:g} %", e["Responsable"])
    for v in por_revisar(t, proyecto, corte):
        if v["Dias"] >= 3: pon(1, v["Dias"], f"{v['Codigo']} · {v['Entregable']}", f"La versión {v['Version']} espera revisión desde el {f_corta(v['Fecha'])}")
    r = z["Recepcion"]
    if r["Vigente"] and r["Faltan"]: pon(1, 0, "Documentos del anteproyecto", ("Falta: " if len(r["Faltan"]) == 1 else "Faltan: ") + ", ".join(r["Faltan"]))
    if r["Observados"]: pon(1, 0, "Documentos observados", ", ".join(r["Observados"]))
    for est, tit in (("Pendiente de aprobación", "Ahorros por aprobar"), ("Pendiente de validación técnica", "Ahorros por validar técnicamente"), ("En evaluación", "Ahorros por validar económicamente"), ("Identificada", "Propuestas sin costos")):
        ps = [p for p in z["Valor"]["Props"] if p["Estado"] == est]
        if ps: pon(1, 0, f"{tit} ({len(ps)})", " · ".join(f"{p['Codigo']} {p['Elemento']}" for p in ps))
    for r in z["Inter"]:
        n = f"{r['Codigo']} · {r['Entre']}"
        if r["Vencida"]: pon(2, r["Atraso"], n, f"Interferencia {r['Severidad'].lower()} en {r['Ubicacion']} · venció el {f_corta(r['Limite'])}", r["Responsable"], r["Critica"])
        elif r["Critica"]: pon(2, 0, n, f"Interferencia crítica en {r['Ubicacion']}" + (f" · límite {f_corta(r['Limite'])}" if r["Limite"] else ""), r["Responsable"] or "sin responsable", True)
    for r in z["Cons"]:
        if r["Vencida"]: pon(2, r["Atraso"], f"{r['Codigo']} · {r['Elemento']}", f"Constructibilidad · {r['Tema'].lower()} · venció el {f_corta(r['Limite'])}", r["Responsable"])
    for est, tit, lista in (("Abierta", "Interferencias sin responsable", "Inter"), ("En revisión", "Soluciones de interferencias por revisar", "Inter"), ("Resuelta", "Interferencias por comprobar en los planos", "Inter"), ("Por validar", "Recomendaciones de constructibilidad por validar", "Cons"), ("Validada", "Recomendaciones por incorporar a los planos", "Cons")):
        cs = [r["Codigo"] for r in z[lista] if r["Estado"] == est]
        if cs: pon(1, 0, f"{tit} ({len(cs)})", ", ".join(sorted(cs)))
    sin = [e["Especialidad"] for e in z["Esps"] if not (e["Responsable"] and e["Comprometida"])]
    if sin: pon(1, 0, "Especialidades sin responsable o sin fecha", ", ".join(sin))
    return sorted(out, key=lambda a: (-a["Nivel"], not a["Primero"], -a["Dias"], a["Titulo"]))

def curva(ents, corte=None):
    """Entregables comprometidos y aprobados, acumulados. Lo comprometido llega hasta la última fecha; lo aprobado, hasta hoy."""
    corte = corte or D.hoy(); com, real = [e["Comprometida"] for e in ents if e["Comprometida"]], [e["Fecha_Real"] for e in ents if e["Fecha_Real"]]
    if not com: return []
    cortes = sorted(set(D._cortes_grafico(min(com + real), max(com + [corte]))) | ({corte} if min(com + real) <= corte else set()))
    return [{"Fecha": f, "Comprometidos": sum(c <= f for c in com), "Aprobados": sum(r <= f for r in real) if f <= corte else None} for f in cortes]

# ---------------------------------------------------------------- auditoría
_QUE = {"ING_Anteproyecto": "Anteproyecto", "ING_Checklist": "Documento", "ING_Especialidades": "Especialidad", "ING_Entregables": "Entregable", "ING_Versiones": "Versión", "ING_Valor": "Propuesta de valor", "ING_Interferencias": "Interferencia", "ING_Constructibilidad": "Constructibilidad", "ING_Revision": "Checklist"}
_CAMPO = {"Fecha_Recepcion": "Fecha de recepción", "Entregado_Por": "Quién entrega", "Area_Construida": "Área construida", "Area_Util": "Área útil", "Presupuesto_Objetivo": "Presupuesto de partida", "Base_Presupuesto": "Base de los costos", "Ratio_Estimado": "Ratio estimado", "Sustento_Ratio": "De dónde sale el ratio", "Ya_Descontado": "Ahorros que ya venían en el presupuesto", "Restricciones_Tecnicas": "Restricciones técnicas", "Version": "Versión", "Comprometida": "Fecha comprometida", "Fecha_Real": "Fecha real", "Observacion": "Observación", "Revisado_Por": "Revisó", "Fecha_Revision": "Fecha de revisión",
          "Solucion_Original": "Solución original", "Solucion_Propuesta": "Solución propuesta", "Justificacion": "Justificación", "Alternativa_De": "Alternativa de", "Costo_Original": "Costo original", "Costo_Alternativo": "Costo alternativo", "Costo_Implementacion": "Costo de implementar", "Impacto_Plazo": "Impacto en plazo", "Impacto_Calidad": "Impacto en calidad", "Impacto_Normativo": "Impacto normativo",
          "Valida_Economica": "Validación económica", "Fecha_Economica": "Fecha de validación económica", "Valida_Tecnica": "Validación técnica", "Fecha_Tecnica": "Fecha de validación técnica", "Decidido_Por": "Decidió", "Fecha_Decision": "Fecha de decisión", "Fecha_Implementada": "Fecha de implementación", "Ahorro_Comprobado": "Ahorro comprobado", "Fecha_Verificada": "Fecha de verificación",
          "Especialidad_Origen": "Especialidad de origen", "Especialidad_Afectada": "Especialidad afectada", "Ubicacion": "Ubicación", "Descripcion": "Descripción", "Modelo_BIM": "Referencia BIM", "Limite": "Fecha límite", "Solucion": "Solución", "Evidencia_Solucion": "Enlace de la solución", "Enviada_Por": "Envió la solución", "Fecha_Envio": "Fecha de envío", "Aceptada_Por": "Aceptó", "Fecha_Resuelta": "Fecha en que se resolvió",
          "Plano_Corregido": "Plano corregido", "Verificada_Por": "Verificó", "Cerrada_Por": "Cerró", "Fecha_Cierre": "Fecha de cierre", "Recomendacion": "Recomendación", "Impacto_Economico": "Impacto económico", "Fecha_Incorporada": "Fecha en que se incorporó", "Detalle": "Comentario", "Vinculo": "Se creó"}
MONTOS = {_CAMPO[c] for c in ("Presupuesto_Objetivo", "Ratio_Estimado", *COSTOS, "Ahorro_Comprobado", "Impacto_Economico")}  # en el historial, solo para quien ve montos

def _clave(hoja, r): return {"ING_Anteproyecto": r.get("Version"), "ING_Checklist": r.get("Documento"), "ING_Especialidades": r.get("Especialidad"), "ING_Entregables": f"{r.get('Codigo')} {r.get('Entregable')}", "ING_Versiones": f"{r.get('Codigo')} {r.get('Version')}", "ING_Valor": f"{r.get('Codigo')} {r.get('Elemento')}", "ING_Interferencias": f"{r.get('Codigo')} {r.get('Ubicacion')}", "ING_Constructibilidad": f"{r.get('Codigo')} {r.get('Elemento')}", "ING_Revision": f"{r.get('Codigo')} {r.get('Elemento')}"}[hoja]

def auditar(proyecto, partes, usuario, rol):
    """Una línea por cada dato que cambia, con lo que decía antes: quién, cuándo y qué."""
    base, out = {"Fecha_Hora": f"{D.ahora():%Y-%m-%d %H:%M:%S}", "Proyecto": proyecto, "Usuario": usuario, "Rol": rol}, []
    for hoja, nuevos, cambios in partes:
        for r in nuevos: out.append({**base, "Que": _QUE[hoja], "Clave": _clave(hoja, r), "Campo": "Registro nuevo", "Antes": "", "Despues": _txt(r.get("Estado"))})
        for r, dif in cambios:
            for c, v in dif.items():
                if c == "Comprometida_Inicial" or _igual(r.get(c), v): continue
                if v == RETIRADO: out.append({**base, "Que": _QUE[hoja], "Clave": _clave(hoja, r), "Campo": "Retirado de la lista", "Antes": "", "Despues": ""})
                else: out.append({**base, "Que": _QUE[hoja], "Clave": _clave(hoja, r), "Campo": _CAMPO.get(c, c), "Antes": _txt(r.get(c)), "Despues": _txt(v)})
    return out

def historial(t, proyecto): return list(reversed(filas(t, "ING_Auditoria", proyecto)))
