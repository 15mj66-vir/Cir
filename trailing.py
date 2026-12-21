"""Live trailing: where buyers (demand) or sellers (supply) last held, from hourly swings. Pure functions."""
def swing(bars, k, up, since):
    """Latest confirmed swing low (up) or swing high (down) formed after `since`; it only ever moves with the trade.
    bars: closed hourly (time, open, high, low, close), oldest first. A swing is confirmed k bars later."""
    x = [b[3] if up else -b[2] for b in bars]; best = None
    for c in range(k, len(x) - k):
        if bars[c][0] >= since and x[c] == min(x[c-k:c+k+1]) and (best is None or x[c] > best): best = x[c]
    return None if best is None else best if up else -best
def day_low(low, k=5):
    """Confirmed daily demand zones (swing lows), newest first. The last k sessions are never used: they are not confirmed yet."""
    for c in range(len(low) - 1 - k, max(k, len(low) - 125) - 1, -1):
        if low[c] == min(low[c-k:c+k+1]): yield low[c]
def new_day_low(low, dates, first, k=5):
    """Newest demand zone confirmed on or after the entry day; older ones were already judged when the first stop was placed."""
    for c in range(len(low) - 1 - k, k - 1, -1):
        if dates[c + k] < first: return None
        if low[c] == min(low[c-k:c+k+1]): return low[c]
    return None
def first_stop(low, price, atr):
    """Just under the most recent demand zone that is at least 1 ATR below the price. None when it is missing or over 8 ATR away."""
    for z in day_low(low):
        if z - .25 * atr <= price - atr: s = z - .25 * atr; return s if price - s <= 8 * atr else None
    return None
def zone_stop(stop, zone, atr, last): return max(stop, zone - .25 * atr) if zone is not None and zone < last else stop
def premium_stop(stop, avg, peak, ml, start, gap): return max(stop, peak - gap * ml) if peak - avg >= start * ml else stop
def broken(level, up, price): return level is not None and price is not None and (price < level if up else price > level)
def day_atr(bars, n=14):
    """Average true range of the last n sessions, from hourly bars."""
    D = {}
    for d, _, h, l, c in bars: x = D.setdefault(d.date(), [h, l, c]); x[0] = max(x[0], h); x[1] = min(x[1], l); x[2] = c
    v = list(D.values()); r = [max(b[0], a[2]) - min(b[1], a[2]) for a, b in zip(v, v[1:])][-n:]
    return sum(r) / len(r) if r else None
def index_level(bars, k, up, opened, spot):
    """Stop level on the index: just beyond the recent demand (CALL) or supply (PUT) zone, moving with each newer zone.
    At entry the zone must be 0.6 ATR away; without one, 4.5 ATR behind the best price."""
    a = day_atr(bars)
    if not a or spot is None: return None
    sg = 1 if up else -1; x = [sg * (b[3] if up else b[2]) for b in bars]; e = max((i for i, b in enumerate(bars) if b[0] <= opened), default=0); px = sg * bars[e][4]; lv = None
    for c in range(e - k, max(e - 250, k) - 1, -1):
        if x[c] == min(x[c-k:c+k+1]) and x[c] <= px - .6 * a: lv = x[c] - .1 * a; break
    for c in range(max(k, e - 7), len(x) - k):
        if c + k > e and x[c] == min(x[c-k:c+k+1]): lv = x[c] - .1 * a if lv is None else max(lv, x[c] - .1 * a)
    if lv is None: lv = max([sg * spot] + [sg * (b[2] if up else b[3]) for b in bars[e+1:]]) - 4.5 * a
    return sg * lv
