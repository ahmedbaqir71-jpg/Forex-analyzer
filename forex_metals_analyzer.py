#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
سكربت تحليل أخبار وأوضاع المعادن والفوركس وأزواج العملات للتداول اليومي والمضاربة
================================================================================
يقوم السكربت بالآتي:
1. جلب أحدث الأخبار الاقتصادية وأخبار الفوركس والمعادن من خلاصات RSS عالمية.
2. تحليل مشاعر الأخبار (إيجابي / سلبي / محايد) وربطها بكل عملة ومعدن (مع مراعاة
   تأثير الفائدة، التضخم، التوظيف، الملاذات الآمنة، وعلاقة الدولار بالمعادن).
3. جلب بيانات الأسعار اللحظية واليومية (15m / 1h / 1d) عبر Yahoo Finance.
4. حساب المؤشرات الفنية للمضاربة والتداول اليومي (EMA 20/50/200، RSI، MACD،
   ATR للتذبذب، ونقاط البيفوت اليومية Pivot / S1 / R1).
5. قياس قوة وضعف العملات والمعادن (Strength Meter) وترتيبها من الأقوى إلى الأضعف.
6. تحديد الاتجاه العام اليومي وأفضل فرص التداول/المضاربة (دمج القوي ضد الضعيف
   مع التحقق من توافق الأخبار مع التحليل الفني).
7. توليد تقرير HTML عربي تفاعلي ومنسّق (RTL) + ملف CSV + JSON.
8. إرسال ملخص التداول اليومي وملف التقرير تلقائياً إلى تيليغرام (Telegram Bot).

متطلبات التشغيل (للبث الحي):
    pip install yfinance pandas numpy

طريقة التشغيل:
    python3 forex_metals_analyzer.py --timeframe 15m
    python3 forex_metals_analyzer.py --timeframe 15m --telegram-token "TOKEN" --telegram-chat-id "CHAT_ID"
    python3 forex_metals_analyzer.py --demo   # لتجربة السكربت ببيانات محاكاة دون إنترنت

ملاحظة هامة:
    هذا السكربت أداة مساعدة لتحليل البيانات وتنظيم الرؤية اليومية، ولا يُعد توصية
    مالية مباشرة. التزم دائماً بإدارة المخاطر ووقف الخسارة.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import numpy as np
    import pandas as pd
except ImportError:
    print("يرجى تثبيت المكتبات الأساسية أولاً: pip install pandas numpy yfinance")
    sys.exit(1)

try:
    import yfinance as yf
    HAS_YFINANCE = True
except ImportError:
    HAS_YFINANCE = False


# ==============================================================================
# 1. الإعدادات والأصول المتابعة (المعادن + أزواج الفوركس + مؤشر الدولار)
# ==============================================================================

