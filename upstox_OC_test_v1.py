# -*- coding: utf-8 -*-
"""
Created on Fri Dec 26 08:34:30 2025

@author: ramak
"""
import requests
import nest_asyncio
import asyncio
from playwright.async_api import async_playwright
from urllib.parse import parse_qs, urlparse, quote
import pyotp
import httpx
import pandas as pd
import datetime
from dateutil.relativedelta import relativedelta
import os
import shutil
import mysql.connector
from tqdm.asyncio import tqdm_asyncio
from tqdm import tqdm
import time
import json
import gzip
import math
from pathlib import Path
from urllib.parse import urlencode
nest_asyncio.apply()
import numpy as np
from scipy.stats import norm
import numpy as np
from scipy.stats import norm

def bs_all1(option_type, S, K, r, sigma, T):

    if T <= 0:
        price = max(0, S-K) if option_type=="call" else max(0, K-S)
        return price, 0, 0, 0, 0

    d1 = (np.log(S/K) + (r + 0.5*sigma**2)*T)/(sigma*np.sqrt(T))
    d2 = d1 - sigma*np.sqrt(T)

    if option_type == "call":
        price = S*norm.cdf(d1) - K*np.exp(-r*T)*norm.cdf(d2)
        delta = norm.cdf(d1)
    else:
        price = K*np.exp(-r*T)*norm.cdf(-d2) - S*norm.cdf(-d1)
        delta = -norm.cdf(-d1)

    gamma = norm.pdf(d1)/(S*sigma*np.sqrt(T))
    if option_type == "call":
        theta = (
            -(S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T))
            - r * K * np.exp(-r*T) * norm.cdf(d2)
        )
    else:
        theta = (
            -(S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T))
            + r * K * np.exp(-r*T) * norm.cdf(-d2)
        )

    # 🔥 Convert annual theta → per day
    theta = theta / 365
    vega = S*norm.pdf(d1)*np.sqrt(T)

    return price, delta, gamma, theta, vega


def bs_all(option_type, S, K, r, sigma, T):
    if T <= 0:
        if option_type == "call":
            price = max(0, S - K)
            delta = 1.0 if S > K else 0.0
        else:
            price = max(0, K - S)
            delta = -1.0 if S < K else 0.0
        return price, delta, 0, 0, 0

    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)

    if option_type == "call":
        price = S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
        delta = norm.cdf(d1)
    else:
        price = K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)
        delta = -norm.cdf(-d1)

    gamma = norm.pdf(d1) / (S * sigma * np.sqrt(T))

    if option_type == "call":
        theta = (
            -(S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T))
            - r * K * np.exp(-r * T) * norm.cdf(d2)
        )
    else:
        theta = (
            -(S * norm.pdf(d1) * sigma) / (2 * np.sqrt(T))
            + r * K * np.exp(-r * T) * norm.cdf(-d2)
        )

    theta = theta / 252  # annualized → per calendar day

    vega = S * norm.pdf(d1) * np.sqrt(T) / 100  # per 1% move in vol

    return price, delta, gamma, theta, vega











def bs_price(option_type, S, K, r, sigma, T):
    if T <= 0:
        return max(0, S - K) if option_type == "call" else max(0, K - S)

    d1 = (np.log(S/K) + (r + 0.5*sigma**2)*T) / (sigma*np.sqrt(T))
    d2 = d1 - sigma*np.sqrt(T)

    if option_type == "call":
        return S*norm.cdf(d1) - K*np.exp(-r*T)*norm.cdf(d2)
    else:
        return K*np.exp(-r*T)*norm.cdf(-d1) - S*norm.cdf(-d2)
# ------------------ 🔐 Credentials ------------------ #
API_KEY = 'a24f3517-a6d8-4622-916f-bc664f9b32fe'
SECRET_KEY = '2q1gqkdxx0'
TOTP_KEY = 'YV4SSJZEI2PD4QAKCEAYIHC4NZ2PJ6GI'
MOBILE_NO = '6353854816'
PIN = '260999'
RURL = 'https://127.0.0.1:5000/'
AUTH_URL = f'https://api.upstox.com/v2/login/authorization/dialog?response_type=code&client_id={API_KEY}&redirect_uri={quote(RURL, safe="")}'


fileUrl = 'https://assets.upstox.com/market-quote/instruments/exchange/complete.csv.gz'

# Load and preprocess the symbol data
symboldf = pd.read_csv(fileUrl)
symboldf['expiry'] = pd.to_datetime(symboldf['expiry']).apply(lambda x: x.date())
nifty_master_df = symboldf[(symboldf['name'] == 'NIFTY')].copy()
nifty_master_df = nifty_master_df.sort_values(by='expiry')
expiry = nifty_master_df['expiry'].unique()[0]
symboldf = nifty_master_df[(nifty_master_df['expiry'] == expiry) & (nifty_master_df['instrument_type'] == 'OPTIDX')].copy()

# ------------------ AUTH ------------------ #
def get_access_token(code):
    url = 'https://api.upstox.com/v2/login/authorization/token'
    headers = {'accept': 'application/json', 'Api-Version': '2.0', 'Content-Type': 'application/x-www-form-urlencoded'}
    data = {
        'code': code,
        'client_id': API_KEY,
        'client_secret': SECRET_KEY,
        'redirect_uri': RURL,
        'grant_type': 'authorization_code'
    }
    response = requests.post(url, headers=headers, data=data)
    return response.json().get('access_token')

async def login_upstox():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        async with page.expect_request(f"*{RURL}?code*") as request_info:
            await page.goto(AUTH_URL)
            await page.locator("#mobileNum").fill(MOBILE_NO)
            await page.get_by_role("button", name="Get OTP").click()
            otp = pyotp.TOTP(TOTP_KEY).now()
            await page.locator("#otpNum").fill(otp)
            await page.get_by_role("button", name="Continue").click()
            await page.get_by_label("Enter 6-digit PIN").fill(PIN)
            await page.get_by_role("button", name="Continue").click()
            await page.wait_for_load_state()

        req = await request_info.value
        code = parse_qs(urlparse(req.url).query)['code'][0]
        await context.close()
        await browser.close()
        return code

# ------------------ REQUEST WRAPPER ------------------ #
def make_request(method, url, headers=None, params=None, data=None, retries=3):
    for attempt in range(retries):
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, params=params)
            elif method == 'POST':
                response = requests.post(url, headers=headers, params=params, json=data)
            else:
                raise ValueError('Invalid HTTP method.')

            if response.status_code == 200:
                return response.json()
            else:
                print(f"Retry {attempt+1}/{retries} failed: {response.status_code}")
        except Exception as e:
            print(f"Request error (attempt {attempt+1}): {e}")
        time.sleep(1 + attempt)
    return None


def _pick_price_column(df):
    for col in ['ltp', 'last_price', 'close_price', 'market_price', 'price']:
        if col in df.columns:
            return col
    return None


