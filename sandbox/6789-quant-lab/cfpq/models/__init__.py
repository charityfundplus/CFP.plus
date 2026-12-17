"""Sổ đăng ký 10 module. Mỗi module độc lập, cùng giao diện run(params, seed) -> envelope."""

from . import (almgren_chriss, avellaneda_stoikov, bayes, garch, hawkes, hmm, kalman, kyle, mc_es, ofi)

REGISTRY = {
    "mc_es": mc_es,
    "garch": garch,
    "hmm": hmm,
    "hawkes": hawkes,
    "bayes": bayes,
    "kalman": kalman,
    "kyle": kyle,
    "ofi": ofi,
    "avellaneda_stoikov": avellaneda_stoikov,
    "almgren_chriss": almgren_chriss,
}

TITLES = {
    "mc_es": "Monte Carlo VaR / Expected Shortfall",
    "garch": "GARCH(1,1)",
    "hmm": "Hidden Markov Model (Gauss)",
    "hawkes": "Hawkes (nhân mũ)",
    "bayes": "Hồi quy Bayes Normal–Inverse-Gamma",
    "kalman": "Kalman Filter + RTS",
    "kyle": "Kyle (1985) một kỳ",
    "ofi": "Order Flow Imbalance (Cont–Kukanov–Stoikov)",
    "avellaneda_stoikov": "Avellaneda–Stoikov Market Making",
    "almgren_chriss": "Almgren–Chriss Optimal Execution",
}
