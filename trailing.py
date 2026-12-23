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
def demand(bars, opened, entry, last, k=5):
    """Recent hourly demand zone for a share: the newest confirmed swing low under the entry price, then every newer one.
    A swing is confirmed 5 hourly candles later. Zones the price has already lost are skipped; the caller never lowers a stop."""
    x = [b[3] for b in bars]; i0 = next((i for i, b in enumerate(bars) if b[0] >= opened), len(bars)); ok = lambda c: x[c] == min(x[c-k:c+k+1]) and x[c] < last
    new = [x[c] for c in range(max(k, i0), len(x) - k) if ok(c)]
    old = next((x[c] for c in range(min(i0, len(x) - k) - 1, max(k, i0 - 250) - 1, -1) if ok(c) and x[c] < entry), None)
    return max([*new, *([old] if old is not None else [])], default=None)
def lock_stop(stop, avg, first, peak, last, fee, start):
    """Profit lock: once the best price has earned `start` times the first risk, at least half of that best profit (and all charges) is kept."""
    g = peak - avg; new = avg + max(.5 * g, fee)
    return max(stop, new) if avg > first and g >= start * (avg - first) and new < last else stop
CUT, CUT_PAPER = .25, .05   # owner's rule, 23 Dec 2026: leave as soon as a loss begins. Shares: this many daily ATRs under the buying price; options: this share of the first risk.
def cut_stop(avg, first, atr, share, k=CUT): return max(first, avg - k * (atr if share else avg - first)) if avg > first else first
# Owner's permanent rule, 23 Dec 2026: a pullback inside a running trend never ends a trade while it stays inside TRAIL. The stop also trails under each newer confirmed swing low
# (shares: hourly; options: the index zone) and the trade ends only when the price breaks it. 297 breakouts, 2025-26: average win 0.57 R against
# 0.24 R when selling at the first dip; profit factor 1.08 against 0.96. A trade that starts by losing is still cut at once.
TRAIL = .35   # shares, in daily ATRs under the best price: the stop climbs with every new high; a fall larger than this from the top ends the trade.
# Same 297 breakouts: profit factor 1.17 (both halves above 1) against 1.08 with swing lows alone; 0.75-1 ATR was worse, so this number is not certain.
def peak_stop(avg, first, atr, peak, last): s = peak - TRAIL * (atr or 0); return s if atr and avg > first and avg < s < last else None
def structure(bars, opened, last, k=2):
    """Share structure since entry: the highest hourly swing low confirmed by 2 candles. The trade ends when the price loses it (CHoCH)."""
    x = [b[3] for b in bars]; i0 = next((i for i, b in enumerate(bars) if b[0] >= opened), len(bars))
    return max((x[c] for c in range(max(k, i0), len(x) - k) if x[c] == min(x[c-k:c+k+1]) and x[c] < last), default=None)
def turn_stop(stop, avg, first, atr, share, peak, last, fee):
    """Profit turning into loss: after a gain of 0.5 ATR (options: half the first risk) the stop waits at the buying price plus all charges."""
    need = .5 * (atr if share else avg - first)
    return max(stop, avg + fee) if avg > first and need > 0 and peak - avg >= need and avg + fee < last else stop
LOCK = dict(EQ=.5, OPT=1.)   # profit needed before the lock starts, in units of the first risk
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
