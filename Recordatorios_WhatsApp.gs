/**
 * RECORDATORIOS POR WHATSAPP - PMO SEMBRA
 * Se pega en la hoja de Google de la app (Extensiones > Apps Script). Cada 10 minutos revisa a quién le falta
 * un reporte y le avisa: una vez antes de la hora límite y otra si ya venció. La guía está en LEEME_Recordatorios.md.
 *
 * Arranca en modo PRUEBA: anota en la hoja Avisos_WhatsApp a quién avisaría, sin enviar nada.
 * El token de WhatsApp va en Configuración del proyecto > Propiedades del script; nunca aquí ni en GitHub.
 */
var ZONA = 'America/Lima';
var HOJA_AVISOS = 'Avisos_WhatsApp';
var COLS_AVISOS = ['Fecha_Hora', 'Fecha', 'Email', 'Nombre', 'Codigo', 'Momento', 'Celular', 'Resultado'];
var MINUTOS_VENCIDO = 120;   // después de la hora límite solo se avisa dentro de este plazo
var MAX_INTENTOS = 3;        // intentos por aviso cuando WhatsApp devuelve error

// Estas reglas son las mismas de pmo_datos.py (tareas_del_dia). Si cambias una, cambia la otra.
var COLS_CONFIG = ['Codigo', 'Reporte', 'Rol_Responsable', 'Frecuencia', 'Dias', 'Hora_Limite', 'Aviso_Min', 'Activo'];
var CONFIG_DEFECTO = [
  ['RS', 'Reporte diario de avance', 'produccion, capataz', 'Diario', 'L,M,X,J,V,S', '18:00', 60, 'Sí'],
  ['TH', 'Tareo de horas hombre', 'produccion, capataz', 'Diario', 'L,M,X,J,V,S', '18:00', 60, 'Sí'],
  ['KX', 'Movimientos de almacén', 'logistica', 'Diario', 'L,M,X,J,V,S', '17:30', 60, 'Sí'],
  ['COR', 'Corregir registros observados', 'todos', 'Diario', 'L,M,X,J,V,S', '18:00', 60, 'Sí'],
  ['VAL', 'Validar registros pendientes', 'produccion, residencia, pmo', 'Diario', 'L,M,X,J,V,S', '20:00', 60, 'Sí'],
  ['RES', 'Restricciones de la semana', 'produccion', 'Semanal', 'V', '17:00', 120, 'Sí'],
  ['CIE', 'Cierre mensual del tablero', 'pmo', 'Mensual', '5', '18:00', 240, 'Sí']
];
var HOJA_REPORTE = { RS: 'RS_Campo', TH: 'TH_Tareo', KX: 'CS_Movimientos', RES: 'Restricciones_Produccion' };
var NIVEL = ['produccion', 'residencia', 'pmo'];   // nadie valida lo suyo: sube al siguiente nivel
var VALIDADOR = { RS_Campo: 'residencia', TH_Tareo: 'produccion', Concreto_Vaciados: 'residencia', Pedidos_Material: 'residencia', SC_Valorizaciones: 'pmo', Log_OT: 'pmo', CS_Compras: 'pmo', CS_Movimientos: 'pmo', CS_Recepciones: 'pmo', Planilla_Semanal: 'pmo', Flujo_Movimientos: 'pmo' };
var CONFORMIDAD = { SC_Valorizaciones: 'residencia' };   // antes de que la PMO apruebe, esta función confirma que el trabajo está hecho
var FUNCION_ROL = {
  residente: 'residencia', residente_de_obra: 'residencia', ing_residente: 'residencia', ingeniero_residente: 'residencia',
  campo: 'produccion', ingeniero_de_campo: 'produccion', ing_de_campo: 'produccion', jefe_de_campo: 'produccion',
  maestro: 'capataz', maestro_de_obra: 'capataz', tareador: 'capataz',
  jefe_de_almacen: 'almacen', almacenero: 'almacen',
  administrador: 'administracion', administrador_de_obra: 'administracion', administracion_de_obra: 'administracion',
  jefe_de_oficina_tecnica: 'oficina_tecnica', jefe_de_ssoma: 'ssoma', jefe_de_proyectos: 'proyectos'
};
var REPORTA_COMO = { almacen: 'logistica', produccion: 'campo' };
var HOJAS = ['Maestro_Proyectos', 'Usuarios_Roles', 'Config_Reportes', 'Cumplimiento_Reportes', 'Cierres_Mensuales', 'Restricciones_Produccion'].concat(Object.keys(VALIDADOR));

