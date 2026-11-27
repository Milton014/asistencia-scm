'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const labels = {presente:'Presente', tarde:'Tarde', ausente:'Ausente', pendiente:'Pendiente', automatico:'Automático'};
const state = {page:'attendance', user:null, students:[], courses:[], teachers:[], schedules:[], users:[], reportMode:'overview', overviewFilters:{course_id:'',from_date:'',to_date:''}, sessions:[], courseId:null, sessionId:null, detail:null, filter:'all', search:'', studentSearch:'', report:null, reportFilters:{student_id:'', course_id:'', from_date:'', to_date:''}, renderId:0};
const isAdmin = () => state.user?.role === 'admin';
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
  const requestingUser = state.user?.id;
  let response;
  try { response = await fetch(`/api${path}`, {credentials:'same-origin', ...options, headers:{'Content-Type':'application/json', ...options.headers}}); }
  catch { throw new Error('No se pudo conectar con el servidor. Revisá que el sistema esté en ejecución.'); }
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && state.user?.id === requestingUser && state.user) clearSession();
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
  if (!isAdmin() && ['new-student','new-course'].includes(action)) action = '';
  return `<div class="empty"><div class="empty-icon">${icon(symbol)}</div><h3>${esc(title)}</h3><p>${esc(message)}</p>${action ? `<button class="button primary" data-action="${action}">${icon('plus')}${esc(actionLabel)}</button>` : ''}</div>`;
}
function heading(eyebrow, title, subtitle, action = '', button = '') {
  return `<div class="page-heading"><div><span class="eyebrow">${eyebrow}</span><h1>${title}</h1><p>${subtitle}</p></div>${action ? `<button class="button primary" data-action="${action}">${icon('plus')}${button}</button>` : ''}</div>`;
}
function stats(summary) {
  return `<div class="stats">${[
    ['total','Alumnos en la jornada','users','', 'Lista del curso'],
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
  $('#auth-description').textContent = setupRequired ? 'Creá la cuenta administradora para organizar alumnos, docentes y cursos.' : 'Ingresá a tu espacio para seguir de cerca cada clase.';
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
  $('#profile-role').textContent = isAdmin() ? 'Administrador' : 'Docente';
  $$('[data-admin-only]').forEach(el => { el.hidden = !isAdmin(); });
  $('#profile-avatar').textContent = state.user.name.slice(0,1).toUpperCase();
  $('#today').textContent = dateLabel(currentDate || localDate(), true);
  await route();
}
function clearSession() {
  state.renderId++;
  Object.assign(state, {user:null, students:[], courses:[], teachers:[], schedules:[], users:[], sessions:[], courseId:null, sessionId:null, detail:null, report:null, overview:null, reportMode:'overview', filter:'all', search:'', studentSearch:'', reportFilters:{student_id:'',course_id:'',from_date:'',to_date:''}, overviewFilters:{course_id:'',from_date:'',to_date:''}});
  $('#page').replaceChildren();
  $('#app').hidden = true; $('#auth').hidden = false; $('#modal').close();
}
async function logout() {
  try { await send('/auth/logout', 'POST'); clearSession(); configureAuth(); }
  catch(e) { toast(e.message, true); }
}
$('#logout').onclick = logout;
$('#mobile-logout').onclick = logout;
window.addEventListener('hashchange', () => { if (state.user) route(); });
async function route() {
  const page = location.hash.slice(1) || 'attendance';
  state.page = ['attendance','students','courses','reports','teachers','schedules','users'].includes(page) ? page : 'attendance';
  if (state.page === 'users' && !isAdmin()) state.page = 'attendance';
  $('#breadcrumb').textContent = {attendance:'Asistencia',students:'Alumnos',courses:'Cursos',reports:'Informes',teachers:'Docentes',schedules:'Horarios',users:'Usuarios'}[state.page];
  $$('nav a').forEach(a => { a.classList.toggle('active',a.dataset.page === state.page); if (a.dataset.page === state.page) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current'); });
  if ($('#modal').open) $('#modal').close();
  await render();
  window.scrollTo({top:0});
}
async function render() {
  const renderId = ++state.renderId;
  try {
    const [students,courses,teachers,schedules,users] = await Promise.all([api('/students'),api('/courses'),api('/teachers'),api('/schedules'),isAdmin() ? api('/users') : Promise.resolve([])]);
    if (renderId !== state.renderId || !state.user) return;
    state.students = students; state.courses = courses; state.teachers = teachers; state.schedules = schedules; state.users = users;
    if (state.page === 'attendance') await renderAttendance(renderId);
    else if (state.page === 'students') renderStudents();
    else if (state.page === 'courses') renderCourses();
    else if (state.page === 'teachers') renderTeachers();
    else if (state.page === 'schedules') renderSchedules();
    else if (state.page === 'users') renderUsers();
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
  if (!state.courses.length && !isAdmin()) { $('#page').innerHTML = heading('ESPACIO DOCENTE','Tus clases','Consultá tus cursos y registrá la asistencia.') + `<section class="panel">${empty('Todavía no tenés cursos asignados','Un administrador debe asignarte un curso para comenzar.','','','book')}</section>`; return; }
  const s = detail?.session;
  const available = state.courses.some(c => c.active);
  $('#page').innerHTML = heading('EL AULA, EN ORDEN', 'Control de asistencia', 'Cada alumno, cada clase. Todo al día.', available ? 'new-session' : '', 'Nueva jornada') + stats(detail?.summary) +
    (state.courses.length ? `<div class="context-bar"><label>Curso<select id="course-select" aria-label="Curso de la jornada">${state.courses.map(c => option(c.id,c.name + (!c.active ? ' · Archivada' : ''),state.courseId)).join('')}</select></label><label>Jornada<select id="session-select" aria-label="Jornada">${sessions.length ? sessions.map(s => option(s.id,`${dateLabel(s.date)} · ${s.start_time} h${s.closed ? ' · Cerrada' : ''}`,state.sessionId)).join('') : '<option>Sin jornadas todavía</option>'}</select></label><span class="status-pill"><i></i>${s ? s.closed ? 'Jornada cerrada' : 'Jornada abierta' : 'Lista para comenzar'}</span></div>` : '') +
    (!s ? `<div class="panel">${!state.students.length ? empty('Tu primera clase empieza acá','Agregá tus alumnos, creá un curso e inscribilos. Después podrás abrir una jornada y tomar asistencia.','new-student','Agregar primer alumno','users') : !state.courses.length ? empty('Dale un lugar a tu próxima clase','Creá un curso e inscribí a tus alumnos para comenzar.','new-course','Crear curso') : empty('Todo listo para una nueva jornada','Revisá las inscripciones del curso y abrí una jornada para tomar asistencia.',available ? 'new-session' : '', 'Abrir jornada','calendar')}</div>` :
    `<div class="attendance-layout"><div><section class="panel register-panel"><div class="panel-heading"><div class="register-symbol">${icon('id')}</div><h2>Registrar por DNI</h2><p>Un número. Un registro. Listo.</p></div><div class="panel-body">${s.closed ? `<div class="inline-message">Esta jornada está cerrada. Podés corregir los registros desde la lista, indicando un motivo.</div>` : `<form id="mark-form" class="stack"><label>DNI del alumno<input class="dni-input" name="dni" inputmode="numeric" placeholder="Ej. 40123456" required maxlength="12" autocomplete="off" aria-label="DNI del alumno"></label><div><label>Estado de asistencia</label><div class="segmented" role="group" aria-label="Estado de asistencia">${['automatico','presente','tarde','ausente'].map((k,i) => `<button type="button" data-status="${k}" class="${i === 0 ? 'selected' : ''}" aria-pressed="${i === 0}">${labels[k]}</button>`).join('')}</div><input type="hidden" name="status" value="automatico"></div><details class="optional-fields"><summary>Hora de llegada y observación</summary><div class="stack"><label>Hora de llegada (opcional)<input type="time" name="arrival_time"></label><label>Observación<textarea name="note" maxlength="500" placeholder="Agregá una observación…"></textarea></label></div></details><p class="form-error" role="alert" hidden></p><button class="button primary wide" type="submit">Registrar asistencia</button></form><p class="register-hint">${icon('lock')}El DNI debe pertenecer a un alumno de esta jornada.</p>`}</div></section><div class="session-info"><strong>${icon('clock')} El horario de esta clase</strong>Inicio: ${s.start_time} h · Tolerancia: ${s.grace_minutes} min.<br>El modo automático calcula la tardanza con la hora de llegada.${!s.closed ? `<button class="button" data-action="close-session">${icon('check')}Cerrar jornada</button>` : ''}</div></div><section class="panel roster-panel"><div class="panel-heading"><div><h2>Alumnos de la jornada <span class="muted">· ${detail.summary.total}</span></h2><p>Los registros guardados de esta clase.</p></div>${icon('users')}</div><div class="table-tools"><div class="search-field">${icon('search')}<input id="roster-search" placeholder="Buscar por nombre o DNI" aria-label="Buscar alumno en la jornada" value="${esc(state.search)}"></div><div class="filter-tabs" role="group" aria-label="Filtrar por estado">${[['all','Todos'],['presente','Presentes'],['tarde','Tarde'],['ausente','Ausentes'],['pendiente','Pendientes']].map(([key,label]) => `<button data-filter="${key}" class="${state.filter === key ? 'active' : ''}">${label}</button>`).join('')}</div></div><div id="roster-table"></div></section></div>`);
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
  $('#page').innerHTML = heading('PERSONAS, ANTES QUE NÚMEROS','Tus alumnos','Una lista organizada para acompañar cada trayectoria.',isAdmin() ? 'new-student' : '', 'Nuevo alumno') + `<div class="list-toolbar"><div class="search-field">${icon('search')}<input id="students-search" value="${esc(state.studentSearch)}" placeholder="Buscar por nombre, apellido o DNI" aria-label="Buscar alumno"></div><p>${state.students.filter(s => s.active).length} alumnos activos · ${state.students.length} en total</p></div><section class="panel" id="students-table"></section>`;
  renderStudentTable();
  $('#students-search').oninput = event => { state.studentSearch = event.target.value; renderStudentTable(); };
}
function renderStudentTable() {
  const q = state.studentSearch.toLocaleLowerCase('es');
  const students = state.students.filter(s => `${s.first_name} ${s.last_name} ${s.dni}`.toLocaleLowerCase('es').includes(q));
  $('#students-table').innerHTML = students.length ? `<div class="table-wrap"><table><thead><tr><th>Alumno</th><th>DNI</th><th>Estado</th><th>Opciones</th></tr></thead><tbody>${students.map(s => `<tr><td><div class="student-cell"><span class="avatar">${initials(s)}</span><strong>${esc(studentName(s))}</strong></div></td><td class="mono">${esc(s.dni)}</td><td><span class="badge ${s.active ? 'presente' : ''}">${s.active ? 'Activo' : 'Archivado'}</span></td><td><div class="row">${isAdmin() ? `<button class="table-action" data-action="edit-student" data-id="${s.id}">Editar</button>` : ''}<button class="table-action" data-action="student-report" data-id="${s.id}">Ver informe</button></div></td></tr>`).join('')}</tbody></table></div>` : empty(state.students.length ? 'Sin coincidencias' : 'Conocé a tu próxima clase',state.students.length ? 'Probá con otro nombre o DNI.' : 'Agregá los alumnos que formarán parte de tus cursos.',state.students.length || !isAdmin() ? '' : 'new-student','Agregar alumno','users');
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
  modal(s ? 'Editar alumno' : 'Nuevo alumno', `<form class="stack"><div class="form-row"><label>Nombre<input name="first_name" value="${esc(s?.first_name)}" required maxlength="80" autocomplete="given-name"></label><label>Apellido<input name="last_name" value="${esc(s?.last_name)}" required maxlength="80" autocomplete="family-name"></label></div><label>DNI<input name="dni" value="${esc(s?.dni)}" required inputmode="numeric" minlength="7" maxlength="12" placeholder="7 u 8 dígitos"></label>${s ? `<label>Estado<select name="active">${option('true','Activo',Boolean(s.active))}${option('false','Archivado',Boolean(s.active))}</select></label><p class="help">Archivar conserva el historial y excluye al alumno de las nuevas jornadas.</p>` : `<p class="help">Después de guardar, inscribí al alumno en un curso desde la sección Cursos.</p>`}${modalActions(s ? 'Guardar cambios' : 'Agregar alumno')}</form>`, async form => {
    const data = Object.fromEntries(new FormData(form)); data.active = data.active !== 'false';
    await send(s ? `/students/${id}` : '/students',s ? 'PUT' : 'POST',data); $('#modal').close(); toast(s ? 'Alumno actualizado' : 'Alumno agregado. Ya podés inscribirlo en un curso.'); await render();
  });
}
function enrollmentModal(id) {
  const c = state.courses.find(c => c.id === id);
  modal(`Inscripciones · ${c.name}`, `<form class="stack"><p class="help">Los cambios se aplican a las próximas jornadas. Las listas ya abiertas conservan sus alumnos.</p>${state.students.length ? `<div class="enrollment-list">${state.students.map(s => `<label class="check-row"><input type="checkbox" name="students" value="${s.id}" ${c.student_ids.includes(s.id) ? 'checked' : ''}><span>${esc(studentName(s))}${!s.active ? ' · Archivado' : ''}</span><small>${esc(s.dni)}</small></label>`).join('')}</div>` : '<p class="inline-message">Primero agregá alumnos desde la sección Alumnos.</p>'}${modalActions('Guardar inscripciones')}</form>`, async form => {
    await send(`/courses/${id}/enrollments`,'PUT',{student_ids:new FormData(form).getAll('students').map(Number)}); $('#modal').close(); toast('Inscripciones guardadas'); await render();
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

function renderIndividualReports() {
  const f = state.reportFilters;
  $('#page').innerHTML = heading('MIRAR EL RECORRIDO','Informes por alumno','El detalle que necesitás para acompañar el aprendizaje.') + `<form id="report-form" class="panel report-filters"><label>Alumno<select name="student_id" required>${option('','Seleccionar alumno',f.student_id)}${state.students.map(s => option(s.id,`${studentName(s)} · ${s.dni}`,f.student_id)).join('')}</select></label><label>Curso<select name="course_id">${option('','Todos los cursos',f.course_id)}${state.courses.map(c => option(c.id,c.name,f.course_id)).join('')}</select></label><label>Desde<input type="date" name="from_date" value="${esc(f.from_date)}"></label><label>Hasta<input type="date" name="to_date" value="${esc(f.to_date)}"></label><button type="submit" class="button primary">Ver informe</button></form><div id="report-result">${empty('Cada trayectoria tiene su historia','Seleccioná un alumno y, si querés, un período o curso para consultar su asistencia.','','','chart')}</div>`;
  $('#report-form').onsubmit = event => { event.preventDefault(); const form = event.currentTarget; submitting(form, async () => { state.reportFilters = Object.fromEntries(new FormData(form)); await loadReport(); }); };
  if (f.student_id) loadReport().catch(e => toast(e.message,true));
}
function reportQuery() { const params = new URLSearchParams(); for (const key of ['course_id','from_date','to_date']) if (state.reportFilters[key]) params.set(key,state.reportFilters[key]); return params.toString(); }
async function loadReport() {
  const userId = state.user?.id;
  state.report = null;
  $('#report-result').innerHTML = '<p class="inline-message">Consultando el informe…</p>';
  const filtersKey = JSON.stringify(state.reportFilters);
  let data;
  try { data = await api(`/reports/students/${state.reportFilters.student_id}?${reportQuery()}`); }
  catch (e) { if ($('#report-result') && userId === state.user?.id && filtersKey === JSON.stringify(state.reportFilters)) $('#report-result').innerHTML = empty('No se pudo generar el informe', e.message, '', '', 'chart'); throw e; }
  if (userId !== state.user?.id || state.page !== 'reports' || state.reportMode !== 'individual' || filtersKey !== JSON.stringify(state.reportFilters)) return;
  state.report = data;
  const {student,summary,rows} = data;
  $('#report-result').innerHTML = `<div class="report-info"><div class="report-person"><span class="avatar">${initials(student)}</span><div><h2>${esc(studentName(student))}</h2><p>DNI ${esc(student.dni)} · ${summary.total} jornadas en el período</p></div></div><div class="report-percentage"><span>PORCENTAJE DE ASISTENCIA</span><strong>${summary.percentage === null ? '—' : `${summary.percentage.toLocaleString('es-AR')} %`}</strong></div></div><div class="stats">${[['presente','Presentes','check','green'],['tarde','Tardanzas','clock','amber'],['ausente','Ausentes','close','red'],['pendiente','Pendientes','calendar','']].map(([key,label,symbol,color]) => `<div class="stat ${color}"><div class="stat-top">${label}<span class="stat-icon">${icon(symbol)}</span></div><strong class="stat-number">${summary[key]}</strong></div>`).join('')}</div><div class="panel"><div class="panel-heading"><div><h2>Detalle de asistencia</h2><p>${state.reportFilters.from_date ? dateLabel(state.reportFilters.from_date) : 'Desde el primer registro'} · ${state.reportFilters.to_date ? dateLabel(state.reportFilters.to_date) : 'Hasta el último registro'}</p></div><div class="report-actions"><button class="button small" data-action="download-report">${icon('download')}CSV</button><button class="button small" data-action="print-report">${icon('print')}Imprimir / PDF</button></div></div>${rows.length ? `<div class="table-wrap"><table><thead><tr><th>Fecha</th><th>Curso</th><th>Estado</th><th>Llegada</th><th>Observación</th></tr></thead><tbody>${rows.map(r => `<tr><td>${dateLabel(r.date)}</td><td>${esc(r.course_name)}</td><td>${badge(r.status)}</td><td class="mono">${esc(r.arrival_time || '—')}</td><td class="report-note-cell">${esc(r.note || '—')}</td></tr>`).join('')}</tbody></table></div>` : empty('Sin registros en este período','Probá con otras fechas o un curso diferente.','','','calendar')}</div><p class="report-note">Asistencia = (presentes + tardanzas) ÷ registros con estado × 100. Los registros pendientes (${summary.pendiente}) no se incluyen en el porcentaje. Las tardanzas cuentan como asistencia y se muestran por separado.</p>`;
  $('#report-result').insertAdjacentHTML('beforeend', renderPolicyCards(data.courses));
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
      case 'student-report': state.reportMode = 'individual'; state.reportFilters = {student_id:String(id),course_id:'',from_date:'',to_date:''}; if (state.page === 'reports') renderReports(); else location.hash = 'reports'; break;
      case 'download-report': await downloadReport(); break;
      case 'print-report': window.print(); break;
    }
  } catch(e) { toast(e.message,true); }
});
