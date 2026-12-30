# MyVodafone Romania for Home Assistant

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/razvanr1)
[![Revolut](https://img.shields.io/badge/Revolut-support-191C1F?logo=revolut&logoColor=white)](https://revolut.me/mirceah6ec)

<img src="custom_components/myvodafone_ro/brand/icon.png" width="96" alt="">

🇬🇧 English · 🇷🇴 [Română](README.ro.md)

Unofficial integration that brings your MyVodafone (vodafone.ro) account into Home Assistant: your plan, remaining benefits and bills. It uses the same APIs as the `vodafone.ro/ecare` web portal.

> Not affiliated with Vodafone. The API is not public and may change at any time.

## Entities

**For each phone number / service** (a device named "Vodafone 07xxxxxxxx"):

| Entity | What it shows |
|---|---|
| Plan | Plan name; attributes: list price, discounted price, discounts, benefits, extra options |
| Monthly plan cost | Monthly price after discounts (EUR) |
| Service status | Active / Suspended / Closed |
| One sensor per benefit | Data, minutes, SMS, EEA roaming data etc.: remaining amount (or "Unlimited"); attributes: used, total, percent used, valid until. Names come straight from Vodafone, in Romanian. |
| Benefits reset | When the benefits reset |
| Extra charges (outside plan) | Usage billed outside the plan (EUR) |

**For each billing account** (a device named "Vodafone billing account …"):

| Entity | What it shows |
|---|---|
| Latest bill | Amount due (RON); attributes: billing period, breakdown, 12-month history |
| Bill due date | Payment due date |
| Left to pay | Amount still to pay (RON) |
| Bill payment status | Paid / Partially paid / Unpaid / Overdue |
| Next bill date | When the next bill is issued |
| Account balance | Account balance |
| Bill to pay (binary) | On when something is left to pay |

If the account has several numbers or fixed services, the integration tries to pick them all up. Data refreshes every 30 minutes. The integration UI (setup, entity names, states) is translated into English and Romanian and follows your Home Assistant language.

## Installation

### HACS
1. HACS → three-dot menu → *Custom repositories* → add this repository's URL, type *Integration*.
2. Install "MyVodafone România" and restart Home Assistant.

### Manual
Copy `custom_components/myvodafone_ro` to `config/custom_components/` and restart Home Assistant.

## Setup

Vodafone's login uses reCAPTCHA, so the integration cannot log in by itself with email and password. Instead it starts from your browser session and then keeps it alive on its own.

1. Log in at [vodafone.ro](https://www.vodafone.ro) ("Intră în contul tău").
2. Open the browser console (F12 → Console) and run:
   ```js
   copy(JSON.parse(JSON.parse(localStorage['persist:root']).auth).baseSSO)
   ```
   The text (JSON with `accessToken` and `refreshToken`) is now in your clipboard.
3. In Home Assistant: *Settings → Devices & services → Add integration → MyVodafone România*, and paste the text.
4. **Close the vodafone.ro tab without logging out.** Tokens rotate on every refresh, so the browser and Home Assistant cannot share the same session.

If the session expires (for example after Home Assistant was off for a long time), a re-authentication notice appears: repeat steps 1–4.

## Troubleshooting

Enable debug logs in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.myvodafone_ro: debug
```
