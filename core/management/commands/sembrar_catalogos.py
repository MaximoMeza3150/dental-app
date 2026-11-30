from django.core.management.base import BaseCommand

from clinico.models import Condicion
from core.models import Modulo, Pais, Plan, PlanModulo

MODULOS = {
    'agenda': 'Agenda y citas', 'pacientes': 'Pacientes', 'historia': 'Historia clínica',
    'odontograma': 'Odontograma', 'presupuestos': 'Presupuestos', 'cobros': 'Cobros y caja',
    'whatsapp': 'Recordatorios por WhatsApp', 'ortodoncia': 'Ortodoncia con cuotas',
    'facturacion': 'Facturación SUNAT', 'inventario': 'Inventario', 'mini_web': 'Mini-web con QR',
    'perfil_resenas': 'Perfil del odontólogo y reseñas',
}
BASICOS = ['agenda', 'pacientes', 'historia', 'odontograma', 'presupuestos']
PLANES = {
    'Gratis': (0, 1, BASICOS[:3]),
    'Consultorio': (59, 2, BASICOS + ['cobros', 'whatsapp']),
    'Clínica': (119, 5, BASICOS + ['cobros', 'whatsapp', 'ortodoncia', 'facturacion', 'mini_web', 'perfil_resenas']),
    'Red': (199, 50, list(MODULOS)),
}
CONDICIONES = {
    'caries': 'Caries', 'obturado': 'Obturado', 'ausente': 'Ausente', 'corona': 'Corona',
    'endodoncia': 'Endodoncia', 'implante': 'Implante', 'fractura': 'Fractura',
}


class Command(BaseCommand):
    help = 'Crea o actualiza países, módulos, planes y condiciones del odontograma.'

    def handle(self, *args, **opts):
        Pais.objects.update_or_create(iso='PE', defaults={'nombre': 'Perú'})
        for codigo, nombre in MODULOS.items():
            Modulo.objects.update_or_create(codigo=codigo, defaults={'nombre': nombre})
        for nombre, (precio, maxp, mods) in PLANES.items():
            plan, _ = Plan.objects.update_or_create(
                nombre=nombre, defaults={'precio_mensual': precio, 'max_profesionales': maxp})
            plan.planmodulo_set.exclude(modulo__codigo__in=mods).delete()
            for m in mods:
                PlanModulo.objects.get_or_create(plan=plan, modulo=Modulo.objects.get(codigo=m))
        for codigo, nombre in CONDICIONES.items():
            Condicion.objects.update_or_create(codigo=codigo, defaults={'nombre': nombre})
        self.stdout.write(self.style.SUCCESS('Catálogos listos.'))
