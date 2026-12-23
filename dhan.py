"""Small Dhan v2 client. `Unknown` means the request may or may not have reached the broker."""
import base64, datetime as dt, json, threading, time
import requests

class DhanError(Exception):
    def __init__(self, msg, code=""): super().__init__(msg); self.code = code
class Unknown(DhanError): pass

FINAL = {"TRADED", "REJECTED", "CANCELLED", "EXPIRED"}

class Dhan:
    def __init__(self, client_id, token, base="https://api.dhan.co/v2", proxy=None):
        """proxy: a server with a fixed IP address. Orders go through it, because Dhan accepts orders only from a registered IP."""
        self.cid, self.token, self.base = client_id, token, base; self.px = dict(http=proxy, https=proxy) if proxy else None
        self.s = requests.Session(); self._q = 0.0; self._l = threading.Lock()

    def call(self, method, path, body=None, timeout=8):
        h = {"access-token": self.token, "client-id": self.cid, "dhanClientId": self.cid,
             "Content-Type": "application/json", "Accept": "application/json"}
        try:
            r = self.s.request(method, self.base + path, headers=h, json=body, timeout=timeout, proxies=self.px if path.startswith("/orders") else None)
        except (requests.ConnectTimeout, requests.exceptions.ProxyError) as e: raise DhanError("Dhan से जुड़ नहीं पाया") from e
        except requests.RequestException as e: raise Unknown("Dhan का जवाब नहीं आया") from e
        try: j = r.json() if r.text else {}
        except ValueError: j = {}
        if r.status_code >= 500: raise Unknown(f"Dhan server error {r.status_code}")
        if r.status_code >= 400 or (isinstance(j, dict) and j.get("errorCode")):
            j = j if isinstance(j, dict) else {}
            raise DhanError(str(j.get("errorMessage") or j.get("message") or f"HTTP {r.status_code}")[:300], str(j.get("errorCode") or r.status_code))
        return j

    def expiry(self):
        try:
            p = self.token.split(".")[1]; return float(json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))["exp"])
        except Exception: return None

    def profile(self): return self.call("GET", "/profile")
    def funds(self):
        j = self.call("GET", "/fundlimit")
        return float(j.get("availabelBalance", j.get("availableBalance", 0)) or 0)
    def renew(self):
        j = self.call("GET", "/RenewToken")
        t = j.get("accessToken") or j.get("token")
        if not t: raise DhanError("नया token नहीं मिला")
        self.token = t; return t
    def registered_ips(self):
        j = self.call("GET", "/ip/getIP"); j = j.get("data", j) if isinstance(j, dict) else {}
        return [str(j[k]).strip() for k in ("primaryIP", "secondaryIP") if j.get(k)]

    def quotes(self, keys):
        """keys are "SEGMENT:id". Returns {key: {ltp,bid,ask,at,src}}; `at` is the exchange last-trade time or None."""
        body = {}
        for k in keys: seg, i = k.split(":"); body.setdefault(seg, []).append(int(i))
        with self._l:
            w = 1.05 - (time.time() - self._q)
            if w > 0: time.sleep(w)
            self._q = time.time()
        j = self.call("POST", "/marketfeed/quote", body); out = {}
        for seg, m in (j.get("data") or {}).items():
            for i, v in (m or {}).items():
                d = v.get("depth") or {}
                px = lambda side: next((float(x["price"]) for x in d.get(side) or [] if x.get("price") and x.get("quantity")), None)
                try: at = dt.datetime.strptime(v["last_trade_time"], "%d/%m/%Y %H:%M:%S").replace(tzinfo=dt.timezone(dt.timedelta(hours=5.5))).timestamp()
                except Exception: at = None
                if v.get("last_price"): out[f"{seg}:{i}"] = dict(ltp=float(v["last_price"]), bid=px("buy"), ask=px("sell"), at=at, src="Dhan")
        return out

    def expiries(self, und):
        return self.call("POST", "/optionchain/expirylist", dict(UnderlyingScrip=und, UnderlyingSeg="IDX_I")).get("data") or []
    def chain(self, und, expiry):
        d = self.call("POST", "/optionchain", dict(UnderlyingScrip=und, UnderlyingSeg="IDX_I", Expiry=expiry)).get("data") or {}
        return float(d.get("last_price") or 0), {round(float(k)): v for k, v in (d.get("oc") or {}).items()}

    def intraday(self, sec, start, end):
        """5-minute index candles: [(epoch, open, high, low, close)]."""
        j = self.call("POST", "/charts/intraday", dict(securityId=str(sec), exchangeSegment="IDX_I", instrument="INDEX", interval="5", oi=False, fromDate=start, toDate=end))
        j = j.get("data", j); return list(zip(j["timestamp"], j["open"], j["high"], j["low"], j["close"]))
    def place(self, side, key, qty, price, cid, trigger=None):
        """A limit order; with `trigger` a stop-loss order that waits at the exchange until that price trades."""
        seg, sec = key.split(":")
        j = self.call("POST", "/orders", dict(dhanClientId=self.cid, correlationId=cid, transactionType=side, exchangeSegment=seg,
            productType="CNC" if seg == "NSE_EQ" else "MARGIN", orderType="STOP_LOSS" if trigger else "LIMIT", validity="DAY", securityId=sec, quantity=int(qty), disclosedQuantity=0,
            price=float(price), triggerPrice=float(trigger or 0), afterMarketOrder=False))
        if not j.get("orderId"): raise Unknown("order id नहीं मिला")
        return j
    @staticmethod
    def _one(j): return (j[0] if j else {}) if isinstance(j, list) else j
    def order(self, oid): return self._one(self.call("GET", f"/orders/{oid}"))
    def by_cid(self, cid): return self._one(self.call("GET", f"/orders/external/{cid}"))
    def cancel(self, oid): return self.call("DELETE", f"/orders/{oid}")
    def holdings(self):
        j = self.call("GET", "/holdings"); return j if isinstance(j, list) else []
    def positions(self):
        j = self.call("GET", "/positions"); return j if isinstance(j, list) else []
