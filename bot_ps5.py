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

# Si la página muestra alguna de estas frases, se considera agotada
FRASES_AGOTADO = [
    "agotado temporalmente",
    "producto agotado",
    "sin stock",
    "avísame cuando esté disponible",
    "avisame cuando este disponible",
]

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


def enviar_alerta(tienda, titulo, precio, url, imagen):
    texto = (
        f"\U0001F6A8 ¡Alerta de stock - {tienda}! \U0001F6A8\n\n"
        f"\U0001F534 {titulo}\n\n"
        f"\U0001F4B6 Precio: {precio:.2f} EUR\n\n"
        f"\u2705 Enlace: {url}"
    )
    if imagen:
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{TOKEN}/sendPhoto",
                data={"chat_id": CHAT_ID, "photo": imagen, "caption": texto[:1000]},
                timeout=20,
            )
            if r.ok:
                return
        except requests.RequestException as e:
            print("Error enviando foto:", e)
    enviar(texto)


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


def meta(soup, propiedad):
    tag = soup.find("meta", property=propiedad)
    return tag.get("content") if tag and tag.get("content") else None


def consultar(url):
    """Devuelve (precio, en_stock, motivo, titulo, imagen)."""
    r = requests.get(url, headers=HEADERS, timeout=20)
    if r.status_code != 200:
        return None, None, f"bloqueada o error ({r.status_code})", None, None
    soup = BeautifulSoup(r.text, "html.parser")
    titulo = meta(soup, "og:title") or (soup.title.string.strip() if soup.title and soup.title.string else "PS5")
    imagen = meta(soup, "og:image")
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
        return None, None, "la pagina abre pero no encuentro precio ni stock", titulo, imagen
    texto_visible = soup.get_text(" ").lower()
    en_stock = mejor[1] and not any(f in texto_visible for f in FRASES_AGOTADO)
    return mejor[0], en_stock, "", titulo, imagen


def main():
    es_prueba = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    informe = []
    for tienda, url in URLS.items():
        try:
            precio, en_stock, motivo, titulo, imagen = consultar(url)
        except requests.RequestException:
            precio, en_stock, motivo, titulo, imagen = None, None, "error de conexion", None, None
        if precio is None:
            informe.append(f"{tienda}: {motivo}")
            continue
        estado = "EN STOCK" if en_stock else "agotada"
        informe.append(f"{tienda}: {precio:.2f} EUR, {estado}")
        if en_stock and precio <= PRECIO_MAX and not es_prueba:
            enviar_alerta(tienda, titulo, precio, url, imagen)
    print("\n".join(informe))
    if es_prueba:
        enviar("Prueba del bot PS5:\n" + "\n".join(informe))


if __name__ == "__main__":
    main()
