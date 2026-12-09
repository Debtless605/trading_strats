# Motif RSI de Quentin : premiers résultats (4h, BTC + ETH)

Script : `research/rsi_pattern_study.py`. Données Binance 2018-03 → 2026-12.
Bougies fermées uniquement, achat à la clôture de la bougie de signal, frais 0,1 % par côté,
stop sous le plus bas du creux, 50 % du capital par paire, un trade à la fois par paire.

```bash
python research/rsi_pattern_study.py --tf 4h --mode repli --trough 35
python research/rsi_pattern_study.py --tf 4h --mode repli --trough 35 --start 2023-01-01   # période de test
```

## Règle d'entrée testée (`--mode repli`)
1. RSI(14) clôture sous 35 (le creux) ;
2. le RSI revient clôturer à 50 ou plus ;
3. il fait un petit creux qui reste entre 45 et 55, puis repart : achat à la clôture de cette bougie.

Le détecteur retrouve 6 des 7 exemples 4h de Quentin, à une bougie près (pas celui du 8 août 2024,
où le RSI traverse 50 sans petit creux).

## Ce qui ressort
- **Filtre EMA 200 indispensable** : sous l'EMA 200, presque toutes les sorties perdent.
- **Meilleure sortie, stable sur les deux périodes** : vendre quand le RSI repasse sous 50,
  mais seulement après être monté au-dessus de 60 (`RSI < 50 (après >60)`).

| Période | Buy & hold 50/50 | Stratégie (au-dessus EMA 200, sortie RSI<50 après >60) | Pire baisse |
|---|---|---|---|
| 2018-03 → 2022 (calage) | +50 % | +126 % | -36 % |
| 2023 → 2026-12 (test) | +113 % | +51 % | -22 % |

Lecture : en marché baissier ou en range, la stratégie bat largement le buy & hold avec moins de
risque ; en marché haussier, elle gagne moins que garder ses coins, mais avec une baisse maximale
bien plus faible. Ce sont des chiffres d'étude (sans glissement de prix), pas encore un backtest Freqtrade.
