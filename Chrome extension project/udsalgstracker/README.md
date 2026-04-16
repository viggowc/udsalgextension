 # Udsalgstracker

 Dette projekt er en Chrome extension med en Python-baseret backend til at tracke udsalg og sende notifikationer.

 ## Kom i gang

 **Krav:** Python 3.9 eller nyere skal være installeret (`python3 --version`).

 ### 1. Start backend
 - **macOS:** dobbeltklik på `start.command` i Finder — eller kør `./start.command` i en terminal.
 - **Windows:** dobbeltklik på `start.bat` — eller kør `start.bat` i cmd/PowerShell.
 - **Linux:** kør `./start.command` i en terminal.

 Første gang oprettes der et `.venv`/ og afhængighederne installeres (~10 sekunder). Næste gange starter backend'en med det samme på `http://127.0.0.1:8000`.

 > **Bemærk (ZIP-download fra GitHub):** hvis du henter projektet som ZIP i stedet for at bruge `git clone`, fjerner macOS den eksekverbare flag på `start.command`. Kør `chmod +x start.command` én gang i terminalen, så virker det som normalt.

 ### 2. Indlæs Chrome-extensionen
 1. Åbn `chrome://extensions` i Chrome.
 2. Slå **Developer mode** til (øverst til højre).
 3. Klik **Load unpacked** og vælg mappen `extension/`.

 Extension'en er nu installeret og taler med backend'en på localhost. Klik på extension-ikonet for at se aktuelle udsalg.

 ## Projektstruktur

 - `extension/`: Chrome extension-kode
	 - `manifest.json`
	 - `background/`
	 - `popup/`
	 - `assets/`
 - `backend/`: Python backend
	 - `database/`
	 - `main.py/`
	 - `notifier/`
	 - `scraper/`
 - `requirements.txt`: Python-pakker
 - `.env`: hemmelige værdier (API-nøgler, mailoplysninger)
 - `.env.example`: eksempel på miljøvariabler
 - `.gitignore`: filer og mapper der ikke skal i versionsstyring

 ## Fase 1: Fundament

 Denne fase indeholder:
 - Projektstruktur på plads
 - Basale krav til Python-pakker
 - Git-ignorering af hemmelige filer
 - `.env.example` som reference

 ## Næste skridt

 Når fundamentet er klar, kan du begynde at implementere:
 1. Chrome extension manifest og UI
 2. Python backend scraper og notifikationslogik
 3. Kommunikation mellem extension og backend