# Define your own custom legs here.
# Fields:
# - option_type: 'call' or 'put'
# - side: 'buy' or 'sell'
# - qty: positive quantity
# - strike: explicit strike (optional if strike_offset is used)
# - strike_offset: offset from spot for nearest strike selection (optional)
# - premium: premium override (optional; if None, market premium is used)
CUSTOM_PAYOFF_LEGS = [
    {'option_type': 'call', 'side': 'buy', 'qty': 65, 'strike_offset': 0, 'premium': None},
    {'option_type': 'put', 'side': 'buy', 'qty': 65, 'strike_offset': 0, 'premium': None}
]
def resolve_legs_from_chain(custom_legs, call_df, put_df, spot):

    resolved_legs = []

    for leg in custom_legs:
        resolved = _resolve_custom_leg(leg, call_df, put_df, spot)

        if resolved:
            # attach IV from dataframe
            df = call_df if resolved['option_type']=="call" else put_df
            row = df[df['strike'] == resolved['strike']]

            if not row.empty:
                if 'iv' in row.columns:
                    raw_iv = float(row.iloc[0]['iv'])
                elif 'implied_volatility' in row.columns:
                    raw_iv = float(row.iloc[0]['implied_volatility'])
                else:
                    raw_iv = 15.0  # default 15%

                iv = raw_iv / 100 if raw_iv > 1 else raw_iv
            else:
                iv = 0.15

            resolved['iv'] = iv
            resolved_legs.append(resolved)

    return resolved_legs

def _resolve_custom_leg(leg, call_df, put_df, spot):
    option_type = str(leg.get('option_type', '')).lower()
    side = str(leg.get('side', '')).lower()

    try:
        qty = float(leg.get('qty', 1))
    except (TypeError, ValueError):
        return None

    if option_type not in ['call', 'put'] or side not in ['buy', 'sell'] or qty <= 0:
        return None

    option_df = call_df if option_type == 'call' else put_df
    price_col = _pick_price_column(option_df)
    if price_col is None:
        return None

    strike_series = pd.to_numeric(option_df['strike'], errors='coerce').dropna().reset_index(drop=True)
    if strike_series.empty:
        return None

    strike = leg.get('strike')
    if strike is None:
        try:
            offset = float(leg.get('strike_offset', 0))
        except (TypeError, ValueError):
            offset = 0.0
        target_strike = float(spot) + offset
        nearest_idx = (strike_series - target_strike).abs().idxmin()
        strike = float(strike_series.iloc[nearest_idx])
    else:
        try:
            target_strike = float(strike)
        except (TypeError, ValueError):
            return None
        nearest_idx = (strike_series - target_strike).abs().idxmin()
        strike = float(strike_series.iloc[nearest_idx])

    rows = option_df[pd.to_numeric(option_df['strike'], errors='coerce') == strike]
    if rows.empty:
        return None

    market_premium = pd.to_numeric(rows.iloc[0][price_col], errors='coerce')
    premium_override = leg.get('premium')
    if premium_override is None:
        premium = float(market_premium) if pd.notna(market_premium) else None
    else:
        try:
            premium = float(premium_override)
        except (TypeError, ValueError):
            premium = None

    if premium is None:
        return None

    return {
        'option_type': option_type,
        'side': side,
        'qty': qty,
        'strike': strike,
        'premium': premium
    }


def _find_break_evens(x_values, y_values):
    break_evens = []
    for i in range(len(y_values) - 1):
        y1 = y_values[i]
        y2 = y_values[i + 1]
        if y1 == 0:
            break_evens.append(float(x_values[i]))
        elif y1 * y2 < 0:
            x1 = x_values[i]
            x2 = x_values[i + 1]
            x_zero = x1 - y1 * (x2 - x1) / (y2 - y1)
            break_evens.append(float(x_zero))
    return break_evens
def professional_payoff_engine(
    resolved_legs,
    spot,
    expiry_date,
    target_days=3,
    iv_shift=0.0,        # e.g. +0.02 for +2% IV
    spot_shift=0.0,      # e.g. +0.01 for +1% move
    r=0.0
):

    import datetime

    today = datetime.date.today()
    days_to_expiry = max((expiry_date - today).days, 0)

    T_today = days_to_expiry / 365      # for Greeks at current time
    # target_days=0 means target is TODAY (Sensibull default)
    # target_days=N means target is N days from today
    T_target = max((days_to_expiry - target_days), 0) / 365
    if T_target <= 0 and target_days < days_to_expiry:
        T_target = T_today  # fallback: use today's T

    spot_adj = spot * (1 + spot_shift)

    price_range = np.linspace(spot_adj*0.92, spot_adj*1.08, 100)

    expiry_curve = np.zeros_like(price_range)
    mtm_curve = np.zeros_like(price_range)

    portfolio_delta = 0
    portfolio_gamma = 0
    portfolio_theta = 0
    portfolio_vega = 0

    for leg in resolved_legs:

        K = leg["strike"]
        premium = leg["premium"]
        qty = leg["qty"]
        side = leg["side"]
        opt_type = leg["option_type"]

        iv = leg.get("iv", 0.109)
        iv = iv + iv_shift
        iv = max(iv, 0.01)

        # -------- Expiry --------
        if opt_type == "call":
            intrinsic = np.maximum(price_range - K, 0)
        else:
            intrinsic = np.maximum(K - price_range, 0)

        if side == "buy":
            expiry_leg = (intrinsic - premium) * qty
        else:
            expiry_leg = (premium - intrinsic) * qty

        expiry_curve += expiry_leg

        # -------- MTM --------
        mtm_leg = []

        for S in price_range:
            price, delta, gamma, theta, vega = bs_all(
                opt_type, S, K, r, iv, T_target
            )

            if side == "buy":
                mtm_leg.append((price - premium) * qty)
            else:
                mtm_leg.append((premium - price) * qty)

        mtm_curve += np.array(mtm_leg)

        # -------- Greeks at CURRENT time (T_today) --------
        price, delta, gamma, theta, vega = bs_all(
            opt_type, spot_adj, K, r, iv, T_today
        )

        sign = 1 if side == "buy" else -1

        portfolio_delta += delta * qty * sign
        portfolio_gamma += gamma * qty * sign
        portfolio_theta += theta * qty * sign
        portfolio_vega  += vega  * qty * sign

    greeks = {
        "Delta": portfolio_delta,
        "Gamma": portfolio_gamma,
        "Theta": portfolio_theta,
        "Vega": portfolio_vega
    }

    return price_range, expiry_curve, mtm_curve, greeks
