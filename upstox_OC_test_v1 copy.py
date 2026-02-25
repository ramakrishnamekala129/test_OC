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
import mysql.connector
from tqdm.asyncio import tqdm_asyncio
from tqdm import tqdm
import time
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
symboldf=symboldf[(symboldf['name']=='NIFTY')]
symboldf=symboldf.sort_values(by='expiry')
expiry=symboldf['expiry'].unique()[0]
symboldf=symboldf[symboldf['expiry']==expiry]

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
    {'option_type': 'call', 'side': 'buy', 'qty': 65, 'strike_offset': 0, 'premium': None}
,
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

    T_exp = days_to_expiry / 252
    T_target = max((days_to_expiry - target_days), 0) / 252

    spot_adj = spot * (1 + spot_shift)

    price_range = np.linspace(spot_adj*0.85, spot_adj*1.15, 50)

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

        # -------- Greeks at current spot --------
        price, delta, gamma, theta, vega = bs_all(
            opt_type, spot_adj, K, r, iv, T_target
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
params = {'instrument_key': 'NSE_INDEX|Nifty 50',
    'expiry_date': expiry#'2025-12-30'
}
headers = {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
    'Authorization': f'Bearer {access_token}'
}
response = requests.get(url, params=params, headers=headers)
res=(response.json())
print(res)
calldf_tabular = (lambda d: pd.concat([d.drop(columns=['market_data','option_greeks']), pd.json_normalize(d['market_data']), pd.json_normalize(d['option_greeks'])], axis=1))(pd.DataFrame(res['data'])['call_options'].apply(pd.Series))
putdf_tabular = (lambda d: pd.concat([d.drop(columns=['market_data','option_greeks']), pd.json_normalize(d['market_data']), pd.json_normalize(d['option_greeks'])], axis=1))(pd.DataFrame(res['data'])['put_options'].apply(pd.Series))
calldf_tabular = calldf_tabular.merge(    symboldf[['instrument_key', 'tradingsymbol', 'strike']],    on='instrument_key',    how='left')
putdf_tabular = putdf_tabular.merge(    symboldf[['instrument_key', 'tradingsymbol', 'strike']],    on='instrument_key',    how='left')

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

price_range, expiry_curve, mtm_curve, greeks = professional_payoff_engine(
    resolved_legs,
    spot,
    expiry,
    target_days=3,
    iv_shift=0.0,
    spot_shift=0.0
)

plot_professional(price_range, expiry_curve, mtm_curve, spot, greeks)

'''
risk = prop_desk_engine(resolved_legs, spot, expiry)

print("\n--- RISK REPORT ---")
for k,v in risk.items():
    print(f"{k}: {v:,.2f}")

print("\n--- STRESS TEST ---")
stress = stress_test(resolved_legs, spot, expiry)
for k,v in stress.items():
    print(k, ":", round(v,2))

pop, ev = monte_carlo_pop(resolved_legs, spot, expiry)

print("\nProbability of Profit:", round(pop*100,2), "%")
print("Expected Value:", round(ev,2))



'''
















