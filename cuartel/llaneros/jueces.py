"""Enlaces a problemas de jueces distintos a Codeforces: normalización, juez y etiqueta."""

from urllib.parse import parse_qs, urlsplit, urlunsplit

# Dominio (sin "www.") -> nombre del juez. Se compara también contra subdominios.
JUECES = {
    "atcoder.jp": "AtCoder",
    "cses.fi": "CSES",
    "vjudge.net": "vJudge",
    "leetcode.com": "LeetCode",
    "spoj.com": "SPOJ",
    "kattis.com": "Kattis",
    "omegaup.com": "omegaUp",
    "onlinejudge.org": "UVa",
    "codechef.com": "CodeChef",
    "hackerrank.com": "HackerRank",
    "hackerearth.com": "HackerEarth",
    "dmoj.ca": "DMOJ",
    "usaco.org": "USACO",
    "usaco.guide": "USACO Guide",
    "timus.ru": "Timus",
    "luogu.com.cn": "Luogu",
    "eolymp.com": "eolymp",
    "beecrowd.com.br": "beecrowd",
    "judge.beecrowd.com": "beecrowd",
    "aceptaelreto.com": "Acepta el reto",
    "projecteuler.net": "Project Euler",
    "yukicoder.me": "yukicoder",
    "codingame.com": "CodinGame",
    "acm.hdu.edu.cn": "HDU",
    "poj.org": "POJ",
    "lightoj.com": "LightOJ",
    "toph.co": "Toph",
}

DOMINIOS_CODEFORCES = ("codeforces.com", "codeforces.ml", "codeforc.es", "mirror.codeforces.com")

# Parámetros de consulta que suelen identificar al problema (UVa, HDU, POJ…)
PARAMETROS_ID = ("problem", "pid", "id", "problemid", "problem_id")


def _host(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _coincide(host: str, dominio: str) -> bool:
    return host == dominio or host.endswith("." + dominio)


def normalizar_url(url: str) -> str:
    """Quita espacios, '#fragmento', 'www.' y la diagonal final; el dominio en minúsculas.

    Así el mismo problema escrito de dos formas cuenta una sola vez.
    """
    partes = urlsplit(url.strip())
    esquema = (partes.scheme or "https").lower()
    host = (partes.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if partes.port:
        host = f"{host}:{partes.port}"
    ruta = partes.path.rstrip("/") or ""
    return urlunsplit((esquema, host, ruta, partes.query, ""))


def es_codeforces(url: str) -> bool:
    host = _host(url)
    return any(_coincide(host, d) for d in DOMINIOS_CODEFORCES)


def es_codeforces_edu(url: str) -> bool:
    """Codeforces EDU (/edu/course/...): sus envíos no salen en la API pública."""
    return es_codeforces(url) and urlsplit(url).path.lower().startswith("/edu/")


def lo_cuenta_el_sync(url: str) -> bool:
    """Problemas de Codeforces que la sincronización ya trae solos (todo menos EDU)."""
    return es_codeforces(url) and not es_codeforces_edu(url)


def detectar_juez(url: str) -> str:
    if es_codeforces_edu(url):
        return "Codeforces EDU"
    if es_codeforces(url):
        return "Codeforces"
    host = _host(url)
    for dominio, nombre in JUECES.items():
        if _coincide(host, dominio):
            return nombre
    return host or "Otro"


def etiqueta_problema(url: str) -> str:
    """Nombre corto para mostrar: 'abc300_c', 'task/1068', 'problem 36'…"""
    partes = urlsplit(url)
    consulta = {k.lower(): v for k, v in parse_qs(partes.query).items()}
    for clave in PARAMETROS_ID:
        if consulta.get(clave):
            return f"{clave} {consulta[clave][0]}"
    segmentos = [s for s in partes.path.split("/") if s]
    if not segmentos:
        return _host(url) or url
    ultimo = segmentos[-1]
    # .../contest/273169/problem/A (Codeforces, EDU, gym) -> "273169A"
    if len(segmentos) >= 4 and segmentos[-2] == "problem" and segmentos[-4] in ("contest", "gym"):
        return f"{segmentos[-3]}{ultimo}"
    # codeforces.com/problemset/problem/1850/A -> "1850A"
    if len(segmentos) >= 4 and segmentos[-3] == "problem" and segmentos[-4] == "problemset":
        return f"{segmentos[-2]}{ultimo}"
    if (ultimo.isdigit() or len(ultimo) <= 2) and len(segmentos) > 1:
        return f"{segmentos[-2]}/{ultimo}"
    return ultimo
