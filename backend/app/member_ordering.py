from sqlalchemy import case, func

from .models import Member


POSITION_HIERARCHY = (
    "President",
    "Club Executive Director (CED)",
    "Vice President",
    "Secretary",
    "Treasurer",
    "Executive Head",
    "Program Incharge",
    "Coordinator",
    "IT Head",
    "Content Creator",
    "Communication Incharge",
    "Advisor",
)

_POSITION_RANKS = {position.casefold(): rank for rank, position in enumerate(POSITION_HIERARCHY)}
_POSITION_RANKS.update({
    "ced": 1,
    "club executive director": 1,
})


def member_ordering(*, include_year: bool = False):
    normalized_position = func.lower(func.trim(Member.position))
    rank = case(_POSITION_RANKS, value=normalized_position, else_=len(POSITION_HIERARCHY))
    fallback_position = case((rank == len(POSITION_HIERARCHY), normalized_position), else_="")
    ordering = [rank, fallback_position]
    if include_year:
        ordering.append(Member.bs_year.desc())
    ordering.extend((Member.sort_order, func.lower(Member.full_name), Member.slug))
    return tuple(ordering)