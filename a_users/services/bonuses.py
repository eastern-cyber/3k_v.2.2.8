# a_users/services/bonuses.py
"""
Bonus service for PR / CR / RT.

Data source: secondary DB `users` table (raw cursor), same as user_detail_view.
Each member's POL is derived from their `plan_a` JSONB via _extract_pol_values.

Pipeline for every channel:
    POL -> rate -> gross -> 25% saved -> 75% net
"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.db import connections, OperationalError, ProgrammingError

# ── Shared constants ──
TWO_DP = Decimal("0.01")
HOLD_RATE = Decimal("0.25")   # universal 25% hold
PAY_RATE  = Decimal("0.75")

PR_BONUS_RATE = Decimal("0.40")   # PR Bonus  = 40% of Direct PR POL
CR_RATE       = Decimal("0.02")   # Caring    = 2%  of POL, gens 1..10
CR_MAX_GEN    = 10
RT_RATE       = Decimal("1.00")   # Return    = 100% of Direct PR's gross CR

DEV_FEE_RATE  = Decimal("0.05")   # system-wide note only

ZERO = Decimal("0")


def q(v) -> Decimal:
    return Decimal(str(v)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def split_hold(gross) -> tuple[Decimal, Decimal, Decimal]:
    gross = q(gross)
    return gross, q(gross * HOLD_RATE), q(gross * PAY_RATE)


def _secondary_alias() -> str:
    if "secondary" not in settings.DATABASES:
        raise RuntimeError(
            "Secondary database alias 'secondary' is not configured. "
            "Check SECONDARY_DATABASE_URL in the environment."
        )
    return "secondary"


# ── Reuse the plan_a POL extractor from views.py ──
# Import lazily to avoid circular import if views imports services.
def _extract_pol_values(plan_a):
    from a_users.views import _extract_pol_values as _extract
    return _extract(plan_a)


def _pol_for_user_id(cur, user_id: str) -> Decimal:
    """Fetch one user's plan_a and return summed POL as Decimal."""
    cur.execute(
        "SELECT plan_a FROM users WHERE LOWER(user_id) = LOWER(%s) LIMIT 1",
        [user_id],
    )
    row = cur.fetchone()
    if not row:
        return ZERO
    return sum((Decimal(str(v)) for v in _extract_pol_values(row[0])), ZERO)


def _direct_referrals(cur, user_id: str):
    """Return list of dicts {user_id, name, email, created_at, plan_a}."""
    cur.execute(
        """
        SELECT user_id, name, email, created_at, plan_a
        FROM users
        WHERE LOWER(referrer_id) = LOWER(%s)
        ORDER BY created_at DESC
        """,
        [user_id],
    )
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _generations(cur, root_user_id: str, max_gen: int = CR_MAX_GEN):
    """
    BFS down the referral tree using raw cursor.
    Returns {gen: [ {user_id, plan_a, pol, ...}, ... ]}.
    """
    gens = defaultdict(list)
    frontier = [root_user_id]
    visited = {root_user_id.lower()}

    for gen in range(1, max_gen + 1):
        if not frontier:
            break
        placeholders = ",".join(["LOWER(%s)"] * len(frontier))
        cur.execute(
            f"""
            SELECT user_id, name, email, created_at, plan_a
            FROM users
            WHERE LOWER(referrer_id) IN ({placeholders})
            """,
            frontier,
        )
        cols = [c[0] for c in cur.description]
        members = []
        for r in cur.fetchall():
            d = dict(zip(cols, r))
            uid = (d.get("user_id") or "").lower()
            if uid in visited:
                continue
            visited.add(uid)
            pol = sum((Decimal(str(v)) for v in _extract_pol_values(d.get("plan_a"))), ZERO)
            d["pol"] = pol
            members.append(d)
        if not members:
            break
        gens[gen] = members
        frontier = [m["user_id"] for m in members]

    return gens


# ── PR BONUS ──
def pr_bonus_block(cur, root_user_id):
    direct = _direct_referrals(cur, root_user_id)
    rows = []
    tot_gross = Decimal("0")
    tot_pol = Decimal("0")

    for ref in direct:
        pol = sum(
            (Decimal(str(v)) for v in _extract_pol_values(ref.get("plan_a"))),
            Decimal("0"),
        )
        gross, saved, net = split_hold(pol * PR_BONUS_RATE)
        rows.append({
            "user_id": ref["user_id"],
            "name": ref.get("name") or "",
            "pol": q(pol),
            "gross": gross, "saved": saved, "net": net,
        })
        tot_gross += gross
        tot_pol += pol

    g, s, n = split_hold(tot_gross)
    return {
        "rows": rows,
        "count": len(rows),
        "total_pol": q(tot_pol),
        "gross": g, "saved": s, "net": n,
    }


# ── CARING BONUS (CR) ──
def caring_bonus_block(cur, root_user_id: str, max_gen: int = CR_MAX_GEN):
    gens = _generations(cur, root_user_id, max_gen)
    rows = []
    tot_count = 0
    tot_gross = ZERO

    for gen in range(1, max_gen + 1):
        members = gens.get(gen, [])
        if not members:
            continue
        pol = sum((m["pol"] for m in members), ZERO)
        gross, saved, net = split_hold(pol * CR_RATE)
        rows.append({
            "gen": gen,
            "count": len(members),
            "pol": q(pol),
            "gross": gross, "saved": saved, "net": net,
        })
        tot_count += len(members)
        tot_gross += gross

    g, s, n = split_hold(tot_gross)
    return {"rows": rows,
            "totals": {"count": tot_count, "gross": g, "saved": s, "net": n}}


# ── RETURN BONUS (RT) ──
def return_bonus_block(cur, root_user_id: str, max_gen: int = CR_MAX_GEN):
    direct = _direct_referrals(cur, root_user_id)
    rows = []
    tot_gross = ZERO

    for ref in direct:
        # Each direct referral's gross CR (before 25%)
        ref_cr = caring_bonus_block(cur, ref["user_id"], max_gen)["totals"]["gross"]
        gross, saved, net = split_hold(ref_cr * RT_RATE)
        rows.append({
            "user_id": ref["user_id"],
            "name": ref.get("name") or "",
            "gross": gross, "saved": saved, "net": net,
        })
        tot_gross += gross

    g, s, n = split_hold(tot_gross)
    return {"rows": rows,
            "totals": {"count": len(rows), "gross": g, "saved": s, "net": n}}


# ── All three at once ──
def all_bonuses(cur, root_user_id):
    """
    Compute PR, CR, RT on an already-open cursor (secondary DB).
    Caller is responsible for connections[_secondary_alias()].cursor().
    """
    pr = pr_bonus_block(cur, root_user_id)
    cr = caring_bonus_block(cur, root_user_id)
    rt = return_bonus_block(cur, root_user_id)

    grand_gross = pr["gross"] + cr["totals"]["gross"] + rt["totals"]["gross"]
    gg, gs, gn = split_hold(grand_gross)
    return {
        "pr": pr, "cr": cr, "rt": rt,
        "grand": {"gross": gg, "saved": gs, "net": gn},
    }


def all_bonuses_for_user_id(root_user_id):
    """Convenience for shell/management commands. Opens the secondary cursor."""
    from django.db import connections
    alias = _secondary_alias()
    with connections[alias].cursor() as cur:
        return all_bonuses(cur, root_user_id)