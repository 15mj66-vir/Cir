"""Paper broker. An order is not a fill: each order goes NEW > ACK > PARTIAL > FILLED or REJECTED, with spread, slippage, delay, partial fills and charges. The same key never makes a second order."""
import time
MODE = "paper"                                                 # the only mode this app has. In any other mode every entry waits for the owner's yes
def needs_yes(): return MODE != "paper"
SLIP = dict(EQ=.001, COM=.0005, LAB=.01)
def charges(mkt, side, val):
    if mkt == "EQ": return val * (.001 + .0000307 * 1.18 + .000001 + (.00015 if side > 0 else 0)) + (15.93 if side < 0 else 0)      # delivery: STT both ways, exchange fee, stamp, DP
    return min(20, val * .0003) * 1.18 + val * (.000021 * 1.18 + (.0001 if side < 0 else .00002))                                    # commodity futures: brokerage, fee, CTT or stamp
class Paper:
    def __init__(self, db): self.db = db
    def place(self, key, pid, mkt, sym, side, qty, why):
        """side +1 buy, -1 sell. Returns the order; the existing one when the key was used before."""
        o = self.db.one("SELECT * FROM orders WHERE key=?", key)
        if o: return o
        self.db.x("INSERT INTO orders(key,pid,mkt,sym,side,qty,why,status,filled,value,fees,at,note) VALUES(?,?,?,?,?,?,?,'NEW',0,0,0,?,'')", key, pid, mkt, sym, side, qty, why, time.time()); return self.db.one("SELECT * FROM orders WHERE key=?", key)
    def work(self, o, q, bad, lot=1, mult=1):
        """Advance one order with the present quote. Returns the fill (qty, price, fee) or None."""
        if o["status"] in ("FILLED", "REJECTED", "CANCELLED"): return None
        if bad: self.db.x("UPDATE orders SET note=? WHERE id=?", bad, o["id"]); return None
        if o["status"] == "NEW": self.db.x("UPDATE orders SET status='ACK' WHERE id=?", o["id"]); o["status"] = "ACK"; return None          # accepted now, filled at a later look: the delay of a real order
        left = o["qty"] - o["filled"]; n = left
        if o["mkt"] == "EQ" and q.get("vol"): n = max(1, min(left, int(q["vol"] * .02)))                                                     # never more than 2% of the day's traded volume at one look
        px = q["p"] * (1 + o["side"] * SLIP[o["mkt"]]); fee = charges(o["mkt"], o["side"], n * px * mult); f = o["filled"] + n
        self.db.x("INSERT INTO fills(oid,pid,side,qty,price,fee,at) VALUES(?,?,?,?,?,?,?)", o["id"], o["pid"], o["side"], n, px, fee, time.time())
        self.db.x("UPDATE orders SET filled=?,value=value+?,fees=fees+?,status=?,note='' WHERE id=?", f, n * px, fee, "FILLED" if f >= o["qty"] - 1e-9 else "PARTIAL", o["id"]); return n, px, fee
