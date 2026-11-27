"""Carga de alumnos, docentes, cursos e inscripciones."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import (
    administrator,
    course_scope,
    current_user,
    get_db,
    require_course,
    require_row,
)
from app.schemas import Course, Enrollment, Student, Teacher
from app.services.scheduling import check_course_assignment

router = APIRouter(prefix="/api", tags=["Gestión académica"])


@router.get("/students")
def list_students(
    q: str = Query(default="", max_length=100),
    user=Depends(current_user),
    db=Depends(get_db),
):
    query = (
        "SELECT DISTINCT st.* FROM students st WHERE "
        "(st.dni LIKE ? OR st.first_name LIKE ? OR st.last_name LIKE ?)"
    )
    params = [f"%{q}%"] * 3
    if user["role"] != "admin":
        query += """ AND (EXISTS (
            SELECT 1 FROM enrollments e JOIN courses c ON c.id = e.course_id
            WHERE e.student_id = st.id AND c.teacher_id = ?
            ) OR EXISTS (
            SELECT 1 FROM attendance a
            JOIN class_sessions s ON s.id = a.session_id
            JOIN courses c ON c.id = s.course_id
            WHERE a.student_id = st.id AND c.teacher_id = ?))"""
        params.extend([user["teacher_id"]] * 2)
    return [
        dict(r)
        for r in db.execute(query + " ORDER BY last_name, first_name", params)
    ]


@router.post("/students", status_code=201)
def add_student(
    data: Student,
    user=Depends(administrator),
    db=Depends(get_db),
):
    new_id = db.execute(
        "INSERT INTO students(dni, first_name, last_name, active) "
        "VALUES (?, ?, ?, ?)",
        (data.dni, data.first_name, data.last_name, data.active),
    ).lastrowid
    return dict(require_row(db, "students", new_id))


@router.put("/students/{student_id}")
def edit_student(
    student_id: int,
    data: Student,
    user=Depends(administrator),
    db=Depends(get_db),
):
    require_row(db, "students", student_id)
    db.execute(
        "UPDATE students SET dni = ?, first_name = ?, last_name = ?, "
        "active = ? WHERE id = ?",
        (data.dni, data.first_name, data.last_name, data.active, student_id),
    )
    return dict(require_row(db, "students", student_id))


@router.get("/teachers")
def list_teachers(user=Depends(current_user), db=Depends(get_db)):
    clause, params = (
        ("1 = 1", ())
        if user["role"] == "admin"
        else ("id = ?", (user["teacher_id"],))
    )
    return [
        dict(row)
        for row in db.execute(
            f"SELECT * FROM teachers WHERE {clause} "
            "ORDER BY last_name, first_name",
            params,
        )
    ]


@router.post("/teachers", status_code=201)
def add_teacher(
    data: Teacher,
    user=Depends(administrator),
    db=Depends(get_db),
):
    new_id = db.execute(
        """INSERT INTO teachers(dni, first_name, last_name, email, active)
           VALUES (?, ?, ?, ?, ?)""",
        (data.dni, data.first_name, data.last_name, data.email, data.active),
    ).lastrowid
    return dict(require_row(db, "teachers", new_id))


@router.put("/teachers/{teacher_id}")
def edit_teacher(
    teacher_id: int,
    data: Teacher,
    user=Depends(administrator),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    require_row(db, "teachers", teacher_id)
    db.execute(
        """UPDATE teachers SET dni = ?, first_name = ?, last_name = ?,
           email = ?, active = ? WHERE id = ?""",
        (
            data.dni,
            data.first_name,
            data.last_name,
            data.email,
            data.active,
            teacher_id,
        ),
    )
    if not data.active:
        db.execute(
            "DELETE FROM auth_sessions WHERE user_id IN "
            "(SELECT id FROM users WHERE teacher_id = ? AND role = 'docente')",
            (teacher_id,),
        )
    return dict(require_row(db, "teachers", teacher_id))


@router.get("/courses")
def list_courses(user=Depends(current_user), db=Depends(get_db)):
    clause, params = course_scope(user)
    result = []
    for row in db.execute(
        f"""SELECT c.*, t.first_name || ' ' || t.last_name AS teacher_name
            FROM courses c LEFT JOIN teachers t ON t.id = c.teacher_id
            WHERE {clause} ORDER BY c.name""",
        params,
    ):
        item = dict(row)
        item["student_ids"] = [
            r[0]
            for r in db.execute(
                "SELECT student_id FROM enrollments WHERE course_id = ?",
                (row["id"],),
            )
        ]
        result.append(item)
    return result


def validate_course_teacher(db, data):
    if data.teacher_id is not None:
        teacher = require_row(db, "teachers", data.teacher_id)
        if data.active and not teacher["active"]:
            raise HTTPException(422, "Asigná un docente activo al curso.")


@router.post("/courses", status_code=201)
def add_course(
    data: Course,
    user=Depends(administrator),
    db=Depends(get_db),
):
    validate_course_teacher(db, data)
    new_id = db.execute(
        """INSERT INTO courses
           (name, description, active, teacher_id, absence_limit_percent)
           VALUES (?, ?, ?, ?, ?)""",
        (
            data.name,
            data.description,
            data.active,
            data.teacher_id,
            data.absence_limit_percent,
        ),
    ).lastrowid
    return dict(require_row(db, "courses", new_id))


@router.put("/courses/{course_id}")
def edit_course(
    course_id: int,
    data: Course,
    user=Depends(administrator),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    require_row(db, "courses", course_id)
    validate_course_teacher(db, data)
    if data.active:
        check_course_assignment(db, course_id, data.teacher_id)
    db.execute(
        """UPDATE courses SET name = ?, description = ?, active = ?,
           teacher_id = ?, absence_limit_percent = ? WHERE id = ?""",
        (
            data.name,
            data.description,
            data.active,
            data.teacher_id,
            data.absence_limit_percent,
            course_id,
        ),
    )
    return dict(require_row(db, "courses", course_id))


@router.put("/courses/{course_id}/enrollments")
def enroll(
    course_id: int,
    data: Enrollment,
    user=Depends(administrator),
    db=Depends(get_db),
):
    db.execute("BEGIN IMMEDIATE")
    require_course(db, course_id, user)
    ids = set(data.student_ids)
    valid_ids = {r[0] for r in db.execute("SELECT id FROM students")}
    if not ids.issubset(valid_ids):
        raise HTTPException(422, "Uno o más alumnos no existen.")
    db.execute("DELETE FROM enrollments WHERE course_id = ?", (course_id,))
    db.executemany(
        "INSERT INTO enrollments VALUES (?, ?)",
        [(course_id, sid) for sid in ids],
    )
    return {"student_ids": sorted(ids)}
