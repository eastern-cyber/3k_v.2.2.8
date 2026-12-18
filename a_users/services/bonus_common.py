# a_users/services/bonus_common.py
from decimal import Decimal, ROUND_HALF_UP

TWO_DP = Decimal("0.01")

# Universal 25% hold applied to ALL bonus channels before payment
HOLD_RATE = Decimal("0.25")
PAY_RATE  = Decimal("0.75")

# Per-channel rates
PR_BONUS_RATE  = Decimal("0.40")   # PR Bonus  = 40% of Direct PR POL (gen 1 only)
CR_RATE        = Decimal("0.02")   # Caring    = 2%  of POL (gens 1..10)
CR_MAX_GEN     = 10
RT_RATE        = Decimal("1.00")   # Return    = 100% of Direct PR's gross CR

# System-wide development fee note (not part of 25/75 split)
DEV_FEE_RATE = Decimal("0.05")


def q(v) -> Decimal:
    return Decimal(str(v)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


def split_hold(gross: Decimal):
    """Given a gross amount, return (gross, saved_25%, net_75%)."""
    gross = q(gross)
    saved = q(gross * HOLD_RATE)
    net   = q(gross * PAY_RATE)
    return gross, saved, net