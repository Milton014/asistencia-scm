"""API, autenticación y frontend integrados. Fechas académicas: Argentina (UTC-3)."""
import csv
import io
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.database import connect, initialize
from app.schemas import ClassSession, Correction, Course, Enrollment, Login, Mark, Setup, Student
from app.security import hash_password, token_hash, verify_password

ROOT = Path(__file__).resolve().parent.parent
ARGENTINA = timezone(timedelta(hours=-3))
COOKIE = "scm_session"


def now():
    return datetime.now(ARGENTINA)


def require_row(db, table, item_id):
    # Table names are internal constants, never request data.
    row = db.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "El registro no existe.")
    return row


def create_app(database_path=None):
    db_path = Path(database_path or os.getenv("SCM_DATABASE", ROOT / "data" / "asistencia.db"))

    @asynccontextmanager
    async def lifespan(app):
        initialize(db_path)
        yield

    app = FastAPI(title="SCM · Sistema de asistencia", version="3.0.0", lifespan=lifespan)
    app.state.database_path = db_path

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                parsed = urlsplit(origin)
                if parsed.netloc != request.headers.get("host") or parsed.scheme != request.url.scheme:
                    return JSONResponse({"detail": "Origen de solicitud no permitido."}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "Origen de solicitud no permitido."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path == "/":
            response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse(status_code=422, content={
            "detail": "Revisá los datos ingresados. El DNI debe tener 7 u 8 dígitos; los campos y fechas deben ser válidos.",
            "fields": [".".join(str(p) for p in error["loc"][1:]) for error in exc.errors()],
        })

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(request, exc):
        return JSONResponse(status_code=409, content={"detail": "Ya existe un registro con esos datos. Actualizá la pantalla e intentá nuevamente."})

    def current_user(request: Request):
        token = request.cookies.get(COOKIE)
        if not token:
            raise HTTPException(401, "Iniciá sesión para continuar.")
        with connect(db_path) as db:
            row = db.execute("""SELECT u.id,u.name,u.username FROM users u
                JOIN auth_sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>?""",
                (token_hash(token), now().isoformat())).fetchone()
        if not row:
            raise HTTPException(401, "La sesión venció. Volvé a ingresar.")
        return dict(row)

    def start_login(db, user_id, response):
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM auth_sessions WHERE expires_at<=?", (now().isoformat(),))
        db.execute("INSERT INTO auth_sessions VALUES (?,?,?)", (token_hash(token), user_id, (now() + timedelta(hours=12)).isoformat()))
        response.set_cookie(COOKIE, token, max_age=43200, httponly=True, samesite="strict",
                            secure=os.getenv("SCM_SECURE_COOKIE", "0") == "1")

    @app.get("/api/health", tags=["Sistema"])
    def health():
        with connect(db_path) as db:
            db.execute("SELECT 1")
        return {"status": "ok", "version": "3.0.0", "date": now().date().isoformat()}

    @app.get("/api/auth/status", tags=["Acceso"])
    def auth_status():
        with connect(db_path) as db:
            return {"setup_required": db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0}

    @app.post("/api/auth/setup", status_code=201, tags=["Acceso"])
    def setup(data: Setup, response: Response):
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
                raise HTTPException(409, "La cuenta administradora ya fue creada.")
            user_id = db.execute("INSERT INTO users(name,username,password_hash) VALUES (?,?,?)",
                                 (data.name, data.username.lower(), hash_password(data.password))).lastrowid
            start_login(db, user_id, response)
            return {"id": user_id, "name": data.name, "username": data.username.lower()}

    @app.post("/api/auth/login", tags=["Acceso"])
    def login(data: Login, request: Request, response: Response):
        client = request.client.host if request.client else "local"
        valid_user = None
        limited = False
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            attempt = db.execute("SELECT * FROM login_attempts WHERE client=?", (client,)).fetchone()
            if attempt and datetime.fromisoformat(attempt["window_start"]) < now() - timedelta(minutes=15):
                db.execute("DELETE FROM login_attempts WHERE client=?", (client,))
                attempt = None
            limited = bool(attempt and attempt["attempts"] >= 10)
            if not limited:
                user = db.execute("SELECT * FROM users WHERE username=?", (data.username.lower(),)).fetchone()
                if user and verify_password(data.password, user["password_hash"]):
                    db.execute("DELETE FROM login_attempts WHERE client=?", (client,))
                    start_login(db, user["id"], response)
                    valid_user = {k: user[k] for k in ("id", "name", "username")}
                else:
                    db.execute("""INSERT INTO login_attempts VALUES (?,1,?) ON CONFLICT(client)
                        DO UPDATE SET attempts=attempts+1""", (client, now().isoformat()))
        if limited:
            raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos antes de volver a intentar.")
        if not valid_user:
            raise HTTPException(401, "Usuario o contraseña incorrectos.")
        return valid_user

    @app.get("/api/auth/me", tags=["Acceso"])
    def me(user=Depends(current_user)):
        return user

    @app.post("/api/auth/logout", tags=["Acceso"])
    def logout(request: Request, response: Response):
        with connect(db_path) as db:
            db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (token_hash(request.cookies.get(COOKIE, "")),))
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/api/students", tags=["Alumnos"])
    def students(q: str = Query(default="", max_length=100), user=Depends(current_user)):
        with connect(db_path) as db:
            return [dict(r) for r in db.execute("""SELECT * FROM students
                WHERE dni LIKE ? OR first_name LIKE ? OR last_name LIKE ? ORDER BY last_name,first_name""", (f"%{q}%",)*3)]

    @app.post("/api/students", status_code=201, tags=["Alumnos"])
    def add_student(data: Student, user=Depends(current_user)):
        with connect(db_path) as db:
            new_id = db.execute("INSERT INTO students(dni,first_name,last_name,active) VALUES (?,?,?,?)",
                                (data.dni, data.first_name, data.last_name, data.active)).lastrowid
            return dict(require_row(db, "students", new_id))

    @app.put("/api/students/{student_id}", tags=["Alumnos"])
    def edit_student(student_id: int, data: Student, user=Depends(current_user)):
        with connect(db_path) as db:
            require_row(db, "students", student_id)
            db.execute("UPDATE students SET dni=?,first_name=?,last_name=?,active=? WHERE id=?",
                       (data.dni, data.first_name, data.last_name, data.active, student_id))
            return dict(require_row(db, "students", student_id))

    @app.get("/api/courses", tags=["Materias"])
    def courses(user=Depends(current_user)):
        with connect(db_path) as db:
            result = []
            for row in db.execute("SELECT * FROM courses ORDER BY name"):
                item = dict(row)
                item["student_ids"] = [r[0] for r in db.execute("SELECT student_id FROM enrollments WHERE course_id=?", (row["id"],))]
                result.append(item)
            return result

    @app.post("/api/courses", status_code=201, tags=["Materias"])
    def add_course(data: Course, user=Depends(current_user)):
        with connect(db_path) as db:
            new_id = db.execute("INSERT INTO courses(name,description,active) VALUES (?,?,?)", (data.name, data.description, data.active)).lastrowid
            return dict(require_row(db, "courses", new_id))

    @app.put("/api/courses/{course_id}", tags=["Materias"])
    def edit_course(course_id: int, data: Course, user=Depends(current_user)):
        with connect(db_path) as db:
            require_row(db, "courses", course_id)
            db.execute("UPDATE courses SET name=?,description=?,active=? WHERE id=?", (data.name, data.description, data.active, course_id))
            return dict(require_row(db, "courses", course_id))

    @app.put("/api/courses/{course_id}/enrollments", tags=["Materias"])
    def enroll(course_id: int, data: Enrollment, user=Depends(current_user)):
        ids = set(data.student_ids)
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            require_row(db, "courses", course_id)
            valid_ids = {r[0] for r in db.execute("SELECT id FROM students")}
            if not ids.issubset(valid_ids):
                raise HTTPException(422, "Uno o más alumnos no existen.")
            db.execute("DELETE FROM enrollments WHERE course_id=?", (course_id,))
            db.executemany("INSERT INTO enrollments VALUES (?,?)", [(course_id, sid) for sid in ids])
        return {"student_ids": sorted(ids)}

    @app.get("/api/sessions", tags=["Jornadas"])
    def sessions(course_id: int | None = None, user=Depends(current_user)):
        with connect(db_path) as db:
            return [dict(r) for r in db.execute("""SELECT s.*, c.name AS course_name,
                (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id) AS total
                FROM class_sessions s JOIN courses c ON c.id=s.course_id
                WHERE (? IS NULL OR s.course_id=?) ORDER BY s.date DESC,s.id DESC""", (course_id, course_id))]

    @app.post("/api/sessions", status_code=201, tags=["Jornadas"])
    def add_session(data: ClassSession, user=Depends(current_user)):
        if data.date > now().date():
            raise HTTPException(422, "La jornada no puede estar en el futuro.")
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            course = require_row(db, "courses", data.course_id)
            if not course["active"]:
                raise HTTPException(409, "La materia está archivada.")
            roster = db.execute("""SELECT student_id FROM enrollments e JOIN students st ON st.id=e.student_id
                WHERE course_id=? AND st.active=1""", (data.course_id,)).fetchall()
            if not roster:
                raise HTTPException(422, "Inscribí al menos un alumno activo en la materia antes de abrir una jornada.")
            new_id = db.execute("INSERT INTO class_sessions(course_id,date,start_time,grace_minutes) VALUES (?,?,?,?)",
                                (data.course_id, data.date.isoformat(), data.start_time.strftime("%H:%M"), data.grace_minutes)).lastrowid
            db.executemany("INSERT INTO attendance(session_id,student_id) VALUES (?,?)", [(new_id, r[0]) for r in roster])
            return dict(require_row(db, "class_sessions", new_id))

    @app.get("/api/sessions/{session_id}", tags=["Jornadas"])
    def session_detail(session_id: int, user=Depends(current_user)):
        with connect(db_path) as db:
            session = dict(require_row(db, "class_sessions", session_id))
            session["course_name"] = require_row(db, "courses", session["course_id"])["name"]
            rows = [dict(r) for r in db.execute("""SELECT a.*,st.dni,st.first_name,st.last_name FROM attendance a
                JOIN students st ON st.id=a.student_id WHERE a.session_id=? ORDER BY st.last_name,st.first_name""", (session_id,))]
            summary = {"presente": 0, "tarde": 0, "ausente": 0, "pendiente": 0, "total": len(rows)}
            for row in rows:
                summary[row["status"] or "pendiente"] += 1
            return {"session": session, "rows": rows, "summary": summary}

    def update_attendance(db, record, status, arrival, note, user):
        stamp = now().isoformat()
        db.execute("""UPDATE attendance SET status=?,arrival_time=?,note=?,updated_at=?,updated_by=? WHERE id=?""",
                   (status, arrival, note, stamp, user["id"], record["id"]))
        db.execute("""INSERT INTO attendance_audit(attendance_id,previous_status,new_status,note,changed_at,user_id)
            VALUES (?,?,?,?,?,?)""", (record["id"], record["status"], status, note, stamp, user["id"]))
        return dict(require_row(db, "attendance", record["id"]))

    @app.post("/api/sessions/{session_id}/attendance", status_code=201, tags=["Asistencia"])
    def mark(session_id: int, data: Mark, user=Depends(current_user)):
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            session = require_row(db, "class_sessions", session_id)
            if session["closed"]:
                raise HTTPException(409, "La jornada está cerrada. Usá Corregir para modificar un registro.")
            record = db.execute("""SELECT a.* FROM attendance a JOIN students st ON st.id=a.student_id
                WHERE a.session_id=? AND st.dni=?""", (session_id, data.dni)).fetchone()
            if not record:
                raise HTTPException(404, "No hay un alumno con ese DNI en la lista de esta jornada.")
            if record["status"] is not None:
                raise HTTPException(409, "El alumno ya tiene asistencia registrada. Usá Corregir para modificarla.")
            arrival = data.arrival_time.strftime("%H:%M") if data.arrival_time else None
            status = data.status
            if status == "automatico":
                if session["date"] != now().date().isoformat() and not arrival:
                    raise HTTPException(422, "Para una fecha anterior ingresá la hora de llegada o seleccioná un estado manual.")
                arrival = arrival or now().strftime("%H:%M")
                arrived = datetime.fromisoformat(f"{session['date']}T{arrival}")
                threshold = datetime.fromisoformat(f"{session['date']}T{session['start_time']}") + timedelta(minutes=session["grace_minutes"])
                status = "tarde" if arrived > threshold else "presente"
            elif status != "ausente" and not arrival and session["date"] == now().date().isoformat():
                arrival = now().strftime("%H:%M")
            return update_attendance(db, record, status, None if status == "ausente" else arrival, data.note, user)

    @app.patch("/api/attendance/{attendance_id}", tags=["Asistencia"])
    def correct(attendance_id: int, data: Correction, user=Depends(current_user)):
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            record = require_row(db, "attendance", attendance_id)
            session = require_row(db, "class_sessions", record["session_id"])
            if session["closed"] and not data.note:
                raise HTTPException(422, "Indicá el motivo de la corrección de una jornada cerrada.")
            arrival = data.arrival_time.strftime("%H:%M") if data.arrival_time else None
            return update_attendance(db, record, data.status, None if data.status == "ausente" else arrival, data.note, user)

    @app.get("/api/attendance/{attendance_id}/history", tags=["Asistencia"])
    def history(attendance_id: int, user=Depends(current_user)):
        with connect(db_path) as db:
            require_row(db, "attendance", attendance_id)
            return [dict(r) for r in db.execute("""SELECT a.*,u.name AS user_name FROM attendance_audit a
                JOIN users u ON u.id=a.user_id WHERE attendance_id=? ORDER BY a.id DESC""", (attendance_id,))]

    @app.post("/api/sessions/{session_id}/close", tags=["Jornadas"])
    def close_session(session_id: int, user=Depends(current_user)):
        with connect(db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            session = require_row(db, "class_sessions", session_id)
            if session["closed"]:
                raise HTTPException(409, "La jornada ya está cerrada.")
            pending = db.execute("SELECT * FROM attendance WHERE session_id=? AND status IS NULL", (session_id,)).fetchall()
            for row in pending:
                update_attendance(db, row, "ausente", None, "Ausencia registrada al cerrar la jornada.", user)
            db.execute("UPDATE class_sessions SET closed=1 WHERE id=?", (session_id,))
            return {"ok": True, "absences_added": len(pending)}

    def report_data(student_id, from_date, to_date, course_id):
        if from_date and to_date and from_date > to_date:
            raise HTTPException(422, "La fecha desde debe ser anterior o igual a la fecha hasta.")
        with connect(db_path) as db:
            student = dict(require_row(db, "students", student_id))
            rows = [dict(r) for r in db.execute("""SELECT a.id,a.status,a.arrival_time,a.note,s.date,s.start_time,
                s.closed,c.name AS course_name,c.id AS course_id FROM attendance a
                JOIN class_sessions s ON s.id=a.session_id JOIN courses c ON c.id=s.course_id
                WHERE a.student_id=? AND (? IS NULL OR s.date>=?) AND (? IS NULL OR s.date<=?)
                AND (? IS NULL OR c.id=?) ORDER BY s.date DESC,c.name""",
                (student_id, from_date, from_date, to_date, to_date, course_id, course_id))]
        counts = {"presente": 0, "tarde": 0, "ausente": 0, "pendiente": 0}
        for row in rows:
            counts[row["status"] or "pendiente"] += 1
        registered = counts["presente"] + counts["tarde"] + counts["ausente"]
        summary = {**counts, "total": len(rows), "registered": registered,
                   "percentage": round(100 * (counts["presente"] + counts["tarde"]) / registered, 1) if registered else None}
        return {"student": student, "summary": summary, "rows": rows,
                "from_date": from_date, "to_date": to_date, "course_id": course_id}

    @app.get("/api/reports/students/{student_id}", tags=["Informes"])
    def report(student_id: int, from_date: date | None = None, to_date: date | None = None,
               course_id: int | None = None, user=Depends(current_user)):
        return report_data(student_id, from_date.isoformat() if from_date else None, to_date.isoformat() if to_date else None, course_id)

    @app.get("/api/reports/students/{student_id}/csv", tags=["Informes"])
    def report_csv(student_id: int, from_date: date | None = None, to_date: date | None = None,
                   course_id: int | None = None, user=Depends(current_user)):
        data = report_data(student_id, from_date.isoformat() if from_date else None, to_date.isoformat() if to_date else None, course_id)
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, delimiter=";")
        def safe(value):
            text = "" if value is None else str(value)
            return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")) else text
        writer.writerow(["DNI", "Alumno", "Fecha", "Materia", "Estado", "Hora de llegada", "Observación"])
        student = data["student"]
        for row in data["rows"]:
            writer.writerow([safe(x) for x in [student["dni"], f"{student['last_name']}, {student['first_name']}", row["date"],
                             row["course_name"], row["status"] or "pendiente", row["arrival_time"], row["note"]]])
        writer.writerow([])
        writer.writerow(["Resumen", "Presentes", "Tardanzas", "Ausentes", "Pendientes", "% asistencia"])
        s = data["summary"]
        writer.writerow(["", s["presente"], s["tarde"], s["ausente"], s["pendiente"], s["percentage"]])
        return Response("\ufeff" + stream.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="asistencia-{student["dni"]}.csv"'})

    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.get("/", include_in_schema=False)
    def frontend():
        return FileResponse(ROOT / "static" / "index.html")

    return app