ASSETS_CONFIG: Dict[str, Dict[str, str]] = {
    # المعادن الثمينة والصناعية
    "XAUUSD": {"ticker": "GC=F", "name": "الذهب / دولار", "category": "معادن", "base": "XAU", "quote": "USD"},
    "XAGUSD": {"ticker": "SI=F", "name": "الفضة / دولار", "category": "معادن", "base": "XAG", "quote": "USD"},
    "XPTUSD": {"ticker": "PL=F", "name": "البلاتين / دولار", "category": "معادن", "base": "XPT", "quote": "USD"},
    "XCUUSD": {"ticker": "HG=F", "name": "النحاس / دولار", "category": "معادن", "base": "XCU", "quote": "USD"},

    # مؤشر الدولار الأمريكي
    "DXY": {"ticker": "DX-Y.NYB", "name": "مؤشر الدولار الأمريكي", "category": "مؤشرات", "base": "USD", "quote": "BASKET"},

    # أزواج العملات الرئيسية (Majors)
    "EURUSD": {"ticker": "EURUSD=X", "name": "يورو / دولار", "category": "أزواج رئيسية", "base": "EUR", "quote": "USD"},
    "GBPUSD": {"ticker": "GBPUSD=X", "name": "جنيه إسترليني / دولار", "category": "أزواج رئيسية", "base": "GBP", "quote": "USD"},
    "USDJPY": {"ticker": "USDJPY=X", "name": "دولار / ين ياباني", "category": "أزواج رئيسية", "base": "USD", "quote": "JPY"},
    "USDCHF": {"ticker": "USDCHF=X", "name": "دولار / فرنك سويسري", "category": "أزواج رئيسية", "base": "USD", "quote": "CHF"},
    "USDCAD": {"ticker": "USDCAD=X", "name": "دولار / دولار كندي", "category": "أزواج رئيسية", "base": "USD", "quote": "CAD"},
    "AUDUSD": {"ticker": "AUDUSD=X", "name": "دولار أسترالي / دولار", "category": "أزواج رئيسية", "base": "AUD", "quote": "USD"},
    "NZDUSD": {"ticker": "NZDUSD=X", "name": "دولار نيوزيلندي / دولار", "category": "أزواج رئيسية", "base": "NZD", "quote": "USD"},

    # أزواج تقاطعية نشطة للمضاربة اليومية (Crosses)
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

# مصادر أخبار RSS مجانية ومفتوحة للفوركس والمعادن والاقتصاد الكلي
RSS_FEEDS: List[Tuple[str, str]] = [
    ("FXStreet News", "https://www.fxstreet.com/rss/news"),
    ("FXStreet Analysis", "https://www.fxstreet.com/rss/analysis"),
    ("ForexLive", "https://www.forexlive.com/feed/news"),
    ("Investing Forex", "https://www.investing.com/rss/news_1.rss"),
    ("Investing Commodities", "https://www.investing.com/rss/news_11.rss"),
    ("Kitco Gold News", "https://www.kitco.com/rss/category/commodities/gold"),
    ("Yahoo Finance Commodities", "https://finance.yahoo.com/news/rssindex"),
]

# كلمات مفتاحية لربط الأخبار بالعملات والمعادن
ENTITY_KEYWORDS: Dict[str, List[str]] = {
    "USD": ["usd", "dollar", "fed", "federal reserve", "powell", "fomc", "us cpi", "nfp", "nonfarm", "treasury", "us yields", "dxy", "greenback"],
    "EUR": ["eur", "euro", "ecb", "lagarde", "eurozone", "germany", "german ifo", "zew", "euro area"],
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

# قاموس تحليل المشاعر الاقتصادية (أوزان موجبة = داعم للصعود، سالبة = ضاغط للهبوط)
BULLISH_WORDS: Dict[str, float] = {
    "hawkish": 2.2, "rate hike": 2.5, "higher for longer": 2.0, "beats": 1.8,
    "stronger": 1.6, "surge": 2.0, "surges": 2.0, "rally": 1.8, "rallies": 1.8,
    "soars": 2.0, "jumps": 1.7, "climbs": 1.5, "gains": 1.4, "bullish": 2.0,
    "hotter": 1.7, "inflation rises": 1.8, "tightening": 1.8, "rebounds": 1.4,
    "record high": 2.2, "breakout": 1.8, "demand rises": 1.6, "safe-haven demand": 2.2,
    "geopolitical tension": 1.5, "robust": 1.5, "expands": 1.4, "growth accelerates": 1.8,
    "upgraded": 1.5, "outperforms": 1.5, "firm": 1.0, "advances": 1.3,
}

BEARISH_WORDS: Dict[str, float] = {
    "dovish": -2.2, "rate cut": -2.3, "cuts rates": -2.3, "misses": -1.8,
    "weaker": -1.6, "plunge": -2.2, "plunges": -2.2, "slumps": -2.0, "tumbles": -2.0,
    "drops": -1.6, "falls": -1.5, "declines": -1.4, "bearish": -2.0, "selloff": -2.0,
    "sell-off": -2.0, "cooler": -1.6, "inflation cools": -1.7, "easing": -1.6,
    "recession": -2.2, "contraction": -1.8, "slowdown": -1.6, "downgraded": -1.5,
    "retreats": -1.3, "pressure": -1.2, "slides": -1.5, "sinks": -1.8,
    "unemployment rises": -1.8, "weak data": -1.8, "breakdown": -1.8,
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
# 2. هياكل البيانات (Data Classes)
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
    ema20: float
    ema50: float
    ema200: float
    rsi14: float
    macd_hist: float
    atr14: float
    atr_pct: float
    pivot: float
    r1: float
    s1: float
    tech_score: float         # -100 إلى +100
    news_score: float         # -100 إلى +100
    total_score: float        # -100 إلى +100
    daily_trend: str          # الاتجاه العام اليومي
    scalping_bias: str        # إشارة المضاربة اللحظية
    alignment: str            # توافق الفني مع الإخباري
    volatility_note: str      # تقييم السيولة/التذبذب للمضاربة
    related_news_count: int


@dataclass
class EntityStrength:
    code: str
    name: str
    tech_strength: float
    news_strength: float
    combined_strength: float
    status: str               # قوي جداً / قوي / متوازن / ضعيف / ضعيف جداً


# ==============================================================================
# 3. وحدة جلب وتحليل الأخبار (News Fetcher & Sentiment Engine)
# ==============================================================================

def clean_html(raw_text: str) -> str:
    if not raw_text:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw_text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def analyze_news_item(source: str, title: str, summary: str, published: str, link: str) -> NewsItem:
    full_text = f"{title} {summary}".lower()

    entities: List[str] = []
    for code, keywords in ENTITY_KEYWORDS.items():
        if any(kw in full_text for kw in keywords):
            entities.append(code)

    score = 0.0
    for phrase, weight in BULLISH_WORDS.items():
        if phrase in full_text:
            score += weight
    for phrase, weight in BEARISH_WORDS.items():
        if phrase in full_text:
            score += weight

    is_risk_off = any(w in full_text for w in RISK_OFF_WORDS)
    risk_tone = "تجنب مخاطرة (ملاذ آمن)" if is_risk_off else "طبيعي / متوازن"

    if is_risk_off:
        for safe_haven in ("XAU", "JPY", "CHF"):
            if safe_haven in entities and score < 0:
                score = abs(score) * 0.7

    if any(ev in full_text for ev in HIGH_IMPACT_EVENTS):
        impact_level = "مرتفع"
    elif abs(score) >= 2.0:
        impact_level = "متوسط-مرتفع"
    else:
        impact_level = "متوسط"

    if score >= 1.2:
        label = "إيجابي"
    elif score <= -1.2:
        label = "سلبي"
    else:
        label = "محايد"

    return NewsItem(
        source=source,
        title=title.strip(),
        summary=summary[:220].strip(),
        published=published.strip(),
        link=link.strip(),
        entities=entities,
        sentiment_score=round(score, 2),
        sentiment_label=label,
        impact_level=impact_level,
        risk_tone=risk_tone,
    )


def fetch_rss_news(max_per_feed: int = 12, timeout: int = 10) -> List[NewsItem]:
    items: List[NewsItem] = []
    seen_titles = set()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ForexMetalsAnalyzer/1.0"
    }

    for source_name, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)

            entries = root.findall(".//item")
            if not entries:
                entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")

            count = 0
            for entry in entries:
                if count >= max_per_feed:
                    break
                title = (
                    entry.findtext("title")
                    or entry.findtext("{http://www.w3.org/2005/Atom}title")
                    or ""
                )
                desc = (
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
                link = ""
                if link_el is not None:
                    link = link_el.text or link_el.attrib.get("href", "")

                title_clean = clean_html(title)
                if not title_clean or title_clean.lower() in seen_titles:
                    continue
                seen_titles.add(title_clean.lower())

                item = analyze_news_item(
                    source=source_name,
                    title=title_clean,
                    summary=clean_html(desc),
                    published=pub,
                    link=link,
                )
                if item.entities:
                    items.append(item)
                    count += 1
        except (urllib.error.URLError, ET.ParseError, TimeoutError, Exception):
            continue

    return items


def aggregate_entity_news_scores(news_items: List[NewsItem]) -> Dict[str, Tuple[float, int]]:
    raw_scores: Dict[str, List[float]] = {k: [] for k in CURRENCY_NAMES_AR}

    for item in news_items:
        weight = 1.4 if item.impact_level == "مرتفع" else 1.0
        for ent in item.entities:
            if ent in raw_scores:
                raw_scores[ent].append(item.sentiment_score * weight)

    result: Dict[str, Tuple[float, int]] = {}
    for code, vals in raw_scores.items():
        if vals:
            avg = sum(vals) / len(vals)
            scaled = round(math.tanh(avg / 3.0) * 100.0, 1)
            result[code] = (scaled, len(vals))
        else:
            result[code] = (0.0, 0)

    usd_score, _ = result.get("USD", (0.0, 0))
    for metal in ("XAU", "XAG"):
        m_score, m_cnt = result[metal]
        adjusted = round(max(-100.0, min(100.0, m_score - 0.25 * usd_score)), 1)
        result[metal] = (adjusted, m_cnt)

    return result


# ==============================================================================
# 4. وحدة التحليل الفني للأسعار اليومية واللحظية (Technical Engine)
# ==============================================================================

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

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    macd_hist = float((macd - signal).iloc[-1])

    prev_close = close.shift(1)
    tr = pd.concat([
        (high - low),
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr14 = float(tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1])

    last_price = float(close.iloc[-1])
    prev_price = float(close.iloc[-2]) if len(close) >= 2 else last_price
    change_pct = ((last_price - prev_price) / prev_price * 100.0) if prev_price else 0.0

    lookback = min(len(df), 24)
    p_high = float(high.iloc[-lookback:].max())
    p_low = float(low.iloc[-lookback:].min())
    p_close = last_price
    pivot = (p_high + p_low + p_close) / 3.0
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
    price = ind["price"]

    score += 15.0 if price > ind["ema20"] else -15.0
    score += 15.0 if ind["ema20"] > ind["ema50"] else -15.0
    score += 15.0 if price > ind["ema200"] else -15.0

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
    score += 15.0 if price > ind["pivot"] else -15.0

    return round(max(-100.0, min(100.0, score)), 1)


def classify_trend_and_scalping(
    tech_score: float,
    news_score: float,
    rsi: float,
    atr_pct: float,
    category: str,
) -> Tuple[str, str, str, str]:
    total = 0.65 * tech_score + 0.35 * news_score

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

    if tech_score > 15 and news_score > 10:
        alignment = "توافق شرائي قوي"
    elif tech_score < -15 and news_score < -10:
        alignment = "توافق بيعي قوي"
    elif abs(news_score) <= 10:
        alignment = "قيادة فنية (أخبار محايدة)"
    elif (tech_score > 15 and news_score < -10) or (tech_score < -15 and news_score > 10):
        alignment = "تعارض (فني عكس الأخبار - حذر)"
    else:
        alignment = "إشارات مختلطة"

    if total >= 40:
        scalp = "شراء مع التصحيح (انتبه لتشبع RSI)" if rsi >= 72 else "شراء مع الزخم / التصحيح"
    elif total >= 18:
        scalp = "أفضلية للشراء من الدعوم القريبة"
    elif total <= -40:
        scalp = "بيع مع الارتداد (انتبه لتشبع RSI)" if rsi <= 28 else "بيع مع الزخم / الارتداد"
    elif total <= -18:
        scalp = "أفضلية للبيع من المقاومات القريبة"
    else:
        scalp = "انتظار كسر واضح / مضاربة نطاقات فقط"

    high_vol_threshold = 0.35 if category == "معادن" else 0.18
    low_vol_threshold = 0.12 if category == "معادن" else 0.06
    if atr_pct >= high_vol_threshold:
        vol_note = "تذبذب مرتفع (مناسب للمضاربة بوقف أوسع)"
    elif atr_pct <= low_vol_threshold:
        vol_note = "تذبذب منخفض (حركة بطيئة)"
    else:
        vol_note = "تذبذب متوازن (مثالي للتداول اليومي)"

    return trend, scalp, alignment, vol_note


def fetch_market_data(ticker: str, timeframe: str = "1h") -> Optional[pd.DataFrame]:
    if not HAS_YFINANCE:
        return None
    period = "15d" if timeframe in ("15m", "30m") else "60d"
    try:
        df = yf.download(
            ticker,
            period=period,
            interval=timeframe,
            progress=False,
            auto_adjust=False,
        )
        if df is None or df.empty or len(df) < 30:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        return df.dropna()
    except Exception:
        return None


# ==============================================================================
# 5. وحدة حساب قوة العملات والمعادن
# ==============================================================================

def compute_strength_meter(
    analyses: List[AssetAnalysis],
    entity_news: Dict[str, Tuple[float, int]],
) -> List[EntityStrength]:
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
        vals = tech_buckets.get(code, [])
        tech_avg = round(sum(vals) / len(vals), 1) if vals else 0.0
        news_val, _ = entity_news.get(code, (0.0, 0))
        combined = round(0.65 * tech_avg + 0.35 * news_val, 1)

        if combined >= 35:
            status = "قوي جداً"
        elif combined >= 15:
            status = "قوي"
        elif combined <= -35:
            status = "ضعيف جداً"
        elif combined <= -15:
            status = "ضعيف"
        else:
            status = "متوازن"

        strengths.append(EntityStrength(
            code=code,
            name=ar_name,
            tech_strength=tech_avg,
            news_strength=news_val,
            combined_strength=combined,
            status=status,
        ))

    strengths.sort(key=lambda x: x.combined_strength, reverse=True)
    return strengths


# ==============================================================================
# 6. وحدة الإرسال إلى تيليغرام (Telegram Bot Integration - بدون مكتبات إضافية)
# ==============================================================================

def build_telegram_summary(
    analyses: List[AssetAnalysis],
    strengths: List[EntityStrength],
    news_count: int,
    timeframe: str,
) -> str:
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    strong_lines = "\n".join(
        f"🟢 <b>{s.code}</b>: {s.combined_strength:+.1f} ({s.status})"
        for s in strengths[:4]
    )
    weak_lines = "\n".join(
        f"🔴 <b>{s.code}</b>: {s.combined_strength:+.1f} ({s.status})"
        for s in reversed(strengths[-4:])
    )

    top_ops = sorted(
        [a for a in analyses if a.symbol != "DXY"],
        key=lambda x: abs(x.total_score),
        reverse=True,
    )[:6]

    opp_lines = []
    for o in top_ops:
        icon = "📈 شراء" if o.total_score > 0 else "📉 بيع"
        opp_lines.append(
            f"• <b>{o.symbol}</b> ({icon} | {o.total_score:+.1f})\n"
            f"  السعر: <code>{fmt_price(o.symbol, o.price)}</code> | "
            f"Pivot: <code>{fmt_price(o.symbol, o.pivot)}</code> | "
            f"R1: <code>{fmt_price(o.symbol, o.r1)}</code> | "
            f"S1: <code>{fmt_price(o.symbol, o.s1)}</code>\n"
            f"  الاتجاه: {html.escape(o.daily_trend)} — {html.escape(o.scalping_bias)}"
        )

    return (
        f"📊 <b>تقرير الفوركس والمعادن اليومي (فريم {html.escape(timeframe)})</b>\n"
        f"🕒 {now_str} | الأخبار المحللة: {news_count}\n\n"
        f"<b>💪 الأقوى حالياً:</b>\n{strong_lines}\n\n"
        f"<b>📉 الأضعف حالياً:</b>\n{weak_lines}\n\n"
        f"<b>🎯 أبرز فرص المضاربة اليوم:</b>\n" + "\n".join(opp_lines) + "\n\n"
        f"📎 مرفق ملف التقرير الكامل (HTML) بالأسفل لفتحه على هاتفك."
    )


def send_telegram_message(token: str, chat_id: str, html_text: str, timeout: int = 15) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": html_text[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception as exc:
        print(f"[خطأ تيليغرام - رسالة] {exc}")
        return False


def send_telegram_document(token: str, chat_id: str, file_path: Path, caption: str = "", timeout: int = 25) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    boundary = f"----FxAnalyzerBoundary{uuid.uuid4().hex}"
    file_bytes = file_path.read_bytes()

    parts: List[bytes] = []
    for name, val in [("chat_id", chat_id), ("caption", caption)]:
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{val}\r\n".encode("utf-8")
        )

    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="{file_path.name}"\r\n'
        f"Content-Type: text/html\r\n\r\n".encode("utf-8")
        + file_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception as exc:
        print(f"[خطأ تيليغرام - ملف] {exc}")
        return False


# ==============================================================================
# 7. وضع المحاكاة للاختبار دون إنترنت (--demo)
# ==============================================================================

def generate_demo_data() -> Tuple[List[NewsItem], Dict[str, pd.DataFrame]]:
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    demo_headlines = [
        ("FXStreet News", "Gold surges to fresh weekly high on safe-haven demand and softer US yields",
         "Bullion climbs as geopolitical tension boosts safe-haven inflows while Treasury yields retreat.", now_str, "https://www.fxstreet.com"),
        ("ForexLive", "Fed officials signal dovish tilt after cooler US CPI inflation data",
         "Dollar slides as markets price in a potential rate cut later this quarter.", now_str, "https://www.forexlive.com"),
        ("Investing Forex", "BoJ hints at hawkish policy tightening as Tokyo CPI beats forecasts",
         "Japanese Yen rallies sharply across major crosses following stronger inflation figures.", now_str, "https://www.investing.com"),
        ("FXStreet Analysis", "ECB stays cautious while Eurozone PMI shows modest expansion",
         "Euro gains steadily against the greenback on improving business sentiment.", now_str, "https://www.fxstreet.com"),
        ("Investing Commodities", "Silver follows Gold breakout with robust industrial demand",
         "XAG climbs alongside precious metals rally as USD weakens.", now_str, "https://www.investing.com"),
        ("ForexLive", "UK GDP misses estimates putting British Pound under selling pressure",
         "GBP declines as weak data revives BoE rate cut bets.", now_str, "https://www.forexlive.com"),
        ("Investing Commodities", "Copper retreats on China slowdown concerns",
         "Industrial metals face pressure after weaker factory activity.", now_str, "https://www.investing.com"),
        ("FXStreet News", "Australian Dollar weakens as iron ore drops and RBA turns cautious",
         "AUD slides amid softer commodity prices.", now_str, "https://www.fxstreet.com"),
    ]
    news = [analyze_news_item(*h) for h in demo_headlines]

    rng = np.random.default_rng(42)
    base_prices = {
        "XAUUSD": (2680.0, 0.0014, 1.8),
        "XAGUSD": (31.40, 0.0016, 0.12),
        "XPTUSD": (965.0, 0.0003, 2.5),
        "XCUUSD": (4.12, -0.0011, 0.015),
        "DXY": (104.20, -0.0009, 0.12),
        "EURUSD": (1.0840, 0.0007, 0.0012),
        "GBPUSD": (1.2620, -0.0006, 0.0016),
        "USDJPY": (151.40, -0.0015, 0.28),
        "USDCHF": (0.8790, -0.0008, 0.0011),
        "USDCAD": (1.3890, 0.0002, 0.0014),
        "AUDUSD": (0.6510, -0.0009, 0.0011),
        "NZDUSD": (0.5940, -0.0005, 0.0010),
        "EURJPY": (164.10, -0.0008, 0.25),
        "GBPJPY": (191.05, -0.0018, 0.35),
        "EURGBP": (0.8588, 0.0011, 0.0009),
        "AUDJPY": (98.55, -0.0017, 0.22),
        "CADJPY": (109.00, -0.0012, 0.21),
    }

    dfs: Dict[str, pd.DataFrame] = {}
    dates = pd.date_range(end=dt.datetime.now(), periods=220, freq="h")
    for sym, (start_p, drift, vol) in base_prices.items():
        steps = rng.normal(loc=drift * start_p, scale=vol, size=220)
        close = start_p + np.cumsum(steps)
        high = close + np.abs(rng.normal(0, vol * 0.7, size=220))
        low = close - np.abs(rng.normal(0, vol * 0.7, size=220))
        open_p = np.roll(close, 1)
        open_p[0] = start_p
        dfs[sym] = pd.DataFrame(
            {"Open": open_p, "High": high, "Low": low, "Close": close},
            index=dates,
        )
    return news, dfs


# ==============================================================================
# 8. توليد التقارير (HTML عربي منسق + CSV + طباعة الطرفية)
# ==============================================================================

def fmt_price(symbol: str, val: float) -> str:
    if "JPY" in symbol:
        return f"{val:.3f}"
    if symbol in ("XAUUSD", "XPTUSD", "DXY"):
        return f"{val:.2f}"
    if symbol in ("XAGUSD", "XCUUSD"):
        return f"{val:.3f}"
    return f"{val:.5f}"


def score_badge_class(score: float) -> str:
    if score >= 35:
        return "badge-strong-bull"
    if score >= 15:
        return "badge-bull"
    if score <= -35:
        return "badge-strong-bear"
    if score <= -15:
        return "badge-bear"
    return "badge-neutral"


def generate_html_report(
    output_path: Path,
    analyses: List[AssetAnalysis],
    strengths: List[EntityStrength],
    news_items: List[NewsItem],
    timeframe: str,
    is_demo: bool,
) -> None:
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    strongest = [s for s in strengths if s.combined_strength >= 15][:4]
    weakest = [s for s in reversed(strengths) if s.combined_strength <= -15][:4]

    top_opportunities = sorted(
        [a for a in analyses if a.symbol != "DXY"],
        key=lambda x: abs(x.total_score),
        reverse=True,
    )[:6]

    mode_badge = "وضع المحاكاة (Demo)" if is_demo else f"بيانات حية (فريم {timeframe})"

    strength_rows = ""
    for s in strengths:
        bar_width = min(100, int(abs(s.combined_strength)))
        bar_color = "#10b981" if s.combined_strength >= 0 else "#ef4444"
        strength_rows += f"""
        <tr>
          <td><strong>{html.escape(s.name)}</strong></td>
          <td>{s.tech_strength:+.1f}</td>
          <td>{s.news_strength:+.1f}</td>
          <td>
            <div class="bar-wrap">
              <span class="score-num">{s.combined_strength:+.1f}</span>
              <div class="bar-bg"><div class="bar-fill" style="width:{bar_width}%;background:{bar_color};"></div></div>
            </div>
          </td>
          <td><span class="badge {score_badge_class(s.combined_strength)}">{html.escape(s.status)}</span></td>
        </tr>
        """

    asset_rows = ""
    for a in sorted(analyses, key=lambda x: x.total_score, reverse=True):
        asset_rows += f"""
        <tr>
          <td><strong>{a.symbol}</strong><div class="sub">{html.escape(a.name)}</div></td>
          <td>{html.escape(a.category)}</td>
          <td class="num">{fmt_price(a.symbol, a.price)}<div class="sub">{a.daily_change_pct:+.2f}%</div></td>
          <td class="num">{a.rsi14:.1f}</td>
          <td class="num">{fmt_price(a.symbol, a.pivot)}<div class="sub">R1: {fmt_price(a.symbol, a.r1)} | S1: {fmt_price(a.symbol, a.s1)}</div></td>
          <td class="num">{a.tech_score:+.1f}</td>
          <td class="num">{a.news_score:+.1f}</td>
          <td><span class="badge {score_badge_class(a.total_score)}">{html.escape(a.daily_trend)} ({a.total_score:+.1f})</span></td>
          <td>{html.escape(a.scalping_bias)}<div class="sub">{html.escape(a.alignment)}</div></td>
          <td><div class="sub">{html.escape(a.volatility_note)}</div></td>
        </tr>
        """

    opp_cards = ""
    for o in top_opportunities:
        direction = "شراء (BUY)" if o.total_score > 0 else "بيع (SELL)"
        card_cls = "opp-buy" if o.total_score > 0 else "opp-sell"
        opp_cards += f"""
        <div class="opp-card {card_cls}">
          <div class="opp-head">
            <span class="opp-sym">{o.symbol} - {html.escape(o.name)}</span>
            <span class="badge {score_badge_class(o.total_score)}">{direction} ({o.total_score:+.1f})</span>
          </div>
          <div class="opp-body">
            <div><strong>الاتجاه اليومي:</strong> {html.escape(o.daily_trend)} | <strong>التوافق:</strong> {html.escape(o.alignment)}</div>
            <div><strong>توجيه المضاربة:</strong> {html.escape(o.scalping_bias)}</div>
            <div><strong>السعر:</strong> {fmt_price(o.symbol, o.price)} | <strong>Pivot:</strong> {fmt_price(o.symbol, o.pivot)} | <strong>R1:</strong> {fmt_price(o.symbol, o.r1)} | <strong>S1:</strong> {fmt_price(o.symbol, o.s1)}</div>
            <div class="sub">RSI(14): {o.rsi14:.1f} | ATR(14): {fmt_price(o.symbol, o.atr14)} | {html.escape(o.volatility_note)}</div>
          </div>
        </div>
        """

    news_rows = ""
    for n in news_items[:25]:
        ent_tags = " ".join(f'<span class="tag">{e}</span>' for e in n.entities)
        s_cls = "badge-bull" if n.sentiment_label == "إيجابي" else ("badge-bear" if n.sentiment_label == "سلبي" else "badge-neutral")
        link_html = f'<a href="{html.escape(n.link)}" target="_blank" rel="noopener">{html.escape(n.title)}</a>' if n.link else html.escape(n.title)
        news_rows += f"""
        <tr>
          <td><strong>{html.escape(n.source)}</strong><div class="sub">{html.escape(n.published[:22])}</div></td>
          <td>{link_html}<div class="sub">{html.escape(n.summary)}</div></td>
          <td>{ent_tags}</td>
          <td><span class="badge {s_cls}">{html.escape(n.sentiment_label)} ({n.sentiment_score:+.1f})</span></td>
          <td>{html.escape(n.impact_level)}<div class="sub">{html.escape(n.risk_tone)}</div></td>
        </tr>
        """

    strong_chips = " ".join(
        f'<span class="badge badge-strong-bull">{html.escape(s.code)} ({s.combined_strength:+.1f})</span>'
        for s in strongest
    ) or '<span class="badge badge-neutral">لا يوجد تفوق واضح حالياً</span>'

    weak_chips = " ".join(
        f'<span class="badge badge-strong-bear">{html.escape(s.code)} ({s.combined_strength:+.1f})</span>'
        for s in weakest
    ) or '<span class="badge badge-neutral">لا يوجد ضعف حاد حالياً</span>'

    html_doc = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>تقرير تحليل الفوركس والمعادن للتداول اليومي</title>
  <style>
    :root {{
      --bg: #0f172a; --card: #1e293b; --border: #334155;
      --text: #f1f5f9; --muted: #94a3b8; --accent: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 18px; background: var(--bg); color: var(--text);
      font-family: "Segoe UI", Tahoma, Arial, sans-serif; line-height: 1.6;
    }}
    .container {{ max-width: 1380px; margin: 0 auto; }}
    header {{
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      background: linear-gradient(135deg, #1e293b, #0f172a);
      border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; margin-bottom: 18px;
    }}
    h1 {{ margin: 0; font-size: 1.4rem; color: #fff; }}
    h2 {{ margin: 24px 0 12px; font-size: 1.15rem; color: var(--accent); border-right: 4px solid var(--accent); padding-right: 10px; }}
    .meta {{ color: var(--muted); font-size: 0.88rem; }}
    .summary-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; margin-bottom: 18px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }}
    .card h3 {{ margin: 0 0 10px; font-size: 1rem; color: #e2e8f0; }}
    .opp-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }}
    .opp-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 15px; }}
    .opp-buy {{ border-right: 5px solid #10b981; }}
    .opp-sell {{ border-right: 5px solid #ef4444; }}
    .opp-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 8px; }}
    .opp-sym {{ font-weight: 700; font-size: 1rem; }}
    .opp-body {{ font-size: 0.88rem; display: flex; flex-direction: column; gap: 5px; }}
    .table-wrap {{ overflow-x: auto; background: var(--card); border: 1px solid var(--border); border-radius: 12px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.86rem; }}
    th, td {{ padding: 10px 11px; border-bottom: 1px solid var(--border); text-align: right; vertical-align: top; }}
    th {{ background: #172033; color: #cbd5e1; font-weight: 600; white-space: nowrap; }}
    tr:hover {{ background: rgba(56, 189, 248, 0.05); }}
    .num {{ font-family: Consolas, monospace; direction: ltr; text-align: left; white-space: nowrap; }}
    .sub {{ color: var(--muted); font-size: 0.77rem; margin-top: 2px; }}
    .badge {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.76rem; font-weight: 600; white-space: nowrap; }}
    .badge-strong-bull {{ background: rgba(16,185,129,0.22); color: #34d399; border: 1px solid rgba(16,185,129,0.45); }}
    .badge-bull {{ background: rgba(34,197,94,0.14); color: #86efac; }}
    .badge-strong-bear {{ background: rgba(239,68,68,0.22); color: #f87171; border: 1px solid rgba(239,68,68,0.45); }}
    .badge-bear {{ background: rgba(248,113,113,0.14); color: #fca5a5; }}
    .badge-neutral {{ background: rgba(148,163,184,0.18); color: #cbd5e1; }}
    .tag {{ display: inline-block; background: #0f172a; border: 1px solid #334155; color: #38bdf8; padding: 1px 6px; border-radius: 6px; font-size: 0.74rem; margin: 1px; }}
    .bar-wrap {{ display: flex; align-items: center; gap: 8px; min-width: 130px; }}
    .score-num {{ font-family: Consolas, monospace; width: 46px; direction: ltr; text-align: left; }}
    .bar-bg {{ flex: 1; height: 8px; background: #0f172a; border-radius: 6px; overflow: hidden; }}
    .bar-fill {{ height: 100%; border-radius: 6px; }}
    a {{ color: #7dd3fc; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    footer {{ margin-top: 24px; color: var(--muted); font-size: 0.8rem; text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>لوحة التحليل اليومي للفوركس والمعادن وأزواج العملات</h1>
        <div class="meta">وقت التحديث: {now_str} | {mode_badge} | عدد الأخبار المحللة: {len(news_items)}</div>
      </div>
      <div class="meta">مخصص للتداول اليومي (Intraday) والمضاربة السريعة (Scalping)</div>
    </header>

    <div class="summary-grid">
      <div class="card">
        <h3>الأقوى حالياً (أفضل للشراء)</h3>
        <div>{strong_chips}</div>
      </div>
      <div class="card">
        <h3>الأضعف حالياً (أفضل للبيع)</h3>
        <div>{weak_chips}</div>
      </div>
      <div class="card">
        <h3>قاعدة التداول اليومي السريعة</h3>
        <div class="sub" style="font-size:0.85rem;color:#cbd5e1;">
          ابحث عن الصفقات التي يتوافق فيها <strong>الترتيب الفني</strong> مع <strong>اتجاه الأخبار</strong>
          عبر مطابقة أقوى عملة/معدن مع أضعف عملة، واستخدم مستويات Pivot و R1/S1 كمرجع للدخول وجني الأرباح.
        </div>
      </div>
    </div>

    <h2>أبرز فرص التداول اليومي والمضاربة</h2>
    <div class="opp-grid">
      {opp_cards}
    </div>

    <h2>مقياس قوة العملات والمعادن (Strength Meter)</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>العملة / المعدن</th>
            <th>القوة الفنية</th>
            <th>تأثير الأخبار</th>
            <th>القوة المجمّعة (-100 إلى +100)</th>
            <th>التصنيف</th>
          </tr>
        </thead>
        <tbody>{strength_rows}</tbody>
      </table>
    </div>

    <h2>التحليل الشامل للمعادن وأزواج العملات</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>الأصل</th>
            <th>الفئة</th>
            <th>السعر / التغير</th>
            <th>RSI(14)</th>
            <th>مستويات البيفوت اليومية</th>
            <th>فني</th>
            <th>أخبار</th>
            <th>الاتجاه العام اليومي</th>
            <th>توجيه المضاربة والتوافق</th>
            <th>حالة التذبذب</th>
          </tr>
        </thead>
        <tbody>{asset_rows}</tbody>
      </table>
    </div>

    <h2>أحدث الأخبار الاقتصادية وأخبار المعادن والفوركس المحللة</h2>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>المصدر / التوقيت</th>
            <th>العنوان والملخص</th>
            <th>الأصول المتأثرة</th>
            <th>التأثير</th>
            <th>الأهمية ونبرة السوق</th>
          </tr>
        </thead>
        <tbody>{news_rows}</tbody>
      </table>
    </div>

    <footer>
      تنويه: هذا التقرير مولّد آلياً لأغراض التحليل المعلوماتي ولا يمثل نصيحة استثمارية مباشرة. التزم دائماً بإدارة رأس المال ووقف الخسارة.
    </footer>
  </div>
</body>
</html>
"""
    output_path.write_text(html_doc, encoding="utf-8")


def export_csv(output_path: Path, analyses: List[AssetAnalysis]) -> None:
    if not analyses:
        return
    fieldnames = list(asdict(analyses[0]).keys())
    with output_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for a in analyses:
            writer.writerow(asdict(a))


def print_console_summary(
    analyses: List[AssetAnalysis],
    strengths: List[EntityStrength],
    news_count: int,
    html_path: Path,
    csv_path: Path,
) -> None:
    print("=" * 86)
    print("  ملخص تحليل المعادن والفوركس وأزواج العملات للتداول اليومي والمضاربة")
    print("=" * 86)
    print(f"وقت التشغيل: {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | الأخبار المحللة: {news_count}")
    print("-" * 86)

    print("\n[1] أقوى العملات والمعادن:")
    for s in strengths[:4]:
        print(f"   + {s.code:<4} | القوة: {s.combined_strength:+6.1f} | فني: {s.tech_strength:+6.1f} | أخبار: {s.news_strength:+6.1f} | {s.status}")

    print("\n[2] أضعف العملات والمعادن:")
    for s in reversed(strengths[-4:]):
        print(f"   - {s.code:<4} | القوة: {s.combined_strength:+6.1f} | فني: {s.tech_strength:+6.1f} | أخبار: {s.news_strength:+6.1f} | {s.status}")

    print("\n[3] أبرز فرص اليوم (أعلى زخم وتوافق):")
    top_ops = sorted(
        [a for a in analyses if a.symbol != "DXY"],
        key=lambda x: abs(x.total_score),
        reverse=True,
    )[:6]
    for a in top_ops:
        print(
            f"   * {a.symbol:<6} | السعر: {fmt_price(a.symbol, a.price):<9} | "
            f"التقييم: {a.total_score:+6.1f} | {a.daily_trend} | {a.scalping_bias}"
        )

    print("\n" + "-" * 86)
    print(f"تم حفظ التقرير المرئي (HTML): {html_path.resolve()}")
    print(f"تم حفظ ملف البيانات  (CSV) : {csv_path.resolve()}")
    print("=" * 86)


# ==============================================================================
# 9. نقطة التشغيل الرئيسية (Main Pipeline)
# ==============================================================================

def run_analysis(
    timeframe: str = "1h",
    output_dir: str = ".",
    demo: bool = False,
    telegram_token: str = "",
    telegram_chat_id: str = "",
) -> None:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if demo:
        print("جاري التشغيل في وضع المحاكاة (Demo Mode)...")
        news_items, demo_dfs = generate_demo_data()
    else:
        if not HAS_YFINANCE:
            print("تنبيه: مكتبة yfinance غير مثبتة. قم بتثبيتها عبر: pip install yfinance")
            print("أو شغّل السكربت في وضع المحاكاة عبر: python3 forex_metals_analyzer.py --demo")
            sys.exit(1)
        print("جاري جلب وتحليل أخبار الفوركس والمعادن...")
        news_items = fetch_rss_news()
        demo_dfs = {}

    entity_news = aggregate_entity_news_scores(news_items)
    analyses: List[AssetAnalysis] = []

    print(f"جاري تحليل البيانات الفنية على فريم ({timeframe})...")
    for symbol, cfg in ASSETS_CONFIG.items():
        df = demo_dfs.get(symbol) if demo else fetch_market_data(cfg["ticker"], timeframe=timeframe)
        if df is None or len(df) < 30:
            print(f"   [تخطي] تعذّر جلب بيانات كافية للرمز {symbol} ({cfg['ticker']})")
            continue

        ind = compute_indicators(df)
        tech_score = score_technicals(ind)

        base_news, base_cnt = entity_news.get(cfg["base"], (0.0, 0))
        quote_news, quote_cnt = entity_news.get(cfg["quote"], (0.0, 0))
        if cfg["quote"] == "BASKET":
            pair_news = base_news
            news_cnt = base_cnt
        else:
            pair_news = round(max(-100.0, min(100.0, base_news - quote_news * 0.7)), 1)
            news_cnt = base_cnt + quote_cnt

        total_score = round(0.65 * tech_score + 0.35 * pair_news, 1)
        trend, scalp, alignment, vol_note = classify_trend_and_scalping(
            tech_score, pair_news, ind["rsi14"], ind["atr_pct"], cfg["category"]
        )

        analyses.append(AssetAnalysis(
            symbol=symbol,
            name=cfg["name"],
            category=cfg["category"],
            base=cfg["base"],
            quote=cfg["quote"],
            price=ind["price"],
            daily_change_pct=ind["daily_change_pct"],
            ema20=ind["ema20"],
            ema50=ind["ema50"],
            ema200=ind["ema200"],
            rsi14=ind["rsi14"],
            macd_hist=ind["macd_hist"],
            atr14=ind["atr14"],
            atr_pct=ind["atr_pct"],
            pivot=ind["pivot"],
            r1=ind["r1"],
            s1=ind["s1"],
            tech_score=tech_score,
            news_score=pair_news,
            total_score=total_score,
            daily_trend=trend,
            scalping_bias=scalp,
            alignment=alignment,
            volatility_note=vol_note,
            related_news_count=news_cnt,
        ))

    if not analyses:
        print("لم يتم جلب أي بيانات أسعار. تحقق من اتصال الإنترنت أو جرّب --demo.")
        sys.exit(1)

    strengths = compute_strength_meter(analyses, entity_news)

    html_path = out_dir / "daily_market_report.html"
    csv_path = out_dir / "daily_market_analysis.csv"
    json_path = out_dir / "daily_market_analysis.json"

    generate_html_report(html_path, analyses, strengths, news_items, timeframe, demo)
    export_csv(csv_path, analyses)
    json_path.write_text(
        json.dumps(
            {
                "generated_at": dt.datetime.now().isoformat(),
                "timeframe": timeframe,
                "strengths": [asdict(s) for s in strengths],
                "assets": [asdict(a) for a in analyses],
                "news": [asdict(n) for n in news_items[:30]],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print_console_summary(analyses, strengths, len(news_items), html_path, csv_path)

    # الإرسال التلقائي إلى تيليغرام في حال توفر التوكن ومعرّف المحادثة
    token = telegram_token or os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = telegram_chat_id or os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id:
        print("جاري إرسال ملخص التحليل وملف التقرير إلى تيليغرام...")
        msg = build_telegram_summary(analyses, strengths, len(news_items), timeframe)
        ok_msg = send_telegram_message(token, chat_id, msg)
        ok_doc = send_telegram_document(
            token, chat_id, html_path, caption="التقرير الكامل لتحليل الفوركس والمعادن (افتحه بالمتصفح)"
        )
        if ok_msg and ok_doc:
            print("تم إرسال الرسالة والتقرير إلى تيليغرام بنجاح.")
        else:
            print("تنبيه: حدث خطأ أثناء الإرسال إلى تيليغرام، تحقق من التوكن و Chat ID واتصال الإنترنت.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="سكربت تحليل أخبار وأوضاع المعادن والفوركس للتداول اليومي والمضاربة"
    )
    parser.add_argument(
        "--timeframe",
        default="1h",
        choices=["15m", "30m", "1h", "1d"],
        help="الإطار الزمني للتحليل الفني (الافتراضي: 1h، وللمضاربة السريعة: 15m)",
    )
    parser.add_argument(
        "--output-dir",
        default="./reports",
        help="مجلد حفظ التقارير (HTML / CSV / JSON)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="تشغيل السكربت ببيانات محاكاة للاختبار دون اتصال بالإنترنت",
    )
    parser.add_argument(
        "--telegram-token",
        default="",
        help="توكن بوت تيليغرام من @BotFather (أو عيّن المتغير TELEGRAM_BOT_TOKEN)",
    )
    parser.add_argument(
        "--telegram-chat-id",
        default="",
        help="معرّف حسابك أو قناتك في تيليغرام (أو عيّن المتغير TELEGRAM_CHAT_ID)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_analysis(
        timeframe=args.timeframe,
        output_dir=args.output_dir,
        demo=args.demo,
        telegram_token=args.telegram_token,
        telegram_chat_id=args.telegram_chat_id,
    )
