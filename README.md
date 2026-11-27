# SCM · Asistencia multiusuario

Sistema integrado en **Python y FastAPI**, con interfaz web en español y SQLite. Registra asistencia por DNI, presentes, tardanzas y ausentes; administra alumnos, docentes, cursos, horarios y cuentas; genera informes individuales y generales. Versión **4.0.1**.

## Inicio en Windows

1. Instalá Python 3.10 o superior, con **Add Python to PATH**.
2. Extraé el ZIP completo en una carpeta.
3. Hacé doble clic en `iniciar.bat`. Desde PowerShell en Visual Studio Code, dentro de esa carpeta, ejecutá `.\iniciar.bat`.
4. Abrí <http://127.0.0.1:8000>.
5. En una instalación vacía, creá la primera cuenta administradora. Si actualizaste una instalación anterior, ingresá con tu cuenta habitual.

La primera ejecución descarga dependencias. Mantené abierta la terminal; Ctrl+C detiene el servidor. Los datos permanecen en `data/asistencia.db`.

Instalación manual en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

En Linux/macOS usá `python3 -m venv .venv` y `.venv/bin/python` en los siguientes comandos. Node no es necesario para ejecutar la aplicación.

## Usuarios y permisos

| Operación | Administrador | Docente |
|---|---|---|
| Crear y editar alumnos, docentes, cursos e inscripciones | Sí | No |
| Administrar horarios y límite de faltas | Sí | No |
| Crear, desactivar y restablecer cuentas | Sí | No |
| Registrar y corregir asistencia | Todos los cursos | Cursos asignados |
| Consultar informes y exportar CSV | Toda la institución | Cursos asignados |
| Cambiar su propia contraseña | Sí | Sí |

Cada docente requiere una ficha y una cuenta asociada. Una ficha admite una cuenta. Los permisos se verifican en el servidor en cada solicitud, incluida la exportación. Siempre debe permanecer un administrador activo. Desactivar una cuenta o archivar su docente impide el acceso; modificar permisos o contraseña revoca sus sesiones.

## Preparación y uso cotidiano

1. En **Alumnos**, cargá nombre, apellido y DNI. Se normalizan puntos y espacios; se admiten 7 u 8 dígitos sin duplicados.
2. En **Docentes**, cargá las fichas. En **Usuarios**, creá las cuentas y asociá cada cuenta docente con su ficha.
3. En **Cursos**, creá el curso, elegí docente y límite de faltas. Abrí **Inscripciones** para seleccionar alumnos.
4. En **Horarios**, indicá día, inicio, fin y tolerancia. Se admite un horario por curso y día, sin superposiciones activas para el mismo docente.
5. En **Asistencia**, elegí curso y abrí una jornada. El horario del día completa inicio y tolerancia; podés ajustarlos para una clase excepcional.
6. Ingresá el **DNI** y elegí Automático, Presente, Tarde o Ausente. Podés indicar hora de llegada y observación.
7. Al terminar, **Cerrar jornada** transforma pendientes en ausentes, previa confirmación. Una corrección posterior requiere motivo y conserva historial del responsable, fecha y estados.
8. En **Informes**, consultá el resumen general o el detalle por alumno. Filtrá por curso y fechas, exportá CSV o usá **Imprimir / PDF**.

Archivar conserva el historial. Las inscripciones se fijan al abrir la jornada: cambios posteriores afectan las próximas clases. Se admite una jornada por curso y fecha, sin fechas futuras y con alumnos activos inscriptos. Los horarios no abren ni cierran jornadas automáticamente.

## Límite de faltas del 25 %

Cada curso comienza con **25 %**, configurable entre 0 y 100. El cálculo es por alumno y curso:

**Porcentaje de faltas = ausencias en jornadas cerradas / jornadas cerradas que incluyen al alumno × 100.**

- Sin jornadas cerradas: **Sin jornadas cerradas**.
- Desde el 80 % del límite, sin alcanzarlo: **Cerca del límite**. Para un límite del 25 %, comienza en 20 % de faltas.
- Exactamente 25 %: **En el límite**. Ejemplo: 1 falta en 4 clases.
- Más de 25 %: **Límite superado**. Ejemplo: 2 faltas en 4 clases.
- Las tardanzas no suman faltas. Las jornadas abiertas y pendientes no integran este cálculo.

