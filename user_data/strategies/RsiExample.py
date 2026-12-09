"""
Stratégie RSI d'EXEMPLE, minimale.

Son seul but : prouver que la chaîne Freqtrade (données -> stratégie -> backtest)
fonctionne. Ce n'est PAS une stratégie de trading à utiliser : aucun paramètre
n'a été optimisé et elle n'a aucune prétention de rentabilité.

Règles :
- entrée (achat) quand le RSI(14) repasse au-dessus de 30 (sortie de survente) ;
- sortie (vente) quand le RSI(14) repasse au-dessus de 70 (entrée en surachat) ;
- stop-loss de sécurité à -10 %.
"""

from pandas import DataFrame
import talib.abstract as ta

from freqtrade.strategy import IStrategy
from freqtrade.vendor.qtpylib import indicators as qtpylib


class RsiExample(IStrategy):
    INTERFACE_VERSION = 3

    # Unité de temps par défaut ; surchargeable avec --timeframe 1h / 4h / 1d.
    timeframe = "4h"
    can_short = False

    # Pas de prise de profit automatique par paliers : seule la règle RSI sort.
    minimal_roi = {"0": 100}
    stoploss = -0.10
    trailing_stop = False

    process_only_new_candles = True
    use_exit_signal = True
    exit_profit_only = False

    rsi_period = 14
    rsi_buy = 30
    rsi_sell = 70

    # Bougies nécessaires avant le premier signal fiable.
    startup_candle_count: int = 30

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=self.rsi_period)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            qtpylib.crossed_above(dataframe["rsi"], self.rsi_buy)
            & (dataframe["volume"] > 0),
            "enter_long",
        ] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            qtpylib.crossed_above(dataframe["rsi"], self.rsi_sell)
            & (dataframe["volume"] > 0),
            "exit_long",
        ] = 1
        return dataframe
