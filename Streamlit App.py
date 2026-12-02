#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
لوحة ويب تفاعلية (Streamlit) لتحليل أخبار وأوضاع المعادن والفوركس للتداول اليومي والمضاربة
=========================================================================================
ملف مستقل بالكامل جاهز للرفع المباشر على GitHub والنشر المجاني عبر Streamlit Community Cloud.
"""

from __future__ import annotations

import datetime as dt
import html
import math
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf


# ==============================================================================
# 1. إعدادات الصفحة وتنسيق RTL للغة العربية
# ==============================================================================

st.set_page_config(
    page_title="تحليل الفوركس والمعادن اليومي",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      html, body, [class*="css"], .stApp {
        direction: rtl;
        text-align: right;
        font-family: "Segoe UI", Tahoma, Arial, sans-serif;
      }
      .stDataFrame, .stTable { direction: rtl; }
      div[data-testid="stMetricValue"] { direction: ltr; text-align: right; }
      .opp-card {
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 12px;
        color: #f1f5f9;
      }
      .opp-buy { border-right: 6px solid #10b981; }
      .opp-sell { border-right: 6px solid #ef4444; }
      .opp-title { font-size: 1.05rem; font-weight: 700; margin-bottom: 6px; }
      .opp-meta { font-size: 0.88rem; color: #cbd5e1; line-height: 1.7; }
      .badge-bull {
        background: rgba(16,185,129,0.22); color: #34d399;
        padding: 2px 10px; border-radius: 999px; font-weight: 700; font-size: 0.82rem;
      }
      .badge-bear {
        background: rgba(239,68,68,0.22); color: #f87171;
        padding: 2px 10px; border-radius: 999px; font-weight: 700; font-size: 0.82rem;
      }
      .chip-wrap { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# 2. الأصول المتابعة وقواميس تحليل الأخبار
# ==============================================================================

ASSETS_CONFIG: Dict[str, Dict[str, str]] = {
    "XAUUSD": {"ticker": "GC=F", "name": "الذهب / دولار", "category": "معادن", "base": "XAU", "quote": "USD"},
    "XAGUSD": {"ticker": "SI=F", "name": "الفضة / دولار", "category": "معادن", "base": "XAG", "quote": "USD"},
    "XPTUSD": {"ticker": "PL=F", "name": "البلاتين / دولار", "category": "معادن", "base": "XPT", "quote": "USD"},
    "XCUUSD": {"ticker": "HG=F", "name": "النحاس / دولار", "category": "معادن", "base": "XCU", "quote": "USD"},
    "DXY": {"ticker": "DX-Y.NYB", "name": "مؤشر الدولار الأمريكي", "category": "مؤشرات", "base": "USD", "quote": "BASKET"},
    "EURUSD": {"ticker": "EURUSD=X", "name": "يورو / دولار", "category": "أزواج رئيسية", "base": "EUR", "quote": "USD"},
    "GBPUSD": {"ticker": "GBPUSD=X", "name": "جنيه إسترليني / دولار", "category": "أزواج رئيسية", "base": "GBP", "quote": "USD"},
    "USDJPY": {"ticker": "USDJPY=X", "name": "دولار / ين ياباني", "category": "أزواج رئيسية", "base": "USD", "quote": "JPY"},
    "USDCHF": {"ticker": "USDCHF=X", "name": "دولار / فرنك سويسري", "category": "أزواج رئيسية", "base": "USD", "quote": "CHF"},
    "USDCAD": {"ticker": "USDCAD=X", "name": "دولار / دولار كندي", "category": "أزواج رئيسية", "base": "USD", "quote": "CAD"},
    "AUDUSD": {"ticker": "AUDUSD=X", "name": "دولار أسترالي / دولار", "category": "أزواج رئيسية", "base": "AUD", "quote": "USD"},
    "NZDUSD": {"ticker": "NZDUSD=X", "name": "دولار نيوزيلندي / دولار", "category": "أزواج رئيسية", "base": "NZD", "quote": "USD"},
    "EURJPY": {"ticker": "EURJPY=X", "name": "يورو / ين ياباني", "category": "أزواج تقاطعية", "base": "EUR", "quote": "JPY"},
    "GBPJPY": {"ticker": "GBPJPY=X", "name": "إسترليني / ين ياباني", "category": "أزواج تقاطعية", "base": "GBP", "quote": "JPY"},
    "EURGBP": {"ticker": "EURGBP=X", "name": "يورو / إسترليني", "category": "أزواج تقاطعية", "base": "EUR", "quote": "GBP"},
    "AUDJPY": {"ticker": "AUDJPY=X", "name": "أسترالي / ين ياباني", "category": "أزواج تقاطعية", "base": "AUD", "quote": "JPY"},
    "CADJPY": {"ticker": "CADJPY=X", "name": "كندي / ين ياباني", "category": "أزواج تقاطعية", "base": "CAD", "quote": "JPY"},
}

CURRENCY_NAMES_AR: Dict[str, str] = {
    "USD": "الدولار الأمريكي (USD)",
    "EUR": "اليورو (EUR)",
    "GBP": "الجنيه الإسترليني (GBP)",
    "JPY": "الين الياباني (JPY)",
    "CHF": "الفرنك السويسري (CHF)",
    "CAD": "الدولار الكندي (CAD)",
    "AUD": "الدولار الأسترالي (AUD)",
    "NZD": "الدولار النيوزيلندي (NZD)",
    "XAU": "الذهب (XAU)",
    "XAG": "الفضة (XAG)",
    "XPT": "البلاتين (XPT)",
    "XCU": "النحاس (XCU)",
}

RSS_FEEDS: List[Tuple[str, str]] = [
    ("FXStreet News", "https://www.fxstreet.com/rss/news"),
    ("FXStreet Analysis", "https://www.fxstreet.com/rss/analysis"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("Investing Forex", "https://www.investing.com/rss/news_1.rss"),
    ("Investing Commodities", "https://www.investing.com/rss/news_11.rss"),
    ("Kitco Gold News", "https://www.kitco.com/rss/category/commodities/gold"),
]

ENTITY_KEYWORDS: Dict[str, List[str]] = {
    "USD": ["usd", "dollar", "fed", "federal reserve", "powell", "fomc", "us cpi", "nfp", "nonfarm", "treasury", "us yields", "dxy", "greenback"],
    "EUR": ["eur", "euro", "ecb", "lagarde", "eurozone", "germany", "euro area"],
    "GBP": ["gbp", "pound", "sterling", "boe", "bank of england", "bailey", "uk cpi", "uk gdp", "britain"],
    "JPY": ["jpy", "yen", "boj", "bank of japan", "ueda", "tokyo cpi", "japan", "intervention"],
    "CHF": ["chf", "franc", "snb", "swiss", "switzerland"],
    "CAD": ["cad", "loonie", "boc", "bank of canada", "canada", "oil", "wti", "crude"],
    "AUD": ["aud", "aussie", "rba", "australia", "iron ore", "china stimulus"],
    "NZD": ["nzd", "kiwi", "rbnz", "new zealand"],
    "XAU": ["gold", "xau", "bullion", "precious metals", "safe haven", "safe-haven"],
    "XAG": ["silver", "xag", "precious metals"],
    "XPT": ["platinum", "xpt"],
    "XCU": ["copper", "xcu", "industrial metals"],
}

BULLISH_WORDS: Dict[str, float] = {
    "hawkish": 2.2, "rate hike": 2.5, "higher for longer": 2.0, "beats": 1.8,
    "stronger": 1.6, "surge": 2.0, "surges": 2.0, "rally": 1.8, "rallies": 1.8,
    "soars": 2.0, "jumps": 1.7, "climbs": 1.5, "gains": 1.4, "bullish": 2.0,
    "hotter": 1.7, "inflation rises": 1.8, "tightening": 1.8, "rebounds": 1.4,
    "record high": 2.2, "breakout": 1.8, "demand rises": 1.6, "safe-haven demand": 2.2,
    "geopolitical tension": 1.5, "robust": 1.5, "expands": 1.4, "advances": 1.3,
}

BEARISH_WORDS: Dict[str, float] = {
    "dovish": -2.2, "rate cut": -2.3, "cuts rates": -2.3, "misses": -1.8,
    "weaker": -1.6, "plunge": -2.2, "plunges": -2.2, "slumps": -2.0, "tumbles": -2.0,
    "drops": -1.6, "falls": -1.5, "declines": -1.4, "bearish": -2.0, "selloff": -2.0,
    "sell-off": -2.0, "cooler": -1.6, "inflation cools": -1.7, "easing": -1.6,
    "recession": -2.2, "contraction": -1.8, "slowdown": -1.6, "retreats": -1.3,
    "pressure": -1.2, "slides": -1.5, "sinks": -1.8, "weak data": -1.8,
}

RISK_OFF_WORDS = [
    "war", "escalation", "conflict", "tension", "sanctions", "crisis",
    "safe haven", "safe-haven", "flight to safety", "geopolitical", "panic",
]

HIGH_IMPACT_EVENTS = [
    "cpi", "nfp", "nonfarm", "fomc", "fed", "ecb", "boe", "boj", "gdp",
    "pmi", "pce", "interest rate", "rate decision", "powell", "lagarde", "inflation",
]


# ==============================================================================
# 3. هياكل البيانات ومحرك التحليل
# ==============================================================================

@dataclass
class NewsItem:
    source: str
    title: str
    summary: str
    published: str
    link: str
    entities: List[str] = field(default_factory=list)
    sentiment_score: float = 0.0
    sentiment_label: str = "محايد"
    impact_level: str = "متوسط"
    risk_tone: str = "متوازن"


@dataclass
class AssetAnalysis:
    symbol: str
    name: str
    category: str
    base: str
    quote: str
    price: float
    daily_change_pct: float
    rsi14: float
    atr14: float
    pivot: float
    r1: float
    s1: float
    tech_score: float
    news_score: float
    total_score: float
    daily_trend: str
    scalping_bias: str
    alignment: str
    volatility_note: str


@dataclass
class EntityStrength:
    code: str
    name: str
    tech_strength: float
    news_strength: float
    combined_strength: float
    status: str


def fmt_price(symbol: str, val: float) -> str:
    if "JPY" in symbol:
        return f"{val:.3f}"
    if symbol in ("XAUUSD", "XPTUSD", "DXY"):
        return f"{val:.2f}"
    if symbol in ("XAGUSD", "XCUUSD"):
        return f"{val:.3f}"
    return f"{val:.5f}"


def clean_html(raw_text: str) -> str:
    if not raw_text:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def analyze_news_item(source: str, title: str, summary: str, published: str, link: str) -> NewsItem:
    full_text = f"{title} {summary}".lower()
    entities = [code for code, kws in ENTITY_KEYWORDS.items() if any(kw in full_text for kw in kws)]

    score = sum(w for p, w in BULLISH_WORDS.items() if p in full_text)
    score += sum(w for p, w in BEARISH_WORDS.items() if p in full_text)

    is_risk_off = any(w in full_text for w in RISK_OFF_WORDS)
    risk_tone = "ملاذ آمن (تجنب مخاطرة)" if is_risk_off else "متوازن"
    if is_risk_off and any(sh in entities for sh in ("XAU", "JPY", "CHF")) and score < 0:
        score = abs(score) * 0.7

    if any(ev in full_text for ev in HIGH_IMPACT_EVENTS):
        impact_level = "مرتفع"
    elif abs(score) >= 2.0:
        impact_level = "متوسط-مرتفع"
    else:
        impact_level = "متوسط"

    label = "إيجابي" if score >= 1.2 else ("سلبي" if score <= -1.2 else "محايد")
    return NewsItem(
        source=source,
        title=title.strip(),
        summary=summary[:180].strip(),
        published=published[:22].strip(),
        link=link.strip(),
        entities=entities,
        sentiment_score=round(score, 2),
        sentiment_label=label,
        impact_level=impact_level,
        risk_tone=risk_tone,
    )


def fetch_rss_news(max_per_feed: int = 10, timeout: int = 8) -> List[NewsItem]:
    items: List[NewsItem] = []
    seen = set()
    headers = {"User-Agent": "Mozilla/5.0 ForexMetalsStreamlit/1.0"}

    for source_name, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                root = ET.fromstring(resp.read())
            entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
            count = 0
            for entry in entries:
                if count >= max_per_feed:
                    break
                title = clean_html(
                    entry.findtext("title")
                    or entry.findtext("{http://www.w3.org/2005/Atom}title")
                    or ""
                )
                if not title or title.lower() in seen:
                    continue
                seen.add(title.lower())
                desc = clean_html(
                    entry.findtext("description")
                    or entry.findtext("{http://www.w3.org/2005/Atom}summary")
                    or ""
                )
                pub = (
                    entry.findtext("pubDate")
                    or entry.findtext("{http://www.w3.org/2005/Atom}updated")
                    or ""
                )
                link_el = entry.find("link")
                link = (link_el.text or link_el.attrib.get("href", "")) if link_el is not None else ""
                item = analyze_news_item(source_name, title, desc, pub, link)
                if item.entities:
                    items.append(item)
                    count += 1
        except Exception:
            continue
    return items


def aggregate_entity_news(news_items: List[NewsItem]) -> Dict[str, float]:
    buckets: Dict[str, List[float]] = {k: [] for k in CURRENCY_NAMES_AR}
    for n in news_items:
        w = 1.4 if n.impact_level == "مرتفع" else 1.0
        for e in n.entities:
            if e in buckets:
                buckets[e].append(n.sentiment_score * w)

    scores: Dict[str, float] = {}
    for code, vals in buckets.items():
        scores[code] = round(math.tanh((sum(vals) / len(vals)) / 3.0) * 100.0, 1) if vals else 0.0

    usd = scores.get("USD", 0.0)
    for metal in ("XAU", "XAG"):
        scores[metal] = round(max(-100.0, min(100.0, scores[metal] - 0.25 * usd)), 1)
    return scores


def compute_indicators(df: pd.DataFrame) -> Dict[str, float]:
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)

    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi_val = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else 50.0

    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    macd_hist = float((macd - macd.ewm(span=9, adjust=False).mean()).iloc[-1])

    prev_close = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr14 = float(tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1])

    last_price = float(close.iloc[-1])
    prev_price = float(close.iloc[-2]) if len(close) >= 2 else last_price
    change_pct = ((last_price - prev_price) / prev_price * 100.0) if prev_price else 0.0

    lookback = min(len(df), 24)
    p_high = float(high.iloc[-lookback:].max())
    p_low = float(low.iloc[-lookback:].min())
    pivot = (p_high + p_low + last_price) / 3.0
    r1 = (2 * pivot) - p_low
    s1 = (2 * pivot) - p_high

    return {
        "price": last_price,
        "daily_change_pct": change_pct,
        "ema20": float(ema20.iloc[-1]),
        "ema50": float(ema50.iloc[-1]),
        "ema200": float(ema200.iloc[-1]),
        "rsi14": rsi_val,
        "macd_hist": macd_hist,
        "atr14": atr14,
        "atr_pct": (atr14 / last_price * 100.0) if last_price else 0.0,
        "pivot": pivot,
        "r1": r1,
        "s1": s1,
    }


def score_technicals(ind: Dict[str, float]) -> float:
    score = 0.0
    p = ind["price"]
    score += 15.0 if p > ind["ema20"] else -15.0
    score += 15.0 if ind["ema20"] > ind["ema50"] else -15.0
    score += 15.0 if p > ind["ema200"] else -15.0

    rsi = ind["rsi14"]
    if rsi >= 60:
        score += 20.0 if rsi < 75 else 10.0
    elif rsi > 52:
        score += 12.0
    elif rsi <= 40:
        score -= 20.0 if rsi > 25 else 10.0
    elif rsi < 48:
        score -= 12.0

    score += 15.0 if ind["macd_hist"] > 0 else -15.0
    score += 15.0 if p > ind["pivot"] else -15.0
    return round(max(-100.0, min(100.0, score)), 1)


def classify_asset(tech: float, news: float, rsi: float, atr_pct: float, category: str) -> Tuple[str, str, str, str]:
    total = 0.65 * tech + 0.35 * news
    if total >= 45:
        trend = "صاعد قوي"
    elif total >= 18:
        trend = "صاعد"
    elif total <= -45:
        trend = "هابط قوي"
    elif total <= -18:
        trend = "هابط"
    else:
        trend = "عرضي / محايد"

    if tech > 15 and news > 10:
        align = "توافق شرائي قوي"
    elif tech < -15 and news < -10:
        align = "توافق بيعي قوي"
    elif abs(news) <= 10:
        align = "قيادة فنية (أخبار محايدة)"
    elif (tech > 15 and news < -10) or (tech < -15 and news > 10):
        align = "تعارض (حذر)"
    else:
        align = "إشارات مختلطة"

    if total >= 40:
        scalp = "شراء مع التصحيح (تشبع RSI)" if rsi >= 72 else "شراء مع الزخم / التصحيح"
    elif total >= 18:
        scalp = "أفضلية للشراء من الدعوم"
    elif total <= -40:
        scalp = "بيع مع الارتداد (تشبع RSI)" if rsi <= 28 else "بيع مع الزخم / الارتداد"
    elif total <= -18:
        scalp = "أفضلية للبيع من المقاومات"
    else:
        scalp = "انتظار كسر / نطاق عرضي"

    hi = 0.35 if category == "معادن" else 0.18
    lo = 0.12 if category == "معادن" else 0.06
    vol = "تذبذب مرتفع" if atr_pct >= hi else ("تذبذب منخفض" if atr_pct <= lo else "تذبذب متوازن")
    return trend, scalp, align, vol


@st.cache_data(ttl=300, show_spinner=False)
def run_live_pipeline(timeframe: str) -> Tuple[List[AssetAnalysis], List[EntityStrength], List[NewsItem], str]:
    news_items = fetch_rss_news()
    entity_news = aggregate_entity_news(news_items)
    period = "15d" if timeframe in ("15m", "30m") else "60d"

    analyses: List[AssetAnalysis] = []
    for sym, cfg in ASSETS_CONFIG.items():
        try:
            df = yf.download(cfg["ticker"], period=period, interval=timeframe, progress=False, auto_adjust=False)
            if df is None or df.empty or len(df) < 30:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [c[0] for c in df.columns]
            df = df.dropna()
        except Exception:
            continue

        ind = compute_indicators(df)
        tech_score = score_technicals(ind)
        base_n = entity_news.get(cfg["base"], 0.0)
        quote_n = entity_news.get(cfg["quote"], 0.0)
        pair_news = base_n if cfg["quote"] == "BASKET" else round(max(-100.0, min(100.0, base_n - 0.7 * quote_n)), 1)
        total = round(0.65 * tech_score + 0.35 * pair_news, 1)
        trend, scalp, align, vol = classify_asset(tech_score, pair_news, ind["rsi14"], ind["atr_pct"], cfg["category"])

        analyses.append(AssetAnalysis(
            symbol=sym, name=cfg["name"], category=cfg["category"],
            base=cfg["base"], quote=cfg["quote"],
            price=ind["price"], daily_change_pct=ind["daily_change_pct"],
            rsi14=ind["rsi14"], atr14=ind["atr14"],
            pivot=ind["pivot"], r1=ind["r1"], s1=ind["s1"],
            tech_score=tech_score, news_score=pair_news, total_score=total,
            daily_trend=trend, scalping_bias=scalp, alignment=align, volatility_note=vol,
        ))

    tech_buckets: Dict[str, List[float]] = {k: [] for k in CURRENCY_NAMES_AR}
    for a in analyses:
        if a.symbol == "DXY":
            tech_buckets["USD"].append(a.tech_score)
            continue
        if a.base in tech_buckets:
            tech_buckets[a.base].append(a.tech_score)
        if a.quote in tech_buckets:
            tech_buckets[a.quote].append(-a.tech_score)

    strengths: List[EntityStrength] = []
    for code, ar_name in CURRENCY_NAMES_AR.items():
        vals = tech_buckets[code]
        t_avg = round(sum(vals) / len(vals), 1) if vals else 0.0
        n_val = entity_news.get(code, 0.0)
        comb = round(0.65 * t_avg + 0.35 * n_val, 1)
        status = (
            "قوي جداً" if comb >= 35 else
            "قوي" if comb >= 15 else
            "ضعيف جداً" if comb <= -35 else
            "ضعيف" if comb <= -15 else "متوازن"
        )
        strengths.append(EntityStrength(code, ar_name, t_avg, n_val, comb, status))
    strengths.sort(key=lambda x: x.combined_strength, reverse=True)

    updated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")
    return analyses, strengths, news_items, updated_at


# ==============================================================================
# 4. واجهة التطبيق (Streamlit UI)
# ==============================================================================

st.title("📊 لوحة تحليل الفوركس والمعادن اليومي")
st.caption("تحليل فني وإخباري لحظي لتحديد أقوى وأضعف العملات والمعادن وفرص التداول والمضاربة")

col_tf, col_cat, col_btn = st.columns([2, 2, 1.5])
with col_tf:
    timeframe = st.selectbox(
        "الإطار الزمني (الفريم):",
        options=["15m", "30m", "1h", "1d"],
        index=0,
        format_func=lambda x: {
            "15m": "15 دقيقة (مضاربة سريعة)",
            "30m": "30 دقيقة (مضاربة)",
            "1h": "ساعة (تداول يومي)",
            "1d": "يومي (اتجاه عام)",
        }[x],
    )
with col_cat:
    category_filter = st.selectbox(
        "تصفية الجدول حسب الفئة:",
        options=["الكل", "معادن", "أزواج رئيسية", "أزواج تقاطعية"],
    )
with col_btn:
    st.write("")
    st.write("")
    if st.button("🔄 تحديث التحليل الآن", use_container_width=True, type="primary"):
        st.cache_data.clear()

with st.spinner("جاري جلب الأخبار وتحليل الأسعار والمؤشرات..."):
    analyses, strengths, news_items, updated_at = run_live_pipeline(timeframe)

if not analyses:
    st.error("تعذّر جلب بيانات السوق حالياً. حاول الضغط على زر التحديث بعد لحظات.")
    st.stop()

st.info(f"🕒 آخر تحديث: **{updated_at}** | الفريم: **{timeframe}** | الأخبار المحللة: **{len(news_items)}**")

# 1) الأقوى والأضعف
c_strong, c_weak = st.columns(2)
with c_strong:
    st.subheader("💪 الأقوى حالياً (أفضل للشراء)")
    strong_list = [s for s in strengths if s.combined_strength >= 10][:4] or strengths[:3]
    chips = "".join(
        f'<span class="badge-bull">{s.code} ({s.combined_strength:+.1f}) — {s.status}</span>'
        for s in strong_list
    )
    st.markdown(f'<div class="chip-wrap">{chips}</div>', unsafe_allow_html=True)

with c_weak:
    st.subheader("📉 الأضعف حالياً (أفضل للبيع)")
    weak_list = [s for s in reversed(strengths) if s.combined_strength <= -10][:4] or list(reversed(strengths[-3:]))
    chips = "".join(
        f'<span class="badge-bear">{s.code} ({s.combined_strength:+.1f}) — {s.status}</span>'
        for s in weak_list
    )
    st.markdown(f'<div class="chip-wrap">{chips}</div>', unsafe_allow_html=True)

# 2) أبرز فرص اليوم
st.subheader("🎯 أبرز فرص التداول اليومي والمضاربة")
top_ops = sorted([a for a in analyses if a.symbol != "DXY"], key=lambda x: abs(x.total_score), reverse=True)[:6]
cols = st.columns(2)
for idx, o in enumerate(top_ops):
    is_buy = o.total_score > 0
    badge = f'<span class="badge-bull">📈 شراء ({o.total_score:+.1f})</span>' if is_buy else f'<span class="badge-bear">📉 بيع ({o.total_score:+.1f})</span>'
    card_cls = "opp-buy" if is_buy else "opp-sell"
    with cols[idx % 2]:
        st.markdown(
            f"""
            <div class="opp-card {card_cls}">
              <div class="opp-title">{o.symbol} — {html.escape(o.name)} &nbsp; {badge}</div>
              <div class="opp-meta">
                <b>الاتجاه العام:</b> {html.escape(o.daily_trend)} | <b>التوافق:</b> {html.escape(o.alignment)}<br>
                <b>توجيه المضاربة:</b> {html.escape(o.scalping_bias)}<br>
                <b>السعر:</b> <code>{fmt_price(o.symbol, o.price)}</code> |
                <b>Pivot:</b> <code>{fmt_price(o.symbol, o.pivot)}</code> |
                <b>R1:</b> <code>{fmt_price(o.symbol, o.r1)}</code> |
                <b>S1:</b> <code>{fmt_price(o.symbol, o.s1)}</code><br>
                RSI(14): <b>{o.rsi14:.1f}</b> | {html.escape(o.volatility_note)}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

