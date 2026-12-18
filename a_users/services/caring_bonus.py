# a_users/services/caring_bonus.py
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

CR_RATE = Decimal("0.02")        # 2% of POL
CR_HOLD_RATE = Decimal("0.25")   # 25% saved
CR_PAY_RATE = Decimal("0.75")    # 75% paid
CR_MAX_GEN = 10
DEV_FEE_RATE = Decimal("0.05")   # system-wide 5% note (not in CR table)

TWO_DP = Decimal("0.01")


def _q(v: Decimal) -> Decimal:
    return v.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def get_generations(root_user_id, max_gen=CR_MAX_GEN):
    """BFS down the referral tree. Returns {gen: [Member, ...]}."""
    from a_users.models import Member  # adjust import

    gens = defaultdict(list)
    frontier = [root_user_id]
    visited = {root_user_id}

    for gen in range(1, max_gen + 1):
        if not frontier:
            break
        members = [
            m for m in Member.objects.filter(referrer_id__in=frontier)
            if m.user_id not in visited
        ]
        if not members:
            break
        gens[gen] = members
        visited.update(m.user_id for m in members)
        frontier = [m.user_id for m in members]

    return gens


def caring_bonus_table(root_user_id, max_gen=CR_MAX_GEN):
    """
    Returns:
      generations: list of dicts {gen, count, gross, saved, paid}
      totals:      {count, gross, saved, paid}
    """
    gens = get_generations(root_user_id, max_gen)

    rows = []
    tot_count = 0
    tot_gross = Decimal("0")
    tot_saved = Decimal("0")
    tot_paid = Decimal("0")

    for gen in range(1, max_gen + 1):
        members = gens.get(gen, [])
        if not members:
            continue

        pol_sum = sum(
            (Decimal(str(getattr(m, "pol", 0) or 0)) for m in members),
            Decimal("0"),
        )
        gross = _q(pol_sum * CR_RATE)
        saved = _q(gross * CR_HOLD_RATE)
        paid = _q(gross * CR_PAY_RATE)

        rows.append({
            "gen": gen,
            "count": len(members),
            "gross": gross,
            "saved": saved,
            "paid": paid,
        })

        tot_count += len(members)
        tot_gross += gross
        tot_saved += saved
        tot_paid += paid

    return {
        "generations": rows,
        "totals": {
            "count": tot_count,
            "gross": _q(tot_gross),
            "saved": _q(tot_saved),
            "paid": _q(tot_paid),
        },
    }