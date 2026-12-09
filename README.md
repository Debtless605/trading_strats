# trading_strats

Base de backtest (test d'une stratégie sur des données passées) pour des stratégies
crypto basées sur le RSI (Relative Strength Index, indicateur de momentum entre 0 et 100),
sur les unités de temps 1h, 4h et 1d.

Outil : [Freqtrade](https://www.freqtrade.io) (open source, gratuit), données historiques
Binance gratuites. Les données téléchargées restent hors de git (`user_data/data/`).

## Contenu

| Fichier | Rôle |
|---|---|
| `user_data/config.json` | Config de backtest : Binance spot, BTC/USDT et ETH/USDT, portefeuille fictif de 1000 USDT, 2 positions max. Aucune clé API. |
| `user_data/strategies/RsiExample.py` | Stratégie d'**exemple** minimale (achat quand le RSI(14) repasse au-dessus de 30, vente quand il passe au-dessus de 70). Sert uniquement à vérifier que la chaîne marche, pas à trader. |
| `requirements.txt` | Version de Freqtrade figée. |

## Installation (une fois)

Python 3.11 ou plus récent est requis.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Télécharger les données

BTC/USDT et ETH/USDT, en 1h, 4h et 1d, depuis le 1er janvier 2018 :

```bash
freqtrade download-data -c user_data/config.json --userdir user_data \
  --timeframes 1h 4h 1d --timerange 20180101-
```

Relancer la même commande plus tard ne télécharge que les bougies manquantes.

Vérifier ce qui est disponible (plages de dates et nombre de bougies) :

```bash
freqtrade list-data -c user_data/config.json --userdir user_data --show-timerange
```

## Lancer un backtest

```bash
freqtrade backtesting -c user_data/config.json --userdir user_data \
  -s RsiExample --timeframe 4h --timerange 20200101-
```

Changer `--timeframe` (`1h`, `4h`, `1d`) et `--timerange` (format `AAAAMMJJ-AAAAMMJJ`)
selon le test voulu. Les résultats détaillés sont écrits dans `user_data/backtest_results/`.

Pour un graphique interactif des trades (fichier HTML dans `user_data/plot/`) :

```bash
pip install "freqtrade[plot]"
freqtrade plot-dataframe -c user_data/config.json --userdir user_data \
  -s RsiExample --timeframe 4h --indicators2 rsi
```

## Ajouter une stratégie

Copier `user_data/strategies/RsiExample.py` sous un nouveau nom (fichier et nom de classe),
modifier les règles dans `populate_entry_trend` / `populate_exit_trend`, puis lancer le
backtest avec `-s NomDeLaClasse`.

## À savoir

- Le backtest a besoin d'accéder à l'API publique de Binance (liste des marchés et frais),
  même hors téléchargement. Pas besoin de compte ni de clé. Si un bloqueur DNS
  (Pi-hole, AdGuard Home…) filtre le réseau, autoriser `api.binance.com` et `data.binance.vision`.
- Avec une période sans date de fin (`20200101-`), Freqtrade affiche
  « Backtest result caching disabled » : c'est sans conséquence.
- Un bon résultat en backtest ne garantit rien en réel : attention au surapprentissage
  (régler les paramètres jusqu'à coller au passé).