# 3) مقياس قوة العملات والمعادن
st.subheader("⚖️ مقياس قوة العملات والمعادن (Strength Meter)")
df_str = pd.DataFrame([
    {
        "العملة / المعدن": s.name,
        "الرمز": s.code,
        "القوة الفنية": s.tech_strength,
        "تأثير الأخبار": s.news_strength,
        "القوة المجمّعة": s.combined_strength,
        "التصنيف": s.status,
    }
    for s in strengths
])
st.bar_chart(df_str.set_index("الرمز")["القوة المجمّعة"])
st.dataframe(df_str.drop(columns=["الرمز"]), use_container_width=True, hide_index=True)

# 4) الجدول الشامل لجميع المعادن والأزواج
st.subheader("📋 التحليل الشامل للمعادن وأزواج العملات")
filtered = analyses if category_filter == "الكل" else [a for a in analyses if a.category == category_filter]
df_assets = pd.DataFrame([
    {
        "الأصل": a.symbol,
        "الاسم": a.name,
        "السعر": fmt_price(a.symbol, a.price),
        "التغير %": round(a.daily_change_pct, 2),
        "RSI": round(a.rsi14, 1),
        "Pivot": fmt_price(a.symbol, a.pivot),
        "R1": fmt_price(a.symbol, a.r1),
        "S1": fmt_price(a.symbol, a.s1),
        "فني": a.tech_score,
        "أخبار": a.news_score,
        "التقييم": a.total_score,
        "الاتجاه اليومي": a.daily_trend,
        "توجيه المضاربة": a.scalping_bias,
        "التوافق": a.alignment,
    }
    for a in sorted(filtered, key=lambda x: x.total_score, reverse=True)
])
st.dataframe(df_assets, use_container_width=True, hide_index=True)

