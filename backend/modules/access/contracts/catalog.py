"""Catálogo cerrado de M08: describe capacidades, no las concede.

La delegación sigue DR-E01: solo una concesión raíz delega y el receptor no subdelega.
"""

from types import MappingProxyType

from modules.access.contracts.bootstrap import CAPABILITIES as GOVERNMENT

DELEGABLE = frozenset(
    {
        "academics.verification.review",
        "academics.researcher.request",
        "academics.researcher.award",
        "publications.highlight",
    }
)
# Acciones ordinarias que una medida puede restringir; no son facultades concedibles.
CONTENT = MappingProxyType(
    {
        "opportunities.publish": "Publicar oportunidades",
        "opportunities.update": "Editar oportunidades",
        "opportunities.close": "Cerrar oportunidades",
        "opportunities.extend": "Extender oportunidades",
        "opportunities.reactivate": "Reactivar oportunidades",
        "publications.publish": "Publicar novedades y eventos",
        "publications.mutate": "Editar o retirar novedades y eventos",
        "moderation.report": "Reportar contenido",
        "directory.read": "Consultar la bolsa de perfiles",
    }
)
CATALOG = MappingProxyType({**GOVERNMENT, **CONTENT})