def plot_custom_payoff(call_df, put_df, chain_data, expiry_date,
                       custom_legs, output_path='payoff_custom.png',
                       target_days=3):

    import matplotlib.pyplot as plt

    if call_df.empty or put_df.empty or not custom_legs:
        print("Plot skipped: missing data.")
        return

    # ---------------- Spot ---------------- #
    spot = None
    if isinstance(chain_data, list) and len(chain_data) > 0:
        spot = chain_data[0].get('underlying_spot_price')

    if spot is None:
        strikes = pd.concat([
            pd.to_numeric(call_df['strike'], errors='coerce'),
            pd.to_numeric(put_df['strike'], errors='coerce')
        ]).dropna()
        spot = float(strikes.median())

    # ---------------- Resolve Legs ---------------- #
    resolved_legs = []
    for leg in custom_legs:
        resolved = _resolve_custom_leg(leg, call_df, put_df, spot)
        if resolved:
            resolved_legs.append(resolved)

    if not resolved_legs:
        print("No valid legs.")
        return

    # ---------------- Price Range ---------------- #
    strikes_used = [leg['strike'] for leg in resolved_legs]
    low = min(spot * 0.85, min(strikes_used) * 0.9)
    high = max(spot * 1.15, max(strikes_used) * 1.1)

    underlying_prices = np.linspace(low, high, 50)

    expiry_payoff = np.zeros_like(underlying_prices)
    mtm_payoff = np.zeros_like(underlying_prices)

    # ---------------- Time Calculations ---------------- #
    today = datetime.date.today()
    days_to_expiry = max((expiry_date - today).days, 0)
    T_expiry = days_to_expiry / 365
    T_target = max((days_to_expiry - target_days), 0) / 365

    r = 0.0
    default_iv = 0.15

    # ---------------- Calculate Payoffs ---------------- #
    for leg in resolved_legs:

        strike = leg['strike']
        premium = leg['premium']
        qty = leg['qty']
        option_type = leg['option_type']
        side = leg['side']

        # Try pulling IV from dataframe
        df = call_df if option_type == "call" else put_df
        row = df[df['strike'] == strike]
        if 'iv' in row.columns:
            raw_iv = float(row.iloc[0]['iv'])
        elif 'implied_volatility' in row.columns:
            raw_iv = float(row.iloc[0]['implied_volatility'])
        else:
            raw_iv = default_iv * 100  # fallback %

        # 🔥 Convert % to decimal
        iv = raw_iv / 100 if raw_iv > 1 else raw_iv

        # Safety clamp
        iv = max(min(iv, 1.5), 0.01)

        # -------- Expiry payoff -------- #
        if option_type == "call":
            intrinsic = np.maximum(underlying_prices - strike, 0)
        else:
            intrinsic = np.maximum(strike - underlying_prices, 0)

        if side == "buy":
            expiry_leg = (intrinsic - premium) * qty
        else:
            expiry_leg = (premium - intrinsic) * qty

        expiry_payoff += expiry_leg

        # -------- MTM payoff (Target) -------- #
        theo_prices = np.array([
            bs_price(option_type, S, strike, r, iv, T_target)
            for S in underlying_prices
        ])

        if side == "buy":
            mtm_leg = (theo_prices - premium) * qty
        else:
            mtm_leg = (premium - theo_prices) * qty

        mtm_payoff += mtm_leg

    # ---------------- Break-Evens ---------------- #
    break_evens = _find_break_evens(underlying_prices, expiry_payoff)

    # ---------------- Plot ---------------- #
    plt.figure(figsize=(11, 6))

    # Expiry line
    plt.plot(
        underlying_prices,
        expiry_payoff,
        linewidth=2.5,
        color='green',
        label='Expiry Payoff'
    )

    # Target MTM line (BLUE DASHED)
    plt.plot(
        underlying_prices,
        mtm_payoff,
        linestyle='--',
        color='blue',
        linewidth=2,
        label=f'Target MTM (T-{target_days})'
    )

    # Zero line
    plt.axhline(0, color='black', linestyle='--')

    # Spot line
    plt.axvline(spot, color='gray', linestyle='--', label=f'Spot {spot:.0f}')

    # Break-even lines
    for i, be in enumerate(break_evens):
        plt.axvline(be, color='red', linestyle=':', label='Break-even' if i == 0 else None)

    plt.title(f'NIFTY Custom Payoff ({expiry_date})')
    plt.xlabel('Underlying Price')
    plt.ylabel('Profit / Loss')
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.show()

    print(f"Saved to: {os.path.abspath(output_path)}")

def prop_desk_engine(
    resolved_legs,
    spot,
    expiry_date,
    r=0.0,
    iv_shift=0.0,
    target_days=0
):

    import datetime
    import numpy as np

    today = datetime.date.today()
    days_to_expiry = max((expiry_date - today).days, 0)
    T = max((days_to_expiry - target_days), 0) / 365

    portfolio_delta = 0
    portfolio_gamma = 0
    portfolio_theta = 0
    portfolio_vega = 0
    portfolio_value = 0

    for leg in resolved_legs:

        K = leg["strike"]
        premium = leg["premium"]
        qty = leg["qty"]
        side = 1 if leg["side"] == "buy" else -1
        opt_type = leg["option_type"]

        iv = leg.get("iv", 0.1) + iv_shift
        iv = max(iv, 0.01)

        price, delta, gamma, theta, vega = bs_all(
            opt_type, spot, K, r, iv, T
        )

        portfolio_value += (price - premium) * qty * side
        portfolio_delta += delta * qty * side
        portfolio_gamma += gamma * qty * side
        portfolio_theta += theta * qty * side
        portfolio_vega  += vega  * qty * side

    # 🔥 Convert exposures to monetary terms
    delta_exposure = portfolio_delta * spot
    vega_exposure  = portfolio_vega * 0.01   # per 1% IV change
    gamma_exposure = 0.5 * portfolio_gamma * (spot**2)

    risk = {
        "Position Value": portfolio_value,
        "Delta": portfolio_delta,
        "Gamma": portfolio_gamma,
        "Theta (per day)": portfolio_theta,
        "Vega": portfolio_vega,
        "₹ Delta Exposure / 1% move": delta_exposure * 0.01,
        "₹ Vega Exposure / 1% IV": vega_exposure,
        "Convexity Risk (Gamma ₹)": gamma_exposure
    }

    return risk
def stress_test(resolved_legs, spot, expiry_date):

    shocks = [-0.03, -0.02, -0.01, 0, 0.01, 0.02, 0.03]
    results = {}

    for shock in shocks:
        shocked_spot = spot * (1 + shock)

        risk = prop_desk_engine(
            resolved_legs,
            shocked_spot,
            expiry_date
        )

        results[f"{shock*100:.0f}% move"] = risk["Position Value"]

    return results


def monte_carlo_pop(resolved_legs, spot, expiry_date, sims=5000):

    import numpy as np
    import datetime

    today = datetime.date.today()
    days_to_expiry = max((expiry_date - today).days, 0)
    T = days_to_expiry / 365

    returns = []

    for leg in resolved_legs:
        returns.append(leg.get("iv", 0.15))

    iv = np.mean(returns)

    simulated_spots = spot * np.exp(
        ( -0.5 * iv**2 ) * T +
        iv * np.sqrt(T) * np.random.randn(sims)
    )

    profits = []

    for S in simulated_spots:
        total = 0
        for leg in resolved_legs:

            K = leg["strike"]
            premium = leg["premium"]
            qty = leg["qty"]
            side = 1 if leg["side"]=="buy" else -1

            if leg["option_type"]=="call":
                intrinsic = max(0, S-K)
            else:
                intrinsic = max(0, K-S)

            total += (intrinsic - premium) * qty * side

        profits.append(total)

    profits = np.array(profits)

    pop = np.mean(profits > 0)
    expected_value = np.mean(profits)

    return pop, expected_value

def plot_professional(price_range, expiry_curve, mtm_curve, spot, greeks):

    import matplotlib.pyplot as plt

    plt.figure(figsize=(11,6))

    plt.plot(price_range, expiry_curve,
             color='green', linewidth=2.5, label='Expiry')

    plt.plot(price_range, mtm_curve,
             linestyle='--', color='blue', linewidth=2,
             label='Target MTM')

    plt.axhline(0, color='black', linestyle='--')
    plt.axvline(spot, color='gray', linestyle='--',
                label=f"Spot {spot:.0f}")

    plt.title(" Option Payoff Engine")
    plt.xlabel("Underlying Price")
    plt.ylabel("Profit / Loss")
    plt.grid(alpha=0.3)
    plt.legend()

    plt.show()

    print("\nPortfolio Greeks:")
    for k,v in greeks.items():
        print(f"{k}: {v:.4f}")

print("🔐 Logging in to Upstox...")
code = asyncio.run(login_upstox())
access_token = get_access_token(code)
headers = {'Content-Type': 'application/json','accept': 'application/json', 'Authorization': f'Bearer {access_token}'}


import requests
url = 'https://api.upstox.com/v2/option/chain'

