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


## Versión web (primer corte)

```bash
python manage.py migrate
python manage.py datos_demo          # clínica demo: país Perú, código 150421
python manage.py runserver
```

Abre http://127.0.0.1:8000/ → país + código `150421` → correo `dentista@demo.pe`, `recepcion@demo.pe` o `admin@demo.pe` (clave `demo1234`).

Qué hay: ingreso por código de clínica con límite de intentos, acceso solo por invitación (membresía activa), agenda semanal
(el dentista ve la suya; recepción y administración ven todas y filtran por dentista), pacientes, odontograma con tres vistas
por pieza y 5 superficies (`web/odontograma_svg.py`), presupuestos con plan de pago (prima, cuotas, cobro de cuotas).
Todo se filtra por la clínica de la sesión; las pruebas de aislamiento están en `web/tests.py`.

Pendiente: inicio de sesión con Google (solo correos ya invitados), panel del administrador para invitar usuarios (hoy se usa /admin/),
crear presupuestos y citas desde la web, PostgreSQL con seguridad por fila, despliegue en Render.
