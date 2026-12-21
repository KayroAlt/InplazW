from django.db import transaction

from ..models import (
    ContactoComercial,
    CuentaComercial,
    SecuenciaCuentaComercial,
    UbicacionCuentaComercial,
)


@transaction.atomic
def crear_cuenta_comercial(data):
    cuenta = CuentaComercial.objects.create(**data)
    return cuenta


@transaction.atomic
def crear_cuenta_crm_completa(cuenta_data, contactos_data, ubicaciones_data, usuario):
    """Create one CRM account and its initial people and delivery sites atomically."""
    cuenta_data = {**cuenta_data, "usuario": usuario}
    cuenta = crear_cuenta_comercial(cuenta_data)

    contactos = [
        ContactoComercial.objects.create(cuenta_comercial=cuenta, **datos)
        for datos in contactos_data
    ]
    ubicaciones = [
        UbicacionCuentaComercial.objects.create(cuenta_comercial=cuenta, **datos)
        for datos in ubicaciones_data
    ]
    return {"cuenta": cuenta, "contactos": contactos, "ubicaciones": ubicaciones}
