import requests

# URL base de NewsAPI
NEWSAPI_URL = "https://newsapi.org/v2/everything"

# Lista de referencia del prototipo
FUENTES_FIABLES = [
    "elpais.com", "elmundo.es", "bbc.com", "bbc.co.uk",
    "reuters.com", "20minutos.es", "rtve.es", "lavanguardia.com",
    "elconfidencial.com", "abc.es", "marca.com", "expansion.com"
]


class NewsAPIError(Exception):
    """Fallo de la consulta externa sin exponer los datos de acceso."""


class NewsSensor:
    def __init__(self, name, query, api_key, language="es"):
        self.name = name
        self.query = query
        self.api_key = api_key
        self.language = language

    def read(self, max_results=10):
        try:
            response = requests.get(NEWSAPI_URL, params={
                "q": self.query,
                "language": self.language,
                "pageSize": max_results,
                "sortBy": "publishedAt"
            }, headers={"X-Api-Key": self.api_key}, timeout=10)
            response.raise_for_status()
            articulos = response.json().get("articles") or []
            return [self._normalizar(a) for a in articulos if a.get("title")]
        except (requests.exceptions.RequestException, ValueError) as exc:
            raise NewsAPIError(
                "No se pudo consultar NewsAPI. Revisa la conexión, la clave y la cuota."
            ) from exc

    def _normalizar(self, articulo):
        fuente = (articulo.get("source") or {}).get("name", "Desconocida")
        url = articulo.get("url") or ""

        # Extraemos el dominio de la URL para comparar con fuentes fiables
        dominio = self._extraer_dominio(url)

        return {
            "titulo":       articulo.get("title", "Sin título"),
            "descripcion":  articulo.get("description") or "",
            "url":          url,
            "fuente":       fuente,
            "dominio":      dominio,
            "autor":        articulo.get("author", "Desconocido"),
            "publicada_en": articulo.get("publishedAt", ""),
            "imagen_url":   articulo.get("urlToImage", ""),
            "contenido":    articulo.get("content", ""),
            "es_fiable":    dominio in FUENTES_FIABLES  # Pista para el analizador
        }

    def _extraer_dominio(self, url):
        try:
            # Quitamos el protocolo y el www. si existe
            dominio = url.split("//")[-1].split("/")[0]
            dominio = dominio.replace("www.", "")
            return dominio
        except Exception:
            return ""

    def __repr__(self):
        return f"NewsSensor(name='{self.name}', query='{self.query}', language='{self.language}')"
