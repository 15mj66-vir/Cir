# Dhan API setup — step-by-step guide (Hindi)

**Project:** Akhand Arth Param AI Trading Intelligence Hub  
**Purpose:** Secure, read-only Dhan profile/market-data connection first. No live order placement.

## Current verified engineering state

- The repository already contains a read-only Dhan REST quote/depth adapter at `src/akhand_arth/dhan_feed.py` on the Dhan integration work branch.
- It requires a Dhan Client ID and an active Access Token, plus a separately verified market-data entitlement.
- The adapter does not place, modify, or cancel broker orders.
- REST snapshots are not tick-by-tick WebSocket streaming. A separate WebSocket implementation and entitlement check are still required for streaming.
- The Floot app and Python API service are not yet proven connected end-to-end.

## What the user must do in Dhan Web

Use the official Dhan website in a browser:

1. Open https://web.dhan.co/ and sign in to the correct Dhan account.
2. Open **Profile** (profile/avatar menu).
3. Select **Trading & Data APIs**.
4. Find **Generate Access Token / API Key**.
5. Choose one of the following paths:
   - **Access Token:** generate a token for the immediate connection test. Dhan documentation says this token is valid for 24 hours. It must be renewed when expired.
   - **API Key:** switch/toggle to the API Key option, enter the app name (suggested: `Akhand Arth Param AI`), and follow Dhan's consent flow to generate the API Key and API Secret. Dhan documentation describes this key/secret as valid for 12 months. The key/secret is used to obtain an access token through the consent/browser-login flow.
6. Do not paste the Access Token, API Key, API Secret, PIN, TOTP secret, or one-time OTP into ChatGPT, GitHub, screenshots, or ordinary messages.
7. If Dhan shows the values only once, store them directly in the secure server-side secret manager used by the deployment. Do not save them in source code, a GitHub file, a browser-visible app variable, or a public issue.
8. If you are unsure which option to choose, stop at the selection screen and send a screenshot with all secret values and account identifiers hidden. Do not generate or share secrets in the screenshot.

Official documentation:
- Authentication overview: https://dhanhq.co/docs/v2/authentication/
- Generate access token with TOTP: https://docs.dhanhq.co/api/v2/authentication/generate-token
- API key/secret consent flow: https://docs.dhanhq.co/api/v2/authentication/api-key-generate-consent

## What the engineering operator must configure

Set these only in the backend host's secret/environment settings (never in client/browser code):

- `DHAN_CLIENT_ID` — Dhan Client ID.
- `DHAN_ACCESS_TOKEN` — current access token.
- `DHAN_DATA_ENTITLEMENT_VERIFIED` — must remain `false` until the relevant subscription/permission is independently confirmed.
- `DHAN_API_KEY` and `DHAN_API_SECRET` — only if implementing the API-key consent/refresh flow; keep server-side and do not log them.

The existing Python adapter currently reads `client_id` and `access_token` when constructed; the service wiring and secure secret injection still need to be completed. Do not assume that merely adding environment variables connects the app.

## Safe verification sequence

1. Confirm the backend can read secrets without printing them.
2. Call Dhan's authenticated profile endpoint as a read-only identity/token check.
3. Confirm the response is successful without storing or logging the response's sensitive fields.
4. Confirm the correct market-data subscription/entitlement separately; a valid login token does not prove MCX/NSE/F&O data entitlement.
5. Test one explicitly mapped instrument with a read-only quote/depth request, then verify timestamp, venue, security ID, bid/ask, freshness and source provenance.
6. Keep the data ineligible for trading until entitlement and data-quality checks pass.
7. Test only paper mode. Live broker order endpoints must remain disabled.

## What must not be done

- Never request, copy, display, or commit the user's PIN, OTP, TOTP secret, Access Token, API Key, or API Secret in chat or GitHub.
- Never place a live order as part of connectivity testing.
- Never mark MCX or any segment as connected merely because a token was generated.
- Never mark tick-by-tick/WebSocket streaming as available when only REST snapshots have been tested.
- Never infer market-data entitlement from account login or token validity.

## Status checklist

- [ ] User signed in to Dhan Web.
- [ ] User reached Profile → Trading & Data APIs.
- [ ] Access Token or API Key/Secret path selected.
- [ ] Secret values stored directly in secure backend secrets (not chat/GitHub).
- [ ] Backend secret injection implemented and tested.
- [ ] Authenticated read-only profile check passed.
- [ ] Market-data entitlement independently verified.
- [ ] One read-only instrument snapshot passed freshness/provenance validation.
- [ ] MCX segment separately tested if MCX is required.
- [ ] Floot-to-backend integration smoke test passed.
- [ ] WebSocket streaming separately implemented and tested, if required.

**Until all relevant checks pass, status must remain “not connected / not verified”; live trading remains disabled.**