today_date = datetime.date.today()
opt_expiries = sorted(
    [d for d in nifty_master_df[nifty_master_df['instrument_type'] == 'OPTIDX']['expiry'].dropna().unique().tolist() if d >= today_date]
)
selected_chain_expiries = opt_expiries[:3] if len(opt_expiries) >= 3 else opt_expiries
if not selected_chain_expiries:
    selected_chain_expiries = [expiry]

headers = {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
    'Authorization': f'Bearer {access_token}'
}

def _tabular_from_chain_payload(chain_payload, expiry_value):
    dfr = pd.DataFrame(chain_payload['data'])
    call_df = (lambda d: pd.concat([
        d.drop(columns=['market_data', 'option_greeks']),
        pd.json_normalize(d['market_data']),
        pd.json_normalize(d['option_greeks'])
    ], axis=1))(dfr['call_options'].apply(pd.Series))
    put_df = (lambda d: pd.concat([
        d.drop(columns=['market_data', 'option_greeks']),
        pd.json_normalize(d['market_data']),
        pd.json_normalize(d['option_greeks'])
    ], axis=1))(dfr['put_options'].apply(pd.Series))

    merge_src = nifty_master_df[
        (nifty_master_df['instrument_type'] == 'OPTIDX') &
        (nifty_master_df['expiry'] == expiry_value)
    ][['instrument_key', 'tradingsymbol', 'strike']].copy()

    call_df = call_df.merge(merge_src, on='instrument_key', how='left')
    put_df = put_df.merge(merge_src, on='instrument_key', how='left')
    return call_df, put_df

all_chain_payloads = {}
all_chain_tabular = {}
for exp_date in selected_chain_expiries:
    params = {
        'instrument_key': 'NSE_INDEX|Nifty 50',
        'expiry_date': exp_date
    }
    response = requests.get(url, params=params, headers=headers)
    payload = response.json()
    if not isinstance(payload, dict) or 'data' not in payload or not payload['data']:
        continue
    all_chain_payloads[str(exp_date)] = payload
    all_chain_tabular[str(exp_date)] = _tabular_from_chain_payload(payload, exp_date)

if not all_chain_payloads:
    raise RuntimeError("No option chain payload returned for selected expiries.")

if str(expiry) not in all_chain_payloads:
    expiry = datetime.date.fromisoformat(sorted(all_chain_payloads.keys())[0])

base_expiry_key = str(expiry)
res = all_chain_payloads[base_expiry_key]
calldf_tabular, putdf_tabular = all_chain_tabular[base_expiry_key]
print(res)
print(calldf_tabular.head())
'''plot_custom_payoff(
    calldf_tabular,
    putdf_tabular,
    res.get('data', []),
    expiry,
    CUSTOM_PAYOFF_LEGS
)
'''
spot = res['data'][0]['underlying_spot_price']

resolved_legs = resolve_legs_from_chain(
    CUSTOM_PAYOFF_LEGS,
    calldf_tabular,
    putdf_tabular,
    spot
)

# target_days=0 means target date is TODAY (like Sensibull default)
price_range, expiry_curve, mtm_curve, greeks = professional_payoff_engine(
    resolved_legs,
    spot,
    expiry,
    target_days=0,
    iv_shift=0.0,
    spot_shift=0.0
)

#plot_professional(price_range, expiry_curve, mtm_curve, spot, greeks)

# ==================== INTERACTIVE HTML PAYOFF CHART ====================
import json
import webbrowser

