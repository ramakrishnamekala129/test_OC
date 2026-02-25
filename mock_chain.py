import json
import math
import scipy.stats as si

def euro_vanilla(S, K, T, r, sigma, option = 'call'):
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    d2 = (math.log(S / K) + (r - 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    if option == 'call':
        result = (S * si.norm.cdf(d1, 0.0, 1.0) - K * math.exp(-r * T) * si.norm.cdf(d2, 0.0, 1.0))
        delta = si.norm.cdf(d1, 0.0, 1.0)
    if option == 'put':
        result = (K * math.exp(-r * T) * si.norm.cdf(-d2, 0.0, 1.0) - S * si.norm.cdf(-d1, 0.0, 1.0))
        delta = -si.norm.cdf(-d1, 0.0, 1.0)
    return result, delta

with open('payoff_data.json', 'r') as f:
    data = json.load(f)

spot = data['spot']
T = 3/365
r = 0.0

new_chain = []
for row in data['iv_data']:
    K = row['strike']
    civ = row.get('call_iv', 15)/100
    piv = row.get('put_iv', 15)/100
    civ = max(civ, 0.01)
    piv = max(piv, 0.01)
    
    cp, cd = euro_vanilla(spot, K, T, r, civ, 'call')
    pp, pd = euro_vanilla(spot, K, T, r, piv, 'put')
    
    # Fake OI clustered around spot
    coi = max((1000 - abs(spot - K)) * 100, 0)
    poi = max((1000 - abs(spot - K)) * 120, 0)
    if K > spot: coi *= 1.5
    else: poi *= 1.5
    
    new_chain.append({
        'strike': K,
        'call_iv': row.get('call_iv', 15),
        'call_ltp': cp,
        'call_delta': cd,
        'call_oi': coi,
        'put_iv': row.get('put_iv', 15),
        'put_ltp': pp,
        'put_delta': pd,
        'put_oi': poi
    })

data['option_chain'] = new_chain
with open('payoff_data.json', 'w') as f:
    json.dump(data, f, indent=2)

print("Updated json")
