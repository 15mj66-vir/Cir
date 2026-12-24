"""Runs the micro lab: reads the books slowly all day, rebuilds every engine's reading, checks each engine against the price ten minutes later, and changes the engines' weights only in the evening and only when the new ones did better on trades of the day they had not seen."""
import collections, math, threading, time, traceback
import numpy as np
import anatomy as AN, data as D, microdata as MD, micro as MC, micromath as X
NAMES = dict(imb="Depth Imbalance", micro="Microprice", ofi="Multi-Level OFI", acc="Flow Acceleration", delta="Volume Delta", total="कुल order का झुकाव", run="Imbalance Persistence", absorb="Absorption", queue="Queue Depletion", big="Large Trade Cluster", press="One-Sided Pressure", vwap="VWAP से दूरी", diverge="Flow Divergence")
AHEAD, MINN = 600, 200
class Lab:
    def __init__(self, E): self.E = E; self.s = E.s; self.feed = MD.Feed(E); self.F = {}; o = self.s.get("micro_last") or {}; self.Fold = o.get("F") or {}; self.fat = o.get("at"); self.R = {}; self.at = 0; self.sec = 0; self.venue = []; self.rl = self.s.get("micro_rl") or {}; self.mem = self.s.get("micro_mem") or {}; self.ver = self.s.get("micro_ver") or [dict(v=1, at=time.time(), w={k: 1 / len(NAMES) for k in NAMES}, why="शुरुआत: सबका वज़न बराबर")]; self.wait = collections.deque(); self.day = []; self.err = {}; self.beat = 0; self.seen = {}
    @property
    def W(self): return self.ver[-1]["w"]
    # ---------- the live loop ----------
    def run(self):
        time.sleep(35)
        while True:
            try: self.step(); self.err.pop("सूक्ष्म लैब", None)
            except Exception as e: self.err["सूक्ष्म लैब"] = f"{type(e).__name__}: {e}"[:120]; traceback.print_exc()
            self.beat = time.time(); time.sleep(4 if D.nse_open() else 60)
    def runslow(self):
        time.sleep(50)
        while True:
            try:
                self.feed.slow()
                if D.nse_open() or time.time() - self.at > 600 or not self.R: self.build()
            except Exception as e: self.err["धीमा डेटा"] = f"{type(e).__name__}"; traceback.print_exc()
            time.sleep(60)
    def step(self):
        n = D.now()
        if D.nse_open(n):
            self.feed.books(); self.E.tape.add(self.feed.b); self.compute(); self.judge()
        elif self.F and n.time() >= D.dt.time(15, 32): self.evening()
    def compute(self):
        F = {}
        with self.feed.lock: B = {s: list(q) for s, q in self.feed.b.items() if q and time.time() - q[-1]["t"] < 240}
        for s, q in B.items():
            m = X.flow(q)
            if m: F[s] = m; self.policy(s, q)
        self.F = F
        if F: self.Fold, self.fat = F, time.time()
        if F and self.feed.due("save", 300): self.save()
    def save(self): self.s.set("micro_last", dict(at=self.fat, F=self.Fold)); self.s.set("micro_mem", self.mem); self.s.set("micro_rl", self.rl)
    # ---------- learning ----------
    def policy(self, s, q):
        """Waiting at the bid against buying at once, by spread: what each really cost six looks later. The reward is in ticks saved."""
        if len(q) < 9: return
        a, L = q[-7], q[-6:]
        if self.seen.get("p" + s) == a["t"]: return
        self.seen["p" + s] = a["t"]
        t = a["tick"]; w = (a["ap"][0] - a["bp"][0]) / t; m = X.mid(a); hit = any(x["bp"][0] < a["bp"][0] for x in L); now = a["ap"][0] - m; late = (a["bp"][0] if hit else L[-1]["ap"][0]) - m; k = ("1" if w < 1.5 else "2" if w < 2.5 else "3+") + (" ख़रीद भारी" if X.imbalance(sum(a["bq"]), sum(a["aq"])) > 0 else " बिक्री भारी"); o = self.rl.get(k) or [0., 0]; o[1] += 1; o[0] += ((now - late) / t - o[0]) / min(o[1], 2000); self.rl[k] = o
    def judge(self):
        t = time.time()
        for s, m in self.F.items():
            if t - self.seen.get(s, 0) >= 60: self.seen[s] = t; self.wait.append((t, s, m["mid"], m["tick"], X.engines(m)))
        while self.wait and t - self.wait[0][0] >= AHEAD:
            a, s, p, k, e = self.wait.popleft(); m = self.F.get(s)
            if not m or t - a > AHEAD + 240: continue
            r = (m["mid"] / p - 1) * 1e4
            if abs(m["mid"] - p) < k / 2: continue
            self.day.append((a, e, r)); T = self.mem.setdefault("n", {})
            for n, v in e.items():
                if abs(v) >= .2: z = T.setdefault(n, [0, 0, 0.]); z[0] += 1; z[1] += (v > 0) == (r > 0); z[2] += math.copysign(1, v) * r
    def fused(self, m, w=None):
        w = w or self.W; e = X.engines(m); T = sum(w.values()) or 1; return sum(w.get(k, 0) * v for k, v in e.items()) / T
    def evening(self):
        """New weights come from the first two thirds of the day's cases and must beat the present ones on the last third."""
        d = D.now().date().isoformat()
        if self.mem.get("day") == d: return
        self.mem["day"] = d; C = sorted(self.day, key=lambda c: c[0]); self.day = []; self.F = {}; self.wait.clear(); K = list(NAMES)
        def hit(w, L): v = [(sum(w[k] * e.get(k, 0) for k in K), r) for _, e, r in L]; v = [(a, r) for a, r in v if abs(a) > .05 * sum(w.values())]; return (float(np.mean([(a > 0) == (r > 0) for a, r in v])), len(v)) if v else (0., 0)
        if len(C) >= MINN:
            q = len(C) * 2 // 3; gap = C[q][0]; A, B = [c for c in C if c[0] < gap - AHEAD], C[q:]; w = {}
            for k in K: z = [(e[k] > 0) == (r > 0) for _, e, r in A if abs(e.get(k, 0)) >= .2]; h = (sum(z) + 50) / (len(z) + 100); w[k] = .7 * self.W.get(k, 0) + .3 * max(0., h - .48)
            T = sum(w.values()) or 1; w = {k: v / T for k, v in w.items()}; (a, n), (b, _) = hit(w, B), hit(self.W, B); self.mem["last"] = dict(d=d, n=len(C), old=round(b * 100, 1), new=round(a * 100, 1), took=a > b)
            if a > b: self.ver = (self.ver + [dict(v=self.ver[-1]["v"] + 1, at=time.time(), w=w, hit=a, why=f"{d}: अनदेखे {n} नमूनों पर {b * 100:.0f}% से {a * 100:.0f}%")])[-12:]
            elif len(self.ver) > 1 and b < .48: self.ver.append({**self.ver[-2], "v": self.ver[-1]["v"] + 1, "at": time.time(), "why": f"{d}: नया वज़न कमज़ोर ({b * 100:.0f}%), पिछला वापस"})
            self.s.set("micro_ver", self.ver)
        for z in (self.mem.get("n") or {}).values(): z[0], z[1], z[2] = z[0] * .97, z[1] * .97, z[2] * .97
        self.save()
    def skill(self): return {k: dict(n=int(v[0]), hit=round(100 * v[1] / v[0], 1), bp=round(v[2] / v[0], 2)) for k, v in (self.mem.get("n") or {}).items() if v[0] >= 1}
    # ---------- the readings ----------
    def build(self):
        t = time.time(); x = MC.Ctx(self); R = {}
        if D.nse_open(x.n) and self.feed.due("bse", 300):
            try: import arena as AR; q = AR.spark([s + z for s in MD.CORE for z in (".NS", ".BO")]); self.venue = [(s, q[s + ".NS"]["p"], q[s + ".BO"]["p"]) for s in MD.CORE if s + ".NS" in q and s + ".BO" in q]
            except Exception: pass
        for g, gn, M in MC.PARTS:
            for nm, src, al, f in M:
                k = MC.INDEX[nm]; r = dict(id=k, n=nm, g=g, src=src, al=al)
                if isinstance(f, tuple): R[nm] = dict(r, st="same", of=f[1]); continue
                try: v, w = f(x); r.update(st="ok", v=None if v is None else round(float(np.clip(np.nan_to_num(v), -1, 1)), 2), w=str(w))
                except MC.Wait as e: r.update(st="wait", v=None, w=str(e))
                except MC.No as e: r.update(st="no", v=None, w=str(e))
                except Exception as e: r.update(st="err", v=None, w=f"हिसाब रुका: {type(e).__name__}"); self.err[nm] = f"{type(e).__name__}: {e}"[:80]
                else: self.err.pop(nm, None)
                R[nm] = r
        for r in R.values():
            if r["st"] == "same": o = R[r["of"]]; r.update(st=o["st"], v=o["v"], w=o["w"], src=o["src"], al=o["al"])
        self.R = R; self.sc = []
        for n, h, f, w in MC.SCEN:
            try: S = f(x); self.sc.append(dict(n=n, h=h, on=bool(S), s=S[:6], w=w))
            except Exception as e: self.sc.append(dict(n=n, h=h, on=None, s=[], w=str(e) if isinstance(e, MC.Wait) else "डेटा नहीं"))
        self.M = {k: self.masters(k) for k in MC.TEAM}; self.at = time.time(); self.sec = round(self.at - t, 1)
    def masters(self, k):
        """Each master weighs its engines, counts who disagrees and says how far it can be trusted."""
        out = []
        for i, (n, E) in enumerate(MC.TEAM[k][1]):
            P = [self.R[e] for e in (z.strip() for z in E.split(","))]; ok = [p for p in P if p["st"] == "ok"]; V = [p["v"] for p in ok if p["v"] is not None and abs(p["v"]) >= .1]; v = float(np.mean(V)) if V else 0.; bad = sum(np.sign(a) != np.sign(v) for a in V) if V else 0; rel = len(ok) / len(P) * (1 - .5 * bad / max(len(V), 1)) * (.6 if any(p["src"] == "book" for p in P) else .8); m = max(ok, key=lambda p: abs(p["v"] or 0), default=None)
            out.append(dict(id=n.split()[0] if n.startswith("MM-") else f"{'WH' if k == 'whale' else 'RA'}-{i + 1:03d}", n=n[7:] if n.startswith("MM-") else n, v=round(v, 2), say=MC.arrow(v) if V else "दिशा नहीं, जानकारी" if ok else "इंतज़ार", w=m["w"] if m else P[0]["w"], ev=[[p["n"], p["st"], p["v"]] for p in P], bad=int(bad), rel=round(100 * rel), exp=max((MC.SRC[p["src"]][1] for p in ok), default=0), action="research_only"))
        return out
    # ---------- the agent that may trade ----------
    def confirm(self, s):
        """The order book's word on a buy that the chart already offers. Returns (yes, reason)."""
        m = self.F.get(s)
        if not m or m["n"] < 12 or time.time() - m["t"] > 150: return None, "order book की काफ़ी झलकें नहीं"
        v = self.fused(m); f = X.fragile(m)
        if f > .5: return False, f"किताब नाज़ुक है ({f * 100:.0f}/100)"
        if m["sp"] > 12 and m["spt"] > 2: return False, f"spread बड़ा है ({m['sp']:.0f} bp)"
        if v < .2: return False, f"order flow साथ नहीं ({v:+.2f})"
        return True, f"order flow {v:+.2f}, पहल {m['delta']:+.2f}, OFI {m['ofi']:+.2f}, नाज़ुकता {f * 100:.0f}/100"
    # ---------- screen ----------
    def health(self):
        """Counts only: how many engines answer, what is stopped, how many books are being read."""
        c = collections.Counter(r["st"] for r in self.R.values()); return dict(engines=dict(c), age=int(time.time() - self.at) if self.at else None, stopped=sorted({**self.err, **self.feed.err}), books=len(self.F), looks=self.feed.seen, judged=len(self.day), version=self.ver[-1]["v"])
    def view(self):
        n = D.now(); live = bool(self.F); F = self.F or self.Fold; R = self.R; c = collections.Counter(r["st"] for r in R.values()); sk = self.skill(); fm = lambda s, m: dict(s=s, px=m["px"], sc=round(self.fused(m), 2), imb=round(m["imb"], 2), ofi=round(m["ofi"], 2), mp=round(m["micro"], 2), d=round(m["delta"], 2), ab=round(X.absorb(m), 2), fr=round(100 * X.fragile(m)), sp=round(m["sp"], 1), n=m["n"], bw=m["wallp"], aw=m["awallp"])
        return dict(at=self.at, sec=self.sec, open=D.nse_open(n), live=live, fat=self.fat, total=len(R), c=dict(c), groups=[dict(k=g, n=gn, rows=[{a: R[m[0]].get(a) for a in ("id", "n", "st", "v", "w", "src", "al")} for m in M if m[0] in R]) for g, gn, M in MC.PARTS] if R else [], src={k: [v[0], v[1], v[2]] for k, v in MC.SRC.items()}, masters=[dict(k=k, n=MC.TEAM[k][0], rows=getattr(self, "M", {}).get(k, [])) for k in MC.TEAM], scen=getattr(self, "sc", []), books=sorted((fm(s, m) for s, m in F.items()), key=lambda z: -z["sc"]), skill=[dict(k=NAMES[k], w=round(100 * self.W.get(k, 0), 1), **(sk.get(k) or dict(n=0, hit=None, bp=None))) for k in NAMES], ver=[dict(v=z["v"], at=z["at"], why=z["why"]) for z in self.ver[::-1][:5]], last=self.mem.get("last"), rl={k: [round(v[0], 2), v[1]] for k, v in self.rl.items()}, anat=AN.view(), ac=AN.count(), feeds=[dict(n=k, at=v) for k, v in self.feed.ok.items()], err={**self.err, **self.feed.err}, met=self.metrics(), test=TEST)
    def metrics(self):
        r = getattr(self.E.arena, "Rs", None); a = [v for k, L in (r or {}).items() if k not in ("ml", "hunter") for v in L]
        return X.metrics(a) if len(a) > 20 else None
import microsig as MS
TEST = dict(rows=MS.ALL, why=MS.WHY, a="जून 2018", b="दिसंबर 2026")