// ------------------------------------------------------------ lo que se ejecuta
/** Ejecútala una sola vez: programa la revisión cada 10 minutos. */
function instalar() {
  ScriptApp.getProjectTriggers().forEach(function (d) { if (d.getHandlerFunction() === 'revisarRecordatorios') ScriptApp.deleteTrigger(d); });
  ScriptApp.newTrigger('revisarRecordatorios').timeBased().everyMinutes(10).create();
  revisarRecordatorios();
}

function revisarRecordatorios() {
  var candado = LockService.getScriptLock();
  if (!candado.tryLock(5000)) return;
  try {
    var libro = SpreadsheetApp.getActiveSpreadsheet(), prop = PropertiesService.getScriptProperties().getProperties(), ahora = new Date();
    var momento = { fecha: Utilities.formatDate(ahora, ZONA, 'yyyy-MM-dd'), minutos: Number(Utilities.formatDate(ahora, ZONA, 'H')) * 60 + Number(Utilities.formatDate(ahora, ZONA, 'm')) };
    var hoja = libro.getSheetByName(HOJA_AVISOS);
    if (!hoja) { hoja = libro.insertSheet(HOJA_AVISOS); hoja.appendRow(COLS_AVISOS); }
    var grupos = avisosPorEnviar(tareasDelDia(leerTablas_(libro, HOJAS), momento), leerTablas_(libro, [HOJA_AVISOS])[HOJA_AVISOS], momento);
    if (!grupos.length) return;
    var filas = [], marca = Utilities.formatDate(ahora, ZONA, 'yyyy-MM-dd HH:mm');
    grupos.forEach(function (g) {
      var resultado = !g.celular ? 'SIN CELULAR' : (prop.MODO === 'ENVIO' ? enviarWhatsApp_(prop, g.celular, [g.nombre, g.texto]) : 'PRUEBA: no se envió');
      g.tareas.forEach(function (x) { filas.push([marca, momento.fecha, g.email, g.nombre, x.codigo, x.momento, g.celular ? '***' + g.celular.slice(-3) : '', resultado]); });
    });
    hoja.getRange(hoja.getLastRow() + 1, 1, filas.length, COLS_AVISOS.length).setNumberFormat('@').setValues(filas);
  } finally { candado.releaseLock(); }
}

/** Envía un mensaje al número de la propiedad CELULAR_PRUEBA, para comprobar la cuenta antes de pasar a MODO = ENVIO. */
function enviarPrueba() {
  var prop = PropertiesService.getScriptProperties().getProperties(), cel = celularWa(prop.CELULAR_PRUEBA);
  if (!cel) throw new Error('Falta la propiedad CELULAR_PRUEBA.');
  Logger.log(enviarWhatsApp_(prop, cel, ['PMO', 'mensaje de prueba']));
}

// ------------------------------------------------------------ reglas
function norm(t) { return String(t == null ? '' : t).trim().toLowerCase().normalize('NFKD').replace(/[^\x00-\x7f]/g, '').replace(/[ -]/g, '_'); }

function aFecha(v) {
  var t = String(v == null ? '' : v).trim(), m = t.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return m[1] + '-' + m[2] + '-' + m[3];
  m = t.match(/^(\d{1,2})[\/-](\d{1,2})[\/-](\d{4})/);
  return m ? m[3] + '-' + ('0' + m[2]).slice(-2) + '-' + ('0' + m[1]).slice(-2) : '';
}
function comoUtc_(f) { var p = f.split('-').map(Number); return new Date(Date.UTC(p[0], p[1] - 1, p[2])); }
function isoUtc_(d) { return d.toISOString().slice(0, 10); }
function diaSemana_(f) { return (comoUtc_(f).getUTCDay() + 6) % 7; }   // lunes = 0

