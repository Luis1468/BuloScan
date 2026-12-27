from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import BaseModel, Field, field_validator
from urllib.parse import urlsplit
from news.news_fetcher import FUENTES_FIABLES, NewsAPIError
from typing import Optional
import os

from core.database import (
    init_db,
    guardar_noticia,
    guardar_bloque,
    obtener_noticias,
    obtener_estadisticas,
    obtener_blockchain_log,
    buscar_noticias
)
from core.blockchain import BuloScanChain
from news.news_monitor import NewsMonitor
from core.analyzer import analizar_noticia

# API

NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "").strip()


app = FastAPI(
    title="BuloScan API",
    description="Análisis orientativo de indicios en titulares y noticias. La puntuación no verifica los hechos.",
    version="1.0.0"
)

# Instancias globales se crean una vez al arrancar el servidor
cadena    = BuloScanChain()
monitor   = NewsMonitor(api_key=NEWSAPI_KEY)


@app.on_event("startup")
def startup():
    # Se ejecuta automáticamente al arrancar el servidor.
    init_db()
    print("BuloScan API iniciada.")

# Definen qué campos espera la API en las peticiones POST

class TextoRequest(BaseModel):
    # Cuerpo de la petición para analizar un texto libre.
    texto: str
    fuente: Optional[str] = "Desconocida"
    url: Optional[str] = ""


class BusquedaRequest(BaseModel):
    # Cuerpo de la petición para buscar y analizar noticias por tema.
    query: str = Field(min_length=1, max_length=500)
    language: str = Field(default="es", pattern="^(es|en)$")
    max_results: int = Field(default=10, ge=1, le=100)

    @field_validator("query")
    @classmethod
    def validar_tema(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Indica un tema de búsqueda.")
        return value

# ENDPOINTS

@app.get("/")
def root():
    # Sirve el frontend desde la misma carpeta que main.py.
    index = Path(__file__).parent / "index.html"
    return FileResponse(index)

#  ANÁLISIS 

@app.post("/analizar/texto")
def analizar_texto(request: TextoRequest):
    if not request.texto.strip():
        raise HTTPException(status_code=400, detail="El texto no puede estar vacío.")

    dominio = _extraer_dominio(request.url or "")
    # Construimos una noticia artificial con el texto del usuario
    noticia = {
        "titulo":      request.texto[:150],   # Usamos los primeros 150 chars como título
        "descripcion": request.texto,
        "url":         request.url or f"texto-manual-{hash(request.texto)}",
        "fuente":      request.fuente,
        "dominio":     dominio,
        "autor":       "Introducido manualmente",
        "publicada_en": "",
        "imagen_url":  "",
        "es_fiable":   dominio in FUENTES_FIABLES
    }

    resultado = analizar_noticia(noticia)
    _registrar_resultado(resultado)
    return resultado

@app.post("/analizar/busqueda")
def analizar_busqueda(request: BusquedaRequest):
    if not NEWSAPI_KEY:
        raise HTTPException(
            status_code=503,
            detail="Configura NEWSAPI_KEY en el servidor para usar la búsqueda externa."
        )

    # Buscamos artículos por tema
    try:
        noticias = monitor.leer_query_libre(
            query=request.query,
            language=request.language,
            max_results=request.max_results
        )
    except NewsAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if not noticias:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontraron noticias para '{request.query}'."
        )

    # Analizamos cada noticia y registramos el resultado
    resultados = []
    for noticia in noticias:
        resultado = analizar_noticia(noticia)
        _registrar_resultado(resultado)
        resultados.append(resultado)

    return resultados

@app.get("/analizar/monitor")
def analizar_monitor(max_por_sensor: int = Query(default=3, ge=1, le=10)):
    if not NEWSAPI_KEY:
        raise HTTPException(
            status_code=503,
            detail="Configura NEWSAPI_KEY en el servidor para usar la búsqueda externa."
        )

    try:
        noticias  = monitor.leer_todos(max_por_sensor=max_por_sensor)
    except NewsAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    resultados = [analizar_noticia(n) for n in noticias]

    for r in resultados:
        _registrar_resultado(r)

    # Estadísticas rápidas de esta lectura
    falsas      = [r for r in resultados if r["veredicto"] == "FALSA"]
    sospechosas = [r for r in resultados if r["veredicto"] == "SOSPECHOSA"]
    fiables     = [r for r in resultados if r["veredicto"] == "FIABLE"]

    return {
        "total_analizadas": len(resultados),
        "falsas":           len(falsas),
        "sospechosas":      len(sospechosas),
        "fiables":          len(fiables),
        "noticias":         resultados
    }

# HISTORIAL Y ESTADÍSTICAS

@app.get("/noticias")
def listar_noticias(limite: int = Query(default=50, ge=1, le=200)):
    return obtener_noticias(limite=limite)

@app.get("/noticias/buscar")
def buscar(q: str = Query(..., min_length=2)):
    resultados = buscar_noticias(q)
    if not resultados:
        return []
    return resultados

@app.get("/estadisticas")
def estadisticas():
    stats = obtener_estadisticas()
    stats["blockchain_bloques"] = len(cadena)
    stats["blockchain_valida"]  = cadena.is_chain_valid()
    return stats

#  BLOCKCHAIN

@app.get("/blockchain")
def listar_blockchain():
    return {
        "total_bloques": len(cadena),
        "cadena_valida": cadena.is_chain_valid(),
        "bloques":       obtener_blockchain_log()
    }

@app.get("/blockchain/validar")
def validar_blockchain():
    valida = cadena.is_chain_valid()
    return {
        "valida":  valida,
        "mensaje": "Cadena local de esta sesión validada." if valida else "Ha fallado la validación de la sesión."
    }

# CONSULTAS TEMÁTICAS 

@app.get("/sensores")
def listar_sensores():
    return monitor.listar_sensores()

# FUNCIÓN AUXILIAR INTERNA

def _registrar_resultado(resultado):

    # 1. Guardar en SQLite
    guardar_noticia(resultado)

    # 2. Añadir a la cadena de bloques y guardar el bloque en SQLite
    bloque = cadena.add_analysis({
        "titulo":     resultado.get("titulo"),
        "url":        resultado.get("url"),
        "fuente":     resultado.get("fuente"),
        "veredicto":  resultado.get("veredicto"),
        "score_fake": resultado.get("score_fake")
    })
    guardar_bloque(bloque.to_dict())

def _extraer_dominio(url):
    try:
        dominio = urlsplit(url if "://" in url else "//" + url).hostname or ""
        return dominio.removeprefix("www.")
    except ValueError:
        return ""
