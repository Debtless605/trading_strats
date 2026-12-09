"""Étude du motif RSI de Quentin : détection des entrées et comparaison des sorties.

Motif (validé visuellement par Quentin, 14 exemples en 1D et 4h) :
  1. creux : le RSI(14) descend sous un seuil (30, 35 ou 40) ;
  2. retour : le RSI remonte vers 50 ;
  3. signal : le RSI fait un petit creux dans la zone autour de 50 puis repart à la hausse.
     On achète à la CLÔTURE de la bougie qui repart (bougies fermées uniquement, pas de repeinture).

Deux formes du signal :
  - "retour"  : le creux près de 50 arrive avant que le RSI ait vraiment dépassé 50 ;
  - "repli"   : le RSI est d'abord monté nettement au-dessus de 50 (≥ creux + 5 points),
                puis il revient se poser près de 50 ("propre").

Pour chaque signal, on compare plusieurs règles de sortie sur les mêmes trades.
Stop commun à toutes les sorties : plus bas atteint pendant le creux du RSI.
Un seul trade à la fois par paire, 100 % du capital, frais 0,1 % par côté.

Usage :
  python research/rsi_pattern_study.py --data user_data/data/binance --tf 4h
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

FEE = 0.001  # 0,1 % par côté (Binance spot sans réduction)


# ----------------------------------------------------------------------------- indicateurs
def rsi_wilder(close: pd.Series, period: int = 14) -> pd.Series:
    """RSI de Wilder, identique à celui de TradingView."""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["close"].shift()
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def load(data_dir: Path, pair: str, tf: str) -> pd.DataFrame:
    df = pd.read_feather(data_dir / f"{pair}-{tf}.feather")
    df = df.set_index("date").sort_index()
    df["rsi"] = rsi_wilder(df["close"])
    for n in (20, 50, 200):
        df[f"ema{n}"] = ema(df["close"], n)
    df["atr"] = atr(df)
    return df


# ----------------------------------------------------------------------------- détection
@dataclass
class Signal:
    i: int  # index de la bougie de signal (entrée à sa clôture)
    trough_rsi: float
    trough_low: float  # plus bas du prix pendant le creux -> stop
    dip_rsi: float  # creux du RSI près de 50
    pre_max: float  # plus haut du RSI entre le creux et le petit creux
    form: str  # "repli" ou "croisement"


def detect(df: pd.DataFrame, trough_th: float = 35, mode: str = "repli",
           zone=(45.0, 55.0), max_wait: int = 60):
    """Machine à états sur bougies fermées. Ne regarde jamais le futur.

    mode "repli"      : après le creux, le RSI a déjà clôturé à 50 ou plus, puis il fait un
                        petit creux qui reste dans la zone (45-55), puis il repart à la hausse.
                        L'entrée se fait à la clôture de la bougie qui repart.
    mode "croisement" : première clôture du RSI au-dessus de 50 après le creux (forme "retour").
    """
    rsi = df["rsi"].to_numpy()
    low = df["low"].to_numpy()
    sigs: list[Signal] = []
    armed = False
    t_idx = t_rsi = t_low = None
    pre_max = -1.0
    for i in range(2, len(df)):
        r = rsi[i]
        if np.isnan(r):
            continue
        if r < trough_th:
            if not armed:
                armed, t_rsi, t_low = True, r, low[i]
            t_rsi = min(t_rsi, r)
            t_low = min(t_low, low[i])
            t_idx, pre_max = i, -1.0
            continue
        if not armed:
            continue
        t_low = min(t_low, low[i])
        if i - t_idx > max_wait:
            armed = False
            continue
        r1, r2 = rsi[i - 1], rsi[i - 2]
        if mode == "croisement":
            if r >= 50 > r1:
                sigs.append(Signal(i, t_rsi, t_low, r1, max(pre_max, r1), "croisement"))
                armed = False
                continue
        else:
            is_dip = r1 < r2 and r > r1 and zone[0] <= r1 <= zone[1]
            if is_dip and pre_max >= 50:
                sigs.append(Signal(i, t_rsi, t_low, r1, pre_max, "repli"))
                armed = False
                continue
        pre_max = max(pre_max, r1)
    return sigs


# ----------------------------------------------------------------------------- sorties
def make_exits():
    """Chaque sortie : fonction(df, entry_i, j, state) -> prix de sortie ou None.
    Évaluée à la clôture de la bougie j (bougies fermées)."""

    def rsi_below(th):
        def f(df, e, j, st):
            return df["close"].iat[j] if df["rsi"].iat[j] < th else None
        return f

    def rsi_70_back():
        def f(df, e, j, st):
            r = df["rsi"].iat[j]
            if r > 70:
                st["seen70"] = True
            if st.get("seen70") and r < 70:
                return df["close"].iat[j]
            return None
        return f

    def close_below_ema(n):
        def f(df, e, j, st):
            c = df["close"].iat[j]
            return c if c < df[f"ema{n}"].iat[j] else None
        return f

    def ema200_target_else(fallback):
        def f(df, e, j, st):
            if "below" not in st:
                st["below"] = df["close"].iat[e] < df["ema200"].iat[e]
            if st["below"] and df["high"].iat[j] >= df["ema200"].iat[j]:
                return max(df["ema200"].iat[j], df["open"].iat[j])
            return fallback(df, e, j, st)
        return f

    def trailing_pct(p):
        def f(df, e, j, st):
            st["hh"] = max(st.get("hh", df["close"].iat[e]), df["high"].iat[j])
            lvl = st["hh"] * (1 - p)
            if df["low"].iat[j] <= lvl:
                return min(lvl, df["open"].iat[j])
            return None
        return f

    def chandelier(k):
        def f(df, e, j, st):
            st["hh"] = max(st.get("hh", df["close"].iat[e]), df["high"].iat[j])
            lvl = st["hh"] - k * df["atr"].iat[j - 1]
            if df["low"].iat[j] <= lvl:
                return min(lvl, df["open"].iat[j])
            return None
        return f

    def take_profit(p):
        def f(df, e, j, st):
            tgt = df["close"].iat[e] * (1 + p)
            if df["high"].iat[j] >= tgt:
                return max(tgt, df["open"].iat[j])
            return None
        return f

    def time_exit(n):
        def f(df, e, j, st):
            return df["close"].iat[j] if j - e >= n else None
        return f

    def rsi_below_after(arm, th):
        """Sortie RSI < th, mais seulement après que le RSI a dépassé `arm`
        (sinon on sortirait dès la première hésitation autour de 50)."""
        def f(df, e, j, st):
            r = df["rsi"].iat[j]
            if r > arm:
                st["armed"] = True
            return df["close"].iat[j] if st.get("armed") and r < th else None
        return f

    def close_below_ema_after(n):
        """Clôture sous l'EMA n, seulement après une clôture au-dessus d'elle depuis l'entrée."""
        def f(df, e, j, st):
            c, m = df["close"].iat[j], df[f"ema{n}"].iat[j]
            if c > m:
                st["armed"] = True
            return c if st.get("armed") and c < m else None
        return f

    return {
        "RSI < 50 (après >60)": rsi_below_after(60, 50),
        "RSI < 50 (après >65)": rsi_below_after(65, 50),
        "RSI < 55 (après >65)": rsi_below_after(65, 55),
        "Clôture < EMA20 (après dessus)": close_below_ema_after(20),
        "Clôture < EMA50 (après dessus)": close_below_ema_after(50),
        "RSI < 50": rsi_below(50),
        "RSI < 45": rsi_below(45),
        "RSI > 70 puis < 70": rsi_70_back(),
        "Clôture < EMA20": close_below_ema(20),
        "Clôture < EMA50": close_below_ema(50),
        "EMA200 si entré dessous, sinon RSI<45": ema200_target_else(rsi_below(45)),
        "Stop suiveur 5 %": trailing_pct(0.05),
        "Stop suiveur 10 %": trailing_pct(0.10),
        "Stop suiveur 15 %": trailing_pct(0.15),
        "Chandelier 3×ATR": chandelier(3),
        "Objectif +5 %": take_profit(0.05),
        "Objectif +10 %": take_profit(0.10),
        "Objectif +20 %": take_profit(0.20),
        "Sortie après 30 bougies": time_exit(30),
    }


