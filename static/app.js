'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const labels = {presente:'Presente', tarde:'Tarde', ausente:'Ausente', pendiente:'Pendiente', automatico:'Automático'};
const state = {page:'attendance', user:null, students:[], courses:[], sessions:[], courseId:null, sessionId:null, detail:null, filter:'all', search:'', studentSearch:'', report:null, reportFilters:{student_id:'', course_id:'', from_date:'', to_date:''}, renderId:0};
let setupRequired = false;
let toastTimer;
let currentDate;

function localDate() { return new Intl.DateTimeFormat('en-CA', {timeZone:'America/Argentina/Buenos_Aires',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()); }
function dateLabel(value, long = false) { return new Intl.DateTimeFormat('es-AR', {day:'numeric', month:long ? 'long' : 'short',year:'numeric'}).format(new Date(`${value}T12:00:00`)); }
function initials(student) { return esc((student.first_name[0] || '') + (student.last_name[0] || '')); }
function studentName(student) { return `${student.last_name}, ${student.first_name}`; }
function badge(status) { return `<span class="badge ${esc(status || '')}">${labels[status] || 'Pendiente'}</span>`; }
function option(value, label, selected) { return `<option value="${esc(value)}" ${String(value) === String(selected) ? 'selected' : ''}>${esc(label)}</option>`; }
function toast(message, error = false) { clearTimeout(toastTimer); const el = $('#toast'); el.textContent = message; el.className = `toast${error ? ' error' : ''}`; el.hidden = false; toastTimer = setTimeout(() => { el.hidden = true; }, error ? 6500 : 4000); }

async function api(path, options = {}) {
  let response;
  try { response = await fetch(`/api${path}`, {credentials:'same-origin', ...options, headers:{'Content-Type':'application/json', ...options.headers}}); }
  catch { throw new Error('No se pudo conectar con el servidor. Revisá que el sistema esté en ejecución.'); }
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && state.user) { state.user = null; $('#app').hidden = true; $('#auth').hidden = false; $('#modal').close(); }
    throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo completar la operación.');
  }
  return data;
}
const send = (path, method, body) => api(path, {method, ...(body ? {body:JSON.stringify(body)} : {})});
function errorIn(element, message) { element.textContent = message; element.hidden = false; }
async function submitting(form, task) {
  const buttons = $$('button[type="submit"]', form);
  buttons.forEach(b => { b.disabled = true; });
  const error = $('.form-error', form);
  if (error) error.hidden = true;
  try { await task(); }
  catch (e) { if (error && form.isConnected) errorIn(error, e.message); else toast(e.message, true); }
  finally { buttons.forEach(b => { b.disabled = false; }); }
}
function empty(title, message, action = '', actionLabel = '', symbol = 'book') {
  return `<div class="empty"><div class="empty-icon">${icon(symbol)}</div><h3>${esc(title)}</h3><p>${esc(message)}</p>${action ? `<button class="button primary" data-action="${action}">${icon('plus')}${esc(actionLabel)}</button>` : ''}</div>`;
}
function heading(eyebrow, title, subtitle, action = '', button = '') {
  return `<div class="page-heading"><div><span class="eyebrow">${eyebrow}</span><h1>${title}</h1><p>${subtitle}</p></div>${action ? `<button class="button primary" data-action="${action}">${icon('plus')}${button}</button>` : ''}</div>`;
}
function stats(summary) {
  return `<div class="stats">${[
    ['total','Alumnos en la jornada','users','', 'Lista de la materia'],
    ['presente','Presentes','check','green','Llegaron a tiempo'],
    ['tarde','Tardanzas','clock','amber','Llegaron después'],
    ['ausente','Ausentes','close','red','Ausencias registradas']
  ].map(([key,title,symbol,color,caption]) => `<div class="stat ${color}"><div class="stat-top">${title}<span class="stat-icon">${icon(symbol)}</span></div><strong class="stat-number">${summary?.[key] ?? 0}</strong><span class="stat-caption">${caption}</span></div>`).join('')}</div>`;
}

