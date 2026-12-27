"""Búsqueda textual sin distinguir mayúsculas ni tildes; sin datos ni modelos propios."""

from django.db.models import Func, TextField, Value

SOURCE = "áàäâãéèëêíìïîóòöôõúùüûñç"
TARGET = "aaaaaeeeeiiiiooooouuuunc"


class Fold(Func):
    """lower() y translate() nativos: no requiere extensiones de PostgreSQL."""

    template = "translate(lower(%(expressions)s), '" + SOURCE + "', '" + TARGET + "')"
    output_field = TextField()


def fold(text):
    return text.lower().translate(str.maketrans(SOURCE, TARGET))


def pattern(text):
    return Value(fold(text.strip()))
