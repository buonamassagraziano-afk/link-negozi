from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
import pandas as pd

from geopy.geocoders import Nominatim, options
from geopy.distance import geodesic

import ssl
import certifi

# FIX SSL per macOS/Python: usa bundle certificati certifi
options.default_ssl_context = ssl.create_default_context(cafile=certifi.where())

app = FastAPI()
EXCEL_PATH = "negozi.xlsx"

geolocator = Nominatim(user_agent="link-negozi-app", timeout=10)

def norm(s: str) -> str:
    return str(s).strip().lower().replace(" ", "").replace("_", "").replace("-", "")

def get_col(df: pd.DataFrame, wanted: str):
    """Trova una colonna anche se ha spazi strani (es. 'INDIRIZZO ' o 'GIORNI_ APERTURA')."""
    w = norm(wanted)
    for c in df.columns:
        if norm(c) == w:
            return c
    return None

def geocode_address(address: str):
    loc = geolocator.geocode(address)
    if not loc:
        return None
    return (loc.latitude, loc.longitude)

@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <html>
      <head><meta charset="utf-8"><title>Ricerca Negozi</title></head>
      <body style="font-family: Arial; max-width: 720px; margin: 40px auto;">
        <h2>Trova i 3 negozi più vicini</h2>
        <form method="post" action="/cerca">
          <label>Indirizzo cliente (es: Via Roma 15, Desio)</label><br><br>
          <input name="indirizzo" style="width:100%; padding:10px;" required />
          <br><br>
          <button style="padding:10px 15px;">Cerca</button>
        </form>
      </body>
    </html>
    """

@app.post("/cerca", response_class=HTMLResponse)
def cerca(indirizzo: str = Form(...)):
    try:
        cliente = geocode_address(indirizzo)
        if not cliente:
            return "<p>Indirizzo cliente non trovato.</p><a href='/'>Torna indietro</a>"

        df = pd.read_excel(EXCEL_PATH)

        c_prov = get_col(df, "PROVINCIA")
        c_comu = get_col(df, "COMUNE")
        c_cap  = get_col(df, "CAP")
        c_ind  = get_col(df, "INDIRIZZO")
        c_tel  = get_col(df, "N_TELEFONO")
        c_gio  = get_col(df, "GIORNI_APERTURA")  # gestisce anche 'GIORNI_ APERTURA'
        c_ora  = get_col(df, "ORARI")
        c_sab  = get_col(df, "ORARI_SABATO")

        missing = [name for name, col in [
            ("PROVINCIA", c_prov),
            ("COMUNE", c_comu),
            ("CAP", c_cap),
            ("INDIRIZZO", c_ind),
        ] if col is None]

        if missing:
            return f"<h3>Errore</h3><pre>Colonne mancanti: {missing}\\nColonne trovate: {df.columns.tolist()}</pre><a href='/'>Torna indietro</a>"

        risultati = []

        for _, row in df.iterrows():
            prov = str(row[c_prov]).strip()
            comu = str(row[c_comu]).strip()
            cap  = str(row[c_cap]).strip()
            ind  = str(row[c_ind]).strip()

            # Etichetta “nome” del punto (non avendo NomeNegozio)
            tel = str(row[c_tel]).strip() if c_tel else ""
            nome = f"{ind} - {comu}"
            if tel and tel.lower() != "nan":
                nome += f" (Tel: {tel})"

            indirizzo_pdv = f"{ind}, {cap} {comu} ({prov})"

            coords = geocode_address(indirizzo_pdv)
            if not coords:
                continue

            km = geodesic(cliente, coords).km

            giorni = str(row[c_gio]).strip() if c_gio else ""
            orari = str(row[c_ora]).strip() if c_ora else ""
            sab = str(row[c_sab]).strip() if c_sab else ""

            risultati.append((nome, indirizzo_pdv, km, giorni, orari, sab))

        risultati.sort(key=lambda x: x[2])
        top3 = risultati[:3]

        if not top3:
            return "<p>Nessun punto vendita geocodificabile trovato.</p><a href='/'>Torna indietro</a>"

        rows = ""
        for nome, addr, km, giorni, orari, sab in top3:
            rows += f"""
              <tr>
                <td>{nome}</td>
                <td>{addr}</td>
                <td>{km:.2f}</td>
                <td>{giorni}</td>
                <td>{orari}</td>
                <td>{sab}</td>
              </tr>
            """

        return f"""
        <html>
          <head><meta charset="utf-8"><title>Risultati</title></head>
          <body style="font-family: Arial; max-width: 1100px; margin: 40px auto;">
            <h2>Top 3 più vicini</h2>
            <p><b>Cliente:</b> {indirizzo}</p>
            <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; width:100%;">
              <tr>
                <th>Punto vendita</th><th>Indirizzo</th><th>Km</th>
                <th>Giorni apertura</th><th>Orari</th><th>Orari Sabato</th>
              </tr>
              {rows}
            </table>
            <br>
            <a href="/">Nuova ricerca</a>
          </body>
        </html>
        """

    except Exception as e:
        return f"<h3>Errore</h3><pre>{str(e)}</pre><a href='/'>Torna indietro</a>"