async function init() {
  try {
    const [status, health] = await Promise.all([api('/auth/status'),api('/health')]);
    currentDate = health.date;
    setupRequired = status.setup_required;
    if (!setupRequired) {
      try { state.user = await api('/auth/me'); } catch { /* Login is expected on a fresh browser. */ }
    }
    $('#loading').hidden = true;
    configureAuth();
    if (state.user) await enterApp(); else $('#auth').hidden = false;
  } catch (e) { $('#loading').innerHTML = `${empty('No pudimos iniciar el sistema', e.message)}<button class="button" id="retry">Volver a intentar</button>`; $('#retry').onclick = () => location.reload(); }
}
function configureAuth() {
  $('#setup-name').hidden = !setupRequired;
  $('[name="name"]', $('#auth-form')).required = setupRequired;
  $('#password-help').hidden = !setupRequired;
  $('#auth-title').textContent = setupRequired ? 'Empecemos por tu cuenta' : 'Qué bueno verte de nuevo';
  $('#auth-description').textContent = setupRequired ? 'Configurá el acceso del docente para comenzar a organizar la asistencia.' : 'Ingresá a tu espacio para seguir de cerca cada clase.';
  $('#auth-submit').textContent = setupRequired ? 'Crear mi cuenta' : 'Ingresar';
  const password = $('[name="password"]', $('#auth-form'));
  password.minLength = setupRequired ? 10 : 1;
  password.autocomplete = setupRequired ? 'new-password' : 'current-password';
}
$('#auth-form').addEventListener('submit', event => {
  event.preventDefault(); const form = event.currentTarget;
  submitting(form, async () => {
    const data = Object.fromEntries(new FormData(form));
    if (!setupRequired) delete data.name;
    state.user = await send(`/auth/${setupRequired ? 'setup' : 'login'}`, 'POST', data);
    setupRequired = false; configureAuth(); form.reset(); await enterApp();
  });
});
async function enterApp() {
  $('#auth').hidden = true; $('#app').hidden = false;
  $('#profile-name').textContent = state.user.name;
  $('#profile-avatar').textContent = state.user.name.slice(0,1).toUpperCase();
  $('#today').textContent = dateLabel(currentDate || localDate(), true);
  await route();
}
async function logout() {
  try { await send('/auth/logout', 'POST'); state.user = null; state.report = null; $('#app').hidden = true; $('#auth').hidden = false; $('#modal').close(); configureAuth(); }
  catch(e) { toast(e.message, true); }
}
$('#logout').onclick = logout;
$('#mobile-logout').onclick = logout;
window.addEventListener('hashchange', () => { if (state.user) route(); });
async function route() {
  const page = location.hash.slice(1) || 'attendance';
  state.page = ['attendance','students','courses','reports'].includes(page) ? page : 'attendance';
  $('#breadcrumb').textContent = {attendance:'Asistencia',students:'Alumnos',courses:'Materias',reports:'Informes'}[state.page];
  $$('nav a').forEach(a => { a.classList.toggle('active',a.dataset.page === state.page); if (a.dataset.page === state.page) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current'); });
  if ($('#modal').open) $('#modal').close();
  await render();
  window.scrollTo({top:0});
}
async function render() {
  const renderId = ++state.renderId;
  try {
    const [students,courses] = await Promise.all([api('/students'),api('/courses')]);
    if (renderId !== state.renderId || !state.user) return;
    state.students = students; state.courses = courses;
    if (state.page === 'attendance') await renderAttendance(renderId);
    else if (state.page === 'students') renderStudents();
    else if (state.page === 'courses') renderCourses();
    else renderReports();
  } catch(e) { if (renderId === state.renderId && state.user) { $('#page').innerHTML = empty('No pudimos cargar esta vista',e.message, 'reload','Reintentar'); } }
}
async function renderAttendance(renderId) {
  if (!state.courses.some(c => c.id === state.courseId)) state.courseId = (state.courses.find(c => c.active) || state.courses[0])?.id || null;
  const sessions = state.courseId ? await api(`/sessions?course_id=${state.courseId}`) : [];
  if (renderId !== state.renderId) return;
  state.sessions = sessions;
  if (!sessions.some(s => s.id === state.sessionId)) state.sessionId = sessions[0]?.id || null;
  const detail = state.sessionId ? await api(`/sessions/${state.sessionId}`) : null;
  if (renderId !== state.renderId) return;
  state.detail = detail;
  const s = detail?.session;
  const available = state.courses.some(c => c.active);
  $('#page').innerHTML = heading('EL AULA, EN ORDEN', 'Control de asistencia', 'Cada alumno, cada clase. Todo al día.', available ? 'new-session' : '', 'Nueva jornada') + stats(detail?.summary) +
    (state.courses.length ? `<div class="context-bar"><label>Materia<select id="course-select" aria-label="Materia de la jornada">${state.courses.map(c => option(c.id,c.name + (!c.active ? ' · Archivada' : ''),state.courseId)).join('')}</select></label><label>Jornada<select id="session-select" aria-label="Jornada">${sessions.length ? sessions.map(s => option(s.id,`${dateLabel(s.date)} · ${s.start_time} h${s.closed ? ' · Cerrada' : ''}`,state.sessionId)).join('') : '<option>Sin jornadas todavía</option>'}</select></label><span class="status-pill"><i></i>${s ? s.closed ? 'Jornada cerrada' : 'Jornada abierta' : 'Lista para comenzar'}</span></div>` : '') +
    (!s ? `<div class="panel">${!state.students.length ? empty('Tu primera clase empieza acá','Agregá tus alumnos, creá una materia e inscribilos. Después podrás abrir una jornada y tomar asistencia.','new-student','Agregar primer alumno','users') : !state.courses.length ? empty('Dale un lugar a tu próxima clase','Creá una materia e inscribí a tus alumnos para comenzar.','new-course','Crear materia') : empty('Todo listo para una nueva jornada','Revisá las inscripciones de la materia y abrí una jornada para tomar asistencia.',available ? 'new-session' : '', 'Abrir jornada','calendar')}</div>` :
    `<div class="attendance-layout"><div><section class="panel register-panel"><div class="panel-heading"><div class="register-symbol">${icon('id')}</div><h2>Registrar por DNI</h2><p>Un número. Un registro. Listo.</p></div><div class="panel-body">${s.closed ? `<div class="inline-message">Esta jornada está cerrada. Podés corregir los registros desde la lista, indicando un motivo.</div>` : `<form id="mark-form" class="stack"><label>DNI del alumno<input class="dni-input" name="dni" inputmode="numeric" placeholder="Ej. 40123456" required maxlength="12" autocomplete="off" aria-label="DNI del alumno"></label><div><label>Estado de asistencia</label><div class="segmented" role="group" aria-label="Estado de asistencia">${['automatico','presente','tarde','ausente'].map((k,i) => `<button type="button" data-status="${k}" class="${i === 0 ? 'selected' : ''}" aria-pressed="${i === 0}">${labels[k]}</button>`).join('')}</div><input type="hidden" name="status" value="automatico"></div><details class="optional-fields"><summary>Hora de llegada y observación</summary><div class="stack"><label>Hora de llegada (opcional)<input type="time" name="arrival_time"></label><label>Observación<textarea name="note" maxlength="500" placeholder="Agregá una observación…"></textarea></label></div></details><p class="form-error" role="alert" hidden></p><button class="button primary wide" type="submit">Registrar asistencia${icon('arrow')}</button></form><p class="register-hint">${icon('lock')}El DNI debe pertenecer a un alumno de esta jornada.</p>`}</div></section><div class="session-info"><strong>${icon('clock')} El horario de esta clase</strong>Inicio: ${s.start_time} h · Tolerancia: ${s.grace_minutes} min.<br>El modo automático calcula la tardanza con la hora de llegada.${!s.closed ? `<button class="button" data-action="close-session">${icon('check')}Cerrar jornada</button>` : ''}</div></div><section class="panel roster-panel"><div class="panel-heading"><div><h2>Alumnos de la jornada <span class="muted">· ${detail.summary.total}</span></h2><p>Los registros guardados de esta clase.</p></div>${icon('users')}</div><div class="table-tools"><div class="search-field">${icon('search')}<input id="roster-search" placeholder="Buscar por nombre o DNI" aria-label="Buscar alumno en la jornada" value="${esc(state.search)}"></div><div class="filter-tabs" role="group" aria-label="Filtrar por estado">${[['all','Todos'],['presente','Presentes'],['tarde','Tarde'],['ausente','Ausentes'],['pendiente','Pendientes']].map(([key,label]) => `<button data-filter="${key}" class="${state.filter === key ? 'active' : ''}">${label}</button>`).join('')}</div></div><div id="roster-table"></div></section></div>`);
  if ($('#course-select')) $('#course-select').onchange = event => { state.courseId = Number(event.target.value); state.sessionId = null; state.filter = 'all'; state.search = ''; render(); };
  if ($('#session-select')) $('#session-select').onchange = event => { state.sessionId = Number(event.target.value); state.filter = 'all'; render(); };
  if (s) {
    renderRoster();
    $('#roster-search').oninput = event => { state.search = event.target.value; renderRoster(); };
    $$('[data-filter]').forEach(b => { b.onclick = () => { state.filter = b.dataset.filter; $$('[data-filter]').forEach(x => x.classList.toggle('active',x === b)); renderRoster(); }; });
  }
  if ($('#mark-form')) {
    const form = $('#mark-form');
    $$('[data-status]',form).forEach(b => { b.onclick = () => { form.elements.status.value = b.dataset.status; $$('[data-status]',form).forEach(x => { x.classList.toggle('selected',x === b); x.setAttribute('aria-pressed',String(x === b)); }); }; });
    form.onsubmit = event => {
      event.preventDefault();
      submitting(form, async () => { const data = Object.fromEntries(new FormData(form)); if (!data.arrival_time) delete data.arrival_time; const record = await send(`/sessions/${s.id}/attendance`,'POST',data); toast(`Asistencia guardada · ${labels[record.status]}`); await render(); $('#mark-form input[name="dni"]')?.focus(); });
    };
  }
}
function renderRoster() {
  const {rows,summary} = state.detail;
  const q = state.search.toLocaleLowerCase('es');
  const filtered = rows.filter(r => (state.filter === 'all' || (r.status || 'pendiente') === state.filter) && `${r.first_name} ${r.last_name} ${r.dni}`.toLocaleLowerCase('es').includes(q));
  $('#roster-table').innerHTML = filtered.length ? `<div class="table-wrap"><table><thead><tr><th>Alumno</th><th>Estado</th><th>Llegada</th><th>Acción</th></tr></thead><tbody>${filtered.map(r => `<tr><td><div class="student-cell"><span class="avatar">${initials(r)}</span><div><span class="student-name">${esc(studentName(r))}</span><span class="student-sub">DNI ${esc(r.dni)}</span></div></div></td><td>${badge(r.status)}</td><td class="mono">${esc(r.arrival_time || '—')}</td><td><button class="table-action" data-action="correct" data-id="${r.id}">${r.status ? 'Corregir' : 'Registrar'}</button></td></tr>`).join('')}</tbody></table></div><div class="table-footer"><span>${filtered.length} de ${summary.total} alumnos</span><div class="progress-caption"><div class="mini-progress"><span></span><i></i></div>${summary.total - summary.pendiente}/${summary.total} registrados</div></div>` : empty('Sin coincidencias','Probá con otro nombre, DNI o estado.','','','search');
  // Use DOM style API so the document can keep a strict no-inline-style CSP.
  const bar = $('.mini-progress span');
  const rest = $('.mini-progress i');
  if (bar && rest) { bar.style.flexGrow = String(summary.total - summary.pendiente); rest.style.flexGrow = String(summary.pendiente); }
}
function renderStudents() {
  $('#page').innerHTML = heading('PERSONAS, ANTES QUE NÚMEROS','Tus alumnos','Una lista organizada para acompañar cada trayectoria.','new-student','Nuevo alumno') + `<div class="list-toolbar"><div class="search-field">${icon('search')}<input id="students-search" value="${esc(state.studentSearch)}" placeholder="Buscar por nombre, apellido o DNI" aria-label="Buscar alumno"></div><p>${state.students.filter(s => s.active).length} alumnos activos · ${state.students.length} en total</p></div><section class="panel" id="students-table"></section>`;
  renderStudentTable();
  $('#students-search').oninput = event => { state.studentSearch = event.target.value; renderStudentTable(); };
}
function renderStudentTable() {
  const q = state.studentSearch.toLocaleLowerCase('es');
  const students = state.students.filter(s => `${s.first_name} ${s.last_name} ${s.dni}`.toLocaleLowerCase('es').includes(q));
  $('#students-table').innerHTML = students.length ? `<div class="table-wrap"><table><thead><tr><th>Alumno</th><th>DNI</th><th>Estado</th><th>Opciones</th></tr></thead><tbody>${students.map(s => `<tr><td><div class="student-cell"><span class="avatar">${initials(s)}</span><strong>${esc(studentName(s))}</strong></div></td><td class="mono">${esc(s.dni)}</td><td><span class="badge ${s.active ? 'presente' : ''}">${s.active ? 'Activo' : 'Archivado'}</span></td><td><div class="row"><button class="table-action" data-action="edit-student" data-id="${s.id}">Editar</button><button class="table-action" data-action="student-report" data-id="${s.id}">Ver informe</button></div></td></tr>`).join('')}</tbody></table></div>` : empty(state.students.length ? 'Sin coincidencias' : 'Conocé a tu próxima clase',state.students.length ? 'Probá con otro nombre o DNI.' : 'Agregá los alumnos que formarán parte de tus materias.',state.students.length ? '' : 'new-student','Agregar alumno','users');
}
function renderCourses() {
  $('#page').innerHTML = heading('UN LUGAR PARA CADA CLASE','Tus materias','Organizá las inscripciones y prepará tu próxima jornada.','new-course','Nueva materia') +
    (state.courses.length ? `<div class="course-grid">${state.courses.map(c => `<article class="panel course-card"><div class="row between"><span class="course-symbol">${icon('book')}</span><span class="badge ${c.active ? 'presente' : ''}">${c.active ? 'Activa' : 'Archivada'}</span></div><h3>${esc(c.name)}</h3><p>${esc(c.description || 'Tu espacio para compartir, aprender y llevar el seguimiento de cada clase.')}</p><div class="course-meta">${icon('users')}${c.student_ids.filter(id => state.students.some(s => s.id === id && s.active)).length} alumnos activos inscriptos</div><div class="course-actions"><button class="button soft" data-action="enroll" data-id="${c.id}">${icon('users')}Inscripciones</button><button class="button" data-action="edit-course" data-id="${c.id}">${icon('edit')}Editar</button><button class="icon-button" data-action="course-attendance" data-id="${c.id}" title="Ver asistencia" aria-label="Ver asistencia de ${esc(c.name)}">${icon('arrow')}</button></div></article>`).join('')}</div>` : `<div class="panel">${empty('Una materia, un nuevo comienzo','Creá tu primera materia y elegí los alumnos que participarán.','new-course','Crear materia')}</div>`);
}

function modal(title, content, onSubmit) {
  $('#modal-title').textContent = title; $('#modal-body').innerHTML = content;
  if (!$('#modal').open) $('#modal').showModal();
  const form = $('form', $('#modal'));
  if (form && onSubmit) form.onsubmit = event => { event.preventDefault(); submitting(form, () => onSubmit(form)); };
}
$('#modal-close').onclick = () => $('#modal').close();
$('#modal').addEventListener('click', event => { if (event.target === $('#modal')) { const rect = event.target.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) event.target.close(); } });
const modalActions = (label = 'Guardar') => `<p class="form-error" role="alert" hidden></p><div class="form-actions"><button type="button" class="button" data-action="cancel">Cancelar</button><button type="submit" class="button primary">${label}</button></div>`;
function studentModal(id) {
  const s = state.students.find(s => s.id === id);
  modal(s ? 'Editar alumno' : 'Nuevo alumno', `<form class="stack"><div class="form-row"><label>Nombre<input name="first_name" value="${esc(s?.first_name)}" required maxlength="80" autocomplete="given-name"></label><label>Apellido<input name="last_name" value="${esc(s?.last_name)}" required maxlength="80" autocomplete="family-name"></label></div><label>DNI<input name="dni" value="${esc(s?.dni)}" required inputmode="numeric" minlength="7" maxlength="12" placeholder="7 u 8 dígitos"></label>${s ? `<label>Estado<select name="active">${option('true','Activo',Boolean(s.active))}${option('false','Archivado',Boolean(s.active))}</select></label><p class="help">Archivar conserva el historial y excluye al alumno de las nuevas jornadas.</p>` : `<p class="help">Después de guardar, inscribí al alumno en una materia desde la sección Materias.</p>`}${modalActions(s ? 'Guardar cambios' : 'Agregar alumno')}</form>`, async form => {
    const data = Object.fromEntries(new FormData(form)); data.active = data.active !== 'false';
    await send(s ? `/students/${id}` : '/students',s ? 'PUT' : 'POST',data); $('#modal').close(); toast(s ? 'Alumno actualizado' : 'Alumno agregado. Ya podés inscribirlo en una materia.'); await render();
  });
}
function courseModal(id) {
  const c = state.courses.find(c => c.id === id);
  modal(c ? 'Editar materia' : 'Nueva materia', `<form class="stack"><label>Nombre de la materia<input name="name" required minlength="2" maxlength="100" value="${esc(c?.name)}" placeholder="Ej. Programación III"></label><label>Descripción o comisión<textarea name="description" maxlength="240" placeholder="Ej. 3.er año · Comisión A">${esc(c?.description)}</textarea></label>${c ? `<label>Estado<select name="active">${option('true','Activa',Boolean(c.active))}${option('false','Archivada',Boolean(c.active))}</select></label><p class="help">Archivar conserva las jornadas y sus informes.</p>` : ''}${modalActions(c ? 'Guardar cambios' : 'Crear materia')}</form>`, async form => {
    const data = Object.fromEntries(new FormData(form)); data.active = data.active !== 'false';
    const saved = await send(c ? `/courses/${id}` : '/courses',c ? 'PUT' : 'POST',data); $('#modal').close(); toast(c ? 'Materia actualizada' : 'Materia creada. Elegí los alumnos de la clase.'); await render(); if (!c) enrollmentModal(saved.id);
  });
}
function enrollmentModal(id) {
  const c = state.courses.find(c => c.id === id);
  modal(`Inscripciones · ${c.name}`, `<form class="stack"><p class="help">Los cambios se aplican a las próximas jornadas. Las listas ya abiertas conservan sus alumnos.</p>${state.students.length ? `<div class="enrollment-list">${state.students.map(s => `<label class="check-row"><input type="checkbox" name="students" value="${s.id}" ${c.student_ids.includes(s.id) ? 'checked' : ''}><span>${esc(studentName(s))}${!s.active ? ' · Archivado' : ''}</span><small>${esc(s.dni)}</small></label>`).join('')}</div>` : '<p class="inline-message">Primero agregá alumnos desde la sección Alumnos.</p>'}${modalActions('Guardar inscripciones')}</form>`, async form => {
    await send(`/courses/${id}/enrollments`,'PUT',{student_ids:new FormData(form).getAll('students').map(Number)}); $('#modal').close(); toast('Inscripciones guardadas'); await render();
  });
}
function sessionModal() {
  currentDate = localDate();
  modal('Abrir una jornada', `<form class="stack"><label>Materia<select name="course_id" required>${state.courses.filter(c => c.active).map(c => option(c.id,c.name,state.courseId)).join('')}</select></label><div class="form-row"><label>Fecha<input type="date" name="date" required max="${currentDate}" value="${currentDate}"></label><label>Hora de inicio<input type="time" name="start_time" value="08:00" required></label></div><label>Tolerancia para la tardanza (minutos)<input type="number" name="grace_minutes" min="0" max="180" value="15" required></label><p class="help">Se incluirán los alumnos activos inscriptos al crear la jornada. Se admite una jornada por materia y fecha.</p>${modalActions('Abrir jornada')}</form>`, async form => {
    const data = Object.fromEntries(new FormData(form)); data.course_id = Number(data.course_id); data.grace_minutes = Number(data.grace_minutes);
    const saved = await send('/sessions','POST',data); state.courseId = saved.course_id; state.sessionId = saved.id; state.filter = 'all'; state.search = ''; $('#modal').close(); toast('Jornada abierta. Ya podés registrar asistencias.'); await render();
  });
}
async function correctionModal(id) {
  const row = state.detail.rows.find(r => r.id === id);
  const history = await api(`/attendance/${id}/history`);
  modal(`${row.status ? 'Corregir' : 'Registrar'} · ${studentName(row)}`, `<form class="stack"><label>Estado<select name="status">${['presente','tarde','ausente'].map(s => option(s,labels[s],row.status || 'presente')).join('')}</select></label><label>Hora de llegada<input type="time" name="arrival_time" value="${esc(row.arrival_time)}"></label><label>${state.detail.session.closed ? 'Motivo de la corrección (obligatorio)' : 'Observación'}<textarea name="note" maxlength="500" ${state.detail.session.closed ? 'required' : ''}>${esc(state.detail.session.closed ? '' : row.note)}</textarea></label>${modalActions('Guardar registro')}</form>${history.length ? `<div class="history"><h3>Historial de cambios</h3>${history.map(h => `<div class="history-item"><strong>${labels[h.previous_status] || 'Pendiente'} → ${labels[h.new_status]}</strong><br>${esc(new Date(h.changed_at).toLocaleString('es-AR',{timeZone:'America/Argentina/Buenos_Aires'}))} · ${esc(h.user_name)}${h.note ? `<br>${esc(h.note)}` : ''}</div>`).join('')}</div>` : ''}`,async form => {
    const data = Object.fromEntries(new FormData(form)); if (!data.arrival_time) delete data.arrival_time;
    await send(`/attendance/${id}`,'PATCH',data); $('#modal').close(); toast('Registro guardado'); await render();
  });
}
function closeSessionModal() {
  const detail = state.detail;
  modal('Cerrar la jornada', `<form class="stack"><p class="help">Se marcarán como <strong>ausentes</strong> los ${detail.summary.pendiente} alumnos pendientes de ${esc(detail.session.course_name)} del ${dateLabel(detail.session.date)}.</p><p class="inline-message">Los registros ya cargados se conservan. Podrás hacer correcciones indicando el motivo.</p>${modalActions('Cerrar y guardar')}</form>`,async () => { const result = await send(`/sessions/${detail.session.id}/close`,'POST'); $('#modal').close(); toast(`Jornada cerrada · ${result.absences_added} ausencias registradas`); await render(); });
}

function renderReports() {
  const f = state.reportFilters;
  $('#page').innerHTML = heading('MIRAR EL RECORRIDO','Informes por alumno','El detalle que necesitás para acompañar el aprendizaje.') + `<form id="report-form" class="panel report-filters"><label>Alumno<select name="student_id" required>${option('','Seleccionar alumno',f.student_id)}${state.students.map(s => option(s.id,`${studentName(s)} · ${s.dni}`,f.student_id)).join('')}</select></label><label>Materia<select name="course_id">${option('','Todas las materias',f.course_id)}${state.courses.map(c => option(c.id,c.name,f.course_id)).join('')}</select></label><label>Desde<input type="date" name="from_date" value="${esc(f.from_date)}"></label><label>Hasta<input type="date" name="to_date" value="${esc(f.to_date)}"></label><button type="submit" class="button primary">Ver informe${icon('arrow')}</button></form><div id="report-result">${empty('Cada trayectoria tiene su historia','Seleccioná un alumno y, si querés, un período o materia para consultar su asistencia.','','','chart')}</div>`;
  $('#report-form').onsubmit = event => { event.preventDefault(); const form = event.currentTarget; submitting(form, async () => { state.reportFilters = Object.fromEntries(new FormData(form)); await loadReport(); }); };
  if (f.student_id) loadReport().catch(e => toast(e.message,true));
}
function reportQuery() { const params = new URLSearchParams(); for (const key of ['course_id','from_date','to_date']) if (state.reportFilters[key]) params.set(key,state.reportFilters[key]); return params.toString(); }
async function loadReport() {
  state.report = null;
  $('#report-result').innerHTML = '<p class="inline-message">Consultando el informe…</p>';
  const filtersKey = JSON.stringify(state.reportFilters);
  let data;
  try { data = await api(`/reports/students/${state.reportFilters.student_id}?${reportQuery()}`); }
  catch (e) { if (state.page === 'reports' && filtersKey === JSON.stringify(state.reportFilters)) $('#report-result').innerHTML = empty('No se pudo generar el informe', e.message, '', '', 'chart'); throw e; }
  if (state.page !== 'reports' || filtersKey !== JSON.stringify(state.reportFilters)) return;
  state.report = data;
  const {student,summary,rows} = data;
  $('#report-result').innerHTML = `<div class="report-info"><div class="report-person"><span class="avatar">${initials(student)}</span><div><h2>${esc(studentName(student))}</h2><p>DNI ${esc(student.dni)} · ${summary.total} jornadas en el período</p></div></div><div class="report-percentage"><span>PORCENTAJE DE ASISTENCIA</span><strong>${summary.percentage === null ? '—' : `${summary.percentage.toLocaleString('es-AR')} %`}</strong></div></div><div class="stats">${[['presente','Presentes','check','green'],['tarde','Tardanzas','clock','amber'],['ausente','Ausentes','close','red'],['pendiente','Pendientes','calendar','']].map(([key,label,symbol,color]) => `<div class="stat ${color}"><div class="stat-top">${label}<span class="stat-icon">${icon(symbol)}</span></div><strong class="stat-number">${summary[key]}</strong></div>`).join('')}</div><div class="panel"><div class="panel-heading"><div><h2>Detalle de asistencia</h2><p>${state.reportFilters.from_date ? dateLabel(state.reportFilters.from_date) : 'Desde el primer registro'} · ${state.reportFilters.to_date ? dateLabel(state.reportFilters.to_date) : 'Hasta el último registro'}</p></div><div class="report-actions"><button class="button small" data-action="download-report">${icon('download')}CSV</button><button class="button small" data-action="print-report">${icon('print')}Imprimir / PDF</button></div></div>${rows.length ? `<div class="table-wrap"><table><thead><tr><th>Fecha</th><th>Materia</th><th>Estado</th><th>Llegada</th><th>Observación</th></tr></thead><tbody>${rows.map(r => `<tr><td>${dateLabel(r.date)}</td><td>${esc(r.course_name)}</td><td>${badge(r.status)}</td><td class="mono">${esc(r.arrival_time || '—')}</td><td class="report-note-cell">${esc(r.note || '—')}</td></tr>`).join('')}</tbody></table></div>` : empty('Sin registros en este período','Probá con otras fechas o una materia diferente.','','','calendar')}</div><p class="report-note">Asistencia = (presentes + tardanzas) ÷ registros con estado × 100. Las ${summary.pendiente} jornadas pendientes no se incluyen en el porcentaje. Las tardanzas cuentan como asistencia y se muestran por separado.</p>`;
}
async function downloadReport() {
  const response = await fetch(`/api/reports/students/${state.reportFilters.student_id}/csv?${reportQuery()}`,{credentials:'same-origin'});
  if (!response.ok) { const error = await response.json(); throw new Error(error.detail || 'No se pudo descargar el informe.'); }
  const url = URL.createObjectURL(await response.blob()); const a = document.createElement('a'); a.href = url; a.download = `asistencia-${state.report.student.dni}.csv`; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url),1000);
}
document.addEventListener('click', async event => {
  const button = event.target.closest('[data-action]'); if (!button) return;
  const id = Number(button.dataset.id);
  try {
    switch (button.dataset.action) {
      case 'reload': await render(); break;
      case 'cancel': $('#modal').close(); break;
      case 'new-student': studentModal(); break;
      case 'edit-student': studentModal(id); break;
      case 'new-course': courseModal(); break;
      case 'edit-course': courseModal(id); break;
      case 'enroll': enrollmentModal(id); break;
      case 'new-session': sessionModal(); break;
      case 'correct': await correctionModal(id); break;
      case 'close-session': closeSessionModal(); break;
      case 'course-attendance': state.courseId = id; state.sessionId = null; location.hash = 'attendance'; break;
      case 'student-report': state.reportFilters = {student_id:String(id),course_id:'',from_date:'',to_date:''}; location.hash = 'reports'; break;
      case 'download-report': await downloadReport(); break;
      case 'print-report': window.print(); break;
    }
  } catch(e) { toast(e.message,true); }
});
init();
