# a_users/services/return_bonus.py
from decimal import Decimal, ROUND_HALF_UP
from a_users.services.caring_bonus import caring_bonus_table  # from previous answer

TWO_DP = Decimal("0.01")
CR_HOLD_RATE = Decimal("0.25")
CR_PAY_RATE = Decimal("0.75")
CR_RATE = Decimal("0.02")


def _q(v: Decimal) -> Decimal:
    return v.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def return_bonus_table(root_user_id):
    """
    For each direct referral r of root_user_id:
      - compute r's Caring Bonus over 10 gens
      - row contribution = r's net CR (75% of gross)
    Returns rows + totals, mirroring the DFI RT table.
    """
    from a_users.models import Member  # adjust import

    direct = list(Member.objects.filter(referrer_id=root_user_id))

    rows = []
    tot_gross = Decimal("0")
    tot_saved = Decimal("0")
    tot_net = Decimal("0")

    for ref in direct:
        cr = caring_bonus_table(ref.user_id)["totals"]
        gross = _q(Decimal(str(cr["gross"])))
        saved = _q(Decimal(str(cr["saved"])))
        net = _q(Decimal(str(cr["paid"])))   # 75%

        rows.append({
            "user_id": ref.user_id,
            "name": getattr(ref, "name", "") or "",
            "gross": gross,
            "saved": saved,
            "net": net,
        })

        tot_gross += gross
        tot_saved += saved
        tot_net += net

    return {
        "rows": rows,
        "totals": {
            "count": len(rows),
            "gross": _q(tot_gross),
            "saved": _q(tot_saved),
            "net": _q(tot_net),      # ← RT(A)
        },
        "return_bonus": _q(tot_net),
    }