def run_exit(df, sigs, exit_fn, use_stop=True, max_bars=500):
    """Un seul trade à la fois : les signaux pendant un trade ouvert sont ignorés."""
    trades = []
    busy_until = -1
    for s in sigs:
        if s.i <= busy_until:
            continue
        e = s.i
        entry = df["close"].iat[e]
        st: dict = {}
        exit_px, exit_j, why = None, None, None
        for j in range(e + 1, min(e + max_bars, len(df))):
            if use_stop and df["low"].iat[j] <= s.trough_low:
                exit_px, exit_j, why = min(s.trough_low, df["open"].iat[j]), j, "stop"
                break
            px = exit_fn(df, e, j, st)
            if px is not None:
                exit_px, exit_j, why = px, j, "règle"
                break
        if exit_px is None:  # fin des données ou durée max
            exit_j = min(e + max_bars, len(df)) - 1
            exit_px, why = df["close"].iat[exit_j], "fin"
        ret = exit_px / entry * (1 - FEE) ** 2 - 1
        trades.append(
            dict(entry_time=df.index[e], exit_time=df.index[exit_j], entry=entry,
                 exit=exit_px, ret=ret, bars=exit_j - e, why=why, form=s.form,
                 below200=entry < df["ema200"].iat[e])
        )
        busy_until = exit_j
    return pd.DataFrame(trades)


