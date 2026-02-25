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
    {'option_type': 'call', 'side': 'buy', 'qty': 50, 'strike_offset': 0, 'premium': None}
]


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


def plot_custom_payoff(call_df, put_df, chain_data, expiry_date, custom_legs, output_path='payoff_custom.png'):
    try:
        import numpy as np
        import matplotlib.pyplot as plt
    except ImportError:
        print("Plot skipped: install matplotlib and numpy to generate payoff graph.")
        return

    if call_df.empty or put_df.empty:
        print("Plot skipped: call/put data is empty.")
        return

    if not custom_legs:
        print("Plot skipped: CUSTOM_PAYOFF_LEGS is empty.")
        return

    spot = None
    if chain_data and isinstance(chain_data, list):
        spot = chain_data[0].get('underlying_spot_price')
    if spot is None:
        strikes = pd.concat(
            [
                pd.to_numeric(call_df['strike'], errors='coerce'),
                pd.to_numeric(put_df['strike'], errors='coerce')
            ],
            ignore_index=True
        ).dropna()
        if strikes.empty:
            print("Plot skipped: no strike data available.")
            return
        spot = float(strikes.median())

    resolved_legs = []
    for leg in custom_legs:
        resolved = _resolve_custom_leg(leg, call_df, put_df, spot)
        if resolved is not None:
            resolved_legs.append(resolved)

    if not resolved_legs:
        print("Plot skipped: could not resolve any custom leg.")
        return

    strikes_used = [leg['strike'] for leg in resolved_legs]
    min_strike = min(strikes_used)
    max_strike = max(strikes_used)
    low = min(float(spot) * 0.85, min_strike * 0.9)
    high = max(float(spot) * 1.15, max_strike * 1.1)
    underlying_prices = np.linspace(low, high, 400)
    payoff = np.zeros_like(underlying_prices, dtype=float)

    for leg in resolved_legs:
        strike = leg['strike']
        premium = leg['premium']
        qty = leg['qty']

        if leg['option_type'] == 'call':
            intrinsic = np.maximum(underlying_prices - strike, 0)
        else:
            intrinsic = np.maximum(strike - underlying_prices, 0)

        if leg['side'] == 'buy':
            leg_payoff = (intrinsic - premium) * qty
        else:
            leg_payoff = (premium - intrinsic) * qty

        payoff = payoff + leg_payoff

    plt.figure(figsize=(10, 5))
    plt.plot(underlying_prices, payoff, linewidth=2, label='Custom Payoff')
    plt.axhline(0, color='black', linestyle='--', linewidth=1)
    plt.axvline(float(spot), color='gray', linestyle='--', linewidth=1, label=f'Spot {float(spot):.0f}')
    break_evens = _find_break_evens(underlying_prices, payoff)
    for i, be in enumerate(break_evens):
        plt.axvline(be, color='red', linestyle=':', linewidth=1, label='Break-even' if i == 0 else None)

    plt.title(f'NIFTY Custom Payoff ({expiry_date})')
    plt.xlabel('Underlying Price at Expiry')
    plt.ylabel('Profit / Loss')
    plt.grid(alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.show()
    print(f"Payoff graph saved to: {os.path.abspath(output_path)}")
    print("Resolved custom legs:")
    for leg in resolved_legs:
        print(f" - {leg['side'].upper()} {leg['qty']} {leg['option_type'].upper()} K={leg['strike']:.0f} Premium={leg['premium']:.2f}")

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
calldf_tabular = (lambda d: pd.concat([d.drop(columns=['market_data','option_greeks']), pd.json_normalize(d['market_data']), pd.json_normalize(d['option_greeks'])], axis=1))(pd.DataFrame(res['data'])['call_options'].apply(pd.Series))
putdf_tabular = (lambda d: pd.concat([d.drop(columns=['market_data','option_greeks']), pd.json_normalize(d['market_data']), pd.json_normalize(d['option_greeks'])], axis=1))(pd.DataFrame(res['data'])['put_options'].apply(pd.Series))
calldf_tabular = calldf_tabular.merge(    symboldf[['instrument_key', 'tradingsymbol', 'strike']],    on='instrument_key',    how='left')
putdf_tabular = putdf_tabular.merge(    symboldf[['instrument_key', 'tradingsymbol', 'strike']],    on='instrument_key',    how='left')

print(calldf_tabular.head())
plot_custom_payoff(
    calldf_tabular,
    putdf_tabular,
    res.get('data', []),
    expiry,
    CUSTOM_PAYOFF_LEGS
)


