csv_bytes = df_assets.to_csv(index=False).encode("utf-8-sig")
st.download_button(
    "⬇️ تحميل جدول التحليل (CSV)",
    data=csv_bytes,
    file_name=f"forex_metals_{timeframe}.csv",
    mime="text/csv",
)

# 5) أحدث الأخبار المحللة
st.subheader("📰 أحدث الأخبار الاقتصادية وأخبار المعادن والفوركس")
if news_items:
    for n in news_items[:15]:
        icon = "🟢" if n.sentiment_label == "إيجابي" else ("🔴" if n.sentiment_label == "سلبي" else "⚪")
        tags = " ، ".join(n.entities)
        title_md = f"[{n.title}]({n.link})" if n.link else n.title
        st.markdown(
            f"{icon} **{n.source}** ({n.sentiment_label} `{n.sentiment_score:+.1f}` | الأهمية: {n.impact_level} | الأصول: `{tags}`)\n"
            f"- {title_md}"
        )
else:
    st.info("لم تتوفر أخبار RSS جديدة في هذه اللحظة؛ التحليل أعلاه معتمد على البيانات الفنية الحية.")

st.caption("⚠️ تنويه: هذه اللوحة أداة مساعدة لتحليل السوق ولا تُعد توصية مالية مباشرة. التزم دائماً بإدارة المخاطر ووقف الخسارة.")