def export_payoff_json(
    price_range, expiry_curve, mtm_curve, greeks,
    resolved_legs, spot, expiry_date,
    call_df, put_df, target_days=3,
    option_chains_by_expiry=None,
    output_path='payoff_data.json'
):
    """Export all payoff data as JSON for the interactive HTML chart."""

    def _pick_ltp_col(df):
        for col in ['ltp', 'last_price', 'close_price', 'market_price', 'price']:
            if col in df.columns:
                return col
        return None

    def _build_futures_section(call_df, put_df, spot, expiry_date):
        today = datetime.date.today()

        # Use available NIFTY FUTIDX rows from instruments dump for the top Futures block.
        real_rows = []
        fut_src = globals().get('nifty_master_df')
        if isinstance(fut_src, pd.DataFrame) and not fut_src.empty:
            fut_df = fut_src[fut_src['instrument_type'] == 'FUTIDX'].copy()
            if not fut_df.empty:
                fut_df = fut_df.sort_values('expiry')
                fut_df = fut_df.drop_duplicates(subset=['expiry'], keep='first')
                for _, row in fut_df.head(3).iterrows():
                    exp = row['expiry']
                    dte = max((exp - today).days, 0)
                    price = row['last_price'] if pd.notna(row.get('last_price')) else spot
                    real_rows.append({
                        'expiry': str(exp),
                        'days_to_expiry': int(dte),
                        'price': float(price)
                    })
        if not real_rows:
            days_to_exp = max((expiry_date - today).days, 0)
            real_rows = [{
                'expiry': str(expiry_date),
                'days_to_expiry': int(days_to_exp),
                'price': float(spot)
            }]

        call_ltp_col = _pick_ltp_col(call_df)
        put_ltp_col = _pick_ltp_col(put_df)
        if not call_ltp_col or not put_ltp_col:
            return {'real': real_rows, 'synthetic': []}

        cdf = call_df.copy()
        pdf = put_df.copy()
        cdf['strike_num'] = pd.to_numeric(cdf['strike'], errors='coerce')
        pdf['strike_num'] = pd.to_numeric(pdf['strike'], errors='coerce')
        cdf = cdf.dropna(subset=['strike_num', call_ltp_col])
        pdf = pdf.dropna(subset=['strike_num', put_ltp_col])
        if cdf.empty or pdf.empty:
            return {'real': real_rows, 'synthetic': []}

        # Build synthetic futures from put-call parity around ATM and nearby strikes.
        call_map = {}
        for _, row in cdf.iterrows():
            s = float(row['strike_num'])
            if s not in call_map:
                call_map[s] = float(row[call_ltp_col])

        put_map = {}
        for _, row in pdf.iterrows():
            s = float(row['strike_num'])
            if s not in put_map:
                put_map[s] = float(row[put_ltp_col])

        common_strikes = sorted(set(call_map.keys()) & set(put_map.keys()))
        if not common_strikes:
            return {'real': real_rows, 'synthetic': []}

        atm_idx = int(np.argmin(np.abs(np.array(common_strikes, dtype=float) - float(spot))))
        candidate_idxs = [atm_idx + offset for offset in [0, 1, 2, 3]]

        # Prefer weekly-style expiries (non-monthly futures expiries) for synthetic rows.
        syn_expiries = []
        opt_src = globals().get('nifty_master_df')
        if isinstance(opt_src, pd.DataFrame) and not opt_src.empty:
            opt_exp = sorted(opt_src[opt_src['instrument_type'] == 'OPTIDX']['expiry'].dropna().unique().tolist())
            fut_exp = set()
            if isinstance(fut_src, pd.DataFrame) and not fut_src.empty:
                fut_exp = set(fut_src[fut_src['instrument_type'] == 'FUTIDX']['expiry'].dropna().unique().tolist())
            syn_expiries = [d for d in opt_exp if d >= today and d not in fut_exp][:4]
        if not syn_expiries:
            syn_expiries = [expiry_date for _ in range(4)]

        synthetic_rows = []
        for i, idx in enumerate(candidate_idxs):
            if idx < 0 or idx >= len(common_strikes):
                continue
            strike = float(common_strikes[idx])
            call_ltp = float(call_map[strike])
            put_ltp = float(put_map[strike])
            syn_price = strike + call_ltp - put_ltp
            syn_exp = syn_expiries[min(i, len(syn_expiries) - 1)]
            syn_dte = max((syn_exp - today).days, 0)
            synthetic_rows.append({
                'expiry': str(syn_exp),
                'days_to_expiry': int(syn_dte),
                'strike': strike,
                'price': float(syn_price),
                'call_ltp': call_ltp,
                'put_ltp': put_ltp,
                'weekly': True
            })

        return {'real': real_rows, 'synthetic': synthetic_rows}

    # --- OI data per strike (aligned to price_range) ---
    call_oi_list = []
    put_oi_list = []

    # Find the OI column name
    call_oi_col = None
    for col in ['oi', 'open_interest', 'OI']:
        if col in call_df.columns:
            call_oi_col = col
            break

    put_oi_col = None
    for col in ['oi', 'open_interest', 'OI']:
        if col in put_df.columns:
            put_oi_col = col
            break

    # Build OI arrays aligned to price_range strikes
    call_strikes = pd.to_numeric(call_df['strike'], errors='coerce')
    put_strikes = pd.to_numeric(put_df['strike'], errors='coerce')

    for p in price_range:
        # Find nearest strike in call_df
        if call_oi_col and not call_df.empty:
            idx = (call_strikes - p).abs().idxmin()
            nearest_strike = call_strikes.loc[idx]
            if abs(nearest_strike - p) < 100:
                call_oi_list.append(float(call_df.loc[idx, call_oi_col]) if pd.notna(call_df.loc[idx, call_oi_col]) else 0)
            else:
                call_oi_list.append(0)
        else:
            call_oi_list.append(0)

        if put_oi_col and not put_df.empty:
            idx = (put_strikes - p).abs().idxmin()
            nearest_strike = put_strikes.loc[idx]
            if abs(nearest_strike - p) < 100:
                put_oi_list.append(float(put_df.loc[idx, put_oi_col]) if pd.notna(put_df.loc[idx, put_oi_col]) else 0)
            else:
                put_oi_list.append(0)
        else:
            put_oi_list.append(0)

    # --- Break-evens ---
    break_evens = _find_break_evens(price_range.tolist(), expiry_curve.tolist())

    # --- Standard deviation levels ---
    avg_iv = np.mean([leg.get('iv', 0.15) for leg in resolved_legs])
    days_to_exp = max((expiry_date - datetime.date.today()).days, 0)
    daily_vol = avg_iv * spot * np.sqrt(1/365)
    sd_1 = daily_vol * np.sqrt(days_to_exp)

    sd_levels = {
        'minus_2sd': float(spot - 2 * sd_1),
        'minus_1sd': float(spot - sd_1),
        'plus_1sd': float(spot + sd_1),
        'plus_2sd': float(spot + 2 * sd_1),
        'sd_points': float(sd_1),
        'sd_pct': float(sd_1 / spot * 100),
    }

    # --- Max Profit / Max Loss ---
    ep = np.array([float(x) for x in expiry_curve])
    max_profit = float(np.max(ep))
    max_loss = float(np.min(ep))

    # Check if max profit is unlimited (increases at edges)
    max_profit_unlimited = bool(ep[-1] > ep[-2] or ep[0] > ep[1])

    # Total premium paid/received
    total_premium = 0.0
    for leg in resolved_legs:
        sign = 1 if leg['side'] == 'buy' else -1
        total_premium += leg['premium'] * leg['qty'] * sign

    # Reward/Risk ratio (if defined)
    reward_risk = None
    if max_loss != 0:
        reward_risk = abs(max_profit / max_loss)

    # Funds & margins (approximate risk-based margin)
    # Funds needed: net debit (premium paid). Margin needed: worst-case loss from expiry curve.
    funds_needed = max(total_premium, 0.0)
    margin_needed = abs(max_loss) if max_loss < 0 else 0.0
    margin_available = 0.0

    # Booked P&L (optional user input in UI, default 0)
    booked_pnl = 0.0

    # --- POP (Probability of Profit) via simple normal approximation ---
    T_pop = days_to_exp / 365
    if T_pop > 0 and len(break_evens) > 0:
        from scipy.stats import norm as norm_dist
        if len(break_evens) == 1:
            be = break_evens[0]
            d = (np.log(be / spot)) / (avg_iv * np.sqrt(T_pop))
            # For straddles/strangles etc, check direction
            if ep[-1] > 0:  # profit above BE
                pop = float(1 - norm_dist.cdf(d))
            else:
                pop = float(norm_dist.cdf(d))
        elif len(break_evens) == 2:
            be_lo, be_hi = sorted(break_evens)
            d_lo = (np.log(be_lo / spot)) / (avg_iv * np.sqrt(T_pop))
            d_hi = (np.log(be_hi / spot)) / (avg_iv * np.sqrt(T_pop))
            # For long straddle: profit OUTSIDE the breakevens
            if ep[0] > 0:  # profit at extremes
                pop = float(norm_dist.cdf(d_lo) + (1 - norm_dist.cdf(d_hi)))
            else:  # profit between breakevens
                pop = float(norm_dist.cdf(d_hi) - norm_dist.cdf(d_lo))
        else:
            pop = 0.5
    else:
        pop = 0.5

    # --- Projected profit at current spot (target date) ---
    spot_idx = int(np.argmin(np.abs(np.array(price_range) - spot)))
    projected_profit = float(mtm_curve[spot_idx])
    projected_pct = float(projected_profit / abs(total_premium) * 100) if total_premium != 0 else 0.0

    # --- Time Value & Intrinsic Value ---
    total_intrinsic = 0.0
    total_time_value = 0.0
    for leg in resolved_legs:
        K = leg['strike']
        if leg['option_type'] == 'call':
            intr = max(0, spot - K)
        else:
            intr = max(0, K - spot)
        tv = leg['premium'] - intr
        sign = 1 if leg['side'] == 'buy' else -1
        total_intrinsic += intr * leg['qty'] * sign
        total_time_value += tv * leg['qty'] * sign

    def _build_option_chain_rows(cdf, pdf):
        c_strikes = pd.to_numeric(cdf['strike'], errors='coerce')
        p_strikes = pd.to_numeric(pdf['strike'], errors='coerce')
        chain_rows = []
        strikes = sorted(set(
            c_strikes.dropna().astype(int).tolist() +
            p_strikes.dropna().astype(int).tolist()
        ))
        for s in strikes:
            row = {'strike': int(s)}

            c_row = cdf[c_strikes == s]
            if not c_row.empty:
                for col in ['iv', 'implied_volatility']:
                    if col in c_row.columns:
                        val = c_row.iloc[0][col]
                        row['call_iv'] = float(val) if pd.notna(val) else None
                        break
                if 'ltp' in c_row.columns:
                    row['call_ltp'] = float(c_row.iloc[0]['ltp'])
                elif 'last_price' in c_row.columns:
                    row['call_ltp'] = float(c_row.iloc[0]['last_price'])
                if 'oi' in c_row.columns:
                    row['call_oi'] = float(c_row.iloc[0]['oi'])
                if 'delta' in c_row.columns:
                    row['call_delta'] = float(c_row.iloc[0]['delta'])

            p_row = pdf[p_strikes == s]
            if not p_row.empty:
                for col in ['iv', 'implied_volatility']:
                    if col in p_row.columns:
                        val = p_row.iloc[0][col]
                        row['put_iv'] = float(val) if pd.notna(val) else None
                        break
                if 'ltp' in p_row.columns:
                    row['put_ltp'] = float(p_row.iloc[0]['ltp'])
                elif 'last_price' in p_row.columns:
                    row['put_ltp'] = float(p_row.iloc[0]['last_price'])
                if 'oi' in p_row.columns:
                    row['put_oi'] = float(p_row.iloc[0]['oi'])
                if 'delta' in p_row.columns:
                    row['put_delta'] = float(p_row.iloc[0]['delta'])

            chain_rows.append(row)
        return chain_rows

    option_chain = _build_option_chain_rows(call_df, put_df)

    option_chain_by_expiry = {}
    if option_chains_by_expiry:
        for exp_key, pair in option_chains_by_expiry.items():
            try:
                c_df, p_df = pair
                option_chain_by_expiry[str(exp_key)] = _build_option_chain_rows(c_df, p_df)
            except Exception:
                continue
    if not option_chain_by_expiry:
        option_chain_by_expiry[str(expiry_date)] = option_chain

    # --- Legs info ---
    legs_info = []
    for leg in resolved_legs:
        legs_info.append({
            'option_type': leg['option_type'],
            'side': leg['side'],
            'strike': float(leg['strike']),
            'premium': float(leg['premium']),
            'qty': float(leg['qty']),
            'iv': float(leg.get('iv', 0.15)),
        })

    # --- Assemble JSON ---
    futures_section = _build_futures_section(call_df, put_df, spot, expiry_date)

    data = {
        'spot': float(spot),
        'expiry_date': str(expiry_date),
        'target_days': target_days,
        'price_range': [float(x) for x in price_range],
        'expiry_payoff': [float(x) for x in expiry_curve],
        'target_payoff': [float(x) for x in mtm_curve],
        'call_oi': call_oi_list,
        'put_oi': put_oi_list,
        'greeks': {k: float(v) for k, v in greeks.items()},
        'break_evens': [float(x) for x in break_evens],
        'sd_levels': sd_levels,
        'legs': legs_info,
        'option_chain': option_chain,  # replaces iv_data with full chain
        'iv_data': option_chain,       # keep for backward compatibility with bottom panel
        'option_chain_by_expiry': option_chain_by_expiry,
        'max_profit': max_profit,
        'max_profit_unlimited': max_profit_unlimited,
        'max_loss': max_loss,
        'reward_risk': reward_risk,
        'total_premium': total_premium,
        'funds_needed': funds_needed,
        'margin_needed': margin_needed,
        'margin_available': margin_available,
        'booked_pnl': booked_pnl,
        'pop': pop,
        'projected_profit': projected_profit,
        'projected_pct': projected_pct,
        'time_value': total_time_value,
        'intrinsic_value': total_intrinsic,
        'futures_section': futures_section,
    }

    with open(output_path, 'w') as f:
        json.dump(data, f, indent=2)

    print(f"✅ Payoff data exported to: {os.path.abspath(output_path)}")
    return output_path