function celularWa(v) {
  var n = String(v == null ? '' : v).replace(/\D/g, '');
  return n.length === 9 && n[0] === '9' ? '51' + n : (n.length >= 10 && n.length <= 15 ? n : '');
}

function limpiarRol(t) { return norm(t).replace(/\./g, '_').replace(/_+/g, '_').replace(/^_|_$/g, ''); }

function funcionDe(rol) {
  var r = limpiarRol(rol);
  return Object.prototype.hasOwnProperty.call(FUNCION_ROL, r) ? FUNCION_ROL[r] : (r.indexOf('produccion') >= 0 ? 'produccion' : r);
}

function rolEn(rol, lista) {
  var f = funcionDe(rol), vale = [limpiarRol(rol), f, REPORTA_COMO[f]];
  return String(lista).split(',').some(function (x) { var n = limpiarRol(x); return n !== '' && vale.indexOf(n) >= 0; });
}

/** Regla (hoja, email del autor, obra, si ya tiene conformidad) → función a la que le toca el registro. */
function quienValida(us) {
  var rolDe = {}, enObra = {};
  us.forEach(function (u) { var p = u.proyecto.trim().toLowerCase(); rolDe[u.email] = u.rol; (enObra[p] = enObra[p] || []).push(funcionDe(u.rol)); });
  var todas = [].concat(enObra.portafolio || [], enObra.todas || [], enObra.todos || [], enObra['todas las obras'] || []);
  return function (hoja, autor, obra, conforme) {
    var suya = funcionDe(rolDe[autor] || ''), n = NIVEL.indexOf(VALIDADOR[hoja]), a = NIVEL.indexOf(suya), c = CONFORMIDAD[hoja];
    var hay = function (x) { return (enObra[obra] || []).indexOf(x) >= 0 || todas.indexOf(x) >= 0; };
    if (c && !conforme && suya !== c && hay(c)) return c;
    if (a >= 0) n = Math.max(n, Math.min(a + 1, 2));
    while (n < 2 && !hay(NIVEL[n])) n++;
    return NIVEL[n];
  };
}

function tocaHoy(c, fecha) {
  var dias = String(c.Dias).toUpperCase().replace(/ /g, '');
  if (norm(c.Frecuencia) === 'mensual') {
    if (diaSemana_(fecha) > 4) return false;
    var habiles = 0;
    for (var d = 1; d <= Number(fecha.slice(8)); d++) if (diaSemana_(fecha.slice(0, 8) + ('0' + d).slice(-2)) < 5) habiles++;
    return habiles === Number(dias);
  }
  return dias.split(',').indexOf('LMXJVSD'[diaSemana_(fecha)]) >= 0;
}

function usuarios_(filas) {
  return filas.map(function (f) {
    var g = {};
    Object.keys(f).forEach(function (k) { g[norm(k)] = String(f[k]).trim(); });
    return { email: (g.email || g.correo || '').toLowerCase(), nombre: g.nombre || '', rol: g.rol || '', proyecto: g.proyecto_asignado || '', celular: celularWa(g.celular || g.telefono || g.whatsapp) };
  }).filter(function (u) { return u.email; });
}

function estadoVal_(f) { return String(f.Estado_Validacion == null ? '' : f.Estado_Validacion).trim().toLowerCase() || 'aprobado'; }

