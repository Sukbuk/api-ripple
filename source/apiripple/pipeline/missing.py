"""Missing-document confirmation (ARC-INV-5).

A page is archived only after two healthy, complete discoveries in a row both lack it:

1. the first healthy discovery without it sets ``missing_since_run`` (flagged, nothing moves);
2. the next healthy discovery that still lacks it confirms it, and the sink may archive it;
3. any discovery that sees it again clears the flag;
4. a discovery that is not healthy (a TOC failed, or only part of the source was read) clears
   every flag, so confirmation starts over. A 304 or a fetch failure is never evidence of removal.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MissingDecision:
    flag: list[str] = field(default_factory=list)
    clear: list[str] = field(default_factory=list)
    confirmed: set[str] = field(default_factory=set)
    clear_all: bool = False


def decide_missing(
    known: dict[str, int | None],
    discovered: set[str],
    run_id: int,
    *,
    healthy: bool,
    complete: bool = True,
) -> MissingDecision:
    """``known`` maps each live page of the source to its ``missing_since_run``.

    ``healthy`` means every target was read; ``complete`` means the whole source was in scope.
    A partial scope proves nothing either way, so it changes nothing.
    """
    decision = MissingDecision()
    if not complete:
        return decision
    if not healthy:
        decision.clear_all = True
        return decision
    for page_id, since in known.items():
        if page_id in discovered:
            if since is not None:
                decision.clear.append(page_id)
        elif since is None:
            decision.flag.append(page_id)
        elif since < run_id:
            decision.confirmed.add(page_id)
    return decision
