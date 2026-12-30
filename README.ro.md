# MyVodafone România pentru Home Assistant

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/razvanr1)
[![Revolut](https://img.shields.io/badge/Revolut-support-191C1F?logo=revolut&logoColor=white)](https://revolut.me/mirceah6ec)

<img src="custom_components/myvodafone_ro/brand/icon.png" width="96" alt="">

🇬🇧 [English](README.md) · 🇷🇴 Română

Integrare neoficială care aduce în Home Assistant datele din contul tău MyVodafone (vodafone.ro): abonamentul, beneficiile rămase și facturile. Folosește aceleași API-uri ca portalul web `vodafone.ro/ecare`.

> Nu este afiliată cu Vodafone. API-ul nu e public și se poate schimba oricând.

## Ce entități primești

**Pentru fiecare număr / serviciu** (un dispozitiv „Vodafone 07xxxxxxxx”):

| Entitate | Ce arată |
|---|---|
| Abonament | Numele planului; în atribute: preț listă, preț cu reducere, reduceri, beneficii, extraopțiuni |
| Cost lunar abonament | Prețul lunar cu reducere (EUR) |
| Stare serviciu | Activ / Suspendat / Închis |
| Câte un senzor pentru fiecare beneficiu | Date, minute, SMS, roaming SEE etc.: valoarea rămasă (sau „Nelimitat”); în atribute: folosit, total, procent, valabil până la. Numele vin direct de la Vodafone, în română. |
| Resetare beneficii | Data la care se resetează beneficiile |
| Cost extra | Consumul în afara abonamentului (EUR) |

**Pentru fiecare cont de facturare** (un dispozitiv „Vodafone billing account …”):

| Entitate | Ce arată |
|---|---|
| Ultima factură | Suma de plată (RON); în atribute: perioada, detalii pe categorii, istoric 12 luni |
| Scadență factură | Data scadenței |
| Rest de plată | Cât mai e de plătit (RON) |
| Status plată factură | Plătită / Plătită parțial / Neplătită / Restantă |
| Următoarea factură | Data emiterii următoarei facturi |
| Sold cont | Soldul contului |
| Factură de plată (binary) | Pornit când există rest de plată |

Dacă ai mai multe numere sau servicii fixe în același cont, integrarea încearcă să le aducă pe toate.

Datele se actualizează la 30 de minute. Interfața integrării (configurare, nume de entități, stări) e tradusă în română și engleză, după limba setată în Home Assistant.

## Instalare

### HACS
1. HACS → meniul cu trei puncte → *Custom repositories* → adaugă URL-ul acestui repo, tip *Integration*.
2. Instalează „MyVodafone România” și repornește Home Assistant.

### Manual
Copiază folderul `custom_components/myvodafone_ro` în `config/custom_components/` și repornește Home Assistant.

## Configurare

Logarea Vodafone folosește reCAPTCHA, așa că integrarea nu se poate loga singură cu email și parolă. În schimb pornește de la sesiunea ta din browser și apoi o reînnoiește singură.

1. Loghează-te pe [vodafone.ro](https://www.vodafone.ro) (butonul „Intră în contul tău”).
2. Deschide consola browserului (F12 → Console) și rulează:
   ```js
   copy(JSON.parse(JSON.parse(localStorage['persist:root']).auth).baseSSO)
   ```
   Textul (un JSON cu `accessToken` și `refreshToken`) e acum în clipboard.
3. În Home Assistant: *Setări → Dispozitive și servicii → Adaugă integrare → MyVodafone România* și lipește textul.
4. **Închide tab-ul vodafone.ro fără să te deloghezi.** Token-urile se rotesc la fiecare reînnoire, iar browserul și Home Assistant nu pot folosi aceeași sesiune în paralel.

Dacă sesiunea expiră (de exemplu, după ce Home Assistant a fost oprit mult timp), apare o notificare de reautentificare: repetă pașii 1–4.

## Depanare

Activează logurile detaliate în `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.myvodafone_ro: debug
```