La situación usa el historial completo del curso, aunque el informe tenga un filtro de fechas. Se compara sin redondear para decidir el estado. La alerta no modifica inscripciones ni aplica sanciones automáticas. Para un nuevo ciclo lectivo, creá un curso separado.

El **porcentaje de asistencia** del período es otro indicador: `(presentes + tardanzas) / (presentes + tardanzas + ausentes) × 100`. Incluye estados ya registrados en jornadas abiertas, excluye pendientes y muestra “—” cuando no hay registros.

En modo automático, inicio más tolerancia es inclusivo: con inicio 08:00 y tolerancia 15 minutos, 08:15 es presente y 08:16 es tarde. Las horas tienen precisión de minutos y usan Argentina UTC−3. En fechas anteriores, indicá una hora o elegí un estado manual.

## Actualizar desde la versión original

1. Creá un respaldo y detené el servidor.
2. Actualizá el código conservando `data/asistencia.db`.
3. Instalá `requirements.txt` e iniciá de nuevo.

SCM migra la base a la versión 4 y crea una copia `data/asistencia.pre-v4-FECHA.db` antes de modificarla. Conserva alumnos, cursos, inscripciones, asistencias, historial y contraseña de la cuenta anterior, que pasa a tener rol administrador. Los cursos existentes reciben 25 % y quedan sin docente asignado hasta que lo configures.

## Demostración opcional

La demo está separada de los datos reales y contiene 12 alumnos ficticios, 2 docentes, 2 cursos, horarios, 3 cuentas y 5 jornadas de ejemplo.

```powershell
.\.venv\Scripts\python.exe manage.py demo --database data/demo-v4.db
$env:SCM_DATABASE = "data/demo-v4.db"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

| Cuenta de demostración | Contraseña | Rol |
|---|---|---|
| `admin` | `demo-asistencia-2026` | Administrador |
| `docente1` | `demo-docente-2026` | Docente del primer curso |
| `docente2` | `demo-docente-2026` | Docente del segundo curso |

La demo se niega a modificar una base que ya contiene datos. Para volver a la instalación real, detené el servidor y abrí una terminal nueva o ejecutá `Remove-Item Env:SCM_DATABASE` antes de reiniciar. Estas credenciales solo existen en la demo.

## Copias y recuperación

```powershell
.\.venv\Scripts\python.exe manage.py backup --output data/respaldo.db
.\.venv\Scripts\python.exe manage.py reset-password --username TU_USUARIO
```

El respaldo usa la API de SQLite y es consistente incluso con el servidor activo. No sobrescribe destinos existentes. Para restaurarlo, detené el servidor, resguardá la base actual y reemplazá `data/asistencia.db` por la copia. No copies solo el archivo principal mientras el servidor está activo, porque SQLite usa WAL.

La recuperación solicita la contraseña sin mostrarla, afecta únicamente la cuenta elegida y cierra sus sesiones. Ambos comandos admiten `--database`.

## Organización del código

```text
main.py               Entrada web y funciones originales del ejercicio
app/factory.py        Composición FastAPI, errores y cabeceras
app/config.py         Configuración común y hora Argentina
app/database.py       Esquema, migración, backup previo y transacciones
app/dependencies.py   Sesiones, roles y alcance por curso
app/schemas.py        Validación de entradas
app/security.py       Contraseñas y tokens
app/routes/           Autenticación, cuentas, catálogo, horarios e informes
app/services/         Reglas de asistencia, horarios, faltas y reportes
app/management.py     Demo, respaldo y recuperación de contraseña
app/cli.py            Comandos de administración local
static/               HTML, CSS y JavaScript integrados con la API
tests/                Pruebas unitarias, integración y migración
.github/workflows/    Pipeline de pruebas y estilo
docs/                 Informe técnico de la entrega
```

Las funciones originales de `main.py` se conservan por compatibilidad con el ejercicio. La aplicación web usa SQLite; no utiliza el historial en memoria de esas funciones.

## API

La documentación interactiva está en <http://127.0.0.1:8000/docs>. Iniciá sesión desde la interfaz en ese mismo navegador para probar operaciones protegidas.

| Área | Rutas principales |
|---|---|
| Acceso | `/api/auth/status`, `/api/auth/setup`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`, `/api/auth/password` |
| Cuentas | `GET/POST /api/users`, `PUT /api/users/{id}` |
| Alumnos y docentes | `GET/POST /api/students`, `GET/POST /api/teachers`, `PUT` por ID |
| Cursos e inscripciones | `/api/courses`, `/api/courses/{id}/enrollments` |
| Horarios | `GET/POST /api/schedules`, `PUT /api/schedules/{id}` |
| Jornadas | `GET/POST /api/sessions`, `GET /api/sessions/{id}` |
| Registro y cierre | `POST /api/sessions/{id}/attendance`, `POST /api/sessions/{id}/close` |
| Correcciones e historial | `PATCH /api/attendance/{id}`, `GET /api/attendance/{id}/history` |
| Informes generales | `GET /api/reports/overview`, `GET /api/reports/overview/csv` |
| Informes individuales | `GET /api/reports/students/{id}`, `GET /api/reports/students/{id}/csv` |

