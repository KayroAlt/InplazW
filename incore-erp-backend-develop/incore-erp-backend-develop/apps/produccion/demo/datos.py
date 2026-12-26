"""Datos inventados de la base de prueba. Los productos, las materias primas y las mezclas salen de los Excel."""
from __future__ import annotations

# nombre, apellido, usuario
EJECUTIVOS = [("Valeria", "Quiroga", "demo.valeria"), ("Marco", "Rivas", "demo.marco")]

# clave: (razón social, nombre comercial, departamento, ciudad, etapa CRM, contacto, cargo)
CLIENTES = {
    "andina": ("Distribuidora Andina Demo S.R.L.", "Andina Demo", "LP", "El Alto", "cliente", "Rosa Mamani", "Compras"),
    "trigal": ("Panificadora El Trigal Demo S.A.", "El Trigal Demo", "LP", "La Paz", "cliente", "Hugo Salvatierra", "Logística"),
    "valle": ("Avícola Valle Demo S.R.L.", "Valle Demo", "CB", "Cochabamba", "cliente", "Lidia Camacho", "Compras"),
    "frontera": ("Supermercados Frontera Demo S.A.", "Frontera Demo", "SC", "Santa Cruz", "cliente", "Iván Peredo", "Abastecimiento"),
    "farma": ("Farmacias Salud Demo S.R.L.", "Salud Demo", "LP", "La Paz", "cliente", "Carla Núñez", "Administración"),
    "textil": ("Textiles Illimani Demo S.R.L.", "Illimani Demo", "LP", "El Alto", "cliente", "Jorge Apaza", "Producción"),
    "lacteos": ("Lácteos Altura Demo S.A.", "Altura Demo", "OR", "Oruro", "cliente", "Nadia Flores", "Compras"),
    "agro": ("Agroinsumos Oriente Demo S.R.L.", "Oriente Demo", "SC", "Montero", "oportunidad", "Pedro Justiniano", "Gerencia"),
    "ferre": ("Ferretería Central Demo", "Central Demo", "CH", "Sucre", "oportunidad", "Mirtha Rocha", "Propietaria"),
    "dulces": ("Confitería La Dulce Demo", "La Dulce Demo", "TJ", "Tarija", "lead", "Óscar Vaca", "Compras"),
}

AREAS = ("Extrusión", "Flexografía", "Confección", "Refilado")

# código: (nombre, kg por hora). Todas aceptan PEBD, PEAD y PP.
EXTRUSORAS = {
    "EXT-01": ("Extrusora 1", 45), "EXT-02": ("Extrusora 2", 55), "EXT-03": ("Extrusora 3", 60),
    "EXT-04": ("Extrusora 4", 70), "EXT-05": ("Extrusora 5", 50), "EXT-06": ("Extrusora 6", 80),
}
# código: (nombre, colores máximos, metros por minuto)
IMPRESORAS = {"FLEX-01": ("Impresora flexográfica 1", 6, 120), "FLEX-02": ("Impresora flexográfica 2", 6, 90)}
REFILADORAS = {"REF-01": ("Refiladora 1", 100)}
# código: (nombre, bolsas por minuto)
CONFECCIONADORAS = {f"CONF-{n:02d}": (f"Confeccionadora {n}", 60 + 10 * n) for n in range(1, 9)}

# Productos que se crean a mano para los casos que el Excel no cubre: allí todo entra homologado.
# código: (nombre, tipo, material, color, micras, ancho, largo en cm o metros, colores, impresión)
PRODUCTOS_PROPIOS = {
    "DEMO-01": ("DEMO Bobina impresa PEBD 60x50x500", "bobina", "PEBD", "Cristal", 50, 60, 500, ["Azul", "Rojo"]),
    "DEMO-02": ("DEMO Bolsa impresa PEBD 35x50x60", "bolsa", "PEBD", "Blanco", 60, 35, 50, ["Verde"]),
    "DEMO-03": ("DEMO Bolsa sin impresión PEAD 40x60x30", "bolsa", "PEAD", "Blanco", 30, 40, 60, []),
    "DEMO-04": ("DEMO Bolsa gigante PEBD 260x200x80", "bolsa", "PEBD", "Cristal", 80, 260, 200, []),
}
HOMOLOGADOS_PROPIOS = {"DEMO-01": "990001"}

MOTIVO_FIN = "Se termina con menos del objetivo por el scrap de arranque."
