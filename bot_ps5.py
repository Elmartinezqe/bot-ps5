import json
import os

import requests
from bs4 import BeautifulSoup

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
PRECIO_MAX = 10000.0  # da igual el precio: avisa con cualquiera

URLS = {
    "PlayStation Direct": "https://direct.playstation.com/es-es/buy-consoles/playstation5-console-1-tb",
    "PlayStation Direct pack": "https://direct.playstation.com/es-es/buy-consoles/playstation5-console-1-tb-two-dualsense-wireless-controllers-bundle",
    "LDLC": "https://www.ldlc.com/es-es/ficha/PB00715075.html",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9",
}


def enviar(texto):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": CHAT_ID, "text": texto}, timeout=15)
    except requests.RequestException as e:
        print("Error enviando a Telegram:", e)


def buscar_ofertas(nodo):
    ofertas = []
    if isinstance(nodo, list):
        for n in nodo:
            ofertas += buscar_ofertas(n)
    elif isinstance(nodo, dict):
        if "price" in nodo and "availability" in nodo:
            ofertas.append(nodo)
        for v in nodo.values():
            if isinstance(v, (dict, list)):
                ofertas += buscar_ofertas(v)
    return ofertas


def consultar(url):
    """Devuelve (precio, en_stock, motivo). Si falla, precio es None."""
    r = requests.get(url, headers=HEADERS, timeout=20)
    if r.status_code != 200:
        return None, None, f"bloqueada o error ({r.status_code})"
    soup = BeautifulSoup(r.text, "html.parser")
    mejor = None
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            datos = json.loads(tag.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for oferta in buscar_ofertas(datos):
            try:
                precio = float(str(oferta["price"]).replace(",", "."))
            except ValueError:
                continue
            en_stock = "InStock" in str(oferta["availability"])
            if mejor is None or (en_stock and not mejor[1]):
                mejor = (precio, en_stock)
    if mejor is None:
        return None, None, "la pagina abre pero no encuentro precio ni stock"
    return mejor[0], mejor[1], ""


def main():
    es_prueba = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    informe = []
    for tienda, url in URLS.items():
        try:
            precio, en_stock, motivo = consultar(url)
        except requests.RequestException:
            precio, en_stock, motivo = None, None, "error de conexion"
        if precio is None:
            informe.append(f"{tienda}: {motivo}")
            continue
        estado = "EN STOCK" if en_stock else "agotada"
        informe.append(f"{tienda}: {precio:.2f} EUR, {estado}")
        if en_stock and precio <= PRECIO_MAX and not es_prueba:
            enviar(f"PS5 disponible en {tienda} por {precio:.2f} EUR\n{url}")
    print("\n".join(informe))
    if es_prueba:
        enviar("Prueba del bot PS5:\n" + "\n".join(informe))


if __name__ == "__main__":
    main()