/** Una fila por persona y reporte que le toca hoy. momento = {fecha: 'aaaa-mm-dd', minutos: minutos desde medianoche}. */
function tareasDelDia(t, momento) {
  var fecha = momento.fecha, lunes = isoUtc_(new Date(comoUtc_(fecha).getTime() - diaSemana_(fecha) * 86400000));
  var us = usuarios_(t.Usuarios_Roles || []), regla = quienValida(us), proy = {}, declarado = [], salida = [];
  (t.Maestro_Proyectos || []).forEach(function (p) { if (String(p.Nombre_Proyecto || '').trim()) proy[String(p.Nombre_Proyecto).trim().toLowerCase()] = String(p.Estado || '').toLowerCase(); });
  (t.Cumplimiento_Reportes || []).forEach(function (c) {
    declarado.push({ f: aFecha(c.Fecha), e: String(c.Email).trim().toLowerCase(), k: String(c.Codigo).trim().toUpperCase(), p: String(c.Proyecto == null ? '' : c.Proyecto).trim().toLowerCase(), r: String(c.Motivo == null ? '' : c.Motivo).indexOf('Reunión de restricciones') === 0 });
  });
  var config = t.Config_Reportes || [];
  if (!config.length || !COLS_CONFIG.every(function (c) { return c in config[0]; }))
    config = CONFIG_DEFECTO.map(function (f) { var o = {}; COLS_CONFIG.forEach(function (c, i) { o[c] = f[i]; }); return o; });
  var texto = function (f, c) { return String(f[c] == null ? '' : f[c]).trim().toLowerCase(); };

  config.forEach(function (c) {
    if (['si', 'x', '1', 'true'].indexOf(norm(c.Activo)) < 0 || !tocaHoy(c, fecha)) return;
    var cod = String(c.Codigo).trim().toUpperCase();
    us.forEach(function (u) {
      if (!(rolEn(u.rol, c.Rol_Responsable) || cod === 'COR' || (cod === 'VAL' && NIVEL.indexOf(funcionDe(u.rol)) >= 0))) return;
      var alcance = u.proyecto.toLowerCase() in proy ? u.proyecto.toLowerCase() : null, ok = false, detalle = '', desde = norm(c.Frecuencia) === 'semanal' ? lunes : fecha;
      if (alcance && HOJA_REPORTE[cod] && /iniciar|termin|cerrad|suspend|paraliz/.test(proy[alcance])) return;
      if (HOJA_REPORTE[cod]) {
        var campo = cod === 'RES' ? 'Fecha_Registro' : 'Fecha';
        ok = (t[HOJA_REPORTE[cod]] || []).some(function (f) { var d = aFecha(f[campo]); return d && desde <= d && d <= fecha && (texto(f, 'Registrado_Por') === u.email || (alcance && (cod === 'RS' || cod === 'TH' || cod === 'RES'))) && (!alcance || texto(f, 'Proyecto') === alcance); });
      } else if (cod === 'VAL' || cod === 'COR') {
        var n = 0;
        Object.keys(VALIDADOR).forEach(function (h) {
          (t[h] || []).forEach(function (f) {
            if (alcance && texto(f, 'Proyecto') !== alcance) return;
            var autor = texto(f, 'Registrado_Por'), e = estadoVal_(f);
            if (cod === 'COR') { if (e === 'observado' && autor === u.email) n++; }
            else if (e === 'pendiente' && funcionDe(u.rol) === regla(h, autor, texto(f, 'Proyecto'), texto(f, 'Conforme_Por') !== '')) n++;
          });
        });
        if (cod === 'COR' && !n) return;
        ok = n === 0; detalle = n ? n + ' por ' + (cod === 'COR' ? 'corregir' : 'validar') : '';
      } else if (cod === 'CIE') {
        var fin = isoUtc_(new Date(comoUtc_(fecha.slice(0, 8) + '01').getTime() - 86400000));
        ok = (t.Cierres_Mensuales || []).some(function (f) { return aFecha(f.Cierre).slice(0, 7) === fin.slice(0, 7); });
        detalle = 'Cierre de ' + fin.slice(5, 7) + '/' + fin.slice(0, 4);
      }
      if (!ok && cod !== 'VAL' && cod !== 'COR') {
        // Lo semanal vale cualquier día de la semana, y la reunión de restricciones vale para toda la obra.
        var decl = declarado.filter(function (d) { return d.k === cod && d.f && desde <= d.f && d.f <= fecha && (d.e === u.email || (d.r && alcance && d.p === alcance)); });
        if (decl.length) { ok = true; detalle = decl.some(function (d) { return d.r; }) ? 'Reunión de la semana hecha' : 'Declaró sin actividad'; }
      }
      var m = String(c.Hora_Limite).trim().match(/^(\d{1,2})[:.h](\d{2})/), limite = m ? Math.min(Number(m[1]), 23) * 60 + Math.min(Number(m[2]), 59) : 1080;
      var resta = limite - momento.minutos, aviso = String(c.Aviso_Min).trim() === '' || isNaN(Number(c.Aviso_Min)) ? 60 : Number(c.Aviso_Min);
      salida.push({ email: u.email, nombre: u.nombre, rol: u.rol, celular: u.celular, proyecto: u.proyecto, codigo: cod, reporte: String(c.Reporte), hora: ('0' + Math.floor(limite / 60)).slice(-2) + ':' + ('0' + limite % 60).slice(-2),
        estado: ok ? 'Cumplido' : (resta < 0 ? 'Vencido' : (resta <= aviso ? 'Por vencer' : 'Pendiente')), minutos: resta, detalle: detalle });
    });
  });
  return salida;
}