# =========================== BACKTEST (UPSTOX API) ===========================
UPSTOX_BASE = "https://api.upstox.com"
INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz"


def _upstox_get(path, params=None, token=None, timeout=30):
    if token is None:
        token = os.environ.get("UPSTOX_ACCESS_TOKEN", "")
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"{UPSTOX_BASE}{path}"
    if params:
        url = f"{url}?{urlencode(params)}"
    r = requests.get(url, headers=headers, timeout=timeout)
    return r


def _load_instruments_cache(cache_path="instruments_cache.json"):
    cache_file = Path(cache_path)
    if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < 24 * 3600:
        with cache_file.open("r", encoding="utf-8") as f:
            return json.load(f)

    r = requests.get(INSTRUMENTS_URL, timeout=60)
    r.raise_for_status()
    data = gzip.decompress(r.content).decode("utf-8")
    instruments = json.loads(data)
    with cache_file.open("w", encoding="utf-8") as f:
        json.dump(instruments, f)
    return instruments


def _resolve_underlying_key(symbol, instruments):
    sym = symbol.upper()
    mapping = {
        "NIFTY": "NSE_INDEX|Nifty 50",
        "BANKNIFTY": "NSE_INDEX|Nifty Bank",
        "FINNIFTY": "NSE_INDEX|Nifty Fin Service",
        "MIDCPNIFTY": "NSE_INDEX|Nifty Midcap Select",
    }
    if sym in mapping:
        return mapping[sym]
    for ins in instruments:
        if str(ins.get("symbol", "")).upper() == sym:
            return ins.get("instrument_key")
        if str(ins.get("name", "")).upper() == sym:
            return ins.get("instrument_key")
        if str(ins.get("trading_symbol", "")).upper() == sym:
            return ins.get("instrument_key")
    return None


def _futures_candidates(symbol, instruments):
    sym = symbol.upper()
    res = []
    for ins in instruments:
        it = str(ins.get("instrument_type", "")).upper()
        if it not in ("FUTIDX", "FUTSTK"):
            continue
        name = str(ins.get("name", "")).upper()
        ts = str(ins.get("trading_symbol", "")).upper()
        if sym not in name and sym not in ts:
            continue
        exp = ins.get("expiry") or ins.get("expiry_date") or ins.get("expiryDate")
        if not exp:
            continue
        try:
            exp_d = datetime.date.fromisoformat(str(exp)[:10])
        except Exception:
            continue
        res.append({"instrument_key": ins.get("instrument_key"), "expiry": exp_d})
    return res


def _select_nearest_future(cands, day):
    future = [c for c in cands if c["expiry"] >= day]
    if not future:
        return None
    return sorted(future, key=lambda c: c["expiry"])[0]


def _next_weekly_expiry(d):
    # Weekly expiry on Thursday
    wd = d.weekday()  # Mon=0 ... Sun=6
    days_ahead = (3 - wd) % 7
    if days_ahead == 0:
        return d
    return d + datetime.timedelta(days=days_ahead)


def _get_option_contracts(underlying_key, expiry_date, token, expired=False):
    path = "/v2/option/contract"
    if expired:
        path = "/v2/expired-instruments/option/contract"
    r = _upstox_get(path, params={"instrument_key": underlying_key, "expiry_date": expiry_date}, token=token)
    if r.status_code != 200:
        return []
    return r.json().get("data", []) or []


def _get_fut_contracts(underlying_key, expiry_date, token, expired=False):
    path = "/v2/expired-instruments/future/contract" if expired else "/v2/option/contract"
    if not expired:
        # Futures contracts are in instruments list; use this only for expired futures if needed.
        return []
    r = _upstox_get(path, params={"instrument_key": underlying_key, "expiry_date": expiry_date}, token=token)
    if r.status_code != 200:
        return []
    return r.json().get("data", []) or []


def _select_atm_contracts(contracts, spot):
    def _strike(c):
        return float(c.get("strike_price") or c.get("strike") or c.get("strikePrice") or 0.0)
    ce = [c for c in contracts if str(c.get("option_type") or c.get("type") or "").upper().endswith("CE")]
    pe = [c for c in contracts if str(c.get("option_type") or c.get("type") or "").upper().endswith("PE")]
    if not ce or not pe:
        return None, None
    best = min(ce, key=lambda c: abs(_strike(c) - spot))
    strike = _strike(best)
    ce_sel = min(ce, key=lambda c: abs(_strike(c) - strike))
    pe_sel = min(pe, key=lambda c: abs(_strike(c) - strike))
    return ce_sel, pe_sel


