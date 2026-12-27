"""Búsqueda textual sin distinguir mayúsculas ni tildes; sin datos ni modelos propios."""

from django.db.models import Q

VARIANTS = {"a": "áàäâã", "e": "éèëê", "i": "íìïî", "o": "óòöôõ", "u": "úùüû", "n": "ñ", "c": "ç"}
CLASSES = {
    letter: f"[{base}{others}{base.upper()}{others.upper()}]"
    for base, others in VARIANTS.items()
    for letter in base + others
}


def pattern(text):
    """Texto literal para `~*`: ningún carácter de la persona actúa como operador."""
    # translate(lower()) da el mismo resultado, pero cuesta unas veinte veces más por fila.
    return "".join(
        CLASSES.get(letter)
        or (
            "\\" + letter if letter.isascii() and not letter.isalnum() and letter != "_" else letter
        )
        for letter in text.strip().lower()
    )


def matches(text, *fields):
    """Coincidencia parcial en cualquiera de los campos indicados."""
    expression = pattern(text)
    condition = Q()
    for field in fields:
        condition |= Q(**{f"{field}__iregex": expression})
    return condition
