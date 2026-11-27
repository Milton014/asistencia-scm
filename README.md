# SCM · Sistema de asistencia

Aplicación completa en **Python + FastAPI**, con interfaz web en español y base de datos **SQLite**. Frontend y backend se ejecutan juntos: no requiere Node, servicios externos ni una base de datos por separado.

## Inicio rápido en Windows

1. Instalá **Python 3.10 o superior** y activá la opción **Add Python to PATH**.
2. Extraé el ZIP completo en una carpeta.
3. Hacé doble clic en **`iniciar.bat`**. La primera ejecución crea un entorno virtual y descarga las dependencias.
4. Abrí **http://127.0.0.1:8000** en tu navegador.
5. Creá tu cuenta administradora. La contraseña debe tener al menos 10 caracteres.

Mantené abierta la ventana del servidor. Para detenerlo, presioná **Ctrl+C**. Para volver a usarlo, ejecutá `iniciar.bat` otra vez; los datos se conservan. La instalación inicial requiere internet; el uso cotidiano es local.

### Instalación manual

Desde la carpeta del proyecto:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

En Linux/macOS, usá `python3` para crear el entorno y `.venv/bin/python` en los comandos siguientes. También se puede iniciar con `python main.py` en un entorno que ya tenga las dependencias instaladas.

## Cómo usarlo

1. **Alumnos:** agregá nombre, apellido y DNI. Se puede editar o archivar un alumno sin perder su historial.
2. **Materias:** creá una materia y abrí **Inscripciones** para elegir sus alumnos.
3. **Asistencia:** seleccioná la materia y pulsá **Nueva jornada**. Indicá fecha, hora de inicio y tolerancia.
4. Ingresá el **DNI** y elegí Automático, Presente, Tarde o Ausente. La opción desplegable permite indicar hora de llegada y observación.
5. Al terminar, pulsá **Cerrar jornada**. Los alumnos pendientes quedan ausentes. Se muestra una confirmación con la cantidad afectada.
6. **Informes:** seleccioná un alumno y, opcionalmente, materia y fechas. Consultá el detalle, descargá **CSV** o usá **Imprimir / PDF** y elegí “Guardar como PDF” en el navegador.

### Reglas de asistencia

- El DNI admite **7 u 8 dígitos**. Se normalizan puntos y espacios. No se admiten DNI repetidos.
- Hay **una jornada por materia y fecha**. No se pueden abrir jornadas futuras ni materias sin alumnos activos inscriptos.
- La lista de alumnos se fija al abrir la jornada. Las inscripciones y bajas posteriores afectan las próximas jornadas, sin modificar el historial.
- **Pendiente** significa “todavía no registrado”; no se cuenta como ausente hasta marcarlo o cerrar la jornada.
- No se permite registrar dos veces al mismo alumno en una jornada. Para cambiar un estado, se usa **Corregir**.
- En modo automático, hasta la hora de inicio **más** la tolerancia, inclusive, se registra Presente. Después se registra Tarde. Ejemplo: inicio 08:00, tolerancia 15 minutos; 08:15 es Presente y 08:16 es Tarde.
- Las horas se registran con precisión de minutos. Para jornadas de hoy se toma la hora del servidor de Argentina (**UTC−3**); se puede ingresar otra hora. Para una fecha anterior hay que indicar la hora o elegir un estado manual.
- Una corrección de una jornada cerrada requiere un motivo. El historial conserva el estado anterior, el nuevo estado, el responsable, el motivo y la fecha de cambio.
- **Porcentaje de asistencia = (presentes + tardanzas) / (presentes + tardanzas + ausentes) × 100**. Los pendientes se excluyen. Sin estados registrados se muestra “—”, no 0 %. Las tardanzas cuentan como asistencia y se detallan separadas.

## Datos de demostración opcionales

El sistema real comienza vacío. Para probar con 12 alumnos ficticios, 2 materias y 3 jornadas, después de instalar las dependencias:

