# BuloScan · Análisis de noticias con Python y FastAPI

¿Qué cambia si el mismo anuncio se escribe en tono alarmista? BuloScan permite comparar textos y ver qué expresiones, características del dominio y señales de sentimiento influyen en una puntuación de riesgo. Cada resultado muestra un desglose y se puede consultar el historial en SQLite.

Es un prototipo educativo. **La puntuación orienta la lectura crítica. No comprueba los hechos ni equivale a una probabilidad de falsedad.**

## Prueba rápida sin clave

Con la aplicación en marcha, pega estas dos frases por separado en **Analizar noticia**. Deja en blanco el nombre del medio y la URL.

| Ejemplo ficticio | Puntos sobre 100 |
| --- | ---: |
| El ayuntamiento ha anunciado que la biblioteca abrirá el domingo. | 34,1 |
| ¡URGENTE! Lo que nadie te cuenta. La biblioteca abrirá el domingo. Comparte antes de que lo borren. | 71,6 |

En el primer texto, la expresión «ha anunciado» reduce la puntuación. En el segundo, las mayúsculas y la petición de compartir el mensaje aumentan la puntuación. Para saber si la biblioteca abre el domingo habría que consultar su horario oficial.

## Puesta en marcha

El proyecto se ha probado con Python 3.12. Ejecuta los comandos en la carpeta que contiene `main.py`.

### Windows con PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

### Linux y macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --reload
```

Abre la [aplicación](http://127.0.0.1:8000) o la [documentación interactiva de la API](http://127.0.0.1:8000/docs). FastAPI sirve también la interfaz. Los estilos de Bootstrap, los iconos y las fuentes se descargan de servicios externos.

### Búsqueda opcional en NewsAPI

El análisis manual funciona sin cuenta. Para buscar artículos por tema o ejecutar las cuatro consultas predefinidas, configura la variable de entorno `NEWSAPI_KEY` en la misma terminal **antes** de arrancar el servidor. Si ya está en marcha, detenlo con Ctrl+C y vuelve a iniciarlo después. Consulta la [documentación de NewsAPI](https://newsapi.org/docs/authentication) para obtener una clave propia.

En PowerShell puedes introducirla sin escribirla en el historial de comandos.

```powershell
$env:NEWSAPI_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Clave de NewsAPI' -AsSecureString)).Password
```

En Bash puedes usar lo siguiente.

```bash
read -rs -p "Clave de NewsAPI: " NEWSAPI_KEY
export NEWSAPI_KEY
```

El servidor pasa la clave en la cabecera `X-Api-Key`. Evita incluirla en el código, en el navegador o en el repositorio. La búsqueda envía el tema a NewsAPI. El texto introducido manualmente se analiza en el servidor local.

## Cómo se calcula el resultado

| Factor | Peso | Qué se observa |
| --- | ---: | --- |
| Lenguaje | 50 % | Expresiones de alarma, llamadas a compartir, mayúsculas, puntuación y fórmulas de atribución. |
| Fuente | 30 % | Dominio de la URL y coincidencias con las listas del prototipo. El nombre del medio es descriptivo. |
| Sentimiento | 20 % | Estimaciones de polaridad y subjetividad de TextBlob. |

Los pesos y umbrales se han definido manualmente. El resultado depende del idioma, de las listas y del contexto. Las reglas se centran en español y no se ha validado la precisión del componente de sentimiento en este idioma. Un medio conocido puede equivocarse y una fuente nueva puede publicar información correcta.

La interfaz traduce los códigos originales de la API a niveles orientativos.

| Valor de `score_fake` | Código interno | Nivel mostrado |
| --- | --- | --- |
| Menos de 0,38 | `FIABLE` | Bajo |
| Desde 0,38 hasta menos de 0,58 | `SOSPECHOSA` | Medio |
| Desde 0,58 | `FALSA` | Alto |

## Arquitectura

- `index.html` contiene la interfaz en JavaScript, HTML, CSS y Bootstrap. Presenta el desglose, el historial y los contadores.
- `main.py` expone las rutas con FastAPI y valida las peticiones con Pydantic.
- `news/` consulta NewsAPI por tema, normaliza los artículos y elimina URL repetidas dentro de un mismo lote del monitor.
- `core/analyzer.py` calcula la puntuación y devuelve los indicadores encontrados.
- `core/database.py` crea `data/buloscan.db`, guarda las noticias y registra metadatos de los bloques. Una misma URL aparece una sola vez en la tabla de noticias, aunque se analice varias veces.
- `core/blockchain.py` mantiene una cadena de bloques local enlazados con SHA-256 y una prueba de trabajo sencilla. Al reiniciar el proceso se crea una cadena nueva. La validación abarca la cadena en memoria de la sesión actual. El registro histórico de SQLite se conserva por separado.

## API

| Método | Ruta | Función |
| --- | --- | --- |
| POST | `/analizar/texto` | Recibe `texto` y, opcionalmente, `fuente` y `url`. |
| POST | `/analizar/busqueda` | Consulta NewsAPI con `query`, `language` y `max_results`. |
| GET | `/analizar/monitor` | Lanza las cuatro búsquedas temáticas al recibir la petición y registra los resultados. |
| GET | `/sensores` | Lista las consultas predefinidas. |
| GET | `/noticias` | Devuelve las últimas noticias guardadas. |
| GET | `/noticias/buscar` | Filtra el historial por el parámetro `q`. |
| GET | `/estadisticas` | Resume los resultados y el estado de la cadena actual. |
| GET | `/blockchain` | Devuelve el registro de bloques de SQLite y el estado de la sesión. |
| GET | `/blockchain/validar` | Comprueba los enlaces y hashes de la cadena en memoria. |

## Pruebas

Con el entorno virtual activado, instala la dependencia de pruebas y ejecuta la suite.

```bash
python -m pip install httpx==0.27.2
python -m unittest discover -s tests -v
```

Las seis pruebas utilizan una base temporal y respuestas simuladas de NewsAPI. Cubren el análisis manual, la validación de entradas, el modo sin clave, las búsquedas, la deduplicación y la gestión de errores.

El prototipo está pensado para ejecutarse en local con un único proceso. El historial guarda el texto introducido y no hay cuentas de usuario. Para la demo utiliza ejemplos ficticios o públicos y evita compartir la base de datos.

**Luis Liébanas Ávila** · [LinkedIn](https://linkedin.com/in/luis-liebanas)
