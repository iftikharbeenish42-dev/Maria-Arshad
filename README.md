# Alloy Material Balance Web App

This converts the supplied command-line Python calculator into a browser-based app.

- **Backend:** Python + Flask (`app.py`)
- **Frontend:** HTML (`templates/index.html`), CSS (`static/style.css`), JavaScript (`static/script.js`)
- Python performs the calculations. The browser sends inputs to Flask through HTTP API endpoints and displays the returned results.

## Run on Windows

1. Install Python 3.9 or newer.
2. Extract this ZIP.
3. Open Command Prompt or PowerShell in the extracted `alloy_web_app` folder.
4. Install Flask:

   ```bash
   py -m pip install -r requirements.txt
   ```

5. Start the app:

   ```bash
   py app.py
   ```

6. Open this address in your browser:

   http://127.0.0.1:5000

## Inputs

- Base metal and purity
- Melt charge weight, or casting weight plus yield
- Target alloying composition, e.g. `Si=7, Mg=0.4, Sr=0.03`
- Master alloys, one per line, e.g. `Al-50Si: Al=50, Si=50`

Every custom master-alloy composition must total exactly 100%. Element names are not restricted to aluminium; enter the base element, target elements, and master-alloy compositions consistently.

## Important

The built-in master-alloy suggestion list is only an example library. The calculator uses the compositions entered by the user. Verify real material certificates before using calculated charge weights in production.

The Flask development server is intended for local testing, not public production hosting.