def _fetch_candles(instrument_key, interval, from_date, to_date, token, expired=False, kind="option"):
    if expired:
        if kind == "future":
            path = f"/v2/expired-instruments/future/historical-candle/{instrument_key}/{interval}/{to_date}/{from_date}"
        else:
            path = f"/v2/expired-instruments/option/historical-candle/{instrument_key}/{interval}/{to_date}/{from_date}"
    else:
        path = f"/v3/historical-candle/{instrument_key}/minutes/{interval}/{to_date}/{from_date}"
    r = _upstox_get(path, token=token)
    if r.status_code != 200:
        return []
    return (r.json().get("data", {}) or {}).get("candles", []) or []


def _group_candles_by_day(candles):
    by = {}
    for c in candles:
        ts = c[0]
        dt = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        d = dt.date().isoformat()
        by.setdefault(d, []).append(c)
    return by


def _calc_kpis(trades, equity_curve, start_capital):
    if not trades:
        return dict(cagr=0, max_dd=0, win_rate=0, sharpe=0, avg_pnl=0, avg_duration_days=0)

    pnl_list = [t["pnl"] for t in trades]
    wins = sum(1 for p in pnl_list if p > 0)
    win_rate = wins / len(pnl_list) if pnl_list else 0
    avg_pnl = sum(pnl_list) / len(pnl_list)
    avg_dur = sum(t.get("duration_days", 0) for t in trades) / len(trades)

    # Equity and drawdown
    equity = [p["equity"] for p in equity_curve]
    peak = -1e18
    max_dd = 0
    for e in equity:
        peak = max(peak, e)
        dd = (peak - e)
        max_dd = max(max_dd, dd)

    # Sharpe on trade returns
    returns = [p / start_capital for p in pnl_list]
    if len(returns) > 1:
        mean_r = sum(returns) / len(returns)
        var = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
        std = math.sqrt(var) if var > 0 else 0
        sharpe = (mean_r / std) * math.sqrt(252) if std > 0 else 0
    else:
        sharpe = 0

    # CAGR
    start = equity_curve[0]["t"]
    end = equity_curve[-1]["t"]
    d0 = datetime.datetime.fromisoformat(start)
    d1 = datetime.datetime.fromisoformat(end)
    days = max((d1 - d0).days, 1)
    total_return = (equity[-1] / start_capital) if start_capital > 0 else 0
    cagr = (total_return ** (365 / days) - 1) if total_return > 0 else 0

    return dict(
        cagr=cagr * 100,
        max_dd=max_dd,
        win_rate=win_rate * 100,
        sharpe=sharpe,
        avg_pnl=avg_pnl,
        avg_duration_days=avg_dur
    )


def _histogram(values, buckets=20):
    if not values:
        return []
    vmin, vmax = min(values), max(values)
    if vmin == vmax:
        return [{"bucket": vmin, "count": len(values)}]
    step = (vmax - vmin) / buckets
    hist = [0] * buckets
    for v in values:
        idx = min(int((v - vmin) / step), buckets - 1)
        hist[idx] += 1
    return [{"bucket": round(vmin + i * step, 2), "count": hist[i]} for i in range(buckets)]


def run_backtest_upstox(
    symbol="NIFTY",
    days=90,
    interval=5,
    exit_offset_days=2,
    cost_per_lot=0.0,
    strategy="ATM_STRADDLE",
    output_path="backtest_data.json"
):
    token = os.environ.get("UPSTOX_ACCESS_TOKEN", "")
    result = {
        "meta": {
            "symbol": symbol,
            "start": "",
            "end": "",
            "granularity": f"{interval}m",
            "expiry_rule": "nearest_weekly",
            "exit_offset_days": exit_offset_days,
            "cost_per_lot": cost_per_lot
        },
        "equity_curve": [],
        "trades": [],
        "kpis": {},
        "distributions": {"pnl_hist": [], "dd_hist": []},
        "heatmaps": {"dow_pnl": [], "month_pnl": []}
    }

    if not token:
        result["error"] = "Missing UPSTOX_ACCESS_TOKEN"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2)
        return output_path

    instruments = _load_instruments_cache()
    underlying_key = _resolve_underlying_key(symbol, instruments)
    if not underlying_key:
        result["error"] = "Unable to resolve underlying instrument key"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2)
        return output_path
    fut_cands = _futures_candidates(symbol, instruments)

    end_date = datetime.date.today()
    start_date = end_date - datetime.timedelta(days=int(days))
    result["meta"]["start"] = start_date.isoformat()
    result["meta"]["end"] = end_date.isoformat()

    # Spot candles
    spot_candles = _fetch_candles(underlying_key, interval, start_date.isoformat(), end_date.isoformat(), token, expired=False)
    if not spot_candles:
        result["error"] = "No spot candle data returned"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2)
        return output_path

    spot_by_day = _group_candles_by_day(spot_candles)
    trading_days = sorted(spot_by_day.keys())

    # Caches
    contracts_cache = {}
    candle_cache = {}

    trades = []
    equity_curve = [{"t": f"{start_date.isoformat()}T09:15:00", "equity": equity}]
    start_capital = float(os.environ.get("BACKTEST_START_CAPITAL", "1000000"))
    equity = start_capital

    for d_str in trading_days:
        day = datetime.date.fromisoformat(d_str)
        expiry = _next_weekly_expiry(day)
        expiry_str = expiry.isoformat()

        # Exit day: T-2 trading days before expiry
        days_before = [d for d in trading_days if d < expiry_str]
        if len(days_before) < exit_offset_days:
            continue
        exit_day = days_before[-exit_offset_days]
        if exit_day <= d_str:
            continue

        if expiry_str not in contracts_cache:
            contracts = _get_option_contracts(underlying_key, expiry_str, token, expired=False)
            if not contracts:
                # fallback to expired contracts API (Upstox Plus)
                contracts = _get_option_contracts(underlying_key, expiry_str, token, expired=True)
            contracts_cache[expiry_str] = contracts

        contracts = contracts_cache[expiry_str]
        if not contracts:
            continue

        # Entry spot: open of first candle
        entry_candles = spot_by_day.get(d_str, [])
        if not entry_candles:
            continue
        entry_ts, entry_open = entry_candles[0][0], float(entry_candles[0][1])

        ce, pe = _select_atm_contracts(contracts, entry_open)
        if ce is None or pe is None:
            continue

        legs = []
        for opt in [ce, pe]:
            opt_key = opt.get("instrument_key") or opt.get("instrumentKey")
            if not opt_key:
                continue
            for_day = d_str
            key_entry = (opt_key, for_day)
            if key_entry not in candle_cache:
                c = _fetch_candles(opt_key, interval, for_day, for_day, token, expired=False)
                if not c:
                    c = _fetch_candles(opt_key, interval, for_day, for_day, token, expired=True)
                candle_cache[key_entry] = c
                time.sleep(0.2)
            cands = candle_cache.get(key_entry, [])
            if not cands:
                continue
            entry_price = float(cands[0][1])  # open

            exit_key = (opt_key, exit_day)
            if exit_key not in candle_cache:
                c = _fetch_candles(opt_key, interval, exit_day, exit_day, token, expired=False)
                if not c:
                    c = _fetch_candles(opt_key, interval, exit_day, exit_day, token, expired=True)
                candle_cache[exit_key] = c
                time.sleep(0.2)
            exit_cands = candle_cache.get(exit_key, [])
            if not exit_cands:
                continue
            exit_price = float(exit_cands[-1][4])  # close

            strike = float(opt.get("strike_price") or opt.get("strike") or 0.0)
            opt_type = str(opt.get("option_type") or opt.get("type") or "").upper()
            legs.append({
                "type": opt_type,
                "side": "B",
                "strike": strike,
                "entry": entry_price,
                "exit": exit_price,
                "qty": 65
            })

        if len(legs) < 2:
            continue

        # PnL
        pnl = 0
        entry_cost = 0
        for leg in legs:
            qty = leg["qty"]
            pnl += (leg["exit"] - leg["entry"]) * qty
            entry_cost += leg["entry"] * qty
        pnl -= cost_per_lot * (len(legs))
        pnl_pct = (pnl / entry_cost * 100) if entry_cost else 0

        fut_entry = None
        fut_exit = None
        fut_sel = _select_nearest_future(fut_cands, day)
        if fut_sel and fut_sel.get("instrument_key"):
            fk = fut_sel["instrument_key"]
            # entry
            key_entry = (fk, d_str)
            if key_entry not in candle_cache:
                c = _fetch_candles(fk, interval, d_str, d_str, token, expired=False, kind="future")
                if not c:
                    c = _fetch_candles(fk, interval, d_str, d_str, token, expired=True, kind="future")
                candle_cache[key_entry] = c
                time.sleep(0.2)
            fce = candle_cache.get(key_entry, [])
            if fce:
                fut_entry = float(fce[0][1])
            # exit
            key_exit = (fk, exit_day)
            if key_exit not in candle_cache:
                c = _fetch_candles(fk, interval, exit_day, exit_day, token, expired=False, kind="future")
                if not c:
                    c = _fetch_candles(fk, interval, exit_day, exit_day, token, expired=True, kind="future")
                candle_cache[key_exit] = c
                time.sleep(0.2)
            fcx = candle_cache.get(key_exit, [])
            if fcx:
                fut_exit = float(fcx[-1][4])

        trade = {
            "entry_time": entry_ts,
            "exit_time": exit_cands[-1][0],
            "expiry": expiry_str,
            "strategy": strategy,
            "legs": legs,
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "duration_days": (datetime.date.fromisoformat(exit_day) - day).days,
            "fut_entry": fut_entry,
            "fut_exit": fut_exit
        }
        trades.append(trade)

        equity += pnl
        equity_curve.append({"t": trade["exit_time"], "equity": equity})

    # KPIs and analytics
    kpis = _calc_kpis(trades, equity_curve, start_capital)
    pnl_hist = _histogram([t["pnl"] for t in trades])
    # Drawdown series
    dd_series = []
    peak = -1e18
    for p in equity_curve:
        peak = max(peak, p["equity"])
        dd_series.append(max(0, peak - p["equity"]))
    dd_hist = _histogram(dd_series)

    # Heatmaps
    dow = ["Mon", "Tue", "Wed", "Thu", "Fri"]
    dow_map = {d: [] for d in dow}
    month_map = {}
    for t in trades:
        dt = datetime.datetime.fromisoformat(t["entry_time"])
        dow_map[dow[dt.weekday()] if dt.weekday() < 5 else dow[0]].append(t["pnl"])
        m = dt.strftime("%Y-%m")
        month_map.setdefault(m, []).append(t["pnl"])

    result["equity_curve"] = equity_curve
    result["trades"] = trades
    result["kpis"] = kpis
    result["distributions"] = {"pnl_hist": pnl_hist, "dd_hist": dd_hist}
    result["heatmaps"] = {
        "dow_pnl": [{"dow": k, "avg": (sum(v) / len(v)) if v else 0} for k, v in dow_map.items()],
        "month_pnl": [{"month": k, "avg": (sum(v) / len(v)) if v else 0} for k, v in sorted(month_map.items())]
    }

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)
    return output_path

