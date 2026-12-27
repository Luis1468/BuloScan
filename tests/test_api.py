"""Pruebas locales. Las llamadas a NewsAPI se simulan sin usar credenciales."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch, Mock

from fastapi.testclient import TestClient
from requests.exceptions import Timeout

import main
from core import database
from core.blockchain import BuloScanChain
from news.news_monitor import NewsMonitor


class PruebaAPI(TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "DB_NAME", Path(tmp) / "data" / "test.db"))
        self.enterContext(patch.object(main, "cadena", BuloScanChain()))
        self.enterContext(patch.object(main, "NEWSAPI_KEY", "solo-prueba"))
        self.enterContext(patch.object(main, "monitor", NewsMonitor(api_key="solo-prueba")))
        self.get = self.enterContext(patch("news.news_fetcher.requests.get"))
        self.get.return_value = Mock()
        self.get.return_value.json.return_value = {"articles": [
            {"title": "La biblioteca abre el domingo", "url": "https://example.org/cultura",
             "description": None, "source": {"name": "Ejemplo"}}
        ]}
        self.client = self.enterContext(TestClient(main.app))

    def test_texto_y_consulta_del_historial(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        dato = {"texto": "¡URGENTE! Comparte antes de que lo borren", "url": "https://example.org/1"}
        r = self.client.post("/analizar/texto", json=dato)
        self.assertEqual(r.status_code, 200)
        resultado = r.json()
        self.assertEqual(set(resultado["detalle"]), {"fuente", "linguistico", "sentimiento"})
        self.assertIn("urgente", str(resultado["detalle"]["linguistico"]).lower())
        self.assertNotEqual(resultado["detalle"]["sentimiento"]["interpretacion"], "No analizable")
        self.assertTrue(0 <= resultado["score_fake"] <= 1)
        self.assertEqual(len(self.client.get("/noticias").json()), 1)
        self.assertEqual(len(self.client.get("/noticias/buscar", params={"q":"URGENTE"}).json()), 1)
        self.assertEqual(self.client.get("/estadisticas").json()["total"], 1)
        self.assertEqual(len(self.client.get("/blockchain").json()["bloques"]), 1)
        self.assertTrue(self.client.get("/blockchain/validar").json()["valida"])
        self.get.assert_not_called()

    def test_texto_y_tema_vacios(self):
        self.assertEqual(self.client.post("/analizar/texto", json={"texto": " "}).status_code, 400)
        for datos in ({}, {"query": "   "}, {"query": "local", "max_results": 0}):
            self.assertEqual(self.client.post("/analizar/busqueda", json=datos).status_code, 422)
        self.get.assert_not_called()

    def test_modo_sin_clave(self):
        with patch.object(main, "NEWSAPI_KEY", ""):
            self.assertEqual(self.client.post("/analizar/texto", json={"texto": "Una nota."}).status_code, 200)
            self.assertEqual(self.client.post("/analizar/busqueda", json={"query":"libros"}).status_code, 503)
            self.assertEqual(self.client.get("/analizar/monitor").status_code, 503)
        self.get.assert_not_called()

    def test_busqueda_por_tema(self):
        r = self.client.post("/analizar/busqueda", json={"query": "  libros  ", "max_results": 3})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()[0]["dominio"], "example.org")
        opciones = self.get.call_args.kwargs
        self.assertEqual(opciones["params"]["q"], "libros")
        self.assertEqual(opciones["params"]["pageSize"], 3)
        self.assertEqual(opciones["headers"]["X-Api-Key"], "solo-prueba")
        self.assertNotIn("apiKey", opciones["params"])

    def test_consultas_repetidas(self):
        self.assertEqual(len(self.client.get("/sensores").json()), 4)
        r = self.client.get("/analizar/monitor")
        self.assertEqual(self.get.call_count, 4)
        self.assertEqual(r.json()["total_analizadas"], 1)

    def test_busqueda_vacia_y_error(self):
        self.get.return_value.json.return_value = {"articles":[]}
        r = self.client.post("/analizar/busqueda", json={"query":"tema"})
        self.assertEqual(r.status_code, 404)
        self.get.side_effect = Timeout()
        r = self.client.post("/analizar/busqueda", json={"query":"tema"})
        self.assertEqual(r.status_code, 502)
