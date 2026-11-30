# dental-app

App para clínicas dentales (Perú). Backend Django con SQLite en desarrollo.

## Primeros pasos

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py sembrar_catalogos      # país, módulos, planes y condiciones
    python manage.py createsuperuser        # tu usuario administrador
    python manage.py runserver              # panel en http://127.0.0.1:8000/admin/

## Apps

- `core`: países, planes, módulos, clínicas, usuarios, membresías (acceso por invitación) y profesionales.
- `clinico`: pacientes, citas, historia clínica (evoluciones) y odontograma (FDI).
- `presupuestos`: tratamientos con precio, presupuestos, ítems y pagos.

## Aislamiento entre clínicas

Cada clínica se identifica por país + código de 6 dígitos. Las tablas de datos llevan `clinica`
y las validaciones impiden mezclar datos de clínicas distintas. SQLite no tiene seguridad por fila;
al pasar a PostgreSQL se agrega esa capa.

## Pruebas

    python manage.py test


## Versión web

```bash
python manage.py migrate
python manage.py datos_demo          # clínica demo: país Perú, código 150421
python manage.py runserver
```

Abre http://127.0.0.1:8000/ → país + código `150421` → correo y clave `demo1234`:

| Correo | Rol | Qué ve |
|---|---|---|
| `admin@demo.pe` | Administrador | Todo, más Publicación y moderación de reseñas |
| `dentista@demo.pe` | Odontóloga (Dra. Ana Torres) | Su agenda, precios, presupuestos, Mi perfil y sus reseñas |
| `recepcion@demo.pe` | Recepción | Agenda, pacientes, invitar pacientes, cobros, firma en consulta |
| `paciente@demo.pe` | Paciente (María Quispe) | Su web: citas, presupuestos para aceptar, calificar la atención |

Página pública de la clínica demo: http://127.0.0.1:8000/c/sonrisa-norte/

### Primer corte
Ingreso por código de clínica con límite de intentos, acceso solo por invitación (membresía activa), agenda semanal
(el dentista ve la suya; recepción y administración ven todas y filtran por dentista), pacientes, odontograma con tres vistas
por pieza y 5 superficies (`web/odontograma_svg.py`), plan de pago (prima, cuotas, cobro de cuotas).

### Corte 2 (29 nov 2026)
- **Tratamientos y precios** (`/tratamientos/`): la app no sugiere precios. Una clínica nueva recibe el catálogo sin precios
  (`presupuestos/catalogo.py`) y lo completa. Cada precio es fijo, "desde", rango o "a evaluar"; lo editan administración y
  odontólogos, y cada cambio queda en la bitácora (`CambioPrecio`).
- **Presupuestos estimados**: se arman desde la ficha del paciente con el aviso de que los precios son estimados, vigencia y
  respuesta del paciente (en su web o firma en consulta). Para cambiar uno ya enviado o aceptado se crea una **nueva versión con
  motivo** y el paciente vuelve a aceptarla. El plan de pago solo se arma con el presupuesto aceptado y todos los precios fijos.
  Reglas en `presupuestos/servicios.py`.
- **Portal del paciente** (`/mi-salud/`): el paciente entra con el mismo código de la clínica. Recepción o administración le
  da acceso desde su ficha y obtiene un enlace de un solo uso para que cree su contraseña. Las pantallas del personal y las del
  paciente están separadas (`web/acceso.py`).
- **Perfil del odontólogo y reseñas** (app `perfiles`, módulo `perfil_resenas`):
  - El CV se publica solo si la clínica tiene el módulo, el administrador lo activa (para la clínica y para ese odontólogo)
    y el odontólogo lo acepta. "Especialista en…" solo aparece con RNE.
  - Las reseñas se escriben solo desde la web del paciente, de citas atendidas en los últimos 30 días, una por cita. Se
    publican solas salvo que el filtro automático detecte datos personales, enlaces o insultos, o que el paciente no autorice.
  - Moderan la clínica (`/resenas/`) y la plataforma (admin de Django → "Moderaciones de reseñas" → Agregar), solo con
    motivos de una lista cerrada; queda registro. Lo que oculta la plataforma solo lo restituye la plataforma. El admin de
    Django muestra por clínica cuántas reseñas negativas ocultó en 30 días.
  - Página pública `/c/<slug>/` con promedio a partir de 5 reseñas y botón "Reportar".

Pendiente: envío real de enlaces y avisos por correo o WhatsApp (hoy el enlace se copia a mano), inicio de sesión con
Google (solo correos invitados), crear citas desde la web, PostgreSQL con seguridad por fila, despliegue en Render.
