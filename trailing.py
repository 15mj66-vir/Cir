"""Live trailing: where buyers (demand) or sellers (supply) last held, from hourly swings. Pure functions."""
def swing(bars, k, up, since):
    """Latest confirmed swing low (up) or swing high (down) formed after `since`; it only ever moves with the trade.
    bars: closed hourly (time, open, high, low, close), oldest first. A swing is confirmed k bars later."""
    x = [b[3] if up else -b[2] for b in bars]; best = None
    for c in range(k, len(x) - k):
        if bars[c][0] >= since and x[c] == min(x[c-k:c+k+1]) and (best is None or x[c] > best): best = x[c]
    return None if best is None else best if up else -best
def stock_stop(stop, peak, atr, low, last):
    """4.5 ATR behind the live high, or just under the newest demand zone when that is higher."""
    a = [stop, peak - 4.5 * atr]
    if low is not None and low < last: a.append(low - .25 * atr)
    return max(a)
def premium_stop(stop, avg, peak, ml, start, gap): return max(stop, peak - gap * ml) if peak - avg >= start * ml else stop
def broken(level, up, price): return level is not None and (price < level * .9995 if up else price > level * 1.0005)
def day_atr(bars, n=14):
    """Average true range of the last n sessions, from hourly bars."""
    D = {}
    for d, _, h, l, c in bars: x = D.setdefault(d.date(), [h, l, c]); x[0] = max(x[0], h); x[1] = min(x[1], l); x[2] = c
    v = list(D.values()); r = [max(b[0], a[2]) - min(b[1], a[2]) for a, b in zip(v, v[1:])][-n:]
    return sum(r) / len(r) if r else None
def index_level(bars, k, up, since, spot):
    """ATR trail on the index: 4.5 ATR behind the best price since entry, or the newest higher low / lower high when nearer."""
    z = swing(bars, k, up, since); a = day_atr(bars); b = [x for x in bars if x[0] >= since]
    if not a or spot is None: return z
    t = max([spot] + [x[2] for x in b]) - 4.5 * a if up else min([spot] + [x[3] for x in b]) + 4.5 * a
    return t if z is None else max(z, t) if up else min(z, t)