def stats(tr: pd.DataFrame, pairs) -> dict:
    """Capital réparti 50/50 entre les paires, chaque moitié enchaîne ses propres trades."""
    if tr.empty:
        return dict(trades=0)
    finals, dds = [], []
    for p in pairs:
        r = tr.loc[tr["pair"] == p].sort_values("entry_time")["ret"]
        eq = (1 + r).cumprod() if len(r) else pd.Series([1.0])
        finals.append(eq.iloc[-1])
        dds.append((eq / eq.cummax() - 1).min() if len(r) else 0.0)
    return dict(
        trades=len(tr),
        gagnants=f"{(tr['ret'] > 0).mean():.0%}",
        moy=f"{tr['ret'].mean():+.2%}",
        total=f"{np.mean(finals) - 1:+.0%}",
        pire_baisse=f"{min(dds):.0%}",
        stops=f"{(tr['why'] == 'stop').mean():.0%}",
        durée_moy=f"{tr['bars'].mean():.0f}",
    )


def excursions(df, sigs, horizon):
    """Jusqu'où le prix monte (MFE) et descend (MAE) dans les `horizon` bougies après l'entrée."""
    rows = []
    for s in sigs:
        e = s.i
        entry = df["close"].iat[e]
        w = df.iloc[e + 1 : e + 1 + horizon]
        if w.empty:
            continue
        rows.append(dict(
            mfe=w["high"].max() / entry - 1,
            mae=w["low"].min() / entry - 1,
            bars_to_peak=int(np.argmax(w["high"].to_numpy())) + 1,
            stop_dist=s.trough_low / entry - 1,
            form=s.form,
            below200=entry < df["ema200"].iat[e],
        ))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="user_data/data/binance", type=Path)
    ap.add_argument("--tf", default="4h")
    ap.add_argument("--pairs", nargs="+", default=["BTC_USDT", "ETH_USDT"])
    ap.add_argument("--trough", type=float, default=35)
    ap.add_argument("--mode", default="repli", choices=["repli", "croisement"])
    ap.add_argument("--start", default="2018-03-01")
    ap.add_argument("--end", default=None, help="date de fin (exclue), ex. 2023-01-01")
    ap.add_argument("--out", type=Path, default=None, help="dossier pour les CSV")
    a = ap.parse_args()

    horizon = {"1h": 72, "4h": 60, "1d": 60}[a.tf]
    start = pd.Timestamp(a.start, tz="UTC")
    end = pd.Timestamp(a.end, tz="UTC") if a.end else None
    exits = make_exits()
    all_sig, all_exc, per_exit, bh = [], [], {k: [] for k in exits}, []
    for pair in a.pairs:
        df = load(a.data, pair, a.tf)
        if end is not None:
            df = df[df.index < end]
        sub = df[df.index >= start]
        bh.append(sub["close"].iat[-1] / sub["close"].iat[0])
        sigs = [s for s in detect(df, a.trough, a.mode) if df.index[s.i] >= start]
        for s in sigs:
            c = df["close"].iat[s.i]
            all_sig.append(dict(pair=pair, time=df.index[s.i], close=c,
                                rsi=round(df["rsi"].iat[s.i], 1), dip_rsi=round(s.dip_rsi, 1),
                                pre_max=round(s.pre_max, 1), trough_rsi=round(s.trough_rsi, 1),
                                stop=s.trough_low, stop_pct=f"{s.trough_low / c - 1:+.1%}",
                                vs_ema200="dessous" if c < df["ema200"].iat[s.i] else "dessus"))
        exc = excursions(df, sigs, horizon)
        exc["pair"] = pair
        all_exc.append(exc)
        for name, fn in exits.items():
            t = run_exit(df, sigs, fn)
            t["pair"] = pair
            per_exit[name].append(t)

    sig = pd.DataFrame(all_sig)
    exc = pd.concat(all_exc, ignore_index=True)
    print(f"\n=== {a.tf} | mode {a.mode} | creux RSI < {a.trough} | {a.start} → {a.end or 'fin'} | {len(sig)} signaux ===")
    print(sig.groupby(["pair", "vs_ema200"]).size().unstack(fill_value=0))
    print(f"Buy & hold 50/50 sur la période : {np.mean(bh) - 1:+.0%}")

    print(f"\n--- Excursions sur {horizon} bougies (médianes) ---")
    g = exc.groupby("below200")[["mfe", "mae", "bars_to_peak", "stop_dist"]].median()
    g.index = g.index.map({False: "dessus EMA200", True: "dessous EMA200"})
    print(g.to_string(formatters={"mfe": "{:+.1%}".format, "mae": "{:+.1%}".format,
                                  "stop_dist": "{:+.1%}".format, "bars_to_peak": "{:.0f}".format}))

    rows = []
    for name, lst in per_exit.items():
        t = pd.concat(lst, ignore_index=True)
        for scope, sub in [("tous", t), ("dessus EMA200", t[~t["below200"]]),
                           ("dessous EMA200", t[t["below200"]])]:
            rows.append(dict(sortie=name, filtre=scope, **stats(sub, a.pairs)))
    res = pd.DataFrame(rows)
    print("\n--- Comparaison des sorties (stop sous le creux, frais 0,1 %/côté, 50/50 BTC-ETH) ---")
    for scope in ["tous", "dessus EMA200", "dessous EMA200"]:
        print(f"\n[{scope}]")
        print(res[res["filtre"] == scope].drop(columns="filtre").to_string(index=False))

    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        tag = f"{a.tf}_{a.mode}_{int(a.trough)}"
        sig.to_csv(a.out / f"signaux_{tag}.csv", index=False)
        res.to_csv(a.out / f"sorties_{tag}.csv", index=False)


if __name__ == "__main__":
    main()
