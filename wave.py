"""The momentum team (27 Dec 2026, the owner: teach the agents how a momentum trade is taken). It trades the one kind of momentum that paid in both halves of the test on every NSE share of 2016-2026, the dead ones too; the short ones that lost are written down so that nobody takes them.
In: over the last 21 sessions the share has gone up more than three times what is usual for it, for the first time; it and NIFTY stand above their 200-day averages. At most two new shares a day, the strongest first, thirty in all.
While it lasts: no target and no day of leaving. Out the morning after a close at which half of the best gain has been given back, but never sooner than one and a half usual moves; the first loss limit, 5,000 rupees, works inside the day. Paper only, in an account of its own of 10 lakh."""
import numpy as np
import data as D
from ten import Ten
NAME = dict(MOM="महीने भर का मज़बूत momentum"); Z, FAR, BACK = 3., 1.5, .5
PAST = dict(a="2017–21", b="2022–26", rows=[["Momentum टीम", 13.4, 19.0], ["NIFTY", 14.2, 7.6]], dd=[32.3, 21.9], win=41, days=73)
LESSON = dict(do=["घुसना: 21 दिन में शेयर अपनी आम चाल से 3 गुना ज़्यादा चढ़ा हो, और यह पहली बार हुआ हो।", "शर्त: शेयर और NIFTY, दोनों 200 दिन के औसत से ऊपर हों।", "पकड़ना: जब तक momentum चल रहा है तब तक। कोई लक्ष्य नहीं, कोई तारीख़ नहीं। जाँच में औसतन 73 दिन चला।", "निकलना: सबसे ऊँचे फ़ायदे का आधा लौट जाए तो अगली सुबह बेच दो।", "हद: पहला stop पर नुकसान ₹5,000 तक, वह दिन के अंदर भी काम करता है।"],
    no=["1, 2 और 5 मिनट का momentum: खर्च के बाद घाटा, 100 में से 70 से 80 सौदे हारे।", "1 मिनट में 100–200 पॉइंट की छलाँग के पीछे भागना: अगले 5–15 मिनट में भाव औसतन वापस आया।", "1 घंटे का momentum: 2022–24 में चला, 2025–26 में नहीं टिका।", "गिरावट की तरफ़ का momentum: किसी भी लंबाई पर परीक्षा में पास नहीं हुआ।"])
def look(o, h, l, c, v, t):
    """The signal on a share's last bar, or None. a: 21 sessions' usual move in rupees; the loss limit is one and a half of it."""
    j = len(c) - 1
    if j < 260 or c[j] < 20 or np.median(t[-60:]) < 5e7 or c[j] <= c[-200:].mean(): return None
    r = c[1:] / c[:-1] - 1; w = lambda i: r[i - 61:i - 1].std() * 21 ** .5; q = lambda i: (c[i] / c[i - 21] - 1) / max(w(i), 1e-9)          # usual: the sixty sessions before that day
    return dict(k=["MOM"], c=float(c[j]), a=float(w(j) * c[j]), w=float(w(j)), z=float(q(j)), mom=float(c[j] / c[j - 21] - 1)) if q(j) > Z and q(j - 1) <= Z else None
class Wave(Ten):
    BOOK, KEY, TITLE, NAMES = "WAVE", "wave", "Momentum टीम", NAME; START, RISK, NEW, MAXP, WT, STOP, TRAIL, HOLD, MINF = 1e6, 5000., 2, 30, .10, FAR, 0., 10 ** 6, .1; DAY = .015
    def closed(self, pl): return not pl.get("up") or bool(pl.get("eq")) and self.eq()[0] <= pl["eq"] * (1 - self.DAY)
    def after(self, p, h, l, c, k):
        """The close decides whether the momentum has gone; the stop of the first day stays where it is."""
        p["best"] = max(p["best"], float(c[k])); top = p["best"] / p["e"] - 1; far = max(FAR * p["atr"] / p["e"], BACK * top); p["exit"] = p["e"] * (1 + top - far); p["out"] = bool(c[k] < p["exit"])
    def choose(self, H, day):
        n = self.E.nf["c"] if self.E.nf is not None else []; up = len(n) >= 200 and bool(n[-1] > np.mean(n[-200:])); R = []; m = 0
        for i, s in enumerate(H.names):
            ix, o, h, l, c, v = H.bars(s)
            if not len(ix) or ix[-1] != len(H.days) - 1: continue
            m += 1; r = look(*(np.asarray(x, float) for x in (o, h, l, c, v)), np.nan_to_num(H.X[5][i].astype(float))[ix])
            if r: R.append(dict(r, s=s))
        R.sort(key=lambda r: -r["z"]); self.s.set("wave_plan", dict(day=day.isoformat(), for_=D.next_day(day).isoformat(), g=None, up=up, n=m, found=len(R), rows=R[:12], eq=self.eq()[0]))
    def ev(self): return PAST
    def view(self): return dict(super().view(), up=bool(self.plan().get("up")), lesson=LESSON, exits={p["sym"]: round(p.get("exit", p["stop"]), 2) for p in self.P()})
    def health(self): pl = self.plan(); return dict(day=pl.get("day"), up=pl.get("up"), n=pl.get("n"), found=pl.get("found"), rows=[r["s"] for r in pl.get("rows", [])[:4]], open=len(self.P()), closed=len(self.P("CLOSED")), eq=round(self.eq()[0]), off=self.off())
