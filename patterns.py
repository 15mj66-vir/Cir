"""Named price-action, candle and structure setups. Each looks only at bars up to the last one. Used by the research and by the app."""
import numpy as np
def ctx(o, h, l, c, atr, e20, e50, e200):
    return dict(o=o, h=h, l=l, c=c, A=atr, e20=e20, e50=e50, e200=e200)
def swings(h, l, i, n=60):
    """Confirmed swing highs and lows (3 bars each side) of the last n bars, oldest first."""
    H, L = [], []
    for j in range(max(3, i - n), i - 2):
        if h[j] >= h[j-3:j+4].max(): H.append((j, h[j]))
        if l[j] <= l[j-3:j+4].min(): L.append((j, l[j]))
    return H, L
def find(X, i):
    """[(key, direction)] of every setup completed on bar i."""
    o, h, l, c, A, e20, e50, e200 = (X[k] for k in ("o", "h", "l", "c", "A", "e20", "e50", "e200")); a = A[i]; out = []; add = lambda k, d: out.append((k, d))
    b, b1, b2 = c[i] - o[i], c[i-1] - o[i-1], c[i-2] - o[i-2]; r = max(h[i] - l[i], 1e-9); up, lo = h[i] - max(o[i], c[i]), min(o[i], c[i]) - l[i]; ut, dt = c[i] > e200[i] and e20[i] > e50[i], c[i] < e200[i] and e20[i] < e50[i]
    fall, rise = c[i-1] < c[i-6] - 1.2 * a, c[i-1] > c[i-6] + 1.2 * a
    if b > 0 > b1 and c[i] > o[i-1] and o[i] <= c[i-1] and b > .5 * a: add("engulf", 1)
    if b < 0 < b1 and c[i] < o[i-1] and o[i] >= c[i-1] and -b > .5 * a: add("engulf", -1)
    if lo > 2 * abs(b) and up < .3 * r and r > .8 * a and fall: add("hammer", 1)
    if up > 2 * abs(b) and lo < .3 * r and r > .8 * a and rise: add("hammer", -1)
    if b2 < -.6 * a and abs(b1) < .35 * a and b > .6 * a and c[i] > (o[i-2] + c[i-2]) / 2: add("star", 1)
    if b2 > .6 * a and abs(b1) < .35 * a and b < -.6 * a and c[i] < (o[i-2] + c[i-2]) / 2: add("star", -1)
    if min(b, b1, b2) > .35 * a and c[i] > c[i-1] > c[i-2]: add("three", 1)
    if max(b, b1, b2) < -.35 * a and c[i] < c[i-1] < c[i-2]: add("three", -1)
    if abs(b) > 1.5 * a and abs(b) > .75 * r: add("big", 1 if b > 0 else -1)
    if h[i-1] < h[i-2] and l[i-1] > l[i-2] and (c[i] > h[i-2] or c[i] < l[i-2]): add("inside", 1 if c[i] > h[i-2] else -1)
    if l[i] > h[i-1] and b > 0: add("gap", 1)
    if h[i] < l[i-1] and b < 0: add("gap", -1)
    H, L = swings(h, l, i)
    if len(H) > 1 and len(L) > 1:
        hh, hl = H[-1][1] > H[-2][1], L[-1][1] > L[-2][1]
        if hh and hl and ut and l[i] <= e20[i] < c[i] and b > 0: add("pull", 1)
        if not hh and not hl and dt and h[i] >= e20[i] > c[i] and b < 0: add("pull", -1)
        if c[i] > H[-1][1] >= c[i-1]: add("bos" if hh and hl else "choch" if not hh and not hl else "break", 1)
        if c[i] < L[-1][1] <= c[i-1]: add("bos" if not hh and not hl else "choch" if hh and hl else "break", -1)
        if not hh and hl and c[i] > H[-1][1] and H[-1][0] > i - 25: add("tri", 1)
        if not hh and hl and c[i] < L[-1][1] and L[-1][0] > i - 25: add("tri", -1)
        j, x = L[-1]; k, y = L[-2]
        if abs(x - y) < .6 * a and j - k >= 6: 
            m = h[k:j+1].max()
            if c[i] > m >= c[i-1] and m - x > 2 * a: add("double", 1)
        j, x = H[-1]; k, y = H[-2]
        if abs(x - y) < .6 * a and j - k >= 6:
            m = l[k:j+1].min()
            if c[i] < m <= c[i-1] and x - m > 2 * a: add("double", -1)
    m, w = l[i-20:i].min(), h[i-20:i].max()
    if l[i] < m < c[i] and b > 0: add("sweep", 1)
    if h[i] > w > c[i] and b < 0: add("sweep", -1)
    p = c[i-5] - c[i-15]; q = h[i-5:i].max() - l[i-5:i].min()
    if p > 3 * a and q < 1.8 * a and c[i] > h[i-5:i].max(): add("flag", 1)
    if p < -3 * a and q < 1.8 * a and c[i] < l[i-5:i].min(): add("flag", -1)
    return out