/** Junta en un solo mensaje por persona lo que está por vencer o acaba de vencer y todavía no se le avisó. */
function avisosPorEnviar(tareas, previos, momento) {
  var hechos = {}, grupos = {};
  (previos || []).forEach(function (p) {
    if (aFecha(p.Fecha) !== momento.fecha) return;
    var k = [String(p.Email).toLowerCase(), p.Codigo, p.Momento].join('|');
    hechos[k] = String(p.Resultado).indexOf('ERROR') === 0 ? Math.max(hechos[k] || 0, 0) + 1 : MAX_INTENTOS;
  });
  tareas.forEach(function (x) {
    var cuando = x.estado === 'Por vencer' ? 'antes' : (x.estado === 'Vencido' && x.minutos >= -MINUTOS_VENCIDO ? 'vencido' : '');
    if (!cuando || (hechos[[x.email, x.codigo, cuando].join('|')] || 0) >= MAX_INTENTOS) return;
    var g = grupos[x.email] = grupos[x.email] || { email: x.email, nombre: String(x.nombre).split(' ')[0] || 'equipo', celular: x.celular, tareas: [], partes: [] };
    var lugar = x.proyecto && ['VAL', 'CIE', 'COR'].indexOf(x.codigo) < 0 ? ' de ' + x.proyecto : '';
    g.tareas.push({ codigo: x.codigo, momento: cuando });
    g.partes.push(x.reporte + lugar + (x.detalle ? ' (' + x.detalle + ')' : '') + (cuando === 'antes' ? ', límite ' : ', venció a las ') + x.hora);
  });
  return Object.keys(grupos).map(function (k) { grupos[k].texto = grupos[k].partes.join('; '); return grupos[k]; });
}

// ------------------------------------------------------------ hojas y envío
function leerTablas_(libro, nombres) {
  var t = {};
  nombres.forEach(function (n) {
    var h = libro.getSheetByName(n), v = h ? h.getDataRange().getDisplayValues() : [];
    t[n] = v.slice(1).filter(function (f) { return f.some(function (c) { return String(c).trim(); }); }).map(function (f) {
      var o = {};
      v[0].forEach(function (c, i) { if (String(c).trim() && !(String(c).trim() in o)) o[String(c).trim()] = f[i]; });
      return o;
    });
  });
  return t;
}

function enviarWhatsApp_(prop, celular, textos) {
  if (!prop.WA_TOKEN || !prop.WA_PHONE_ID) return 'ERROR: faltan WA_TOKEN o WA_PHONE_ID en las propiedades del script';
  var cuerpo = { messaging_product: 'whatsapp', to: celular, type: 'template', template: { name: prop.WA_PLANTILLA || 'recordatorio_reporte', language: { code: prop.WA_IDIOMA || 'es' },
    components: [{ type: 'body', parameters: textos.map(function (x) { return { type: 'text', text: String(x).replace(/\s+/g, ' ').slice(0, 900) }; }) }] } };
  try {
    var r = UrlFetchApp.fetch('https://graph.facebook.com/' + (prop.WA_VERSION || 'v25.0') + '/' + prop.WA_PHONE_ID + '/messages',
      { method: 'post', contentType: 'application/json', headers: { Authorization: 'Bearer ' + prop.WA_TOKEN }, payload: JSON.stringify(cuerpo), muteHttpExceptions: true });
    if (r.getResponseCode() === 200) return 'ENVIADO';
    var detalle = '';
    try { detalle = JSON.parse(r.getContentText()).error.message; } catch (e) { detalle = ''; }
    return 'ERROR ' + r.getResponseCode() + ': ' + String(detalle).slice(0, 180);
  } catch (e) { return 'ERROR: no hubo conexión con WhatsApp'; }
}
