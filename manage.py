"""Herramientas de administración local. Ejecutar con --help."""
import argparse
import getpass
import os
from datetime import timedelta
from pathlib import Path

from app.api import ROOT, now
from app.database import connect, initialize
from app.security import hash_password


def seed_demo(path):
    initialize(path)
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] or db.execute("SELECT COUNT(*) FROM students").fetchone()[0]:
            raise SystemExit("La demo requiere una base vacía. Usá --database data/demo.db.")
        db.execute("INSERT INTO users(name,username,password_hash) VALUES (?,?,?)", ("Docente de demostración","docente",hash_password("demo-asistencia-2026")))
        students = [("Agustina","Acosta"),("Mateo","Benítez"),("Valentina","Cáceres"),("Joaquín","Díaz"),("Sofía","Fernández"),("Tomás","García"),("Camila","López"),("Nicolás","Martínez"),("Lucía","Pérez"),("Santiago","Ramírez"),("Martina","Sánchez"),("Benjamín","Torres")]
        for i,(first,last) in enumerate(students):
            db.execute("INSERT INTO students(dni,first_name,last_name) VALUES (?,?,?)",(str(40123456+i),first,last))
        db.execute("INSERT INTO courses(name,description) VALUES (?,?)",("Programación III","3.er año · Comisión A · Datos ficticios de demostración"))
        db.execute("INSERT INTO courses(name,description) VALUES (?,?)",("Práctica Profesional II","2.º año · Turno tarde · Datos ficticios de demostración"))
        for student_id in range(1,13):
            db.execute("INSERT INTO enrollments VALUES (1,?)",(student_id,))
        for student_id in range(1,7):
            db.execute("INSERT INTO enrollments VALUES (2,?)",(student_id,))
        for day_offset in (14,7,0):
            session_id = db.execute("INSERT INTO class_sessions(course_id,date,start_time,grace_minutes,closed) VALUES (1,?,'08:00',15,?)",((now().date()-timedelta(days=day_offset)).isoformat(),bool(day_offset))).lastrowid
            for student_id in range(1,13):
                status = ("presente" if student_id <= 7 else "tarde" if student_id <= 9 else "ausente" if student_id == 10 or day_offset else None)
                arrival = "08:05" if status == "presente" else "08:24" if status == "tarde" else None
                record_id = db.execute("INSERT INTO attendance(session_id,student_id,status,arrival_time,note,updated_at,updated_by) VALUES (?,?,?,?,?,?,?)",(session_id,student_id,status,arrival,"Registro de demostración" if status else "",now().isoformat() if status else None,1 if status else None)).lastrowid
                if status:
                    db.execute("INSERT INTO attendance_audit(attendance_id,new_status,note,changed_at,user_id) VALUES (?,?,?,?,1)",(record_id,status,"Registro de demostración",now().isoformat()))
    print(f"Demo creada en {path}. Usuario: docente | Contraseña: demo-asistencia-2026")


def main():
    parser = argparse.ArgumentParser(description="Administración de SCM")
    parser.add_argument("command", choices=["demo","reset-password","backup"])
    parser.add_argument("--database",default=os.getenv("SCM_DATABASE",str(ROOT / "data" / "asistencia.db")))
    parser.add_argument("--output",help="Ruta de salida para backup")
    args = parser.parse_args()
    path = Path(args.database).resolve()
    if args.command == "demo":
        seed_demo(path)
    elif args.command == "reset-password":
        if not path.exists():
            raise SystemExit("La base indicada no existe.")
        password = getpass.getpass("Nueva contraseña (mínimo 10 caracteres): ")
        if len(password) < 10 or len(password) > 128 or password != password.strip():
            raise SystemExit("Usá entre 10 y 128 caracteres, sin espacios al principio o al final.")
        if password != getpass.getpass("Repetir contraseña: "):
            raise SystemExit("Las contraseñas no coinciden.")
        with connect(path) as db:
            if not db.execute("SELECT id FROM users").fetchone():
                raise SystemExit("Todavía no hay una cuenta. Creala desde el navegador.")
            db.execute("UPDATE users SET password_hash=?",(hash_password(password),))
            db.execute("DELETE FROM auth_sessions")
            db.execute("DELETE FROM login_attempts")
        print("Contraseña actualizada. Se cerraron las sesiones anteriores.")
    else:
        import sqlite3
        if not path.exists():
            raise SystemExit("La base indicada no existe.")
        target = Path(args.output or ROOT / "data" / f"backup-{now().strftime('%Y%m%d-%H%M%S')}.db").resolve()
        if target == path or target.exists():
            raise SystemExit("Elegí una ruta nueva para el backup.")
        target.parent.mkdir(parents=True,exist_ok=True)
        with connect(path) as db:
            destination = sqlite3.connect(target)
            try:
                db.backup(destination)
            finally:
                destination.close()
        print(f"Backup guardado en {target}")


if __name__ == "__main__":
    main()