Los informes admiten `course_id`, `from_date` y `to_date` en formato `AAAA-MM-DD`. Los errores usan estados 401, 403, 404, 409 y 422 con mensajes en español. `/api/health` informa versión y conectividad con SQLite.

## Pruebas y PEP 8

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term-missing
.\.venv\Scripts\python.exe -m ruff check app tests main.py manage.py
.\.venv\Scripts\python.exe -m ruff format --check app tests main.py manage.py
```

La suite cubre cuentas, aislamiento entre docentes, catálogo, horarios y superposiciones, DNI, tardanza, cierre, auditoría, informes y CSV, límite del 25 %, migración, respaldo, comandos y funciones originales. Cada prueba usa una base temporal. Ruff revisa errores, imports, nombres y estilo con líneas de hasta 79 caracteres. La cobertura de código y ramas debe alcanzar al menos 85 %.

## Pipeline en GitHub

La entrega v4 aprobó 82 pruebas y alcanzó 96,81 % de cobertura local. La [ejecución inicial verificada](https://github.com/Milton014/asistencia-scm/actions/runs/45921114089) también aprobó las cuatro combinaciones de sistema y Python.

[GitHub Actions](https://github.com/Milton014/asistencia-scm/actions) ejecuta `.github/workflows/ci.yml` en cada push, pull request y ejecución manual:

- Instala las dependencias declaradas.
- Comprueba Ruff, formato y sintaxis JavaScript.
- Ejecuta toda la suite en Linux y Windows, con Python 3.10 y 3.13.
- Publica resultados JUnit y cobertura como artefactos.
- Marca la ejecución fallida si hay pruebas, estilo o cobertura insuficientes.

Para impedir fusionar cambios con pruebas fallidas, el propietario puede configurar protección de la rama y exigir estos controles. El pipeline no despliega la aplicación.

## Instalación compartida

`iniciar.bat` escucha en `127.0.0.1` y permite varios usuarios desde navegadores de la misma computadora. Para una red institucional, ejecutá una única instancia en un servidor con almacenamiento persistente, habilitá una dirección de red adecuada, configurá HTTPS mediante proxy y `SCM_SECURE_COOKIE=1`. Creá la cuenta administradora antes de abrir el acceso a la red. Los clientes deben usar ese mismo servidor para compartir los datos.

Las contraseñas se guardan con scrypt y sal aleatoria; las sesiones duran 12 horas, usan cookies HttpOnly/SameSite=Strict y guardan tokens hasheados. Se rechazan escrituras de origen externo, se limitan los intentos fallidos de ingreso y se neutralizan fórmulas en CSV. La base, contraseñas reales y respaldos quedan fuera de Git y del ZIP.

`SCM_DATABASE` cambia la ruta de SQLite. Hay configuración opcional Docker con `docker compose up --build -d`, volumen persistente y puerto local. La entrega se valida con Python directo. SQLite es adecuado para una instalación centralizada de escala pequeña; un despliegue de mayor concurrencia requiere evaluación de carga y almacenamiento.

El sistema es independiente de Moodle y no sincroniza sus registros. La IA se utilizó como apoyo al desarrollo; el funcionamiento cotidiano no requiere una API de IA.

## Informe de entrega

El [informe técnico en PDF](docs/Informe_tecnico_SCM_4.pdf) documenta los requisitos, arquitectura, permisos, regla del 25 %, pruebas y operación del sistema.

Referencias: [FastAPI](https://fastapi.tiangolo.com/), [Ruff](https://docs.astral.sh/ruff/configuration/), [GitHub Actions para Python](https://docs.github.com/en/actions/tutorials/build-and-test-code/python).
