# Deploy zonder laptop – alleen met iPhone

Je hebt geen computer nodig om de bot te **gebruiken**.  
Je hebt wel één keer een manier nodig om de code online te zetten.  
Hieronder de makkelijkste gratis opties.

---

## Optie 1 – Render.com (aanbevolen, gratis)

### Wat je nodig hebt
- Een iPhone
- Een gratis GitHub-account (of je kunt de code later uploaden)
- Een gratis Render-account

### Stappen (één keer)

1. Ga op je iPhone naar **github.com** en maak een account (of log in).
2. Maak een nieuwe repository (bijv. `trading-lab`).
3. Upload alle bestanden van deze map naar die repository  
   (via de GitHub-app of de website “Add file → Upload files”).
4. Ga naar **render.com** → Sign up (gratis, met GitHub inloggen is het makkelijkst).
5. Klik **New → Web Service**.
6. Verbind je GitHub-repo.
7. Instellingen:
   - **Name**: trading-lab (of wat je wilt)
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn src.web.app:app --host 0.0.0.0 --port $PORT`
8. Klik **Create Web Service**.

Na 2–5 minuten krijg je een link zoals:
`https://trading-lab-xxxx.onrender.com`

### Op je iPhone
- Open die link in **Safari**
- Tik op **Deel → Zet op beginscherm**
- Klaar. Je hebt nu een app-icoon.

**Let op:** op de gratis tier van Render valt de service na ~15 minuten inactiviteit in slaap.  
De eerste keer dat je hem weer opent duurt het 30–60 seconden. Daarna werkt hij normaal.

---

## Optie 2 – Railway.app

Vergelijkbaar met Render, vaak iets sneller.
1. railway.app → Sign up met GitHub
2. New Project → Deploy from GitHub
3. Start command: `uvicorn src.web.app:app --host 0.0.0.0 --port $PORT`

---

## Optie 3 – Iemand anders met een computer

Als je iemand kent met een laptop/desktop:
- Die persoon start één keer `python run_web.py`
- Jij opent het IP-adres in Safari op je iPhone (zelfde WiFi)

---

## Belangrijk

- Dit blijft **paper trading** (nep-geld).
- De bot draait in de cloud, niet op je iPhone zelf.
- Je iPhone is alleen de afstandsbediening + scherm.
- Geen echt geld wordt gebruikt.

---

## Hulp nodig?

Als je vastloopt bij het uploaden naar GitHub of bij Render, zeg het.  
Ik kan de instructies nog simpeler maken of specifieke stappen uitschrijven.
