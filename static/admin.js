'use strict';

// Gestión académica y vistas de informes. Usa los servicios comunes de app.js.
const weekdays = ['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
const policyLabels = {sin_datos:'Sin jornadas cerradas',regular:'Dentro del límite',alerta:'Cerca del límite',limite:'En el límite',superado:'Límite superado'};
const roleLabels = {admin:'Administrador',docente:'Docente'};

function policyBadge(policy) {
  return `<span class="badge policy-${policy.status}">${policyLabels[policy.status]}</span>`;
}
function percent(value) {
  return value === null || value === undefined ? '—' : `${Number(value).toLocaleString('es-AR')} %`;
}
function activeSelect(active = true) {
  return `<label>Estado<select name="active">${option('true','Activo',Boolean(active))}${option('false','Archivado',Boolean(active))}</select></label>`;
}
function teacherOptions(selected) {
  return option('','Sin asignar',selected ?? '') + state.teachers.map(t => option(t.id,`${studentName(t)}${t.active ? '' : ' · Archivado'}`,selected)).join('');
}

function renderTeachers() {
  $('#page').innerHTML = heading('EQUIPO DOCENTE','Docentes','Datos del equipo y asignación de cursos.',isAdmin() ? 'new-teacher' : '','Nuevo docente') + `<section class="panel">${state.teachers.length ? `<div class="table-wrap"><table><thead><tr><th>Docente</th><th>DNI</th><th>Correo</th><th>Estado</th>${isAdmin() ? '<th>Acción</th>' : ''}</tr></thead><tbody>${state.teachers.map(t => `<tr><td><div class="student-cell"><span class="avatar">${initials(t)}</span><strong>${esc(studentName(t))}</strong></div></td><td>${esc(t.dni)}</td><td>${esc(t.email || '—')}</td><td><span class="badge ${t.active ? 'presente' : ''}">${t.active ? 'Activo' : 'Archivado'}</span></td>${isAdmin() ? `<td><button class="table-action" data-action="edit-teacher" data-id="${t.id}">Editar</button></td>` : ''}</tr>`).join('')}</tbody></table></div>` : empty('Agregá el equipo docente','Después podrás asignar sus cursos y crear sus cuentas de acceso.',isAdmin() ? 'new-teacher' : '','Agregar docente','users')}</section>`;
}
function teacherModal(id) {
  const t = state.teachers.find(item => item.id === id);
  modal(t ? 'Editar docente' : 'Nuevo docente', `<form class="stack"><div class="form-row"><label>Nombre<input name="first_name" value="${esc(t?.first_name)}" required maxlength="80"></label><label>Apellido<input name="last_name" value="${esc(t?.last_name)}" required maxlength="80"></label></div><label>DNI<input name="dni" value="${esc(t?.dni)}" required inputmode="numeric" minlength="7" maxlength="12"></label><label>Correo (opcional)<input name="email" type="email" value="${esc(t?.email)}" maxlength="160"></label>${t ? activeSelect(t.active) : ''}<p class="help">La ficha del docente y su cuenta de acceso se administran por separado. Archivar un docente suspende el acceso de su cuenta docente.</p>${modalActions(t ? 'Guardar cambios' : 'Agregar docente')}</form>`,async form => {
    const data = Object.fromEntries(new FormData(form)); data.active = data.active !== 'false';
    await send(t ? `/teachers/${id}` : '/teachers',t ? 'PUT' : 'POST',data);
    $('#modal').close(); await render(); toast('Docente guardado');
  });
}

function renderCourses() {
  $('#page').innerHTML = heading('ORGANIZACIÓN ACADÉMICA','Cursos','Docentes, inscripciones y políticas de asistencia.',isAdmin() ? 'new-course' : '','Nuevo curso') + (state.courses.length ? `<div class="course-grid">${state.courses.map(c => `<article class="panel course-card"><div class="row between"><span class="course-symbol">${icon('book')}</span><span class="badge ${c.active ? 'presente' : ''}">${c.active ? 'Activo' : 'Archivado'}</span></div><h3>${esc(c.name)}</h3><p>${esc(c.description || 'Sin descripción adicional.')}</p><div class="course-meta">${icon('users')}${esc(c.teacher_name || 'Docente sin asignar')}</div><div class="course-meta">${c.student_ids.filter(id => state.students.some(s => s.id === id && s.active)).length} alumnos activos · Límite de faltas: ${c.absence_limit_percent} %</div><div class="course-actions">${isAdmin() ? `<button class="button soft" data-action="enroll" data-id="${c.id}">Inscripciones</button><button class="button" data-action="edit-course" data-id="${c.id}">Editar</button>` : ''}<button class="button primary" data-action="course-attendance" data-id="${c.id}">Asistencia</button></div></article>`).join('')}</div>` : `<section class="panel">${empty('Todavía no hay cursos',isAdmin() ? 'Creá un curso, asigná un docente e inscribí a sus alumnos.' : 'Un administrador debe asignarte un curso.',isAdmin() ? 'new-course' : '','Crear curso')}</section>`);
}
function courseModal(id) {
  const c = state.courses.find(item => item.id === id);
  modal(c ? 'Editar curso' : 'Nuevo curso', `<form class="stack"><label>Nombre del curso<input name="name" required minlength="2" maxlength="100" value="${esc(c?.name)}" placeholder="Ej. Programación III · 2026"></label><label>Descripción o comisión<textarea name="description" maxlength="240">${esc(c?.description)}</textarea></label><label>Docente a cargo<select name="teacher_id">${teacherOptions(c?.teacher_id)}</select></label><label>Límite de faltas (%)<input type="number" name="absence_limit_percent" min="0" max="100" step="1" required value="${c?.absence_limit_percent ?? 25}"></label><p class="help">Se calcula sobre las jornadas cerradas de cada alumno en este curso. Al superar el porcentaje se muestra una alerta; no se eliminan inscripciones.</p>${c ? activeSelect(c.active) : ''}${modalActions(c ? 'Guardar cambios' : 'Crear curso')}</form>`,async form => {
    const data = Object.fromEntries(new FormData(form));
    data.active = data.active !== 'false'; data.teacher_id = data.teacher_id ? Number(data.teacher_id) : null;
    data.absence_limit_percent = Number(data.absence_limit_percent);
    const saved = await send(c ? `/courses/${id}` : '/courses',c ? 'PUT' : 'POST',data);
    $('#modal').close(); await render(); toast('Curso guardado'); if (!c) enrollmentModal(saved.id);
  });
}

function renderSchedules() {
  $('#page').innerHTML = heading('SEMANA ORGANIZADA','Horarios','Horarios de clase y tolerancia para la tardanza.',isAdmin() ? 'new-schedule' : '','Nuevo horario') + `<section class="panel">${state.schedules.length ? `<div class="table-wrap"><table><thead><tr><th>Día</th><th>Horario</th><th>Curso</th><th>Docente</th><th>Tolerancia</th><th>Estado</th>${isAdmin() ? '<th>Acción</th>' : ''}</tr></thead><tbody>${state.schedules.map(s => `<tr><td>${weekdays[s.weekday]}</td><td class="mono">${s.start_time}–${s.end_time}</td><td>${esc(s.course_name)}</td><td>${esc(s.teacher_name || 'Sin asignar')}</td><td>${s.grace_minutes} min</td><td><span class="badge ${s.active ? 'presente' : ''}">${s.active ? 'Activo' : 'Archivado'}</span></td>${isAdmin() ? `<td><button class="table-action" data-action="edit-schedule" data-id="${s.id}">Editar</button></td>` : ''}</tr>`).join('')}</tbody></table></div>` : empty('Configurá la semana de clases','Los horarios completan la hora y la tolerancia al abrir una jornada.',isAdmin() ? 'new-schedule' : '','Agregar horario','calendar')}</section><p class="report-note">Un horario por curso y día. No se permiten clases activas superpuestas para el mismo docente. Los horarios no crean asistencias automáticamente.</p>`;
}
function scheduleModal(id) {
  const s = state.schedules.find(item => item.id === id);
  if (!state.courses.length) { toast('Primero creá un curso.',true); return; }
  modal(s ? 'Editar horario' : 'Nuevo horario', `<form class="stack"><label>Curso<select name="course_id" required>${state.courses.map(c => option(c.id,c.name,s?.course_id)).join('')}</select></label><label>Día de la semana<select name="weekday">${weekdays.map((day,i) => option(i,day,s?.weekday ?? 0)).join('')}</select></label><div class="form-row"><label>Hora de inicio<input type="time" name="start_time" value="${s?.start_time || '08:00'}" required></label><label>Hora de fin<input type="time" name="end_time" value="${s?.end_time || '10:00'}" required></label></div><label>Tolerancia (minutos)<input type="number" name="grace_minutes" value="${s?.grace_minutes ?? 15}" min="0" max="180" required></label>${s ? activeSelect(s.active) : ''}${modalActions('Guardar horario')}</form>`,async form => {
    const data = Object.fromEntries(new FormData(form));
    for (const key of ['course_id','weekday','grace_minutes']) data[key] = Number(data[key]);
    data.active = data.active !== 'false';
    await send(s ? `/schedules/${id}` : '/schedules',s ? 'PUT' : 'POST',data);
    $('#modal').close(); await render(); toast('Horario guardado');
  });
}
function sessionModal() {
  currentDate = localDate();
  modal('Abrir una jornada', `<form class="stack"><label>Curso<select name="course_id" required>${state.courses.filter(c => c.active).map(c => option(c.id,c.name,state.courseId)).join('')}</select></label><div class="form-row"><label>Fecha<input type="date" name="date" required max="${currentDate}" value="${currentDate}"></label><label>Hora de inicio<input type="time" name="start_time" value="08:00" required></label></div><label>Tolerancia para la tardanza (minutos)<input type="number" name="grace_minutes" min="0" max="180" value="15" required></label><p id="schedule-hint" class="inline-message"></p><p class="help">Se incluirán los alumnos activos inscriptos. Se admite una jornada por curso y fecha. Podés ajustar la hora para una clase excepcional.</p>${modalActions('Abrir jornada')}</form>`, async form => {
    const data = Object.fromEntries(new FormData(form)); data.course_id = Number(data.course_id); data.grace_minutes = Number(data.grace_minutes);
    const saved = await send('/sessions','POST',data); state.courseId = saved.course_id; state.sessionId = saved.id; state.filter = 'all'; state.search = '';
    $('#modal').close(); await render(); toast('Jornada abierta');
  });
  const form = $('form', $('#modal'));
  const fillSchedule = () => {
    if (!form.elements.date.value) return;
    const weekday = (new Date(`${form.elements.date.value}T12:00:00`).getDay() + 6) % 7;
    const s = state.schedules.find(item => item.course_id === Number(form.elements.course_id.value) && item.weekday === weekday && item.active);
    form.elements.start_time.value = s?.start_time || '08:00';
    form.elements.grace_minutes.value = s?.grace_minutes ?? 15;
    $('#schedule-hint').textContent = s ? `Horario del ${weekdays[weekday].toLowerCase()}: ${s.start_time} a ${s.end_time}. Se cargó la tolerancia del curso.` : 'No hay un horario configurado para este día. Indicá la hora de esta clase.';
  };
  form.elements.course_id.onchange = fillSchedule; form.elements.date.onchange = fillSchedule; fillSchedule();
}

function renderUsers() {
  $('#page').innerHTML = heading('ACCESOS INDIVIDUALES','Usuarios','Cada persona tiene su cuenta y sus permisos.','new-user','Nuevo usuario') + `<section class="panel"><div class="table-wrap"><table><thead><tr><th>Nombre</th><th>Usuario</th><th>Rol</th><th>Docente asociado</th><th>Estado</th><th>Acción</th></tr></thead><tbody>${state.users.map(u => `<tr><td>${esc(u.name)}</td><td>${esc(u.username)}</td><td>${roleLabels[u.role]}</td><td>${esc(state.teachers.find(t => t.id === u.teacher_id) ? studentName(state.teachers.find(t => t.id === u.teacher_id)) : '—')}</td><td><span class="badge ${u.active ? 'presente' : ''}">${u.active ? 'Activo' : 'Inactivo'}</span></td><td><button class="table-action" data-action="edit-user" data-id="${u.id}">Editar</button></td></tr>`).join('')}</tbody></table></div></section><p class="report-note">El administrador gestiona toda la institución. Los docentes registran asistencia y consultan informes solo de sus cursos. Siempre debe existir al menos un administrador activo.</p>`;
}
function userModal(id) {
  const u = state.users.find(item => item.id === id);
  modal(u ? 'Editar usuario' : 'Nuevo usuario', `<form class="stack"><label>Nombre visible<input name="name" required minlength="2" maxlength="80" value="${esc(u?.name)}"></label><label>Nombre de usuario<input name="username" required minlength="3" maxlength="40" value="${esc(u?.username)}" autocomplete="off"></label><div class="form-row"><label>Rol<select name="role">${option('docente','Docente',u?.role || 'docente')}${option('admin','Administrador',u?.role || 'docente')}</select></label><label>Docente asociado<select name="teacher_id">${teacherOptions(u?.teacher_id)}</select></label></div><label>${u ? 'Nueva contraseña (opcional)' : 'Contraseña inicial'}<input type="password" name="password" minlength="10" maxlength="128" autocomplete="new-password" ${u ? '' : 'required'}></label>${u ? activeSelect(u.active) : ''}<p class="help">Las cuentas docentes requieren una ficha de docente. Una ficha puede vincularse a una sola cuenta. Cambiar permisos, estado o contraseña cierra sus sesiones.</p>${modalActions(u ? 'Guardar cambios' : 'Crear usuario')}</form>`,async form => {
    const data = Object.fromEntries(new FormData(form));
    data.active = data.active !== 'false'; data.teacher_id = data.teacher_id ? Number(data.teacher_id) : null;
    if (!data.password && u) delete data.password;
    await send(u ? `/users/${id}` : '/users',u ? 'PUT' : 'POST',data);
    $('#modal').close(); await render(); toast('Usuario guardado');
  });
}
function passwordModal() {
  modal('Cambiar mi contraseña', `<form class="stack"><label>Contraseña actual<input type="password" name="current_password" required autocomplete="current-password" maxlength="128"></label><label>Nueva contraseña<input type="password" name="new_password" required minlength="10" maxlength="128" autocomplete="new-password"></label><p class="help">Mínimo 10 caracteres. Se cerrarán tus otras sesiones.</p>${modalActions('Cambiar contraseña')}</form>`,async form => {
    await send('/auth/password','POST',Object.fromEntries(new FormData(form)));
    $('#modal').close(); toast('Contraseña actualizada');
  });
}

function reportTabs() {
  return `<div class="report-tabs" role="group" aria-label="Tipo de informe"><button class="button ${state.reportMode === 'overview' ? 'primary' : ''}" data-action="report-overview">Informe general</button><button class="button ${state.reportMode === 'individual' ? 'primary' : ''}" data-action="report-individual">Por alumno</button></div>`;
}
function renderReports() {
  if (state.reportMode === 'individual') {
    renderIndividualReports(); $('.page-heading').insertAdjacentHTML('afterend',reportTabs());
    return;
  }
  const f = state.overviewFilters;
  $('#page').innerHTML = heading('SEGUIMIENTO INSTITUCIONAL','Informes de asistencia','Totales del período y seguimiento del límite de faltas.') + reportTabs() + `<form id="overview-form" class="panel overview-filters"><label>Curso<select name="course_id">${option('','Todos los cursos',f.course_id)}${state.courses.map(c => option(c.id,c.name,f.course_id)).join('')}</select></label><label>Desde<input type="date" name="from_date" value="${esc(f.from_date)}"></label><label>Hasta<input type="date" name="to_date" value="${esc(f.to_date)}"></label><button class="button primary" type="submit">Consultar</button></form><div id="overview-result"></div>`;
  $('#overview-form').onsubmit = event => {
    event.preventDefault(); const form = event.currentTarget;
    submitting(form,async () => { state.overviewFilters = Object.fromEntries(new FormData(form)); await loadOverview(); });
  };
  loadOverview().catch(e => toast(e.message,true));
}
function overviewQuery() {
  return new URLSearchParams(Object.entries(state.overviewFilters).filter(([,value]) => value)).toString();
}
async function loadOverview() {
  const userId = state.user?.id;
  const key = JSON.stringify(state.overviewFilters);
  $('#overview-result').innerHTML = '<p class="inline-message">Consultando registros…</p>';
  let data;
  try { data = await api(`/reports/overview?${overviewQuery()}`); }
  catch(e) { if ($('#overview-result')) $('#overview-result').innerHTML = empty('No se pudo generar el informe',e.message,'','','chart'); throw e; }
  if (userId !== state.user?.id || state.page !== 'reports' || state.reportMode !== 'overview' || key !== JSON.stringify(state.overviewFilters)) return;
  state.overview = data; const s = data.summary;
  $('#overview-result').innerHTML = `<div class="stats">${[
    [s.students,'Alumnos','users',''],[s.registered,'Registros del período','check','green'],[percent(s.percentage),'Asistencia del período','chart','green'],[s.over_limit,'Límites superados','clock','red']
  ].map(([value,label,symbol,color]) => `<div class="stat ${color}"><div class="stat-top">${label}<span class="stat-icon">${icon(symbol)}</span></div><strong class="stat-number">${value}</strong></div>`).join('')}</div><div class="totals-strip"><span><strong>${s.presente}</strong> presentes</span><span><strong>${s.tarde}</strong> tardanzas</span><span><strong>${s.ausente}</strong> ausentes</span><span><strong>${s.pendiente}</strong> pendientes</span><span><strong>${s.sessions}</strong> jornadas</span></div><div class="panel"><div class="panel-heading"><div><h2>Asistencia por alumno y curso</h2><p>Los estados del período y las faltas acumuladas se muestran por separado.</p></div><div class="report-actions"><button class="button small" data-action="download-overview">${icon('download')}CSV</button><button class="button small" data-action="print-report">${icon('print')}Imprimir / PDF</button></div></div>${data.rows.length ? `<div class="table-wrap"><table><thead><tr><th>Alumno y curso</th><th>Presente / Tarde / Ausente</th><th>Asistencia</th><th>Faltas acumuladas</th><th>Situación</th><th>Detalle</th></tr></thead><tbody>${data.rows.map(row => `<tr><td><strong>${esc(studentName(row))}</strong><small class="student-sub">DNI ${esc(row.dni)} · ${esc(row.course_name)}</small></td><td>${row.summary.presente} / ${row.summary.tarde} / ${row.summary.ausente}<small class="student-sub">${row.summary.pendiente} pendientes</small></td><td>${percent(row.summary.percentage)}</td><td>${row.policy.absences} / ${row.policy.closed_classes} clases<small class="student-sub">${percent(row.policy.absence_percent)} · límite ${row.policy.limit_percent} %</small></td><td>${policyBadge(row.policy)}</td><td><button class="table-action" data-action="individual-course-report" data-id="${row.student_id}" data-course="${row.course_id}">Ver informe</button></td></tr>`).join('')}</tbody></table></div>` : empty('Todavía no hay registros','Inscribí alumnos y abrí jornadas para generar informes.','','','chart')}</div><p class="report-note"><strong>Criterio del límite:</strong> faltas ÷ jornadas cerradas del alumno en el curso. Es acumulado y no cambia al filtrar fechas. El límite inicial es 25 % y puede ajustarse en cada curso. Las tardanzas no suman faltas. Estas alertas orientan el seguimiento docente; no modifican inscripciones.</p>`;
}
function renderPolicyCards(courses) {
  return `<section class="policy-section"><h2>Seguimiento del límite de faltas</h2><p class="report-note">Historial completo de jornadas cerradas, independiente del período seleccionado.</p><div class="policy-grid">${courses.length ? courses.map(c => `<article class="panel policy-card"><h3>${esc(c.course_name)}</h3>${policyBadge(c.policy)}<strong>${percent(c.policy.absence_percent)}</strong><p>Faltas: ${c.policy.absences} · Jornadas cerradas: ${c.policy.closed_classes}.<br>Límite del curso: ${c.policy.limit_percent} %.</p></article>`).join('') : '<p class="help">No hay jornadas para evaluar el límite.</p>'}</div></section>`;
}
async function downloadOverview() {
  const response = await fetch(`/api/reports/overview/csv?${overviewQuery()}`,{credentials:'same-origin'});
  if (!response.ok) { const error = await response.json(); throw new Error(error.detail || 'No se pudo descargar el informe.'); }
  const url = URL.createObjectURL(await response.blob()); const link = document.createElement('a');
  link.href = url; link.download = 'asistencia-general.csv'; document.body.appendChild(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url),1000);
}

document.addEventListener('click',async event => {
  const button = event.target.closest('[data-action]'); if (!button) return;
  const id = Number(button.dataset.id);
  try {
    switch (button.dataset.action) {
      case 'new-teacher': teacherModal(); break;
      case 'edit-teacher': teacherModal(id); break;
      case 'new-schedule': scheduleModal(); break;
      case 'edit-schedule': scheduleModal(id); break;
      case 'new-user': userModal(); break;
      case 'edit-user': userModal(id); break;
      case 'password': passwordModal(); break;
      case 'report-overview': state.reportMode = 'overview'; renderReports(); break;
      case 'report-individual': state.reportMode = 'individual'; renderReports(); break;
      case 'download-overview': await downloadOverview(); break;
      case 'individual-course-report':
        state.reportMode = 'individual';
        state.reportFilters = {student_id:String(id),course_id:button.dataset.course,from_date:state.overviewFilters.from_date,to_date:state.overviewFilters.to_date};
        renderReports(); break;
    }
  } catch(e) { toast(e.message,true); }
});
// Arrancar después de cargar las vistas y acciones de ambos archivos.
init();