# Export JSON and open interactive chart
script_dir = os.path.dirname(os.path.abspath(__file__))
json_output = os.path.join(script_dir, 'payoff_data.json')
chart_html = os.path.join(script_dir, 'payoff_chart.html')
chart_backup = os.path.join(script_dir, 'payoff_chart copy.html')
backtest_output = os.path.join(script_dir, 'backtest_data.json')


def _is_valid_html_file(path):
    if not os.path.exists(path):
        return False
    try:
        with open(path, 'rb') as f:
            sample = f.read(8192)
        if not sample:
            return False
        if sample.count(b'\x00') == len(sample):
            return False
        return b'<!DOCTYPE html>' in sample or b'<html' in sample.lower()
    except Exception:
        return False


if not _is_valid_html_file(chart_html) and _is_valid_html_file(chart_backup):
    shutil.copyfile(chart_backup, chart_html)
    print(f"Restored chart HTML from backup: {chart_backup}")

json_path = export_payoff_json(
    price_range, expiry_curve, mtm_curve, greeks,
    resolved_legs, spot, expiry,
    calldf_tabular, putdf_tabular,
    target_days=0,
    option_chains_by_expiry=all_chain_tabular,
    output_path=json_output
)

# Run backtest once at startup (if token is available)
try:
    run_backtest_upstox(
        symbol=os.environ.get("BACKTEST_SYMBOL", "NIFTY"),
        days=int(os.environ.get("BACKTEST_DAYS", "90")),
        interval=int(os.environ.get("BACKTEST_INTERVAL_MINUTES", "5")),
        exit_offset_days=int(os.environ.get("BACKTEST_EXIT_OFFSET_DAYS", "2")),
        cost_per_lot=float(os.environ.get("BACKTEST_COST_PER_LOT", "0")),
        strategy=os.environ.get("BACKTEST_STRATEGY", "ATM_STRADDLE"),
        output_path=backtest_output
    )
except Exception as e:
    with open(backtest_output, "w") as f:
        json.dump({"error": str(e), "meta": {"symbol": os.environ.get("BACKTEST_SYMBOL", "NIFTY")}}, f, indent=2)

# Serve via local HTTP server (avoids file:// CORS issues)
import http.server
import threading

PORT = 8765
os.chdir(script_dir)


class BacktestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/backtest_run"):
            parsed = urlparse(self.path)
            q = parse_qs(parsed.query or "")
            symbol = (q.get("symbol") or ["NIFTY"])[0]
            days = int((q.get("days") or [90])[0])
            interval = int((q.get("interval") or [5])[0])
            exit_offset = int((q.get("exit_offset") or [2])[0])
            cost_per_lot = float((q.get("cost_per_lot") or [0])[0])
            strategy = (q.get("strategy") or ["ATM_STRADDLE"])[0]
            try:
                run_backtest_upstox(
                    symbol=symbol,
                    days=days,
                    interval=interval,
                    exit_offset_days=exit_offset,
                    cost_per_lot=cost_per_lot,
                    strategy=strategy,
                    output_path=backtest_output
                )
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                msg = json.dumps({"status": "error", "error": str(e)}).encode("utf-8")
                self.wfile.write(msg)
            return
        return super().do_GET()


handler = BacktestHandler
httpd = http.server.HTTPServer(('', PORT), handler)
server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
server_thread.start()

print(f"🚀 Payoff chart server running at http://localhost:{PORT}/payoff_chart.html")
print(f"🚀 Backtest page running at http://localhost:{PORT}/backtest.html")
webbrowser.open(f'http://localhost:{PORT}/payoff_chart.html')
print("Press Enter to stop the server...")
input()
httpd.shutdown()
# =======================================================================