```powershell
.venv\Scripts\python.exe manage.py demo --database data/demo.db
$env:SCM_DATABASE = "data/demo.db"
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Acceso **solo para esta demo**: usuario `docente`, contraseña `demo-asistencia-2026`.

La carga de ejemplo se niega a modificar una base que ya contenga usuarios o alumnos. Para volver al sistema real, detené el servidor y ejecutá `Remove-Item Env:SCM_DATABASE` en PowerShell antes de reiniciarlo, o abrí una terminal nueva. La base de demostración está separada de los datos reales.

## Base de datos y copias de seguridad

Los datos reales se guardan en **`data/asistencia.db`**. La carpeta se crea automáticamente. No está incluida en el ZIP de distribución. No borres esa carpeta al actualizar el código.

Crear una copia consistente, incluso con el servidor en ejecución:

```powershell
.venv\Scripts\python.exe manage.py backup --output data/respaldo.db
```

Para restaurar: detené el servidor, guardá una copia de la base actual, reemplazá `data/asistencia.db` por el respaldo y volvé a iniciar. Con SQLite en modo WAL no copies manualmente solo el archivo principal mientras el servidor esté activo: usá el comando de backup.

Si olvidaste la contraseña, en la computadora que aloja el sistema:

```powershell
.venv\Scripts\python.exe manage.py reset-password
```

El comando solicita y confirma la contraseña sin mostrarla. Cierra las sesiones existentes. Admite `--database` para elegir otra base.

## Arquitectura

```text
main.py                 Entrada FastAPI y compatibilidad del ejercicio original
app/api.py              API, autenticación, reglas y entrega del frontend
app/database.py         Esquema SQLite y transacciones
app/schemas.py          Validaciones de entrada
app/security.py         Hash de contraseñas y tokens
static/index.html       Interfaz web
static/styles.css       Diseño responsive e impresión
static/app.js           Integración con la API
tests/test_main.py      Pruebas originales del ZIP
tests/test_api.py       Pruebas de la aplicación integrada
manage.py               Demo, backup y recuperación de contraseña
iniciar.bat             Inicio sencillo para Windows
Dockerfile/compose.yaml Despliegue opcional con Docker
```

Se conservan `registrar_asistencia`, `obtener_reporte_estadistico` y las pruebas del ZIP para compatibilidad con el ejercicio. Esas funciones antiguas siguen siendo una demostración en memoria; **toda la aplicación web utiliza SQLite**. El proyecto entregado parte del ZIP, sin reutilizar su repositorio Git, cachés ni archivos compilados.

El enlace a Moodle aportado como referencia no era accesible. Esta aplicación es independiente: no sincroniza usuarios ni asistencia con Moodle.

## API

Documentación interactiva: **http://127.0.0.1:8000/docs**. Iniciá sesión desde la interfaz en el mismo navegador para probar las operaciones protegidas.

| Operación | Endpoint |
|---|---|
| Estado y primera cuenta | `GET /api/auth/status`, `POST /api/auth/setup` |
| Ingreso / salida / usuario | `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` |
| Alumnos | `GET/POST /api/students`, `PUT /api/students/{id}` |
| Materias | `GET/POST /api/courses`, `PUT /api/courses/{id}` |
| Inscripciones | `PUT /api/courses/{id}/enrollments` |
| Jornadas | `GET/POST /api/sessions`, `GET /api/sessions/{id}` |
| Asistencia por DNI | `POST /api/sessions/{id}/attendance` |
| Cierre de jornada | `POST /api/sessions/{id}/close` |
| Corrección / historial | `PATCH /api/attendance/{id}`, `GET /api/attendance/{id}/history` |
| Informe individual | `GET /api/reports/students/{id}` |
| Exportación CSV | `GET /api/reports/students/{id}/csv` |
| Estado del servicio | `GET /api/health` |

Los informes admiten `from_date=AAAA-MM-DD`, `to_date=AAAA-MM-DD` y `course_id`. Devuelven 422 ante datos inválidos, 404 ante registros inexistentes y 409 ante duplicados o conflictos.

## Acceso y despliegue

La aplicación tiene una cuenta administradora creada durante el primer inicio. Las contraseñas se guardan con scrypt; las sesiones duran 12 horas, usan cookies HttpOnly/SameSite=Strict y sus tokens se almacenan hasheados. Las escrituras entre sitios se rechazan. El ingreso se limita a 10 intentos fallidos por dirección de cliente en 15 minutos. El CSV neutraliza fórmulas provenientes de campos de texto.

El iniciador escucha solo en `127.0.0.1`. Para instalar en una institución, usá un servidor Python con almacenamiento persistente, configurá HTTPS mediante un proxy y establecé `SCM_SECURE_COOKIE=1`. Creá la cuenta antes de habilitar el acceso a la red. `SCM_DATABASE` permite cambiar la ubicación de SQLite. Es una instalación de un solo servidor; los permisos, HTTPS y backups del servidor son parte de su despliegue.

También se incluye una alternativa con Docker:

```text
docker compose up --build -d
```

El volumen `asistencia_data` conserva los registros. Esta configuración también publica el puerto solo en la computadora local. El archivo Docker se proporciona como alternativa; la validación de esta entrega se realizó ejecutando Python directamente.

## Verificación

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

Las pruebas incluyen autenticación, DNI, duplicados concurrentes, tardanza en el límite de tolerancia, cierre de jornada, correcciones e historial, inscripciones, alumnos archivados, filtros, porcentajes, CSV y persistencia después de reiniciar la aplicación. Se mantienen las pruebas originales y los flujos de CI del ZIP, actualizados para instalar las dependencias y ejecutar la suite.

Referencias de implementación: [archivos estáticos de FastAPI](https://fastapi.tiangolo.com/tutorial/static-files/), [pruebas del ciclo de vida](https://fastapi.tiangolo.com/advanced/testing-events/) y [despliegue con contenedores](https://fastapi.tiangolo.com/deployment/docker/).
