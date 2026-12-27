"""Ventana de resultados común a los selectores propietarios."""

from dataclasses import dataclass, field

from core.problems import invalid


@dataclass(frozen=True, slots=True)
class Page:
    count: int
    page: int
    page_size: int
    results: tuple = field(repr=False)


def paginate(*, count, page, page_size, fetch):
    """`fetch(desde, hasta)` se invoca una sola vez y solo para una página existente."""
    if type(page) is not int or page < 1 or type(page_size) is not int or not 1 <= page_size <= 100:
        raise invalid("page", "invalid", "La página solicitada no es válida.")
    start = (page - 1) * page_size
    if page > 1 and start >= count:
        raise invalid("page", "out_of_range", "La página solicitada está fuera de rango.")
    return Page(count, page, page_size, tuple(fetch(start, start + page_size)) if count else ())
